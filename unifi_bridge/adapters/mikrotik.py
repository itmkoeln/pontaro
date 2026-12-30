"""Real MikroTik RouterOS v7+ REST API (/rest/...) adapter."""

from __future__ import annotations

import ipaddress
import logging
import re
from typing import Any
from urllib.parse import urlparse

import httpx

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    LldpNeighbor,
    NeighborApInfo,
    PortInfo,
    SfpInfo,
    StationInfo,
    SystemStats,
    UpdateStatus,
    VapInfo,
    VendorAdapter,
    VpnTunnelInfo,
)
from unifi_bridge.adapters.mikrotik_profiles import match_mikrotik_profile
from unifi_bridge.config import MikrotikDeviceConfig, normalize_mac

logger = logging.getLogger(__name__)


_ROS_UPTIME_RE = re.compile(
    r"(?:(?P<w>\d+)w)?(?:(?P<d>\d+)d)?(?:(?P<h>\d+)h)?(?:(?P<m>\d+)m)?(?:(?P<s>\d+)s)?"
)


def parse_routeros_uptime(raw: Any) -> int:
    """Parse RouterOS uptime strings like '3w2d4h15m10s' into seconds."""
    text = str(raw or "").strip().lower()
    if not text:
        return 1
    if text.isdigit():
        return max(1, int(text))
    match = _ROS_UPTIME_RE.fullmatch(text)
    if not match:
        return 1
    total = (
        int(match.group("w") or 0) * 604800
        + int(match.group("d") or 0) * 86400
        + int(match.group("h") or 0) * 3600
        + int(match.group("m") or 0) * 60
        + int(match.group("s") or 0)
    )
    return max(1, total)


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except (TypeError, ValueError):
        return default


def _parse_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(str(val).strip())
    except (TypeError, ValueError):
        return default


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "yes", "1")


def _parse_speed_mbps(speed_str: Any) -> int:
    text = str(speed_str or "").lower()
    if "100g" in text:
        return 100000
    if "40g" in text:
        return 40000
    if "25g" in text:
        return 25000
    if "10g" in text:
        return 10000
    if "5g" in text:
        return 5000
    if "2.5g" in text:
        return 2500
    if "1g" in text or "1000m" in text:
        return 1000
    if "100m" in text:
        return 100
    if "10m" in text:
        return 10
    return 1000


