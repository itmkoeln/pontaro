"""Vendor adapters for OPNsense, TP-Link Omada, and MikroTik RouterOS."""

from unifi_bridge.adapters.base import (
    ArpEntry,
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    PortInfo,
    StationInfo,
    SystemStats,
    VapInfo,
    VendorAdapter,
)
from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter

__all__ = [
    "ArpEntry",
    "DeviceRole",
    "DeviceSnapshot",
    "FritzboxAdapter",
    "InterfaceInfo",
    "MikrotikAdapter",
    "OmadaAdapter",
    "OpnsenseAdapter",
    "PortInfo",
    "StationInfo",
    "SystemStats",
    "VapInfo",
    "VendorAdapter",
]
