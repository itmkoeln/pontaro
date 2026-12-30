"""Real TP-Link Omada SDN Controller adapter (OpenAPI v1 OAuth2 + Web API v2 fallback)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from unifi_bridge.adapters.base import (
    DeviceRole,
    DeviceSnapshot,
    InterfaceInfo,
    LldpNeighbor,
    NeighborApInfo,
    PortInfo,
    SfpInfo,
    StationInfo,
    SystemStats,
    UplinkInfo,
    UpdateStatus,
    VapInfo,
    VendorAdapter,
)
from unifi_bridge.adapters.omada_profiles import match_ap_profile, match_switch_profile
from unifi_bridge.config import OmadaConfig, normalize_mac

logger = logging.getLogger(__name__)


def _to_omada_mac(mac: str) -> str:
    """Omada APIs expect uppercase hyphen-separated MACs (AA-BB-CC-DD-EE-FF)."""
    return normalize_mac(mac).replace(":", "-").upper()


def _parse_int(val: Any, default: int = 0) -> int:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _parse_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _omada_radio_name(radio_id: Any) -> str:
    # Omada radioId: 0=2.4GHz, 1=5GHz, 2=5GHz-2, 3=6GHz
    text = str(radio_id).lower()
    if text in ("0", "2g", "2.4g", "ng"):
        return "ng"
    if text in ("3", "6g", "6e"):
        return "6e"
    return "na"


def _omada_speed_mbps(link_speed: Any) -> int:
    # Omada enum: 1=10M, 2=100M, 3=1000M, 4=2500M, 5=10000M, 6=5000M (or raw Mbps)
    val = _parse_int(link_speed, 0)
    mapping = {0: 0, 1: 10, 2: 100, 3: 1000, 4: 2500, 5: 10000, 6: 5000}
    return mapping.get(val, val)


class OmadaAdapter(VendorAdapter):
    """Real adapter for TP-Link Omada SDN Controller (OpenAPI v1 and Web API v2)."""

    vendor_name = "omada"

    def __init__(self, config: OmadaConfig, http_client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._base_url = config.url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        # OpenAPI OAuth2 state
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._token_expires_at: float = 0.0
        # Web API v2 state
        self._csrf_token: str | None = None

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    async def _ensure_auth(self) -> dict[str, str]:
        if self._config.auth_mode == "openapi":
            return await self._ensure_openapi_token()
        return await self._ensure_webapi_session()

    async def _ensure_openapi_token(self) -> dict[str, str]:
        now = time.time()
        if self._access_token and now < self._token_expires_at - 60:
            return {"Authorization": f"AccessToken={self._access_token}"}

        if not self._config.client_id or not self._config.client_secret:
            raise ValueError("Omada OpenAPI requires 'client_id' and 'client_secret'")

        # Try refresh_token first if available
        if self._refresh_token:
            try:
                resp = await self._http.post(
                    "/openapi/authorize/token",
                    params={
                        "grant_type": "refresh_token",
                        "client_id": self._config.client_id,
                        "client_secret": self._config.client_secret,
                        "refresh_token": self._refresh_token,
                    },
                )
                data = resp.json()
                if resp.status_code == 200 and data.get("errorCode") == 0:
                    result = data["result"]
                    self._access_token = result["accessToken"]
                    self._refresh_token = result.get("refreshToken", self._refresh_token)
                    expires_in = _parse_int(result.get("expiresIn"), 7200)
                    self._token_expires_at = now + expires_in
                    return {"Authorization": f"AccessToken={self._access_token}"}
            except Exception as exc:
                logger.debug("Omada token refresh failed, requesting fresh token: %s", exc)

        resp = await self._http.post(
            "/openapi/authorize/token",
            params={"grant_type": "client_credentials"},
            json={
                "omadacId": self._config.omadac_id,
                "client_id": self._config.client_id,
                "client_secret": self._config.client_secret,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("errorCode", -1) != 0:
            raise RuntimeError(f"Omada OpenAPI auth error: {data.get('msg') or data}")

        result = data["result"]
        self._access_token = result["accessToken"]
        self._refresh_token = result.get("refreshToken")
        expires_in = _parse_int(result.get("expiresIn"), 7200)
        self._token_expires_at = now + expires_in
        return {"Authorization": f"AccessToken={self._access_token}"}

    async def _ensure_webapi_session(self) -> dict[str, str]:
        if self._csrf_token:
            return {"Csrf-Token": self._csrf_token}
        if not self._config.username or not self._config.password:
            raise ValueError("Omada Web API requires 'username' and 'password'")

        resp = await self._http.post(
            f"/{self._config.omadac_id}/api/v2/login",
            json={"username": self._config.username, "password": self._config.password},
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("errorCode", -1) != 0:
            raise RuntimeError(f"Omada Web API login failed: {data.get('msg') or data}")
        self._csrf_token = str(data["result"]["token"])
        return {"Csrf-Token": self._csrf_token}

    async def _api_get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        headers = await self._ensure_auth()
        resp = await self._http.get(path, params=params, headers=headers)
        if resp.status_code == 401:
            self._access_token = None
            self._csrf_token = None
            headers = await self._ensure_auth()
            resp = await self._http.get(path, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and data.get("errorCode", 0) != 0:
            raise RuntimeError(f"Omada API error on {path}: {data.get('msg') or data}")
        return data.get("result", data) if isinstance(data, dict) else data

    async def _api_post(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        headers = await self._ensure_auth()
        resp = await self._http.post(path, json=payload or {}, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and data.get("errorCode", 0) != 0:
            raise RuntimeError(f"Omada API error on {path}: {data.get('msg') or data}")
        return data.get("result", data) if isinstance(data, dict) else data

    def _site_prefix(self) -> str:
        if self._config.auth_mode == "openapi":
            return f"/openapi/v1/{self._config.omadac_id}/sites/{self._config.site_id}"
        return f"/{self._config.omadac_id}/api/v2/sites/{self._config.site_id}"

    async def _fetch_paginated(self, endpoint: str, page_size: int = 100) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            result = await self._api_get(endpoint, params={"page": page, "pageSize": page_size})
            if isinstance(result, list):
                items.extend(x for x in result if isinstance(x, dict))
                break
            if not isinstance(result, dict):
                break
            batch = result.get("data") or []
            items.extend(x for x in batch if isinstance(x, dict))
            total_rows = _parse_int(result.get("totalRows"), len(items))
            if not batch or len(items) >= total_rows:
                break
            page += 1
        return items

    # ------------------------------------------------------------------
    # Telemetry Polling
    # ------------------------------------------------------------------
    async def poll_all(self) -> list[DeviceSnapshot]:
        if not self._config.enabled:
            return []

        prefix = self._site_prefix()
        devices_raw = await self._fetch_paginated(f"{prefix}/devices", page_size=100)
        clients_raw = await self._fetch_paginated(f"{prefix}/clients", page_size=200)

        # Optional switch port counters & PoE info (OpenAPI v1)
        port_counters_by_mac: dict[str, list[dict[str, Any]]] = {}
        poe_by_mac_port: dict[tuple[str, int], dict[str, Any]] = {}
        if self._config.auth_mode == "openapi":
            try:
                counters = await self._api_get(f"{prefix}/switches/ports/counters")
                if isinstance(counters, list):
                    for item in counters:
                        raw_mac = item.get("switchMac") or item.get("mac")
                        if raw_mac:
                            port_counters_by_mac.setdefault(normalize_mac(str(raw_mac)), []).append(item)
            except Exception as exc:
                logger.debug("Omada switches/ports/counters unavailable: %s", exc)

            try:
                poe_ports = await self._api_get(f"{prefix}/poe-ports")
                poe_list = poe_ports.get("data", poe_ports) if isinstance(poe_ports, dict) else poe_ports
                if isinstance(poe_list, list):
                    for item in poe_list:
                        raw_mac = item.get("mac") or item.get("switchMac")
                        port_idx = _parse_int(item.get("port"))
                        if raw_mac and port_idx > 0:
                            poe_by_mac_port[(normalize_mac(str(raw_mac)), port_idx)] = item
            except Exception as exc:
                logger.debug("Omada poe-ports unavailable: %s", exc)

        # Group clients by AP MAC and by Switch MAC + port
        wireless_by_ap: dict[str, list[dict[str, Any]]] = {}
        wired_by_sw_port: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for cli in clients_raw:
            if cli.get("wireless"):
                ap_mac = cli.get("apMac")
                if ap_mac:
                    try:
                        wireless_by_ap.setdefault(normalize_mac(str(ap_mac)), []).append(cli)
                    except ValueError:
                        pass
            else:
                sw_mac = cli.get("switchMac")
                port_num = _parse_int(cli.get("port"))
                if sw_mac and port_num > 0:
                    try:
                        wired_by_sw_port.setdefault((normalize_mac(str(sw_mac)), port_num), []).append(cli)
                    except ValueError:
                        pass

        # Fetch optional Rogue / Neighbor AP RF environment scan for UniFi scan_table
        rogue_aps_raw: list[dict[str, Any]] = []
        try:
            rogue_res = await self._api_get(f"{prefix}/insight/rogueAps", params={"page": 1, "pageSize": 50})
            if isinstance(rogue_res, dict) and isinstance(rogue_res.get("data"), list):
                rogue_aps_raw = rogue_res["data"]
        except Exception:
            pass
        scan_table: list[NeighborApInfo] = []
        for rap in rogue_aps_raw:
            if not isinstance(rap, dict) or not rap.get("mac"):
                continue
            try:
                rbssid = normalize_mac(str(rap["mac"]))
            except ValueError:
                continue
            ch = _parse_int(rap.get("channel"), 6)
            scan_table.append(
                NeighborApInfo(
                    bssid=rbssid,
                    essid=str(rap.get("ssid") or ""),
                    channel=ch,
                    freq_mhz=2412 + (ch - 1) * 5 if ch <= 14 else 5000 + ch * 5,
                    rssi=_parse_int(rap.get("signalLevel") or rap.get("rssi"), -75),
                    security=str(rap.get("security") or "wpa2").lower(),
                    radio="ng" if ch <= 14 else "na",
                )
            )

        snapshots: list[DeviceSnapshot] = []
        for dev in devices_raw:
            raw_mac = dev.get("mac")
            if not raw_mac:
                continue
            try:
                dev_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue

            if self._config.include_macs and dev_mac not in self._config.include_macs:
                continue
            if dev_mac in self._config.exclude_macs:
                continue

            # Skip disconnected devices (Omada status: 14=connected, 1=connected depending on version)
            status_cat = dev.get("statusCategory")
            if status_cat is not None and _parse_int(status_cat) == 0:
                continue

            dev_type = str(dev.get("type") or "").lower()
            raw_model = str(dev.get("model") or "")
            sw_profile = match_switch_profile(raw_model)
            ap_profile = match_ap_profile(raw_model)

            if dev_type in ("ap", "eap"):
                role = DeviceRole.AP
                unifi_model = ap_profile.unifi_model if ap_profile else self._config.ap_model
            elif dev_type == "switch":
                role = DeviceRole.SWITCH
                unifi_model = sw_profile.unifi_model if sw_profile else self._config.switch_model
            elif dev_type in ("gateway", "router"):
                role = DeviceRole.GATEWAY
                unifi_model = self._config.gateway_model
            else:
                role = DeviceRole.SWITCH
                unifi_model = sw_profile.unifi_model if sw_profile else self._config.switch_model

            cpu_pct = _parse_float(dev.get("cpuUtil"))
            mem_pct = _parse_float(dev.get("memUtil"))
            uptime_sec = _parse_int(dev.get("uptimeLong") or dev.get("uptime"), 1)
            ip_addr = str(dev.get("ip") or "")
            name = str(dev.get("name") or dev.get("model") or dev_mac)
            fw_ver = str(dev.get("firmwareVersion") or dev.get("version") or "Omada")

            ports: list[PortInfo] = []
            vaps: list[VapInfo] = []

            if role == DeviceRole.SWITCH:
                ports = self._build_switch_ports(
                    dev_mac,
                    dev,
                    port_counters_by_mac.get(dev_mac, []),
                    poe_by_mac_port,
                    wired_by_sw_port,
                    sw_profile=sw_profile,
                )
            elif role == DeviceRole.AP:
                vaps = self._build_ap_vaps(dev_mac, wireless_by_ap.get(dev_mac, []), dev=dev)

            dev_temp = _parse_float(dev.get("temp") or dev.get("temperature")) if (dev.get("temp") is not None or dev.get("temperature") is not None) else None
            dev_fan = _parse_int(dev.get("fanLevel")) if dev.get("fanLevel") is not None else None

            uplink_speed = ap_profile.uplink_speed_mbps if ap_profile else 1000

            # Extract real uplink topology metadata from Omada device payload
            uplink_info: UplinkInfo | None = None
            lldp_neighbors: list[LldpNeighbor] = []
            uplink_obj = dev.get("uplink") if isinstance(dev.get("uplink"), dict) else {}
            raw_up_mac = (
                dev.get("uplinkDeviceMac")
                or dev.get("uplinkMac")
                or uplink_obj.get("mac")
                or uplink_obj.get("uplinkMac")
            )
            if raw_up_mac:
                try:
                    up_mac = normalize_mac(str(raw_up_mac))
                    if up_mac != dev_mac:
                        raw_remote_port = (
                            dev.get("uplinkPort")
                            or dev.get("uplinkPortIdx")
                            or uplink_obj.get("port")
                        )
                        remote_port = _parse_int(raw_remote_port) or None
                        local_up_port = next((p.port_idx for p in ports if p.is_uplink), 1 if role == DeviceRole.AP else None)
                        up_speed = _omada_speed_mbps(
                            dev.get("uplinkSpeed") or uplink_obj.get("linkSpeed") or uplink_speed
                        )
                        uplink_info = UplinkInfo(
                            uplink_mac=up_mac,
                            uplink_remote_port=remote_port,
                            local_port_idx=local_up_port,
                            speed_mbps=up_speed or uplink_speed,
                            full_duplex=True,
                            type="wire",
                            up=True,
                        )
                        up_name = str(dev.get("uplinkName") or uplink_obj.get("name") or "")
                        lldp_neighbors.append(
                            LldpNeighbor(
                                local_port_idx=local_up_port or 1,
                                local_port_name=f"Port {local_up_port}" if local_up_port else "eth0",
                                chassis_id=up_mac,
                                port_id=str(remote_port or 1),
                                port_desc=up_name,
                                system_name=up_name,
                                is_wired=True,
                            )
                        )
                except ValueError:
                    pass

            snapshots.append(
                DeviceSnapshot(
                    vendor=self.vendor_name,
                    device_id=f"omada:{dev_mac}",
                    mac=dev_mac,
                    name=name,
                    ip=ip_addr,
                    role=role,
                    unifi_model=unifi_model,
                    firmware_version=fw_ver,
                    uptime_seconds=max(1, uptime_sec),
                    serial=str(dev.get("sn") or dev.get("serialNumber") or ""),
                    sys_stats=SystemStats(
                        cpu_pct=cpu_pct,
                        mem_pct=mem_pct,
                        loadavg_1=cpu_pct / 100.0,
                        loadavg_5=cpu_pct / 100.0,
                        loadavg_15=cpu_pct / 100.0,
                        temperature_c=dev_temp,
                        fan_level=dev_fan,
                    ),
                    interfaces=[
                        InterfaceInfo(
                            name="eth0",
                            mac=dev_mac,
                            ip=ip_addr,
                            up=True,
                            speed_mbps=uplink_speed,
                            full_duplex=True,
                            rx_bytes=_parse_int(dev.get("download")),
                            tx_bytes=_parse_int(dev.get("upload")),
                        )
                    ],
                    ports=ports,
                    vaps=vaps,
                    lldp_neighbors=lldp_neighbors,
                    uplink=uplink_info,
                    scan_table=scan_table if role == DeviceRole.AP else [],
                )
            )

        return snapshots

    def _build_switch_ports(
        self,
        dev_mac: str,
        dev: dict[str, Any],
        counters: list[dict[str, Any]],
        poe_by_mac_port: dict[tuple[str, int], dict[str, Any]],
        wired_by_sw_port: dict[tuple[str, int], list[dict[str, Any]]],
        *,
        sw_profile: Any = None,
    ) -> list[PortInfo]:
        raw_ports = dev.get("portList") or counters or []
        spec_by_idx = {s.port_idx: s for s in sw_profile.ports} if sw_profile else {}
        ports: list[PortInfo] = []
        for idx, p in enumerate(raw_ports, start=1):
            if not isinstance(p, dict):
                continue
            port_idx = _parse_int(p.get("port"), idx)
            spec = spec_by_idx.get(port_idx)
            poe_info = poe_by_mac_port.get((dev_mac, port_idx), {})
            link_status = p.get("linkStatus")
            is_up = bool(link_status == 1 or link_status is True or p.get("up") is True)
            speed_mbps = _omada_speed_mbps(p.get("linkSpeed") or p.get("speed"))
            poe_capable = spec.poe_capable if spec is not None else bool(poe_info or "poe" in p)
            poe_enable = poe_capable and bool(p.get("poe") or poe_info.get("poeMode") == 1 or poe_info.get("poeStatus") == 1)
            poe_power = _parse_float(poe_info.get("power") or p.get("poePower"))

            mac_table = []
            for cli in wired_by_sw_port.get((dev_mac, port_idx), []):
                c_mac = cli.get("mac")
                if c_mac:
                    try:
                        mac_table.append(
                            {
                                "mac": normalize_mac(str(c_mac)),
                                "ip": str(cli.get("ip") or ""),
                                "hostname": str(cli.get("hostName") or cli.get("name") or ""),
                                "vlan": _parse_int(cli.get("vid"), 1),
                                "rx_bytes": _parse_int(cli.get("trafficDown")),
                                "tx_bytes": _parse_int(cli.get("trafficUp")),
                            }
                        )
                    except ValueError:
                        pass

            sfp_vendor = str(p.get("sfpVendor") or p.get("vendorName") or "").strip()
            sfp_part = str(p.get("sfpPartNumber") or p.get("partNumber") or "").strip()
            sfp_serial = str(p.get("sfpSerialNumber") or p.get("serialNumber") or "").strip()
            sfp_info: SfpInfo | None = None
            if sfp_vendor or sfp_part or sfp_serial:
                sfp_info = SfpInfo(
                    present=True,
                    vendor=sfp_vendor,
                    part_number=sfp_part,
                    serial=sfp_serial,
                    compliance=str(p.get("sfpType") or ("SFP+" if speed_mbps >= 10000 else "SFP")),
                    temperature_c=_parse_float(p.get("sfpTemperature")) if p.get("sfpTemperature") is not None else None,
                    rx_power_dbm=_parse_float(p.get("sfpRxPower")) if p.get("sfpRxPower") is not None else None,
                    tx_power_dbm=_parse_float(p.get("sfpTxPower")) if p.get("sfpTxPower") is not None else None,
                )

            pvid_val = _parse_int(p.get("nativeNetworkId") or p.get("pvid") or p.get("vid")) or None
            media = (
                spec.media
                if spec is not None
                else ("SFP+" if speed_mbps >= 10000 else ("SFP" if p.get("type") == 2 or sfp_info else "GE"))
            )
            ports.append(
                PortInfo(
                    port_idx=port_idx,
                    name=str(p.get("name") or (spec.label if spec else f"Port {port_idx}")),
                    up=is_up,
                    enable=not bool(p.get("disable", False)),
                    speed_mbps=speed_mbps if is_up else 0,
                    full_duplex=p.get("duplex", 2) != 1,
                    is_uplink=bool(p.get("isUplink") or p.get("uplink")),
                    media=media,
                    rx_bytes=_parse_int(p.get("rx") or p.get("rxBytes")),
                    tx_bytes=_parse_int(p.get("tx") or p.get("txBytes")),
                    rx_packets=_parse_int(p.get("rxPkt") or p.get("rxPackets")),
                    tx_packets=_parse_int(p.get("txPkt") or p.get("txPackets")),
                    rx_broadcast=_parse_int(p.get("rxBroadcast") or p.get("rxBcast")),
                    rx_multicast=_parse_int(p.get("rxMulticast") or p.get("rxMcast")),
                    poe_capable=poe_capable,
                    poe_enable=poe_enable,
                    poe_power_w=poe_power,
                    poe_voltage_v=_parse_float(poe_info.get("voltage")),
                    poe_current_ma=_parse_float(poe_info.get("current")),
                    pvid=pvid_val,
                    port_profile=str(p.get("profileName") or ""),
                    stp_state="blocking" if str(p.get("stpStatus") or "").lower() in ("blocking", "discarding") else ("forwarding" if is_up else "disabled"),
                    isolation=bool(p.get("portIsolation") or p.get("isolation")),
                    sfp=sfp_info,
                    mac_table=mac_table,
                )
            )
        # Resolve LAG groups (lagId -> leader agg_port_idx)
        lag_leader: dict[str, int] = {}
        for idx, p in enumerate(raw_ports, start=1):
            if not isinstance(p, dict):
                continue
            lag_id = p.get("lagId")
            if lag_id:
                key = str(lag_id)
                port_idx = _parse_int(p.get("port"), idx)
                leader = lag_leader.setdefault(key, port_idx)
                for po in ports:
                    if po.port_idx == port_idx:
                        po.agg_port_idx = leader
        return ports

    def _build_ap_vaps(
        self,
        ap_mac: str,
        clients: list[dict[str, Any]],
        *,
        dev: dict[str, Any] | None = None,
    ) -> list[VapInfo]:
        dev_obj = dev or {}
        # Extract real per-radio RF utilization / interference / retries from Omada AP details
        radio_rf: dict[str, dict[str, Any]] = {}
        for radio_key, field_names in (
            ("ng", ("wp2g", "radioTraffic2g", "rf2g")),
            ("na", ("wp5g", "radioTraffic5g", "rf5g")),
            ("6e", ("wp6g", "radioTraffic6g", "rf6g")),
        ):
            for fname in field_names:
                block = dev_obj.get(fname)
                if isinstance(block, dict):
                    radio_rf[radio_key] = block
                    break

        def _apply_rf(vap: VapInfo) -> None:
            rf = radio_rf.get(vap.radio) or {}
            cu_tot = rf.get("channelUtil") if rf.get("channelUtil") is not None else rf.get("utilization")
            if cu_tot is None and dev_obj.get("channelUtil") is not None:
                cu_tot = dev_obj.get("channelUtil")
            if cu_tot is not None:
                vap.cu_total = max(0, min(100, _parse_int(cu_tot)))
            if rf.get("txUtilization") is not None or rf.get("txUtil") is not None:
                vap.cu_self_tx = max(0, min(100, _parse_int(rf.get("txUtilization") or rf.get("txUtil"))))
            if rf.get("rxUtilization") is not None or rf.get("rxUtil") is not None:
                vap.cu_self_rx = max(0, min(100, _parse_int(rf.get("rxUtilization") or rf.get("rxUtil"))))
            if rf.get("txRetries") is not None:
                vap.tx_retries = _parse_int(rf.get("txRetries"))
            if rf.get("noise") is not None:
                vap.noise_dbm = _parse_int(rf.get("noise"), -95)
            cw = rf.get("channelWidth") or rf.get("bandWidth")
            if cw is not None:
                cw_int = _parse_int(str(cw).replace("MHz", "").replace("HT", "").strip())
                if cw_int in (20, 40, 80, 160, 320):
                    vap.channel_width_mhz = cw_int
            sat = dev_obj.get("satisfaction") or rf.get("satisfaction")
            if sat is not None:
                vap.satisfaction = max(0, min(100, _parse_int(sat)))

        vaps_map: dict[tuple[str, str], VapInfo] = {}
        for cli in clients:
            raw_mac = cli.get("mac")
            if not raw_mac:
                continue
            try:
                sta_mac = normalize_mac(str(raw_mac))
            except ValueError:
                continue

            ssid = str(cli.get("ssid") or "Omada-WLAN")
            radio = _omada_radio_name(cli.get("radioId"))
            channel = _parse_int(cli.get("channel"), 36 if radio != "ng" else 6)
            key = (ssid, radio)
            if key not in vaps_map:
                vaps_map[key] = VapInfo(
                    essid=ssid,
                    bssid=ap_mac,
                    radio=radio,
                    channel=channel,
                    is_guest=bool(cli.get("guest", False)),
                    up=True,
                )

            signal = _parse_int(cli.get("signalLevel") or cli.get("rssi"), -65)
            rssi = max(1, signal + 95) if signal < 0 else signal
            sta = StationInfo(
                mac=sta_mac,
                ip=str(cli.get("ip") or ""),
                hostname=str(cli.get("hostName") or cli.get("name") or ""),
                signal_dbm=signal if signal < 0 else signal - 95,
                rssi=rssi,
                rx_bytes=_parse_int(cli.get("trafficDown")),
                tx_bytes=_parse_int(cli.get("trafficUp")),
                rx_packets=_parse_int(cli.get("packetsDown") or cli.get("rxPackets")),
                tx_packets=_parse_int(cli.get("packetsUp") or cli.get("txPackets")),
                rx_rate_kbps=_parse_int(cli.get("rxRate")),
                tx_rate_kbps=_parse_int(cli.get("txRate")),
                uptime=_parse_int(cli.get("uptime")),
                vlan=_parse_int(cli.get("vid")) or None,
                authorized=bool(cli.get("authStatus", 1) != 0),
            )
            vap = vaps_map[key]
            vap.stations.append(sta)
            vap.rx_bytes += sta.rx_bytes
            vap.tx_bytes += sta.tx_bytes

        if not vaps_map:
            default_vap = VapInfo(essid="Omada-AP", bssid=ap_mac, radio="na", channel=36, up=True)
            _apply_rf(default_vap)
            return [default_vap]
        for v in vaps_map.values():
            _apply_rf(v)
        return list(vaps_map.values())

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    async def reboot_device(self, device: DeviceSnapshot) -> bool:
        omada_mac = _to_omada_mac(device.mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/devices/{omada_mac}/reboot"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/devices/{omada_mac}/reboot"
        )
        logger.warning("Executing real reboot on Omada device %s (%s)", device.name, omada_mac)
        await self._api_post(path)
        return True

    async def kick_client(self, device: DeviceSnapshot, client_mac: str) -> bool:
        omada_mac = _to_omada_mac(client_mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/clients/{omada_mac}/reconnect"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/clients/{omada_mac}/reconnect"
        )
        await self._api_post(path)
        logger.info("Reconnected/kicked client %s on Omada", omada_mac)
        return True

    async def block_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        omada_mac = _to_omada_mac(client_mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/clients/{omada_mac}/block"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/clients/{omada_mac}/block"
        )
        await self._api_post(path)
        logger.info("Blocked client %s on Omada", omada_mac)
        return True

    async def unblock_client(
        self, device: DeviceSnapshot, client_mac: str, client_ip: str | None = None
    ) -> bool:
        omada_mac = _to_omada_mac(client_mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/clients/{omada_mac}/unblock"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/clients/{omada_mac}/unblock"
        )
        await self._api_post(path)
        logger.info("Unblocked client %s on Omada", omada_mac)
        return True

    async def apply_switch_port_config(
        self,
        switch_mac: str,
        port_idx: int,
        *,
        name: str,
        poe_enable: bool,
        profile_id: str | None = None,
        disable: bool = False,
    ) -> dict[str, Any]:
        """Push real port settings (name, PoE, disable, optional profileId) to an Omada switch port."""
        omada_mac = _to_omada_mac(switch_mac)
        prefix = self._site_prefix()
        headers = await self._ensure_auth()
        payload: dict[str, Any] = {
            "name": name,
            "disable": disable,
            "poeMode": 1 if poe_enable else 0,
        }
        if profile_id:
            payload["profileId"] = profile_id
        path = (
            f"{prefix}/switches/{omada_mac}/ports/{port_idx}"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/switches/{omada_mac}/ports/{port_idx}"
        )
        resp = await self._http.put(path, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and data.get("errorCode", 0) != 0:
            raise RuntimeError(f"Omada port config failed: {data.get('msg') or data}")
        return data.get("result", data) if isinstance(data, dict) else {"ok": True}

    async def set_port_poe(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        """Toggle PoE output on an Omada switch port directly via Omada API."""
        port_name = next((p.name for p in device.ports if p.port_idx == port_idx), f"Port {port_idx}")
        await self.apply_switch_port_config(
            device.mac,
            port_idx,
            name=port_name,
            poe_enable=enabled,
        )
        return True

    async def power_cycle_port(self, device: DeviceSnapshot, port_idx: int) -> bool:
        """Real PoE power-cycle on an Omada switch port (disable PoE -> 3s -> re-enable PoE)."""
        port_name = next((p.name for p in device.ports if p.port_idx == port_idx), f"Port {port_idx}")
        logger.warning("Power-cycling PoE port %d on Omada switch %s", port_idx, device.name)
        await self.apply_switch_port_config(device.mac, port_idx, name=port_name, poe_enable=False)
        await asyncio.sleep(3.0)
        await self.apply_switch_port_config(device.mac, port_idx, name=port_name, poe_enable=True)
        return True

    async def set_port_enabled(self, device: DeviceSnapshot, port_idx: int, enabled: bool) -> bool:
        """Enable or disable a port on an Omada switch directly via Omada API."""
        port = next((p for p in device.ports if p.port_idx == port_idx), None)
        port_name = port.name if port else f"Port {port_idx}"
        poe_en = port.poe_enable if port else False
        await self.apply_switch_port_config(
            device.mac,
            port_idx,
            name=port_name,
            poe_enable=poe_en,
            disable=not enabled,
        )
        return True

    async def set_port_vlan(
        self,
        device: DeviceSnapshot,
        port_idx: int,
        *,
        pvid: int | None,
        tagged_vlans: list[int] | None = None,
    ) -> bool:
        """Resolve matching Omada LAN port profile for PVID and apply it to the switch port."""
        if pvid is None:
            return False
        prefix = self._site_prefix()
        profiles_raw = await self._api_get(f"{prefix}/setting/lan/profileSummary", params={"page": 1, "pageSize": 100})
        rows = profiles_raw.get("data", []) if isinstance(profiles_raw, dict) else (profiles_raw if isinstance(profiles_raw, list) else [])
        matched_id: str | None = None
        for prof in rows:
            if not isinstance(prof, dict):
                continue
            if _parse_int(prof.get("nativeNetworkVlan") or prof.get("vlan") or prof.get("pvid")) == pvid:
                matched_id = str(prof.get("id") or prof.get("profileId") or "")
                if matched_id:
                    break
        if not matched_id:
            logger.warning("No Omada LAN port profile found for PVID %d on %s", pvid, device.name)
            return False
        port = next((p for p in device.ports if p.port_idx == port_idx), None)
        await self.apply_switch_port_config(
            device.mac,
            port_idx,
            name=port.name if port else f"Port {port_idx}",
            poe_enable=port.poe_enable if port else False,
            profile_id=matched_id,
        )
        return True

    async def set_locate(self, device: DeviceSnapshot, enabled: bool) -> bool:
        """Blink device status LED on an Omada AP or Switch."""
        omada_mac = _to_omada_mac(device.mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/devices/{omada_mac}/locate"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/devices/{omada_mac}/locate"
        )
        await self._api_post(path, {"enable": enabled})
        logger.info("Set Omada locate=%s on %s (%s)", enabled, device.name, omada_mac)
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
        """Apply or clear a per-client rate limit via Omada Controller API."""
        omada_mac = _to_omada_mac(client_mac)
        prefix = self._site_prefix()
        headers = await self._ensure_auth()
        enable = bool(down_kbps or up_kbps)
        payload = {
            "rateLimit": {
                "enable": enable,
                "downLimit": int(down_kbps or 0),
                "upLimit": int(up_kbps or 0),
                "downLimitEnable": bool(down_kbps),
                "upLimitEnable": bool(up_kbps),
            }
        }
        path = f"{prefix}/clients/{omada_mac}"
        resp = await self._http.patch(path, json=payload, headers=headers)
        resp.raise_for_status()
        logger.info("Set Omada client %s rateLimit=%s", omada_mac, payload["rateLimit"])
        return True

    async def check_update(self, device: DeviceSnapshot) -> UpdateStatus:
        """Query live Omada device status for firmware upgrade availability."""
        omada_mac = _to_omada_mac(device.mac)
        prefix = self._site_prefix()
        raw = await self._api_get(f"{prefix}/devices/{omada_mac}")
        info = raw if isinstance(raw, dict) else {}
        available = bool(info.get("needUpgrade"))
        latest = str(info.get("latestFirmwareVersion") or info.get("firmwareVersion") or "")
        upgrading = _parse_int(info.get("status")) in (17, 18)
        return UpdateStatus(
            available=available,
            current_version=device.firmware_version,
            latest_version=latest,
            upgrading=upgrading,
        )

    async def start_update(self, device: DeviceSnapshot) -> bool:
        omada_mac = _to_omada_mac(device.mac)
        prefix = self._site_prefix()
        path = (
            f"{prefix}/devices/{omada_mac}/start-online-upgrade"
            if self._config.auth_mode == "openapi"
            else f"{prefix}/cmd/devices/{omada_mac}/onlineUpgrade"
        )
        logger.warning("Executing real Omada online upgrade on %s (%s)", device.name, omada_mac)
        await self._api_post(path)
        return True

    async def set_ap_radio(
        self,
        device: DeviceSnapshot,
        *,
        radio: str,
        channel: int | None = None,
        tx_power_dbm: int | None = None,
    ) -> bool:
        """Push AP radio channel / TX-power override to an Omada EAP."""
        omada_mac = _to_omada_mac(device.mac)
        prefix = self._site_prefix()
        headers = await self._ensure_auth()
        key = {"ng": "radioSetting2g", "na": "radioSetting5g", "6e": "radioSetting6g"}.get(radio, "radioSetting5g")
        radio_cfg: dict[str, Any] = {}
        if channel is not None:
            radio_cfg["channel"] = int(channel)
        if tx_power_dbm is not None:
            radio_cfg["txPowerLevel"] = 3  # custom
            radio_cfg["txPower"] = int(tx_power_dbm)
        if not radio_cfg:
            return False
        resp = await self._http.patch(f"{prefix}/aps/{omada_mac}", json={key: radio_cfg}, headers=headers)
        resp.raise_for_status()
        logger.info("Updated Omada AP %s %s=%s", device.name, key, radio_cfg)
        return True
