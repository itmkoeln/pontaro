"""Real device configuration extractor and UniFi Network Controller importer (Preview/Diff + Apply)."""

from __future__ import annotations

import ipaddress
import logging
from typing import Any

from pydantic import BaseModel, Field

from unifi_bridge.adapters.mikrotik import MikrotikAdapter, _parse_bool, _parse_int
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.adapters.pfsense import PfsenseAdapter
from unifi_bridge.config import BridgeConfig, normalize_mac
from unifi_bridge.db import Database
from unifi_bridge.protocol.controller_api import UnifiControllerApiClient

logger = logging.getLogger(__name__)


class ImportedNetwork(BaseModel):
    name: str
    vlan_id: int | None = None
    ip_subnet: str = ""
    purpose: str = "vlan-only"  # "vlan-only" | "corporate" | "wan" | "wan2"
    dhcp_enabled: bool = False
    dhcp_start: str = ""
    dhcp_stop: str = ""
    wan_networkgroup: str = ""  # "WAN" | "WAN2"
    wan_type: str = "dhcp"  # "dhcp" | "static"
    wan_ip: str = ""
    wan_netmask: str = ""
    wan_gateway: str = ""
    unifi_status: str = "create"  # "create" | "exists" | "unknown"
    existing_unifi_id: str | None = None


class ImportedWlan(BaseModel):
    ssid: str
    security: str = "wpapsk"  # "open" | "wpapsk"
    passphrase: str = ""
    vlan_id: int | None = None
    is_guest: bool = False
    enabled: bool = True
    unifi_status: str = "create"
    existing_unifi_id: str | None = None


class ImportedClient(BaseModel):
    mac: str
    hostname: str = ""
    fixed_ip: str = ""
    unifi_status: str = "create"
    existing_unifi_id: str | None = None


class ImportedDeviceAlias(BaseModel):
    mac: str
    name: str
    unifi_status: str = "unknown"  # "update" | "exists" | "not_adopted" | "unknown"
    existing_unifi_id: str | None = None


class ImportBundle(BaseModel):
    source: str
    source_label: str
    unifi_connected: bool = False
    unifi_warning: str = ""
    networks: list[ImportedNetwork] = Field(default_factory=list)
    wlans: list[ImportedWlan] = Field(default_factory=list)
    clients: list[ImportedClient] = Field(default_factory=list)
    devices: list[ImportedDeviceAlias] = Field(default_factory=list)


