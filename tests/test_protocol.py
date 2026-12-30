"""Tests for binary TNBU UniFi Inform protocol, encryption, state persistence, and adoption flow."""

from __future__ import annotations

import struct
from pathlib import Path

import httpx
import pytest

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    PortInfo,
    StationInfo,
    SystemStats,
    VapInfo,
)
from unifi_bridge.config import UnifiConfig
from unifi_bridge.protocol.client import UnifiInformClient, parse_mgmt_cfg
from unifi_bridge.protocol.packet import (
    DEFAULT_AUTHKEY_HEX,
    FLAG_COMPRESSED_ZLIB,
    FLAG_ENCRYPTED,
    FLAG_GCM,
    HEADER_LENGTH,
    MAGIC,
    InformPacketError,
    decode_packet,
    encode_packet,
)
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import StateStore


def test_tnbu_gcm_roundtrip_and_header() -> None:
    mac = "aa:bb:cc:dd:ee:ff"
    payload = {"mac": mac, "model": "UGW3", "uptime": 4200, "default": True}

    raw = encode_packet(mac, payload, DEFAULT_AUTHKEY_HEX, cipher="gcm", compress=True)
    assert raw[:4] == MAGIC
    assert len(raw) > HEADER_LENGTH

    magic, version, mac_bytes, flags, _iv, data_ver, payload_len = struct.unpack(
        ">4sI6sH16sII", raw[:HEADER_LENGTH]
    )
    assert magic == b"TNBU"
    assert version == 0
    assert mac_bytes == bytes.fromhex("aabbccddeeff")
    assert flags == (FLAG_ENCRYPTED | FLAG_COMPRESSED_ZLIB | FLAG_GCM)
    assert data_ver == 1
    assert payload_len == len(raw) - HEADER_LENGTH

    decoded = decode_packet(raw, DEFAULT_AUTHKEY_HEX)
    assert decoded.mac == mac
    assert decoded.payload == payload


def test_tnbu_gcm_detects_header_tampering() -> None:
    raw = bytearray(
        encode_packet("00:11:22:33:44:55", {"hello": "world"}, DEFAULT_AUTHKEY_HEX, cipher="gcm")
    )
    # Flip a byte in the MAC field inside the 40-byte AAD header
    raw[10] ^= 0xFF
    with pytest.raises(InformPacketError):
        decode_packet(bytes(raw), DEFAULT_AUTHKEY_HEX)


def test_tnbu_cbc_roundtrip_and_wrong_key() -> None:
    mac = "11:22:33:44:55:66"
    key = "0123456789abcdef0123456789abcdef"
    payload = {"mac": mac, "type": "usw", "port_table": [{"port_idx": 1, "up": True}]}

    raw = encode_packet(mac, payload, key, cipher="cbc", compress=True)
    decoded = decode_packet(raw, key)
    assert decoded.mac == mac
    assert decoded.payload == payload

    with pytest.raises(InformPacketError):
        decode_packet(raw, DEFAULT_AUTHKEY_HEX)


def test_parse_mgmt_cfg_kv_and_dict() -> None:
    kv = """
    mgmt.is_default=false
    mgmt.authkey=abcdef0123456789abcdef0123456789
    mgmt.cfgversion=9f8e7d6c5b4a3210
    mgmt.servers.1.url=http://10.0.0.10:8080/inform
    """
    parsed = parse_mgmt_cfg(kv)
    assert parsed["mgmt.authkey"] == "abcdef0123456789abcdef0123456789"
    assert parsed["mgmt.cfgversion"] == "9f8e7d6c5b4a3210"
    assert parsed["mgmt.servers.1.url"] == "http://10.0.0.10:8080/inform"

    as_dict = parse_mgmt_cfg({"authkey": "11112222333344445555666677778888"})
    assert as_dict["authkey"] == "11112222333344445555666677778888"


def test_payload_builders_gateway_switch_ap(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "state.json")

    gw_snap = DeviceSnapshot(
        vendor="opnsense",
        device_id="opnsense:00:11:22:33:44:55",
        mac="00:11:22:33:44:55",
        name="OPNsense-GW",
        ip="192.168.1.1",
        role=DeviceRole.GATEWAY,
        unifi_model="UGW3",
        firmware_version="25.1",
        uptime_seconds=3600,
        sys_stats=SystemStats(cpu_pct=12.5, mem_pct=40.0, mem_total_bytes=8_000_000_000, mem_used_bytes=3_200_000_000),
        interfaces=[
            InterfaceInfo(name="WAN", mac="00:11:22:33:44:55", ip="203.0.113.10", is_wan=True, rx_bytes=1000, tx_bytes=500),
            InterfaceInfo(name="LAN", mac="00:11:22:33:44:56", ip="192.168.1.1", is_wan=False),
        ],
        arp_table=[ArpEntry(mac="de:ad:be:ef:00:01", ip="192.168.1.50", interface="LAN", hostname="workstation")],
    )
    gw_payload = build_inform_payload(gw_snap, store.get_or_create(gw_snap.mac), "http://192.168.1.10:8080/inform")
    assert gw_payload["type"] == "ugw"
    assert gw_payload["wan1"]["ip"] == "203.0.113.10"
    assert gw_payload["network_table"][0]["num_sta"] == 1

    sw_snap = DeviceSnapshot(
        vendor="mikrotik",
        device_id="mikrotik:aa:bb:cc:00:00:01",
        mac="aa:bb:cc:00:00:01",
        name="MT-Switch",
        ip="192.168.1.2",
        role=DeviceRole.SWITCH,
        unifi_model="US24P250",
        firmware_version="RouterOS 7.16",
        ports=[PortInfo(port_idx=1, name="ether1", up=True, speed_mbps=1000, poe_capable=True, poe_enable=True, poe_power_w=7.5)],
    )
    sw_payload = build_inform_payload(sw_snap, store.get_or_create(sw_snap.mac), "http://192.168.1.10:8080/inform")
    assert sw_payload["type"] == "usw"
    assert sw_payload["port_table"][0]["poe_power"] == "7.50"

    ap_snap = DeviceSnapshot(
        vendor="omada",
        device_id="omada:aa:bb:cc:00:00:02",
        mac="aa:bb:cc:00:00:02",
        name="EAP670",
        ip="192.168.1.3",
        role=DeviceRole.AP,
        unifi_model="U6-Pro",
        firmware_version="1.0.12",
        vaps=[
            VapInfo(
                essid="CorpWiFi",
                bssid="aa:bb:cc:00:00:02",
                radio="na",
                channel=36,
                stations=[StationInfo(mac="fe:ed:fa:ce:00:01", ip="192.168.1.88", signal_dbm=-55)],
            )
        ],
    )
    ap_payload = build_inform_payload(ap_snap, store.get_or_create(ap_snap.mac), "http://192.168.1.10:8080/inform")
    assert ap_payload["type"] == "uap"
    assert ap_payload["vap_table"][0]["num_sta"] == 1
    assert ap_payload["vap_table"][0]["sta_table"][0]["mac"] == "fe:ed:fa:ce:00:01"


