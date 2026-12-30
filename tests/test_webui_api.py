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
        assert cl_data["current"]["display"].startswith("1.27.0 (Build ")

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
