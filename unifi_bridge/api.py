"""HTTP API & embedded WebUI server for UniFi Bridge."""

from __future__ import annotations

import base64
import copy
import hmac
import ipaddress
import logging
import ssl
import time
from pathlib import Path
from typing import Any

from aiohttp import web
from pydantic import ValidationError

from unifi_bridge.adapters.fritzbox import FRITZBOX_PROFILES, FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.mikrotik_profiles import MIKROTIK_CATALOG
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.omada_profiles import (
    AP_PROFILES,
    SWITCH_PROFILES,
    validate_port_plan,
)
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.adapters.pfsense import PfsenseAdapter
from unifi_bridge.config import (
    ApiServerConfig,
    BridgeConfig,
    FritzboxDeviceConfig,
    MikrotikDeviceConfig,
    OmadaConfig,
    OpnsenseConfig,
    PfsenseConfig,
    UnifiConfig,
    normalize_mac,
)
from unifi_bridge.protocol.controller_api import UnifiControllerApiClient
from unifi_bridge.daemon import BridgeDaemon
from unifi_bridge.exporter import apply_export_to_vendor, preview_export_from_unifi
from unifi_bridge.importer import ImportBundle, apply_import, preview_import
from unifi_bridge.version import (
    APP_NAME,
    APP_TAGLINE,
    BUILD_NUMBER,
    CHANGELOG,
    CURRENT_RELEASE,
    FULL_VERSION,
    VERSION_STRING,
)

logger = logging.getLogger(__name__)

_WEB_DIR = Path(__file__).parent / "web"
REDACTED_SENTINEL = "__REDACTED__"


