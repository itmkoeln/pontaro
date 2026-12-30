"""Tests for Paket A (Graphs/Health), Paket B (Power-Cycle/Locate/FRITZ!Box Block), and Paket C (Port/Rate-Limit)."""

from __future__ import annotations

import json
import time
import httpx
import pytest

from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot, PortInfo
from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.config import (
    BridgeConfig,
    FritzboxDeviceConfig,
    MikrotikDeviceConfig,
    OmadaConfig,
    UnifiConfig,
)
from unifi_bridge.daemon import BridgeDaemon
from unifi_bridge.protocol.client import ControllerCommand
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import DeviceAdoptState


@pytest.mark.asyncio
async def test_paket_a_b_c_mikrotik_health_powercycle_locate_port_and_ratelimit() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, path, body))
        if path == "/rest/system/resource":
            return httpx.Response(200, json={"board-name": "CRS317-1G-16S+RM", "version": "7.18", "uptime": "2d"})
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "CRS317-Core"})
        if path == "/rest/system/health":
            return httpx.Response(
                200,
                json=[
                    {"name": "cpu-temperature", "value": "46"},
                    {"name": "sfp-temperature", "value": "51"},
                    {"name": "fan1-speed", "value": "4000"},
                    {"name": "power-consumption", "value": "28.5"},
                    {"name": "voltage", "value": "24.1"},
                ],
            )
        if path == "/rest/interface":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "ether1",
                        "type": "ether",
                        "mac-address": "D4:01:C3:11:22:01",
                        "running": "true",
                        "disabled": "false",
                        "rx-byte": "5000000",
                        "tx-byte": "2000000",
                        "rx-packet": "4000",
                        "tx-packet": "2000",
                    }
                ],
            )
        if path == "/rest/interface/ethernet/poe":
            return httpx.Response(200, json=[{".id": "*1", "name": "ether1", "poe-out": "auto-on"}])
        if path == "/rest/queue/simple" and request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={})

    cfg = MikrotikDeviceConfig(name="CRS317-Core", url="https://10.11.0.2", username="admin", password="pw")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = MikrotikAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        snap = snaps[0]

        # Paket A: full hardware health (temps, fan, watt)
        assert snap.sys_stats.temperature_c == 46.0
        assert snap.sys_stats.fan_level == 50  # 4000 RPM / 80
        assert snap.sys_stats.power_consumption_w == 28.5
        assert len(snap.sys_stats.temperatures) == 2

        payload = build_inform_payload(snap, DeviceAdoptState(mac=snap.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert payload["has_fan"] is True
        assert payload["fan_level"] == 50
        assert payload["total_used_power"] == 28.5
        assert len(payload["temps"]) == 2

        # Paket B: power-cycle & locate
        assert await adapter.power_cycle_port(snap, 1) is True
        assert any(p == "/rest/interface/ethernet/poe/power-cycle" for _, p, _ in calls)
        assert await adapter.set_locate(snap, True) is True
        assert any(p == "/rest/blink" for _, p, _ in calls)

        # Paket C: port disable & client rate-limit (Simple Queue)
        assert await adapter.set_port_enabled(snap, 1, False) is True
        assert any(m == "PATCH" and p == "/rest/interface/ethernet/ether1" and b == {"disabled": "true"} for m, p, b in calls)
        assert await adapter.set_client_rate_limit(snap, "aa:bb:cc:dd:ee:01", down_kbps=50000, up_kbps=10000, client_ip="10.11.0.50") is True
        assert any(m == "PUT" and p == "/rest/queue/simple" and b and b["max-limit"] == "10000k/50000k" for m, p, b in calls)


@pytest.mark.asyncio
async def test_paket_a_b_c_omada_rf_airtime_locate_and_ratelimit() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, path, body))
        if path == "/openapi/authorize/token":
            return httpx.Response(200, json={"errorCode": 0, "result": {"accessToken": "tok", "expiresIn": 3600}})
        if path.endswith("/devices"):
            return httpx.Response(
                200,
                json={
                    "errorCode": 0,
                    "result": {
                        "data": [
                            {
                                "mac": "E4-C3-2A-55-66-01",
                                "name": "EAP773-Office",
                                "model": "EAP773",
                                "type": "ap",
                                "ip": "10.11.0.20",
                                "firmwareVersion": "1.1.0",
                                "statusCategory": 1,
                                "satisfaction": 97,
                                "wp5g": {"channelUtil": 24, "txUtilization": 11, "rxUtilization": 8, "txRetries": 42, "noise": -93},
                            }
                        ]
                    },
                },
            )
        if path.endswith("/clients"):
            return httpx.Response(200, json={"errorCode": 0, "result": {"data": []}})
        return httpx.Response(200, json={"errorCode": 0, "result": {}})

    cfg = OmadaConfig(
        enabled=True,
        url="https://10.11.0.30:8043",
        omadac_id="omada1",
        site_id="site1",
        auth_mode="openapi",
        client_id="cid",
        client_secret="csec",
    )
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = OmadaAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        ap = snaps[0]
        assert ap.vaps[0].cu_total == 24
        assert ap.vaps[0].cu_self_tx == 11
        assert ap.vaps[0].cu_self_rx == 8
        assert ap.vaps[0].tx_retries == 42
        assert ap.vaps[0].satisfaction == 97

        payload = build_inform_payload(ap, DeviceAdoptState(mac=ap.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert payload["radio_table"][0]["cu_total"] == 24
        assert payload["vap_table"][0]["tx_retries"] == 42

        assert await adapter.set_locate(ap, True) is True
        assert any(p.endswith("/devices/E4-C3-2A-55-66-01/locate") for _, p, _ in calls)
        assert await adapter.set_client_rate_limit(ap, "11:22:33:44:55:66", down_kbps=25000, up_kbps=5000) is True
        assert any(m == "PATCH" and p.endswith("/clients/11-22-33-44-55-66") for m, p, _ in calls)


@pytest.mark.asyncio
async def test_paket_b_fritzbox_hostfilter_block_and_unblock() -> None:
    soap_actions: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        action = request.headers.get("SoapAction", "").strip('"')
        body_text = request.content.decode("utf-8")
        soap_actions.append((action, body_text))
        return httpx.Response(
            200,
            content=b'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:Resp xmlns:u="urn:test:1"/></s:Body></s:Envelope>',
        )

    cfg = FritzboxDeviceConfig(name="FRITZ!Box 5690 Pro", url="https://10.0.0.1:49443", username="fb", password="pw")
    snap = DeviceSnapshot(
        vendor="fritzbox",
        device_id="fritzbox:aa:bb:cc:11:22:33",
        mac="aa:bb:cc:11:22:33",
        name="FRITZ!Box 5690 Pro",
        ip="10.0.0.1",
        role=DeviceRole.GATEWAY,
        unifi_model="UXGPRO",
        firmware_version="8.02",
    )
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = FritzboxAdapter(cfg, http_client=http)
        assert await adapter.block_client(snap, "11:22:33:44:55:66", client_ip="10.0.0.99") is True
        assert await adapter.unblock_client(snap, "11:22:33:44:55:66", client_ip="10.0.0.99") is True
        assert any("DisallowWANAccessByIP" in a and "<NewDisallow>1</NewDisallow>" in b for a, b in soap_actions)
        assert any("DisallowWANAccessByIP" in a and "<NewDisallow>0</NewDisallow>" in b for a, b in soap_actions)


@pytest.mark.asyncio
async def test_daemon_port_rates_and_setparam_port_overrides() -> None:
    daemon = BridgeDaemon(BridgeConfig(unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform")))
    sw_mac = "a8:42:a1:33:44:01"

    def _sw(rx: int, tx: int) -> DeviceSnapshot:
        return DeviceSnapshot(
            vendor="omada",
            device_id=f"omada:{sw_mac}",
            mac=sw_mac,
            name="SG3428MP",
            ip="10.11.0.3",
            role=DeviceRole.SWITCH,
            unifi_model="USW-Pro-HD-24-POE",
            firmware_version="1.20.0",
            ports=[PortInfo(port_idx=4, name="Port 4", up=True, enable=True, poe_capable=True, poe_enable=True, rx_bytes=rx, tx_bytes=tx)],
        )

    daemon._update_client_rates([_sw(1_000_000, 500_000)])
    daemon._port_counters[(sw_mac, 4)] = (time.monotonic() - 10.0, 1_000_000, 500_000, 0, 0)
    s2 = _sw(3_000_000, 1_500_000)
    daemon._update_client_rates([s2])
    payload = build_inform_payload(s2, DeviceAdoptState(mac=sw_mac, adopted=True), "http://10.11.0.10:8080/inform")
    assert 180_000 <= payload["port_table"][0]["rx_bytes-r"] <= 220_000
    assert 90_000 <= payload["port_table"][0]["tx_bytes-r"] <= 110_000

    # Verify UniFi system_cfg port overrides trigger adapter.set_port_enabled / set_port_poe
    applied: list[tuple[str, int, bool]] = []

    class _SpyAdapter:
        async def set_port_enabled(self, _d, idx: int, en: bool) -> bool:
            applied.append(("port", idx, en))
            return True

        async def set_port_poe(self, _d, idx: int, en: bool) -> bool:
            applied.append(("poe", idx, en))
            return True

    await daemon._apply_unifi_port_overrides(
        "switch.port.4.status=disabled\nswitch.port.4.poe=off\n",
        s2,
        _SpyAdapter(),  # type: ignore[arg-type]
    )
    assert ("port", 4, False) in applied
    assert ("poe", 4, False) in applied
