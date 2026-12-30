"""Tests for 100% live backend completion: OPNsense Temp/VPN/Speedtest/Shaper, MikroTik WiFi-Monitor/VPN/VLAN, FRITZ!Box Line-Telemetry, and UniFi->Vendor Exporter."""

from __future__ import annotations

import json
import httpx
import pytest

from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.config import (
    BridgeConfig,
    FritzboxDeviceConfig,
    MikrotikDeviceConfig,
    OpnsenseConfig,
    UnifiConfig,
)
from unifi_bridge.exporter import apply_export_to_vendor
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import DeviceAdoptState


@pytest.mark.asyncio
async def test_opnsense_temp_vpn_speedtest_and_traffic_shaper() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append((request.method, path))
        if path == "/api/diagnostics/system/systemTime":
            return httpx.Response(200, json={"uptime": "1 day, 02:00:00", "loadavg": "0.10, 0.20, 0.15"})
        if path == "/api/diagnostics/system/systemResources":
            return httpx.Response(200, json={"memory": {"total": 8000000000, "used": 2000000000}})
        if path == "/api/core/firmware/info":
            return httpx.Response(200, json={"product_version": "25.1"})
        if path == "/api/diagnostics/interface/getInterfaceConfig":
            return httpx.Response(
                200,
                json={
                    "wan": {"macaddr": "00:0c:29:fe:5b:01", "ipv4": [{"ipaddr": "10.0.0.2", "subnetbits": 24}], "status": "up", "description": "WAN"},
                    "lan": {"macaddr": "00:0c:29:fe:5b:02", "ipv4": [{"ipaddr": "10.11.0.1", "subnetbits": 24}], "status": "up", "description": "LAN"},
                },
            )
        if path == "/api/diagnostics/system/systemTemperature":
            return httpx.Response(200, json=[{"device": "cpu0", "temperature": "48.5"}, {"device": "acpi0", "temperature": "41.0"}])
        if path == "/api/wireguard/service/show":
            return httpx.Response(200, json={"rows": [{"if": "wg0", "name": "WG-Home", "type": "peer", "status": "up", "transfer-rx": 1200000, "transfer-tx": 800000}]})
        if path == "/api/ipsec/sessions/search_phase1":
            return httpx.Response(200, json={"rows": [{"name": "Site2Site", "connected": True, "remote-host": "198.51.100.1", "bytes-in": 500000, "bytes-out": 300000}]})
        if path == "/api/openvpn/service/search_sessions":
            return httpx.Response(200, json={"rows": []})
        if path == "/api/speedtest/service/showstat":
            return httpx.Response(200, json={"download": 945.2, "upload": 480.5, "latency": 8.4, "timestamp": 1735540000, "server": "Frankfurt"})
        if path == "/api/speedtest/service/run":
            return httpx.Response(200, json={"download": 952.0, "upload": 490.0, "latency": 7.9, "timestamp": 1735540100, "server": "Frankfurt"})
        if path == "/api/trafficshaper/settings/add_pipe":
            return httpx.Response(200, json={"result": "saved", "uuid": "pipe-uuid-1"})
        if path in ("/api/trafficshaper/settings/add_rule", "/api/trafficshaper/service/reconfigure"):
            return httpx.Response(200, json={"result": "saved"})
        return httpx.Response(200, json={})

    cfg = OpnsenseConfig(enabled=True, url="https://10.11.0.1", api_key="k", api_secret="s", unifi_model="UXGPRO")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = OpnsenseAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        gw = snaps[0]
        assert gw.sys_stats.temperature_c == 48.5
        assert len(gw.sys_stats.temperatures) == 2
        assert len(gw.vpn_tunnels) == 2
        assert gw.vpn_tunnels[0].vpn_type == "wireguard"
        assert gw.speedtest is not None
        assert gw.speedtest.download_mbps == 945.2

        payload = build_inform_payload(gw, DeviceAdoptState(mac=gw.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert payload["speedtest-status"]["xput_download"] == 945.2
        assert len(payload["vpn_table"]) == 2
        assert len(payload["temps"]) == 2

        st_live = await adapter.run_speedtest(gw)
        assert st_live is not None and st_live.download_mbps == 952.0

        assert await adapter.set_client_rate_limit(gw, "aa:bb:cc:dd:ee:01", down_kbps=50000, up_kbps=10000, client_ip="10.11.0.50") is True
        assert any(p == "/api/trafficshaper/service/reconfigure" for _, p in calls)


@pytest.mark.asyncio
async def test_mikrotik_wifi_rf_monitor_vpn_and_port_vlan() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, path, body))
        if path == "/rest/system/resource":
            return httpx.Response(200, json={"board-name": "cAPGi-5HaxD2HaxD", "version": "7.18", "uptime": "1d"})
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "cAP-ax-Office"})
        if path == "/rest/interface":
            return httpx.Response(200, json=[{"name": "ether1", "type": "ether", "mac-address": "D4:01:C3:11:22:99", "running": "true", "disabled": "false", "rx-broadcast": "120", "rx-multicast": "45"}])
        if path == "/rest/interface/wifi":
            return httpx.Response(200, json=[{"name": "wifi1", "configuration.ssid": "Office5G", "mac-address": "D4:01:C3:11:22:9A", "channel.frequency": "5180", "running": "true"}])
        if path == "/rest/interface/wifi/monitor":
            return httpx.Response(200, json=[{"noise-floor": "-94", "overall-tx-ccq": "96", "channel-utilization": "19", "tx-retries": "12"}])
        if path == "/rest/interface/wireguard":
            return httpx.Response(200, json=[{"name": "wg-s2s", "running": "true", "disabled": "false"}])
        if path == "/rest/interface/wireguard/peers":
            return httpx.Response(200, json=[{"interface": "wg-s2s", "rx": "900000", "tx": "400000"}])
        if path == "/rest/interface/bridge/port":
            return httpx.Response(200, json=[{".id": "*10", "interface": "ether1", "pvid": "1"}])
        return httpx.Response(200, json=[])

    cfg = MikrotikDeviceConfig(name="cAP-ax-Office", url="https://10.11.0.25", username="admin", password="pw")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = MikrotikAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        ap = snaps[0]
        assert ap.ports[0].rx_broadcast == 120
        assert ap.ports[0].rx_multicast == 45
        assert ap.vaps[0].noise_dbm == -94
        assert ap.vaps[0].satisfaction == 96
        assert ap.vaps[0].cu_total == 19
        assert len(ap.vpn_tunnels) == 1
        assert ap.vpn_tunnels[0].rx_bytes == 900000

        assert await adapter.set_port_vlan(ap, 1, pvid=30) is True
        assert any(m == "PATCH" and p == "/rest/interface/bridge/port/*10" and b == {"pvid": "30"} for m, p, b in calls)