# ----------------------------------------------------------------------
# Source Extractors (real API calls against OPNsense / Omada / MikroTik)
# ----------------------------------------------------------------------
async def extract_opnsense_config(
    config: BridgeConfig, adapter: OpnsenseAdapter | None = None
) -> ImportBundle:
    if config.opnsense is None:
        raise ValueError("OPNsense ist nicht konfiguriert")

    owns = adapter is None
    opn = adapter or OpnsenseAdapter(config.opnsense)
    try:
        if_cfg = await opn._try_get_json("/api/diagnostics/interface/getInterfaceConfig") or {}
        vlan_raw = await opn._try_get_json("/api/interfaces/vlan_settings/searchItem") or {}
        dhcp_raw = await opn._try_get_json(
            "/api/dhcpv4/leases/searchLease",
            "/api/kea/leases4/search",
        ) or {}
        snaps = await opn.poll_all()

        networks: list[ImportedNetwork] = []
        seen_names: set[str] = set()

        # 0. WAN1 & WAN2 from live OPNsense snapshot -> UniFi Settings -> Internet
        if snaps:
            gw_snap = snaps[0]
            for iface in gw_snap.interfaces:
                if not (iface.is_wan or iface.is_wan2):
                    continue
                is_w2 = iface.is_wan2 and not iface.is_wan
                w_name = "WAN2" if is_w2 else "WAN"
                w_purpose = "wan2" if is_w2 else "wan"
                w_gw = (
                    (gw_snap.gateway_health_wan2.gateway_ip if gw_snap.gateway_health_wan2 else "")
                    if is_w2
                    else (gw_snap.gateway_health.gateway_ip if gw_snap.gateway_health else gw_snap.gateway_ip)
                )
                w_ip = iface.ip or ""
                w_mask = iface.netmask or "255.255.255.0"
                subnet_str = ""
                if w_ip:
                    try:
                        prefix = ipaddress.IPv4Network(f"0.0.0.0/{w_mask}").prefixlen
                        subnet_str = f"{w_ip}/{prefix}"
                    except ValueError:
                        subnet_str = w_ip
                if w_name.lower() not in seen_names:
                    seen_names.add(w_name.lower())
                    networks.append(
                        ImportedNetwork(
                            name=w_name,
                            ip_subnet=subnet_str,
                            purpose=w_purpose,
                            wan_networkgroup="WAN2" if is_w2 else "WAN",
                            wan_type="static" if (w_ip and w_gw) else "dhcp",
                            wan_ip=w_ip,
                            wan_netmask=w_mask,
                            wan_gateway=w_gw,
                        )
                    )

        # 1. Explicit VLANs from OPNsense VLAN settings
        for row in (vlan_raw.get("rows", []) if isinstance(vlan_raw, dict) else []):
            if not isinstance(row, dict):
                continue
            tag = _parse_int(row.get("tag"))
            desc = str(row.get("descr") or row.get("vlanif") or f"VLAN-{tag}").strip()
            if tag > 0 and desc.lower() not in seen_names:
                seen_names.add(desc.lower())
                networks.append(
                    ImportedNetwork(
                        name=desc,
                        vlan_id=tag,
                        purpose="vlan-only",
                    )
                )

        # 2. LAN / OPT interfaces with IPv4 subnets (skip already-extracted WAN1/WAN2 subnets)
        wan_subnets = {n.ip_subnet for n in networks if n.purpose in ("wan", "wan2") and n.ip_subnet}
        if isinstance(if_cfg, dict):
            for if_name, cfg in if_cfg.items():
                if not isinstance(cfg, dict) or if_name.startswith(("lo", "pflog", "enc")):
                    continue
                desc = str(cfg.get("description") or if_name).strip()
                if desc.lower() == config.opnsense.wan_interface.lower() or if_name.lower() == config.opnsense.wan_interface.lower():
                    continue
                if config.opnsense.wan2_interface and (
                    desc.lower() == config.opnsense.wan2_interface.lower()
                    or if_name.lower() == config.opnsense.wan2_interface.lower()
                ):
                    continue
                ipv4_list = cfg.get("ipv4") or []
                subnet = ""
                if isinstance(ipv4_list, list) and ipv4_list:
                    first = ipv4_list[0]
                    if isinstance(first, dict) and first.get("ipaddr"):
                        bits = _parse_int(first.get("subnetbits"), 24)
                        try:
                            net = ipaddress.IPv4Interface(f"{first['ipaddr']}/{bits}")
                            subnet = f"{net.ip}/{bits}"
                        except ValueError:
                            pass
                if subnet and subnet in wan_subnets:
                    continue
                vlan_tag = _parse_int(cfg.get("vlan_tag")) or None
                # Skip untagged native LAN (no VLAN ID) — UniFi 'vlan-only' requires VLAN 1-4094 and native LAN is already 'Default'
                if not vlan_tag:
                    continue
                if desc.lower() not in seen_names:
                    seen_names.add(desc.lower())
                    networks.append(
                        ImportedNetwork(
                            name=desc,
                            vlan_id=vlan_tag,
                            ip_subnet=subnet,
                            purpose="vlan-only",
                        )
                    )

        # 3. DHCP Leases / Static Mappings
        clients: list[ImportedClient] = []
        seen_macs: set[str] = set()
        for row in (dhcp_raw.get("rows", []) if isinstance(dhcp_raw, dict) else []):
            if not isinstance(row, dict):
                continue
            raw_mac = row.get("mac") or row.get("hwaddr")
            ip_val = str(row.get("address") or row.get("ip") or "").strip()
            hostname = str(row.get("hostname") or "").strip()
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            if norm_mac in seen_macs:
                continue
            seen_macs.add(norm_mac)
            clients.append(ImportedClient(mac=norm_mac, hostname=hostname or norm_mac, fixed_ip=ip_val))

        devices = [ImportedDeviceAlias(mac=s.mac, name=s.name) for s in snaps]

        return ImportBundle(
            source="opnsense",
            source_label=f"OPNsense ({config.opnsense.name})",
            networks=networks,
            wlans=[],
            clients=clients,
            devices=devices,
        )
    finally:
        if owns:
            await opn.close()


