"""Bidirectional Config-Sync: Export live UniFi VLANs & WLANs -> OPNsense, MikroTik RouterOS, and TP-Link Omada."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.adapters.pfsense import PfsenseAdapter
from unifi_bridge.config import BridgeConfig, FritzboxDeviceConfig, MikrotikDeviceConfig
from unifi_bridge.importer import (
    extract_mikrotik_config,
    extract_omada_config,
    extract_opnsense_config,
    extract_pfsense_config,
)
from unifi_bridge.protocol.controller_api import UnifiControllerApiClient

logger = logging.getLogger(__name__)


async def preview_export_from_unifi(
    config: BridgeConfig,
    target_id: str,
    *,
    unifi_api: UnifiControllerApiClient | None = None,
) -> dict[str, Any]:
    """Read live VLANs & WLANs from UniFi Controller and diff against target vendor (opnsense|omada|mikrotik:<name>)."""
    owns_unifi = unifi_api is None
    api = unifi_api or UnifiControllerApiClient(config.unifi)
    try:
        unifi_nets = await api.list_networks()
        unifi_wlans = await api.list_wlans()
    finally:
        if owns_unifi:
            await api.close()

    # Extract current target config to compute an accurate diff
    if target_id == "opnsense":
        target_cfg = await extract_opnsense_config(config)
    elif target_id == "pfsense":
        target_cfg = await extract_pfsense_config(config)
    elif target_id == "omada":
        target_cfg = await extract_omada_config(config.omada)
    elif target_id.startswith("mikrotik:"):
        mt_name = target_id.split(":", 1)[1]
        mt_cfg = next((m for m in config.mikrotik if m.name == mt_name), None)
        if mt_cfg is None:
            raise ValueError(f"Unbekanntes MikroTik-Ziel: {mt_name}")
        target_cfg = await extract_mikrotik_config(mt_cfg)
    else:
        raise ValueError(f"Unbekanntes Export-Ziel: {target_id}")

    existing_vids = {n.vlan_id for n in target_cfg.networks if n.vlan_id is not None}
    existing_net_names = {n.name.lower() for n in target_cfg.networks}
    existing_ssids = {w.ssid.lower() for w in target_cfg.wlans}

    networks_diff = []
    for net in unifi_nets:
        vid = int(net["vlan"]) if net.get("vlan") is not None and str(net["vlan"]).isdigit() else None
        name = str(net.get("name") or "")
        if not name:
            continue
        exists = (vid in existing_vids) if vid is not None else (name.lower() in existing_net_names)
        networks_diff.append(
            {
                "name": name,
                "vlan_id": vid,
                "subnet": str(net.get("ip_subnet") or ""),
                "purpose": str(net.get("purpose") or "corporate"),
                "exists_on_target": exists,
            }
        )

    wlans_diff = []
    for w in unifi_wlans:
        ssid = str(w.get("name") or "")
        if not ssid:
            continue
        wlans_diff.append(
            {
                "ssid": ssid,
                "security": str(w.get("security") or "wpapsk"),
                "is_guest": bool(w.get("is_guest", False)),
                "passphrase": str(w.get("x_passphrase") or ""),
                "vlan_id": int(w["vlan"]) if w.get("vlan") is not None and str(w["vlan"]).isdigit() else None,
                "exists_on_target": ssid.lower() in existing_ssids,
            }
        )

    return {
        "target": target_id,
        "networks": networks_diff,
        "wlans": wlans_diff,
    }


async def apply_export_to_vendor(
    config: BridgeConfig,
    target_id: str,
    *,
    networks: list[dict[str, Any]],
    wlans: list[dict[str, Any]],
    port_forwards: list[dict[str, Any]] | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Push selected UniFi VLANs, WLANs & Port-Forwards live to OPNsense, MikroTik, Omada, or FRITZ!Box."""
    created_nets: list[str] = []
    created_wlans: list[str] = []
    created_port_forwards: list[str] = []
    errors: list[str] = []

    if target_id == "opnsense":
        adapter = OpnsenseAdapter(config.opnsense, http_client=http_client)
        try:
            parent_if = config.opnsense.wan_interface
            for net in networks:
                vid = net.get("vlan_id")
                name = str(net.get("name") or f"VLAN{vid}")
                if not vid:
                    continue
                try:
                    resp = await adapter._http.post(
                        "/api/interfaces/vlan_settings/add_item",
                        json={
                            "vlan": {
                                "if": str(net.get("parent_interface") or parent_if),
                                "tag": str(vid),
                                "descr": name,
                            }
                        },
                    )
                    resp.raise_for_status()
                    created_nets.append(f"{name} (VLAN {vid})")
                except Exception as exc:
                    errors.append(f"OPNsense VLAN {vid}: {exc}")
            if created_nets:
                await adapter._http.post("/api/interfaces/vlan_settings/reconfigure", json={})
            for pf in (port_forwards or []):
                try:
                    resp = await adapter._http.post(
                        "/api/firewall/d_nat/add_rule",
                        json={
                            "rule": {
                                "enabled": "1",
                                "interface": parent_if,
                                "protocol": str(pf.get("protocol") or "tcp").upper(),
                                "destination_port": str(pf.get("external_port") or ""),
                                "target": str(pf.get("internal_ip") or ""),
                                "local_port": str(pf.get("internal_port") or pf.get("external_port") or ""),
                                "descr": str(pf.get("name") or "Pontaro-NAT"),
                            }
                        },
                    )
                    resp.raise_for_status()
                    created_port_forwards.append(str(pf.get("name") or pf.get("external_port")))
                except Exception as exc:
                    errors.append(f"OPNsense NAT {pf.get('name')}: {exc}")
            if created_port_forwards:
                await adapter._http.post("/api/firewall/filter/apply", json={})
        finally:
            await adapter.close()

    elif target_id == "pfsense":
        if config.pfsense is None:
            raise ValueError("pfSense ist nicht konfiguriert")
        adapter = PfsenseAdapter(config.pfsense, http_client=http_client)
        try:
            parent_if = config.pfsense.wan_interface
            for net in networks:
                vid = net.get("vlan_id")
                name = str(net.get("name") or f"VLAN{vid}")
                if not vid:
                    continue
                try:
                    resp = await adapter._http.post(
                        "/api/v2/interface/vlan",
                        json={"if": str(net.get("parent_interface") or parent_if), "tag": int(vid), "descr": name},
                    )
                    resp.raise_for_status()
                    created_nets.append(f"{name} (VLAN {vid})")
                except Exception as exc:
                    errors.append(f"pfSense VLAN {vid}: {exc}")
            if created_nets:
                await adapter._http.post("/api/v2/interface/apply", json={})
            for pf in (port_forwards or []):
                try:
                    resp = await adapter._http.post(
                        "/api/v2/firewall/nat/port_forward",
                        json={
                            "interface": parent_if,
                            "protocol": str(pf.get("protocol") or "tcp").lower(),
                            "destination_port": str(pf.get("external_port") or ""),
                            "target": str(pf.get("internal_ip") or ""),
                            "local_port": str(pf.get("internal_port") or pf.get("external_port") or ""),
                            "descr": str(pf.get("name") or "Pontaro-NAT"),
                        },
                    )
                    resp.raise_for_status()
                    created_port_forwards.append(str(pf.get("name") or pf.get("external_port")))
                except Exception as exc:
                    errors.append(f"pfSense NAT {pf.get('name')}: {exc}")
            if created_port_forwards:
                await adapter._http.post("/api/v2/firewall/apply", json={})
        finally:
            await adapter.close()

    elif target_id.startswith("mikrotik:"):
        mt_name = target_id.split(":", 1)[1]
        mt_cfg: MikrotikDeviceConfig | None = next((m for m in config.mikrotik if m.name == mt_name), None)
        if mt_cfg is None:
            raise ValueError(f"Unbekanntes MikroTik-Ziel: {mt_name}")
        adapter = MikrotikAdapter(mt_cfg, http_client=http_client)
        try:
            for net in networks:
                vid = net.get("vlan_id")
                name = str(net.get("name") or f"VLAN{vid}")
                if not vid:
                    continue
                try:
                    resp = await adapter._http.put(
                        "/rest/interface/bridge/vlan",
                        json={
                            "bridge": str(net.get("bridge") or "bridge"),
                            "vlan-ids": str(vid),
                            "comment": f"pontaro:{name}",
                        },
                    )
                    resp.raise_for_status()
                    created_nets.append(f"{name} (VLAN {vid})")
                except Exception as exc:
                    errors.append(f"MikroTik VLAN {vid}: {exc}")
            for w in wlans:
                ssid = str(w.get("ssid") or "").strip()
                if not ssid:
                    continue
                try:
                    wifi_payload: dict[str, Any] = {
                        "name": f"pontaro-{ssid[:18]}",
                        "configuration.ssid": ssid,
                        "configuration.mode": "ap",
                    }
                    if w.get("passphrase"):
                        wifi_payload["security.passphrase"] = str(w["passphrase"])
                        wifi_payload["security.authentication-types"] = "wpa2-psk,wpa3-psk"
                    resp = await adapter._http.put("/rest/interface/wifi", json=wifi_payload)
                    resp.raise_for_status()
                    created_wlans.append(ssid)
                except Exception as exc:
                    errors.append(f"MikroTik WLAN {ssid}: {exc}")
        finally:
            await adapter.close()

    elif target_id == "omada":
        adapter = OmadaAdapter(config.omada, http_client=http_client)
        try:
            prefix = adapter._site_prefix()
            for net in networks:
                vid = net.get("vlan_id")
                name = str(net.get("name") or f"VLAN{vid}")
                if not vid:
                    continue
                try:
                    await adapter._api_post(
                        f"{prefix}/setting/lan/networks",
                        {
                            "name": name,
                            "purpose": "vlan",
                            "vlan": int(vid),
                            "gatewaySubnet": str(net.get("subnet") or ""),
                        },
                    )
                    created_nets.append(f"{name} (VLAN {vid})")
                except Exception as exc:
                    errors.append(f"Omada VLAN {vid}: {exc}")
            if wlans:
                wlan_groups = await adapter._api_get(f"{prefix}/setting/wlans")
                rows = wlan_groups.get("data", []) if isinstance(wlan_groups, dict) else (wlan_groups if isinstance(wlan_groups, list) else [])
                wlan_id = str(rows[0].get("id")) if rows and isinstance(rows[0], dict) and rows[0].get("id") else "default"
                for w in wlans:
                    ssid = str(w.get("ssid") or "").strip()
                    if not ssid:
                        continue
                    try:
                        ssid_payload: dict[str, Any] = {
                            "name": ssid,
                            "band": 3,  # 2.4 + 5 GHz
                            "guestNetEnable": bool(w.get("is_guest", False)),
                            "security": 3 if w.get("passphrase") else 0,
                        }
                        if w.get("passphrase"):
                            ssid_payload["pskSetting"] = {"securityKey": str(w["passphrase"])}
                        if w.get("vlan_id"):
                            ssid_payload["vlanSetting"] = {"mode": 1, "customConfig": {"vlanId": int(w["vlan_id"])}}
                        await adapter._api_post(f"{prefix}/setting/wlans/{wlan_id}/ssids", ssid_payload)
                        created_wlans.append(ssid)
                    except Exception as exc:
                        errors.append(f"Omada WLAN {ssid}: {exc}")
        finally:
            await adapter.close()
    elif target_id.startswith("fritzbox:"):
        fb_name = target_id.split(":", 1)[1]
        fb_cfg: FritzboxDeviceConfig | None = next((f for f in config.fritzbox if f.name == fb_name), None)
        if fb_cfg is None:
            raise ValueError(f"Unbekanntes FRITZ!Box-Ziel: {fb_name}")
        adapter = FritzboxAdapter(fb_cfg, http_client=http_client)
        try:
            for pf in (port_forwards or []):
                try:
                    await adapter._soap_call(
                        "/upnp/control/wanipconnection1",
                        "urn:dslforum-org:service:WANIPConnection:1",
                        "AddPortMapping",
                        {
                            "NewRemoteHost": "",
                            "NewExternalPort": str(pf.get("external_port") or ""),
                            "NewProtocol": str(pf.get("protocol") or "TCP").upper(),
                            "NewInternalPort": str(pf.get("internal_port") or pf.get("external_port") or ""),
                            "NewInternalClient": str(pf.get("internal_ip") or ""),
                            "NewEnabled": "1",
                            "NewPortMappingDescription": str(pf.get("name") or "Pontaro-NAT"),
                            "NewLeaseDuration": "0",
                        },
                    )
                    created_port_forwards.append(str(pf.get("name") or pf.get("external_port")))
                except Exception as exc:
                    errors.append(f"FRITZ!Box NAT {pf.get('name')}: {exc}")
        finally:
            await adapter.close()
    else:
        raise ValueError(f"Unbekanntes Export-Ziel: {target_id}")

    return {
        "target": target_id,
        "created_networks": created_nets,
        "created_wlans": created_wlans,
        "created_port_forwards": created_port_forwards,
        "errors": errors,
    }
