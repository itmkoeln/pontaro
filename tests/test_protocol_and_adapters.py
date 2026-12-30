"""Tests for OPNsense, Omada OpenAPI, and MikroTik RouterOS REST adapters."""

from __future__ import annotations

import json

import httpx
import pytest

from unifi_bridge.adapters.base import DeviceRole
from unifi_bridge.adapters.mikrotik import MikrotikAdapter, parse_routeros_uptime
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.config import MikrotikDeviceConfig, OmadaConfig, OpnsenseConfig


@pytest.mark.asyncio
async def test_opnsense_adapter_poll_and_actions() -> None:
    actions_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/diagnostics/system/systemTime":
            return httpx.Response(200, json={"uptime": "5 days, 02:30:10", "loadavg": "0.15, 0.12, 0.10"})
        if path == "/api/diagnostics/system/systemResources":
            return httpx.Response(200, json={"memory": {"total": 8589934592, "used": 2147483648}, "cpu": {"used": 14.2}})
        if path == "/api/core/firmware/info":
            return httpx.Response(200, json={"product_version": "25.1.3"})
        if path == "/api/diagnostics/interface/getInterfaceConfig":
            return httpx.Response(
                200,
                json={
                    "wan": {
                        "description": "WAN",
                        "device": "igc0",
                        "macaddr": "00:e0:4c:68:00:01",
                        "status": "up",
                        "media": "1000baseT <full-duplex>",
                        "ipv4": [{"ipaddr": "198.51.100.25", "subnetbits": 24}],
                    },
                    "lan": {
                        "description": "LAN",
                        "device": "igc1",
                        "macaddr": "00:e0:4c:68:00:02",
                        "status": "up",
                        "media": "2500Base-T <full-duplex>",
                        "ipv4": [{"ipaddr": "192.168.1.1", "subnetbits": 24}],
                    },
                },
            )
        if path == "/api/diagnostics/interface/getInterfaceStatistics":
            return httpx.Response(
                200,
                json={
                    "statistics": {
                        "[igc0]": {"received-bytes": 900000, "sent-bytes": 450000, "received-packets": 1200, "sent-packets": 800}
                    }
                },
            )
        if path == "/api/diagnostics/interface/getArp":
            return httpx.Response(
                200,
                json=[{"mac": "aa:bb:cc:11:22:33", "ip": "192.168.1.42", "intf_description": "LAN"}],
            )
        if path == "/api/dhcpv4/leases/searchLease":
            return httpx.Response(
                200,
                json={"rows": [{"mac": "aa:bb:cc:11:22:33", "hostname": "nas-01"}]},
            )
        if path == "/api/firewall/alias_util/add/unifi_bridge_blocked":
            body = json.loads(request.content)
            actions_called.append(f"block:{body['address']}")
            return httpx.Response(200, json={"status": "done"})
        if path == "/api/firewall/filter/apply":
            actions_called.append("apply")
            return httpx.Response(200, json={"status": "OK"})
        if path == "/api/core/firmware/reboot":
            actions_called.append("reboot")
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(404)

    cfg = OpnsenseConfig(url="https://192.168.1.1", api_key="k", api_secret="s")
    async with httpx.AsyncClient(base_url="https://192.168.1.1", transport=httpx.MockTransport(handler)) as http:
        adapter = OpnsenseAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 1
        gw = snaps[0]
        assert gw.role == DeviceRole.GATEWAY
        assert gw.mac == "00:e0:4c:68:00:02"
        assert gw.firmware_version == "25.1.3"
        assert gw.uptime_seconds == 5 * 86400 + 2 * 3600 + 30 * 60 + 10
        assert len(gw.interfaces) == 2
        assert gw.arp_table[0].hostname == "nas-01"

        assert await adapter.block_client(gw, "aa:bb:cc:11:22:33") is True
        assert await adapter.reboot_device(gw) is True
        assert actions_called == ["block:192.168.1.42", "apply", "reboot"]


