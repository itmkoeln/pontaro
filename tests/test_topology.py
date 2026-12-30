"""Tests for real cross-vendor LLDP, FDB & Uplink topology correlation and Inform serialization."""

from __future__ import annotations

import httpx
import pytest

from unifi_bridge.adapters.base import (
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    LldpNeighbor,
    PortInfo,
    UplinkInfo,
)
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.config import MikrotikDeviceConfig
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import DeviceAdoptState
from unifi_bridge.topology import correlate_topology


def test_cross_vendor_topology_correlation_and_inform_payloads() -> None:
    """Verify OPNsense (GW) -> MikroTik CRS317 (Core) -> Omada SG3428MP (Access) -> EAP773 (AP)."""
    gw_mac = "00:0c:29:fe:5b:01"
    gw_lan_mac = "00:0c:29:fe:5b:02"  # vmx2 LAN MAC seen by MikroTik LLDP
    core_mac = "d4:01:c3:11:22:01"
    sw_mac = "a8:42:a1:33:44:01"
    ap_mac = "e4:c3:2a:55:66:01"

    opnsense = DeviceSnapshot(
        vendor="opnsense",
        device_id=f"opnsense:{gw_mac}",
        mac=gw_mac,
        name="OPNsense-GW",
        ip="10.11.0.1",
        role=DeviceRole.GATEWAY,
        unifi_model="UXGPRO",
        firmware_version="25.1",
        interfaces=[
            InterfaceInfo(name="vmx0", mac=gw_mac, ip="10.0.0.2", up=True, speed_mbps=10000, is_wan=True),
            InterfaceInfo(name="vmx2", mac=gw_lan_mac, ip="10.11.0.1", up=True, speed_mbps=10000, is_wan=False),
        ],
    )

    crs317 = DeviceSnapshot(
        vendor="mikrotik",
        device_id=f"mikrotik:{core_mac}",
        mac=core_mac,
        name="CRS317-Core",
        ip="10.11.0.2",
        role=DeviceRole.SWITCH,
        unifi_model="USW-Pro-Aggregation",
        firmware_version="RouterOS 7.18",
        ports=[
            PortInfo(port_idx=2, name="sfp-sfpplus1", up=True, speed_mbps=10000, media="SFP+"),
            PortInfo(
                port_idx=3,
                name="sfp-sfpplus2",
                up=True,
                speed_mbps=1000,
                media="SFP+",
                mac_table=[{"mac": sw_mac, "ip": "10.11.0.3", "hostname": "SG3428MP", "vlan": 1}],
            ),
        ],
        # CRS317 saw OPNsense's vmx2 LAN MAC via /rest/ip/neighbor
        lldp_neighbors=[
            LldpNeighbor(
                local_port_idx=2,
                local_port_name="sfp-sfpplus1",
                chassis_id=gw_lan_mac,
                port_id="vmx2",
                system_name="OPNsense-GW",
            )
        ],
    )

    sg3428mp = DeviceSnapshot(
        vendor="omada",
        device_id=f"omada:{sw_mac}",
        mac=sw_mac,
        name="SG3428MP",
        ip="10.11.0.3",
        role=DeviceRole.SWITCH,
        unifi_model="USW-Pro-HD-24-POE",
        firmware_version="1.20.0",
        ports=[
            PortInfo(port_idx=1, name="Port 1", up=True, speed_mbps=1000, poe_capable=True, poe_enable=True),
            PortInfo(port_idx=25, name="SFP 25", up=True, speed_mbps=1000, media="SFP"),
        ],
    )

    eap773 = DeviceSnapshot(
        vendor="omada",
        device_id=f"omada:{ap_mac}",
        mac=ap_mac,
        name="EAP773-Office",
        ip="10.11.0.20",
        role=DeviceRole.AP,
        unifi_model="U7-Pro-Max",
        firmware_version="1.1.0",
        uplink=UplinkInfo(uplink_mac=sw_mac, uplink_remote_port=1, local_port_idx=1, speed_mbps=1000),
    )

    snaps = {gw_mac: opnsense, core_mac: crs317, sw_mac: sg3428mp, ap_mac: eap773}
    correlate_topology(snaps)

    # 1. CRS317 LLDP chassis_id canonicalized from vmx2 MAC to OPNsense primary Inform MAC
    assert crs317.lldp_neighbors[0].chassis_id == gw_mac
    assert crs317.uplink is not None
    assert crs317.uplink.uplink_mac == gw_mac
    assert crs317.uplink.local_port_idx == 2
    assert crs317.ports[0].is_uplink is True

    # 2. SG3428MP discovered behind CRS317 Port 3 via CRS317 FDB mac_table
    assert sg3428mp.uplink is not None
    assert sg3428mp.uplink.uplink_mac == core_mac
    assert sg3428mp.uplink.uplink_remote_port == 3

    # 3. EAP773 keeps explicit Omada uplink to SG3428MP Port 1 and gets reciprocal LLDP entry
    assert eap773.uplink is not None
    assert eap773.uplink.uplink_mac == sw_mac
    assert any(nb.chassis_id == sw_mac for nb in eap773.lldp_neighbors)

    # 4. UniFi Inform payloads include lldp_table & uplink blocks cleanly
    core_payload = build_inform_payload(crs317, DeviceAdoptState(mac=core_mac, adopted=True), "http://10.11.0.10:8080/inform")
    assert core_payload["uplink"]["uplink_mac"] == gw_mac
    assert core_payload["uplink"]["port_idx"] == 2
    assert core_payload["lldp_table"][0]["chassis_id"] == gw_mac
    assert core_payload["lldp_table"][0]["local_port_idx"] == 2

    ap_payload = build_inform_payload(eap773, DeviceAdoptState(mac=ap_mac, adopted=True), "http://10.11.0.10:8080/inform")
    assert ap_payload["uplink"]["uplink_mac"] == sw_mac
    assert ap_payload["uplink"]["uplink_remote_port"] == 1
    assert ap_payload["lldp_table"][0]["chassis_id"] == sw_mac


