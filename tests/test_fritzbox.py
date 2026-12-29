"""Tests for AVM FRITZ!Box TR-064 adapter (5690 Pro, 6850 5G v1, 6850 LTE v1)."""

from __future__ import annotations

import httpx
import pytest

from unifi_bridge.adapters.base import DeviceRole
from unifi_bridge.adapters.fritzbox import FRITZBOX_PROFILES, FritzboxAdapter, match_fritzbox_profile
from unifi_bridge.config import FritzboxDeviceConfig


def _soap(tag: str, fields: dict[str, str]) -> bytes:
    inner = "".join(f"<{k}>{v}</{k}>" for k, v in fields.items())
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        f'<s:Body><u:{tag}Response xmlns:u="urn:dslforum-org:service:test:1">{inner}</u:{tag}Response></s:Body></s:Envelope>'
    ).encode("utf-8")


def test_fritzbox_profile_matching() -> None:
    assert len(FRITZBOX_PROFILES) == 25
    assert {p.connection_type for p in FRITZBOX_PROFILES.values()} == {
        "Glasfaser",
        "DSL",
        "Kabel",
        "Mobilfunk",
        "Netzwerk",
    }

    p5690 = match_fritzbox_profile("FRITZ!Box 5690 Pro")
    assert p5690 is not None
    assert p5690.model_key == "5690 Pro"
    assert p5690.wan_speed_mbps == 2500
    assert "6e" in p5690.radios
    assert p5690.gateway_unifi_model == "UXGPRO"

    # Longest-match verification across all 5 categories
    assert match_fritzbox_profile("FRITZ!Box 5690 XGS").wan_speed_mbps == 10000
    assert match_fritzbox_profile("FRITZ!Box 5690").model_key == "5690"
    assert match_fritzbox_profile("FRITZ!Box 7690").gateway_unifi_model == "UXGPRO"
    assert match_fritzbox_profile("FRITZ!Box 7590 AX").ap_unifi_model == "U6-Pro"
    assert match_fritzbox_profile("FRITZ!Box 7590").ap_unifi_model == "UAP-AC-PRO"
    assert match_fritzbox_profile("FRITZ!Box 6670 Cable").ap_unifi_model == "U7-Pro"
    assert match_fritzbox_profile("FRITZ!Box 6860 5G").ap_unifi_model == "U6-Mesh"
    assert match_fritzbox_profile("FRITZ!Box 6850 5G") is not None
    assert match_fritzbox_profile("FRITZ!Box 6850 LTE") is not None
    assert match_fritzbox_profile("FRITZ!Box 4690").wan_speed_mbps == 10000
    assert match_fritzbox_profile("FRITZ!Box 4050").ap_unifi_model == "U6-Lite"