@pytest.mark.asyncio
async def test_omada_adapter_openapi_poll_and_actions() -> None:
    actions_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/openapi/authorize/token":
            return httpx.Response(
                200,
                json={
                    "errorCode": 0,
                    "result": {"accessToken": "tok-123", "refreshToken": "ref-456", "expiresIn": 7200},
                },
            )
        assert request.headers.get("Authorization") == "AccessToken=tok-123"
        if path == "/openapi/v1/omada1/sites/site1/devices":
            return httpx.Response(
                200,
                json={
                    "errorCode": 0,
                    "result": {
                        "totalRows": 2,
                        "data": [
                            {
                                "mac": "AA-BB-CC-00-01-01",
                                "name": "EAP670-OG",
                                "type": "ap",
                                "ip": "192.168.1.21",
                                "firmwareVersion": "1.0.12",
                                "cpuUtil": 15,
                                "memUtil": 38,
                                "uptimeLong": 86400,
                                "statusCategory": 1,
                            },
                            {
                                "mac": "AA-BB-CC-00-01-02",
                                "name": "SG2210MP",
                                "type": "switch",
                                "ip": "192.168.1.22",
                                "firmwareVersion": "1.2.0",
                                "cpuUtil": 8,
                                "memUtil": 25,
                                "uptimeLong": 172800,
                                "statusCategory": 1,
                                "portList": [
                                    {"port": 1, "name": "Port 1", "linkStatus": 1, "linkSpeed": 3, "rx": 5000, "tx": 4000, "poe": True}
                                ],
                            },
                        ],
                    },
                },
            )
        if path == "/openapi/v1/omada1/sites/site1/clients":
            return httpx.Response(
                200,
                json={
                    "errorCode": 0,
                    "result": {
                        "totalRows": 2,
                        "data": [
                            {
                                "mac": "10-20-30-40-50-60",
                                "ip": "192.168.1.101",
                                "hostName": "iphone",
                                "wireless": True,
                                "apMac": "AA-BB-CC-00-01-01",
                                "ssid": "HomeWiFi",
                                "radioId": 1,
                                "channel": 44,
                                "signalLevel": -58,
                                "trafficDown": 123456,
                                "trafficUp": 65432,
                            },
                            {
                                "mac": "10-20-30-40-50-61",
                                "ip": "192.168.1.102",
                                "hostName": "server",
                                "wireless": False,
                                "switchMac": "AA-BB-CC-00-01-02",
                                "port": 1,
                                "vid": 10,
                            },
                        ],
                    },
                },
            )
        if path == "/openapi/v1/omada1/sites/site1/poe-ports":
            return httpx.Response(
                200,
                json={"errorCode": 0, "result": [{"mac": "AA-BB-CC-00-01-02", "port": 1, "poeMode": 1, "power": 11.4}]},
            )
        if path.endswith("/reboot") or path.endswith("/reconnect") or path.endswith("/block"):
            actions_called.append(path)
            return httpx.Response(200, json={"errorCode": 0, "result": {}})
        return httpx.Response(404)

    cfg = OmadaConfig(
        url="https://192.168.1.20:8043",
        omadac_id="omada1",
        site_id="site1",
        auth_mode="openapi",
        client_id="cid",
        client_secret="csec",
    )
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = OmadaAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 2

        ap = next(s for s in snaps if s.role == DeviceRole.AP)
        sw = next(s for s in snaps if s.role == DeviceRole.SWITCH)
        assert ap.vaps[0].essid == "HomeWiFi"
        assert ap.vaps[0].stations[0].mac == "10:20:30:40:50:60"
        assert sw.ports[0].poe_power_w == pytest.approx(11.4)
        assert sw.ports[0].mac_table[0]["mac"] == "10:20:30:40:50:61"

        assert await adapter.reboot_device(ap) is True
        assert await adapter.kick_client(ap, "10:20:30:40:50:60") is True
        assert await adapter.block_client(ap, "10:20:30:40:50:60") is True
        assert len(actions_called) == 3


