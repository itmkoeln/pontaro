"""Real pfSense CE / Plus REST API v2 (pfSense-pkg-RESTAPI) adapter with 100% OPNsense parity."""

from __future__ import annotations

import ipaddress
import logging
import re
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
    SystemStats,
    UpdateStatus,
    VendorAdapter,
    VpnTunnelInfo,
)
from unifi_bridge.config import PfsenseConfig, normalize_mac

logger = logging.getLogger(__name__)


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except (TypeError, ValueError):
        return default


def _parse_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(str(val).strip().rstrip("%").replace("ms", "").strip())
    except (TypeError, ValueError):
        return default


def _cidr_to_netmask(bits: int) -> str:
    try:
        return str(ipaddress.IPv4Network(f"0.0.0.0/{bits}").netmask)
    except ValueError:
        return "255.255.255.0"


def _parse_pfsense_uptime(raw: Any) -> int:
    if isinstance(raw, (int, float)):
        return max(1, int(raw))
    text = str(raw or "")
    total = 0
    m_days = re.search(r"(\d+)\s+day", text)
    if m_days:
        total += int(m_days.group(1)) * 86400
    m_hms = re.search(r"(\d+):(\d+)(?::(\d+))?", text)
    if m_hms:
        total += int(m_hms.group(1)) * 3600 + int(m_hms.group(2)) * 60 + int(m_hms.group(3) or 0)
    return max(1, total)


def _parse_speed_mbps(media: Any, device_name: str = "") -> int:
    text = str(media or "").lower()
    if "100g" in text:
        return 100000
    if "40g" in text:
        return 40000
    if "25g" in text:
        return 25000
    if "10g" in text or "10000" in text:
        return 10000
    if "2500" in text or "2.5g" in text:
        return 2500
    if "1000" in text or "1g" in text:
        return 1000
    if "100base" in text:
        return 100
    dev = device_name.lower()
    if dev.startswith(("vmx", "ix", "ixl", "cxl", "mlx", "bnxt")):
        return 10000
    return 1000


