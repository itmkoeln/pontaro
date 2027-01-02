"""Real AVM FRITZ!Box TR-064 (SOAP/HTTP(S) Digest Auth) adapter."""

from __future__ import annotations

import ipaddress
import logging
import re
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    LineTelemetry,
    PortForwardRule,
    StationInfo,
    SystemStats,
    UpdateStatus,
    VapInfo,
    VendorAdapter,
    WanGeoInfo,
)
from unifi_bridge.config import FritzboxDeviceConfig, normalize_mac

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FritzboxHardwareProfile:
    model_key: str
    display_name: str
    connection_type: str  # "DSL" | "Glasfaser" | "Kabel" | "Mobilfunk" | "Netzwerk"
    gateway_unifi_model: str
    ap_unifi_model: str
    wan_speed_mbps: int
    lan_ports: int
    radios: tuple[str, ...]  # ("ng",), ("ng", "na"), or ("ng", "na", "6e")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["radios"] = list(self.radios)
        return data


FRITZBOX_PROFILES: dict[str, FritzboxHardwareProfile] = {
    # === Glasfaser (Fiber / FTTH) ===
    "5690 XGS": FritzboxHardwareProfile(
        model_key="5690 XGS",
        display_name="FRITZ!Box 5690 XGS (XGS-PON 10G Fiber · 10G WAN/LAN · Wi-Fi 7)",
        connection_type="Glasfaser",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro-Max",
        wan_speed_mbps=10000,
        lan_ports=5,
        radios=("ng", "na"),
    ),
    "5690 Pro": FritzboxHardwareProfile(
        model_key="5690 Pro",
        display_name="FRITZ!Box 5690 Pro (Glasfaser GPON/AON + DSL · 2.5G · Tri-Band Wi-Fi 7)",
        connection_type="Glasfaser",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na", "6e"),
    ),
    "5690": FritzboxHardwareProfile(
        model_key="5690",
        display_name="FRITZ!Box 5690 (Glasfaser GPON/AON · 2.5G · Dual-Band Wi-Fi 7)",
        connection_type="Glasfaser",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "5590 Fiber": FritzboxHardwareProfile(
        model_key="5590 Fiber",
        display_name="FRITZ!Box 5590 Fiber (Glasfaser GPON/AON/XGS-PON · 2.5G · 4×4 Wi-Fi 6)",
        connection_type="Glasfaser",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U6-Enterprise",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "5530 Fiber": FritzboxHardwareProfile(
        model_key="5530 Fiber",
        display_name="FRITZ!Box 5530 Fiber (Glasfaser GPON/AON/XGS-PON · 2.5G · Wi-Fi 6)",
        connection_type="Glasfaser",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U6-Pro",
        wan_speed_mbps=2500,
        lan_ports=3,
        radios=("ng", "na"),
    ),
    # === DSL (VDSL Supervectoring 35b / G.fast) ===
    "7690": FritzboxHardwareProfile(
        model_key="7690",
        display_name="FRITZ!Box 7690 (VDSL 35b · 2× 2.5G + 2× GbE · Dual-Band Wi-Fi 7)",
        connection_type="DSL",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7682": FritzboxHardwareProfile(
        model_key="7682",
        display_name="FRITZ!Box 7682 (G.fast / VDSL 35b · 2× 2.5G + 2× GbE · Wi-Fi 7)",
        connection_type="DSL",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7590 AX": FritzboxHardwareProfile(
        model_key="7590 AX",
        display_name="FRITZ!Box 7590 AX (VDSL 35b · 1× GbE WAN + 4× GbE · 4×4 Wi-Fi 6)",
        connection_type="DSL",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Pro",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7590": FritzboxHardwareProfile(
        model_key="7590",
        display_name="FRITZ!Box 7590 (VDSL 35b · 1× GbE WAN + 4× GbE · 4×4 Wi-Fi 5)",
        connection_type="DSL",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-PRO",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7530 AX": FritzboxHardwareProfile(
        model_key="7530 AX",
        display_name="FRITZ!Box 7530 AX (VDSL 35b · 4× GbE · Wi-Fi 6)",
        connection_type="DSL",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7530": FritzboxHardwareProfile(
        model_key="7530",
        display_name="FRITZ!Box 7530 (VDSL 35b · 4× GbE · Wi-Fi 5)",
        connection_type="DSL",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-LITE",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "7510": FritzboxHardwareProfile(
        model_key="7510",
        display_name="FRITZ!Box 7510 (VDSL 35b · 1× GbE · Wi-Fi 6 2.4 GHz)",
        connection_type="DSL",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=1,
        radios=("ng",),
    ),
    # === Kabel (DOCSIS 3.1 Cable) ===
    "6690 Cable": FritzboxHardwareProfile(
        model_key="6690 Cable",
        display_name="FRITZ!Box 6690 Cable (DOCSIS 3.1 · 2.5G + 3× GbE · 4×4 Wi-Fi 6)",
        connection_type="Kabel",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U6-Enterprise",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "6670 Cable": FritzboxHardwareProfile(
        model_key="6670 Cable",
        display_name="FRITZ!Box 6670 Cable (DOCSIS 3.1 · 2.5G + 4× GbE · Wi-Fi 7)",
        connection_type="Kabel",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=5,
        radios=("ng", "na"),
    ),
    "6660 Cable": FritzboxHardwareProfile(
        model_key="6660 Cable",
        display_name="FRITZ!Box 6660 Cable (DOCSIS 3.1 · 2.5G + 4× GbE · Wi-Fi 6)",
        connection_type="Kabel",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U6-Pro",
        wan_speed_mbps=2500,
        lan_ports=5,
        radios=("ng", "na"),
    ),
    "6591 Cable": FritzboxHardwareProfile(
        model_key="6591 Cable",
        display_name="FRITZ!Box 6591 Cable (DOCSIS 3.1 · 4× GbE · 4×4 Wi-Fi 5)",
        connection_type="Kabel",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-PRO",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    # === Mobilfunk (5G / LTE) ===
    "6860 5G": FritzboxHardwareProfile(
        model_key="6860 5G",
        display_name="FRITZ!Box 6860 5G (5G/LTE Indoor & Outdoor · PoE · 1× GbE · Wi-Fi 6)",
        connection_type="Mobilfunk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Mesh",
        wan_speed_mbps=1000,
        lan_ports=1,
        radios=("ng", "na"),
    ),
    "6850 5G": FritzboxHardwareProfile(
        model_key="6850 5G",
        display_name="FRITZ!Box 6850 5G v1 (5G/LTE · 4× GbE · Wi-Fi 5)",
        connection_type="Mobilfunk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "6850 LTE": FritzboxHardwareProfile(
        model_key="6850 LTE",
        display_name="FRITZ!Box 6850 LTE v1 (LTE · 4× GbE · Wi-Fi 5)",
        connection_type="Mobilfunk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "6890 LTE": FritzboxHardwareProfile(
        model_key="6890 LTE",
        display_name="FRITZ!Box 6890 LTE (LTE + VDSL Hybrid · 1× GbE WAN + 4× GbE · 4×4 Wi-Fi 5)",
        connection_type="Mobilfunk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-PRO",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "6820 LTE": FritzboxHardwareProfile(
        model_key="6820 LTE",
        display_name="FRITZ!Box 6820 LTE (Kompakt-LTE · 1× GbE · 2.4 GHz Wi-Fi 4)",
        connection_type="Mobilfunk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-LITE",
        wan_speed_mbps=1000,
        lan_ports=1,
        radios=("ng",),
    ),
    # === Netzwerk (Router ohne Modem / 4er-Reihe) ===
    "4690": FritzboxHardwareProfile(
        model_key="4690",
        display_name="FRITZ!Box 4690 (10G WAN + 10G LAN + 3× 2.5G LAN · Wi-Fi 7)",
        connection_type="Netzwerk",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro-Max",
        wan_speed_mbps=10000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "4060": FritzboxHardwareProfile(
        model_key="4060",
        display_name="FRITZ!Box 4060 (2.5G WAN + 3× GbE · Tri-Band Wi-Fi 6)",
        connection_type="Netzwerk",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U6-Enterprise",
        wan_speed_mbps=2500,
        lan_ports=3,
        radios=("ng", "na"),
    ),
    "4050": FritzboxHardwareProfile(
        model_key="4050",
        display_name="FRITZ!Box 4050 (1G WAN + 3× GbE · Wi-Fi 6)",
        connection_type="Netzwerk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=3,
        radios=("ng", "na"),
    ),
    "4040": FritzboxHardwareProfile(
        model_key="4040",
        display_name="FRITZ!Box 4040 (1G WAN + 4× GbE · Wi-Fi 5)",
        connection_type="Netzwerk",
        gateway_unifi_model="UGW3",
        ap_unifi_model="UAP-AC-LITE",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
}

_SORTED_FRITZBOX_MATCHERS: tuple[tuple[str, FritzboxHardwareProfile], ...] = tuple(
    sorted(
        ((k.upper().replace(" ", ""), v) for k, v in FRITZBOX_PROFILES.items()),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)


def match_fritzbox_profile(raw_model: str | None) -> FritzboxHardwareProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "")
    for clean_key, prof in _SORTED_FRITZBOX_MATCHERS:
        if clean_key in norm:
            return prof
    return None


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except (TypeError, ValueError):
        return default


def _build_soap_envelope(service_type: str, action: str, arguments: dict[str, Any] | None = None) -> bytes:
    args_xml = ""
    if arguments:
        args_xml = "".join(f"<{k}>{xml_escape(str(v))}</{k}>" for k, v in arguments.items())
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        "<s:Body>"
        f'<u:{action} xmlns:u="{service_type}">{args_xml}</u:{action}>'
        "</s:Body>"
        "</s:Envelope>"
    )
    return xml.encode("utf-8")


def _parse_soap_response(raw_xml: bytes) -> dict[str, str]:
    """Parse TR-064 SOAP XML response body into a flat tag->text dictionary."""
    root = ET.fromstring(raw_xml)
    result: dict[str, str] = {}
    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
        if tag in ("Envelope", "Body", "Header") or tag.endswith("Response"):
            continue
        if elem.text is not None and len(list(elem)) == 0:
            result[tag] = elem.text.strip()
    return result


class FritzboxAdapter(VendorAdapter):
    """Connects directly to an AVM FRITZ!Box via TR-064 SOAP API (HTTPS 49443 / HTTP 49000)."""

    vendor_name = "fritzbox"

    def __init__(
        self, config: FritzboxDeviceConfig, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._config = config
        self._base_url = config.url.rstrip("/")
        self._owns_client = http_client is None
        auth = (
            httpx.DigestAuth(config.username, config.password)
            if config.password
            else None
        )
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            auth=auth,
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        self._prev_wan_counters: tuple[float, int, int, int, int] | None = None
        self._geo_cache: dict[str, tuple[float, WanGeoInfo]] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def _soap_call(
        self,
        control_url: str,
        service_type: str,
        action: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        body = _build_soap_envelope(service_type, action, arguments)
        resp = await self._http.post(
            control_url,
            content=body,
            headers={
                "Content-Type": 'text/xml; charset="utf-8"',
                "SoapAction": f'"{service_type}#{action}"',
            },
        )
        resp.raise_for_status()
        return _parse_soap_response(resp.content)

    async def _try_soap_call(
        self,
        control_url: str,
        service_type: str,
        action: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, str] | None:
        try:
            return await self._soap_call(control_url, service_type, action, arguments)
        except Exception as exc:
            logger.debug("FRITZ!Box TR-064 %s#%s unavailable: %s", service_type, action, exc)
            return None

    async def poll_all(self) -> list[DeviceSnapshot]:
        dev_info = await self._soap_call(
            "/upnp/control/deviceinfo",
            "urn:dslforum-org:service:DeviceInfo:1",
            "GetInfo",
        )

        raw_model = dev_info.get("NewModelName") or self._config.model_hint or "FRITZ!Box"
        profile = match_fritzbox_profile(raw_model) or match_fritzbox_profile(self._config.model_hint)
        fw_ver = dev_info.get("NewSoftwareVersion") or "FRITZ!OS"
        serial = dev_info.get("NewSerialNumber") or ""
        uptime_sec = max(1, _parse_int(dev_info.get("NewUpTime"), 1))

        # WAN link & traffic counters
        wan_link = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetCommonLinkProperties",
        ) or {}
        wan_addon_res = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetAddonInfos",
        ) or {}
        wan_rx_res = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetTotalBytesReceived",
        ) or {}
        wan_tx_res = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetTotalBytesSent",
        ) or {}
        wan_rx_pkt_res = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetTotalPacketsReceived",
        ) or {}
        wan_tx_pkt_res = await self._try_soap_call(
            "/upnp/control/wancommonifconfig1",
            "urn:dslforum-org:service:WANCommonInterfaceConfig:1",
            "GetTotalPacketsSent",
        ) or {}

        async def _try_wan_action(action: str, value_key: str, empty_sentinel: str) -> dict[str, str]:
            # AVM FRITZ!OS TR-064 uses short control paths (/upnp/control/wanpppconn1 & /upnp/control/wanipconn1)
            # on DSL/Fiber/5690 Pro; keep long paths as compatibility fallback for older/mobile firmware.
            candidates = (
                ("/upnp/control/wanpppconn1", "urn:dslforum-org:service:WANPPPConnection:1"),
                ("/upnp/control/wanipconn1", "urn:dslforum-org:service:WANIPConnection:1"),
                ("/upnp/control/wanipconnection1", "urn:dslforum-org:service:WANIPConnection:1"),
                ("/upnp/control/wanpppconnection1", "urn:dslforum-org:service:WANPPPConnection:1"),
            )
            last_res: dict[str, str] = {}
            for ctrl_url, svc_type in candidates:
                res = await self._try_soap_call(ctrl_url, svc_type, action)
                if res:
                    last_res = res
                    val = str(res.get(value_key) or "").strip()
                    if val and val != empty_sentinel:
                        return res
            return last_res

        wan_ip_res = await _try_wan_action("GetExternalIPAddress", "NewExternalIPAddress", "0.0.0.0")
        wan_ipv6_res = await _try_wan_action("X_AVM_DE_GetExternalIPv6Address", "NewExternalIPv6Address", "::")
        wan_ipv6_prefix_res = await _try_wan_action("X_AVM_DE_GetIPv6Prefix", "NewIPv6Prefix", "::")
        ext_ipv6_list: list[str] = []
        raw_v6 = str(wan_ipv6_res.get("NewExternalIPv6Address") or "").strip()
        if raw_v6 and raw_v6 != "::":
            ext_ipv6_list.append(raw_v6)
        raw_v6_pfx = str(wan_ipv6_prefix_res.get("NewIPv6Prefix") or "").strip()
        raw_v6_len = str(wan_ipv6_prefix_res.get("NewPrefixLength") or "").strip()
        if raw_v6_pfx and raw_v6_pfx != "::":
            pfx_entry = f"{raw_v6_pfx}/{raw_v6_len}" if raw_v6_len else raw_v6_pfx
            if pfx_entry not in ext_ipv6_list:
                ext_ipv6_list.append(pfx_entry)
        wan_status_res = await _try_wan_action("GetStatusInfo", "NewConnectionStatus", "")
        dsl_info = await self._try_soap_call(
            "/upnp/control/wandslifconfig1",
            "urn:dslforum-org:service:WANDSLInterfaceConfig:1",
            "GetInfo",
        ) or {}
        dsl_stats = await self._try_soap_call(
            "/upnp/control/wandslifconfig1",
            "urn:dslforum-org:service:WANDSLInterfaceConfig:1",
            "GetStatisticsTotal",
        ) or {}
        mobile_info = await self._try_soap_call(
            "/upnp/control/wanmobileconn1",
            "urn:dslforum-org:service:WANMobileConnection:1",
            "GetInfo",
        ) or {}
        wan_crc_errors = _parse_int(dsl_stats.get("NewCRCErrors"))
        wan_fec_errors = _parse_int(dsl_stats.get("NewFECErrors"))
        down_bps = _parse_int(wan_link.get("NewLayer1DownstreamMaxBitRate"))
        up_bps = _parse_int(wan_link.get("NewLayer1UpstreamMaxBitRate"))
        access_type = str(wan_link.get("NewWANAccessType") or (profile.connection_type if profile else "")).strip()
        line_telemetry: LineTelemetry | None = None
        if dsl_info or dsl_stats or mobile_info or access_type:
            def _opt_db(raw_val: Any) -> float | None:
                if raw_val is None or str(raw_val).strip() == "":
                    return None
                v = _parse_int(raw_val)
                # TR-064 reports SNR/attenuation in 0.1 dB units when > 100
                return round(v / 10.0, 1) if v > 100 else float(v)

            def _opt_int(raw_val: Any) -> int | None:
                if raw_val is None or str(raw_val).strip() == "":
                    return None
                return _parse_int(raw_val)

            line_telemetry = LineTelemetry(
                access_type=access_type or "WAN",
                down_sync_kbps=_parse_int(dsl_info.get("NewDownstreamCurrRate")) or (down_bps // 1000),
                up_sync_kbps=_parse_int(dsl_info.get("NewUpstreamCurrRate")) or (up_bps // 1000),
                snr_down_db=_opt_db(dsl_info.get("NewDownstreamNoiseMargin")),
                snr_up_db=_opt_db(dsl_info.get("NewUpstreamNoiseMargin")),
                attenuation_down_db=_opt_db(dsl_info.get("NewDownstreamAttenuation")),
                crc_errors=wan_crc_errors,
                fec_errors=wan_fec_errors,
                modulation=str(dsl_info.get("NewModulationType") or ""),
                cellular_rsrp_dbm=_opt_int(mobile_info.get("NewRSRP") or mobile_info.get("NewX_AVM-DE_RSRP")),
                cellular_rsrq_db=_opt_int(mobile_info.get("NewRSRQ") or mobile_info.get("NewX_AVM-DE_RSRQ")),
                cellular_sinr_db=_opt_int(mobile_info.get("NewSINR") or mobile_info.get("NewX_AVM-DE_SINR")),
                cellular_band=str(mobile_info.get("NewBand") or mobile_info.get("NewX_AVM-DE_Band") or ""),
                cellular_operator=str(mobile_info.get("NewNetworkName") or mobile_info.get("NewCurrentAccessTechnology") or ""),
            )

        # Port-Forwarding rules via TR-064 WANIPConnection:1
        port_forwards: list[PortForwardRule] = []
        pm_cnt_res = await self._try_soap_call(
            "/upnp/control/wanipconnection1",
            "urn:dslforum-org:service:WANIPConnection:1",
            "GetPortMappingNumberOfEntries",
        )
        pm_count = min(64, _parse_int((pm_cnt_res or {}).get("NewPortMappingNumberOfEntries")))
        for pm_idx in range(pm_count):
            pm = await self._try_soap_call(
                "/upnp/control/wanipconnection1",
                "urn:dslforum-org:service:WANIPConnection:1",
                "GetGenericPortMappingEntry",
                {"NewPortMappingIndex": pm_idx},
            )
            if not pm:
                continue
            port_forwards.append(
                PortForwardRule(
                    name=str(pm.get("NewPortMappingDescription") or f"Port-{pm_idx + 1}"),
                    protocol=str(pm.get("NewProtocol") or "TCP").lower(),
                    external_port=str(pm.get("NewExternalPort") or ""),
                    internal_ip=str(pm.get("NewInternalClient") or ""),
                    internal_port=str(pm.get("NewInternalPort") or ""),
                    enabled=str(pm.get("NewEnabled") or "1") in ("1", "true", "True"),
                )
            )

        rx_bytes = _parse_int(
            wan_addon_res.get("NewX_AVM_DE_TotalBytesReceived64")
            or wan_addon_res.get("NewTotalBytesReceived")
            or wan_rx_res.get("NewTotalBytesReceived")
        )
        tx_bytes = _parse_int(
            wan_addon_res.get("NewX_AVM_DE_TotalBytesSent64")
            or wan_addon_res.get("NewTotalBytesSent")
            or wan_tx_res.get("NewTotalBytesSent")
        )
        rx_packets = _parse_int(wan_rx_pkt_res.get("NewTotalPacketsReceived"))
        tx_packets = _parse_int(wan_tx_pkt_res.get("NewTotalPacketsSent"))

        now_mono = time.monotonic()
        rx_bytes_r = tx_bytes_r = rx_packets_r = tx_packets_r = 0.0
        if self._prev_wan_counters is not None:
            dt = now_mono - self._prev_wan_counters[0]
            if dt > 0.05:
                rx_bytes_r = max(0.0, (rx_bytes - self._prev_wan_counters[1]) / dt)
                tx_bytes_r = max(0.0, (tx_bytes - self._prev_wan_counters[2]) / dt)
                rx_packets_r = max(0.0, (rx_packets - self._prev_wan_counters[3]) / dt)
                tx_packets_r = max(0.0, (tx_packets - self._prev_wan_counters[4]) / dt)
        self._prev_wan_counters = (now_mono, rx_bytes, tx_bytes, rx_packets, tx_packets)

        # Prefer FRITZ!Box's native real-time 1s WAN byte rate (GetAddonInfos) when available
        if "NewByteReceiveRate" in wan_addon_res:
            rx_bytes_r = float(max(0, _parse_int(wan_addon_res.get("NewByteReceiveRate"))))
        if "NewByteSendRate" in wan_addon_res:
            tx_bytes_r = float(max(0, _parse_int(wan_addon_res.get("NewByteSendRate"))))

        down_bps = _parse_int(wan_link.get("NewLayer1DownstreamMaxBitRate"))
        wan_speed_mbps = (
            max(1, down_bps // 1_000_000)
            if down_bps >= 1_000_000
            else (profile.wan_speed_mbps if profile else 1000)
        )
        wan_up = str(wan_status_res.get("NewConnectionStatus") or wan_link.get("NewPhysicalLinkStatus") or "Up").lower() in ("connected", "up")
        ext_ip = wan_ip_res.get("NewExternalIPAddress") or ""

        # WLAN interfaces (1=2.4GHz, 2=5GHz, 3=6GHz/Guest)
        vaps: list[VapInfo] = []
        primary_bssid: str | None = None
        radio_defaults = ("ng", "na", "6e")
        for idx in (1, 2, 3):
            svc = f"urn:dslforum-org:service:WLANConfiguration:{idx}"
            ctrl = f"/upnp/control/wlanconfig{idx}"
            w_info = await self._try_soap_call(ctrl, svc, "GetInfo")
            if not w_info or not w_info.get("NewSSID"):
                continue
            raw_bssid = w_info.get("NewBSSID") or ""
            bssid = ""
            if raw_bssid:
                try:
                    bssid = normalize_mac(raw_bssid)
                    if primary_bssid is None:
                        primary_bssid = bssid
                except ValueError:
                    pass
            enabled = str(w_info.get("NewEnable") or "1") in ("1", "true", "True")
            channel = _parse_int(w_info.get("NewChannel"), 6 if idx == 1 else 36)
            radio = radio_defaults[idx - 1]
            if idx == 3 and (profile is None or "6e" not in profile.radios):
                radio = "na"

            stations: list[StationInfo] = []
            assoc_res = await self._try_soap_call(ctrl, svc, "GetTotalAssociations")
            total_sta = min(128, _parse_int(assoc_res.get("NewTotalAssociations") if assoc_res else 0))
            for sta_idx in range(total_sta):
                sta_raw = await self._try_soap_call(
                    ctrl, svc, "GetGenericAssociatedDeviceInfo", {"NewAssociatedDeviceIndex": sta_idx}
                )
                if not sta_raw or not sta_raw.get("NewAssociatedDeviceMACAddress"):
                    continue
                try:
                    sta_mac = normalize_mac(sta_raw["NewAssociatedDeviceMACAddress"])
                except ValueError:
                    continue
                sig_pct = _parse_int(sta_raw.get("NewX_AVM-DE_SignalStrength"), 70)
                signal_dbm = max(-95, min(-30, -95 + int(sig_pct * 0.65)))
                speed_kbps = _parse_int(sta_raw.get("NewX_AVM-DE_Speed"), 0) * 1000
                stations.append(
                    StationInfo(
                        mac=sta_mac,
                        ip=sta_raw.get("NewAssociatedDeviceIPAddress") or "",
                        signal_dbm=signal_dbm,
                        rssi=max(1, signal_dbm + 95),
                        rx_rate_kbps=speed_kbps,
                        tx_rate_kbps=speed_kbps,
                    )
                )

            vaps.append(
                VapInfo(
                    essid=w_info["NewSSID"],
                    bssid=bssid or "00:00:00:00:00:00",
                    radio=radio,
                    channel=channel,
                    is_guest=(idx == 3 and radio != "6e"),
                    up=enabled,
                    stations=stations,
                )
            )

        # Hosts / ARP table
        arp_table: list[ArpEntry] = []
        hosts_cnt_res = await self._try_soap_call(
            "/upnp/control/hosts",
            "urn:dslforum-org:service:Hosts:1",
            "GetHostNumberOfEntries",
        )
        host_count = min(256, _parse_int(hosts_cnt_res.get("NewHostNumberOfEntries") if hosts_cnt_res else 0))
        for h_idx in range(host_count):
            h = await self._try_soap_call(
                "/upnp/control/hosts",
                "urn:dslforum-org:service:Hosts:1",
                "GetGenericHostEntry",
                {"NewIndex": h_idx},
            )
            if not h or str(h.get("NewActive") or "0") not in ("1", "true", "True"):
                continue
            raw_mac = h.get("NewMACAddress")
            ip_val = h.get("NewIPAddress") or ""
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(raw_mac)
            except ValueError:
                continue
            arp_table.append(
                ArpEntry(
                    mac=norm_mac,
                    ip=ip_val,
                    interface=h.get("NewInterfaceType") or "LAN",
                    hostname=h.get("NewHostName") or "",
                )
            )

        # Resolve device MAC (config override -> serial if MAC-formatted -> WLAN BSSID)
        primary_mac = self._config.mac
        if not primary_mac and serial and len(re.sub(r"[^0-9a-fA-F]", "", serial)) == 12:
            primary_mac = normalize_mac(serial)
        if not primary_mac:
            primary_mac = primary_bssid
        if not primary_mac:
            raise RuntimeError(
                f"FRITZ!Box {self._config.name} lieferte keine MAC-Adresse; bitte 'mac' in der Konfiguration setzen"
            )

        role = self._resolve_role(ext_ip, vaps)
        if self._config.unifi_model:
            unifi_model = self._config.unifi_model
        elif role == DeviceRole.SWITCH:
            unifi_model = "US8P60"
        elif profile:
            unifi_model = profile.ap_unifi_model if role == DeviceRole.AP else profile.gateway_unifi_model
        else:
            unifi_model = "U6-Pro" if role == DeviceRole.AP else "UXGPRO"
        mgmt_ip = urlparse(self._base_url).hostname or ""

        interfaces = [
            InterfaceInfo(
                name="WAN",
                mac=primary_mac,
                ip=ext_ip or mgmt_ip,
                up=wan_up,
                speed_mbps=wan_speed_mbps,
                full_duplex=True,
                is_wan=True,
                rx_bytes=rx_bytes,
                tx_bytes=tx_bytes,
                rx_packets=rx_packets,
                tx_packets=tx_packets,
                rx_bytes_r=rx_bytes_r,
                tx_bytes_r=tx_bytes_r,
                rx_packets_r=rx_packets_r,
                tx_packets_r=tx_packets_r,
                rx_errors=wan_crc_errors,
                ipv6_addresses=ext_ipv6_list,
            ),
            InterfaceInfo(
                name="LAN",
                mac=primary_mac,
                ip=mgmt_ip,
                up=True,
                speed_mbps=profile.wan_speed_mbps if profile else 1000,
                full_duplex=True,
                is_wan=False,
            ),
        ]

        wan_geo: dict[str, WanGeoInfo] = {}
        if ext_ip and self._is_public_ipv4(ext_ip):
            geo_info = await self._lookup_geoip(ext_ip)
            if geo_info is not None:
                wan_geo["WAN"] = geo_info

        return [
            DeviceSnapshot(
                vendor=self.vendor_name,
                device_id=f"fritzbox:{primary_mac}",
                mac=primary_mac,
                name=self._config.name or raw_model,
                ip=mgmt_ip,
                role=role,
                unifi_model=unifi_model,
                firmware_version=f"{raw_model} · {fw_ver}",
                uptime_seconds=uptime_sec,
                serial=serial,
                sys_stats=SystemStats(),
                interfaces=interfaces,
                vaps=vaps,
                arp_table=arp_table,
                wan_geo_info=wan_geo,
                line_telemetry=line_telemetry,
                port_forwards=port_forwards,
            )
        ]

    @staticmethod
    def _is_public_ipv4(ip_str: str) -> bool:
        try:
            addr = ipaddress.ip_address(ip_str.strip())
            return addr.version == 4 and addr.is_global
        except ValueError:
            return False

    async def _lookup_geoip(self, target_ip: str) -> WanGeoInfo | None:
        now = time.monotonic()
        cached = self._geo_cache.get(target_ip)
        if cached is not None and (now - cached[0]) < 21600.0:
            return cached[1]
        if not self._owns_client:
            return None
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(4.0)) as client:
                resp = await client.get(f"https://ipwho.is/{target_ip}")
                if resp.status_code != 200:
                    return None
                data = resp.json()
                if not isinstance(data, dict) or data.get("success") is False:
                    return None
                conn = data.get("connection") or {}
                tz = data.get("timezone") or {}
                info = WanGeoInfo(
                    address=str(data.get("ip") or target_ip),
                    isp_name=str(conn.get("isp") or conn.get("org") or ""),
                    isp_organization=str(conn.get("org") or conn.get("isp") or ""),
                    asn=_parse_int(conn.get("asn")) or None,
                    city=str(data.get("city") or ""),
                    region=str(data.get("region") or ""),
                    country_code=str(data.get("country_code") or ""),
                    country_name=str(data.get("country") or ""),
                    latitude=float(data["latitude"]) if data.get("latitude") is not None else None,
                    longitude=float(data["longitude"]) if data.get("longitude") is not None else None,
                    timezone=str(tz.get("id") or "") if isinstance(tz, dict) else str(tz or ""),
                )
                self._geo_cache[target_ip] = (now, info)
                return info
        except Exception as exc:
            logger.debug("FRITZ!Box GeoIP lookup (%s) skipped: %s", target_ip, exc)
            return None

    def _resolve_role(self, ext_ip: str, vaps: list[VapInfo]) -> DeviceRole:
        if self._config.role == "gateway":
            return DeviceRole.GATEWAY
        if self._config.role == "ap":
            return DeviceRole.AP
        if self._config.role in ("switch", "wan_feed_only"):
            return DeviceRole.SWITCH
        if ext_ip and ext_ip != "0.0.0.0":
            return DeviceRole.GATEWAY
        if vaps:
            return DeviceRole.AP
        return DeviceRole.GATEWAY

    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real TR-064 reboot on FRITZ!Box %s", device.name)
        await self._soap_call(
            "/upnp/control/deviceconfig",
            "urn:dslforum-org:service:DeviceConfig:1",
            "Reboot",
        )
        return True

    async def _set_wan_access(self, client_mac: str, client_ip: str | None, disallow: bool) -> bool:
        target_ip = client_ip
        if not target_ip:
            host = await self._try_soap_call(
                "/upnp/control/hosts",
                "urn:dslforum-org:service:Hosts:1",
                "GetSpecificHostEntry",
                {"NewMACAddress": client_mac.upper()},
            )
            target_ip = (host or {}).get("NewIPAddress") or ""
        if not target_ip:
            logger.warning("Cannot %s %s on FRITZ!Box: IP unknown", "block" if disallow else "unblock", client_mac)
            return False
        await self._soap_call(
            "/upnp/control/x_hostfilter",
            "urn:dslforum-org:service:X_AVM-DE_HostFilter:1",
            "DisallowWANAccessByIP",
            {"NewIPv4Address": target_ip, "NewDisallow": "1" if disallow else "0"},
        )
        logger.info("FRITZ!Box HostFilter DisallowWANAccessByIP(%s) = %s", target_ip, disallow)
        return True

    async def block_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        return await self._set_wan_access(client_mac, client_ip, disallow=True)

    async def unblock_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        return await self._set_wan_access(client_mac, client_ip, disallow=False)

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        """Check AVM update servers via TR-064 UserInterface:1 (CheckUpdate + GetInfo)."""
        await self._try_soap_call(
            "/upnp/control/userif",
            "urn:dslforum-org:service:UserInterface:1",
            "CheckUpdate",
        )
        info = await self._soap_call(
            "/upnp/control/userif",
            "urn:dslforum-org:service:UserInterface:1",
            "GetInfo",
        )
        available = str(info.get("NewUpgradeAvailable") or "0") in ("1", "true", "True")
        latest = info.get("NewX_AVM-DE_Version") or ""
        return UpdateStatus(
            available=available,
            current_version=device.firmware_version,
            latest_version=latest,
        )

    async def start_update(self, device: DeviceSnapshot) -> bool:
        """Trigger native signed FRITZ!OS online update via TR-064 UserInterface:1."""
        logger.warning("Executing real TR-064 FRITZ!OS online update on %s", device.name)
        try:
            await self._soap_call(
                "/upnp/control/userif",
                "urn:dslforum-org:service:UserInterface:1",
                "X_AVM-DE_DoUpdate",
            )
            return True
        except Exception:
            await self._soap_call(
                "/upnp/control/userif",
                "urn:dslforum-org:service:UserInterface:1",
                "DoUpdate",
            )
            return True