@pytest.mark.asyncio
async def test_mikrotik_adapter_poll_and_actions() -> None:
    assert parse_routeros_uptime("2w3d4h5m6s") == 2 * 604800 + 3 * 86400 + 4 * 3600 + 5 * 60 + 6
    actions_called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/rest/system/resource":
            return httpx.Response(
                200,
                json={
                    "uptime": "1d2h3m4s",
                    "version": "7.16.2 (stable)",
                    "board-name": "CRS328-24P-4S+",
                    "cpu-load": "9",
                    "total-memory": "536870912",
                    "free-memory": "402653184",
                },
            )
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "CRS328-Core"})
        if path == "/rest/system/health":
            return httpx.Response(200, json=[{"name": "cpu-temperature", "value": "43"}])
        if path == "/rest/interface":
            return httpx.Response(
                200,
                json=[
                    {"name": "bridge", "type": "bridge", "mac-address": "48:A9:8A:11:22:33", "running": "true", "disabled": "false"},
                    {
                        "name": "ether1",
                        "type": "ether",
                        "mac-address": "48:A9:8A:11:22:34",
                        "running": "true",
                        "disabled": "false",
                        "rx-byte": "100000",
                        "tx-byte": "200000",
                    },
                ],
            )
        if path == "/rest/interface/ethernet":
            return httpx.Response(200, json=[{"name": "ether1", "speed": "1Gbps", "full-duplex": "true"}])
        if path == "/rest/interface/ethernet/poe":
            return httpx.Response(
                200,
                json=[{".id": "*1", "name": "ether1", "poe-out": "auto-on", "poe-out-power": "8.2", "poe-out-voltage": "53.1"}],
            )
        if path == "/rest/interface/bridge/host":
            return httpx.Response(
                200,
                json=[{"mac-address": "CC:DD:EE:00:00:11", "on-interface": "ether1", "local": "false", "vid": "1"}],
            )
        if path == "/rest/ip/arp":
            return httpx.Response(
                200,
                json=[{"address": "192.168.1.77", "mac-address": "CC:DD:EE:00:00:11", "interface": "bridge"}],
            )
        if path == "/rest/ip/dhcp-server/lease":
            return httpx.Response(
                200,
                json=[{"address": "192.168.1.77", "mac-address": "CC:DD:EE:00:00:11", "host-name": "ap-floor1"}],
            )
        if path == "/rest/interface/ethernet/poe/*1" and request.method == "PATCH":
            actions_called.append(f"poe:{json.loads(request.content)['poe-out']}")
            return httpx.Response(200, json={})
        if path == "/rest/ip/firewall/address-list" and request.method == "PUT":
            actions_called.append(f"block:{json.loads(request.content)['address']}")
            return httpx.Response(201, json={})
        if path == "/rest/system/reboot" and request.method == "POST":
            actions_called.append("reboot")
            return httpx.Response(200, json={})
        return httpx.Response(404)

    cfg = MikrotikDeviceConfig(
        name="CRS328-Core",
        url="https://192.168.1.2",
        username="admin",
        password="secret",
        role="switch",
    )
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = MikrotikAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 1
        sw = snaps[0]
        assert sw.role == DeviceRole.SWITCH
        assert sw.mac == "48:a9:8a:11:22:33"
        assert sw.sys_stats.temperature_c == 43.0
        assert sw.ports[0].poe_power_w == pytest.approx(8.2)
        assert sw.ports[0].mac_table[0]["hostname"] == "ap-floor1"

        assert await adapter.set_port_poe(sw, 1, False) is True
        assert await adapter.block_client(sw, "cc:dd:ee:00:00:11") is True
        assert await adapter.reboot_device(sw) is True
        assert actions_called == ["poe:off", "block:192.168.1.77", "reboot"]