async def extract_omada_config(
    config: BridgeConfig, adapter: OmadaAdapter | None = None
) -> ImportBundle:
    if config.omada is None:
        raise ValueError("TP-Link Omada ist nicht konfiguriert")

    owns = adapter is None
    omada = adapter or OmadaAdapter(config.omada)
    try:
        prefix = omada._site_prefix()
        snaps = await omada.poll_all()

        networks: list[ImportedNetwork] = []
        try:
            lan_nets = await omada._fetch_paginated(f"{prefix}/lan-networks", page_size=100)
            for net in lan_nets:
                name = str(net.get("name") or "").strip()
                if not name:
                    continue
                vlan_id = _parse_int(net.get("vlan")) or None
                gw_subnet = str(net.get("gatewaySubnet") or net.get("subnet") or "").strip()
                dhcp_cfg = net.get("dhcpSettings") or {}
                networks.append(
                    ImportedNetwork(
                        name=name,
                        vlan_id=vlan_id,
                        ip_subnet=gw_subnet,
                        purpose="vlan-only" if config.opnsense and config.opnsense.enabled else "corporate",
                        dhcp_enabled=bool(dhcp_cfg.get("enable", False)),
                        dhcp_start=str(dhcp_cfg.get("ipaddrStart") or ""),
                        dhcp_stop=str(dhcp_cfg.get("ipaddrEnd") or ""),
                    )
                )
        except Exception as exc:
            logger.debug("Omada lan-networks endpoint unavailable: %s", exc)

        wlans: list[ImportedWlan] = []
        seen_ssids: set[str] = set()
        try:
            ssids_raw = await omada._fetch_paginated(f"{prefix}/wireless-network/ssids", page_size=100)
            for w in ssids_raw:
                ssid = str(w.get("name") or w.get("ssid") or "").strip()
                if not ssid or ssid.lower() in seen_ssids:
                    continue
                seen_ssids.add(ssid.lower())
                sec_code = _parse_int(w.get("security"), 3)
                wlans.append(
                    ImportedWlan(
                        ssid=ssid,
                        security="open" if sec_code == 0 else "wpapsk",
                        passphrase=str(w.get("pskSetting", {}).get("securityKey") or "")
                        if isinstance(w.get("pskSetting"), dict)
                        else "",
                        vlan_id=_parse_int(w.get("vlanId") or w.get("vlan")) or None,
                        is_guest=bool(w.get("guestNetEnable", False)),
                        enabled=bool(w.get("enable", True)),
                    )
                )
        except Exception as exc:
            logger.debug("Omada wireless-network/ssids endpoint unavailable, falling back to VAPs: %s", exc)

        # Fallback: include SSIDs discovered on AP VAP tables
        for snap in snaps:
            for vap in snap.vaps:
                if vap.essid and vap.essid.lower() not in seen_ssids:
                    seen_ssids.add(vap.essid.lower())
                    wlans.append(
                        ImportedWlan(
                            ssid=vap.essid,
                            security="wpapsk",
                            is_guest=vap.is_guest,
                            enabled=vap.up,
                        )
                    )

        # Known clients from Omada
        clients: list[ImportedClient] = []
        seen_macs: set[str] = set()
        for snap in snaps:
            for vap in snap.vaps:
                for sta in vap.stations:
                    if sta.ip and sta.mac not in seen_macs:
                        seen_macs.add(sta.mac)
                        clients.append(
                            ImportedClient(mac=sta.mac, hostname=sta.hostname or sta.mac, fixed_ip=sta.ip)
                        )
            for port in snap.ports:
                for entry in port.mac_table:
                    c_mac = str(entry.get("mac") or "")
                    c_ip = str(entry.get("ip") or "")
                    if c_mac and c_ip and c_mac not in seen_macs:
                        seen_macs.add(c_mac)
                        clients.append(
                            ImportedClient(
                                mac=c_mac,
                                hostname=str(entry.get("hostname") or c_mac),
                                fixed_ip=c_ip,
                            )
                        )

        devices = [ImportedDeviceAlias(mac=s.mac, name=s.name) for s in snaps]

        return ImportBundle(
            source="omada",
            source_label=f"TP-Link Omada ({config.omada.name})",
            networks=networks,
            wlans=wlans,
            clients=clients,
            devices=devices,
        )
    finally:
        if owns:
            await omada.close()


