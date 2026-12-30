"""Normalized multi-vendor device telemetry models and adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum


class DeviceRole(str, Enum):
    GATEWAY = "gateway"
    SWITCH = "switch"
    AP = "ap"


@dataclass
class SystemStats:
    cpu_pct: float = 0.0
    mem_pct: float = 0.0
    mem_total_bytes: int = 0
    mem_used_bytes: int = 0
    loadavg_1: float = 0.0
    loadavg_5: float = 0.0
    loadavg_15: float = 0.0
    temperature_c: float | None = None
    fan_level: int | None = None  # 0-100 (%)
    power_consumption_w: float | None = None
    voltage_v: float | None = None
    temperatures: list[dict[str, object]] = field(default_factory=list)


@dataclass
class UpdateStatus:
    available: bool = False
    current_version: str = ""
    latest_version: str = ""
    upgrading: bool = False


@dataclass
class GatewayHealth:
    latency_ms: float = 0.0
    loss_pct: float = 0.0
    gateway_ip: str = ""
    status: str = "online"


@dataclass
class InterfaceInfo:
    name: str
    mac: str
    ip: str = ""
    netmask: str = ""
    up: bool = True
    speed_mbps: int = 1000
    full_duplex: bool = True
    is_wan: bool = False
    is_wan2: bool = False
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_bytes_r: float = 0.0
    tx_bytes_r: float = 0.0
    rx_packets: int = 0
    tx_packets: int = 0
    rx_packets_r: float = 0.0
    tx_packets_r: float = 0.0
    rx_broadcast: int = 0
    rx_multicast: int = 0
    rx_errors: int = 0
    tx_errors: int = 0
    rx_dropped: int = 0
    tx_dropped: int = 0
    ipv6_addresses: list[str] = field(default_factory=list)


@dataclass
class SfpInfo:
    present: bool = True
    vendor: str = ""
    part_number: str = ""
    serial: str = ""
    compliance: str = ""
    wavelength_nm: float | None = None
    temperature_c: float | None = None
    voltage_v: float | None = None
    rx_power_dbm: float | None = None
    tx_power_dbm: float | None = None
    tx_bias_ma: float | None = None
    rx_fault: bool = False
    tx_fault: bool = False


@dataclass
class PortInfo:
    port_idx: int
    name: str
    up: bool = False
    enable: bool = True
    speed_mbps: int = 0
    full_duplex: bool = True
    media: str = "GE"
    is_uplink: bool = False
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_bytes_r: float = 0.0
    tx_bytes_r: float = 0.0
    rx_packets: int = 0
    tx_packets: int = 0
    rx_packets_r: float = 0.0
    tx_packets_r: float = 0.0
    rx_broadcast: int = 0
    rx_multicast: int = 0
    rx_errors: int = 0
    tx_errors: int = 0
    poe_capable: bool = False
    poe_enable: bool = False
    poe_power_w: float = 0.0
    poe_voltage_v: float = 0.0
    poe_current_ma: float = 0.0
    pvid: int | None = None
    tagged_vlans: list[int] = field(default_factory=list)
    port_profile: str = ""
    stp_state: str = ""  # "forwarding" | "blocking" | "disabled"
    stp_pathcost: int = 0
    agg_port_idx: int | None = None  # LAG / LACP group leader port_idx
    isolation: bool = False
    sfp: SfpInfo | None = None
    mac_table: list[dict[str, object]] = field(default_factory=list)


@dataclass
class StationInfo:
    mac: str
    ip: str = ""
    hostname: str = ""
    signal_dbm: int = -60
    noise_dbm: int = -95
    rssi: int = 35
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_bytes_r: float = 0.0
    tx_bytes_r: float = 0.0
    rx_packets: int = 0
    tx_packets: int = 0
    rx_rate_kbps: int = 0
    tx_rate_kbps: int = 0
    uptime: int = 0
    idletime: int = 0
    vlan: int | None = None
    authorized: bool = True


@dataclass
class VapInfo:
    essid: str
    bssid: str
    radio: str = "na"  # "ng" (2.4GHz), "na" (5GHz), "6e" (6GHz)
    channel: int = 36
    channel_width_mhz: int = 80  # 20 | 40 | 80 | 160 | 320
    tx_power_dbm: int = 20
    is_guest: bool = False
    up: bool = True
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_packets: int = 0
    tx_packets: int = 0
    cu_total: int | None = None  # 0-100 % channel utilization
    cu_self_rx: int | None = None
    cu_self_tx: int | None = None
    noise_dbm: int | None = None
    tx_retries: int = 0
    satisfaction: int | None = None  # 0-100 WiFi Experience score
    stations: list[StationInfo] = field(default_factory=list)


@dataclass
class ArpEntry:
    mac: str
    ip: str
    interface: str = ""
    hostname: str = ""


@dataclass
class LldpNeighbor:
    """Real LLDP/CDP/MNDP neighbor observed on a local device port."""

    local_port_idx: int
    local_port_name: str
    chassis_id: str  # Lowercase colon-separated MAC of neighbor
    port_id: str = "1"
    port_desc: str = ""
    system_name: str = ""
    is_wired: bool = True


@dataclass
class UplinkInfo:
    """Real upstream connection of a Switch or AP for UniFi Topology Map rendering."""

    uplink_mac: str
    uplink_remote_port: int | None = None
    local_port_idx: int | None = None
    speed_mbps: int = 1000
    full_duplex: bool = True
    type: str = "wire"
    up: bool = True


@dataclass
class VpnTunnelInfo:
    """Real active VPN tunnel telemetry (WireGuard, IPsec, OpenVPN)."""

    name: str
    vpn_type: str  # "wireguard" | "ipsec" | "openvpn"
    up: bool = True
    remote_host: str = ""
    local_ip: str = ""
    rx_bytes: int = 0
    tx_bytes: int = 0
    peers_online: int = 0


@dataclass
class SpeedtestResult:
    """Real WAN speedtest measurement for UniFi Dashboard Speedtest History."""

    download_mbps: float
    upload_mbps: float
    latency_ms: float
    rundate: int  # Unix timestamp
    server: str = ""


@dataclass
class LineTelemetry:
    """Real physical WAN line metrics (FRITZ!Box DSL/Fiber/Cable/5G/LTE)."""

    access_type: str = ""  # "DSL" | "Fiber" | "Cable" | "5G" | "LTE"
    down_sync_kbps: int = 0
    up_sync_kbps: int = 0
    snr_down_db: float | None = None
    snr_up_db: float | None = None
    attenuation_down_db: float | None = None
    crc_errors: int = 0
    fec_errors: int = 0
    modulation: str = ""
    cellular_rsrp_dbm: int | None = None
    cellular_rsrq_db: int | None = None
    cellular_sinr_db: int | None = None
    cellular_band: str = ""
    cellular_operator: str = ""


@dataclass
class NeighborApInfo:
    """Real neighboring / rogue AP observed in RF environment scan (UniFi scan_table)."""

    bssid: str
    essid: str = ""
    channel: int = 1
    freq_mhz: int = 2412
    rssi: int = -75
    security: str = "wpa2"
    radio: str = "ng"


@dataclass
class PortForwardRule:
    """Real NAT / Port-Forwarding rule on Gateway/Modem."""

    name: str
    protocol: str = "tcp"
    external_port: str = ""
    internal_ip: str = ""
    internal_port: str = ""
    enabled: bool = True


@dataclass
class WanGeoInfo:
    """ISP / GeoIP attribution for a WAN uplink (UniFi geo_info / active_geo_info)."""

    address: str = ""
    isp_name: str = ""
    isp_organization: str = ""
    asn: int | None = None
    city: str = ""
    region: str = ""
    country_code: str = ""
    country_name: str = ""
    latitude: float | None = None
    longitude: float | None = None
    timezone: str = ""


@dataclass
class DeviceSnapshot:
    vendor: str  # "opnsense" | "omada" | "mikrotik" | "fritzbox"
    device_id: str  # Stable vendor-internal ID
    mac: str  # Lowercase colon-separated MAC used for UniFi Inform
    name: str
    ip: str
    role: DeviceRole
    unifi_model: str
    firmware_version: str
    uptime_seconds: int = 0
    netmask: str = "255.255.255.0"
    gateway_ip: str = ""
    serial: str = ""
    sys_stats: SystemStats = field(default_factory=SystemStats)
    interfaces: list[InterfaceInfo] = field(default_factory=list)
    ports: list[PortInfo] = field(default_factory=list)
    vaps: list[VapInfo] = field(default_factory=list)
    arp_table: list[ArpEntry] = field(default_factory=list)
    lldp_neighbors: list[LldpNeighbor] = field(default_factory=list)
    uplink: UplinkInfo | None = None
    gateway_health: GatewayHealth | None = None
    gateway_health_wan2: GatewayHealth | None = None
    wan_geo_info: dict[str, WanGeoInfo] = field(default_factory=dict)
    vpn_tunnels: list[VpnTunnelInfo] = field(default_factory=list)
    speedtest: SpeedtestResult | None = None
    line_telemetry: LineTelemetry | None = None
    scan_table: list[NeighborApInfo] = field(default_factory=list)
    port_forwards: list[PortForwardRule] = field(default_factory=list)
    update_status: UpdateStatus | None = None
    locating: bool = False


class VendorAdapter(ABC):
    """Abstract base class for real vendor API adapters."""

    vendor_name: str

    @abstractmethod
    async def close(self) -> None:
        """Close underlying network connections."""

    @abstractmethod
    async def poll_all(self) -> list[DeviceSnapshot]:
        """Poll live telemetry for all managed devices from this vendor."""

    @abstractmethod
    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        """Trigger a real reboot on the target device."""

    async def kick_client(self, device: DeviceSnapshot, client_mac: str) -> bool:
        """Disconnect/reconnect a client if supported by the vendor."""
        return False

    async def block_client(self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None) -> bool:
        """Block a client on the vendor device/controller if supported."""
        return False

    async def unblock_client(self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None) -> bool:
        """Unblock a previously blocked client if supported."""
        return False

    async def set_port_poe(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        """Toggle PoE output on a switch port if supported."""
        return False

    async def power_cycle_port(self, device: DeviceSnapshot, port_idx: int) -> bool:
        """Power-cycle PoE output on a switch port (off -> brief pause -> on) if supported."""
        return False

    async def set_port_enabled(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        """Administratively enable or disable a switch port if supported."""
        return False

    async def set_port_vlan(
        self,
        device: DeviceSnapshot,
        port_idx: int,
        *,
        pvid: int | None,
        tagged_vlans: list[int] | None = None,
    ) -> bool:
        """Change native PVID / tagged VLANs on a switch port if supported."""
        return False

    async def run_speedtest(self, device: DeviceSnapshot) -> SpeedtestResult | None:
        """Trigger a real WAN speedtest on the device if supported."""
        return None

    async def set_ap_radio(
        self,
        device: DeviceSnapshot,
        *,
        radio: str,
        channel: int | None = None,
        tx_power_dbm: int | None = None,
    ) -> bool:
        """Push AP radio channel / TX power override from UniFi Controller to vendor AP."""
        return False

    async def run_rf_scan(self, device: DeviceSnapshot) -> list[NeighborApInfo]:
        """Run an on-demand RF environment scan for neighboring APs (UniFi scan_table)."""
        return list(device.scan_table)

    async def set_locate(self, device: DeviceSnapshot, enabled: bool) -> bool:
        """Blink device status LED / locate beacon if supported."""
        return False

    async def set_client_rate_limit(
        self,
        device: DeviceSnapshot,
        client_mac: str,
        *,
        down_kbps: int | None,
        up_kbps: int | None,
        client_ip: str | None = None,
    ) -> bool:
        """Apply or clear a per-client bandwidth limit (down/up in Kbps) if supported."""
        return False

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        """Check whether a signed native firmware update is available on the vendor device."""
        return UpdateStatus(available=False, current_version=device.firmware_version)

    async def start_update(self, device: DeviceSnapshot) -> bool:
        """Trigger the native, signed firmware upgrade on the vendor device (never flashes Ubiquiti .bin)."""
        return False
