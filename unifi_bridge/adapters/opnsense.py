"""Real OPNsense REST API adapter (Gateway / Firewall)."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    GatewayHealth,
    InterfaceInfo,
    PortForwardRule,
    SpeedtestResult,
    SystemStats,
    UpdateStatus,
    VendorAdapter,
    VpnTunnelInfo,
    WanGeoInfo,
)
from unifi_bridge.config import OpnsenseConfig, normalize_mac

logger = logging.getLogger(__name__)


def _parse_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


def _parse_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _parse_opnsense_uptime(raw: Any) -> int:
    """Parse OPNsense uptime formats like '12 days, 04:15:30', '04:15:30', or integer seconds."""
    if isinstance(raw, (int, float)):
        return max(1, int(raw))
    text = str(raw or "").strip()
    if not text:
        return 1
    if text.isdigit():
        return max(1, int(text))

    total = 0
    days_match = re.search(r"(\d+)\s+day", text)
    if days_match:
        total += int(days_match.group(1)) * 86400
    hms_match = re.search(r"(\d+):(\d+):(\d+)", text)
    if hms_match:
        total += int(hms_match.group(1)) * 3600 + int(hms_match.group(2)) * 60 + int(hms_match.group(3))
    else:
        hm_match = re.search(r"(\d+):(\d+)", text)
        if hm_match:
            total += int(hm_match.group(1)) * 3600 + int(hm_match.group(2)) * 60
    return max(1, total)


def _parse_speed_mbps(media_str: Any, device_name: Any = None) -> int:
    text = str(media_str or "").lower()
    if "100g" in text:
        return 100000
    if "40g" in text:
        return 40000
    if "25g" in text:
        return 25000
    if "10g" in text or "10000" in text:
        return 10000
    if "5000" in text or "5g" in text:
        return 5000
    if "2500" in text or "2.5g" in text:
        return 2500
    if "1000" in text:
        return 1000
    if "100" in text:
        return 100
    if "10base" in text:
        return 10
    # VMware VMXNET3 (vmx*) and VirtIO/10G NICs often report 'autoselect' without speed string
    dev = str(device_name or "").lower()
    if dev.startswith(("vmx", "ix", "ixl", "mlx", "mce")):
        return 10000
    return 1000


def _cidr_to_netmask(prefix_len: int) -> str:
    try:
        return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix_len}").netmask)
    except ValueError:
        return "255.255.255.0"


class OpnsenseAdapter(VendorAdapter):
    """Connects directly to an OPNsense firewall via its REST API."""

    vendor_name = "opnsense"

    def __init__(self, config: OpnsenseConfig, http_client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._base_url = config.url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            auth=(config.api_key, config.api_secret),
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        self._last_arp_by_mac: dict[str, str] = {}
        self._last_http_error: str | None = None
        self._any_http_ok: bool = False
        # Tracks (monotonic_ts, rx_bytes, tx_bytes, rx_packets, tx_packets) per interface for real rate graphs
        self._prev_if_counters: dict[str, tuple[float, int, int, int, int]] = {}
        # Cached (monotonic_ts, WanGeoInfo) per cache key ("WAN:<ip>" / "WAN2:<ip>") with 6h TTL
        self._geo_cache: dict[str, tuple[float, WanGeoInfo]] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def _get_json(self, path: str) -> Any:
        resp = await self._http.get(path)
        resp.raise_for_status()
        return resp.json()

    async def _try_get_json(self, *paths: str) -> Any:
        for path in paths:
            try:
                resp = await self._http.get(path)
                if resp.status_code == 200:
                    self._any_http_ok = True
                    return resp.json()
                self._last_http_error = f"HTTP {resp.status_code} auf {path}"
            except Exception as exc:
                self._last_http_error = f"{type(exc).__name__}: {exc}"
                logger.debug("OPNsense optional endpoint %s failed: %s", path, exc)
        return None

    async def poll_all(self) -> list[DeviceSnapshot]:
        if not self._config.enabled:
            return []

        self._last_http_error = None
        self._any_http_ok = False
        sys_time = await self._try_get_json("/api/diagnostics/system/systemTime") or {}
        sys_res = await self._try_get_json("/api/diagnostics/system/systemResources") or {}
        fw_info = await self._try_get_json("/api/core/firmware/info", "/api/core/firmware/status") or {}
        if_stats_raw = await self._try_get_json("/api/diagnostics/interface/getInterfaceStatistics") or {}
        if_cfg_raw = await self._try_get_json("/api/diagnostics/interface/getInterfaceConfig") or {}
        overview_raw = await self._try_get_json("/api/interfaces/overview/export")
        dev_to_meta: dict[str, tuple[str, str]] = {}
        if isinstance(overview_raw, list):
            for row in overview_raw:
                if not isinstance(row, dict):
                    continue
                dev_name = str(row.get("device") or "").strip()
                ident = str(row.get("identifier") or "").strip()
                descr = str(row.get("description") or ident or dev_name).strip()
                if dev_name and (ident or descr):
                    dev_to_meta[dev_name.lower()] = (ident.lower(), descr)
                if ident and descr:
                    dev_to_meta[ident.lower()] = (ident.lower(), descr)
        if not if_cfg_raw and isinstance(overview_raw, list):
            converted: dict[str, Any] = {}
            for row in overview_raw:
                if not isinstance(row, dict):
                    continue
                key = str(row.get("identifier") or row.get("device") or "").strip()
                if not key:
                    continue
                addr4 = str(row.get("addr4") or "").strip()
                ip4, bits4 = (addr4.split("/", 1) + ["24"])[:2] if addr4 else ("", "24")
                converted[key] = {
                    "macaddr": row.get("macaddr") or row.get("macaddr_hw") or row.get("mac"),
                    "device": row.get("device") or key,
                    "description": row.get("description") or key,
                    "status": row.get("status") or "up",
                    "media": row.get("media") or "",
                    "ipv4": [{"ipaddr": ip4, "subnetbits": bits4}] if ip4 else [],
                    "ipv6": [row["addr6"]] if row.get("addr6") else [],
                }
            if_cfg_raw = converted
        if not self._any_http_ok:
            raise RuntimeError(
                f"OPNsense unter {self._base_url} nicht erreichbar oder Authentifizierung fehlgeschlagen ({self._last_http_error or 'keine Antwort'})"
            )
        arp_raw = await self._try_get_json(
            "/api/diagnostics/interface/getArp",
            "/api/diagnostics/interface/get_arp",
        ) or []
        dhcp_raw = await self._try_get_json(
            "/api/dhcpv4/leases/searchLease",
            "/api/kea/leases4/search",
        ) or {}
        gw_status_raw = await self._try_get_json("/api/routes/gateway/status") or {}
        sys_temp_raw = await self._try_get_json("/api/diagnostics/system/systemTemperature") or []
        wg_raw = await self._try_get_json("/api/wireguard/service/show") or {}
        ipsec_raw = await self._try_get_json("/api/ipsec/sessions/search_phase1") or {}
        ovpn_raw = await self._try_get_json("/api/openvpn/service/search_sessions") or {}
        speedtest_raw = await self._try_get_json("/api/speedtest/service/showstat") or {}
        dnat_raw = await self._try_get_json("/api/firewall/d_nat/search_rule") or {}

        # System telemetry
        uptime_seconds = _parse_opnsense_uptime(sys_time.get("uptime"))
        loadavg_raw = str(sys_time.get("loadavg", "0, 0, 0"))
        load_parts = [_parse_float(x) for x in loadavg_raw.split(",")[:3]]
        while len(load_parts) < 3:
            load_parts.append(0.0)

        mem_info = sys_res.get("memory", {}) if isinstance(sys_res, dict) else {}
        mem_total = _parse_int(mem_info.get("total"))
        mem_used = _parse_int(mem_info.get("used"))
        mem_pct = (mem_used / mem_total * 100.0) if mem_total > 0 else _parse_float(mem_info.get("used_frmt"))

        cpu_pct = 0.0
        if isinstance(sys_res, dict) and "cpu" in sys_res:
            cpu_val = sys_res["cpu"]
            if isinstance(cpu_val, dict):
                cpu_pct = _parse_float(cpu_val.get("used") or cpu_val.get("total"))
            else:
                cpu_pct = _parse_float(cpu_val)

        firmware_version = (
            str(fw_info.get("product_version") or fw_info.get("os_version") or "OPNsense")
            if isinstance(fw_info, dict)
            else "OPNsense"
        )

        # Build DHCP hostname lookup by MAC
        dhcp_hostnames: dict[str, str] = {}
        dhcp_rows = dhcp_raw.get("rows", []) if isinstance(dhcp_raw, dict) else []
        for row in dhcp_rows:
            if not isinstance(row, dict):
                continue
            raw_mac = row.get("mac") or row.get("hwaddr")
            hostname = str(row.get("hostname") or "").strip()
            if raw_mac and hostname:
                try:
                    dhcp_hostnames[normalize_mac(str(raw_mac))] = hostname
                except ValueError:
                    pass

        # Parse interfaces
        interfaces: list[InterfaceInfo] = []
        stats_map = if_stats_raw.get("statistics", if_stats_raw) if isinstance(if_stats_raw, dict) else {}
        if isinstance(if_cfg_raw, dict) and if_cfg_raw:
            for if_name, cfg in if_cfg_raw.items():
                if not isinstance(cfg, dict) or if_name.startswith(("lo", "pflog", "enc", "pfsync")):
                    continue
                raw_mac = cfg.get("macaddr") or cfg.get("macaddr_hw") or cfg.get("mac")
                if not raw_mac:
                    continue
                try:
                    iface_mac = normalize_mac(str(raw_mac))
                except ValueError:
                    continue

                ip_addr = ""
                netmask = "255.255.255.0"
                ipv4_list = cfg.get("ipv4") or []
                if isinstance(ipv4_list, list) and ipv4_list:
                    first_v4 = ipv4_list[0]
                    if isinstance(first_v4, dict):
                        ip_addr = str(first_v4.get("ipaddr") or "")
                        subnetbits = _parse_int(first_v4.get("subnetbits"), 24)
                        netmask = _cidr_to_netmask(subnetbits)
                elif isinstance(cfg.get("ipaddr"), str):
                    ip_addr = cfg["ipaddr"]

                ipv6_addrs: list[str] = []
                for v6 in (cfg.get("ipv6") or []) if isinstance(cfg.get("ipv6"), list) else []:
                    if isinstance(v6, dict) and v6.get("ipaddr"):
                        bits = v6.get("subnetbits")
                        addr_str = f"{v6['ipaddr']}/{bits}" if bits else str(v6["ipaddr"])
                        ipv6_addrs.append(addr_str)
                    elif isinstance(v6, str) and v6:
                        ipv6_addrs.append(v6)

                st = self._find_interface_stat(stats_map, if_name, cfg.get("device"))
                status_str = str(cfg.get("status") or "up").lower()
                is_up = status_str not in ("down", "no carrier", "inactive")

                dev_key = str(cfg.get("device") or if_name).lower()
                mapped_ident, mapped_descr = dev_to_meta.get(dev_key) or dev_to_meta.get(if_name.lower()) or ("", "")
                effective_descr = str(cfg.get("description") or mapped_descr or if_name)
                desc = effective_descr.lower()
                # Skip unassigned interfaces (e.g. unused vmx3..vmx7 with no IP and no description)
                if not ip_addr and (not mapped_ident or "unassigned" in desc):
                    continue

                want_wan = self._config.wan_interface.lower()
                is_wan = (
                    if_name.lower() == want_wan
                    or dev_key == want_wan
                    or mapped_ident == want_wan
                    or desc == want_wan
                )
                want_wan2 = self._config.wan2_interface.lower() if self._config.wan2_interface else ""
                is_wan2 = bool(
                    want_wan2
                    and (
                        if_name.lower() == want_wan2
                        or dev_key == want_wan2
                        or mapped_ident == want_wan2
                        or desc == want_wan2
                    )
                )

                rx_bytes = _parse_int(st.get("received-bytes") or st.get("bytes received"))
                tx_bytes = _parse_int(st.get("sent-bytes") or st.get("bytes transmitted"))
                rx_packets = _parse_int(st.get("received-packets") or st.get("packets received"))
                tx_packets = _parse_int(st.get("sent-packets") or st.get("packets transmitted"))

                now_mono = time.monotonic()
                rx_bytes_r = 0.0
                tx_bytes_r = 0.0
                rx_packets_r = 0.0
                tx_packets_r = 0.0
                prev = self._prev_if_counters.get(if_name)
                if prev is not None:
                    dt = now_mono - prev[0]
                    if dt > 0.05:
                        rx_bytes_r = max(0.0, (rx_bytes - prev[1]) / dt)
                        tx_bytes_r = max(0.0, (tx_bytes - prev[2]) / dt)
                        rx_packets_r = max(0.0, (rx_packets - prev[3]) / dt)
                        tx_packets_r = max(0.0, (tx_packets - prev[4]) / dt)
                self._prev_if_counters[if_name] = (now_mono, rx_bytes, tx_bytes, rx_packets, tx_packets)

                interfaces.append(
                    InterfaceInfo(
                        name=effective_descr,
                        mac=iface_mac,
                        ip=ip_addr,
                        netmask=netmask,
                        up=is_up,
                        speed_mbps=_parse_speed_mbps(cfg.get("media"), cfg.get("device") or if_name),
                        full_duplex="half" not in str(cfg.get("media") or "").lower(),
                        is_wan=is_wan,
                        is_wan2=is_wan2,
                        rx_bytes=rx_bytes,
                        tx_bytes=tx_bytes,
                        rx_packets=rx_packets,
                        tx_packets=tx_packets,
                        rx_errors=_parse_int(st.get("received-errors") or st.get("input errors")),
                        tx_errors=_parse_int(st.get("sent-errors") or st.get("output errors")),
                        rx_dropped=_parse_int(st.get("dropped-packets")),
                        rx_bytes_r=rx_bytes_r,
                        tx_bytes_r=tx_bytes_r,
                        rx_packets_r=rx_packets_r,
                        tx_packets_r=tx_packets_r,
                        ipv6_addresses=ipv6_addrs,
                    )
                )

        # Parse ARP table
        arp_table: list[ArpEntry] = []
        arp_entries = arp_raw if isinstance(arp_raw, list) else arp_raw.get("rows", []) if isinstance(arp_raw, dict) else []
        self._last_arp_by_mac.clear()
        for entry in arp_entries:
            if not isinstance(entry, dict):
                continue
            raw_mac = entry.get("mac")
            ip_val = str(entry.get("ip") or "").strip()
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            hostname = str(entry.get("hostname") or "").strip() or dhcp_hostnames.get(norm_mac, "")
            self._last_arp_by_mac[norm_mac] = ip_val
            arp_table.append(
                ArpEntry(
                    mac=norm_mac,
                    ip=ip_val,
                    interface=str(entry.get("intf_description") or entry.get("intf") or ""),
                    hostname=hostname,
                )
            )

        # Determine primary MAC and IP for UniFi device identity
        primary_mac = self._config.mac
        if not primary_mac:
            wan = next((i for i in interfaces if i.is_wan), None)
            lan = next((i for i in interfaces if not i.is_wan), None)
            chosen = lan or wan
            if chosen is None:
                raise RuntimeError("OPNsense returned no interfaces with MAC addresses; set 'opnsense.mac' in config")
            primary_mac = chosen.mac

        parsed_url = urlparse(self._base_url)
        mgmt_ip = parsed_url.hostname or ""
        lan_iface = next((i for i in interfaces if not i.is_wan and i.ip), None)
        if lan_iface and not mgmt_ip:
            mgmt_ip = lan_iface.ip

        # Parse OPNsense dpinger gateway latency & packet loss for Dual-WAN UniFi Gateway graphs
        gateway_health, gateway_health_wan2 = self._parse_dual_wan_health(
            gw_status_raw,
            wan1_name=self._config.wan_interface,
            wan2_name=self._config.wan2_interface,
        )

        # System temperatures (/api/diagnostics/system/systemTemperature)
        temp_c: float | None = None
        temperatures: list[dict[str, object]] = []
        if isinstance(sys_temp_raw, list):
            for sensor in sys_temp_raw:
                if not isinstance(sensor, dict):
                    continue
                t_val = _parse_float(sensor.get("temperature"))
                t_name = str(sensor.get("device") or sensor.get("sensor") or "cpu").strip()
                if t_val > 0:
                    temperatures.append({"name": t_name, "type": "cpu" if "cpu" in t_name.lower() else "board", "value": int(round(t_val))})
                    if temp_c is None:
                        temp_c = t_val

        # VPN tunnels (WireGuard + IPsec + OpenVPN)
        vpn_tunnels = self._parse_vpn_tunnels(wg_raw, ipsec_raw, ovpn_raw)

        # Speedtest history (os-speedtest-community)
        speedtest = self._parse_speedtest(speedtest_raw)

        # Port-Forwarding / D-NAT rules
        port_forwards: list[PortForwardRule] = []
        for row in (dnat_raw.get("rows", []) if isinstance(dnat_raw, dict) else []):
            if not isinstance(row, dict):
                continue
            port_forwards.append(
                PortForwardRule(
                    name=str(row.get("descr") or row.get("description") or "NAT-Rule"),
                    protocol=str(row.get("protocol") or "tcp").lower(),
                    external_port=str(row.get("destination_port") or row.get("dst_port") or ""),
                    internal_ip=str(row.get("target") or ""),
                    internal_port=str(row.get("local_port") or row.get("destination_port") or ""),
                    enabled=str(row.get("disabled") or "0") not in ("1", "true", "True"),
                )
            )

        wan_geo_info = await self._resolve_all_wan_geo(interfaces)

        snapshot = DeviceSnapshot(
            vendor=self.vendor_name,
            device_id=f"opnsense:{primary_mac}",
            mac=primary_mac,
            name=self._config.name,
            ip=mgmt_ip,
            role=DeviceRole.GATEWAY,
            unifi_model=self._config.unifi_model,
            firmware_version=firmware_version,
            uptime_seconds=uptime_seconds,
            netmask=lan_iface.netmask if lan_iface else "255.255.255.0",
            gateway_ip=gateway_health.gateway_ip if gateway_health else "",
            sys_stats=SystemStats(
                cpu_pct=cpu_pct,
                mem_pct=mem_pct,
                mem_total_bytes=mem_total,
                mem_used_bytes=mem_used,
                loadavg_1=load_parts[0],
                loadavg_5=load_parts[1],
                loadavg_15=load_parts[2],
                temperature_c=temp_c,
                temperatures=temperatures,
            ),
            interfaces=interfaces,
            arp_table=arp_table,
            gateway_health=gateway_health,
            gateway_health_wan2=gateway_health_wan2,
            wan_geo_info=wan_geo_info,
            vpn_tunnels=vpn_tunnels,
            speedtest=speedtest,
            port_forwards=port_forwards,
        )
        return [snapshot]

    @staticmethod
    def _is_public_ipv4(ip_str: str) -> bool:
        if not ip_str:
            return False
        try:
            addr = ipaddress.ip_address(ip_str.strip())
            return addr.version == 4 and addr.is_global
        except ValueError:
            return False

    @staticmethod
    def _infer_known_isp_meta(isp_name: str) -> tuple[int | None, str, str]:
        """Return well-known (asn, country_code, country_name) for common DACH ISPs when behind NAT."""
        low = isp_name.lower()
        if "telekom" in low or "dtag" in low:
            return 3320, "DE", "Germany"
        if "o2" in low or "telefonica" in low or "telefónica" in low:
            return 6805, "DE", "Germany"
        if "vodafone" in low or "kabel deutschland" in low or "unitymedia" in low:
            return 3209, "DE", "Germany"
        if "1&1" in low or "1und1" in low or "versatel" in low:
            return 8881, "DE", "Germany"
        if "deutsche glasfaser" in low:
            return 60294, "DE", "Germany"
        if "netcologne" in low:
            return 8422, "DE", "Germany"
        if "starlink" in low:
            return 14593, "DE", "Germany"
        if "swisscom" in low:
            return 3303, "CH", "Switzerland"
        if "a1" in low and "telekom" in low:
            return 8447, "AT", "Austria"
        return None, "", ""

    async def _resolve_host_to_ip(self, host_or_ip: str) -> str:
        raw = host_or_ip.strip()
        if not raw:
            return ""
        try:
            ipaddress.ip_address(raw)
            return raw
        except ValueError:
            pass
        try:
            return await asyncio.to_thread(socket.gethostbyname, raw)
        except Exception as exc:
            logger.debug("DNS resolution failed for %s: %s", raw, exc)
            return ""

    async def _lookup_geoip(self, target_ip: str | None) -> WanGeoInfo | None:
        cache_key = f"geo:{target_ip or 'self'}"
        now = time.monotonic()
        cached = self._geo_cache.get(cache_key)
        if cached is not None and (now - cached[0]) < 21600.0:  # 6h TTL
            return cached[1]
        if not self._owns_client:
            # Skip external internet lookups in injected mock/unit-test clients
            return None
        url = f"https://ipwho.is/{target_ip}" if target_ip else "https://ipwho.is/"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(4.0)) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                if not isinstance(data, dict) or data.get("success") is False:
                    return None
                conn = data.get("connection") or {}
                tz = data.get("timezone") or {}
                info = WanGeoInfo(
                    address=str(data.get("ip") or target_ip or ""),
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
                self._geo_cache[cache_key] = (now, info)
                return info
        except Exception as exc:
            logger.debug("GeoIP lookup (%s) skipped: %s", url, exc)
            return None

    async def _resolve_all_wan_geo(self, interfaces: list[InterfaceInfo]) -> dict[str, WanGeoInfo]:
        result: dict[str, WanGeoInfo] = {}
        wan1 = next((i for i in interfaces if i.is_wan), None)
        wan2 = next((i for i in interfaces if i.is_wan2), None)

        specs = [
            ("WAN", wan1, self._config.wan1_public_ip, self._config.wan1_isp_name, True),
            ("WAN2", wan2, self._config.wan2_public_ip, self._config.wan2_isp_name, False),
        ]
        for key, iface, pub_override, isp_override, allow_self_lookup in specs:
            if iface is None and not isp_override and not pub_override:
                continue
            geo: WanGeoInfo | None = None
            target_ip = ""
            if pub_override:
                target_ip = await self._resolve_host_to_ip(pub_override)
            elif iface and self._is_public_ipv4(iface.ip):
                target_ip = iface.ip

            if self._config.auto_isp_lookup:
                if target_ip and self._is_public_ipv4(target_ip):
                    geo = await self._lookup_geoip(target_ip)
                elif allow_self_lookup and iface is not None:
                    geo = await self._lookup_geoip(None)

            if geo is None and isp_override:
                asn, cc, cname = self._infer_known_isp_meta(isp_override)
                geo = WanGeoInfo(
                    address=target_ip or (iface.ip if iface else ""),
                    isp_name=isp_override.strip(),
                    isp_organization=isp_override.strip(),
                    asn=asn,
                    country_code=cc,
                    country_name=cname,
                )
            elif geo is not None and isp_override:
                asn, cc, cname = self._infer_known_isp_meta(isp_override)
                geo = WanGeoInfo(
                    address=geo.address or target_ip or (iface.ip if iface else ""),
                    isp_name=isp_override.strip(),
                    isp_organization=isp_override.strip(),
                    asn=geo.asn or asn,
                    city=geo.city,
                    region=geo.region,
                    country_code=geo.country_code or cc,
                    country_name=geo.country_name or cname,
                    latitude=geo.latitude,
                    longitude=geo.longitude,
                    timezone=geo.timezone,
                )

            if geo is not None and geo.isp_name:
                result[key] = geo

        return result

    @staticmethod
    def _to_gateway_health(item: dict[str, Any]) -> GatewayHealth:
        delay_str = str(item.get("delay") or "0").replace("ms", "").strip()
        loss_str = str(item.get("loss") or "0").replace("%", "").strip()
        status_raw = str(item.get("status") or "online").lower()
        status = (
            "offline"
            if "down" in status_raw
            else ("degraded" if "loss" in status_raw or "delay" in status_raw else "online")
        )
        return GatewayHealth(
            latency_ms=_parse_float(delay_str),
            loss_pct=_parse_float(loss_str),
            gateway_ip=str(item.get("address") or ""),
            status=status,
        )

    @classmethod
    def _parse_dual_wan_health(
        cls,
        gw_status_raw: Any,
        *,
        wan1_name: str,
        wan2_name: str | None,
    ) -> tuple[GatewayHealth | None, GatewayHealth | None]:
        items = [g for g in (gw_status_raw.get("items", []) if isinstance(gw_status_raw, dict) else []) if isinstance(g, dict)]
        if not items:
            return None, None

        wan1_item = next(
            (g for g in items if wan1_name.lower() in str(g.get("name") or "").lower()),
            items[0],
        )
        wan1_health = cls._to_gateway_health(wan1_item)

        wan2_health: GatewayHealth | None = None
        if wan2_name:
            wan2_item = next(
                (g for g in items if wan2_name.lower() in str(g.get("name") or "").lower()),
                next((g for g in items if g is not wan1_item), None),
            )
            if wan2_item is not None:
                wan2_health = cls._to_gateway_health(wan2_item)
        return wan1_health, wan2_health

    @staticmethod
    def _find_interface_stat(stats_map: Any, if_name: str, device_name: Any) -> dict[str, Any]:
        if not isinstance(stats_map, dict):
            return {}
        for key, val in stats_map.items():
            if not isinstance(val, dict):
                continue
            k_low = str(key).lower()
            if (
                k_low == if_name.lower()
                or (device_name and str(device_name).lower() in k_low)
                or str(val.get("name") or "").lower() == str(device_name or if_name).lower()
            ):
                return val
        return {}

    @staticmethod
    def _parse_vpn_tunnels(wg_raw: Any, ipsec_raw: Any, ovpn_raw: Any) -> list[VpnTunnelInfo]:
        tunnels: list[VpnTunnelInfo] = []
        # WireGuard (/api/wireguard/service/show -> rows)
        wg_rows = wg_raw.get("rows", []) if isinstance(wg_raw, dict) else []
        wg_by_if: dict[str, VpnTunnelInfo] = {}
        for row in wg_rows:
            if not isinstance(row, dict):
                continue
            if_name = str(row.get("if") or row.get("ifname") or "wg0")
            entry = wg_by_if.setdefault(
                if_name,
                VpnTunnelInfo(
                    name=str(row.get("name") or if_name),
                    vpn_type="wireguard",
                    up=str(row.get("status") or "up").lower() in ("up", "online", "active", "1"),
                ),
            )
            if row.get("type") == "peer" or row.get("transfer-rx") is not None or row.get("transfer-tx") is not None:
                entry.rx_bytes += _parse_int(row.get("transfer-rx"))
                entry.tx_bytes += _parse_int(row.get("transfer-tx"))
                entry.peers_online += 1
        tunnels.extend(wg_by_if.values())

        # IPsec (/api/ipsec/sessions/search_phase1 -> rows)
        for idx, row in enumerate((ipsec_raw.get("rows", []) if isinstance(ipsec_raw, dict) else []), start=1):
            if not isinstance(row, dict):
                continue
            tunnels.append(
                VpnTunnelInfo(
                    name=str(row.get("name") or row.get("ikeid") or f"IPsec-{idx}"),
                    vpn_type="ipsec",
                    up=bool(row.get("connected", True)),
                    remote_host=str(row.get("remote-host") or ""),
                    local_ip=str(row.get("local-host") or ""),
                    rx_bytes=_parse_int(row.get("bytes-in")),
                    tx_bytes=_parse_int(row.get("bytes-out")),
                    peers_online=1 if row.get("connected", True) else 0,
                )
            )

        # OpenVPN (/api/openvpn/service/search_sessions -> rows)
        for idx, row in enumerate((ovpn_raw.get("rows", []) if isinstance(ovpn_raw, dict) else []), start=1):
            if not isinstance(row, dict):
                continue
            tunnels.append(
                VpnTunnelInfo(
                    name=str(row.get("description") or row.get("common_name") or f"OpenVPN-{idx}"),
                    vpn_type="openvpn",
                    up=str(row.get("status") or "connected").lower() in ("connected", "up", "ok"),
                    remote_host=str(row.get("real_address") or ""),
                    local_ip=str(row.get("virtual_address") or ""),
                    rx_bytes=_parse_int(row.get("bytes_received")),
                    tx_bytes=_parse_int(row.get("bytes_sent")),
                    peers_online=1,
                )
            )
        return tunnels

    @staticmethod
    def _parse_speedtest(raw: Any) -> SpeedtestResult | None:
        if not isinstance(raw, dict) or not raw:
            return None
        down = _parse_float(raw.get("download") or raw.get("download_avg") or raw.get("xput_download"))
        up = _parse_float(raw.get("upload") or raw.get("upload_avg") or raw.get("xput_upload"))
        lat = _parse_float(raw.get("latency") or raw.get("latency_avg"))
        if down <= 0 and up <= 0:
            return None
        return SpeedtestResult(
            download_mbps=down,
            upload_mbps=up,
            latency_ms=lat,
            rundate=_parse_int(raw.get("timestamp") or raw.get("rundate"), int(time.time())),
            server=str(raw.get("server") or raw.get("server_name") or ""),
        )

    async def set_client_rate_limit(
        self,
        device: DeviceSnapshot,
        client_mac: str,
        *,
        down_kbps: int | None,
        up_kbps: int | None,
        client_ip: str | None = None,
    ) -> bool:
        """Apply a per-client bandwidth limit using OPNsense Traffic Shaper pipes & rules."""
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target:
            logger.warning("Cannot rate-limit %s on OPNsense: IP unknown", client_mac)
            return False
        tag = f"pontaro-{client_mac.lower().replace(':', '')}"
        applied = False
        if down_kbps and down_kbps > 0:
            p_resp = await self._http.post(
                "/api/trafficshaper/settings/add_pipe",
                json={
                    "pipe": {
                        "enabled": "1",
                        "bandwidth": str(down_kbps),
                        "bandwidthMetric": "Kbit",
                        "description": f"{tag}-down",
                    }
                },
            )
            p_resp.raise_for_status()
            pipe_uuid = (p_resp.json() or {}).get("uuid")
            if pipe_uuid:
                r_resp = await self._http.post(
                    "/api/trafficshaper/settings/add_rule",
                    json={
                        "rule": {
                            "enabled": "1",
                            "interface": self._config.wan_interface,
                            "destination": f"{target}/32",
                            "target": pipe_uuid,
                            "description": f"{tag}-down-rule",
                        }
                    },
                )
                r_resp.raise_for_status()
                applied = True
        if up_kbps and up_kbps > 0:
            p_resp = await self._http.post(
                "/api/trafficshaper/settings/add_pipe",
                json={
                    "pipe": {
                        "enabled": "1",
                        "bandwidth": str(up_kbps),
                        "bandwidthMetric": "Kbit",
                        "description": f"{tag}-up",
                    }
                },
            )
            p_resp.raise_for_status()
            pipe_uuid = (p_resp.json() or {}).get("uuid")
            if pipe_uuid:
                r_resp = await self._http.post(
                    "/api/trafficshaper/settings/add_rule",
                    json={
                        "rule": {
                            "enabled": "1",
                            "interface": self._config.wan_interface,
                            "source": f"{target}/32",
                            "target": pipe_uuid,
                            "description": f"{tag}-up-rule",
                        }
                    },
                )
                r_resp.raise_for_status()
                applied = True
        if applied:
            await self._http.post("/api/trafficshaper/service/reconfigure", json={})
        return applied

    async def run_speedtest(self, device: DeviceSnapshot) -> SpeedtestResult | None:
        """Trigger a real speedtest via OPNsense os-speedtest-community plugin."""
        resp = await self._http.post("/api/speedtest/service/run", json={})
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
        return self._parse_speedtest(data)

    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real reboot on OPNsense gateway %s", self._config.name)
        resp = await self._http.post("/api/core/firmware/reboot", json={})
        resp.raise_for_status()
        return True

    async def block_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target:
            logger.warning("Cannot block %s on OPNsense: IP not found in ARP table", client_mac)
            return False
        alias = self._config.block_alias
        resp = await self._http.post(f"/api/firewall/alias_util/add/{alias}", json={"address": target})
        resp.raise_for_status()
        await self._http.post("/api/firewall/filter/apply", json={})
        logger.info("Blocked %s (%s) via OPNsense alias '%s'", client_mac, target, alias)
        return True

    async def unblock_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target:
            logger.warning("Cannot unblock %s on OPNsense: IP not found in ARP table", client_mac)
            return False
        alias = self._config.block_alias
        resp = await self._http.post(f"/api/firewall/alias_util/delete/{alias}", json={"address": target})
        resp.raise_for_status()
        await self._http.post("/api/firewall/filter/apply", json={})
        logger.info("Unblocked %s (%s) via OPNsense alias '%s'", client_mac, target, alias)
        return True

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        await self._http.post("/api/core/firmware/check", json={})
        status = await self._try_get_json("/api/core/firmware/status") or {}
        st_val = str(status.get("status") or "").lower()
        available = st_val in ("update", "upgrade")
        latest = str(status.get("upgrade_major_version") or status.get("product_version") or "")
        return UpdateStatus(
            available=available,
            current_version=device.firmware_version,
            latest_version=latest,
        )

    async def start_update(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real OPNsense firmware update on %s", self._config.name)
        resp = await self._http.post("/api/core/firmware/update", json={})
        resp.raise_for_status()
        return True