async def extract_mikrotik_config(
    config: BridgeConfig, device_index: int = 0, adapter: MikrotikAdapter | None = None
) -> ImportBundle:
    if not config.mikrotik or device_index < 0 or device_index >= len(config.mikrotik):
        raise ValueError(f"MikroTik Gerät Index {device_index} nicht gefunden")

    mt_cfg = config.mikrotik[device_index]
    owns = adapter is None
    mt = adapter or MikrotikAdapter(mt_cfg)
    try:
        snaps = await mt.poll_all()
        vlans_raw = await mt._try_get("/rest/interface/vlan") or []
        ip_addrs_raw = await mt._try_get("/rest/ip/address") or []
        dhcp_leases_raw = await mt._try_get("/rest/ip/dhcp-server/lease") or []
        wifi_raw = await mt._try_get("/rest/interface/wifi")
        if wifi_raw is None:
            wifi_raw = await mt._try_get("/rest/interface/wireless") or []

        ip_by_iface: dict[str, str] = {}
        for item in (ip_addrs_raw if isinstance(ip_addrs_raw, list) else []):
            if isinstance(item, dict) and not _parse_bool(item.get("disabled")):
                iface = str(item.get("interface") or "")
                cidr = str(item.get("address") or "")
                if iface and "/" in cidr:
                    ip_by_iface[iface] = cidr

        networks: list[ImportedNetwork] = []
        seen_names: set[str] = set()
        for v in (vlans_raw if isinstance(vlans_raw, list) else []):
            if not isinstance(v, dict) or _parse_bool(v.get("disabled")):
                continue
            name = str(v.get("name") or "").strip()
            vid = _parse_int(v.get("vlan-id"))
            if name and vid > 0 and name.lower() not in seen_names:
                seen_names.add(name.lower())
                networks.append(
                    ImportedNetwork(
                        name=name,
                        vlan_id=vid,
                        ip_subnet=ip_by_iface.get(name, ""),
                        purpose="vlan-only",
                    )
                )

        # Also include bridge/LAN subnets not already covered by VLANs
        for iface, cidr in ip_by_iface.items():
            if iface.lower() in seen_names or "wan" in iface.lower():
                continue
            seen_names.add(iface.lower())
            networks.append(
                ImportedNetwork(
                    name=iface,
                    vlan_id=None,
                    ip_subnet=cidr,
                    purpose="vlan-only",
                )
            )

        wlans: list[ImportedWlan] = []
        seen_ssids: set[str] = set()
        for w in (wifi_raw if isinstance(wifi_raw, list) else []):
            if not isinstance(w, dict) or _parse_bool(w.get("disabled")):
                continue
            ssid = str(w.get("configuration.ssid") or w.get("ssid") or "").strip()
            if not ssid or ssid.lower() in seen_ssids:
                continue
            seen_ssids.add(ssid.lower())
            passphrase = str(w.get("security.passphrase") or "").strip()
            wlans.append(
                ImportedWlan(
                    ssid=ssid,
                    security="wpapsk" if passphrase or w.get("security.authentication-types") else "open",
                    passphrase=passphrase,
                    vlan_id=_parse_int(w.get("datapath.vlan-id") or w.get("vlan-id")) or None,
                    enabled=not _parse_bool(w.get("disabled")),
                )
            )

        # Static DHCP leases (dynamic == false)
        clients: list[ImportedClient] = []
        seen_macs: set[str] = set()
        for lease in (dhcp_leases_raw if isinstance(dhcp_leases_raw, list) else []):
            if not isinstance(lease, dict) or _parse_bool(lease.get("disabled")):
                continue
            if _parse_bool(lease.get("dynamic", False)):
                continue
            raw_mac = lease.get("mac-address")
            ip_val = str(lease.get("address") or "").strip()
            if not raw_mac or not ip_val:
                continue
            try:
                norm_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue
            if norm_mac in seen_macs:
                continue
            seen_macs.add(norm_mac)
            clients.append(
                ImportedClient(
                    mac=norm_mac,
                    hostname=str(lease.get("host-name") or lease.get("comment") or norm_mac),
                    fixed_ip=ip_val,
                )
            )

        devices = [ImportedDeviceAlias(mac=s.mac, name=s.name) for s in snaps]

        return ImportBundle(
            source=f"mikrotik:{device_index}",
            source_label=f"MikroTik ({mt_cfg.name})",
            networks=networks,
            wlans=wlans,
            clients=clients,
            devices=devices,
        )
    finally:
        if owns:
            await mt.close()


