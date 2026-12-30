"""Tests for the embedded WebUI, config hot-reload, and per-device UniFi sync toggles."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot
from unifi_bridge.api import create_web_app
from unifi_bridge.config import BridgeConfig, UnifiConfig
from unifi_bridge.daemon import BridgeDaemon


@pytest.mark.asyncio
async def test_webui_serves_html_and_config_hot_reload(tmp_path: Path) -> None:
    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(inform_url="http://192.168.1.10:8080/inform"),
    )
    daemon = BridgeDaemon(cfg)
    app = create_web_app(daemon)

    async with TestClient(TestServer(app)) as client:
        # 1. WebUI HTML
        resp = await client.get("/")
        assert resp.status == 200
        html = await resp.text()
        assert "Pontaro" in html
        assert "OPNsense" in html
        assert "Omada" in html
        assert "MikroTik" in html

        # 2. Read config
        cfg_resp = await client.get("/api/config")
        assert cfg_resp.status == 200
        data = await cfg_resp.json()
        assert data["unifi"]["inform_url"] == "http://192.168.1.10:8080/inform"

        # 3. Update config via PUT /api/config (persists to config.json + hot-reloads)
        data["unifi"]["inform_url"] = "http://10.0.0.5:8080/inform"
        data["mikrotik"] = [
            {
                "name": "MT-Lab",
                "url": "https://10.0.0.2",
                "username": "admin",
                "password": "secret",
                "role": "switch",
            }
        ]
        put_resp = await client.put("/api/config", json=data)
        assert put_resp.status == 200
        assert (tmp_path / "config.json").exists()
        saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
        assert saved["unifi"]["inform_url"] == "http://10.0.0.5:8080/inform"
        assert saved["mikrotik"][0]["name"] == "MT-Lab"

        # 4. Per-device communication toggle
        mac = "aa:bb:cc:dd:ee:01"
        daemon._snapshots[mac] = DeviceSnapshot(
            vendor="omada",
            device_id=f"omada:{mac}",
            mac=mac,
            name="EAP670",
            ip="10.0.0.21",
            role=DeviceRole.AP,
            unifi_model="U6-Pro",
            firmware_version="1.0.12",
        )
        t1 = await client.post(f"/api/devices/{mac}/toggle", json={"enabled": False})
        assert t1.status == 200
        assert (await t1.json())["communicating"] is False
        assert daemon.is_device_enabled(mac) is False

        st_resp = await client.get("/status")
        st_data = await st_resp.json()
        assert st_data["devices"][0]["communicating"] is False

        t2 = await client.post(f"/api/devices/{mac}/toggle", json={"enabled": True})
        assert t2.status == 200
        assert (await t2.json())["communicating"] is True
        assert daemon.is_device_enabled(mac) is True

        # 5. Version & retrospective changelog chain
        cl_resp = await client.get("/api/changelog")
        assert cl_resp.status == 200
        cl_data = await cl_resp.json()
        builds = [e["build"] for e in reversed(cl_data["entries"])]
        assert builds == list(range(1, len(builds) + 1))
        assert cl_data["app"] == "Pontaro"
        assert cl_data["current"]["display"].startswith("1.41.5 (Build ")

        # 6. i18n.js endpoint serves multilingual dictionary (DE/EN/ES/FR/IT)
        i18n_resp = await client.get("/i18n.js")
        assert i18n_resp.status == 200
        i18n_js = await i18n_resp.text()
        assert "PontaroI18n" in i18n_js
        for code in ('"de"', '"en"', '"es"', '"fr"', '"it"'):
            assert code in i18n_js

        fb_prof_resp = await client.get("/api/fritzbox/profiles")
        assert fb_prof_resp.status == 200
        fb_prof_data = await fb_prof_resp.json()
        assert len(fb_prof_data["models"]) == 25
        assert fb_prof_data["models"]["4690"]["connection_type"] == "Netzwerk"

    await daemon.stop()


@pytest.mark.asyncio
async def test_production_auth_secret_redaction_and_guards(tmp_path: Path) -> None:
    import base64
    from unifi_bridge.config import ApiServerConfig, OpnsenseConfig

    cfg = BridgeConfig(
        database_url="postgresql+asyncpg://user:supersecretdb@postgres:5432/pontaro",
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        api=ApiServerConfig(admin_username="admin", admin_password="hardened-password"),
        unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform", password="unifi-admin-pw"),
        opnsense=OpnsenseConfig(url="https://10.11.0.1", api_key="opn-key", api_secret="opn-super-secret"),
    )
    daemon = BridgeDaemon(cfg)
    app = create_web_app(daemon)
    auth_hdr = {
        "Authorization": "Basic " + base64.b64encode(b"admin:hardened-password").decode("ascii")
    }

    async with TestClient(TestServer(app)) as client:
        # 1. /health stays open for Docker healthchecks without auth
        health = await client.get("/health")
        assert health.status == 200
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["X-Content-Type-Options"] == "nosniff"

        # 2. Protected endpoints reject unauthenticated requests
        assert (await client.get("/")).status == 401
        assert (await client.get("/api/config")).status == 401

        # 3. Authenticated GET /api/config redacts secrets and omits database_url
        cfg_resp = await client.get("/api/config", headers=auth_hdr)
        assert cfg_resp.status == 200
        assert cfg_resp.headers["Cache-Control"] == "no-store"
        redacted = await cfg_resp.json()
        assert "database_url" not in redacted
        assert redacted["opnsense"]["api_secret"] == "__REDACTED__"
        assert redacted["unifi"]["password"] == "__REDACTED__"

        # 4. PUT /api/config preserves redacted secrets and database_url
        redacted["opnsense"]["name"] = "OPNsense-Hardened"
        put_resp = await client.put("/api/config", json=redacted, headers=auth_hdr)
        assert put_resp.status == 200
        assert daemon.config.opnsense is not None
        assert daemon.config.opnsense.api_secret == "opn-super-secret"
        assert daemon.config.database_url == "postgresql+asyncpg://user:supersecretdb@postgres:5432/pontaro"

        # 5. MikroTik switch rejected on Omada apply endpoint, allowed on validate
        val_resp = await client.post(
            "/api/omada/ports/validate",
            json={"model_key": "CRS326-24G-2S+RM", "ports": []},
            headers=auth_hdr,
        )
        assert val_resp.status == 200
        apply_resp = await client.post(
            "/api/omada/ports/apply",
            json={"model_key": "CRS326-24G-2S+RM", "switch_mac": "48:a9:8a:11:22:33", "ports": []},
            headers=auth_hdr,
        )
        assert apply_resp.status == 400

    await daemon.stop()


@pytest.mark.asyncio
async def test_v1351_production_stability_fixes(tmp_path: Path) -> None:
    """Verify webhook URL redaction/restore, 400 JSON errors on invalid inputs, and daemon cache TTL pruning."""
    import time
    from unifi_bridge.config import AlertConfig

    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(inform_url="http://10.11.0.251:8080/inform"),
        alerts=AlertConfig(enabled=True, webhook_url="https://discord.com/api/webhooks/12345/super-secret-token"),
    )
    daemon = BridgeDaemon(cfg)
    app = create_web_app(daemon)

    async with TestClient(TestServer(app)) as client:
        # 1. alerts.webhook_url is redacted on GET and preserved on PUT
        get_resp = await client.get("/api/config")
        assert get_resp.status == 200
        redacted = await get_resp.json()
        assert redacted["alerts"]["webhook_url"] == "__REDACTED__"

        put_resp = await client.put("/api/config", json=redacted)
        assert put_resp.status == 200
        assert daemon.config.alerts.webhook_url == "https://discord.com/api/webhooks/12345/super-secret-token"

        # 2. Invalid MAC / port_idx / broken JSON return clean 400 JSON instead of 500
        bad_mac_resp = await client.post("/api/devices/not-a-mac/locate", json={"enabled": True})
        assert bad_mac_resp.status == 400
        assert "error" in (await bad_mac_resp.json())

        bad_port_resp = await client.post("/api/devices/aa:bb:cc:dd:ee:01/ports/abc/power-cycle")
        assert bad_port_resp.status == 400
        assert "error" in (await bad_port_resp.json())

        bad_json_resp = await client.post(
            "/api/omada/ports/validate",
            data="{broken-json",
            headers={"Content-Type": "application/json"},
        )
        assert bad_json_resp.status == 400
        assert "error" in (await bad_json_resp.json())

        bad_client_resp = await client.post(
            "/api/clients/invalid-mac/kick",
            json={"device_mac": "aa:bb:cc:dd:ee:01"},
        )
        assert bad_client_resp.status == 400

    # 3. Daemon cache TTL pruning evicts stale entries and keeps fresh ones
    now = time.monotonic()
    daemon._client_counters[("aa:bb:cc:dd:ee:01", "11:22:33:44:55:66")] = (now - 7200.0, 100, 200)
    daemon._client_counters[("aa:bb:cc:dd:ee:01", "11:22:33:44:55:77")] = (now - 10.0, 300, 400)
    daemon._port_counters[("aa:bb:cc:dd:ee:01", 1)] = (now - 7200.0, 1, 2, 3, 4)
    daemon._alert_last_sent["sfp_rx_fault:old"] = now - 90000.0
    daemon._alert_last_sent["sfp_rx_fault:fresh"] = now - 60.0

    pruned = daemon._prune_stale_caches(now)
    assert pruned == 3
    assert ("aa:bb:cc:dd:ee:01", "11:22:33:44:55:66") not in daemon._client_counters
    assert ("aa:bb:cc:dd:ee:01", "11:22:33:44:55:77") in daemon._client_counters
    assert ("aa:bb:cc:dd:ee:01", 1) not in daemon._port_counters
    assert "sfp_rx_fault:old" not in daemon._alert_last_sent
    assert "sfp_rx_fault:fresh" in daemon._alert_last_sent

    await daemon.stop()


@pytest.mark.asyncio
async def test_v1370_production_guardrails(tmp_path: Path) -> None:
    """Verify Safe-Mode, Poll Grace-Period, Staged Rollout, and rotating auto-backups."""
    from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot, PortInfo, VendorAdapter
    from unifi_bridge.daemon import ManagedAdapter
    from unifi_bridge.protocol.client import ControllerCommand

    class FakeLiveAdapter(VendorAdapter):
        def __init__(self) -> None:
            self.fail_polls = False
            self.port_toggles: list[tuple[int, bool]] = []

        async def poll_all(self) -> list[DeviceSnapshot]:
            if self.fail_polls:
                raise RuntimeError("transient API timeout")
            return [
                DeviceSnapshot(
                    vendor="mikrotik",
                    device_id="mt:1",
                    mac="48:a9:8a:11:22:33",
                    name="CRS317-Core",
                    ip="10.11.0.2",
                    role=DeviceRole.SWITCH,
                    unifi_model="US16P150",
                    firmware_version="7.16",
                    ports=[PortInfo(port_idx=1, name="sfp-sfpplus1", up=True, enable=True, rx_bytes_r=5000.0)],
                )
            ]

        async def set_port_enabled(self, snapshot: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
            self.port_toggles.append((port_idx, enabled))
            return True

        async def reboot_device(self, snapshot: DeviceSnapshot) -> bool:
            return True

        async def close(self) -> None:
            return None

    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(
            inform_url="http://10.11.0.251:8080/inform",
            allow_unifi_provisioning=False,  # Safe-Mode ON
            poll_grace_failures=2,
            staged_rollout=True,
            auto_backup_keep=3,
        ),
    )
    daemon = BridgeDaemon(cfg)
    adapter = FakeLiveAdapter()
    managed = ManagedAdapter(name="mikrotik:CRS317", adapter=adapter, poll_interval=15)

    # Mock inform_client.send_inform to count heartbeats without network
    inform_calls: list[float] = []

    async def fake_send_inform(snap: DeviceSnapshot) -> list[ControllerCommand]:
        inform_calls.append(snap.ports[0].rx_bytes_r if snap.ports else -1.0)
        return []

    daemon.inform_client.send_inform = fake_send_inform  # type: ignore[method-assign]

    # 1. Staged Rollout pauses newly discovered unadopted device
    count = await daemon._sync_adapter_once(managed)
    assert count == 1
    assert "48:a9:8a:11:22:33" in daemon.config.disabled_macs
    assert len(inform_calls) == 0  # paused until explicitly enabled

    # Enable device for UniFi sync
    await daemon.set_device_enabled("48:a9:8a:11:22:33", True)
    assert len(inform_calls) == 1

    # 2. Safe-Mode blocks automatic UniFi system_cfg port overrides
    snap = daemon._snapshots["48:a9:8a:11:22:33"]
    await daemon._dispatch_command(
        ControllerCommand(cmd_type="setparam", params={"system_cfg": "switch.port.1.status=disabled\n"}),
        snap,
        adapter,
    )
    assert adapter.port_toggles == []  # blocked by Safe-Mode!

    # 3. Poll Grace-Period buffers up to 2 transient failures with zeroed rates, fails on 3rd
    adapter.fail_polls = True
    assert await daemon._sync_adapter_once(managed) == 1  # failure 1/2 buffered
    assert inform_calls[-1] == 0.0  # delta rate zeroed during grace-period
    assert await daemon._sync_adapter_once(managed) == 1  # failure 2/2 buffered
    with pytest.raises(RuntimeError, match="transient API timeout"):
        await daemon._sync_adapter_once(managed)  # failure 3 > grace(2)

    # 4. Rotating auto-backups via API endpoints
    app = create_web_app(daemon)
    async with TestClient(TestServer(app)) as client:
        r1 = await client.post("/api/backups/now")
        assert r1.status == 200
        d1 = await r1.json()
        assert d1["ok"] is True
        r2 = await client.get("/api/backups")
        assert r2.status == 200
        d2 = await r2.json()
        assert d2["keep"] == 3
        assert len(d2["backups"]) >= 1

        st = await (await client.get("/status")).json()
        assert st["guardrails"]["safe_mode"] is True
        assert st["guardrails"]["poll_grace_failures"] == 2
        assert st["guardrails"]["staged_rollout"] is True

    await daemon.stop()


@pytest.mark.asyncio
async def test_v1371_configurable_ip_allowlist_and_proxy_headers(tmp_path: Path) -> None:
    """Verify multi-CIDR IP allowlist (primary VLAN + alternative ranges) via X-Forwarded-For behind NPM."""
    from unifi_bridge.config import ApiServerConfig

    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(inform_url="http://10.11.0.251:8080/inform"),
        api=ApiServerConfig(
            allowed_cidrs=["10.11.0.0/24", "192.168.178.0/24", "10.8.0.0/24"],
            trust_proxy_headers=True,
        ),
    )
    daemon = BridgeDaemon(cfg)
    app = create_web_app(daemon)

    async with TestClient(TestServer(app)) as client:
        # 1. Primary management VLAN allowed via X-Forwarded-For
        r_mgmt = await client.get("/status", headers={"X-Forwarded-For": "10.11.0.80"})
        assert r_mgmt.status == 200
        st = await r_mgmt.json()
        assert st["security"]["ip_allowlist_enabled"] is True
        assert st["security"]["allowed_cidrs_count"] == 3

        # 2. Alternative VPN / home range allowed
        r_alt = await client.get("/status", headers={"X-Forwarded-For": "10.8.0.42, 172.18.0.2"})
        assert r_alt.status == 200

        # 3. Foreign IP blocked with 403 JSON
        r_denied = await client.get("/status", headers={"X-Forwarded-For": "203.0.113.55"})
        assert r_denied.status == 403
        assert "Zugriff verweigert" in (await r_denied.json())["error"]

        # 4. /health stays open even for foreign IP (Docker healthchecks)
        r_health = await client.get("/health", headers={"X-Forwarded-For": "203.0.113.55"})
        assert r_health.status == 200

    # 5. Bare IP URLs auto-prefix https://
    from unifi_bridge.config import OpnsenseConfig
    opn = OpnsenseConfig(url="10.11.0.1", api_key="k", api_secret="s")
    assert opn.url == "https://10.11.0.1"

    # 6. UniFi firmware version alignment (default reference + auto-learned override)
    from unifi_bridge.protocol.payload import build_inform_payload
    from unifi_bridge.protocol.state import DeviceAdoptState

    gw_snap = DeviceSnapshot(
        vendor="opnsense",
        device_id="opn:1",
        mac="00:0c:29:5b:49:06",
        name="OPNsense-GW",
        ip="10.11.0.1",
        role=DeviceRole.GATEWAY,
        unifi_model="UXGPRO",
        firmware_version="26.7.11",
    )
    st = DeviceAdoptState(mac=gw_snap.mac, adopted=True)
    p_aligned = build_inform_payload(gw_snap, st, "http://10.11.0.251:8080/inform", align_unifi_firmware_version=True)
    assert p_aligned["version"] == "1.13.8"
    p_learned = build_inform_payload(
        gw_snap,
        st,
        "http://10.11.0.251:8080/inform",
        align_unifi_firmware_version=True,
        learned_model_versions={"UXGPRO": "4.0.20"},
    )
    assert p_learned["version"] == "4.0.20"
    p_raw = build_inform_payload(gw_snap, st, "http://10.11.0.251:8080/inform", align_unifi_firmware_version=False)
    assert p_raw["version"] == "26.7.11"

    # 7. WAN ISP / GeoIP attribution in Inform payload (WAN + WAN2)
    from unifi_bridge.adapters.base import WanGeoInfo
    gw_snap.wan_geo_info = {
        "WAN": WanGeoInfo(address="80.150.1.1", isp_name="Deutsche Telekom AG", asn=3320, country_code="DE"),
        "WAN2": WanGeoInfo(address="77.10.1.1", isp_name="O2 Deutschland", asn=6805, country_code="DE"),
    }
    p_geo = build_inform_payload(gw_snap, st, "http://10.11.0.251:8080/inform")
    assert p_geo["active_geo_info"]["WAN"]["isp_name"] == "Deutsche Telekom AG"
    assert p_geo["active_geo_info"]["WAN"]["asn"] == 3320
    assert p_geo["active_geo_info"]["WAN2"]["isp_name"] == "O2 Deutschland"
    assert p_geo["active_geo_info"]["WAN2"]["asn"] == 6805

    # 8. FRITZ!Box persistence across DB save/reload + empty-password preservation
    from unifi_bridge.config import FritzboxDeviceConfig
    from unifi_bridge.db import Database
    db_file = tmp_path / "persist_test.db"
    db = Database(f"sqlite+aiosqlite:///{db_file}")
    await db.init_schema()
    persist_cfg = BridgeConfig(
        state_file=str(tmp_path / "s2.json"),
        runtime_config_file=str(tmp_path / "c2.json"),
        unifi=UnifiConfig(inform_url="http://10.11.0.251:8080/inform"),
        fritzbox=[
            FritzboxDeviceConfig(
                name="5690 Pro",
                url="https://10.0.0.1:49443",
                username="fritz0437",
                password="top-secret-fb-password",
                role="ap",
                mirror_to_gateway_wan="wan1",
                mirror_ip_families="both",
                model_hint="5690 Pro",
            )
        ],
    )
    await db.save_config(persist_cfg)
    reloaded = await db.load_config()
    assert reloaded is not None
    assert len(reloaded.fritzbox) == 1
    assert reloaded.fritzbox[0].name == "5690 Pro"
    assert reloaded.fritzbox[0].password == "top-secret-fb-password"
    assert reloaded.fritzbox[0].mirror_to_gateway_wan == "wan1"
    await db.close()

    await daemon.stop()
