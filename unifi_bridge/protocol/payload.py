"""Builds authentic UniFi Inform JSON payloads from normalized DeviceSnapshots."""

from __future__ import annotations

import time
from typing import Any

from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot
from unifi_bridge.protocol.state import DeviceAdoptState

# Map human-friendly UniFi marketing SKUs (with hyphens) to the exact internal
# Inform model codes accepted by UniFi Network 9/10/11 `/inform` (sending a
# marketing SKU like "U7-Pro" or "U6-Lite" causes HTTP 404 on `/inform`).
UNIFI_INFORM_MODEL_MAP: dict[str, str] = {
    "U7-Pro": "U7PRO",
    "U7-Pro-Max": "U7PM",
    "U7-Pro-Wall": "U7PW",
    "U7-Pro-XG": "UAPA6A9",
    "U6-Pro": "UAP6MP",
    "U6-Lite": "UAL6",
    "U6-LR": "U6LR",
    "U6-Mesh": "U6M",
    "U6-IW": "U6IW",
    "U6-Enterprise": "U6ENT",
    "UAP-AC-PRO": "U7PG2",
    "UAP-AC-LITE": "U7LT",
    "USW-Pro-24-PoE": "US24P250",
    "USW-Pro-48-PoE": "US48P500",
    "USW-Aggregation": "USL8A",
    "USW-Pro-Aggregation": "USAGGPRO",
}

# Current UniFi Controller target firmware versions per emulated model so bridged
# devices report as "Up to Date" (overridden live whenever stat/device reports
# `upgrade_to_firmware` from the actual UniFi Controller).
UNIFI_MODEL_TARGET_VERSIONS: dict[str, str] = {
    "UXGPRO": "1.13.8",
    "UGW3": "4.4.57",
    "UGW4": "4.4.57",
    "US8P60": "7.0.50",
    "US8P150": "7.0.50",
    "US16P150": "7.0.50",
    "US24P250": "7.0.50",
    "US48P500": "7.0.50",
    "USL8LP": "7.0.50",
    "USL16LP": "7.0.50",
    "USL24P": "7.0.50",
    "USL48P": "7.0.50",
    "US6XG150": "7.0.50",
    "USAGGPRO": "7.0.50",
    "USL8A": "7.0.50",
    "USW-Pro-24-PoE": "7.0.50",
    "USW-Pro-48-PoE": "7.0.50",
    "USW-Aggregation": "7.0.50",
    "USW-Pro-Aggregation": "7.0.50",
    "UAL6": "6.6.77",
    "U6LR": "6.6.77",
    "UAP6MP": "6.6.77",
    "U6PRO": "6.6.77",
    "U6M": "6.6.77",
    "U6IW": "6.6.77",
    "U6ENT": "6.6.77",
    "U7PG2": "6.6.77",
    "U7LT": "6.6.77",
    "U7PRO": "7.0.66",
    "U7PM": "7.0.66",
    "U7PW": "7.0.66",
    "UAPA6A9": "8.9.6",
    "U6-Lite": "6.6.77",
    "U6-LR": "6.6.77",
    "U6-Pro": "6.6.77",
    "U6-Mesh": "6.6.77",
    "U6-IW": "6.6.77",
    "U6-Enterprise": "6.6.77",
    "U7-Pro": "7.0.66",
    "U7-Pro-Max": "7.0.66",
    "U7-Pro-Wall": "7.0.66",
    "U7-Pro-XG": "8.9.6",
}


def resolve_inform_model(model: str) -> str:
    """Translate marketing SKU (e.g. 'U7-Pro') to UniFi's internal Inform model code ('U7PRO')."""
    return UNIFI_INFORM_MODEL_MAP.get(model, model)