# ----------------------------------------------------------------------
# Diff against live UniFi Controller + Real Import Execution
# ----------------------------------------------------------------------
async def annotate_diff_with_unifi(
    bundle: ImportBundle,
    config: BridgeConfig,
    unifi_api: UnifiControllerApiClient | None = None,
) -> ImportBundle:
    """Query live UniFi Controller to mark items as create / exists / update."""
    owns = unifi_api is None
    api = unifi_api or UnifiControllerApiClient(config.unifi)
    try:
        existing_nets = await api.list_networks()
        existing_wlans = await api.list_wlans()
        existing_users = await api.list_users()
        existing_devs = await api.list_devices()
        bundle.unifi_connected = True
    except Exception as exc:
        bundle.unifi_connected = False
        bundle.unifi_warning = str(exc)
        return bundle
    finally:
        if owns:
            await api.close()

    net_by_vlan = {
        _parse_int(n.get("vlan")): n for n in existing_nets if _parse_int(n.get("vlan")) > 0
    }
    net_by_name = {str(n.get("name") or "").lower(): n for n in existing_nets}
    for net in bundle.networks:
        match = (net_by_vlan.get(net.vlan_id) if net.vlan_id else None) or net_by_name.get(net.name.lower())
        if match:
            net.unifi_status = "exists"
            net.existing_unifi_id = str(match.get("_id") or "")
        else:
            net.unifi_status = "create"

    wlan_by_ssid = {str(w.get("name") or "").lower(): w for w in existing_wlans}
    for wlan in bundle.wlans:
        match = wlan_by_ssid.get(wlan.ssid.lower())
        if match:
            wlan.unifi_status = "exists"
            wlan.existing_unifi_id = str(match.get("_id") or "")
        else:
            wlan.unifi_status = "create"

    user_by_mac = {str(u.get("mac") or "").lower(): u for u in existing_users if u.get("mac")}
    for cli in bundle.clients:
        match = user_by_mac.get(cli.mac.lower())
        if match:
            cli.unifi_status = "exists"
            cli.existing_unifi_id = str(match.get("_id") or "")
        else:
            cli.unifi_status = "create"

    dev_by_mac = {str(d.get("mac") or "").lower(): d for d in existing_devs if d.get("mac")}
    for dev in bundle.devices:
        match = dev_by_mac.get(dev.mac.lower())
        if not match:
            dev.unifi_status = "not_adopted"
        elif str(match.get("name") or "") == dev.name:
            dev.unifi_status = "exists"
            dev.existing_unifi_id = str(match.get("_id") or "")
        else:
            dev.unifi_status = "update"
            dev.existing_unifi_id = str(match.get("_id") or "")

    return bundle


async def extract_pfsense_config(
    config: BridgeConfig,
    *,
    http_client: Any = None,
) -> ImportBundle:
    """Extract live VLANs, static DHCP mappings, and gateway identity from pfSense REST API v2."""
    if config.pfsense is None:
        raise ValueError("pfSense ist nicht konfiguriert")
    adapter = PfsenseAdapter(config.pfsense, http_client=http_client)
    try:
        vlans_raw = await adapter._try_get_data("/api/v2/interfaces/vlans") or []
        static_raw = await adapter._try_get_data("/api/v2/services/dhcp_server/static_mappings") or []
        snaps = await adapter.poll_all()
    finally:
        await adapter.close()

    networks: list[ImportedNetwork] = []
    for row in (vlans_raw if isinstance(vlans_raw, list) else []):
        if not isinstance(row, dict):
            continue
        vid = _parse_int(row.get("tag"))
        if vid > 0:
            networks.append(
                ImportedNetwork(
                    name=str(row.get("descr") or f"VLAN {vid}"),
                    vlan_id=vid,
                    purpose="vlan-only",
                )
            )

    clients: list[ImportedClient] = []
    for row in (static_raw if isinstance(static_raw, list) else []):
        if not isinstance(row, dict) or not row.get("mac"):
            continue
        try:
            c_mac = normalize_mac(str(row["mac"]))
        except ValueError:
            continue
        clients.append(
            ImportedClient(
                mac=c_mac,
                hostname=str(row.get("hostname") or row.get("descr") or c_mac),
                fixed_ip=str(row.get("ipaddr") or ""),
            )
        )

    devices = [ImportedDeviceAlias(mac=s.mac, name=s.name) for s in snaps]
    return ImportBundle(
        source="pfsense",
        source_label=config.pfsense.name,
        networks=networks,
        clients=clients,
        devices=devices,
    )


