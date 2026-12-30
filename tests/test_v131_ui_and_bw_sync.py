"""Tests for v1.31.0 (Build 37): UniFi Bandwidth Profile Auto-Sync, Clients/Topology APIs, Reboot & Port Toggle."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from unifi_bridge.adapters.base import (
    DeviceRole,
    DeviceSnapshot,
    PortInfo,
    StationInfo,
    UplinkInfo,
    VapInfo,
)
from unifi_bridge.api import create_web_app
from unifi_bridge.config import ApiServerConfig, BridgeConfig, UnifiConfig
from unifi_bridge.daemon import BridgeDaemon


class _SpyAdapter:
    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []

    async def close(self) -> None:
        pass

    async def poll_all(self) -> list[DeviceSnapshot]:
        return []

    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        self.events.append(("reboot", device.mac))
        return True

    async def kick_client(self, device: DeviceSnapshot, client_mac: str) -> bool:
        self.events.append(("kick", client_mac))
        return True

    async def block_client(self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None) -> bool:
        self.events.append(("block", (client_mac, client_ip)))
        return True

    async def unblock_client(self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None) -> bool:
        self.events.append(("unblock", (client_mac, client_ip)))
        return True

    async def set_port_enabled(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        self.events.append(("port_toggle", (port_idx, enabled)))
        return True

    async def set_client_rate_limit(
        self,
        device: DeviceSnapshot,
        client_mac: str,
        *,
        down_kbps: int | None,
        up_kbps: int | None,
        client_ip: str | None = None,
    ) -> bool:
        self.events.append(("rate_limit", (client_mac, down_kbps, up_kbps, client_ip)))
        return True


class _FakeUnifiApi:
    async def list_usergroups(self) -> list[dict[str, Any]]:
        return [{"_id": "grp-guest", "name": "Guest-Limit", "qos_rate_max_down": 25000, "qos_rate_max_up": 5000}]

    async def list_users(self) -> list[dict[str, Any]]:
        return [{"mac": "11:22:33:44:55:66", "usergroup_id": "grp-guest", "fixed_ip": "10.11.0.88"}]

    async def close(self) -> None:
        pass


@pytest.mark.asyncio
async def test_clients_topology_reboot_port_toggle_and_bw_profile_sync(tmp_path: Path) -> None:
    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        api=ApiServerConfig(admin_username="admin", admin_password=None),
        unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform"),
    )
    daemon = BridgeDaemon(cfg)
    spy = _SpyAdapter()

    gw_mac = "00:0c:29:fe:5b:01"
    ap_mac = "e4:c3:2a:55:66:01"
    sta_mac = "11:22:33:44:55:66"

    daemon._snapshots[gw_mac] = DeviceSnapshot(
        vendor="opnsense",
        device_id=f"opnsense:{gw_mac}",
        mac=gw_mac,
        name="OPNsense-GW",
        ip="10.11.0.1",
        role=DeviceRole.GATEWAY,
        unifi_model="UXGPRO",
        firmware_version="25.1",
    )
    daemon._snapshots[ap_mac] = DeviceSnapshot(
        vendor="omada",
        device_id=f"omada:{ap_mac}",
        mac=ap_mac,
        name="EAP773",
        ip="10.11.0.20",
        role=DeviceRole.AP,
        unifi_model="U7-Pro-Max",
        firmware_version="1.1.0",
        ports=[PortInfo(port_idx=1, name="Port 1", up=True, enable=True, speed_mbps=2500)],
        vaps=[VapInfo(essid="Office", bssid=ap_mac, stations=[StationInfo(mac=sta_mac, ip="10.11.0.88", hostname="laptop")])],
        uplink=UplinkInfo(uplink_mac=gw_mac, uplink_remote_port=1, local_port_idx=1, speed_mbps=2500),
    )
    daemon._owner_by_mac[gw_mac] = spy  # type: ignore[assignment]
    daemon._owner_by_mac[ap_mac] = spy  # type: ignore[assignment]

    # 1. UniFi Bandwidth Profile Auto-Sync
    sync_res = await daemon.sync_unifi_bandwidth_profiles(unifi_api=_FakeUnifiApi())  # type: ignore[arg-type]
    assert sync_res["profiles_found"] == 1
    assert sync_res["applied_count"] == 1
    assert ("rate_limit", (sta_mac, 25000, 5000, "10.11.0.88")) in spy.events

    app = create_web_app(daemon)
    async with TestClient(TestServer(app)) as client:
        # 2. Clients API + Kick/Block/Rate-Limit
        c_resp = await client.get("/api/clients")
        assert c_resp.status == 200
        clients = (await c_resp.json())["clients"]
        assert len(clients) == 1
        assert clients[0]["mac"] == sta_mac

        assert (await client.post(f"/api/clients/{sta_mac}/kick", json={"device_mac": ap_mac})).status == 200
        assert (await client.post(f"/api/clients/{sta_mac}/block", json={"device_mac": ap_mac, "ip": "10.11.0.88", "blocked": True})).status == 200
        assert (await client.post(f"/api/clients/{sta_mac}/rate-limit", json={"device_mac": ap_mac, "ip": "10.11.0.88", "down_kbps": 10000, "up_kbps": 2000})).status == 200

        # 3. Topology API
        t_resp = await client.get("/api/topology")
        assert t_resp.status == 200
        topo = await t_resp.json()
        assert len(topo["nodes"]) == 2
        assert len(topo["edges"]) == 1
        assert topo["edges"][0]["source"] == gw_mac
        assert topo["edges"][0]["target"] == ap_mac

        # 4. Reboot & Port Toggle
        assert (await client.post(f"/api/devices/{ap_mac}/reboot")).status == 200
        assert (await client.post(f"/api/devices/{ap_mac}/ports/1/toggle", json={"enabled": False})).status == 200

        # 5. Security indicator in /status
        st_data = await (await client.get("/status")).json()
        assert st_data["security"] == {
            "auth_enabled": False,
            "tls_enabled": False,
            "ip_allowlist_enabled": False,
            "allowed_cidrs_count": 0,
        }

    assert ("kick", sta_mac) in spy.events
    assert ("block", (sta_mac, "10.11.0.88")) in spy.events
    assert ("reboot", ap_mac) in spy.events
    assert ("port_toggle", (1, False)) in spy.events

    await daemon.stop()