def build_inform_payload(
    snapshot: DeviceSnapshot,
    state: DeviceAdoptState,
    inform_url: str,
    *,
    allow_unifi_updates: bool = False,
    align_unifi_firmware_version: bool = False,
    learned_model_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a UniFi Controller compatible Inform JSON payload."""
    now = int(time.time())
    is_default = not state.adopted

    inform_model = resolve_inform_model(snapshot.unifi_model)
    upd = snapshot.update_status
    reported_version = snapshot.firmware_version
    if align_unifi_firmware_version:
        learned = (learned_model_versions or {}).get(inform_model) or (learned_model_versions or {}).get(snapshot.unifi_model)
        ref = UNIFI_MODEL_TARGET_VERSIONS.get(inform_model) or UNIFI_MODEL_TARGET_VERSIONS.get(snapshot.unifi_model)
        if learned:
            reported_version = learned
        elif ref:
            reported_version = ref
    device_state = 2 if state.adopted else 0
    if upd is not None:
        if upd.upgrading:
            device_state = 4  # UniFi 'Updating...'
        elif upd.available and allow_unifi_updates:
            # Signal UniFi Controller to display the blue 'Update' button
            reported_version = "1.0.0.0"

    payload: dict[str, Any] = {
        "mac": snapshot.mac,
        "ip": snapshot.ip,
        "netmask": snapshot.netmask,
        "model": inform_model,
        "model_display": snapshot.name,
        "hostname": snapshot.name,
        "version": reported_version,
        "serial": snapshot.serial or snapshot.mac.replace(":", "").upper(),
        "cfgversion": state.cfgversion,
        "default": is_default,
        "state": device_state,
        "uptime": max(1, int(snapshot.uptime_seconds)),
        "time": now,
        "bootid": state.bootid,
        "inform_url": state.inform_url or inform_url,
        "inform_ip": snapshot.ip,
        "isolated": False,
        "locating": snapshot.locating,
        "selfrun_beacon": True,
        "sys_stats": {
            "loadavg_1": f"{snapshot.sys_stats.loadavg_1:.2f}",
            "loadavg_5": f"{snapshot.sys_stats.loadavg_5:.2f}",
            "loadavg_15": f"{snapshot.sys_stats.loadavg_15:.2f}",
            "mem_total": snapshot.sys_stats.mem_total_bytes,
            "mem_used": snapshot.sys_stats.mem_used_bytes,
        },
        "system-stats": {
            "cpu": f"{snapshot.sys_stats.cpu_pct:.1f}",
            "mem": f"{snapshot.sys_stats.mem_pct:.1f}",
            "uptime": str(max(1, int(snapshot.uptime_seconds))),
        },
    }

    if snapshot.sys_stats.temperature_c is not None:
        payload["general_temperature"] = int(round(snapshot.sys_stats.temperature_c))
        payload["has_temperature"] = True
    if snapshot.sys_stats.temperatures:
        payload["temps"] = snapshot.sys_stats.temperatures
    if snapshot.sys_stats.fan_level is not None:
        payload["has_fan"] = True
        payload["fan_level"] = max(0, min(100, int(snapshot.sys_stats.fan_level)))
    if snapshot.sys_stats.power_consumption_w is not None:
        payload["total_used_power"] = round(snapshot.sys_stats.power_consumption_w, 2)

    if snapshot.interfaces:
        payload["if_table"] = [
            {
                "name": iface.name,
                "mac": iface.mac,
                "ip": iface.ip,
                "netmask": iface.netmask or "255.255.255.0",
                "up": iface.up,
                "speed": iface.speed_mbps,
                "full_duplex": iface.full_duplex,
                "num_port": 1,
                "rx_bytes": iface.rx_bytes,
                "tx_bytes": iface.tx_bytes,
                "rx_bytes-r": int(round(iface.rx_bytes_r)),
                "tx_bytes-r": int(round(iface.tx_bytes_r)),
                "rx_packets": iface.rx_packets,
                "tx_packets": iface.tx_packets,
                "rx_packets-r": int(round(iface.rx_packets_r)),
                "tx_packets-r": int(round(iface.tx_packets_r)),
                "rx_errors": iface.rx_errors,
                "tx_errors": iface.tx_errors,
                "rx_dropped": iface.rx_dropped,
                "tx_dropped": iface.tx_dropped,
                **({"ipv6": iface.ipv6_addresses} if iface.ipv6_addresses else {}),
            }
            for iface in snapshot.interfaces
        ]
    else:
        payload["if_table"] = [
            {
                "name": "eth0",
                "mac": snapshot.mac,
                "ip": snapshot.ip,
                "netmask": snapshot.netmask,
                "up": True,
                "speed": 1000,
                "full_duplex": True,
                "num_port": 1,
            }
        ]

    if snapshot.role == DeviceRole.GATEWAY:
        _attach_gateway_fields(payload, snapshot)
    elif snapshot.role == DeviceRole.SWITCH:
        _attach_switch_fields(payload, snapshot)
    elif snapshot.role == DeviceRole.AP:
        _attach_ap_fields(payload, snapshot)

    if snapshot.lldp_neighbors:
        payload["lldp_table"] = [
            {
                "chassis_id": nb.chassis_id,
                "is_wired": nb.is_wired,
                "local_port_idx": nb.local_port_idx,
                "local_port_name": nb.local_port_name,
                "port_id": nb.port_id,
                "port_desc": nb.port_desc or nb.system_name,
                "system_name": nb.system_name,
            }
            for nb in snapshot.lldp_neighbors
        ]

    if snapshot.role != DeviceRole.GATEWAY and snapshot.uplink is not None:
        up = snapshot.uplink
        uplink_block: dict[str, Any] = {
            "type": up.type,
            "up": up.up,
            "speed": up.speed_mbps,
            "max_speed": up.speed_mbps,
            "full_duplex": up.full_duplex,
            "uplink_mac": up.uplink_mac,
        }
        if up.uplink_remote_port is not None:
            uplink_block["uplink_remote_port"] = up.uplink_remote_port
        if up.local_port_idx is not None:
            uplink_block["port_idx"] = up.local_port_idx
        payload["uplink"] = uplink_block

    return payload


def _build_wan_block(
    iface: Any,
    health: Any,
    uptime_seconds: int,
    fallback_gw_ip: str = "",
    *,
    ifname_override: str | None = None,
    port_idx: int | None = None,
    is_uplink: bool = True,
    wan_status: str = "active",
    media: str = "GE",
    max_speed: int | None = None,
    comment: str = "WAN",
) -> tuple[dict[str, Any], dict[str, Any]]:
    latency_ms = max(1, int(round(health.latency_ms))) if health and health.latency_ms else 1
    availability = max(0.0, 100.0 - health.loss_pct) if health else (100.0 if iface.up else 0.0)
    gw_ip = (health.gateway_ip if health and health.gateway_ip else fallback_gw_ip) or ""
    ifname = ifname_override or iface.name
    rx_bps = int(round(iface.rx_bytes_r))
    tx_bps = int(round(iface.tx_bytes_r))
    rx_bits_r = rx_bps * 8
    tx_bits_r = tx_bps * 8
    eff_uptime = max(1, int(uptime_seconds))
    time_period = min(86400, eff_uptime)
    avail_uptime = int(round(time_period * (availability / 100.0)))
    dns_list = [gw_ip] if gw_ip else ["1.1.1.1", "8.8.8.8"]
    nameservers = [{"address": d, "in_use": True, "type": "static"} for d in dns_list]
    gw_present = ["ipv4", "ipv6"] if iface.ipv6_addresses else ["ipv4"]

    wan_block: dict[str, Any] = {
        "name": ifname,
        "ifname": ifname,
        "uplink_ifname": ifname,
        "comment": comment,
        "mac": iface.mac,
        "ip": iface.ip,
        "netmask": iface.netmask or "255.255.255.0",
        "gateway": gw_ip,
        "gateways": [gw_ip] if gw_ip else [],
        "gateway_present": gw_present,
        "dns": dns_list,
        "dns_in_use": dns_list,
        "nameservers": nameservers,
        "up": iface.up,
        "enable": True,
        "status": wan_status,
        "is_uplink": bool(is_uplink and iface.up),
        "availability": int(round(availability)),
        "media": media,
        "speed": iface.speed_mbps,
        "max_speed": max_speed or iface.speed_mbps,
        "full_duplex": iface.full_duplex,
        "num_port": 1,
        "rx_bytes": iface.rx_bytes,
        "tx_bytes": iface.tx_bytes,
        "rx_bytes-r": rx_bps,
        "tx_bytes-r": tx_bps,
        "bytes-r": rx_bps + tx_bps,
        "rx_rate": rx_bits_r,
        "tx_rate": tx_bits_r,
        "rx_packets": iface.rx_packets,
        "tx_packets": iface.tx_packets,
        "rx_packets-r": int(round(iface.rx_packets_r)),
        "tx_packets-r": int(round(iface.tx_packets_r)),
        "rx_errors": iface.rx_errors,
        "tx_errors": iface.tx_errors,
        "rx_dropped": iface.rx_dropped,
        "tx_dropped": iface.tx_dropped,
        "latency": latency_ms,
        "drops": 0,
        "uptime": eff_uptime,
        "type": "ethernet",
        "speedtest_status": "Idle",
        "speedtest_lastrun": 0,
        "speedtest_ping": 0,
        "xput_down": 0.0,
        "xput_up": 0.0,
        **({"port_idx": port_idx, "physical_ports": [port_idx]} if port_idx is not None else {}),
        **({"ipv6": iface.ipv6_addresses} if iface.ipv6_addresses else {}),
    }
    health_label = "good" if availability >= 95.0 else ("degraded" if availability > 0 else "bad")
    target_host = gw_ip or iface.ip or "1.1.1.1"
    uptime_stat = {
        "availability": round(availability, 2),
        "latency_average": latency_ms,
        "time_period": time_period,
        "uptime": avail_uptime,
        "alerting_monitors": [
            {
                "availability": round(availability, 2),
                "health": health_label,
                "id": f"{ifname}-0",
                "latency_average": latency_ms,
                "target": target_host,
                "type": "icmp",
            }
        ],
        "monitors": [
            {
                "availability": round(availability, 2),
                "id": f"{ifname}-1",
                "latency_average": latency_ms,
                "target": target_host,
                "type": "icmp",
            }
        ],
    }
    return wan_block, uptime_stat


def _attach_gateway_fields(payload: dict[str, Any], snapshot: DeviceSnapshot) -> None:
    payload["type"] = "ugw"
    payload["has_eth1"] = len(snapshot.interfaces) > 1
    is_uxg = snapshot.unifi_model.upper() == "UXGPRO"

    wan_iface = next((i for i in snapshot.interfaces if i.is_wan), None)
    if wan_iface is None and snapshot.interfaces:
        wan_iface = snapshot.interfaces[0]
    wan2_iface = next((i for i in snapshot.interfaces if i.is_wan2), None)

    # Exact UXG Pro layout verified against live UniFi Network 11.2 (ethernet_overrides):
    #   Port 1 (eth0) = LAN1 (GE), Port 2 (eth1) = LAN2 (SFP+),
    #   Port 3 (eth2) = WAN1 (GE, 🌐), Port 4 (eth3) = WAN2 (SFP+, 🌐)
    wan1_ifname = "eth2" if is_uxg else (wan_iface.name if wan_iface else "eth0")
    wan2_ifname = "eth3" if is_uxg else (wan2_iface.name if wan2_iface else "eth2")

    wan1_down = wan_iface is None or (not wan_iface.up) or bool(
        snapshot.gateway_health and snapshot.gateway_health.loss_pct >= 99.0
    )
    wan2_down = wan2_iface is None or (not wan2_iface.up) or bool(
        snapshot.gateway_health_wan2 and snapshot.gateway_health_wan2.loss_pct >= 99.0
    )

    uptime_stats: dict[str, Any] = {}
    last_wan_ifaces: dict[str, Any] = {}
    last_wan_status: dict[str, str] = {}
    wan_meta_by_ifname: dict[str, dict[str, Any]] = {}

    if wan_iface is not None:
        wan_block, wan_stat = _build_wan_block(
            wan_iface,
            snapshot.gateway_health,
            snapshot.uptime_seconds,
            snapshot.gateway_ip,
            ifname_override=wan1_ifname,
            port_idx=3 if is_uxg else 1,
            is_uplink=not wan1_down,
            wan_status="failed" if wan1_down else "active",
            media="GE",
            max_speed=1000,
            comment="WAN",
        )
        payload["wan1"] = wan_block
        # UniFi v7/v8/v9/v11 Dashboard & stat/health `www` use `uplink` with `type: "wire"` & `name: "eth2"`
        uplink_primary = dict(wan_block)
        uplink_primary["type"] = "wire"
        payload["uplink"] = uplink_primary
        payload["last_wan_ip"] = wan_iface.ip
        uptime_stats["WAN"] = wan_stat
        last_wan_ifaces["WAN"] = {"ip": wan_iface.ip, "alive": not wan1_down, "ip_stale": False}
        last_wan_status["WAN"] = "offline" if wan1_down else "online"
        wan_meta_by_ifname[wan1_ifname] = wan_block

    if wan2_iface is not None:
        wan2_status = "failed" if wan2_down else ("active" if wan1_down else "failover")
        wan2_block, wan2_stat = _build_wan_block(
            wan2_iface,
            snapshot.gateway_health_wan2,
            snapshot.uptime_seconds,
            ifname_override=wan2_ifname,
            port_idx=4 if is_uxg else 2,
            is_uplink=wan1_down and (not wan2_down),
            wan_status=wan2_status,
            media="SFP+",
            max_speed=10000,
            comment="WAN2",
        )
        payload["wan2"] = wan2_block
        uptime_stats["WAN2"] = wan2_stat
        last_wan_ifaces["WAN2"] = {"ip": wan2_iface.ip, "alive": not wan2_down, "ip_stale": False}
        last_wan_status["WAN2"] = "offline" if wan2_down else "online"
        wan_meta_by_ifname[wan2_ifname] = wan2_block
        # Active Dual-WAN failover: switch primary uplink to WAN2 when WAN1 is down or 100% packet loss
        if wan1_down and not wan2_down:
            uplink_failover = dict(wan2_block)
            uplink_failover["type"] = "wire"
            payload["uplink"] = uplink_failover
            payload["last_wan_ip"] = wan2_iface.ip

    # Report gateway internet reachability (mirrors native UniFi devices' `internet: true` flag)
    payload["internet"] = bool((not wan1_down) or (not wan2_down))
    if not wan1_down:
        payload["active_uplink"] = "WAN"
    elif not wan2_down:
        payload["active_uplink"] = "WAN2"

    if uptime_stats:
        payload["uptime_stats"] = uptime_stats
    if last_wan_ifaces:
        payload["last_wan_interfaces"] = last_wan_ifaces
        payload["last_wan_status"] = last_wan_status

    if snapshot.wan_geo_info:
        geo_map: dict[str, dict[str, Any]] = {}
        for geo_key, g in snapshot.wan_geo_info.items():
            entry: dict[str, Any] = {
                "address": g.address,
                "isp_name": g.isp_name,
                "isp_organization": g.isp_organization or g.isp_name,
            }
            if g.asn is not None:
                entry["asn"] = g.asn
            if g.city:
                entry["city"] = g.city
            if g.region:
                entry["region"] = g.region
            if g.country_code:
                entry["country_code"] = g.country_code
            if g.country_name:
                entry["country_name"] = g.country_name
            if g.latitude is not None:
                entry["latitude"] = g.latitude
            if g.longitude is not None:
                entry["longitude"] = g.longitude
            if g.timezone:
                entry["timezone"] = g.timezone
            geo_map[geo_key] = entry
        payload["geo_info"] = geo_map
        payload["active_geo_info"] = geo_map
        if "WAN" in geo_map and isinstance(payload.get("wan1"), dict):
            payload["wan1"]["isp_name"] = geo_map["WAN"]["isp_name"]
            payload["wan1"]["isp_organization"] = geo_map["WAN"]["isp_organization"]
        if "WAN2" in geo_map and isinstance(payload.get("wan2"), dict):
            payload["wan2"]["isp_name"] = geo_map["WAN2"]["isp_name"]
            payload["wan2"]["isp_organization"] = geo_map["WAN2"]["isp_organization"]

    if is_uxg:
        lan_ifaces = [i for i in snapshot.interfaces if not i.is_wan and not i.is_wan2]
        gw_ports: list[dict[str, Any]] = []
        port_defs = [
            (1, "eth0", "eth0", "GE", False, lan_ifaces[0] if len(lan_ifaces) > 0 else None),
            (2, "eth1", "eth1", "SFP+", False, lan_ifaces[1] if len(lan_ifaces) > 1 else None),
            (3, "eth2", "eth2", "GE", True, wan_iface),
            (4, "eth3", "eth3", "SFP+", True, wan2_iface),
        ]

        def _unique_port_mac(base_mac: str, idx: int, used: set[str]) -> str:
            parts = base_mac.split(":")
            if len(parts) == 6:
                last = int(parts[5], 16)
                for offset in range(1, 255):
                    cand = ":".join(parts[:5] + [f"{(last + idx + offset) & 0xFF:02x}"])
                    if cand not in used:
                        used.add(cand)
                        return cand
            return base_mac

        used_macs: set[str] = {i.mac.lower() for _, _, _, _, _, i in port_defs if i is not None and i.mac}
        uxg_if_table: list[dict[str, Any]] = []
        uxg_eth_table: list[dict[str, Any]] = []
        for pidx, pname, ifn, media, is_up_port, iface in port_defs:
            max_spd = 10000 if "SFP+" in media else 1000
            eff_spd = min(iface.speed_mbps, max_spd) if iface else 0
            mac_val = iface.mac if (iface and iface.mac) else _unique_port_mac(snapshot.mac, pidx, used_macs)
            wan_meta = wan_meta_by_ifname.get(ifn)
            rx_bps = int(round(iface.rx_bytes_r)) if iface else 0
            tx_bps = int(round(iface.tx_bytes_r)) if iface else 0
            gw_ports.append(
                {
                    "port_idx": pidx,
                    "name": pname,
                    "ifname": ifn,
                    "type": "ethernet",
                    "mac": mac_val,
                    "media": media,
                    "ip": iface.ip if iface else "",
                    "up": bool(iface and iface.up),
                    "enable": bool(iface is not None),
                    "is_uplink": bool(wan_meta["is_uplink"]) if wan_meta is not None else False,
                    "speed": eff_spd,
                    "max_speed": max_spd,
                    "full_duplex": iface.full_duplex if iface else True,
                    "rx_bytes": iface.rx_bytes if iface else 0,
                    "tx_bytes": iface.tx_bytes if iface else 0,
                    "rx_bytes-r": rx_bps,
                    "tx_bytes-r": tx_bps,
                    "bytes-r": rx_bps + tx_bps,
                    "rx_rate": rx_bps * 8,
                    "tx_rate": tx_bps * 8,
                }
            )
            uxg_eth_table.append({"mac": mac_val, "name": ifn, "num_port": 1, "port_idx": pidx})
            if_entry: dict[str, Any] = {
                "name": ifn,
                "mac": mac_val,
                "ip": iface.ip if iface else "",
                "netmask": (iface.netmask or "255.255.255.0") if iface else "255.255.255.0",
                "up": bool(iface and iface.up),
                "enable": bool(iface is not None),
                "speed": eff_spd,
                "full_duplex": iface.full_duplex if iface else True,
                "num_port": 1,
                "rx_bytes": iface.rx_bytes if iface else 0,
                "tx_bytes": iface.tx_bytes if iface else 0,
                "rx_bytes-r": int(round(iface.rx_bytes_r)) if iface else 0,
                "tx_bytes-r": int(round(iface.tx_bytes_r)) if iface else 0,
                "rx_packets": iface.rx_packets if iface else 0,
                "tx_packets": iface.tx_packets if iface else 0,
                "rx_packets-r": int(round(iface.rx_packets_r)) if iface else 0,
                "tx_packets-r": int(round(iface.tx_packets_r)) if iface else 0,
                "rx_errors": iface.rx_errors if iface else 0,
                "tx_errors": iface.tx_errors if iface else 0,
                "rx_dropped": iface.rx_dropped if iface else 0,
                "tx_dropped": iface.tx_dropped if iface else 0,
                **({"ipv6": iface.ipv6_addresses} if (iface and iface.ipv6_addresses) else {}),
            }
            if wan_meta is not None:
                if_entry["is_uplink"] = bool(wan_meta["is_uplink"])
                if_entry["status"] = wan_meta["status"]
                if_entry["gateways"] = wan_meta["gateways"]
                if_entry["dns"] = wan_meta["dns"]
                if_entry["latency"] = wan_meta["latency"]
                if_entry["drops"] = 0
                if_entry["uptime"] = wan_meta["uptime"]
            uxg_if_table.append(if_entry)
        payload["port_table"] = gw_ports
        # UniFi Network 11.2 derives stat/device.wan1, wan2, and maps Gateway Ports -> ifname (eth0..eth3)
        # using both if_table AND ethernet_table (with strictly unique MACs per port)!
        payload["if_table"] = uxg_if_table
        payload["ethernet_table"] = uxg_eth_table

    # Build network_table: LAN interfaces first, followed by WAN1/WAN2 (for UniFi 11.2 Internet Activity)
    def _cidr_addr(ip_str: str, mask_str: str) -> str:
        if not ip_str:
            return ""
        try:
            import ipaddress
            prefix = ipaddress.IPv4Network(f"0.0.0.0/{mask_str or '255.255.255.0'}").prefixlen
            return f"{ip_str}/{prefix}"
        except ValueError:
            return ip_str

    networks: list[dict[str, Any]] = []
    for idx, iface in enumerate(snapshot.interfaces):
        if iface.is_wan or iface.is_wan2:
            continue
        networks.append(
            {
                "name": iface.name,
                "purpose": "corporate",
                "ip": iface.ip,
                "address": _cidr_addr(iface.ip, iface.netmask),
                "netmask": iface.netmask or "255.255.255.0",
                "mac": iface.mac,
                "enabled": iface.up,
                "up": iface.up,
                "num_sta": sum(1 for a in snapshot.arp_table if a.interface == iface.name),
                "rx_bytes": iface.rx_bytes,
                "tx_bytes": iface.tx_bytes,
                "rx_bytes-r": int(round(iface.rx_bytes_r)),
                "tx_bytes-r": int(round(iface.tx_bytes_r)),
                "rx_packets": iface.rx_packets,
                "tx_packets": iface.tx_packets,
                "networkgroup": f"LAN{idx + 1}" if idx > 0 else "LAN",
            }
        )
    if wan_iface is not None:
        networks.append(
            {
                "name": "WAN",
                "purpose": "wan",
                "ip": wan_iface.ip,
                "address": _cidr_addr(wan_iface.ip, wan_iface.netmask),
                "netmask": wan_iface.netmask or "255.255.255.0",
                "mac": wan_iface.mac,
                "enabled": True,
                "up": wan_iface.up,
                "num_sta": 0,
                "rx_bytes": wan_iface.rx_bytes,
                "tx_bytes": wan_iface.tx_bytes,
                "rx_bytes-r": int(round(wan_iface.rx_bytes_r)),
                "tx_bytes-r": int(round(wan_iface.tx_bytes_r)),
                "rx_packets": wan_iface.rx_packets,
                "tx_packets": wan_iface.tx_packets,
                "networkgroup": "WAN",
            }
        )
    if wan2_iface is not None:
        networks.append(
            {
                "name": "WAN2",
                "purpose": "wan",
                "ip": wan2_iface.ip,
                "address": _cidr_addr(wan2_iface.ip, wan2_iface.netmask),
                "netmask": wan2_iface.netmask or "255.255.255.0",
                "mac": wan2_iface.mac,
                "enabled": True,
                "up": wan2_iface.up,
                "num_sta": 0,
                "rx_bytes": wan2_iface.rx_bytes,
                "tx_bytes": wan2_iface.tx_bytes,
                "rx_bytes-r": int(round(wan2_iface.rx_bytes_r)),
                "tx_bytes-r": int(round(wan2_iface.tx_bytes_r)),
                "rx_packets": wan2_iface.rx_packets,
                "tx_packets": wan2_iface.tx_packets,
                "networkgroup": "WAN2",
            }
        )
    if snapshot.vpn_tunnels:
        for vpn in snapshot.vpn_tunnels:
            networks.append(
                {
                    "name": vpn.name,
                    "purpose": "vpn-client" if vpn.vpn_type == "wireguard" else "remote-user-vpn",
                    "vpn_type": vpn.vpn_type,
                    "ip": vpn.local_ip,
                    "enabled": vpn.up,
                    "num_sta": vpn.peers_online,
                    "rx_bytes": vpn.rx_bytes,
                    "tx_bytes": vpn.tx_bytes,
                    "networkgroup": "VPN",
                }
            )
        payload["vpn_table"] = [
            {
                "name": vpn.name,
                "type": vpn.vpn_type,
                "up": vpn.up,
                "remote_host": vpn.remote_host,
                "local_ip": vpn.local_ip,
                "rx_bytes": vpn.rx_bytes,
                "tx_bytes": vpn.tx_bytes,
                "peers_online": vpn.peers_online,
            }
            for vpn in snapshot.vpn_tunnels
        ]

    if networks:
        payload["network_table"] = networks

    if snapshot.speedtest is not None:
        st = snapshot.speedtest
        payload["speedtest-status"] = {
            "latency": int(round(st.latency_ms)),
            "rundate": st.rundate,
            "runtime": 15,
            "status_download": 2,
            "status_ping": 2,
            "status_summary": 2,
            "status_upload": 2,
            "xput_download": round(st.download_mbps, 2),
            "xput_upload": round(st.upload_mbps, 2),
            "server": {"desc": st.server} if st.server else {},
        }
    elif (not wan1_down) or (not wan2_down):
        # Always report real dpinger ping reachability so UniFi stat/health `www` subsystem reports "ok" (Online)
        active_health = snapshot.gateway_health if not wan1_down else snapshot.gateway_health_wan2
        ping_ms = int(round(active_health.latency_ms)) if active_health else 1
        payload["speedtest-status"] = {
            "latency": max(1, ping_ms),
            "rundate": int(time.time()),
            "runtime": 1,
            "status_download": 0,
            "status_ping": 2,
            "status_summary": 2,
            "status_upload": 0,
            "xput_download": 0.0,
            "xput_upload": 0.0,
        }

    if snapshot.arp_table:
        payload["arp_table"] = [
            {
                "mac": entry.mac,
                "ip": entry.ip,
                "ifname": entry.interface,
                "hostname": entry.hostname,
            }
            for entry in snapshot.arp_table
        ]


def _serialize_port_entry(port: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "port_idx": port.port_idx,
        "name": port.name,
        "media": port.media,
        "enable": port.enable,
        "up": port.up,
        "speed": port.speed_mbps,
        "full_duplex": port.full_duplex,
        "is_uplink": port.is_uplink,
        "rx_bytes": port.rx_bytes,
        "tx_bytes": port.tx_bytes,
        "rx_bytes-r": int(round(port.rx_bytes_r)),
        "tx_bytes-r": int(round(port.tx_bytes_r)),
        "bytes-r": int(round(port.rx_bytes_r + port.tx_bytes_r)),
        "rx_packets": port.rx_packets,
        "tx_packets": port.tx_packets,
        "rx_packets-r": int(round(port.rx_packets_r)),
        "tx_packets-r": int(round(port.tx_packets_r)),
        "rx_broadcast": port.rx_broadcast,
        "rx_multicast": port.rx_multicast,
        "rx_errors": port.rx_errors,
        "tx_errors": port.tx_errors,
        "port_poe": port.poe_capable,
        "poe_enable": port.poe_enable,
        "poe_good": port.poe_enable and port.poe_power_w > 0,
        "poe_power": f"{port.poe_power_w:.2f}",
        "poe_voltage": f"{port.poe_voltage_v:.2f}",
        "poe_current": f"{port.poe_current_ma:.2f}",
        "mac_table": port.mac_table,
    }
    if port.pvid is not None:
        entry["native_vlan"] = port.pvid
    if port.tagged_vlans:
        entry["tagged_vlans"] = port.tagged_vlans
    if port.port_profile:
        entry["portconf_name"] = port.port_profile
    if port.stp_state:
        entry["stp_state"] = port.stp_state
        entry["stp_pathcost"] = port.stp_pathcost
    if port.agg_port_idx is not None:
        entry["agg_port_idx"] = port.agg_port_idx
    if port.isolation:
        entry["port_isolation"] = True
    if port.sfp and port.sfp.present:
        sfp = port.sfp
        entry["sfp_found"] = True
        if sfp.vendor:
            entry["sfp_vendor"] = sfp.vendor
        if sfp.part_number:
            entry["sfp_part"] = sfp.part_number
        if sfp.serial:
            entry["sfp_serial"] = sfp.serial
        if sfp.compliance:
            entry["sfp_compliance"] = sfp.compliance
        if sfp.temperature_c is not None:
            entry["sfp_temperature"] = f"{sfp.temperature_c:.2f}"
        if sfp.voltage_v is not None:
            entry["sfp_voltage"] = f"{sfp.voltage_v:.2f}"
        if sfp.rx_power_dbm is not None:
            entry["sfp_rxpower"] = f"{sfp.rx_power_dbm:.2f}"
        if sfp.tx_power_dbm is not None:
            entry["sfp_txpower"] = f"{sfp.tx_power_dbm:.2f}"
        if sfp.tx_bias_ma is not None:
            entry["sfp_current"] = f"{sfp.tx_bias_ma:.2f}"
        entry["sfp_rxfault"] = sfp.rx_fault
        entry["sfp_txfault"] = sfp.tx_fault
    return entry


def _attach_switch_fields(payload: dict[str, Any], snapshot: DeviceSnapshot) -> None:
    payload["type"] = "usw"
    payload["has_eth1"] = False
    payload["port_table"] = [_serialize_port_entry(port) for port in snapshot.ports]


def _attach_ap_fields(payload: dict[str, Any], snapshot: DeviceSnapshot) -> None:
    payload["type"] = "uap"
    payload["has_eth1"] = False

    radios_seen: dict[str, dict[str, Any]] = {}
    vap_table: list[dict[str, Any]] = []

    for idx, vap in enumerate(snapshot.vaps):
        radio_name = "wifi0" if vap.radio == "ng" else ("wifi2" if vap.radio == "6e" else "wifi1")
        if vap.radio not in radios_seen:
            radio_entry: dict[str, Any] = {
                "radio": vap.radio,
                "name": radio_name,
                "channel": vap.channel,
                "ht": vap.channel_width_mhz,
                "tx_power": vap.tx_power_dbm,
                "max_txpower": 24,
                "min_txpower": 6,
                "nss": 2,
                "builtin_antenna": True,
                "builtin_ant_gain": 4,
            }
            if vap.cu_total is not None:
                radio_entry["cu_total"] = vap.cu_total
            if vap.cu_self_rx is not None:
                radio_entry["cu_self_rx"] = vap.cu_self_rx
            if vap.cu_self_tx is not None:
                radio_entry["cu_self_tx"] = vap.cu_self_tx
            if vap.noise_dbm is not None:
                radio_entry["noise"] = vap.noise_dbm
            if vap.satisfaction is not None:
                radio_entry["satisfaction"] = vap.satisfaction
            radios_seen[vap.radio] = radio_entry

        sta_table = [
            {
                "mac": sta.mac,
                "ip": sta.ip,
                "hostname": sta.hostname,
                "signal": sta.signal_dbm,
                "noise": sta.noise_dbm,
                "rssi": sta.rssi,
                "rx_bytes": sta.rx_bytes,
                "tx_bytes": sta.tx_bytes,
                "rx_bytes-r": int(round(sta.rx_bytes_r)),
                "tx_bytes-r": int(round(sta.tx_bytes_r)),
                "bytes-r": int(round(sta.rx_bytes_r + sta.tx_bytes_r)),
                "rx_packets": sta.rx_packets,
                "tx_packets": sta.tx_packets,
                "rx_rate": sta.rx_rate_kbps,
                "tx_rate": sta.tx_rate_kbps,
                "uptime": sta.uptime,
                "idletime": sta.idletime,
                "authorized": sta.authorized,
                **({"vlan": sta.vlan} if sta.vlan is not None else {}),
            }
            for sta in vap.stations
        ]

        vap_table.append(
            {
                "name": f"ath{idx}",
                "essid": vap.essid,
                "bssid": vap.bssid,
                "radio": vap.radio,
                "radio_name": radio_name,
                "channel": vap.channel,
                "tx_power": vap.tx_power_dbm,
                "is_guest": vap.is_guest,
                "up": vap.up,
                "state": "RUN" if vap.up else "INIT",
                "num_sta": len(sta_table),
                "rx_bytes": vap.rx_bytes,
                "tx_bytes": vap.tx_bytes,
                "rx_packets": vap.rx_packets,
                "tx_packets": vap.tx_packets,
                "tx_retries": vap.tx_retries,
                **({"satisfaction": vap.satisfaction} if vap.satisfaction is not None else {}),
                "sta_table": sta_table,
            }
        )

    if not radios_seen:
        # UniFi Network requires at least wifi0/wifi1 in radio_table even when all SSIDs are disabled
        radios_seen["ng"] = {
            "radio": "ng",
            "name": "wifi0",
            "channel": 1,
            "ht": 20,
            "tx_power": 17,
            "max_txpower": 23,
            "min_txpower": 6,
            "nss": 2,
            "builtin_antenna": True,
            "builtin_ant_gain": 4,
        }
        radios_seen["na"] = {
            "radio": "na",
            "name": "wifi1",
            "channel": 36,
            "ht": 80,
            "tx_power": 20,
            "max_txpower": 26,
            "min_txpower": 6,
            "nss": 2,
            "builtin_antenna": True,
            "builtin_ant_gain": 5,
        }

    payload["radio_table"] = list(radios_seen.values())
    payload["vap_table"] = vap_table
    payload["ethernet_table"] = [{"mac": snapshot.mac, "name": "eth0", "num_port": 1}]
    payload["internet"] = True
    payload.setdefault("country_code", 276)
    if snapshot.uplink is None:
        payload["uplink"] = {
            "name": "eth0",
            "mac": snapshot.mac,
            "num_port": 1,
            "type": "wire",
            "up": True,
            "speed": 1000,
            "max_speed": 1000,
            "full_duplex": True,
        }
    if snapshot.scan_table:
        payload["scan_table"] = [
            {
                "bssid": nb.bssid,
                "essid": nb.essid,
                "channel": nb.channel,
                "freq": nb.freq_mhz,
                "rssi": nb.rssi,
                "security": nb.security,
                "radio": nb.radio,
            }
            for nb in snapshot.scan_table
        ]