async def preview_import(
    config: BridgeConfig,
    source: str,
    *,
    unifi_api: UnifiControllerApiClient | None = None,
) -> ImportBundle:
    """Extract live configuration from selected source and diff against UniFi Controller."""
    if source == "opnsense":
        bundle = await extract_opnsense_config(config)
    elif source == "pfsense":
        bundle = await extract_pfsense_config(config)
    elif source == "omada":
        bundle = await extract_omada_config(config)
    elif source.startswith("mikrotik:"):
        idx = int(source.split(":", 1)[1])
        bundle = await extract_mikrotik_config(config, device_index=idx)
    else:
        raise ValueError(f"Unbekannte Import-Quelle: {source!r}")

    return await annotate_diff_with_unifi(bundle, config, unifi_api=unifi_api)


async def apply_import(
    config: BridgeConfig,
    bundle: ImportBundle,
    *,
    database: Database | None = None,
    unifi_api: UnifiControllerApiClient | None = None,
) -> dict[str, Any]:
    """Import selected networks, WLANs, static clients, and device aliases into UniFi Controller."""
    owns = unifi_api is None
    api = unifi_api or UnifiControllerApiClient(config.unifi)
    results: dict[str, list[dict[str, Any]]] = {
        "networks": [],
        "wlans": [],
        "clients": [],
        "devices": [],
    }
    created_count = 0
    error_count = 0

    try:
        # Fetch existing UniFi devices & networks once for rename resolution and WAN failover priority
        existing_devs = await api.list_devices()
        dev_by_mac = {str(d.get("mac") or "").lower(): d for d in existing_devs if d.get("mac")}
        existing_nets = await api.list_networks()
        used_wan_priorities: set[int] = {
            int(n["wan_failover_priority"])
            for n in existing_nets
            if n.get("purpose") == "wan" and n.get("wan_failover_priority") is not None
        }

        for net in bundle.networks:
            try:
                if net.purpose in ("wan", "wan2"):
                    is_w2 = net.purpose == "wan2"
                    wan_mode = (config.opnsense.wan_mode if config.opnsense else "failover")
                    desired_prio = 2 if is_w2 else 1
                    while desired_prio in used_wan_priorities:
                        desired_prio += 1
                    used_wan_priorities.add(desired_prio)
                    payload = {
                        "name": net.name,
                        "purpose": "wan",
                        "wan_networkgroup": net.wan_networkgroup or ("WAN2" if is_w2 else "WAN"),
                        "wan_type": net.wan_type or "dhcp",
                        "wan_type_v6": "disabled",
                        "wan_dns_preference": "auto",
                        "wan_load_balance_type": "weighted" if wan_mode == "load_balance" else "failover-only",
                        "wan_load_balance_weight": 50,
                        "wan_failover_priority": desired_prio,
                        "report_wan_event": True,
                        "wan_provider_capabilities": {
                            "download_kilobits_per_second": 1000000,
                            "upload_kilobits_per_second": 1000000,
                        },
                        "enabled": True,
                    }
                    if net.wan_type == "static" and net.wan_ip:
                        payload["wan_ip"] = net.wan_ip
                        payload["wan_netmask"] = net.wan_netmask or "255.255.255.0"
                        if net.wan_gateway:
                            payload["wan_gateway"] = net.wan_gateway
                    await api.create_network(payload)
                    created_count += 1
                    results["networks"].append({"name": net.name, "status": "imported"})
                    continue

                payload = {
                    "name": net.name,
                    "purpose": net.purpose,
                    "enabled": True,
                }
                if net.vlan_id:
                    payload["vlan_enabled"] = True
                    payload["vlan"] = net.vlan_id
                if net.ip_subnet and net.purpose == "corporate":
                    payload["ip_subnet"] = net.ip_subnet
                    payload["dhcpd_enabled"] = net.dhcp_enabled
                    if net.dhcp_start:
                        payload["dhcpd_start"] = net.dhcp_start
                    if net.dhcp_stop:
                        payload["dhcpd_stop"] = net.dhcp_stop
                await api.create_network(payload)
                created_count += 1
                results["networks"].append({"name": net.name, "status": "imported"})
            except Exception as exc:
                error_count += 1
                results["networks"].append({"name": net.name, "status": "error", "error": str(exc)})

        for wlan in bundle.wlans:
            try:
                payload = {
                    "name": wlan.ssid,
                    "security": wlan.security,
                    "enabled": wlan.enabled,
                    "is_guest": wlan.is_guest,
                }
                if wlan.security != "open":
                    if len(wlan.passphrase) < 8:
                        raise ValueError("Passphrase (min. 8 Zeichen) für WPA-SSID erforderlich")
                    payload["wpa_mode"] = "wpa2"
                    payload["wpa_enc"] = "ccmp"
                    payload["x_passphrase"] = wlan.passphrase
                if wlan.vlan_id:
                    payload["vlan_enabled"] = True
                    payload["vlan"] = str(wlan.vlan_id)
                await api.create_wlan(payload)
                created_count += 1
                results["wlans"].append({"ssid": wlan.ssid, "status": "imported"})
            except Exception as exc:
                error_count += 1
                results["wlans"].append({"ssid": wlan.ssid, "status": "error", "error": str(exc)})

        for cli in bundle.clients:
            try:
                payload = {
                    "mac": normalize_mac(cli.mac),
                    "name": cli.hostname or cli.mac,
                    "use_fixedip": bool(cli.fixed_ip),
                }
                if cli.fixed_ip:
                    payload["fixed_ip"] = cli.fixed_ip
                await api.create_or_update_user(payload, user_id=cli.existing_unifi_id)
                created_count += 1
                results["clients"].append({"mac": cli.mac, "status": "imported"})
            except Exception as exc:
                error_count += 1
                results["clients"].append({"mac": cli.mac, "status": "error", "error": str(exc)})

        for dev in bundle.devices:
            try:
                target = dev_by_mac.get(dev.mac.lower())
                if not target or not target.get("_id"):
                    results["devices"].append(
                        {"mac": dev.mac, "status": "skipped", "error": "Gerät noch nicht in UniFi adoptiert"}
                    )
                    continue
                extra: dict[str, Any] = {}
                if str(target.get("model") or "").upper() == "UXGPRO":
                    has_wan2 = any(
                        str(n.get("wan_networkgroup") or "").upper() == "WAN2"
                        for n in existing_nets
                        if n.get("purpose") == "wan"
                    ) or any(n.purpose == "wan2" for n in bundle.networks)
                    extra["ethernet_overrides"] = [
                        {"ifname": "eth0", "networkgroup": "LAN"},
                        {"ifname": "eth1", "networkgroup": "LAN2"},
                        {"ifname": "eth2", "networkgroup": "WAN"},
                        {"ifname": "eth3", "networkgroup": "WAN2" if has_wan2 else "LAN2"},
                    ]
                elif target.get("ethernet_overrides"):
                    extra["ethernet_overrides"] = target["ethernet_overrides"]
                await api.rename_device(str(target["_id"]), dev.name, extra_fields=extra or None)
                created_count += 1
                results["devices"].append({"mac": dev.mac, "name": dev.name, "status": "imported"})
            except Exception as exc:
                error_count += 1
                results["devices"].append({"mac": dev.mac, "status": "error", "error": str(exc)})
    finally:
        if owns:
            await api.close()

    if database is not None:
        await database.log_event(
            "config_import",
            f"Import aus {bundle.source_label}: {created_count} importiert, {error_count} Fehler",
            level="WARNING" if error_count else "INFO",
            vendor=bundle.source.split(":")[0],
        )

    return {
        "imported": created_count,
        "errors": error_count,
        "results": results,
    }
