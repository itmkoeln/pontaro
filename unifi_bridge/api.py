"""HTTP API & embedded WebUI server for UniFi Bridge."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from aiohttp import web
from pydantic import ValidationError

from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.omada_profiles import (
    AP_PROFILES,
    SWITCH_PROFILES,
    validate_port_plan,
)
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.config import (
    ApiServerConfig,
    BridgeConfig,
    FritzboxDeviceConfig,
    MikrotikDeviceConfig,
    OmadaConfig,
    OpnsenseConfig,
    normalize_mac,
)
from unifi_bridge.daemon import BridgeDaemon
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
    app = web.Application()

    async def handle_index(_request: web.Request) -> web.Response:
        index_file = _WEB_DIR / "index.html"
        if not index_file.exists():
            return web.Response(text="WebUI assets missing", status=404)
        return web.Response(
            text=index_file.read_text(encoding="utf-8"),
            content_type="text/html",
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
                "inform_url": status["inform_url"],
                "database": {
                    "enabled": daemon.database is not None,
                    "connected": db_ok if daemon.database is not None else False,
                    "backend": daemon.database.backend if daemon.database else "file",
                },
                "adapters_configured": status["adapters_configured"],
                "devices_total": status["devices_total"],
                "devices_communicating": status["devices_communicating"],
                "devices_adopted": status["devices_adopted"],
            }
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
        return web.json_response(daemon.config.model_dump(mode="json"))

    async def handle_put_config(request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception as exc:
            return web.json_response({"error": f"Invalid JSON: {exc}"}, status=400)

        # Preserve immutable runtime/state file paths unless explicitly provided
        body.setdefault("state_file", daemon.config.state_file)
        body.setdefault("runtime_config_file", daemon.config.runtime_config_file)
        body.setdefault("api", daemon.config.api.model_dump(mode="json"))

        try:
            new_cfg = BridgeConfig.model_validate(body)
        except ValidationError as exc:
            return web.json_response({"error": "Validation failed", "details": exc.errors()}, status=422)

        await daemon.reload_config(new_cfg)
        return web.json_response(
            {
                "status": "saved",
                "config": daemon.config.model_dump(mode="json"),
            }
        )

    async def handle_sync(_request: web.Request) -> web.Response:
        count = await daemon.trigger_sync()
        return web.json_response({"synced_devices": count, "status": daemon.get_status()})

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
            if vendor == "opnsense":
                cfg = OpnsenseConfig.model_validate({**body, "enabled": True})
                adapter = OpnsenseAdapter(cfg)
            elif vendor == "omada":
                cfg = OmadaConfig.model_validate({**body, "enabled": True})
                adapter = OmadaAdapter(cfg)
            elif vendor == "mikrotik":
                cfg = MikrotikDeviceConfig.model_validate(body)
                adapter = MikrotikAdapter(cfg)
            elif vendor == "fritzbox":
                cfg = FritzboxDeviceConfig.model_validate(body)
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

    async def handle_omada_profiles(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "switches": {k: v.to_dict() for k, v in SWITCH_PROFILES.items()},
                "aps": {k: v.to_dict() for k, v in AP_PROFILES.items()},
            }
        )

    async def handle_omada_ports_validate(request: web.Request) -> web.Response:
        body = await request.json()
        model_key = str(body.get("model_key") or "")
        profile = SWITCH_PROFILES.get(model_key)
        if profile is None:
            return web.json_response({"error": f"Unbekanntes Switch-Modell: {model_key}"}, status=400)
        ports = body.get("ports") or []
        return web.json_response(validate_port_plan(profile, ports))

    async def handle_omada_ports_apply(request: web.Request) -> web.Response:
        body = await request.json()
        model_key = str(body.get("model_key") or "")
        switch_mac = str(body.get("switch_mac") or "").strip()
        ports = body.get("ports") or []

        profile = SWITCH_PROFILES.get(model_key)
        if profile is None:
            return web.json_response({"error": f"Unbekanntes Switch-Modell: {model_key}"}, status=400)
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

    app.router.add_get("/", handle_index)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/status", handle_status)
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
    app.router.add_post("/api/test/{vendor}", handle_test_vendor)
    app.router.add_post("/api/import/preview", handle_import_preview)
    app.router.add_post("/api/import/apply", handle_import_apply)
    app.router.add_get("/api/omada/profiles", handle_omada_profiles)
    app.router.add_post("/api/omada/ports/validate", handle_omada_ports_validate)
    app.router.add_post("/api/omada/ports/apply", handle_omada_ports_apply)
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
        site = web.TCPSite(self._runner, self._config.host, self._config.port)
        await site.start()
        logger.info("WebUI & Status API listening on http://%s:%d", self._config.host, self._config.port)

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