@pytest.mark.asyncio
async def test_opnsense_gateway_traffic_and_latency_graphs(tmp_path) -> None:
    import asyncio
    from unifi_bridge.protocol.payload import build_inform_payload
    from unifi_bridge.protocol.state import StateStore

    poll_num = 0

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/diagnostics/system/systemTime":
            return httpx.Response(200, json={"uptime": "1 day, 00:00:00", "loadavg": "0.1, 0.1, 0.1"})
        if path == "/api/diagnostics/interface/getInterfaceConfig":
            return httpx.Response(
                200,
                json={
                    "wan": {
                        "description": "WAN",
                        "device": "vmx0",
                        "macaddr": "00:e0:4c:68:00:01",
                        "status": "up",
                        "media": "10Gbase-T <full-duplex>",
                        "ipv4": [{"ipaddr": "10.0.0.2", "subnetbits": 24}],
                    },
                    "opt1": {
                        "description": "OPT1",
                        "device": "vmx1",
                        "macaddr": "00:e0:4c:68:00:02",
                        "status": "up",
                        "media": "autoselect",
                        "ipv4": [{"ipaddr": "10.1.0.2", "subnetbits": 24}],
                    },
                    "lan": {
                        "description": "LAN",
                        "device": "vmx2",
                        "macaddr": "00:e0:4c:68:00:03",
                        "status": "up",
                        "media": "10Gbase-T <full-duplex>",
                        "ipv4": [{"ipaddr": "10.11.0.1", "subnetbits": 24}],
                    },
                    "vmx3": {
                        "device": "vmx3",
                        "macaddr": "00:e0:4c:68:00:04",
                        "status": "down",
                    },
                },
            )
        if path == "/api/diagnostics/interface/getInterfaceStatistics":
            # Second poll simulates +1,000,000 RX bytes and +500,000 TX bytes on vmx0 & vmx1
            rx = 1_000_000 if poll_num == 1 else 2_000_000
            tx = 500_000 if poll_num == 1 else 1_000_000
            return httpx.Response(
                200,
                json={
                    "statistics": {
                        "[vmx0]": {"received-bytes": rx, "sent-bytes": tx, "received-packets": 1000 * poll_num, "sent-packets": 500 * poll_num},
                        "[vmx1]": {"received-bytes": rx // 2, "sent-bytes": tx // 2, "received-packets": 500 * poll_num, "sent-packets": 250 * poll_num},
                    }
                },
            )
        if path == "/api/routes/gateway/status":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {"name": "WAN_GW", "address": "10.0.0.1", "delay": "12.4 ms", "loss": "0.5 %", "status": "none"},
                        {"name": "OPT1_GW", "address": "10.1.0.1", "delay": "18.2 ms", "loss": "0.0 %", "status": "none"},
                    ]
                },
            )
        return httpx.Response(404)

    cfg = OpnsenseConfig(url="https://10.11.0.1", api_key="k", api_secret="s", wan_interface="wan", wan2_interface="opt1")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = OpnsenseAdapter(cfg, http_client=http)
        poll_num = 1
        await adapter.poll_all()
        await asyncio.sleep(0.1)
        poll_num = 2
        snaps = await adapter.poll_all()

    gw = snaps[0]
    assert len(gw.interfaces) == 3  # unassigned vmx3 filtered out
    assert gw.gateway_health is not None and gw.gateway_health.latency_ms == pytest.approx(12.4)
    assert gw.gateway_health_wan2 is not None and gw.gateway_health_wan2.latency_ms == pytest.approx(18.2)

    store = StateStore(tmp_path / "state.json")
    payload = build_inform_payload(gw, store.get_or_create(gw.mac), "http://10.11.0.10:8080/inform")
    assert payload["uplink"]["rx_bytes-r"] > 0
    assert payload["wan1"]["ip"] == "10.0.0.2"
    assert payload["wan1"]["speed"] == 10000
    assert payload["wan2"]["ip"] == "10.1.0.2"
    assert payload["wan2"]["speed"] == 10000
    assert payload["wan2"]["latency"] == 18
    assert payload["uptime_stats"]["WAN"]["availability"] == pytest.approx(99.5)
    assert payload["uptime_stats"]["WAN2"]["latency_average"] == 18
    lan_nets = [n for n in payload["network_table"] if n["purpose"] == "corporate"]
    assert len(lan_nets) == 1 and lan_nets[0]["ip"] == "10.11.0.1"
    wan_nets = [n for n in payload["network_table"] if n["purpose"] == "wan"]
    assert len(wan_nets) == 2


