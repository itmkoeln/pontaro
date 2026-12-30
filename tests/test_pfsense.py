"""Tests for pfSense CE / Plus REST API v2 adapter with full OPNsense parity."""

from __future__ import annotations

import json
import httpx
import pytest

from unifi_bridge.adapters.base import DeviceRole
from unifi_bridge.adapters.pfsense import PfsenseAdapter
from unifi_bridge.config import BridgeConfig, PfsenseConfig, UnifiConfig
from unifi_bridge.exporter import apply_export_to_vendor
from unifi_bridge.importer import extract_pfsense_config
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import DeviceAdoptState


@pytest.mark.asyncio
async def test_pfsense_full_parity_poll_actions_import_and_export() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, path, body))
        if path == "/api/v2/status/system":
            return httpx.Response(200, json={"data": {"uptime": "3 days, 04:15:00", "cpu_usage": 18.5, "mem_usage": 42.0, "cpu_load_avg": [0.25, 0.30, 0.22], "temp_c": 47.0}})
        if path == "/api/v2/system/version":
            return httpx.Response(200, json={"data": {"version": "24.11-RELEASE", "update_available": True, "latest_version": "25.03-RELEASE"}})
        if path == "/api/v2/status/interfaces":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": "wan", "descr": "WAN", "hwif": "vmx0", "macaddr": "00:0c:29:aa:bb:01", "status": "up", "ipaddr": "10.0.0.2", "subnet": 24, "ipaddrv6": "2001:db8::10", "subnetv6": 64, "inbytes": 5000000, "outbytes": 2000000},
                        {"name": "opt1", "descr": "OPT1", "hwif": "vmx1", "macaddr": "00:0c:29:aa:bb:02", "status": "up", "ipaddr": "10.1.0.2", "subnet": 24, "inbytes": 1000000, "outbytes": 500000},
                        {"name": "lan", "descr": "LAN", "hwif": "vmx2", "macaddr": "00:0c:29:aa:bb:03", "status": "up", "ipaddr": "10.11.0.1", "subnet": 24},
                    ]
                },
            )
        if path == "/api/v2/status/gateways":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"name": "WAN_DHCP", "monitorip": "1.1.1.1", "delay": "9.5ms", "loss": "0.0%", "status": "online"},
                        {"name": "OPT1_GW", "monitorip": "8.8.8.8", "delay": "22.0ms", "loss": "0.5%", "status": "online"},
                    ]
                },
            )
        if path == "/api/v2/diagnostics/arp_table":
            return httpx.Response(200, json={"data": [{"ip_address": "10.11.0.50", "mac_address": "aa:bb:cc:dd:ee:01", "interface": "lan", "hostname": "nas"}]})
        if path == "/api/v2/status/ipsec/sas":
            return httpx.Response(200, json={"data": [{"con_id": "Site2Site", "state": "ESTABLISHED", "remote_host": "198.51.100.1", "bytes_in": 400000, "bytes_out": 200000}]})
        if path == "/api/v2/vpn/wireguard/tunnels":
            return httpx.Response(200, json={"data": [{"name": "tun_wg0", "enabled": True, "peers": [1, 2]}]})
        if path == "/api/v2/firewall/nat/port_forwards":
            return httpx.Response(200, json={"data": [{"descr": "HTTPS", "protocol": "tcp", "destination_port": "443", "target": "10.11.0.50", "local_port": "443", "disabled": False}]})
        if path == "/api/v2/firewall/aliases":
            return httpx.Response(200, json={"data": [{"id": 7, "name": "unifi_bridge_blocked", "address": []}]})
        if path == "/api/v2/interfaces/vlans":
            return httpx.Response(200, json={"data": [{"tag": 20, "descr": "IoT"}]})
        if path == "/api/v2/services/dhcp_server/static_mappings":
            return httpx.Response(200, json={"data": [{"mac": "aa:bb:cc:dd:ee:01", "ipaddr": "10.11.0.50", "hostname": "nas"}]})
        return httpx.Response(200, json={"data": {}})

    pf_cfg = PfsenseConfig(
        enabled=True,
        name="pfSense-GW",
        url="https://10.11.0.1",
        api_key="pfs-secret-key",
        wan_interface="wan",
        wan2_interface="opt1",
        unifi_model="UXGPRO",
    )
    async with httpx.AsyncClient(base_url=pf_cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = PfsenseAdapter(pf_cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 1
        gw = snaps[0]
        assert gw.role == DeviceRole.GATEWAY
        assert gw.unifi_model == "UXGPRO"
        assert gw.firmware_version == "pfSense 24.11-RELEASE"
        assert gw.sys_stats.temperature_c == 47.0
        assert gw.interfaces[0].speed_mbps == 10000
        assert gw.interfaces[0].ipv6_addresses == ["2001:db8::10/64"]
        assert gw.gateway_health is not None and gw.gateway_health.latency_ms == 9.5
        assert gw.gateway_health_wan2 is not None and gw.gateway_health_wan2.latency_ms == 22.0
        assert len(gw.vpn_tunnels) == 2
        assert len(gw.port_forwards) == 1

        payload = build_inform_payload(gw, DeviceAdoptState(mac=gw.mac, adopted=True), "http://10.11.0.10:8080/inform")
        assert payload["wan1"]["ipv6"] == ["2001:db8::10/64"]
        assert "wan2" in payload
        assert len(payload["vpn_table"]) == 2

        # Actions: Block, Unblock, Rate-Limit, Update, Reboot
        assert await adapter.block_client(gw, "aa:bb:cc:dd:ee:01") is True
        assert await adapter.unblock_client(gw, "aa:bb:cc:dd:ee:01") is True
        assert await adapter.set_client_rate_limit(gw, "aa:bb:cc:dd:ee:01", down_kbps=50000, up_kbps=10000) is True
        upd = await adapter.check_update(gw)
        assert upd.available is True and upd.latest_version == "25.03-RELEASE"
        assert await adapter.start_update(gw) is True
        assert await adapter.reboot_device(gw) is True

        # Import & Bidirectional Export
        bcfg = BridgeConfig(unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform"), pfsense=pf_cfg)
        bundle = await extract_pfsense_config(bcfg, http_client=http)
        assert bundle.networks[0].vlan_id == 20
        assert bundle.clients[0].hostname == "nas"

        exp = await apply_export_to_vendor(
            bcfg,
            "pfsense",
            networks=[{"name": "Guest", "vlan_id": 99}],
            wlans=[],
            port_forwards=[{"name": "WG", "protocol": "udp", "external_port": "51820", "internal_ip": "10.11.0.50", "internal_port": "51820"}],
            http_client=http,
        )
        assert exp["created_networks"] == ["Guest (VLAN 99)"]
        assert exp["created_port_forwards"] == ["WG"]
