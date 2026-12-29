"""Real AVM FRITZ!Box TR-064 (SOAP/HTTP(S) Digest Auth) adapter."""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    StationInfo,
    SystemStats,
    UpdateStatus,
    VapInfo,
    VendorAdapter,
)
from unifi_bridge.config import FritzboxDeviceConfig, normalize_mac

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FritzboxHardwareProfile:
    model_key: str
    display_name: str
    gateway_unifi_model: str
    ap_unifi_model: str
    wan_speed_mbps: int
    lan_ports: int
    radios: tuple[str, ...]  # ("ng", "na") or ("ng", "na", "6e")


FRITZBOX_PROFILES: dict[str, FritzboxHardwareProfile] = {
    "5690 Pro": FritzboxHardwareProfile(
        model_key="5690 Pro",
        display_name="AVM FRITZ!Box 5690 Pro (Fiber/VDSL · 2.5G · Tri-Band Wi-Fi 7)",
        gateway_unifi_model="UXGPRO",
        ap_unifi_model="U7-Pro",
        wan_speed_mbps=2500,
        lan_ports=4,
        radios=("ng", "na", "6e"),
    ),
    "6850 5G": FritzboxHardwareProfile(
        model_key="6850 5G",
        display_name="AVM FRITZ!Box 6850 5G v1 (5G/LTE · 4× GbE · Wi-Fi 5)",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
    "6850 LTE": FritzboxHardwareProfile(
        model_key="6850 LTE",
        display_name="AVM FRITZ!Box 6850 LTE v1 (LTE · 4× GbE · Wi-Fi 5)",
        gateway_unifi_model="UGW3",
        ap_unifi_model="U6-Lite",
        wan_speed_mbps=1000,
        lan_ports=4,
        radios=("ng", "na"),
    ),
}


def match_fritzbox_profile(raw_model: str | None) -> FritzboxHardwareProfile | None:
    if not raw_model:
        return None
    norm = raw_model.upper().replace(" ", "")
    for key, prof in FRITZBOX_PROFILES.items():
        if key.upper().replace(" ", "") in norm:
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

        wan_ip_res = await self._try_soap_call(
            "/upnp/control/wanipconnection1",
            "urn:dslforum-org:service:WANIPConnection:1",
            "GetExternalIPAddress",
        ) or await self._try_soap_call(
            "/upnp/control/wanpppconnection1",
            "urn:dslforum-org:service:WANPPPConnection:1",
            "GetExternalIPAddress",
        ) or {}
        wan_status_res = await self._try_soap_call(
            "/upnp/control/wanipconnection1",
            "urn:dslforum-org:service:WANIPConnection:1",
            "GetStatusInfo",
        ) or {}

        rx_bytes = _parse_int(wan_rx_res.get("NewTotalBytesReceived"))
        tx_bytes = _parse_int(wan_tx_res.get("NewTotalBytesSent"))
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
        unifi_model = self._config.unifi_model or (
            (profile.ap_unifi_model if role == DeviceRole.AP else profile.gateway_unifi_model)
            if profile
            else ("U6-Pro" if role == DeviceRole.AP else "UGW3")
        )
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
            )
        ]

    def _resolve_role(self, ext_ip: str, vaps: list[VapInfo]) -> DeviceRole:
        if self._config.role == "gateway":
            return DeviceRole.GATEWAY
        if self._config.role == "ap":
            return DeviceRole.AP
        if self._config.role == "switch":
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