@pytest.mark.asyncio
async def test_adoption_handshake_and_command_dispatch(tmp_path: Path) -> None:
    new_authkey = "fedcba9876543210fedcba9876543210"
    mac = "00:11:22:33:44:99"
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # First inform arrives encrypted with default key
            pkt = decode_packet(request.content, DEFAULT_AUTHKEY_HEX)
            assert pkt.payload["default"] is True
            resp_bytes = encode_packet(
                mac,
                {
                    "_type": "setparam",
                    "cfgversion": "a1b2c3d4e5f60708",
                    "mgmt_cfg": f"mgmt.authkey={new_authkey}\nmgmt.cfgversion=a1b2c3d4e5f60708\n",
                },
                DEFAULT_AUTHKEY_HEX,
                cipher="gcm",
            )
            return httpx.Response(200, content=resp_bytes)

        # Second inform must use the newly adopted authkey
        pkt = decode_packet(request.content, new_authkey)
        assert pkt.payload["default"] is False
        assert pkt.payload["cfgversion"] == "a1b2c3d4e5f60708"
        resp_bytes = encode_packet(
            mac,
            {"_type": "cmd", "cmd": "reboot"},
            new_authkey,
            cipher="gcm",
        )
        return httpx.Response(200, content=resp_bytes)

    state_file = tmp_path / "state.json"
    store = StateStore(state_file)
    cfg = UnifiConfig(inform_url="http://unifi.local:8080/inform", cipher="gcm")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = UnifiInformClient(cfg, store, http_client=http)
        snap = DeviceSnapshot(
            vendor="opnsense",
            device_id="opnsense:1",
            mac=mac,
            name="OPNsense",
            ip="192.168.1.1",
            role=DeviceRole.GATEWAY,
            unifi_model="UGW3",
            firmware_version="25.1",
        )
        cmds1 = await client.send_inform(snap)
        assert cmds1[0].cmd_type == "setparam"

        # Reload store from disk to verify persistence
        reloaded = StateStore(state_file).get_or_create(mac)
        assert reloaded.adopted is True
        assert reloaded.authkey == new_authkey
        assert reloaded.cfgversion == "a1b2c3d4e5f60708"

        cmds2 = await client.send_inform(snap)
        assert cmds2[0].cmd_type == "reboot"


def test_portainer_env_config_loader(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from unifi_bridge.config import load_config

    monkeypatch.setenv("UNIFI_INFORM_URL", "http://192.168.1.10:8080/inform")
    monkeypatch.setenv("OPNSENSE_URL", "https://192.168.1.1")
    monkeypatch.setenv("OPNSENSE_API_KEY", "key1")
    monkeypatch.setenv("OPNSENSE_API_SECRET", "sec1")
    monkeypatch.setenv("OMADA_URL", "https://192.168.1.20:8043")
    monkeypatch.setenv("OMADA_ID", "om1")
    monkeypatch.setenv("OMADA_SITE_ID", "s1")
    monkeypatch.setenv("OMADA_CLIENT_ID", "cid")
    monkeypatch.setenv("OMADA_CLIENT_SECRET", "csec")
    monkeypatch.setenv("MIKROTIK_USER", "admin")
    monkeypatch.setenv("MIKROTIK_PASS", "pw")
    monkeypatch.setenv("MIKROTIK_1_NAME", "CRS328")
    monkeypatch.setenv("MIKROTIK_1_URL", "https://192.168.1.2")
    monkeypatch.setenv("MIKROTIK_1_ROLE", "switch")
    monkeypatch.setenv("RUNTIME_CONFIG_FILE", str(tmp_path / "runtime_config.json"))

    cfg = load_config(tmp_path / "nonexistent.yaml")
    assert cfg.unifi.inform_url == "http://192.168.1.10:8080/inform"
    assert cfg.opnsense is not None and cfg.opnsense.api_key == "key1"
    assert cfg.omada is not None and cfg.omada.omadac_id == "om1"
    assert len(cfg.mikrotik) == 1 and cfg.mikrotik[0].name == "CRS328"