@pytest.mark.asyncio
async def test_fritzbox_line_telemetry_and_bidirectional_exporter() -> None:
    def _soap(tag: str, fields: dict[str, str]) -> bytes:
        inner = "".join(f"<{k}>{v}</{k}>" for k, v in fields.items())
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<s:Body><u:{tag}Response xmlns:u="urn:test:1">{inner}</u:{tag}Response></s:Body></s:Envelope>'
        ).encode("utf-8")

    def fb_handler(request: httpx.Request) -> httpx.Response:
        action = request.headers.get("SoapAction", "").strip('"')
        if "DeviceInfo:1#GetInfo" in action:
            return httpx.Response(200, content=_soap("GetInfo", {"NewModelName": "FRITZ!Box 7690", "NewSoftwareVersion": "8.02", "NewSerialNumber": "AABBCC112244", "NewUpTime": "3600"}))
        if "WANDSLInterfaceConfig:1#GetInfo" in action:
            return httpx.Response(200, content=_soap("GetInfo", {"NewDownstreamCurrRate": "265000", "NewUpstreamCurrRate": "45000", "NewDownstreamNoiseMargin": "90", "NewUpstreamNoiseMargin": "110", "NewDownstreamAttenuation": "140", "NewModulationType": "VDSL2 35b"}))
        if "WANDSLInterfaceConfig:1#GetStatisticsTotal" in action:
            return httpx.Response(200, content=_soap("GetStatisticsTotal", {"NewCRCErrors": "3", "NewFECErrors": "120"}))
        if "WANCommonInterfaceConfig:1#GetCommonLinkProperties" in action:
            return httpx.Response(200, content=_soap("GetCommonLinkProperties", {"NewWANAccessType": "DSL", "NewLayer1DownstreamMaxBitRate": "265000000"}))
        return httpx.Response(500)

    fb_cfg = FritzboxDeviceConfig(name="FRITZ!Box 7690", url="https://10.0.0.1:49443", username="fb", password="pw")
    async with httpx.AsyncClient(base_url=fb_cfg.url, transport=httpx.MockTransport(fb_handler)) as http:
        fb = (await FritzboxAdapter(fb_cfg, http_client=http).poll_all())[0]
        assert fb.line_telemetry is not None
        assert fb.line_telemetry.down_sync_kbps == 265000
        assert fb.line_telemetry.snr_down_db == 90.0
        assert fb.line_telemetry.attenuation_down_db == 14.0
        assert fb.line_telemetry.crc_errors == 3

    # Test bidirectional exporter (UniFi -> MikroTik VLAN + WLAN)
    mt_calls: list[tuple[str, str, dict | None]] = []

    def mt_handler(request: httpx.Request) -> httpx.Response:
        mt_calls.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        return httpx.Response(200, json={".id": "*99"})

    cfg = BridgeConfig(
        unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform"),
        mikrotik=[MikrotikDeviceConfig(name="MT-Core", url="https://10.11.0.2", username="admin", password="pw")],
    )
    async with httpx.AsyncClient(base_url="https://10.11.0.2", transport=httpx.MockTransport(mt_handler)) as http:
        res = await apply_export_to_vendor(
            cfg,
            "mikrotik:MT-Core",
            networks=[{"name": "IoT", "vlan_id": 40}],
            wlans=[{"ssid": "Guest-WiFi", "passphrase": "guestpassword123"}],
            http_client=http,
        )
        assert res["errors"] == []
        assert res["created_networks"] == ["IoT (VLAN 40)"]
        assert res["created_wlans"] == ["Guest-WiFi"]
        assert any(m == "PUT" and p == "/rest/interface/bridge/vlan" for m, p, _ in mt_calls)
        assert any(m == "PUT" and p == "/rest/interface/wifi" for m, p, _ in mt_calls)