def _redact_config(cfg_dict: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the config safe for API responses (no DB URL or plaintext secrets)."""
    out = copy.deepcopy(cfg_dict)
    out.pop("database_url", None)

    if isinstance(out.get("api"), dict) and out["api"].get("admin_password"):
        out["api"]["admin_password"] = REDACTED_SENTINEL

    if isinstance(out.get("alerts"), dict) and out["alerts"].get("webhook_url"):
        out["alerts"]["webhook_url"] = REDACTED_SENTINEL

    if isinstance(out.get("unifi"), dict):
        for key in ("password", "api_key"):
            if out["unifi"].get(key):
                out["unifi"][key] = REDACTED_SENTINEL

    if isinstance(out.get("opnsense"), dict) and out["opnsense"].get("api_secret"):
        out["opnsense"]["api_secret"] = REDACTED_SENTINEL

    if isinstance(out.get("pfsense"), dict):
        for key in ("api_key", "password"):
            if out["pfsense"].get(key):
                out["pfsense"][key] = REDACTED_SENTINEL

    if isinstance(out.get("omada"), dict):
        for key in ("client_secret", "password"):
            if out["omada"].get(key):
                out["omada"][key] = REDACTED_SENTINEL

    for list_key in ("mikrotik", "fritzbox"):
        for item in out.get(list_key) or []:
            if isinstance(item, dict) and item.get("password"):
                item["password"] = REDACTED_SENTINEL

    return out


def _restore_redacted_secrets(incoming: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    """Restore any '__REDACTED__' secret fields from the currently active config."""
    merged = copy.deepcopy(incoming)

    def _restore_field(section: str, key: str, *, preserve_on_empty: bool = False) -> None:
        inc_sec = merged.get(section)
        ext_sec = existing.get(section)
        if isinstance(inc_sec, dict) and isinstance(ext_sec, dict):
            val = inc_sec.get(key)
            if val == REDACTED_SENTINEL or (preserve_on_empty and val in (None, "") and ext_sec.get(key)):
                inc_sec[key] = ext_sec.get(key)

    _restore_field("api", "admin_password", preserve_on_empty=False)
    _restore_field("alerts", "webhook_url", preserve_on_empty=False)
    _restore_field("unifi", "password", preserve_on_empty=True)
    _restore_field("unifi", "api_key", preserve_on_empty=True)
    _restore_field("opnsense", "api_secret", preserve_on_empty=True)
    _restore_field("pfsense", "api_key", preserve_on_empty=True)
    _restore_field("pfsense", "password", preserve_on_empty=True)
    _restore_field("omada", "client_secret", preserve_on_empty=True)
    _restore_field("omada", "password", preserve_on_empty=True)

    for list_key in ("mikrotik", "fritzbox"):
        ext_items = existing.get(list_key) or []
        ext_by_url = {
            str(x.get("url") or "").rstrip("/"): x for x in ext_items if isinstance(x, dict)
        }
        for idx, item in enumerate(merged.get(list_key) or []):
            if isinstance(item, dict) and item.get("password") in (REDACTED_SENTINEL, "", None):
                match = ext_by_url.get(str(item.get("url") or "").rstrip("/"))
                if match is None and idx < len(ext_items) and isinstance(ext_items[idx], dict):
                    match = ext_items[idx]
                if match and match.get("password"):
                    item["password"] = match.get("password", "")

    return merged


def _serialize_test_snapshots(snapshots: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "vendor": s.vendor,
            "name": s.name,
            "mac": s.mac,
            "ip": s.ip,
            "role": s.role.value,
            "unifi_model": s.unifi_model,
            "firmware": s.firmware_version,
            "ports": len(s.ports),
            "wireless_clients": sum(len(v.stations) for v in s.vaps),
            "arp_entries": len(s.arp_table),
        }
        for s in snapshots
    ]


def create_web_app(daemon: BridgeDaemon) -> web.Application:
    def _extract_client_ip(request: web.Request) -> str:
        if daemon.config.api.trust_proxy_headers:
            xff = request.headers.get("X-Forwarded-For", "").strip()
            if xff:
                return xff.split(",")[0].strip()
            xri = request.headers.get("X-Real-IP", "").strip()
            if xri:
                return xri
        return (request.remote or "").strip()

    def _is_ip_allowed(client_ip: str, allowed_cidrs: list[str]) -> bool:
        if not allowed_cidrs:
            return True
        if not client_ip:
            return False
        try:
            addr = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        if addr.is_loopback:
            return True
        for cidr in allowed_cidrs:
            try:
                if addr in ipaddress.ip_network(cidr, strict=False):
                    return True
            except ValueError:
                continue
        return False

    @web.middleware
    async def security_and_auth_middleware(request: web.Request, handler):
        # 1. Optional IP / CIDR Allowlist (supports primary VLAN + alternative IP ranges / VPNs)
        allowed_cidrs = daemon.config.api.allowed_cidrs
        if allowed_cidrs and request.path != "/health":
            client_ip = _extract_client_ip(request)
            if not _is_ip_allowed(client_ip, allowed_cidrs):
                return web.json_response(
                    {"error": f"Zugriff verweigert: IP {client_ip or 'unbekannt'} nicht in erlaubten IP-Bereichen."},
                    status=403,
                )

        # 2. Optional HTTP Basic Auth when PONTARO_ADMIN_PASS / api.admin_password is configured
        admin_pass = daemon.config.api.admin_password
        if admin_pass and request.path != "/health":
            expected_user = daemon.config.api.admin_username or "admin"
            auth_hdr = request.headers.get("Authorization", "")
            authorized = False
            if auth_hdr.startswith("Basic "):
                try:
                    decoded = base64.b64decode(auth_hdr[6:].strip()).decode("utf-8")
                    user_part, pass_part = decoded.split(":", 1)
                    authorized = hmac.compare_digest(user_part, expected_user) and hmac.compare_digest(
                        pass_part, admin_pass
                    )
                except Exception:
                    authorized = False
            if not authorized:
                return web.Response(
                    text="Unauthorized",
                    status=401,
                    headers={"WWW-Authenticate": 'Basic realm="Pontaro"'},
                )

        response = await handler(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    app = web.Application(middlewares=[security_and_auth_middleware])

    async def handle_index(_request: web.Request) -> web.Response:
        index_file = _WEB_DIR / "index.html"
        if not index_file.exists():
            return web.Response(text="WebUI assets missing", status=404)
        return web.Response(
            text=index_file.read_text(encoding="utf-8"),
            content_type="text/html",
            charset="utf-8",
        )

    async def handle_i18n_js(_request: web.Request) -> web.Response:
        js_file = _WEB_DIR / "i18n.js"
        if not js_file.exists():
            return web.Response(text="// i18n asset missing", status=404, content_type="application/javascript")
        return web.Response(
            text=js_file.read_text(encoding="utf-8"),
            content_type="application/javascript",
            charset="utf-8",
        )

    async def handle_health(_request: web.Request) -> web.Response:
        status = daemon.get_status()
        db_ok = True
        if daemon.database is not None:
            db_ok = await daemon.database.ping()
        return web.json_response(
            {
                "app": APP_NAME,
                "status": "ok" if db_ok else "degraded",
                "version": VERSION_STRING,
                "build": BUILD_NUMBER,
                "full_version": FULL_VERSION,
                "database": {
                    "enabled": daemon.database is not None,
                    "connected": db_ok if daemon.database is not None else False,
                    "backend": daemon.database.backend if daemon.database else "file",
                },
                "adapters_configured": status["adapters_configured"],
                "devices_total": status["devices_total"],
                "devices_communicating": status["devices_communicating"],
                "devices_adopted": status["devices_adopted"],
            },
            status=200 if db_ok else 503,
        )

    async def handle_events(request: web.Request) -> web.Response:
        try:
            limit = max(1, min(500, int(request.query.get("limit", "100"))))
        except ValueError:
            limit = 100
        if daemon.database is None:
            return web.json_response({"database_enabled": False, "events": []})
        events = await daemon.database.list_events(limit=limit)
        return web.json_response(
            {
                "database_enabled": True,
                "backend": daemon.database.backend,
                "events": events,
            }
        )

    async def handle_status(_request: web.Request) -> web.Response:
        return web.json_response(daemon.get_status())

    async def handle_get_config(_request: web.Request) -> web.Response:
        return web.json_response(_redact_config(daemon.config.model_dump(mode="json")))

    async def handle_put_config(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception as exc:
            return web.json_response({"error": f"Invalid JSON: {exc}"}, status=400)

        existing_dump = daemon.config.model_dump(mode="json")
        body = _restore_redacted_secrets(body, existing_dump)

        # Preserve immutable runtime/state/db/api settings unless explicitly provided
        body.setdefault("database_url", daemon.config.database_url)
        body.setdefault("state_file", daemon.config.state_file)
        body.setdefault("runtime_config_file", daemon.config.runtime_config_file)
        body.setdefault("api", existing_dump["api"])

        try:
            new_cfg = BridgeConfig.model_validate(body)
        except ValidationError as exc:
            return web.json_response({"error": "Validation failed", "details": exc.errors()}, status=422)

        await daemon.reload_config(new_cfg)
        return web.json_response(
            {
                "status": "saved",
                "config": _redact_config(daemon.config.model_dump(mode="json")),
            }
        )

    async def handle_sync(_request: web.Request) -> web.Response:
        try:
            count = await daemon.trigger_sync()
            status = daemon.get_status()
            return web.json_response(
                {
                    "synced_devices": count,
                    "adapter_errors": status.get("adapter_errors", {}),
                    "status": status,
                }
            )
        except Exception as exc:
            return web.json_response({"error": f"Sync fehlgeschlagen: {exc}"}, status=502)

    async def handle_toggle_device(request: web.Request) -> web.Response:
        raw_mac = request.match_info["mac"]
        try:
            mac = normalize_mac(raw_mac)
        except ValueError:
            return web.json_response({"error": f"Invalid MAC: {raw_mac}"}, status=400)

        try:
            body = await request.json()
        except Exception:
            body = {}

        if "enabled" in body:
            enabled = bool(body["enabled"])
        else:
            enabled = not daemon.is_device_enabled(mac)

        await daemon.set_device_enabled(mac, enabled)
        return web.json_response({"mac": mac, "communicating": enabled})

    async def handle_adopt_reset(request: web.Request) -> web.Response:
        raw_mac = request.match_info["mac"]
        try:
            mac = normalize_mac(raw_mac)
        except ValueError:
            return web.json_response({"error": f"Invalid MAC: {raw_mac}"}, status=400)
        state = daemon.state_store.reset_adoption(mac)
        if state is None:
            return web.json_response({"error": f"Unknown device MAC: {mac}"}, status=404)
        if daemon.database is not None:
            await daemon.database.upsert_state(state)
            await daemon.database.log_event(
                "adopt_reset",
                f"Adoption-Key für {mac} zurückgesetzt",
                device_mac=mac,
            )
        return web.json_response({"mac": mac, "adopted": state.adopted, "cfgversion": state.cfgversion})

    async def handle_test_vendor(request: web.Request) -> web.Response:
        vendor = request.match_info["vendor"].lower()
        try:
            body = await request.json()
        except Exception as exc:
            return web.json_response({"error": f"Invalid JSON: {exc}"}, status=400)

        started = time.perf_counter()
        adapter = None
        try:
            if vendor == "unifi":
                # Restore redacted/empty secrets if user tests without re-typing API key / password
                merged = dict(body)
                if merged.get("api_key") in (REDACTED_SENTINEL, "", None) and daemon.config.unifi.api_key:
                    merged["api_key"] = daemon.config.unifi.api_key
                if merged.get("password") in (REDACTED_SENTINEL, "", None) and daemon.config.unifi.password:
                    merged["password"] = daemon.config.unifi.password
                if not merged.get("inform_url"):
                    merged["inform_url"] = daemon.config.unifi.inform_url
                u_cfg = UnifiConfig.model_validate(merged)
                api_cli = UnifiControllerApiClient(u_cfg)
                try:
                    nets = await api_cli.list_networks()
                    devs = await api_cli.list_devices()
                finally:
                    await api_cli.close()
                elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
                return web.json_response(
                    {
                        "ok": True,
                        "vendor": "unifi",
                        "controller_url": api_cli._base_url,
                        "is_unifi_os": api_cli._is_unifi_os,
                        "networks_found": len(nets),
                        "devices_found": len(devs),
                        "elapsed_ms": elapsed_ms,
                    }
                )
            elif vendor == "opnsense":
                merged = {**body, "enabled": True}
                if daemon.config.opnsense is not None and merged.get("api_secret") in (REDACTED_SENTINEL, "", None):
                    merged["api_secret"] = daemon.config.opnsense.api_secret
                cfg = OpnsenseConfig.model_validate(merged)
                adapter = OpnsenseAdapter(cfg)
            elif vendor == "pfsense":
                merged = {**body, "enabled": True}
                if daemon.config.pfsense is not None:
                    if merged.get("api_key") == REDACTED_SENTINEL:
                        merged["api_key"] = daemon.config.pfsense.api_key
                    if merged.get("password") == REDACTED_SENTINEL:
                        merged["password"] = daemon.config.pfsense.password
                cfg = PfsenseConfig.model_validate(merged)
                adapter = PfsenseAdapter(cfg)
            elif vendor == "omada":
                merged = {**body, "enabled": True}
                if daemon.config.omada is not None:
                    if merged.get("client_secret") == REDACTED_SENTINEL:
                        merged["client_secret"] = daemon.config.omada.client_secret
                    if merged.get("password") == REDACTED_SENTINEL:
                        merged["password"] = daemon.config.omada.password
                cfg = OmadaConfig.model_validate(merged)
                adapter = OmadaAdapter(cfg)
            elif vendor == "mikrotik":
                merged = dict(body)
                if merged.get("password") == REDACTED_SENTINEL:
                    norm_u = str(merged.get("url") or "").strip().rstrip("/")
                    for existing_mt in daemon.config.mikrotik:
                        if existing_mt.url.rstrip("/") == norm_u or existing_mt.name == merged.get("name"):
                            merged["password"] = existing_mt.password
                            break
                cfg = MikrotikDeviceConfig.model_validate(merged)
                adapter = MikrotikAdapter(cfg)
            elif vendor == "fritzbox":
                merged = dict(body)
                if merged.get("password") == REDACTED_SENTINEL:
                    norm_u = str(merged.get("url") or "").strip().rstrip("/")
                    for existing_fb in daemon.config.fritzbox:
                        if existing_fb.url.rstrip("/") == norm_u or existing_fb.name == merged.get("name"):
                            merged["password"] = existing_fb.password
                            break
                cfg = FritzboxDeviceConfig.model_validate(merged)
                adapter = FritzboxAdapter(cfg)
            else:
                return web.json_response({"error": f"Unsupported vendor: {vendor}"}, status=400)

            snapshots = await adapter.poll_all()
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            return web.json_response(
                {
                    "ok": True,
                    "elapsed_ms": elapsed_ms,
                    "devices": _serialize_test_snapshots(snapshots),
                }
            )
        except ValidationError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=422)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            return web.json_response(
                {"ok": False, "elapsed_ms": elapsed_ms, "error": str(exc)},
                status=502,
            )
        finally:
            if adapter is not None:
                await adapter.close()

    async def handle_import_preview(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception as exc:
            return web.json_response({"error": f"Invalid JSON: {exc}"}, status=400)
        source = str(body.get("source") or "").strip()
        if not source:
            return web.json_response({"error": "Missing 'source' (opnsense, omada, mikrotik:<idx>)"}, status=400)
        try:
            bundle = await preview_import(daemon.config, source)
            return web.json_response(bundle.model_dump(mode="json"))
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        except Exception as exc:
            return web.json_response({"error": f"Konfigurations-Auslese fehlgeschlagen: {exc}"}, status=502)

    async def handle_import_apply(request: web.Request) -> web.Response:
        try:
            body = await request.json()
            bundle = ImportBundle.model_validate(body)
        except ValidationError as exc:
            return web.json_response({"error": "Ungültige Import-Auswahl", "details": exc.errors()}, status=422)
        except Exception as exc:
            return web.json_response({"error": f"Invalid JSON: {exc}"}, status=400)

        try:
            result = await apply_import(daemon.config, bundle, database=daemon.database)
            return web.json_response(result)
        except Exception as exc:
            return web.json_response({"error": f"Import in UniFi fehlgeschlagen: {exc}"}, status=502)

    async def handle_version(_request: web.Request) -> web.Response:
        return web.json_response({"app": APP_NAME, "tagline": APP_TAGLINE, **CURRENT_RELEASE.to_dict()})

    async def handle_changelog(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "app": APP_NAME,
                "current": CURRENT_RELEASE.to_dict(),
                "scheme": "Version.Milestone.Fix (Build N)",
                "entries": [entry.to_dict() for entry in reversed(CHANGELOG)],
            }
        )

    def _all_switch_profiles():
        combined = dict(SWITCH_PROFILES)
        for k, entry in MIKROTIK_CATALOG.items():
            combined[k] = entry.profile
        return combined

    async def handle_omada_profiles(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "switches": {k: v.to_dict() for k, v in _all_switch_profiles().items()},
                "aps": {k: v.to_dict() for k, v in AP_PROFILES.items()},
                "fritzbox": {k: v.to_dict() for k, v in FRITZBOX_PROFILES.items()},
            }
        )

    async def handle_fritzbox_profiles(_request: web.Request) -> web.Response:
        return web.json_response(
            {"models": {k: v.to_dict() for k, v in FRITZBOX_PROFILES.items()}}
        )

    async def handle_omada_ports_validate(request: web.Request) -> web.Response:
        try:
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            model_key = str(body.get("model_key") or "")
            profile = _all_switch_profiles().get(model_key)
            if profile is None:
                return web.json_response({"error": f"Unbekanntes Switch-Modell: {model_key}"}, status=400)
            ports = body.get("ports") or []
            return web.json_response(validate_port_plan(profile, ports))
        except (ValueError, TypeError, KeyError) as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def handle_omada_ports_apply(request: web.Request) -> web.Response:
        body = await request.json()
        model_key = str(body.get("model_key") or "")
        switch_mac = str(body.get("switch_mac") or "").strip()
        ports = body.get("ports") or []

        profile = _all_switch_profiles().get(model_key)
        if profile is None:
            return web.json_response({"error": f"Unbekanntes Switch-Modell: {model_key}"}, status=400)
        if profile.vendor != "omada":
            return web.json_response(
                {"error": f"{model_key} ist ein {profile.vendor}-Switch und kann nicht über die Omada-API gepusht werden."},
                status=400,
            )
        validation = validate_port_plan(profile, ports)
        if not validation["valid"]:
            return web.json_response({"error": "Port-Plan ungültig", "validation": validation}, status=422)
        if not daemon.config.omada or not daemon.config.omada.enabled:
            return web.json_response({"error": "Omada Adapter ist nicht aktiviert"}, status=400)
        if not switch_mac:
            return web.json_response({"error": "switch_mac fehlt"}, status=400)

        adapter = OmadaAdapter(daemon.config.omada)
        applied = 0
        errors: list[dict[str, Any]] = []
        try:
            for item in ports:
                try:
                    await adapter.apply_switch_port_config(
                        switch_mac=switch_mac,
                        port_idx=int(item["port_idx"]),
                        name=str(item.get("name") or f"Port {item['port_idx']}"),
                        poe_enable=bool(item.get("poe_enable", False)),
                        profile_id=str(item["profile_id"]) if item.get("profile_id") else None,
                        disable=not bool(item.get("enable", True)),
                    )
                    applied += 1
                except Exception as exc:
                    errors.append({"port_idx": item.get("port_idx"), "error": str(exc)})
        finally:
            await adapter.close()

        if daemon.database is not None:
            await daemon.database.log_event(
                "omada_port_apply",
                f"Port-Konfiguration auf {model_key} ({switch_mac}): {applied} Ports angewendet, {len(errors)} Fehler",
                level="WARNING" if errors else "INFO",
                vendor="omada",
                device_mac=switch_mac,
            )
        return web.json_response({"applied": applied, "errors": errors, "validation": validation})

    async def handle_check_update(request: web.Request) -> web.Response:
        raw_mac = request.match_info["mac"]
        try:
            mac = normalize_mac(raw_mac)
        except ValueError:
            return web.json_response({"error": f"Invalid MAC: {raw_mac}"}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if not snap or not adapter:
            return web.json_response({"error": f"Unbekanntes Gerät: {mac}"}, status=404)
        status = await adapter.check_update(snap)
        snap.update_status = status
        return web.json_response(
            {
                "mac": mac,
                "available": status.available,
                "current_version": status.current_version,
                "latest_version": status.latest_version,
            }
        )

    async def handle_start_update(request: web.Request) -> web.Response:
        raw_mac = request.match_info["mac"]
        try:
            mac = normalize_mac(raw_mac)
        except ValueError:
            return web.json_response({"error": f"Invalid MAC: {raw_mac}"}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if not snap or not adapter:
            return web.json_response({"error": f"Unbekanntes Gerät: {mac}"}, status=404)
        ok = await adapter.start_update(snap)
        if daemon.database is not None:
            await daemon.database.log_event(
                "firmware_update",
                f"Manuelles {snap.vendor}-Update über WebUI gestartet für {snap.name} (ok={ok})",
                vendor=snap.vendor,
                device_mac=mac,
            )
        return web.json_response({"mac": mac, "started": ok})

    async def handle_export_preview(request: web.Request) -> web.Response:
        body = await request.json()
        target = str(body.get("target") or "").strip()
        if not target:
            return web.json_response({"error": "target erforderlich (opnsense|omada|mikrotik:<name>)"}, status=400)
        try:
            result = await preview_export_from_unifi(daemon.config, target)
            return web.json_response(result)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def handle_export_apply(request: web.Request) -> web.Response:
        body = await request.json()
        target = str(body.get("target") or "").strip()
        if not target:
            return web.json_response({"error": "target erforderlich"}, status=400)
        try:
            result = await apply_export_to_vendor(
                daemon.config,
                target,
                networks=list(body.get("networks") or []),
                wlans=list(body.get("wlans") or []),
                port_forwards=list(body.get("port_forwards") or []),
            )
            if daemon.database is not None:
                await daemon.database.log_event(
                    "config_export",
                    f"UniFi → {target} Export: {len(result['created_networks'])} VLANs, {len(result['created_wlans'])} WLANs",
                    vendor=target.split(":")[0],
                )
            return web.json_response(result)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def handle_locate_device(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
            body = await request.json() if request.can_read_body else {}
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            enabled = bool(body.get("enabled", True))
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        if enabled:
            daemon._locating_macs.add(mac)
        else:
            daemon._locating_macs.discard(mac)
        snap.locating = enabled
        try:
            ok = await adapter.set_locate(snap, enabled)
        except Exception as exc:
            return web.json_response({"error": f"Locate fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": mac, "locating": enabled, "ok": ok})

    async def handle_speedtest_device(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        try:
            res = await adapter.run_speedtest(snap)
        except Exception as exc:
            return web.json_response({"error": f"Speedtest fehlgeschlagen: {exc}"}, status=502)
        if res is None:
            return web.json_response({"error": "Speedtest auf diesem Gerät nicht verfügbar"}, status=400)
        snap.speedtest = res
        return web.json_response(
            {
                "mac": mac,
                "download_mbps": round(res.download_mbps, 1),
                "upload_mbps": round(res.upload_mbps, 1),
                "latency_ms": round(res.latency_ms, 1),
                "server": res.server,
            }
        )

    async def handle_mikrotik_ports_apply(request: web.Request) -> web.Response:
        """Push validated switch port plan (enable, PoE, PVID, tagged VLANs) live to a MikroTik RouterOS switch."""
        try:
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            model_key = str(body.get("model_key") or "")
            switch_mac = str(body.get("switch_mac") or "").strip()
            ports = body.get("ports") or []
            target_mac = normalize_mac(switch_mac) if switch_mac else None
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        profile = _all_switch_profiles().get(model_key)
        if profile is None or profile.vendor != "mikrotik":
            return web.json_response({"error": f"Ungültiges MikroTik-Modell: {model_key}"}, status=400)
        validation = validate_port_plan(profile, ports)
        if not validation["valid"]:
            return web.json_response({"error": "Port-Plan ungültig", "validation": validation}, status=422)
        snap = daemon._snapshots.get(target_mac) if target_mac else None
        adapter = daemon._owner_by_mac.get(target_mac) if target_mac else None
        if snap is None or not isinstance(adapter, MikrotikAdapter):
            return web.json_response(
                {"error": f"Kein aktiver MikroTik-Adapter für Switch-MAC '{switch_mac}' gefunden."},
                status=400,
            )
        applied = 0
        try:
            for p in ports:
                idx = int(p["port_idx"])
                await adapter.set_port_enabled(snap, idx, not bool(p.get("disable", False)))
                if p.get("poe_enable") is not None:
                    await adapter.set_port_poe(snap, idx, bool(p.get("poe_enable")))
                if p.get("pvid") is not None or p.get("tagged_vlans"):
                    await adapter.set_port_vlan(
                        snap,
                        idx,
                        pvid=int(p["pvid"]) if p.get("pvid") is not None else None,
                        tagged_vlans=[int(v) for v in (p.get("tagged_vlans") or [])] or None,
                    )
                applied += 1
        except (ValueError, TypeError, KeyError) as exc:
            return web.json_response({"error": f"Ungültiger Port-Eintrag: {exc}"}, status=400)
        except Exception as exc:
            return web.json_response({"error": f"MikroTik Port-Push fehlgeschlagen: {exc}", "applied": applied}, status=502)
        return web.json_response({"ok": True, "vendor": "mikrotik", "applied": applied, "validation": validation})

    async def handle_port_power_cycle(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
            port_idx = int(request.match_info["port_idx"])
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        try:
            ok = await adapter.power_cycle_port(snap, port_idx)
        except Exception as exc:
            return web.json_response({"error": f"PoE Power-Cycle fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": mac, "port_idx": port_idx, "ok": ok})

    async def handle_port_toggle(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
            port_idx = int(request.match_info["port_idx"])
            body = await request.json() if request.can_read_body else {}
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            enabled = bool(body.get("enabled", True))
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        try:
            ok = await adapter.set_port_enabled(snap, port_idx, enabled)
        except Exception as exc:
            return web.json_response({"error": f"Port-Umschaltung fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": mac, "port_idx": port_idx, "enabled": enabled, "ok": ok})

    async def handle_reboot_device(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        try:
            ok = await adapter.reboot_device(snap)
        except Exception as exc:
            return web.json_response({"error": f"Reboot fehlgeschlagen: {exc}"}, status=502)
        if daemon.database is not None:
            await daemon.database.log_event("device_reboot", f"Manueller Reboot für {snap.name} ({mac})", vendor=snap.vendor, device_mac=mac)
        return web.json_response({"mac": mac, "rebooted": ok})

    async def handle_get_clients(_request: web.Request) -> web.Response:
        return web.json_response({"clients": daemon.get_clients()})

    async def handle_get_topology(_request: web.Request) -> web.Response:
        return web.json_response(daemon.get_topology())

    async def handle_client_kick(request: web.Request) -> web.Response:
        try:
            c_mac = normalize_mac(request.match_info["mac"])
            body = await request.json() if request.can_read_body else {}
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            dev_mac = normalize_mac(str(body.get("device_mac") or ""))
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(dev_mac)
        adapter = daemon._owner_by_mac.get(dev_mac)
        if snap is None or adapter is None:
            return web.json_response({"error": "Zielgerät nicht gefunden"}, status=404)
        try:
            ok = await adapter.kick_client(snap, c_mac)
        except Exception as exc:
            return web.json_response({"error": f"Client-Kick fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": c_mac, "ok": ok})

    async def handle_client_block(request: web.Request) -> web.Response:
        try:
            c_mac = normalize_mac(request.match_info["mac"])
            body = await request.json() if request.can_read_body else {}
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            dev_mac = normalize_mac(str(body.get("device_mac") or ""))
            blocked = bool(body.get("blocked", True))
            c_ip = str(body.get("ip") or "") or None
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(dev_mac)
        adapter = daemon._owner_by_mac.get(dev_mac)
        if snap is None or adapter is None:
            return web.json_response({"error": "Zielgerät nicht gefunden"}, status=404)
        try:
            ok = await (adapter.block_client(snap, c_mac, c_ip) if blocked else adapter.unblock_client(snap, c_mac, c_ip))
        except Exception as exc:
            return web.json_response({"error": f"Client-Block fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": c_mac, "blocked": blocked, "ok": ok})

    async def handle_client_rate_limit(request: web.Request) -> web.Response:
        try:
            c_mac = normalize_mac(request.match_info["mac"])
            body = await request.json() if request.can_read_body else {}
            if not isinstance(body, dict):
                return web.json_response({"error": "JSON-Objekt erforderlich"}, status=400)
            dev_mac = normalize_mac(str(body.get("device_mac") or ""))
            down_kbps = int(body["down_kbps"]) if body.get("down_kbps") not in (None, "", 0) else None
            up_kbps = int(body["up_kbps"]) if body.get("up_kbps") not in (None, "", 0) else None
            c_ip = str(body.get("ip") or "") or None
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(dev_mac)
        adapter = daemon._owner_by_mac.get(dev_mac)
        if snap is None or adapter is None:
            return web.json_response({"error": "Zielgerät nicht gefunden"}, status=404)
        try:
            ok = await adapter.set_client_rate_limit(snap, c_mac, down_kbps=down_kbps, up_kbps=up_kbps, client_ip=c_ip)
        except Exception as exc:
            return web.json_response({"error": f"Rate-Limit fehlgeschlagen: {exc}"}, status=502)
        return web.json_response({"mac": c_mac, "down_kbps": down_kbps, "up_kbps": up_kbps, "ok": ok})

    async def handle_sync_bandwidth_profiles(_request: web.Request) -> web.Response:
        try:
            res = await daemon.sync_unifi_bandwidth_profiles()
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=400)

    async def handle_rf_scan(request: web.Request) -> web.Response:
        try:
            mac = normalize_mac(request.match_info["mac"])
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        snap = daemon._snapshots.get(mac)
        adapter = daemon._owner_by_mac.get(mac)
        if snap is None or adapter is None:
            return web.json_response({"error": f"Gerät {mac} nicht gefunden"}, status=404)
        try:
            results = await adapter.run_rf_scan(snap)
        except Exception as exc:
            return web.json_response({"error": f"RF-Scan fehlgeschlagen: {exc}"}, status=502)
        snap.scan_table = results
        return web.json_response(
            {
                "mac": mac,
                "count": len(results),
                "neighbors": [
                    {"bssid": n.bssid, "essid": n.essid, "channel": n.channel, "rssi": n.rssi, "radio": n.radio}
                    for n in results
                ],
            }
        )

    async def handle_prometheus_metrics(_request: web.Request) -> web.Response:
        """Real Prometheus exposition format (/metrics) for Grafana long-term graphs."""
        lines: list[str] = [
            "# HELP pontaro_devices_total Total managed devices discovered by Pontaro",
            "# TYPE pontaro_devices_total gauge",
            f"pontaro_devices_total {len(daemon._snapshots)}",
            "# HELP pontaro_device_cpu_percent Device CPU utilization percent",
            "# TYPE pontaro_device_cpu_percent gauge",
            "# HELP pontaro_device_mem_percent Device memory utilization percent",
            "# TYPE pontaro_device_mem_percent gauge",
            "# HELP pontaro_device_temp_celsius Device temperature in Celsius",
            "# TYPE pontaro_device_temp_celsius gauge",
            "# HELP pontaro_wan_rx_bps Gateway WAN receive throughput in bits/s",
            "# TYPE pontaro_wan_rx_bps gauge",
            "# HELP pontaro_wan_tx_bps Gateway WAN transmit throughput in bits/s",
            "# TYPE pontaro_wan_tx_bps gauge",
            "# HELP pontaro_wan_latency_ms Gateway WAN latency in milliseconds",
            "# TYPE pontaro_wan_latency_ms gauge",
            "# HELP pontaro_port_poe_watts Switch port PoE power draw in Watts",
            "# TYPE pontaro_port_poe_watts gauge",
            "# HELP pontaro_sfp_rx_power_dbm SFP optical RX power in dBm",
            "# TYPE pontaro_sfp_rx_power_dbm gauge",
            "# HELP pontaro_wireless_clients Active wireless clients per AP",
            "# TYPE pontaro_wireless_clients gauge",
        ]
        for snap in daemon._snapshots.values():
            lbl = f'vendor="{snap.vendor}",name="{snap.name}",mac="{snap.mac}",model="{snap.unifi_model}"'
            lines.append(f"pontaro_device_cpu_percent{{{lbl}}} {snap.sys_stats.cpu_pct:.1f}")
            lines.append(f"pontaro_device_mem_percent{{{lbl}}} {snap.sys_stats.mem_pct:.1f}")
            if snap.sys_stats.temperature_c is not None:
                lines.append(f"pontaro_device_temp_celsius{{{lbl}}} {snap.sys_stats.temperature_c:.1f}")
            wan_if = next((i for i in snap.interfaces if i.is_wan), None)
            if wan_if is not None:
                lines.append(f"pontaro_wan_rx_bps{{{lbl}}} {wan_if.rx_bytes_r * 8:.1f}")
                lines.append(f"pontaro_wan_tx_bps{{{lbl}}} {wan_if.tx_bytes_r * 8:.1f}")
            if snap.gateway_health is not None:
                lines.append(f"pontaro_wan_latency_ms{{{lbl}}} {snap.gateway_health.latency_ms:.2f}")
            if snap.vaps:
                sta_cnt = sum(len(v.stations) for v in snap.vaps)
                lines.append(f"pontaro_wireless_clients{{{lbl}}} {sta_cnt}")
            for p in snap.ports:
                plbl = f'{lbl},port="{p.name}"'
                if p.poe_capable:
                    lines.append(f"pontaro_port_poe_watts{{{plbl}}} {p.poe_power_w:.2f}")
                if p.sfp and p.sfp.present and p.sfp.rx_power_dbm is not None:
                    lines.append(f"pontaro_sfp_rx_power_dbm{{{plbl}}} {p.sfp.rx_power_dbm:.2f}")
        return web.Response(text="\n".join(lines) + "\n", content_type="text/plain", charset="utf-8")

    async def handle_backup(_request: web.Request) -> web.Response:
        """Download full Pontaro JSON backup (config + UniFi adoption states)."""
        states = {
            mac: {
                "mac": st.mac,
                "authkey": st.authkey,
                "adopted": st.adopted,
                "cfgversion": st.cfgversion,
                "bootid": st.bootid,
                "inform_url": st.inform_url,
            }
            for mac, st in daemon.state_store.all_states().items()
        }
        bundle = {
            "app": APP_NAME,
            "version": FULL_VERSION,
            "exported_at": int(time.time()),
            "config": daemon.config.model_dump(mode="json"),
            "adoption_states": states,
        }
        return web.json_response(
            bundle,
            headers={"Content-Disposition": 'attachment; filename="pontaro-backup.json"'},
        )

    async def handle_restore(request: web.Request) -> web.Response:
        """Restore Pontaro config & UniFi adoption states from a JSON backup."""
        body = await request.json()
        raw_cfg = body.get("config")
        if not isinstance(raw_cfg, dict):
            return web.json_response({"error": "Ungültiges Backup: Feld 'config' fehlt"}, status=400)
        try:
            new_cfg = BridgeConfig.model_validate(raw_cfg)
        except ValidationError as exc:
            return web.json_response({"error": "Konfigurationsfehler im Backup", "details": exc.errors()}, status=400)

        await daemon.reload_config(new_cfg)
        restored_states = 0
        raw_states = body.get("adoption_states") or {}
        if isinstance(raw_states, dict):
            for mac, st_data in raw_states.items():
                if not isinstance(st_data, dict):
                    continue
                st = daemon.state_store.get_or_create(normalize_mac(mac))
                st.authkey = str(st_data.get("authkey") or st.authkey)
                st.adopted = bool(st_data.get("adopted", st.adopted))
                st.cfgversion = str(st_data.get("cfgversion") or st.cfgversion)
                st.bootid = int(st_data.get("bootid") or st.bootid)
                if st_data.get("inform_url"):
                    st.inform_url = str(st_data["inform_url"])
                daemon.state_store.save()
                if daemon.database is not None:
                    await daemon.database.upsert_state(st)
                restored_states += 1
        return web.json_response({"status": "restored", "restored_states": restored_states})

    async def handle_list_auto_backups(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "keep": daemon.config.unifi.auto_backup_keep,
                "backups": daemon.list_auto_backups(),
            }
        )

    async def handle_create_auto_backup(_request: web.Request) -> web.Response:
        created = daemon.create_auto_backup(reason="manual")
        if created is None:
            return web.json_response({"error": "Auto-Backup deaktiviert (auto_backup_keep=0) oder Schreibfehler"}, status=400)
        return web.json_response({"ok": True, "filename": created.name, "backups": daemon.list_auto_backups()})

    app.router.add_get("/", handle_index)
    app.router.add_get("/i18n.js", handle_i18n_js)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/metrics", handle_prometheus_metrics)
    app.router.add_get("/status", handle_status)
    app.router.add_get("/api/backup", handle_backup)
    app.router.add_get("/api/backups", handle_list_auto_backups)
    app.router.add_post("/api/backups/now", handle_create_auto_backup)
    app.router.add_post("/api/restore", handle_restore)
    app.router.add_get("/api/version", handle_version)
    app.router.add_get("/api/changelog", handle_changelog)
    app.router.add_get("/api/events", handle_events)
    app.router.add_get("/api/config", handle_get_config)
    app.router.add_put("/api/config", handle_put_config)
    app.router.add_post("/api/sync", handle_sync)
    app.router.add_post("/sync", handle_sync)
    app.router.add_post("/api/devices/{mac}/toggle", handle_toggle_device)
    app.router.add_post("/api/devices/{mac}/adopt-reset", handle_adopt_reset)
    app.router.add_post("/devices/{mac}/adopt-reset", handle_adopt_reset)
    app.router.add_post("/api/devices/{mac}/check-update", handle_check_update)
    app.router.add_post("/api/devices/{mac}/start-update", handle_start_update)
    app.router.add_post("/api/devices/{mac}/locate", handle_locate_device)
    app.router.add_get("/api/clients", handle_get_clients)
    app.router.add_get("/api/topology", handle_get_topology)
    app.router.add_post("/api/clients/{mac}/kick", handle_client_kick)
    app.router.add_post("/api/clients/{mac}/block", handle_client_block)
    app.router.add_post("/api/clients/{mac}/rate-limit", handle_client_rate_limit)
    app.router.add_post("/api/sync/bandwidth-profiles", handle_sync_bandwidth_profiles)
    app.router.add_post("/api/devices/{mac}/reboot", handle_reboot_device)
    app.router.add_post("/api/devices/{mac}/speedtest", handle_speedtest_device)
    app.router.add_post("/api/devices/{mac}/rf-scan", handle_rf_scan)
    app.router.add_post("/api/devices/{mac}/ports/{port_idx}/power-cycle", handle_port_power_cycle)
    app.router.add_post("/api/devices/{mac}/ports/{port_idx}/toggle", handle_port_toggle)
    app.router.add_post("/api/test/{vendor}", handle_test_vendor)
    app.router.add_post("/api/import/preview", handle_import_preview)
    app.router.add_post("/api/import/apply", handle_import_apply)
    app.router.add_post("/api/export/preview", handle_export_preview)
    app.router.add_post("/api/export/apply", handle_export_apply)
    app.router.add_get("/api/omada/profiles", handle_omada_profiles)
    app.router.add_get("/api/fritzbox/profiles", handle_fritzbox_profiles)
    app.router.add_post("/api/omada/ports/validate", handle_omada_ports_validate)
    app.router.add_post("/api/omada/ports/apply", handle_omada_ports_apply)
    app.router.add_post("/api/mikrotik/ports/apply", handle_mikrotik_ports_apply)
    return app


class ApiServer:
    def __init__(self, config: ApiServerConfig, daemon: BridgeDaemon) -> None:
        self._config = config
        self._app = create_web_app(daemon)
        self._runner: web.AppRunner | None = None

    async def start(self) -> None:
        if not self._config.enabled:
            return
        self._runner = web.AppRunner(self._app)
        await self._runner.setup()
        ssl_ctx: ssl.SSLContext | None = None
        if self._config.tls_certfile and self._config.tls_keyfile:
            ssl_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            ssl_ctx.load_cert_chain(self._config.tls_certfile, self._config.tls_keyfile)
        site = web.TCPSite(self._runner, self._config.host, self._config.port, ssl_context=ssl_ctx)
        await site.start()
        scheme = "https" if ssl_ctx else "http"
        logger.info("WebUI & Status API listening on %s://%s:%d", scheme, self._config.host, self._config.port)

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