def _freq_to_radio_and_channel(freq_mhz: int) -> tuple[str, int]:
    if 2400 <= freq_mhz <= 2500:
        ch = 14 if freq_mhz == 2484 else max(1, (freq_mhz - 2407) // 5)
        return "ng", ch
    if 5925 <= freq_mhz <= 7125:
        ch = max(1, (freq_mhz - 5950) // 5)
        return "6e", ch
    if 5000 <= freq_mhz < 5925:
        ch = max(36, (freq_mhz - 5000) // 5)
        return "na", ch
    return "na", 36


def match_mikrotik_board(board_name: str | None) -> tuple[DeviceRole, str] | None:
    entry = match_mikrotik_profile(board_name)
    if entry is None:
        return None
    return (entry.role, entry.profile.unifi_model)


class MikrotikAdapter(VendorAdapter):
    """Real adapter for a MikroTik RouterOS v7+ device via its built-in REST API."""

    vendor_name = "mikrotik"

    def __init__(
        self, config: MikrotikDeviceConfig, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._config = config
        self._base_url = config.url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            auth=(config.username, config.password),
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        self._last_arp_by_mac: dict[str, str] = {}
        self._poe_id_by_port_idx: dict[int, str] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def _try_get(self, path: str) -> Any:
        try:
            resp = await self._http.get(path)
            if resp.status_code == 200:
                return resp.json()
        except Exception as exc:
            logger.debug("MikroTik optional endpoint %s unavailable: %s", path, exc)
        return None

    async def poll_all(self) -> list[DeviceSnapshot]:
        res_resp = await self._http.get("/rest/system/resource")
        res_resp.raise_for_status()
        resource = res_resp.json()
        if not isinstance(resource, dict):
            resource = {}

        identity = await self._try_get("/rest/system/identity") or {}
        health = await self._try_get("/rest/system/health") or []
        interfaces_raw = await self._try_get("/rest/interface") or []
        eth_raw = await self._try_get("/rest/interface/ethernet") or []
        poe_raw = await self._try_get("/rest/interface/ethernet/poe") or []
        ip_addrs_raw = await self._try_get("/rest/ip/address") or []
        ipv6_addrs_raw = await self._try_get("/rest/ipv6/address") or []
        bonding_raw = await self._try_get("/rest/interface/bonding") or []
        bridge_hosts_raw = await self._try_get("/rest/interface/bridge/host") or []
        bridge_ports_raw = await self._try_get("/rest/interface/bridge/port") or []
        bridge_vlans_raw = await self._try_get("/rest/interface/bridge/vlan") or []
        neighbors_raw = await self._try_get("/rest/ip/neighbor") or []
        wg_ifaces_raw = await self._try_get("/rest/interface/wireguard") or []
        wg_peers_raw = await self._try_get("/rest/interface/wireguard/peers") or []
        ipsec_peers_raw = await self._try_get("/rest/ip/ipsec/active-peers") or []
        arp_raw = await self._try_get("/rest/ip/arp") or []
        dhcp_raw = await self._try_get("/rest/ip/dhcp-server/lease") or []

        # Wireless: try RouterOS 7 wifi-qcom first, fallback to legacy wireless
        wifi_ifaces = await self._try_get("/rest/interface/wifi")
        wifi_regs = await self._try_get("/rest/interface/wifi/registration-table")
        if wifi_ifaces is None:
            wifi_ifaces = await self._try_get("/rest/interface/wireless") or []
            wifi_regs = await self._try_get("/rest/interface/wireless/registration-table") or []
        else:
            wifi_regs = wifi_regs or []

        # System metrics
        uptime_sec = parse_routeros_uptime(resource.get("uptime"))
        cpu_pct = _parse_float(resource.get("cpu-load"))
        mem_total = _parse_int(resource.get("total-memory"))
        mem_free = _parse_int(resource.get("free-memory"))
        mem_used = max(0, mem_total - mem_free)
        mem_pct = (mem_used / mem_total * 100.0) if mem_total > 0 else 0.0
        version = str(resource.get("version") or "RouterOS")
        board_name = str(resource.get("board-name") or "")
        dev_name = self._config.name or str(identity.get("name") or board_name or "MikroTik")

        temp_c: float | None = None
        fan_level: int | None = None
        power_w: float | None = None
        voltage_v: float | None = None
        temperatures: list[dict[str, object]] = []
        if isinstance(health, list):
            for metric in health:
                if not isinstance(metric, dict):
                    continue
                m_name = str(metric.get("name") or "").strip()
                m_low = m_name.lower()
                m_val = _parse_float(metric.get("value"))
                if "temp" in m_low:
                    temperatures.append({"name": m_name, "type": "cpu" if "cpu" in m_low else "board", "value": int(round(m_val))})
                    if temp_c is None:
                        temp_c = m_val
                elif "fan" in m_low and "speed" in m_low:
                    # Convert RPM (e.g. 4200 RPM) or direct percentage to 0-100 fan_level
                    fan_level = min(100, int(round(m_val / 80.0))) if m_val > 100 else max(0, min(100, int(round(m_val))))
                elif "power" in m_low and "consumption" in m_low:
                    power_w = m_val
                elif m_low == "voltage":
                    voltage_v = m_val

        # IP address lookup by interface name
        ip_by_iface: dict[str, tuple[str, str]] = {}
        for item in ip_addrs_raw if isinstance(ip_addrs_raw, list) else []:
            if not isinstance(item, dict) or _parse_bool(item.get("disabled")):
                continue
            cidr = str(item.get("address") or "")
            if_name = str(item.get("interface") or "")
            if "/" in cidr and if_name:
                try:
                    iface_obj = ipaddress.IPv4Interface(cidr)
                    ip_by_iface[if_name] = (str(iface_obj.ip), str(iface_obj.netmask))
                except ValueError:
                    pass

        # DHCP hostname & IP lookup by MAC
        dhcp_by_mac: dict[str, tuple[str, str]] = {}
        for lease in dhcp_raw if isinstance(dhcp_raw, list) else []:
            if not isinstance(lease, dict):
                continue
            raw_mac = lease.get("mac-address")
            if not raw_mac:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
                dhcp_by_mac[norm_mac] = (
                    str(lease.get("address") or ""),
                    str(lease.get("host-name") or ""),
                )
            except ValueError:
                pass

        # ARP table
        arp_table: list[ArpEntry] = []
        self._last_arp_by_mac.clear()
        for entry in arp_raw if isinstance(arp_raw, list) else []:
            if not isinstance(entry, dict):
                continue
            raw_mac = entry.get("mac-address")
            ip_val = str(entry.get("address") or "").strip()
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            self._last_arp_by_mac[norm_mac] = ip_val
            hostname = dhcp_by_mac.get(norm_mac, ("", ""))[1]
            arp_table.append(
                ArpEntry(
                    mac=norm_mac,
                    ip=ip_val,
                    interface=str(entry.get("interface") or ""),
                    hostname=hostname,
                )
            )

        # Bridge host FDB per interface name
        fdb_by_iface: dict[str, list[dict[str, object]]] = {}
        for host in bridge_hosts_raw if isinstance(bridge_hosts_raw, list) else []:
            if not isinstance(host, dict) or _parse_bool(host.get("local")):
                continue
            raw_mac = host.get("mac-address")
            on_iface = str(host.get("on-interface") or "")
            if not raw_mac or not on_iface:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            ip_addr = self._last_arp_by_mac.get(norm_mac) or dhcp_by_mac.get(norm_mac, ("", ""))[0]
            hostname = dhcp_by_mac.get(norm_mac, ("", ""))[1]
            fdb_by_iface.setdefault(on_iface, []).append(
                {
                    "mac": norm_mac,
                    "ip": ip_addr,
                    "hostname": hostname,
                    "vlan": _parse_int(host.get("vid"), 1),
                }
            )

        # IPv6 address lookup by interface name
        ipv6_by_iface: dict[str, list[str]] = {}
        for item in ipv6_addrs_raw if isinstance(ipv6_addrs_raw, list) else []:
            if not isinstance(item, dict) or _parse_bool(item.get("disabled")):
                continue
            addr6 = str(item.get("address") or "").strip()
            if_name6 = str(item.get("interface") or "").strip()
            if addr6 and if_name6:
                ipv6_by_iface.setdefault(if_name6, []).append(addr6)

        # Port VLAN + STP mapping per interface name
        pvid_by_iface: dict[str, int] = {}
        stp_by_iface: dict[str, tuple[str, int]] = {}
        for bp in (bridge_ports_raw if isinstance(bridge_ports_raw, list) else []):
            if isinstance(bp, dict) and bp.get("interface"):
                if_n = str(bp["interface"])
                pvid_val = _parse_int(bp.get("pvid"))
                if pvid_val > 0:
                    pvid_by_iface[if_n] = pvid_val
                role_s = str(bp.get("role") or "").lower()
                if "alternate" in role_s or "backup" in role_s or "discard" in str(bp.get("status") or "").lower():
                    stp_state = "blocking"
                elif _parse_bool(bp.get("disabled")):
                    stp_state = "disabled"
                else:
                    stp_state = "forwarding"
                stp_by_iface[if_n] = (stp_state, _parse_int(bp.get("path-cost"), 10))

        tagged_by_iface: dict[str, set[int]] = {}
        for bv in (bridge_vlans_raw if isinstance(bridge_vlans_raw, list) else []):
            if not isinstance(bv, dict) or _parse_bool(bv.get("disabled")):
                continue
            vids: list[int] = []
            for part in str(bv.get("vlan-ids") or "").split(","):
                part = part.strip()
                if part.isdigit():
                    vids.append(int(part))
            tagged_raw = bv.get("tagged") or []
            if isinstance(tagged_raw, str):
                tagged_ifaces = [x.strip() for x in tagged_raw.split(",") if x.strip()]
            elif isinstance(tagged_raw, list):
                tagged_ifaces = [str(x).strip() for x in tagged_raw if str(x).strip()]
            else:
                tagged_ifaces = []
            for tif in tagged_ifaces:
                tagged_by_iface.setdefault(tif, set()).update(vids)

        # Ethernet details & PoE lookup by interface name
        eth_by_name = {
            str(e.get("name")): e
            for e in (eth_raw if isinstance(eth_raw, list) else [])
            if isinstance(e, dict) and e.get("name")
        }
        poe_by_name = {
            str(p.get("name")): p
            for p in (poe_raw if isinstance(poe_raw, list) else [])
            if isinstance(p, dict) and p.get("name")
        }

        interfaces: list[InterfaceInfo] = []
        ports: list[PortInfo] = []
        self._poe_id_by_port_idx.clear()
        self._port_name_by_idx: dict[int, str] = {}
        port_idx = 0
        detected_mac: str | None = None

        for iface in interfaces_raw if isinstance(interfaces_raw, list) else []:
            if not isinstance(iface, dict):
                continue
            if_name = str(iface.get("name") or "")
            if_type = str(iface.get("type") or "").lower()
            raw_mac = iface.get("mac-address")
            norm_mac = ""
            if raw_mac:
                try:
                    norm_mac = normalize_mac(str(raw_mac))
                    if detected_mac is None and if_type in ("bridge", "ether"):
                        detected_mac = norm_mac
                except ValueError:
                    pass

            running = _parse_bool(iface.get("running"))
            disabled = _parse_bool(iface.get("disabled"))
            ip_addr, netmask = ip_by_iface.get(if_name, ("", "255.255.255.0"))
            eth_detail = eth_by_name.get(if_name, {})
            speed_mbps = _parse_speed_mbps(eth_detail.get("speed")) if running else 0
            full_duplex = _parse_bool(eth_detail.get("full-duplex", True))

            if norm_mac:
                interfaces.append(
                    InterfaceInfo(
                        name=if_name,
                        mac=norm_mac,
                        ip=ip_addr,
                        netmask=netmask,
                        up=running and not disabled,
                        speed_mbps=speed_mbps or 1000,
                        full_duplex=full_duplex,
                        is_wan=("wan" in if_name.lower()),
                        rx_bytes=_parse_int(iface.get("rx-byte")),
                        tx_bytes=_parse_int(iface.get("tx-byte")),
                        rx_packets=_parse_int(iface.get("rx-packet")),
                        tx_packets=_parse_int(iface.get("tx-packet")),
                        rx_broadcast=_parse_int(eth_detail.get("rx-broadcast") or iface.get("rx-broadcast")),
                        rx_multicast=_parse_int(eth_detail.get("rx-multicast") or iface.get("rx-multicast")),
                        rx_errors=_parse_int(iface.get("rx-error")),
                        tx_errors=_parse_int(iface.get("tx-error")),
                        rx_dropped=_parse_int(iface.get("rx-drop")),
                        tx_dropped=_parse_int(iface.get("tx-drop")),
                        ipv6_addresses=ipv6_by_iface.get(if_name, []),
                    )
                )

            if if_type == "ether":
                port_idx += 1
                self._port_name_by_idx[port_idx] = if_name
                poe = poe_by_name.get(if_name)
                if poe and poe.get(".id"):
                    self._poe_id_by_port_idx[port_idx] = str(poe[".id"])
                poe_enabled = bool(poe and str(poe.get("poe-out") or "off").lower() != "off")
                is_sfp = "sfp" in if_name.lower() or "qsfp" in if_name.lower() or "combo" in if_name.lower()
                sfp_info: SfpInfo | None = None
                if is_sfp:
                    sfp_info = await self._poll_sfp_monitor(if_name)
                    if sfp_info and not speed_mbps and sfp_info.compliance:
                        speed_mbps = _parse_speed_mbps(sfp_info.compliance)
                if_low = if_name.lower()
                if "qsfp28" in if_low or speed_mbps >= 100000:
                    media = "QSFP28"
                elif "qsfp" in if_low or speed_mbps >= 40000:
                    media = "QSFP+"
                elif "sfp28" in if_low or speed_mbps >= 25000:
                    media = "SFP28"
                elif is_sfp and ("sfpplus" in if_low or "sfp-sfpplus" in if_low or speed_mbps >= 10000):
                    media = "SFP+"
                elif is_sfp:
                    media = "SFP"
                else:
                    media = "GE"
                port_rx = _parse_int(iface.get("rx-byte"))
                port_tx = _parse_int(iface.get("tx-byte"))
                port_fdb = fdb_by_iface.get(if_name, [])
                # For single-host access ports, real port byte counters equal that host's traffic
                if len(port_fdb) == 1:
                    port_fdb[0]["rx_bytes"] = port_rx
                    port_fdb[0]["tx_bytes"] = port_tx
                ports.append(
                    PortInfo(
                        port_idx=port_idx,
                        name=if_name,
                        up=running and not disabled,
                        enable=not disabled,
                        speed_mbps=speed_mbps,
                        full_duplex=full_duplex,
                        media=media,
                        rx_bytes=port_rx,
                        tx_bytes=port_tx,
                        rx_packets=_parse_int(iface.get("rx-packet")),
                        tx_packets=_parse_int(iface.get("tx-packet")),
                        rx_broadcast=_parse_int(eth_detail.get("rx-broadcast") or iface.get("rx-broadcast")),
                        rx_multicast=_parse_int(eth_detail.get("rx-multicast") or iface.get("rx-multicast")),
                        rx_errors=_parse_int(iface.get("rx-error")),
                        tx_errors=_parse_int(iface.get("tx-error")),
                        poe_capable=poe is not None,
                        poe_enable=poe_enabled,
                        poe_power_w=_parse_float(poe.get("poe-out-power")) if poe else 0.0,
                        poe_voltage_v=_parse_float(poe.get("poe-out-voltage")) if poe else 0.0,
                        poe_current_ma=_parse_float(poe.get("poe-out-current")) if poe else 0.0,
                        pvid=pvid_by_iface.get(if_name),
                        tagged_vlans=sorted(tagged_by_iface.get(if_name, set())),
                        stp_state=stp_by_iface.get(if_name, ("", 0))[0],
                        stp_pathcost=stp_by_iface.get(if_name, ("", 0))[1],
                        sfp=sfp_info,
                        mac_table=port_fdb,
                    )
                )

        # Map LAG / LACP bonding groups (/rest/interface/bonding) onto agg_port_idx
        port_idx_by_name = {p.name: p.port_idx for p in ports}
        port_by_name = {p.name: p for p in ports}
        for bond in bonding_raw if isinstance(bonding_raw, list) else []:
            if not isinstance(bond, dict) or _parse_bool(bond.get("disabled")):
                continue
            slaves = [s.strip() for s in str(bond.get("slaves") or "").split(",") if s.strip() in port_idx_by_name]
            if len(slaves) >= 2:
                leader_idx = port_idx_by_name[slaves[0]]
                for sl in slaves:
                    port_by_name[sl].agg_port_idx = leader_idx

        # Build real LLDP/CDP/MNDP neighbor table from /rest/ip/neighbor
        lldp_neighbors: list[LldpNeighbor] = []
        seen_lldp: set[tuple[int, str]] = set()
        for nb in neighbors_raw if isinstance(neighbors_raw, list) else []:
            if not isinstance(nb, dict):
                continue
            raw_nb_mac = nb.get("mac-address")
            if not raw_nb_mac:
                continue
            try:
                nb_mac = normalize_mac(str(raw_nb_mac))
            except ValueError:
                continue
            raw_if = str(nb.get("interface") or "")
            # RouterOS often reports "bridge,sfp-sfpplus1" — find the physical port segment
            matched_port_name = ""
            matched_port_idx = 0
            for seg in [s.strip() for s in raw_if.split(",") if s.strip()]:
                if seg in port_idx_by_name:
                    matched_port_name = seg
                    matched_port_idx = port_idx_by_name[seg]
                    break
            if not matched_port_idx:
                matched_port_idx = 1
                matched_port_name = raw_if.split(",")[-1].strip() or "eth0"
            dedup_key = (matched_port_idx, nb_mac)
            if dedup_key in seen_lldp:
                continue
            seen_lldp.add(dedup_key)
            lldp_neighbors.append(
                LldpNeighbor(
                    local_port_idx=matched_port_idx,
                    local_port_name=matched_port_name,
                    chassis_id=nb_mac,
                    port_id=str(nb.get("interface-name") or "1"),
                    port_desc=str(nb.get("platform") or nb.get("identity") or ""),
                    system_name=str(nb.get("identity") or ""),
                    is_wired=True,
                )
            )

        # Build VAPs if WiFi/Wireless interfaces exist + poll live RF monitor (noise-floor, CCQ, utilization)
        vaps = self._build_vaps(
            wifi_ifaces if isinstance(wifi_ifaces, list) else [],
            wifi_regs if isinstance(wifi_regs, list) else [],
            dhcp_by_mac,
        )
        if vaps and isinstance(wifi_ifaces, list):
            await self._enrich_wifi_rf_monitor(wifi_ifaces, vaps)

        # Build real VPN tunnel telemetry (WireGuard + IPsec)
        vpn_tunnels = self._build_vpn_tunnels(
            wg_ifaces_raw if isinstance(wg_ifaces_raw, list) else [],
            wg_peers_raw if isinstance(wg_peers_raw, list) else [],
            ipsec_peers_raw if isinstance(ipsec_peers_raw, list) else [],
            ip_by_iface,
        )

        # Determine DeviceRole & UniFi model (auto-detect known RouterBOARDs like CRS326-24G-2S+RM)
        board_match = match_mikrotik_board(board_name)
        role = (
            board_match[0]
            if (self._config.role == "auto" and board_match is not None)
            else self._resolve_role(vaps, ports)
        )
        unifi_model = self._config.unifi_model or (
            board_match[1]
            if board_match is not None
            else {
                DeviceRole.AP: "U6-Pro",
                DeviceRole.SWITCH: "US24P250",
                DeviceRole.GATEWAY: "UGW3",
            }[role]
        )

        primary_mac = self._config.mac or detected_mac
        if not primary_mac:
            raise RuntimeError(f"MikroTik {dev_name} returned no MAC address; configure 'mac' explicitly")

        mgmt_ip = urlparse(self._base_url).hostname or ""

        return [
            DeviceSnapshot(
                vendor=self.vendor_name,
                device_id=f"mikrotik:{primary_mac}",
                mac=primary_mac,
                name=dev_name,
                ip=mgmt_ip,
                role=role,
                unifi_model=unifi_model,
                firmware_version=f"RouterOS {version}",
                uptime_seconds=uptime_sec,
                sys_stats=SystemStats(
                    cpu_pct=cpu_pct,
                    mem_pct=mem_pct,
                    mem_total_bytes=mem_total,
                    mem_used_bytes=mem_used,
                    loadavg_1=cpu_pct / 100.0,
                    loadavg_5=cpu_pct / 100.0,
                    loadavg_15=cpu_pct / 100.0,
                    temperature_c=temp_c,
                    fan_level=fan_level,
                    power_consumption_w=power_w,
                    voltage_v=voltage_v,
                    temperatures=temperatures,
                ),
                interfaces=interfaces,
                ports=ports,
                vaps=vaps,
                arp_table=arp_table,
                lldp_neighbors=lldp_neighbors,
                vpn_tunnels=vpn_tunnels,
            )
        ]

    async def _poll_sfp_monitor(self, if_name: str) -> SfpInfo | None:
        """Query MikroTik /rest/interface/ethernet/monitor for live SFP vendor & optical DDM telemetry."""
        try:
            resp = await self._http.post(
                "/rest/interface/ethernet/monitor",
                json={"numbers": if_name, "once": ""},
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            item = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else None)
            if not isinstance(item, dict):
                return None
            if "sfp-module-present" in item and not _parse_bool(item.get("sfp-module-present")):
                return None
            vendor = str(item.get("sfp-vendor-name") or "").strip()
            part = str(item.get("sfp-vendor-part-number") or "").strip()
            serial = str(item.get("sfp-vendor-serial") or "").strip()
            if not (vendor or part or serial or _parse_bool(item.get("sfp-module-present"))):
                return None

            def _opt_float(key: str) -> float | None:
                val = item.get(key)
                if val is None or str(val).strip() == "":
                    return None
                cleaned = re.sub(r"[^0-9.\-+]", "", str(val))
                try:
                    return float(cleaned)
                except ValueError:
                    return None

            return SfpInfo(
                present=True,
                vendor=vendor,
                part_number=part,
                serial=serial,
                compliance=str(item.get("sfp-type") or item.get("rate") or "").strip(),
                wavelength_nm=_opt_float("sfp-wavelength"),
                temperature_c=_opt_float("sfp-temperature"),
                voltage_v=_opt_float("sfp-supply-voltage"),
                rx_power_dbm=_opt_float("sfp-rx-power"),
                tx_power_dbm=_opt_float("sfp-tx-power"),
                tx_bias_ma=_opt_float("sfp-tx-bias-current"),
                rx_fault=_parse_bool(item.get("sfp-rx-loss", False)),
                tx_fault=_parse_bool(item.get("sfp-tx-fault", False)),
            )
        except Exception as exc:
            logger.debug("MikroTik SFP monitor unavailable on %s: %s", if_name, exc)
            return None

    def _resolve_role(self, vaps: list[VapInfo], ports: list[PortInfo]) -> DeviceRole:
        if self._config.role == "ap":
            return DeviceRole.AP
        if self._config.role == "switch":
            return DeviceRole.SWITCH
        if self._config.role == "gateway":
            return DeviceRole.GATEWAY
        if vaps:
            return DeviceRole.AP
        if len(ports) >= 4:
            return DeviceRole.SWITCH
        return DeviceRole.GATEWAY

    def _build_vaps(
        self,
        wifi_ifaces: list[dict[str, Any]],
        regs: list[dict[str, Any]],
        dhcp_by_mac: dict[str, tuple[str, str]],
    ) -> list[VapInfo]:
        vaps_by_name: dict[str, VapInfo] = {}
        for wif in wifi_ifaces:
            if not isinstance(wif, dict) or _parse_bool(wif.get("disabled")):
                continue
            if_name = str(wif.get("name") or "")
            ssid = str(wif.get("configuration.ssid") or wif.get("ssid") or if_name)
            raw_mac = wif.get("mac-address")
            bssid = ""
            if raw_mac:
                try:
                    bssid = normalize_mac(str(raw_mac))
                except ValueError:
                    pass
            freq = _parse_int(wif.get("channel.frequency") or wif.get("frequency"), 5180)
            radio, channel = _freq_to_radio_and_channel(freq)
            width_str = str(wif.get("channel.width") or wif.get("channel-width") or "80")
            m_w = re.search(r"(320|160|80|40|20)", width_str)
            ch_width = int(m_w.group(1)) if m_w else (20 if radio == "ng" else 80)
            vaps_by_name[if_name] = VapInfo(
                essid=ssid,
                bssid=bssid or "00:00:00:00:00:00",
                radio=radio,
                channel=channel,
                channel_width_mhz=ch_width,
                up=_parse_bool(wif.get("running", True)),
            )

        for reg in regs:
            if not isinstance(reg, dict):
                continue
            if_name = str(reg.get("interface") or "")
            vap = vaps_by_name.get(if_name)
            if vap is None:
                continue
            raw_mac = reg.get("mac-address")
            if not raw_mac:
                continue
            try:
                sta_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue

            signal_raw = str(reg.get("signal") or reg.get("signal-strength") or "-65").split("@")[0]
            signal_dbm = _parse_int(signal_raw, -65)
            bytes_pair = str(reg.get("bytes") or "0,0").split(",")
            tx_bytes = _parse_int(bytes_pair[0]) if len(bytes_pair) >= 1 else 0
            rx_bytes = _parse_int(bytes_pair[1]) if len(bytes_pair) >= 2 else 0
            pkts_pair = str(reg.get("packets") or "0,0").split(",")
            tx_packets = _parse_int(pkts_pair[0]) if len(pkts_pair) >= 1 else 0
            rx_packets = _parse_int(pkts_pair[1]) if len(pkts_pair) >= 2 else 0
            tx_rate_kbps = _parse_speed_mbps(reg.get("tx-rate")) * 1000
            rx_rate_kbps = _parse_speed_mbps(reg.get("rx-rate")) * 1000
            ip_addr = self._last_arp_by_mac.get(sta_mac) or dhcp_by_mac.get(sta_mac, ("", ""))[0]
            hostname = dhcp_by_mac.get(sta_mac, ("", ""))[1]

            sta = StationInfo(
                mac=sta_mac,
                ip=ip_addr,
                hostname=hostname,
                signal_dbm=signal_dbm,
                rssi=max(1, signal_dbm + 95),
                rx_bytes=rx_bytes,
                tx_bytes=tx_bytes,
                rx_packets=rx_packets,
                tx_packets=tx_packets,
                rx_rate_kbps=rx_rate_kbps,
                tx_rate_kbps=tx_rate_kbps,
                uptime=parse_routeros_uptime(reg.get("uptime")),
            )
            vap.stations.append(sta)
            vap.rx_bytes += rx_bytes
            vap.tx_bytes += tx_bytes

        return list(vaps_by_name.values())

    async def _enrich_wifi_rf_monitor(self, wifi_ifaces: list[dict[str, Any]], vaps: list[VapInfo]) -> None:
        """Query MikroTik /rest/interface/wifi/monitor (or wireless/monitor) for real noise-floor & CCQ."""
        vap_by_ssid = {v.essid: v for v in vaps}
        for wif in wifi_ifaces:
            if not isinstance(wif, dict) or _parse_bool(wif.get("disabled")):
                continue
            if_name = str(wif.get("name") or "")
            ssid = str(wif.get("configuration.ssid") or wif.get("ssid") or if_name)
            vap = vap_by_ssid.get(ssid)
            if vap is None or not if_name:
                continue
            mon_item: dict[str, Any] | None = None
            for ep in ("/rest/interface/wifi/monitor", "/rest/interface/wireless/monitor"):
                try:
                    resp = await self._http.post(ep, json={"numbers": if_name, "once": ""})
                    if resp.status_code == 200:
                        data = resp.json()
                        cand = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else None)
                        if isinstance(cand, dict):
                            mon_item = cand
                            break
                except Exception:
                    continue
            if not mon_item:
                continue
            if mon_item.get("noise-floor") is not None:
                vap.noise_dbm = _parse_int(str(mon_item["noise-floor"]).replace("dBm", "").strip(), -95)
            ccq = mon_item.get("overall-tx-ccq") or mon_item.get("tx-ccq")
            if ccq is not None:
                vap.satisfaction = max(0, min(100, _parse_int(str(ccq).replace("%", "").strip())))
            cu = mon_item.get("channel-utilization") or mon_item.get("utilization")
            if cu is not None:
                vap.cu_total = max(0, min(100, _parse_int(str(cu).replace("%", "").strip())))
            if mon_item.get("tx-retries") is not None:
                vap.tx_retries = _parse_int(mon_item["tx-retries"])

    @staticmethod
    def _build_vpn_tunnels(
        wg_ifaces: list[dict[str, Any]],
        wg_peers: list[dict[str, Any]],
        ipsec_peers: list[dict[str, Any]],
        ip_by_iface: dict[str, tuple[str, str]],
    ) -> list[VpnTunnelInfo]:
        tunnels: list[VpnTunnelInfo] = []
        peers_by_wg: dict[str, list[dict[str, Any]]] = {}
        for p in wg_peers:
            if isinstance(p, dict) and p.get("interface"):
                peers_by_wg.setdefault(str(p["interface"]), []).append(p)
        for wg in wg_ifaces:
            if not isinstance(wg, dict) or _parse_bool(wg.get("disabled")):
                continue
            name = str(wg.get("name") or "wireguard")
            peers = peers_by_wg.get(name, [])
            rx_total = sum(_parse_int(p.get("rx")) for p in peers)
            tx_total = sum(_parse_int(p.get("tx")) for p in peers)
            tunnels.append(
                VpnTunnelInfo(
                    name=name,
                    vpn_type="wireguard",
                    up=_parse_bool(wg.get("running", True)),
                    local_ip=ip_by_iface.get(name, ("", ""))[0],
                    rx_bytes=rx_total,
                    tx_bytes=tx_total,
                    peers_online=len(peers),
                )
            )
        for idx, ipsec in enumerate(ipsec_peers, start=1):
            if not isinstance(ipsec, dict):
                continue
            tunnels.append(
                VpnTunnelInfo(
                    name=str(ipsec.get("id") or f"IPsec-{idx}"),
                    vpn_type="ipsec",
                    up=str(ipsec.get("state") or "established").lower() == "established",
                    remote_host=str(ipsec.get("remote-address") or ""),
                    local_ip=str(ipsec.get("local-address") or ""),
                    rx_bytes=_parse_int(ipsec.get("rx-bytes")),
                    tx_bytes=_parse_int(ipsec.get("tx-bytes")),
                    peers_online=1,
                )
            )
        return tunnels

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real reboot on MikroTik device %s", device.name)
        try:
            await self._http.post("/rest/system/reboot", json={})
        except httpx.RemoteProtocolError:
            # RouterOS often closes the socket immediately upon reboot
            pass
        return True

    async def kick_client(self, device: DeviceSnapshot, client_mac: str) -> bool:
        target = normalize_mac(client_mac)
        for endpoint in ("/rest/interface/wifi/registration-table", "/rest/interface/wireless/registration-table"):
            regs = await self._try_get(endpoint)
            if not isinstance(regs, list):
                continue
            for reg in regs:
                raw_mac = reg.get("mac-address")
                reg_id = reg.get(".id")
                if raw_mac and reg_id:
                    try:
                        if normalize_mac(str(raw_mac)) == target:
                            resp = await self._http.delete(f"{endpoint}/{reg_id}")
                            resp.raise_for_status()
                            logger.info("Kicked wireless client %s from MikroTik %s", target, device.name)
                            return True
                    except ValueError:
                        continue
        return False

    async def block_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target_ip = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target_ip:
            logger.warning("Cannot block %s on MikroTik %s: IP unknown", client_mac, device.name)
            return False
        resp = await self._http.put(
            "/rest/ip/firewall/address-list",
            json={
                "list": self._config.block_address_list,
                "address": target_ip,
                "comment": f"unifi-bridge:{client_mac}",
            },
        )
        resp.raise_for_status()
        logger.info("Blocked %s (%s) on MikroTik %s", client_mac, target_ip, device.name)
        return True

    async def unblock_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target_ip = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        entries = await self._try_get("/rest/ip/firewall/address-list")
        if not isinstance(entries, list):
            return False
        removed = False
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if entry.get("list") != self._config.block_address_list:
                continue
            if (target_ip and entry.get("address") == target_ip) or (
                f"unifi-bridge:{client_mac.lower()}" in str(entry.get("comment") or "").lower()
            ):
                entry_id = entry.get(".id")
                if entry_id:
                    resp = await self._http.delete(f"/rest/ip/firewall/address-list/{entry_id}")
                    resp.raise_for_status()
                    removed = True
        return removed

    async def set_port_poe(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        poe_id = self._poe_id_by_port_idx.get(port_idx)
        if not poe_id:
            return False
        resp = await self._http.patch(
            f"/rest/interface/ethernet/poe/{poe_id}",
            json={"poe-out": "auto-on" if enabled else "off"},
        )
        resp.raise_for_status()
        logger.info("Set MikroTik %s port %d PoE=%s", device.name, port_idx, enabled)
        return True

    async def power_cycle_port(self, device: DeviceSnapshot, port_idx: int) -> bool:
        poe_id = self._poe_id_by_port_idx.get(port_idx)
        if not poe_id:
            return False
        resp = await self._http.post(
            "/rest/interface/ethernet/poe/power-cycle",
            json={"numbers": poe_id, "duration": "3s"},
        )
        resp.raise_for_status()
        logger.warning("Power-cycled PoE port %d (%s) on MikroTik %s", port_idx, poe_id, device.name)
        return True

    async def set_port_enabled(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        if_name = getattr(self, "_port_name_by_idx", {}).get(port_idx) or next(
            (p.name for p in device.ports if p.port_idx == port_idx), None
        )
        if not if_name:
            return False
        resp = await self._http.patch(
            f"/rest/interface/ethernet/{if_name}",
            json={"disabled": "false" if enabled else "true"},
        )
        resp.raise_for_status()
        logger.info("Set MikroTik %s port %s enabled=%s", device.name, if_name, enabled)
        return True

    async def set_port_vlan(
        self,
        device: DeviceSnapshot,
        port_idx: int,
        *,
        pvid: int | None,
        tagged_vlans: list[int] | None = None,
    ) -> bool:
        if_name = getattr(self, "_port_name_by_idx", {}).get(port_idx) or next(
            (p.name for p in device.ports if p.port_idx == port_idx), None
        )
        if not if_name:
            return False
        updated = False
        if pvid is not None:
            bp_list = await self._try_get("/rest/interface/bridge/port") or []
            for bp in bp_list if isinstance(bp_list, list) else []:
                if isinstance(bp, dict) and bp.get("interface") == if_name and bp.get(".id"):
                    resp = await self._http.patch(
                        f"/rest/interface/bridge/port/{bp['.id']}",
                        json={"pvid": str(pvid)},
                    )
                    resp.raise_for_status()
                    updated = True
                    break
        if tagged_vlans is not None:
            bv_list = await self._try_get("/rest/interface/bridge/vlan") or []
            for vid in tagged_vlans:
                match = next(
                    (
                        bv for bv in (bv_list if isinstance(bv_list, list) else [])
                        if isinstance(bv, dict) and str(vid) in str(bv.get("vlan-ids") or "").split(",")
                    ),
                    None,
                )
                if match and match.get(".id"):
                    existing_tagged = [x.strip() for x in str(match.get("tagged") or "").split(",") if x.strip()]
                    if if_name not in existing_tagged:
                        existing_tagged.append(if_name)
                        resp = await self._http.patch(
                            f"/rest/interface/bridge/vlan/{match['.id']}",
                            json={"tagged": ",".join(existing_tagged)},
                        )
                        resp.raise_for_status()
                        updated = True
        logger.info("Updated MikroTik %s port %s VLAN (pvid=%s, tagged=%s, ok=%s)", device.name, if_name, pvid, tagged_vlans, updated)
        return updated

    async def set_locate(self, device: DeviceSnapshot, enabled: bool) -> bool:
        if not enabled:
            return True
        resp = await self._http.post("/rest/blink", json={"duration": "30s"})
        resp.raise_for_status()
        logger.info("Triggered 30s LED blink locate on MikroTik %s", device.name)
        return True

    async def set_client_rate_limit(
        self,
        device: DeviceSnapshot,
        client_mac: str,
        *,
        down_kbps: int | None,
        up_kbps: int | None,
        client_ip: str | None = None,
    ) -> bool:
        target_ip = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        queue_name = f"pontaro-limit-{client_mac.lower().replace(':', '')}"
        existing = await self._try_get("/rest/queue/simple") or []
        existing_id = next(
            (q.get(".id") for q in existing if isinstance(q, dict) and q.get("name") == queue_name),
            None,
        )
        if not down_kbps and not up_kbps:
            if existing_id:
                resp = await self._http.delete(f"/rest/queue/simple/{existing_id}")
                resp.raise_for_status()
                return True
            return False
        if not target_ip:
            logger.warning("Cannot rate-limit %s on MikroTik %s: IP unknown", client_mac, device.name)
            return False
        up_str = f"{up_kbps}k" if up_kbps else "0"
        down_str = f"{down_kbps}k" if down_kbps else "0"
        payload = {
            "name": queue_name,
            "target": f"{target_ip}/32",
            "max-limit": f"{up_str}/{down_str}",
            "comment": f"pontaro:{client_mac}",
        }
        if existing_id:
            resp = await self._http.patch(f"/rest/queue/simple/{existing_id}", json=payload)
        else:
            resp = await self._http.put("/rest/queue/simple", json=payload)
        resp.raise_for_status()
        logger.info("Applied MikroTik Simple Queue %s (%s) on %s", queue_name, payload["max-limit"], device.name)
        return True

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        await self._http.post("/rest/system/package/update/check-for-updates", json={})
        info = await self._try_get("/rest/system/package/update") or {}
        if isinstance(info, list) and info:
            info = info[0]
        status_str = str(info.get("status") or "").lower() if isinstance(info, dict) else ""
        latest = str(info.get("latest-version") or "") if isinstance(info, dict) else ""
        available = "new version is available" in status_str
        return UpdateStatus(
            available=available,
            current_version=device.firmware_version,
            latest_version=latest,
        )

    async def start_update(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real RouterOS package update on %s", device.name)
        try:
            await self._http.post("/rest/system/package/update/install", json={})
        except httpx.RemoteProtocolError:
            pass
        return True

    async def set_ap_radio(
        self,
        device: DeviceSnapshot,
        *,
        radio: str,
        channel: int | None = None,
        tx_power_dbm: int | None = None,
    ) -> bool:
        """Push channel / TX-power override to a MikroTik RouterOS WiFi interface."""
        wifi_ifaces = await self._try_get("/rest/interface/wifi")
        endpoint = "/rest/interface/wifi"
        if wifi_ifaces is None:
            wifi_ifaces = await self._try_get("/rest/interface/wireless") or []
            endpoint = "/rest/interface/wireless"
        if not isinstance(wifi_ifaces, list):
            return False
        for wif in wifi_ifaces:
            if not isinstance(wif, dict) or not wif.get(".id"):
                continue
            freq = _parse_int(wif.get("channel.frequency") or wif.get("frequency"), 5180)
            w_radio, _ = _freq_to_radio_and_channel(freq)
            if w_radio != radio:
                continue
            patch: dict[str, str] = {}
            if channel is not None:
                target_freq = (2407 + channel * 5) if radio == "ng" else (5000 + channel * 5)
                if endpoint.endswith("/wifi"):
                    patch["channel.frequency"] = str(target_freq)
                else:
                    patch["frequency"] = str(target_freq)
            if tx_power_dbm is not None:
                if endpoint.endswith("/wifi"):
                    patch["configuration.tx-power"] = str(tx_power_dbm)
                else:
                    patch["tx-power"] = str(tx_power_dbm)
            if patch:
                resp = await self._http.patch(f"{endpoint}/{wif['.id']}", json=patch)
                resp.raise_for_status()
                logger.info("Updated MikroTik %s radio %s (%s)", device.name, radio, patch)
                return True
        return False

    async def run_rf_scan(self, device: DeviceSnapshot) -> list[NeighborApInfo]:
        """Execute an on-demand RF scan on MikroTik WiFi/Wireless interfaces."""
        wifi_ifaces = await self._try_get("/rest/interface/wifi")
        scan_ep = "/rest/interface/wifi/scan"
        if wifi_ifaces is None:
            wifi_ifaces = await self._try_get("/rest/interface/wireless") or []
            scan_ep = "/rest/interface/wireless/scan"
        results: list[NeighborApInfo] = []
        for wif in (wifi_ifaces if isinstance(wifi_ifaces, list) else []):
            if not isinstance(wif, dict) or _parse_bool(wif.get("disabled")) or not wif.get("name"):
                continue
            try:
                resp = await self._http.post(scan_ep, json={"number": str(wif["name"]), "duration": "3s"})
                if resp.status_code != 200:
                    continue
                rows = resp.json()
                for row in (rows if isinstance(rows, list) else []):
                    if not isinstance(row, dict) or not row.get("address"):
                        continue
                    try:
                        bssid = normalize_mac(str(row["address"]))
                    except ValueError:
                        continue
                    freq = _parse_int(str(row.get("channel") or row.get("frequency") or "2412").split("/")[0], 2412)
                    r_band, ch = _freq_to_radio_and_channel(freq)
                    results.append(
                        NeighborApInfo(
                            bssid=bssid,
                            essid=str(row.get("ssid") or ""),
                            channel=ch,
                            freq_mhz=freq,
                            rssi=_parse_int(row.get("sig") or row.get("signal"), -75),
                            security=str(row.get("security") or "wpa2").lower(),
                            radio=r_band,
                        )
                    )
            except Exception as exc:
                logger.debug("MikroTik RF scan on %s failed: %s", wif.get("name"), exc)
        return results