@pytest.mark.asyncio
async def test_fritzbox_5690_pro_tr064_poll_and_reboot() -> None:
    rebooted = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal rebooted
        action = request.headers.get("SoapAction", "").strip('"')
        if action.endswith("#GetInfo") and "DeviceInfo" in action:
            return httpx.Response(
                200,
                content=_soap(
                    "GetInfo",
                    {
                        "NewModelName": "FRITZ!Box 5690 Pro",
                        "NewSoftwareVersion": "8.02",
                        "NewSerialNumber": "AABBCC112233",
                        "NewUpTime": "86400",
                    },
                ),
            )
        if action.endswith("#GetCommonLinkProperties"):
            return httpx.Response(
                200,
                content=_soap(
                    "GetCommonLinkProperties",
                    {"NewLayer1DownstreamMaxBitRate": "1000000000", "NewPhysicalLinkStatus": "Up"},
                ),
            )
        if action.endswith("#GetTotalBytesReceived"):
            return httpx.Response(200, content=_soap("GetTotalBytesReceived", {"NewTotalBytesReceived": "5000000"}))
        if action.endswith("#GetTotalBytesSent"):
            return httpx.Response(200, content=_soap("GetTotalBytesSent", {"NewTotalBytesSent": "2500000"}))
        if action.endswith("#GetExternalIPAddress"):
            return httpx.Response(200, content=_soap("GetExternalIPAddress", {"NewExternalIPAddress": "203.0.113.55"}))
        if action.endswith("#GetStatusInfo"):
            return httpx.Response(200, content=_soap("GetStatusInfo", {"NewConnectionStatus": "Connected"}))
        if "WLANConfiguration:1#GetInfo" in action:
            return httpx.Response(
                200,
                content=_soap("GetInfo", {"NewSSID": "FritzHome", "NewBSSID": "AA:BB:CC:11:22:34", "NewEnable": "1", "NewChannel": "6"}),
            )
        if "WLANConfiguration:1#GetTotalAssociations" in action:
            return httpx.Response(200, content=_soap("GetTotalAssociations", {"NewTotalAssociations": "1"}))
        if "WLANConfiguration:1#GetGenericAssociatedDeviceInfo" in action:
            return httpx.Response(
                200,
                content=_soap(
                    "GetGenericAssociatedDeviceInfo",
                    {"NewAssociatedDeviceMACAddress": "11:22:33:44:55:66", "NewAssociatedDeviceIPAddress": "10.0.0.50", "NewX_AVM-DE_SignalStrength": "80"},
                ),
            )
        if "Hosts:1#GetHostNumberOfEntries" in action:
            return httpx.Response(200, content=_soap("GetHostNumberOfEntries", {"NewHostNumberOfEntries": "1"}))
        if "Hosts:1#GetGenericHostEntry" in action:
            return httpx.Response(
                200,
                content=_soap(
                    "GetGenericHostEntry",
                    {"NewActive": "1", "NewMACAddress": "11:22:33:44:55:66", "NewIPAddress": "10.0.0.50", "NewHostName": "opnsense-wan", "NewInterfaceType": "Ethernet"},
                ),
            )
        if action.endswith("#Reboot"):
            rebooted = True
            return httpx.Response(200, content=_soap("Reboot", {}))
        if "UserInterface:1#CheckUpdate" in action:
            return httpx.Response(200, content=_soap("CheckUpdate", {}))
        if "UserInterface:1#GetInfo" in action:
            return httpx.Response(
                200,
                content=_soap("GetInfo", {"NewUpgradeAvailable": "1", "NewX_AVM-DE_Version": "8.04"}),
            )
        if "UserInterface:1#X_AVM-DE_DoUpdate" in action:
            return httpx.Response(200, content=_soap("X_AVM-DE_DoUpdate", {"NewX_AVM-DE_UpdateState": "Started"}))
        return httpx.Response(500)

    cfg = FritzboxDeviceConfig(
        name="FRITZ!Box 5690 Pro",
        url="https://10.0.0.1:49443",
        username="fritz",
        password="secret",
        model_hint="5690 Pro",
        role="gateway",
    )
    async with httpx.AsyncClient(base_url=cfg.url, transport=httpx.MockTransport(handler)) as http:
        adapter = FritzboxAdapter(cfg, http_client=http)
        snaps = await adapter.poll_all()
        assert len(snaps) == 1
        fb = snaps[0]
        assert fb.role == DeviceRole.GATEWAY
        assert fb.unifi_model == "UXGPRO"
        assert fb.mac == "aa:bb:cc:11:22:33"
        assert fb.interfaces[0].ip == "203.0.113.55"
        assert fb.interfaces[0].rx_bytes == 5000000
        assert fb.vaps[0].essid == "FritzHome"
        assert fb.vaps[0].stations[0].mac == "11:22:33:44:55:66"
        assert fb.arp_table[0].hostname == "opnsense-wan"

        assert await adapter.reboot_device(fb) is True
        assert rebooted is True

        upd = await adapter.check_update(fb)
        assert upd.available is True
        assert upd.latest_version == "8.04"
        assert await adapter.start_update(fb) is True
