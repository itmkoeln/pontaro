"""Tests for device config extraction, UniFi diffing, and real UniFi Controller import."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.config import BridgeConfig, MikrotikDeviceConfig, UnifiConfig
from unifi_bridge.db import Database
from unifi_bridge.importer import (
    annotate_diff_with_unifi,
    apply_import,
    extract_mikrotik_config,
)
from unifi_bridge.protocol.controller_api import UnifiControllerApiClient


@pytest.mark.asyncio
async def test_mikrotik_extract_diff_and_unifi_import(tmp_path: Path) -> None:
    # 1. Mock RouterOS REST API for extraction
    def mt_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/rest/system/resource":
            return httpx.Response(200, json={"uptime": "1d", "version": "7.16", "cpu-load": "4", "total-memory": "268435456", "free-memory": "134217728"})
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "MT-Office"})
        if path == "/rest/interface":
            return httpx.Response(200, json=[{"name": "bridge", "type": "bridge", "mac-address": "48:A9:8A:99:88:77", "running": "true", "disabled": "false"}])
        if path == "/rest/interface/vlan":
            return httpx.Response(200, json=[
                {"name": "VLAN20-IoT", "vlan-id": "20", "disabled": "false"},
                {"name": "VLAN10-Corp", "vlan-id": "10", "disabled": "false"},
            ])
        if path == "/rest/ip/address":
            return httpx.Response(200, json=[{"interface": "VLAN20-IoT", "address": "10.20.0.1/24", "disabled": "false"}])
        if path == "/rest/interface/wifi":
            return httpx.Response(200, json=[{
                "name": "wifi1",
                "configuration.ssid": "Office-WiFi",
                "security.passphrase": "SuperSecret123",
                "datapath.vlan-id": "20",
                "disabled": "false",
                "running": "true",
            }])
        if path == "/rest/ip/dhcp-server/lease":
            return httpx.Response(200, json=[
                {"mac-address": "AA:BB:CC:00:00:99", "address": "10.20.0.50", "host-name": "printer-01", "dynamic": "false", "disabled": "false"},
                {"mac-address": "AA:BB:CC:00:00:88", "address": "10.20.0.51", "host-name": "guest-phone", "dynamic": "true", "disabled": "false"},
            ])
        return httpx.Response(404)

    # 2. Mock UniFi OS Controller Management API
    unifi_writes: list[tuple[str, str, dict]] = []

    def unifi_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/auth/login" and request.method == "POST":
            return httpx.Response(200, json={"unique_id": "admin"}, headers={"X-CSRF-Token": "csrf-xyz"})
        if path == "/proxy/network/api/s/default/rest/networkconf" and request.method == "GET":
            return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": [{"_id": "n1", "name": "VLAN10-Corp", "vlan": 10}]})
        if path == "/proxy/network/api/s/default/rest/wlanconf" and request.method == "GET":
            return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": []})
        if path == "/proxy/network/api/s/default/rest/user" and request.method == "GET":
            return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": []})
        if path == "/proxy/network/api/s/default/stat/device" and request.method == "GET":
            return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": [{"_id": "dev1", "mac": "48:a9:8a:99:88:77", "name": "Old-Name"}]})
        if request.method in ("POST", "PUT"):
            body = json.loads(request.content)
            unifi_writes.append((request.method, path, body))
            return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": [body]})
        return httpx.Response(404)

    mt_cfg = MikrotikDeviceConfig(name="MT-Office", url="https://192.168.1.2", username="admin", password="pw")
    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(
            inform_url="http://192.168.1.10:8080/inform",
            controller_url="https://192.168.1.10",
            username="admin",
            password="secret",
            is_unifi_os="auto",
        ),
        mikrotik=[mt_cfg],
    )

    db = Database(f"sqlite+aiosqlite:///{(tmp_path / 'import.db').as_posix()}")
    await db.init_schema()

    async with httpx.AsyncClient(base_url=mt_cfg.url, transport=httpx.MockTransport(mt_handler)) as mt_http, \
               httpx.AsyncClient(base_url="https://192.168.1.10", transport=httpx.MockTransport(unifi_handler)) as unifi_http:
        mt_adapter = MikrotikAdapter(mt_cfg, http_client=mt_http)
        unifi_api = UnifiControllerApiClient(cfg.unifi, http_client=unifi_http)

        # Extract + Diff
        bundle = await extract_mikrotik_config(cfg, device_index=0, adapter=mt_adapter)
        bundle = await annotate_diff_with_unifi(bundle, cfg, unifi_api=unifi_api)

        assert bundle.unifi_connected is True
        # VLAN10 already exists in UniFi, VLAN20 is new
        vlan10 = next(n for n in bundle.networks if n.vlan_id == 10)
        vlan20 = next(n for n in bundle.networks if n.vlan_id == 20)
        assert vlan10.unifi_status == "exists"
        assert vlan20.unifi_status == "create"
        # Static lease included, dynamic lease excluded
        assert len(bundle.clients) == 1
        assert bundle.clients[0].hostname == "printer-01"
        assert bundle.wlans[0].ssid == "Office-WiFi"
        assert bundle.devices[0].unifi_status == "update"

        # Apply only the new items (VLAN20, Office-WiFi, printer-01, rename device)
        bundle.networks = [vlan20]
        res = await apply_import(cfg, bundle, database=db, unifi_api=unifi_api)
        assert res["imported"] == 4
        assert res["errors"] == 0
        assert len(unifi_writes) == 4
        paths_written = [p for _, p, _ in unifi_writes]
        assert "/proxy/network/api/s/default/rest/networkconf" in paths_written
        assert "/proxy/network/api/s/default/rest/wlanconf" in paths_written
        assert "/proxy/network/api/s/default/rest/user" in paths_written
        assert "/proxy/network/api/s/default/rest/device/dev1" in paths_written

        # Verify audit event recorded in DB
        events = await db.list_events(limit=10)
        assert any(e["event_type"] == "config_import" for e in events)

    await db.close()