@pytest.mark.asyncio
async def test_mikrotik_port_mapping_and_sfp_vendor_telemetry(tmp_path) -> None:
    from unifi_bridge.protocol.payload import build_inform_payload
    from unifi_bridge.protocol.state import StateStore

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/rest/system/resource":
            return httpx.Response(200, json={"uptime": "5d", "version": "7.16", "cpu-load": "6", "total-memory": "536870912", "free-memory": "400000000"})
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "CRS328-SFP"})
        if path == "/rest/interface":
            return httpx.Response(
                200,
                json=[
                    {"name": "bridge", "type": "bridge", "mac-address": "48:A9:8A:55:66:77", "running": "true", "disabled": "false"},
                    {"name": "sfp-sfpplus1", "type": "ether", "mac-address": "48:A9:8A:55:66:78", "running": "true", "disabled": "false", "rx-byte": "500000", "tx-byte": "400000"},
                    {"name": "qsfpplus1-1", "type": "ether", "mac-address": "48:A9:8A:55:66:79", "running": "true", "disabled": "false", "rx-byte": "9000000", "tx-byte": "8000000"},
                ],
            )
        if path == "/rest/interface/ethernet":
            return httpx.Response(
                200,
                json=[
                    {"name": "sfp-sfpplus1", "speed": "10Gbps", "full-duplex": "true"},
                    {"name": "qsfpplus1-1", "speed": "40Gbps", "full-duplex": "true"},
                ],
            )
        if path == "/rest/interface/bridge/port":
            return httpx.Response(200, json=[{"interface": "sfp-sfpplus1", "bridge": "bridge", "pvid": "10"}])
        if path == "/rest/interface/bridge/vlan":
            return httpx.Response(200, json=[{"vlan-ids": "20,30", "tagged": "bridge,sfp-sfpplus1", "disabled": "false"}])
        if path == "/rest/interface/ethernet/monitor" and request.method == "POST":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "sfp-sfpplus1",
                        "sfp-module-present": "true",
                        "sfp-vendor-name": "FS",
                        "sfp-vendor-part-number": "SFP-10GSR-85",
                        "sfp-vendor-serial": "F2309123456",
                        "sfp-type": "10GBASE-SR",
                        "sfp-temperature": "38C",
                        "sfp-supply-voltage": "3.28V",
                        "sfp-rx-power": "-3.45dBm",
                        "sfp-tx-power": "-2.10dBm",
                        "sfp-tx-bias-current": "6.5mA",
                    }
                ],
            )
        return httpx.Response(404)

    cfg = MikrotikDeviceConfig(name="CRS328-SFP", url="https://192.168.1.2", username="admin", password="pw", role="switch")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = MikrotikAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()

    sw = snaps[0]
    port = sw.ports[0]
    assert port.media == "SFP+"
    assert port.pvid == 10
    assert port.tagged_vlans == [20, 30]
    assert port.sfp is not None
    assert port.sfp.vendor == "FS"
    assert port.sfp.part_number == "SFP-10GSR-85"

    store = StateStore(tmp_path / "state.json")
    payload = build_inform_payload(sw, store.get_or_create(sw.mac), "http://192.168.1.10:8080/inform")
    pt = payload["port_table"][0]
    assert pt["sfp_found"] is True
    assert pt["sfp_vendor"] == "FS"
    assert pt["sfp_part"] == "SFP-10GSR-85"
    assert pt["sfp_serial"] == "F2309123456"
    assert pt["sfp_rxpower"] == "-3.45"
    assert pt["sfp_txpower"] == "-2.10"
    assert pt["native_vlan"] == 10
    assert pt["tagged_vlans"] == [20, 30]
    pt_40g = payload["port_table"][1]
    assert pt_40g["media"] == "QSFP+"
    assert pt_40g["speed"] == 40000
