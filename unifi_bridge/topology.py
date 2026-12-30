"""Cross-vendor LLDP & FDB topology correlator for UniFi Network Controller Topology Map."""

from __future__ import annotations

from collections import deque

from unifi_bridge.adapters.base import (
    DeviceRole,
    DeviceSnapshot,
    LldpNeighbor,
    UplinkInfo,
)


def _device_all_macs(snap: DeviceSnapshot) -> set[str]:
    macs = {snap.mac}
    for iface in snap.interfaces:
        if iface.mac:
            macs.add(iface.mac)
    for vap in snap.vaps:
        if vap.bssid and vap.bssid != "00:00:00:00:00:00":
            macs.add(vap.bssid)
    return macs


def correlate_topology(snapshots: dict[str, DeviceSnapshot]) -> None:
    """Correlate real LLDP neighbors, Omada uplinks, and Switch FDB mac_tables across all adapters.

    Populates canonical `lldp_neighbors` and `uplink` fields (plus `port.is_uplink`) so the
    UniFi Network Controller renders accurate Gateway -> Core Switch -> Access Switch -> AP links.
    Operates strictly on real observed LLDP/FDB/uplink telemetry (never invents links).
    """
    if len(snapshots) < 2:
        return

    # Map every interface/BSSID MAC to its owning device's canonical UniFi Inform MAC
    mac_to_owner: dict[str, str] = {}
    for canonical_mac, snap in snapshots.items():
        for m in _device_all_macs(snap):
            mac_to_owner[m] = canonical_mac

    # 1. Canonicalize existing LLDP chassis_ids and explicit uplink_macs
    for snap in snapshots.values():
        for nb in snap.lldp_neighbors:
            owner = mac_to_owner.get(nb.chassis_id)
            if owner and owner != snap.mac:
                nb.chassis_id = owner
        if snap.uplink is not None:
            owner = mac_to_owner.get(snap.uplink.uplink_mac)
            if owner and owner != snap.mac:
                snap.uplink.uplink_mac = owner

    # 2. Build bidirectional adjacency graph from real LLDP + explicit uplinks + Switch FDB
    # edges[a][b] = (port_idx_on_a, speed_mbps)
    edges: dict[str, dict[str, tuple[int | None, int]]] = {m: {} for m in snapshots}

    for mac, snap in snapshots.items():
        port_speed_by_idx = {p.port_idx: (p.speed_mbps or 1000) for p in snap.ports}

        # From LLDP neighbors observed on `snap`
        for nb in snap.lldp_neighbors:
            peer_mac = nb.chassis_id
            if peer_mac in snapshots and peer_mac != mac:
                spd = port_speed_by_idx.get(nb.local_port_idx, 1000)
                edges[mac].setdefault(peer_mac, (nb.local_port_idx, spd))
                remote_port = int(nb.port_id) if nb.port_id.isdigit() else None
                edges[peer_mac].setdefault(mac, (remote_port, spd))

        # From explicit vendor uplink (e.g. Omada uplinkMac/uplinkPort)
        if snap.uplink is not None and snap.uplink.uplink_mac in snapshots and snap.uplink.uplink_mac != mac:
            peer_mac = snap.uplink.uplink_mac
            spd = snap.uplink.speed_mbps or 1000
            edges[mac].setdefault(peer_mac, (snap.uplink.local_port_idx, spd))
            edges[peer_mac].setdefault(mac, (snap.uplink.uplink_remote_port, spd))

        # From Switch FDB (mac_table) — real learned MACs on switch ports
        if snap.role == DeviceRole.SWITCH:
            for port in snap.ports:
                if not port.up or not port.mac_table:
                    continue
                spd = port.speed_mbps or 1000
                for entry in port.mac_table:
                    learned_mac = str(entry.get("mac") or "").lower()
                    peer_mac = mac_to_owner.get(learned_mac)
                    if peer_mac and peer_mac != mac:
                        # Prefer direct LLDP over FDB, so use setdefault
                        edges[mac].setdefault(peer_mac, (port.port_idx, spd))
                        edges[peer_mac].setdefault(mac, (None, spd))

    # 3. BFS from Gateway roots to compute real hop distance to the internet gateway
    gateways = [m for m, s in snapshots.items() if s.role == DeviceRole.GATEWAY]
    dist: dict[str, int] = {}
    parent_by_bfs: dict[str, str] = {}
    queue: deque[str] = deque()
    for gw in gateways:
        dist[gw] = 0
        queue.append(gw)

    while queue:
        curr = queue.popleft()
        curr_role = snapshots[curr].role
        # APs are leaf nodes (unless nothing else connects); prefer Gateways & Switches as transit parents
        if curr_role == DeviceRole.AP:
            continue
        for nxt in edges.get(curr, {}):
            if nxt not in dist:
                dist[nxt] = dist[curr] + 1
                parent_by_bfs[nxt] = curr
                queue.append(nxt)

    # 4. Populate missing `uplink` on Switches & APs and ensure reciprocal LLDP visibility
    for mac, snap in snapshots.items():
        if snap.role == DeviceRole.GATEWAY:
            continue

        # Keep explicit vendor uplink if valid, otherwise use BFS parent toward Gateway
        if snap.uplink is None or snap.uplink.uplink_mac not in snapshots:
            parent_mac = parent_by_bfs.get(mac)
            if parent_mac is None:
                # No gateway in topology yet: pick any directly connected Switch via LLDP/FDB
                sw_neighbors = [
                    peer for peer in edges.get(mac, {})
                    if snapshots[peer].role in (DeviceRole.GATEWAY, DeviceRole.SWITCH)
                ]
                parent_mac = sw_neighbors[0] if sw_neighbors else None
            if parent_mac:
                local_port_idx, spd_local = edges[mac].get(parent_mac, (None, 1000))
                remote_port_idx, spd_remote = edges[parent_mac].get(mac, (None, spd_local))
                snap.uplink = UplinkInfo(
                    uplink_mac=parent_mac,
                    uplink_remote_port=remote_port_idx,
                    local_port_idx=local_port_idx,
                    speed_mbps=max(spd_local, spd_remote, 1000),
                    full_duplex=True,
                    type="wire",
                    up=True,
                )

        # Mark local uplink port on switches & ensure LLDP entry toward parent exists
        if snap.uplink is not None and snap.uplink.uplink_mac in snapshots:
            parent_snap = snapshots[snap.uplink.uplink_mac]
            if snap.uplink.local_port_idx is not None:
                for p in snap.ports:
                    if p.port_idx == snap.uplink.local_port_idx:
                        p.is_uplink = True

            # Ensure child has an LLDP entry pointing to parent if not already present
            has_parent_lldp = any(nb.chassis_id == parent_snap.mac for nb in snap.lldp_neighbors)
            if not has_parent_lldp:
                local_idx = snap.uplink.local_port_idx or 1
                local_name = next((p.name for p in snap.ports if p.port_idx == local_idx), "eth0")
                remote_port_str = (
                    str(snap.uplink.uplink_remote_port)
                    if snap.uplink.uplink_remote_port is not None
                    else "1"
                )
                snap.lldp_neighbors.append(
                    LldpNeighbor(
                        local_port_idx=local_idx,
                        local_port_name=local_name,
                        chassis_id=parent_snap.mac,
                        port_id=remote_port_str,
                        port_desc=parent_snap.name,
                        system_name=parent_snap.name,
                        is_wired=(snap.uplink.type == "wire"),
                    )
                )