@pytest.mark.asyncio
async def test_stp_lag_channel_width_ipv6_port_forwards_and_5g_cellular() -> None:
    # 1. OPNsense IPv6 WAN + D-NAT Port-Forwards
    def opn_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/diagnostics/interface/getInterfaceConfig":
            return httpx.Response(
                200,
                json={
                    "wan": {
                        "macaddr": "00:0c:29:fe:5b:01",
                        "ipv4": [{"ipaddr": "10.0.0.2", "subnetbits": 24}],
                        "ipv6": [{"ipaddr": "2001:db8::2", "subnetbits": 64}],
                        "status": "up",
                        "description": "WAN",
                    }
                },
            )
        if path == "/api/firewall/d_nat/search_rule":
            return httpx.Response(
                200,
                json={"rows": [{"descr": "HTTPS-Proxy", "protocol": "tcp", "destination_port": "443", "target": "10.11.0.50", "local_port": "443", "disabled": "0"}]},
            )
        return httpx.Response(200, json={})

    opn_cfg = OpnsenseConfig(enabled=True, url="https://10.11.0.1", api_key="k", api_secret="s", unifi_model="UXGPRO")
    async with httpx.AsyncClient(base_url=opn_cfg.url, transport=httpx.MockTransport(opn_handler)) as http:
        gw = (await OpnsenseAdapter(opn_cfg, http_client=http).poll_all())[0]
        assert gw.interfaces[0].ipv6_addresses == ["2001:db8::2/64"]
        assert len(gw.port_forwards) == 1
        assert gw.port_forwards[0].name == "HTTPS-Proxy"
        payload = build_inform_payload(gw, DeviceAdoptState(mac=gw.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert payload["wan1"]["ipv6"] == ["2001:db8::2/64"]

    # 2. MikroTik STP + LAG Bonding + 160 MHz channel width
    def mt_handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p == "/rest/system/resource":
            return httpx.Response(200, json={"board-name": "CRS317-1G-16S+RM", "version": "7.18", "uptime": "1d"})
        if p == "/rest/interface":
            return httpx.Response(
                200,
                json=[
                    {"name": "sfp-sfpplus1", "type": "ether", "mac-address": "D4:01:C3:11:22:01", "running": "true", "disabled": "false"},
                    {"name": "sfp-sfpplus2", "type": "ether", "mac-address": "D4:01:C3:11:22:02", "running": "true", "disabled": "false"},
                ],
            )
        if p == "/rest/interface/bridge/port":
            return httpx.Response(200, json=[{"interface": "sfp-sfpplus1", "pvid": "1", "role": "designated-port"}, {"interface": "sfp-sfpplus2", "pvid": "1", "role": "alternate-port"}])
        if p == "/rest/interface/bonding":
            return httpx.Response(200, json=[{"name": "lag-core", "slaves": "sfp-sfpplus1,sfp-sfpplus2", "disabled": "false"}])
        return httpx.Response(200, json=[])

    mt_cfg = MikrotikDeviceConfig(name="CRS317", url="https://10.11.0.2", username="admin", password="pw")
    async with httpx.AsyncClient(base_url=mt_cfg.url, transport=httpx.MockTransport(mt_handler)) as http:
        sw = (await MikrotikAdapter(mt_cfg, http_client=http).poll_all())[0]
        assert sw.ports[0].stp_state == "forwarding"
        assert sw.ports[1].stp_state == "blocking"
        assert sw.ports[0].agg_port_idx == 1
        assert sw.ports[1].agg_port_idx == 1
        sw_payload = build_inform_payload(sw, DeviceAdoptState(mac=sw.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert sw_payload["port_table"][1]["stp_state"] == "blocking"
        assert sw_payload["port_table"][1]["agg_port_idx"] == 1

    # 3. FRITZ!Box 6850 5G cellular telemetry + port-forwarding
    def _soap(tag: str, fields: dict[str, str]) -> bytes:
        inner = "".join(f"<{k}>{v}</{k}>" for k, v in fields.items())
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<s:Body><u:{tag}Response xmlns:u="urn:test:1">{inner}</u:{tag}Response></s:Body></s:Envelope>'
        ).encode("utf-8")

    def fb5g_handler(request: httpx.Request) -> httpx.Response:
        a = request.headers.get("SoapAction", "").strip('"')
        if "DeviceInfo:1#GetInfo" in a:
            return httpx.Response(200, content=_soap("GetInfo", {"NewModelName": "FRITZ!Box 6850 5G", "NewSoftwareVersion": "8.02", "NewSerialNumber": "AABBCC556677", "NewUpTime": "1200"}))
        if "WANMobileConnection:1#GetInfo" in a:
            return httpx.Response(200, content=_soap("GetInfo", {"NewRSRP": "-84", "NewRSRQ": "-9", "NewSINR": "18", "NewBand": "n78", "NewNetworkName": "Telekom.de"}))
        if "GetPortMappingNumberOfEntries" in a:
            return httpx.Response(200, content=_soap("GetPortMappingNumberOfEntries", {"NewPortMappingNumberOfEntries": "1"}))
        if "GetGenericPortMappingEntry" in a:
            return httpx.Response(200, content=_soap("GetGenericPortMappingEntry", {"NewPortMappingDescription": "WireGuard", "NewProtocol": "UDP", "NewExternalPort": "51820", "NewInternalClient": "10.0.0.2", "NewInternalPort": "51820", "NewEnabled": "1"}))
        return httpx.Response(500)

    fb5g_cfg = FritzboxDeviceConfig(name="FRITZ!Box 6850 5G", url="https://10.1.0.1:49443", username="fb", password="pw")
    async with httpx.AsyncClient(base_url=fb5g_cfg.url, transport=httpx.MockTransport(fb5g_handler)) as http:
        fb = (await FritzboxAdapter(fb5g_cfg, http_client=http).poll_all())[0]
        assert fb.line_telemetry is not None
        assert fb.line_telemetry.cellular_rsrp_dbm == -84
        assert fb.line_telemetry.cellular_band == "n78"
        assert fb.line_telemetry.cellular_operator == "Telekom.de"
        assert len(fb.port_forwards) == 1
        assert fb.port_forwards[0].name == "WireGuard"