class PfsenseAdapter(VendorAdapter):
    """Connects directly to pfSense CE / Plus via pfSense-pkg-RESTAPI v2 (/api/v2/...)."""

    vendor_name = "pfsense"

    def __init__(self, config: PfsenseConfig, http_client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._base_url = config.url.rstrip("/")
        self._owns_client = http_client is None
        headers: dict[str, str] = {"Accept": "application/json"}
        auth: httpx.BasicAuth | None = None
        if config.api_key:
            headers["X-API-Key"] = config.api_key
        elif config.username and config.password:
            auth = httpx.BasicAuth(config.username, config.password)
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            headers=headers,
            auth=auth,
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        self._last_arp_by_mac: dict[str, str] = {}
        self._prev_if_counters: dict[str, tuple[float, int, int, int, int]] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def _try_get_data(self, *paths: str) -> Any:
        for path in paths:
            try:
                resp = await self._http.get(path)
                if resp.status_code == 200:
                    body = resp.json()
                    if isinstance(body, dict) and "data" in body:
                        return body["data"]
                    return body
            except Exception as exc:
                logger.debug("pfSense optional endpoint %s failed: %s", path, exc)
        return None

    async def poll_all(self) -> list[DeviceSnapshot]:
        if not self._config.enabled:
            return []

        sys_status = await self._try_get_data("/api/v2/status/system") or {}
        sys_ver = await self._try_get_data("/api/v2/system/version") or {}
        ifaces_raw = await self._try_get_data("/api/v2/status/interfaces") or []
        gateways_raw = await self._try_get_data("/api/v2/status/gateways") or []
        arp_raw = await self._try_get_data("/api/v2/diagnostics/arp_table") or []
        dhcp_raw = await self._try_get_data("/api/v2/status/dhcp_server/leases") or []
        ipsec_raw = await self._try_get_data("/api/v2/status/ipsec/sas") or []
        ovpn_raw = await self._try_get_data("/api/v2/status/openvpn/servers") or []
        wg_raw = await self._try_get_data("/api/v2/vpn/wireguard/tunnels") or []
        nat_raw = await self._try_get_data("/api/v2/firewall/nat/port_forwards") or []

        # System telemetry
        uptime_seconds = _parse_pfsense_uptime(sys_status.get("uptime") if isinstance(sys_status, dict) else 1)
        cpu_pct = _parse_float(sys_status.get("cpu_usage")) if isinstance(sys_status, dict) else 0.0
        mem_pct = _parse_float(sys_status.get("mem_usage")) if isinstance(sys_status, dict) else 0.0
        load_raw = sys_status.get("cpu_load_avg") if isinstance(sys_status, dict) else None
        if isinstance(load_raw, list):
            load_parts = [_parse_float(x) for x in load_raw[:3]]
        elif isinstance(load_raw, str):
            load_parts = [_parse_float(x) for x in load_raw.split(",")[:3]]
        else:
            load_parts = [0.0, 0.0, 0.0]
        while len(load_parts) < 3:
            load_parts.append(0.0)

        temp_c: float | None = None
        temperatures: list[dict[str, object]] = []
        if isinstance(sys_status, dict) and sys_status.get("temp_c") is not None:
            temp_c = _parse_float(sys_status.get("temp_c"))
            if temp_c > 0:
                temperatures.append({"name": "cpu", "type": "cpu", "value": int(round(temp_c))})

        firmware_version = (
            str(sys_ver.get("version") or sys_ver.get("base") or "pfSense")
            if isinstance(sys_ver, dict)
            else "pfSense"
        )

        # DHCP hostname lookup
        dhcp_hostnames: dict[str, str] = {}
        for lease in (dhcp_raw if isinstance(dhcp_raw, list) else []):
            if not isinstance(lease, dict):
                continue
            raw_mac = lease.get("mac")
            hostname = str(lease.get("hostname") or "").strip()
            if raw_mac and hostname:
                try:
                    dhcp_hostnames[normalize_mac(str(raw_mac))] = hostname
                except ValueError:
                    pass

        # Interfaces (Dual-WAN + IPv4/IPv6 + live delta throughput)
        interfaces: list[InterfaceInfo] = []
        now_mono = time.monotonic()
        for iface in (ifaces_raw if isinstance(ifaces_raw, list) else []):
            if not isinstance(iface, dict):
                continue
            if_name = str(iface.get("name") or iface.get("id") or "")
            desc = str(iface.get("descr") or if_name)
            hwif = str(iface.get("hwif") or if_name)
            raw_mac = iface.get("macaddr") or iface.get("mac")
            if not raw_mac:
                continue
            try:
                iface_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue

            ip_addr = str(iface.get("ipaddr") or "")
            subnetbits = _parse_int(iface.get("subnet"), 24)
            netmask = _cidr_to_netmask(subnetbits)
            ipv6_addrs: list[str] = []
            if iface.get("ipaddrv6"):
                bits6 = iface.get("subnetv6")
                ipv6_addrs.append(f"{iface['ipaddrv6']}/{bits6}" if bits6 else str(iface["ipaddrv6"]))

            status_str = str(iface.get("status") or "up").lower()
            is_up = status_str not in ("down", "no carrier", "inactive")
            is_wan = (
                if_name.lower() == self._config.wan_interface.lower()
                or desc.lower() == self._config.wan_interface.lower()
            )
            is_wan2 = bool(
                self._config.wan2_interface
                and (
                    if_name.lower() == self._config.wan2_interface.lower()
                    or desc.lower() == self._config.wan2_interface.lower()
                )
            )

            rx_bytes = _parse_int(iface.get("inbytes") or iface.get("inbytespass"))
            tx_bytes = _parse_int(iface.get("outbytes") or iface.get("outbytespass"))
            rx_packets = _parse_int(iface.get("inpkts") or iface.get("inpktspass"))
            tx_packets = _parse_int(iface.get("outpkts") or iface.get("outpktspass"))

            rx_bytes_r = tx_bytes_r = rx_packets_r = tx_packets_r = 0.0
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
                    name=desc,
                    mac=iface_mac,
                    ip=ip_addr,
                    netmask=netmask,
                    up=is_up,
                    speed_mbps=_parse_speed_mbps(iface.get("media"), hwif),
                    full_duplex="half" not in str(iface.get("media") or "").lower(),
                    is_wan=is_wan,
                    is_wan2=is_wan2,
                    rx_bytes=rx_bytes,
                    tx_bytes=tx_bytes,
                    rx_packets=rx_packets,
                    tx_packets=tx_packets,
                    rx_errors=_parse_int(iface.get("inerrs")),
                    tx_errors=_parse_int(iface.get("outerrs")),
                    rx_bytes_r=rx_bytes_r,
                    tx_bytes_r=tx_bytes_r,
                    rx_packets_r=rx_packets_r,
                    tx_packets_r=tx_packets_r,
                    ipv6_addresses=ipv6_addrs,
                )
            )

        # ARP table
        arp_table: list[ArpEntry] = []
        self._last_arp_by_mac.clear()
        for entry in (arp_raw if isinstance(arp_raw, list) else []):
            if not isinstance(entry, dict):
                continue
            raw_mac = entry.get("mac_address") or entry.get("mac")
            ip_val = str(entry.get("ip_address") or entry.get("ip") or "").strip()
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            self._last_arp_by_mac[norm_mac] = ip_val
            hostname = str(entry.get("hostname") or "").strip() or dhcp_hostnames.get(norm_mac, "")
            arp_table.append(
                ArpEntry(
                    mac=norm_mac,
                    ip=ip_val,
                    interface=str(entry.get("interface") or ""),
                    hostname=hostname,
                )
            )

        # Dual-WAN Gateway health (dpinger)
        gateway_health, gateway_health_wan2 = self._parse_dual_wan_health(
            gateways_raw if isinstance(gateways_raw, list) else [],
            wan1_name=self._config.wan_interface,
            wan2_name=self._config.wan2_interface,
        )

        # VPN tunnels (WireGuard + IPsec + OpenVPN)
        vpn_tunnels = self._parse_vpn_tunnels(
            wg_raw if isinstance(wg_raw, list) else [],
            ipsec_raw if isinstance(ipsec_raw, list) else [],
            ovpn_raw if isinstance(ovpn_raw, list) else [],
        )

        # Port-Forwards / NAT
        port_forwards: list[PortForwardRule] = []
        for row in (nat_raw if isinstance(nat_raw, list) else []):
            if not isinstance(row, dict):
                continue
            port_forwards.append(
                PortForwardRule(
                    name=str(row.get("descr") or "pfSense-NAT"),
                    protocol=str(row.get("protocol") or "tcp").lower(),
                    external_port=str(row.get("destination_port") or ""),
                    internal_ip=str(row.get("target") or ""),
                    internal_port=str(row.get("local_port") or row.get("destination_port") or ""),
                    enabled=not bool(row.get("disabled", False)),
                )
            )

        primary_mac = self._config.mac
        if not primary_mac:
            lan = next((i for i in interfaces if not i.is_wan and not i.is_wan2), None)
            wan = next((i for i in interfaces if i.is_wan), None)
            chosen = lan or wan
            if chosen is None:
                raise RuntimeError("pfSense returned no interfaces with MAC addresses; set 'pfsense.mac' in config")
            primary_mac = chosen.mac

        mgmt_ip = urlparse(self._base_url).hostname or ""
        lan_iface = next((i for i in interfaces if not i.is_wan and i.ip), None)

        return [
            DeviceSnapshot(
                vendor=self.vendor_name,
                device_id=f"pfsense:{primary_mac}",
                mac=primary_mac,
                name=self._config.name,
                ip=mgmt_ip,
                role=DeviceRole.GATEWAY,
                unifi_model=self._config.unifi_model,
                firmware_version=f"pfSense {firmware_version}",
                uptime_seconds=uptime_seconds,
                netmask=lan_iface.netmask if lan_iface else "255.255.255.0",
                gateway_ip=gateway_health.gateway_ip if gateway_health else "",
                sys_stats=SystemStats(
                    cpu_pct=cpu_pct,
                    mem_pct=mem_pct,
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
                vpn_tunnels=vpn_tunnels,
                port_forwards=port_forwards,
            )
        ]

    @staticmethod
    def _to_gateway_health(item: dict[str, Any]) -> GatewayHealth:
        status_raw = str(item.get("status") or "online").lower()
        status = (
            "offline"
            if "down" in status_raw or "offline" in status_raw
            else ("degraded" if "loss" in status_raw or "delay" in status_raw else "online")
        )
        return GatewayHealth(
            latency_ms=_parse_float(item.get("delay")),
            loss_pct=_parse_float(item.get("loss")),
            gateway_ip=str(item.get("monitorip") or item.get("srcip") or ""),
            status=status,
        )

    @classmethod
    def _parse_dual_wan_health(
        cls,
        items: list[dict[str, Any]],
        *,
        wan1_name: str,
        wan2_name: str | None,
    ) -> tuple[GatewayHealth | None, GatewayHealth | None]:
        valid = [g for g in items if isinstance(g, dict)]
        if not valid:
            return None, None
        wan1 = next((g for g in valid if wan1_name.lower() in str(g.get("name") or "").lower()), valid[0])
        h1 = cls._to_gateway_health(wan1)
        h2: GatewayHealth | None = None
        if wan2_name:
            wan2 = next(
                (g for g in valid if wan2_name.lower() in str(g.get("name") or "").lower()),
                next((g for g in valid if g is not wan1), None),
            )
            if wan2 is not None:
                h2 = cls._to_gateway_health(wan2)
        return h1, h2

    @staticmethod
    def _parse_vpn_tunnels(
        wg_rows: list[Any],
        ipsec_rows: list[Any],
        ovpn_rows: list[Any],
    ) -> list[VpnTunnelInfo]:
        tunnels: list[VpnTunnelInfo] = []
        for idx, wg in enumerate(wg_rows, start=1):
            if not isinstance(wg, dict):
                continue
            tunnels.append(
                VpnTunnelInfo(
                    name=str(wg.get("name") or wg.get("descr") or f"tun_wg{idx - 1}"),
                    vpn_type="wireguard",
                    up=bool(wg.get("enabled", True)),
                    peers_online=len(wg.get("peers") or []) if isinstance(wg.get("peers"), list) else 0,
                )
            )
        for idx, ipsec in enumerate(ipsec_rows, start=1):
            if not isinstance(ipsec, dict):
                continue
            tunnels.append(
                VpnTunnelInfo(
                    name=str(ipsec.get("con_id") or ipsec.get("name") or f"IPsec-{idx}"),
                    vpn_type="ipsec",
                    up=str(ipsec.get("state") or "ESTABLISHED").upper() == "ESTABLISHED",
                    remote_host=str(ipsec.get("remote_host") or ""),
                    local_ip=str(ipsec.get("local_host") or ""),
                    rx_bytes=_parse_int(ipsec.get("bytes_in")),
                    tx_bytes=_parse_int(ipsec.get("bytes_out")),
                    peers_online=1,
                )
            )
        for idx, ovpn in enumerate(ovpn_rows, start=1):
            if not isinstance(ovpn, dict):
                continue
            conns = ovpn.get("conns") if isinstance(ovpn.get("conns"), list) else []
            tunnels.append(
                VpnTunnelInfo(
                    name=str(ovpn.get("name") or f"OpenVPN-{idx}"),
                    vpn_type="openvpn",
                    up=str(ovpn.get("status") or "up").lower() in ("up", "connected"),
                    rx_bytes=sum(_parse_int(c.get("bytes_recv")) for c in conns if isinstance(c, dict)),
                    tx_bytes=sum(_parse_int(c.get("bytes_sent")) for c in conns if isinstance(c, dict)),
                    peers_online=len(conns),
                )
            )
        return tunnels

    # ------------------------------------------------------------------
    # Actions (Reboot, Block/Unblock, Rate-Limit, Update)
    # ------------------------------------------------------------------
    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real reboot on pfSense gateway %s", self._config.name)
        resp = await self._http.post("/api/v2/diagnostics/reboot", json={})
        resp.raise_for_status()
        return True

    async def _modify_block_alias(self, target_ip: str, *, add: bool) -> bool:
        aliases = await self._try_get_data("/api/v2/firewall/aliases") or []
        alias = next(
            (a for a in (aliases if isinstance(aliases, list) else []) if isinstance(a, dict) and a.get("name") == self._config.block_alias),
            None,
        )
        if alias is None:
            if not add:
                return False
            resp = await self._http.post(
                "/api/v2/firewall/alias",
                json={"name": self._config.block_alias, "type": "host", "address": [target_ip], "descr": "Pontaro blocked clients"},
            )
            resp.raise_for_status()
        else:
            addrs = list(alias.get("address") or [])
            if add and target_ip not in addrs:
                addrs.append(target_ip)
            elif not add and target_ip in addrs:
                addrs.remove(target_ip)
            resp = await self._http.patch(
                "/api/v2/firewall/alias",
                json={"id": alias["id"], "address": addrs},
            )
            resp.raise_for_status()
        await self._http.post("/api/v2/firewall/apply", json={})
        return True

    async def block_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target:
            logger.warning("Cannot block %s on pfSense: IP unknown", client_mac)
            return False
        ok = await self._modify_block_alias(target, add=True)
        logger.info("Blocked %s (%s) via pfSense alias '%s'", client_mac, target, self._config.block_alias)
        return ok

    async def unblock_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target:
            return False
        return await self._modify_block_alias(target, add=False)

    async def set_client_rate_limit(
        self,
        device: DeviceSnapshot,
        client_mac: str,
        *,
        down_kbps: int | None,
        up_kbps: int | None,
        client_ip: str | None = None,
    ) -> bool:
        """Apply a per-client bandwidth limiter via pfSense Traffic Shaper Limiter API."""
        target = client_ip or self._last_arp_by_mac.get(client_mac.lower())
        if not target or (not down_kbps and not up_kbps):
            return False
        tag = f"pontaro_{client_mac.lower().replace(':', '')}"
        if down_kbps:
            resp = await self._http.post(
                "/api/v2/firewall/traffic_shaper/limiter",
                json={"name": f"{tag}_down", "enabled": True, "bandwidth": [{"bw": down_kbps, "bwscale": "Kb"}], "descr": f"Pontaro {target} down"},
            )
            resp.raise_for_status()
        if up_kbps:
            resp = await self._http.post(
                "/api/v2/firewall/traffic_shaper/limiter",
                json={"name": f"{tag}_up", "enabled": True, "bandwidth": [{"bw": up_kbps, "bwscale": "Kb"}], "descr": f"Pontaro {target} up"},
            )
            resp.raise_for_status()
        await self._http.post("/api/v2/firewall/apply", json={})
        return True

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        ver = await self._try_get_data("/api/v2/system/version") or {}
        available = bool(ver.get("update_available")) if isinstance(ver, dict) else False
        latest = str(ver.get("latest_version") or ver.get("version") or "") if isinstance(ver, dict) else ""
        return UpdateStatus(available=available, current_version=device.firmware_version, latest_version=latest)

    async def start_update(self, device: DeviceSnapshot) -> bool:
        logger.warning("Executing real pfSense system upgrade on %s", self._config.name)
        resp = await self._http.post("/api/v2/diagnostics/command_prompt", json={"command": "pfSense-upgrade -y"})
        resp.raise_for_status()
        return True