@pytest.mark.asyncio
async def test_mikrotik_adapter_parses_ip_neighbor_lldp() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/rest/system/resource":
            return httpx.Response(200, json={"board-name": "CRS305-1G-4S+IN", "version": "7.18", "uptime": "1d"})
        if path == "/rest/system/identity":
            return httpx.Response(200, json={"name": "CRS305-Lab"})
        if path == "/rest/interface":
            return httpx.Response(
                200,
                json=[
                    {"name": "ether1", "type": "ether", "mac-address": "D4:01:C3:AA:BB:01", "running": "true", "disabled": "false"},
                    {"name": "sfp-sfpplus1", "type": "ether", "mac-address": "D4:01:C3:AA:BB:02", "running": "true", "disabled": "false"},
                ],
            )
        if path == "/rest/ip/neighbor":
            return httpx.Response(
                200,
                json=[
                    {
                        "interface": "bridge,sfp-sfpplus1",
                        "mac-address": "00:0C:29:FE:5B:02",
                        "identity": "OPNsense-GW",
                        "interface-name": "vmx2",
                        "platform": "OPNsense",
                    }
                ],
            )
        return httpx.Response(200, json=[])

    cfg = MikrotikDeviceConfig(name="CRS305-Lab", url="https://10.11.0.5", username="admin", password="pw")
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = MikrotikAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 1
        snap = snaps[0]
        assert len(snap.lldp_neighbors) == 1
        nb = snap.lldp_neighbors[0]
        assert nb.local_port_idx == 2
        assert nb.local_port_name == "sfp-sfpplus1"
        assert nb.chassis_id == "00:0c:29:fe:5b:02"
        assert nb.system_name == "OPNsense-GW"


def test_wifi_and_wired_client_live_throughput_rates() -> None:
    import time
    from unifi_bridge.adapters.base import StationInfo, VapInfo
    from unifi_bridge.config import BridgeConfig, UnifiConfig
    from unifi_bridge.daemon import BridgeDaemon

    daemon = BridgeDaemon(BridgeConfig(unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform")))
    ap_mac = "e4:c3:2a:55:66:01"
    sta_mac = "11:22:33:44:55:66"
    sw_mac = "a8:42:a1:33:44:01"
    lan_mac = "aa:bb:cc:dd:ee:99"

    def _make_snaps(rx: int, tx: int) -> list[DeviceSnapshot]:
        return [
            DeviceSnapshot(
                vendor="omada",
                device_id=f"omada:{ap_mac}",
                mac=ap_mac,
                name="EAP773",
                ip="10.11.0.20",
                role=DeviceRole.AP,
                unifi_model="U7-Pro-Max",
                firmware_version="1.1.0",
                vaps=[
                    VapInfo(
                        essid="Office",
                        bssid=ap_mac,
                        stations=[StationInfo(mac=sta_mac, rx_bytes=rx, tx_bytes=tx, rx_rate_kbps=1200000)],
                    )
                ],
            ),
            DeviceSnapshot(
                vendor="omada",
                device_id=f"omada:{sw_mac}",
                mac=sw_mac,
                name="SG3428MP",
                ip="10.11.0.3",
                role=DeviceRole.SWITCH,
                unifi_model="USW-Pro-HD-24-POE",
                firmware_version="1.20.0",
                ports=[
                    PortInfo(
                        port_idx=5,
                        name="Port 5",
                        up=True,
                        speed_mbps=1000,
                        mac_table=[{"mac": lan_mac, "ip": "10.11.0.50", "rx_bytes": rx, "tx_bytes": tx}],
                    )
                ],
            ),
        ]

    s1 = _make_snaps(1_000_000, 500_000)
    daemon._update_client_rates(s1)
    # Shift stored timestamp back by 10 seconds to test deterministic rate math
    for k, (_, rx_b, tx_b) in list(daemon._client_counters.items()):
        daemon._client_counters[k] = (time.monotonic() - 10.0, rx_b, tx_b)

    s2 = _make_snaps(2_000_000, 750_000)
    daemon._update_client_rates(s2)

    ap_payload = build_inform_payload(s2[0], DeviceAdoptState(mac=ap_mac, adopted=True), "http://10.11.0.10:8080/inform")
    sta_entry = ap_payload["vap_table"][0]["sta_table"][0]
    assert 90_000 <= sta_entry["rx_bytes-r"] <= 110_000
    assert 20_000 <= sta_entry["tx_bytes-r"] <= 30_000
    assert sta_entry["bytes-r"] == sta_entry["rx_bytes-r"] + sta_entry["tx_bytes-r"]

    sw_payload = build_inform_payload(s2[1], DeviceAdoptState(mac=sw_mac, adopted=True), "http://10.11.0.10:8080/inform")
    wired_entry = sw_payload["port_table"][0]["mac_table"][0]
    assert 90_000 <= wired_entry["rx_bytes-r"] <= 110_000
    assert 20_000 <= wired_entry["tx_bytes-r"] <= 30_000
