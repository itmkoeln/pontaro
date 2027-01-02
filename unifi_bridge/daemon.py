"""Async multi-vendor bridge daemon coordinating vendor polling and UniFi Inform loops."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from unifi_bridge.adapters.base import DeviceSnapshot, VendorAdapter
from unifi_bridge.adapters.fritzbox import FritzboxAdapter
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.adapters.omada import OmadaAdapter
from unifi_bridge.adapters.opnsense import OpnsenseAdapter
from unifi_bridge.adapters.pfsense import PfsenseAdapter
from unifi_bridge.config import BridgeConfig, normalize_mac, save_runtime_config
from unifi_bridge.db import Database
from unifi_bridge.protocol.client import ControllerCommand, UnifiInformClient
from unifi_bridge.protocol.controller_api import UnifiControllerApiClient
from unifi_bridge.protocol.state import StateStore
from unifi_bridge.topology import correlate_topology

logger = logging.getLogger(__name__)


@dataclass
class ManagedAdapter:
    name: str
    adapter: VendorAdapter
    poll_interval: int


class BridgeDaemon:
    """Runs concurrent polling + UniFi Inform loops for all configured vendor adapters."""

    def __init__(self, config: BridgeConfig, database: Database | None = None) -> None:
        self.config = config
        self.database = database
        self.state_store = StateStore(config.state_file)
        self.inform_client = UnifiInformClient(config.unifi, self.state_store)
        self._adapters: list[ManagedAdapter] = []
        self._snapshots: dict[str, DeviceSnapshot] = {}
        self._owner_by_mac: dict[str, VendorAdapter] = {}
        self._adapter_errors: dict[str, str] = {}
        self._client_counters: dict[tuple[str, str], tuple[float, int, int]] = {}
        self._port_counters: dict[tuple[str, int], tuple[float, int, int, int, int]] = {}
        self._locating_macs: set[str] = set()
        self._alert_last_sent: dict[str, float] = {}
        self._adapter_failures: dict[str, int] = {}
        self._known_macs: set[str] = set(self.state_store.all_states().keys())
        self._last_auto_backup_ts: float = 0.0
        self._last_fw_learn_ts: float = 0.0
        self._wan_failover_active: dict[str, bool] = {}
        self._stop_event = asyncio.Event()
        self._sync_event = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []
        self._reload_lock = asyncio.Lock()
        self._build_adapters()

    async def _log_db_event(
        self,
        event_type: str,
        message: str,
        *,
        level: str = "INFO",
        vendor: str = "system",
        device_mac: str = "",
    ) -> None:
        if self.database is None:
            return
        try:
            await self.database.log_event(
                event_type, message, level=level, vendor=vendor, device_mac=device_mac
            )
        except Exception as exc:
            logger.debug("Failed to write audit event to DB: %s", exc)

    def is_device_enabled(self, mac: str) -> bool:
        return mac.lower() not in self.config.disabled_macs

    async def set_device_enabled(self, mac: str, enabled: bool) -> bool:
        norm = normalize_mac(mac)
        disabled = set(self.config.disabled_macs)
        if enabled:
            disabled.discard(norm)
        else:
            disabled.add(norm)
        self.config = self.config.model_copy(update={"disabled_macs": sorted(disabled)})
        save_runtime_config(self.config)
        if self.database is not None:
            await self.database.save_config(self.config)
            snap = self._snapshots.get(norm)
            if snap is not None:
                await self.database.upsert_snapshot(snap, communicating=enabled)
        await self._log_db_event(
            "device_toggle",
            f"UniFi communication {'enabled' if enabled else 'paused'} for {norm}",
            vendor=self._snapshots[norm].vendor if norm in self._snapshots else "system",
            device_mac=norm,
        )
        if enabled and norm in self._snapshots and norm in self._owner_by_mac:
            await self._inform_device(self._snapshots[norm], self._owner_by_mac[norm])
        return enabled

    async def reload_config(self, new_config: BridgeConfig) -> None:
        """Persist and hot-reload adapters and UniFi Inform client without restarting the container."""
        async with self._reload_lock:
            save_runtime_config(new_config)
            if self.database is not None:
                await self.database.save_config(new_config)
            # Stop current loops and close existing HTTP clients
            self._stop_event.set()
            for task in self._tasks:
                task.cancel()
            if self._tasks:
                await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()
            for managed in self._adapters:
                await managed.adapter.close()
            await self.inform_client.close()

            # Rebuild with new config (preserve learned UniFi target firmware versions across hot-reloads!)
            prev_learned_fw = dict(self.inform_client.learned_model_versions)
            self.config = new_config
            self.state_store = StateStore(new_config.state_file)
            self.inform_client = UnifiInformClient(new_config.unifi, self.state_store)
            self.inform_client.learned_model_versions.update(prev_learned_fw)
            self._adapters.clear()
            self._snapshots.clear()
            self._owner_by_mac.clear()
            self._adapter_errors.clear()
            self._adapter_failures.clear()
            self._client_counters.clear()
            self._port_counters.clear()
            self._alert_last_sent.clear()
            self.create_auto_backup(reason="config_reload")
            self._stop_event = asyncio.Event()
            self._build_adapters()
            await self.start()
            await self._log_db_event(
                "config_reloaded",
                f"Configuration saved and hot-reloaded ({len(self._adapters)} adapter(s))",
            )
            logger.info("UniFi Bridge hot-reloaded configuration successfully")

    def _build_adapters(self) -> None:
        if self.config.opnsense and self.config.opnsense.enabled:
            self._adapters.append(
                ManagedAdapter(
                    name=f"opnsense:{self.config.opnsense.name}",
                    adapter=OpnsenseAdapter(self.config.opnsense),
                    poll_interval=self.config.opnsense.poll_interval_seconds,
                )
            )
        if self.config.pfsense and self.config.pfsense.enabled:
            self._adapters.append(
                ManagedAdapter(
                    name=f"pfsense:{self.config.pfsense.name}",
                    adapter=PfsenseAdapter(self.config.pfsense),
                    poll_interval=self.config.pfsense.poll_interval_seconds,
                )
            )
        if self.config.omada and self.config.omada.enabled:
            self._adapters.append(
                ManagedAdapter(
                    name=f"omada:{self.config.omada.name}",
                    adapter=OmadaAdapter(self.config.omada),
                    poll_interval=self.config.omada.poll_interval_seconds,
                )
            )
        for mt_cfg in self.config.mikrotik:
            self._adapters.append(
                ManagedAdapter(
                    name=f"mikrotik:{mt_cfg.name}",
                    adapter=MikrotikAdapter(mt_cfg),
                    poll_interval=mt_cfg.poll_interval_seconds,
                )
            )
        for fb_cfg in self.config.fritzbox:
            self._adapters.append(
                ManagedAdapter(
                    name=f"fritzbox:{fb_cfg.name}",
                    adapter=FritzboxAdapter(fb_cfg),
                    poll_interval=fb_cfg.poll_interval_seconds,
                )
            )

    async def start(self) -> None:
        if self.database is not None:
            try:
                db_states = await self.database.load_all_states()
                for mac, st in db_states.items():
                    self.state_store._devices[mac] = st
            except Exception as exc:
                logger.warning("Could not hydrate adoption states from DB: %s", exc)
        if not self._adapters:
            logger.warning("No vendor adapters enabled in configuration")
        self.create_auto_backup(reason="startup")
        for managed in self._adapters:
            task = asyncio.create_task(self._adapter_loop(managed), name=managed.name)
            self._tasks.append(task)
        await self._log_db_event(
            "daemon_started",
            f"UniFi Bridge started with {len(self._adapters)} adapter(s) targeting {self.config.unifi.inform_url}",
        )
        logger.info(
            "UniFi Bridge started with %d adapter(s) targeting %s",
            len(self._adapters),
            self.config.unifi.inform_url,
        )

    async def stop(self) -> None:
        self._stop_event.set()
        self._sync_event.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        for managed in self._adapters:
            await managed.adapter.close()
        await self.inform_client.close()
        logger.info("UniFi Bridge stopped cleanly")

    async def trigger_sync(self) -> int:
        """Immediately poll all adapters and send UniFi Inform packets (never aborts remaining adapters on error)."""
        total = 0
        for managed in self._adapters:
            try:
                total += await self._sync_adapter_once(managed)
            except Exception as exc:
                logger.error("Manual sync failed for %s: %s", managed.name, exc)
        return total

    async def _adapter_loop(self, managed: ManagedAdapter) -> None:
        while not self._stop_event.is_set():
            try:
                await self._sync_adapter_once(managed)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("Adapter %s cycle failed: %s", managed.name, exc, exc_info=True)

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=managed.poll_interval)
            except asyncio.TimeoutError:
                pass

    def _backup_dir(self) -> Path:
        return Path(self.config.state_file).parent / "backups"

    def create_auto_backup(self, *, reason: str = "scheduled") -> Path | None:
        """Write an atomic rotating JSON snapshot of config + UniFi adoption states (mgmt.authkey)."""
        keep = self.config.unifi.auto_backup_keep
        if keep <= 0:
            return None
        try:
            bdir = self._backup_dir()
            bdir.mkdir(parents=True, exist_ok=True)
            ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
            target = bdir / f"pontaro-auto-{ts}.json"
            states = {
                mac: {
                    "mac": st.mac,
                    "authkey": st.authkey,
                    "adopted": st.adopted,
                    "cfgversion": st.cfgversion,
                    "bootid": st.bootid,
                    "inform_url": st.inform_url,
                }
                for mac, st in self.state_store.all_states().items()
            }
            bundle = {
                "reason": reason,
                "exported_at": int(time.time()),
                "config": self.config.model_dump(mode="json"),
                "adoption_states": states,
            }
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
            os.replace(tmp, target)
            self._last_auto_backup_ts = time.time()

            # Rotate older automatic backups
            existing = sorted(bdir.glob("pontaro-auto-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in existing[keep:]:
                try:
                    old.unlink()
                except OSError:
                    pass
            return target
        except Exception as exc:
            logger.warning("Auto-backup failed (%s): %s", reason, exc)
            return None

    def list_auto_backups(self) -> list[dict[str, Any]]:
        bdir = self._backup_dir()
        if not bdir.exists():
            return []
        items: list[dict[str, Any]] = []
        for p in sorted(bdir.glob("pontaro-auto-*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
            try:
                st = p.stat()
                items.append(
                    {
                        "filename": p.name,
                        "size_bytes": st.st_size,
                        "modified_at": int(st.st_mtime),
                    }
                )
            except OSError:
                continue
        return items

    async def refresh_unifi_target_versions(self) -> dict[str, str]:
        """Auto-learn expected firmware versions per model directly from UniFi Controller stat/device."""
        u = self.config.unifi
        if not u.align_unifi_firmware_version or not (u.api_key or (u.username and u.password)):
            return self.inform_client.learned_model_versions
        api = UnifiControllerApiClient(u)
        try:
            devices = await api.list_devices()
            for dev in devices:
                if not isinstance(dev, dict):
                    continue
                model = str(dev.get("model") or "").strip()
                target_fw = str(dev.get("upgrade_to_firmware") or "").strip()
                if not target_fw and not dev.get("upgradable"):
                    target_fw = str(dev.get("version") or "").strip()
                if model and target_fw:
                    self.inform_client.learned_model_versions[model] = target_fw
            self._last_fw_learn_ts = time.time()
        except Exception as exc:
            logger.debug("Could not auto-learn UniFi target firmware versions: %s", exc)
        finally:
            await api.close()
        return self.inform_client.learned_model_versions

    async def _sync_adapter_once(self, managed: ManagedAdapter) -> int:
        # Daily automatic backup check
        if self.config.unifi.auto_backup_keep > 0 and (time.time() - self._last_auto_backup_ts) >= 86400.0:
            self.create_auto_backup(reason="daily")
        # Periodically auto-learn latest UniFi firmware target versions from stat/device (every 10 min)
        if self.config.unifi.align_unifi_firmware_version and (time.time() - self._last_fw_learn_ts) >= 600.0:
            await self.refresh_unifi_target_versions()

        try:
            snapshots = await managed.adapter.poll_all()
            self._adapter_errors.pop(managed.name, None)
            self._adapter_failures[managed.name] = 0
        except Exception as exc:
            failures = self._adapter_failures.get(managed.name, 0) + 1
            self._adapter_failures[managed.name] = failures
            self._adapter_errors[managed.name] = str(exc)
            grace = self.config.unifi.poll_grace_failures
            cached_snaps = [
                snap
                for mac, snap in self._snapshots.items()
                if self._owner_by_mac.get(mac) is managed.adapter
            ]
            if failures <= grace and cached_snaps:
                logger.warning(
                    "Adapter %s transient failure %d/%d (grace-period active, sending heartbeat informs): %s",
                    managed.name,
                    failures,
                    grace,
                    exc,
                )
                for snap in cached_snaps:
                    # Zero delta rates during grace-period so UniFi shows no stale traffic spikes
                    for iface in snap.interfaces:
                        iface.rx_bytes_r = 0.0
                        iface.tx_bytes_r = 0.0
                    for port in snap.ports:
                        port.rx_bytes_r = 0.0
                        port.tx_bytes_r = 0.0
                        port.rx_packets_r = 0.0
                        port.tx_packets_r = 0.0
                    for vap in snap.vaps:
                        for sta in vap.stations:
                            sta.rx_bytes_r = 0.0
                            sta.tx_bytes_r = 0.0
                    if self.is_device_enabled(snap.mac):
                        await self._inform_device(snap, managed.adapter)
                return len(cached_snaps)

            await self.dispatch_alert(
                "adapter_offline",
                f"Adapter {managed.name} nach {failures} Fehlversuchen offline: {exc}",
                level="ERROR",
                vendor=managed.name.split(":")[0],
            )
            raise
        seen_macs = {snap.mac for snap in snapshots}
        # Staged Rollout: newly discovered (unadopted) devices start paused until enabled 1-by-1
        if self.config.unifi.staged_rollout:
            adopted_states = self.state_store.all_states()
            newly_paused: list[str] = []
            for snap in snapshots:
                if snap.mac not in self._known_macs:
                    self._known_macs.add(snap.mac)
                    st = adopted_states.get(snap.mac)
                    if not (st and st.adopted) and snap.mac not in self.config.disabled_macs:
                        newly_paused.append(snap.mac)
            if newly_paused:
                disabled = sorted(set(self.config.disabled_macs) | set(newly_paused))
                self.config = self.config.model_copy(update={"disabled_macs": disabled})
                save_runtime_config(self.config)
                if self.database is not None:
                    await self.database.save_config(self.config)
                for mac in newly_paused:
                    await self._log_db_event(
                        "staged_rollout_paused",
                        f"Neues Gerät {mac} im Staged-Rollout-Modus pausiert (manuell freischalten)",
                        vendor=managed.name.split(":")[0],
                        device_mac=mac,
                    )
        else:
            self._known_macs.update(seen_macs)
        # Prune stale snapshots that were previously owned by this adapter but removed
        stale_macs = [
            mac
            for mac, owner in list(self._owner_by_mac.items())
            if owner is managed.adapter and mac not in seen_macs
        ]
        for mac in stale_macs:
            self._snapshots.pop(mac, None)
            self._owner_by_mac.pop(mac, None)

        for snap in snapshots:
            self._snapshots[snap.mac] = snap
            self._owner_by_mac[snap.mac] = managed.adapter

        # Correlate real LLDP, Omada uplink, and Switch FDB topology across all live devices
        correlate_topology(self._snapshots)
        self._deduplicate_gateway_clients()
        self._mirror_fritzbox_to_gateways()
        self._update_client_rates(snapshots)

        for snap in snapshots:
            snap.locating = snap.mac in self._locating_macs
            # Dual-WAN Failover detection (dpinger status / 100% loss)
            if snap.role.value == "gateway":
                wan1_if = next((i for i in snap.interfaces if i.is_wan), None)
                wan2_if = next((i for i in snap.interfaces if i.is_wan2), None)
                if wan1_if is not None and wan2_if is not None:
                    wan1_down = (not wan1_if.up) or bool(
                        snap.gateway_health and snap.gateway_health.loss_pct >= 99.0
                    )
                    was_failover = self._wan_failover_active.get(snap.mac, False)
                    if wan1_down and wan2_if.up and not was_failover:
                        self._wan_failover_active[snap.mac] = True
                        await self.dispatch_alert(
                            "wan_failover",
                            f"Dual-WAN Failover auf {snap.name}: WAN1 ausgefallen, aktiv auf WAN2 ({wan2_if.ip})",
                            level="WARNING",
                            vendor=snap.vendor,
                            device_mac=snap.mac,
                        )
                    elif not wan1_down and was_failover:
                        self._wan_failover_active[snap.mac] = False
                        await self.dispatch_alert(
                            "wan_recovered",
                            f"Dual-WAN Recovery auf {snap.name}: WAN1 ({wan1_if.ip}) wieder online",
                            level="INFO",
                            vendor=snap.vendor,
                            device_mac=snap.mac,
                        )
            # Check SFP RX-fault conditions for proactive webhook alerting
            for p in snap.ports:
                if p.sfp and p.sfp.present and p.sfp.rx_fault:
                    await self.dispatch_alert(
                        "sfp_rx_fault",
                        f"SFP RX-Loss auf {snap.name} ({p.name})",
                        level="WARNING",
                        vendor=snap.vendor,
                        device_mac=snap.mac,
                    )
            fb_cfg = getattr(managed.adapter, "_config", None)
            is_wan_feed_only = snap.vendor == "fritzbox" and getattr(fb_cfg, "role", None) == "wan_feed_only"
            enabled = self.is_device_enabled(snap.mac) and not is_wan_feed_only
            if self.database is not None:
                try:
                    await self.database.upsert_snapshot(snap, communicating=enabled)
                except Exception as exc:
                    logger.debug("DB upsert_snapshot failed for %s: %s", snap.mac, exc)
            if enabled:
                await self._inform_device(snap, managed.adapter)
        return len(snapshots)

    def _mirror_fritzbox_to_gateways(self) -> None:
        """Mirror FRITZ!Box real public IPv4/IPv6, GeoIP/ISP & line telemetry into Gateway WAN1/WAN2."""
        from unifi_bridge.adapters.base import WanGeoInfo

        gateways = [s for s in self._snapshots.values() if s.role.value == "gateway" and s.vendor != "fritzbox"]
        if not gateways:
            return
        for fb_snap in self._snapshots.values():
            if fb_snap.vendor != "fritzbox":
                continue
            owner = self._owner_by_mac.get(fb_snap.mac)
            fb_cfg = getattr(owner, "_config", None)
            target_wan = getattr(fb_cfg, "mirror_to_gateway_wan", "none") if fb_cfg else "none"
            if target_wan not in ("wan1", "wan2"):
                continue
            ip_fam = getattr(fb_cfg, "mirror_ip_families", "both") if fb_cfg else "both"
            fb_wan = next((i for i in fb_snap.interfaces if i.is_wan), None)
            fb_geo = fb_snap.wan_geo_info.get("WAN")
            geo_key = "WAN" if target_wan == "wan1" else "WAN2"

            for gw_snap in gateways:
                target_iface = next(
                    (i for i in gw_snap.interfaces if (i.is_wan if target_wan == "wan1" else i.is_wan2)),
                    None,
                )
                if fb_wan is not None and target_iface is not None:
                    if ip_fam in ("both", "ipv4") and fb_wan.ip and fb_wan.ip != fb_snap.ip and fb_wan.ip != "0.0.0.0":
                        target_iface.ip = fb_wan.ip
                    if ip_fam in ("both", "ipv6") and fb_wan.ipv6_addresses:
                        target_iface.ipv6_addresses = list(fb_wan.ipv6_addresses)
                    # Mirror real-time WAN throughput (Bytes/s from FRITZ!Box GetAddonInfos) into Gateway WAN
                    if fb_wan.rx_bytes_r > 0 or fb_wan.tx_bytes_r > 0:
                        target_iface.rx_bytes_r = fb_wan.rx_bytes_r
                        target_iface.tx_bytes_r = fb_wan.tx_bytes_r
                if ip_fam in ("both", "ipv4") and fb_geo is not None:
                    existing = gw_snap.wan_geo_info.get(geo_key)
                    if existing is None:
                        gw_snap.wan_geo_info[geo_key] = fb_geo
                    else:
                        gw_snap.wan_geo_info[geo_key] = WanGeoInfo(
                            address=fb_geo.address or existing.address,
                            isp_name=existing.isp_name or fb_geo.isp_name,
                            isp_organization=existing.isp_organization or fb_geo.isp_organization,
                            asn=existing.asn or fb_geo.asn,
                            city=fb_geo.city or existing.city,
                            region=fb_geo.region or existing.region,
                            country_code=fb_geo.country_code or existing.country_code,
                            country_name=fb_geo.country_name or existing.country_name,
                            latitude=fb_geo.latitude if fb_geo.latitude is not None else existing.latitude,
                            longitude=fb_geo.longitude if fb_geo.longitude is not None else existing.longitude,
                            timezone=fb_geo.timezone or existing.timezone,
                        )
                elif ip_fam in ("both", "ipv4") and fb_wan is not None and fb_wan.ip:
                    existing = gw_snap.wan_geo_info.get(geo_key)
                    if existing is not None and not existing.address:
                        existing.address = fb_wan.ip
                if target_wan == "wan1" and fb_snap.line_telemetry is not None:
                    gw_snap.line_telemetry = fb_snap.line_telemetry

    def _deduplicate_gateway_clients(self) -> None:
        """Remove WiFi-connected client MACs from gateway ARP tables so clients never flicker between AP and Gateway."""
        wifi_macs: set[str] = set()
        for snap in self._snapshots.values():
            for vap in snap.vaps:
                for sta in vap.stations:
                    wifi_macs.add(sta.mac.lower())
        if not wifi_macs:
            return
        for snap in self._snapshots.values():
            if snap.role.value == "gateway" and snap.arp_table:
                snap.arp_table = [a for a in snap.arp_table if a.mac.lower() not in wifi_macs]

    def _update_client_rates(self, snapshots: list[DeviceSnapshot]) -> None:
        """Compute real live Bytes/s throughput rates (rx_bytes-r / tx_bytes-r) for WiFi & wired clients."""
        now_mono = time.monotonic()
        for snap in snapshots:
            for vap in snap.vaps:
                for sta in vap.stations:
                    key = (snap.mac, sta.mac)
                    prev = self._client_counters.get(key)
                    if prev is not None:
                        dt = now_mono - prev[0]
                        if dt > 0.05:
                            sta.rx_bytes_r = max(0.0, (sta.rx_bytes - prev[1]) / dt)
                            sta.tx_bytes_r = max(0.0, (sta.tx_bytes - prev[2]) / dt)
                    self._client_counters[key] = (now_mono, sta.rx_bytes, sta.tx_bytes)

            for port in snap.ports:
                # Compute real per-port live throughput & packet rates for UniFi Switch Port graphs
                pkey = (snap.mac, port.port_idx)
                p_prev = self._port_counters.get(pkey)
                if p_prev is not None:
                    dt = now_mono - p_prev[0]
                    if dt > 0.05:
                        port.rx_bytes_r = max(0.0, (port.rx_bytes - p_prev[1]) / dt)
                        port.tx_bytes_r = max(0.0, (port.tx_bytes - p_prev[2]) / dt)
                        port.rx_packets_r = max(0.0, (port.rx_packets - p_prev[3]) / dt)
                        port.tx_packets_r = max(0.0, (port.tx_packets - p_prev[4]) / dt)
                self._port_counters[pkey] = (now_mono, port.rx_bytes, port.tx_bytes, port.rx_packets, port.tx_packets)

                # Never attribute uplink transit traffic to a single MAC entry
                if port.is_uplink:
                    for entry in port.mac_table:
                        entry.pop("rx_bytes", None)
                        entry.pop("tx_bytes", None)
                    continue
                for entry in port.mac_table:
                    c_mac = str(entry.get("mac") or "")
                    if not c_mac or ("rx_bytes" not in entry and "tx_bytes" not in entry):
                        continue
                    rx_b = int(entry.get("rx_bytes") or 0)
                    tx_b = int(entry.get("tx_bytes") or 0)
                    key = (snap.mac, c_mac)
                    prev = self._client_counters.get(key)
                    if prev is not None:
                        dt = now_mono - prev[0]
                        if dt > 0.05:
                            rx_r = max(0.0, (rx_b - prev[1]) / dt)
                            tx_r = max(0.0, (tx_b - prev[2]) / dt)
                            entry["rx_bytes-r"] = int(round(rx_r))
                            entry["tx_bytes-r"] = int(round(tx_r))
                            entry["bytes-r"] = int(round(rx_r + tx_r))
                    self._client_counters[key] = (now_mono, rx_b, tx_b)
        self._prune_stale_caches(now_mono)

    def _prune_stale_caches(
        self,
        now_mono: float | None = None,
        *,
        counter_ttl_s: float = 3600.0,
        alert_ttl_s: float = 86400.0,
    ) -> int:
        """Evict departed client/port counters and expired alert dedup keys to keep 24/7 memory bounded."""
        now = time.monotonic() if now_mono is None else now_mono
        removed = 0
        for key in [k for k, v in self._client_counters.items() if now - v[0] > counter_ttl_s]:
            self._client_counters.pop(key, None)
            removed += 1
        for key in [k for k, v in self._port_counters.items() if now - v[0] > counter_ttl_s]:
            self._port_counters.pop(key, None)
            removed += 1
        for key in [k for k, ts in self._alert_last_sent.items() if now - ts > alert_ttl_s]:
            self._alert_last_sent.pop(key, None)
            removed += 1
        return removed

    async def _inform_device(self, snapshot: DeviceSnapshot, adapter: VendorAdapter) -> None:
        try:
            commands = await self.inform_client.send_inform(snapshot)
        except Exception as exc:
            logger.error("UniFi Inform failed for %s (%s): %s", snapshot.name, snapshot.mac, exc)
            await self._log_db_event(
                "inform_error",
                f"Inform failed for {snapshot.name}: {exc}",
                level="ERROR",
                vendor=snapshot.vendor,
                device_mac=snapshot.mac,
            )
            return
        finally:
            if self.database is not None:
                st = self.state_store.all_states().get(snapshot.mac)
                if st is not None:
                    try:
                        await self.database.upsert_state(st)
                    except Exception as exc:
                        logger.debug("DB upsert_state failed for %s: %s", snapshot.mac, exc)

        for cmd in commands:
            await self._dispatch_command(cmd, snapshot, adapter)

    async def _dispatch_command(
        self,
        cmd: ControllerCommand,
        snapshot: DeviceSnapshot,
        adapter: VendorAdapter,
    ) -> None:
        if cmd.cmd_type == "noop":
            return

        if cmd.cmd_type == "setparam":
            sys_cfg = cmd.params.get("system_cfg")
            if self.config.unifi.allow_unifi_provisioning:
                # Apply real switch port & AP radio overrides when explicitly opted in
                await self._apply_unifi_port_overrides(sys_cfg, snapshot, adapter)
            elif isinstance(sys_cfg, str) and ("switch.port." in sys_cfg or "radio." in sys_cfg):
                logger.info(
                    "Safe-Mode active: skipped automatic UniFi system_cfg push for %s (%s)",
                    snapshot.name,
                    snapshot.mac,
                )
                await self._log_db_event(
                    "provisioning_blocked",
                    f"Safe-Mode: UniFi system_cfg-Provisioning für {snapshot.name} blockiert (allow_unifi_provisioning=false)",
                    level="INFO",
                    vendor=snapshot.vendor,
                    device_mac=snapshot.mac,
                )
            # Immediately follow up with a fresh inform using the newly adopted authkey & cfgversion
            logger.info(
                "Received setparam for %s (%s); sending confirmation inform",
                snapshot.name,
                snapshot.mac,
            )
            try:
                await self.inform_client.send_inform(snapshot)
            except Exception as exc:
                logger.error("Post-setparam confirmation inform failed for %s: %s", snapshot.mac, exc)
            return

        if cmd.cmd_type == "reboot":
            await adapter.reboot_device(snapshot)
            await self._log_db_event(
                "device_reboot",
                f"Reboot ausgelöst für {snapshot.name} ({snapshot.mac})",
                vendor=snapshot.vendor,
                device_mac=snapshot.mac,
            )
            return

        if cmd.cmd_type in ("upgrade", "upgrade-external"):
            if not self.config.unifi.allow_unifi_updates:
                # If firmware version alignment is active, learn the exact target version directly
                # from the controller's upgrade command and send a confirmation inform so adoption finishes!
                if self.config.unifi.align_unifi_firmware_version:
                    target_ver = str(cmd.params.get("version") or "").strip()
                    if not target_ver:
                        url_str = str(cmd.params.get("url") or "")
                        m_ver = re.search(r"/(\d+\.\d+\.\d+(?:\.\d+)?)/", url_str)
                        if m_ver:
                            target_ver = m_ver.group(1)
                    if target_ver:
                        # Never align UXGPRO to UniFi OS 4.x/6.x firmware — those switch UniFi 11.2 to RabbitMQ/UDAPI
                        # mode and hide Inform port_table & Port Manager!
                        if snapshot.unifi_model.upper() == "UXGPRO" and int(target_ver.split(".")[0]) >= 4:
                            logger.info(
                                "Ignoring UniFi OS %s upgrade target for UXGPRO to keep Inform port_table active",
                                target_ver,
                            )
                            return
                        self.inform_client.learned_model_versions[snapshot.unifi_model] = target_ver
                        logger.info(
                            "Learned UniFi target firmware '%s' for %s directly from upgrade command; sending aligned inform",
                            target_ver,
                            snapshot.unifi_model,
                        )
                        await self._log_db_event(
                            "firmware_aligned",
                            f"UniFi Ziel-Firmware {target_ver} für {snapshot.unifi_model} direkt aus Upgrade-Befehl gelernt",
                            level="INFO",
                            vendor=snapshot.vendor,
                            device_mac=snapshot.mac,
                        )
                        try:
                            await self.inform_client.send_inform(snapshot)
                        except Exception as exc:
                            logger.debug("Post-align confirmation inform failed for %s: %s", snapshot.mac, exc)
                        return

                logger.warning(
                    "Ignored UniFi upgrade command for %s (%s): allow_unifi_updates is disabled",
                    snapshot.name,
                    snapshot.mac,
                )
                await self._log_db_event(
                    "upgrade_blocked",
                    f"UniFi-Update-Befehl für {snapshot.name} blockiert (allow_unifi_updates=false)",
                    level="WARNING",
                    vendor=snapshot.vendor,
                    device_mac=snapshot.mac,
                )
                return
            logger.warning(
                "Intercepted UniFi upgrade for %s (%s); triggering native %s firmware update",
                snapshot.name,
                snapshot.mac,
                snapshot.vendor,
            )
            ok = await adapter.start_update(snapshot)
            await self._log_db_event(
                "firmware_update",
                f"Natives {snapshot.vendor}-Update über UniFi gestartet für {snapshot.name} (ok={ok})",
                level="INFO" if ok else "ERROR",
                vendor=snapshot.vendor,
                device_mac=snapshot.mac,
            )
            return

        if cmd.cmd_type == "kick-sta":
            sta_mac = str(cmd.params.get("mac") or "")
            if sta_mac:
                await adapter.kick_client(snapshot, sta_mac)
            return

        if cmd.cmd_type == "block-sta":
            sta_mac = str(cmd.params.get("mac") or "")
            sta_ip = cmd.params.get("ip")
            if sta_mac:
                await adapter.block_client(snapshot, sta_mac, str(sta_ip) if sta_ip else None)
            return

        if cmd.cmd_type == "unblock-sta":
            sta_mac = str(cmd.params.get("mac") or "")
            sta_ip = cmd.params.get("ip")
            if sta_mac:
                await adapter.unblock_client(snapshot, sta_mac, str(sta_ip) if sta_ip else None)
            return

        if cmd.cmd_type == "power-cycle":
            port_idx = int(cmd.params.get("port_idx") or 0)
            if port_idx > 0:
                ok = await adapter.power_cycle_port(snapshot, port_idx)
                await self._log_db_event(
                    "poe_power_cycle",
                    f"PoE Power-Cycle auf {snapshot.name} Port {port_idx} (ok={ok})",
                    vendor=snapshot.vendor,
                    device_mac=snapshot.mac,
                )
            return

        if cmd.cmd_type in ("set-locate", "unset-locate"):
            enabled = cmd.cmd_type == "set-locate"
            if enabled:
                self._locating_macs.add(snapshot.mac)
            else:
                self._locating_macs.discard(snapshot.mac)
            snapshot.locating = enabled
            await adapter.set_locate(snapshot, enabled)
            return

        if cmd.cmd_type in ("port-enable", "port-disable"):
            port_idx = int(cmd.params.get("port_idx") or 0)
            if port_idx > 0:
                await adapter.set_port_enabled(snapshot, port_idx, cmd.cmd_type == "port-enable")
            return

        if cmd.cmd_type == "set-client-limit":
            sta_mac = str(cmd.params.get("mac") or "")
            if sta_mac:
                down_kbps = int(cmd.params["down_kbps"]) if cmd.params.get("down_kbps") is not None else None
                up_kbps = int(cmd.params["up_kbps"]) if cmd.params.get("up_kbps") is not None else None
                sta_ip = str(cmd.params["ip"]) if cmd.params.get("ip") else None
                await adapter.set_client_rate_limit(
                    snapshot,
                    sta_mac,
                    down_kbps=down_kbps,
                    up_kbps=up_kbps,
                    client_ip=sta_ip,
                )
            return

        if cmd.cmd_type == "speedtest":
            res = await adapter.run_speedtest(snapshot)
            if res is not None:
                snapshot.speedtest = res
                await self._log_db_event(
                    "speedtest",
                    f"Speedtest auf {snapshot.name}: {res.download_mbps:.1f} / {res.upload_mbps:.1f} Mbps ({res.latency_ms:.1f} ms)",
                    vendor=snapshot.vendor,
                    device_mac=snapshot.mac,
                )
            return

        logger.info("Unhandled UniFi controller command '%s' for %s", cmd.cmd_type, snapshot.mac)

    async def dispatch_alert(
        self,
        event_type: str,
        message: str,
        *,
        level: str = "WARNING",
        vendor: str | None = None,
        device_mac: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> bool:
        """Send a real webhook notification (Discord / Slack / Gotify / Generic JSON) if configured."""
        alerts = self.config.alerts
        if not alerts.enabled or not alerts.webhook_url:
            return False
        dedup_key = f"{event_type}:{device_mac or vendor or 'global'}"
        now = time.monotonic()
        if now - self._alert_last_sent.get(dedup_key, 0.0) < 300.0 and http_client is None:
            return False
        self._alert_last_sent[dedup_key] = now
        title = f"[Pontaro · {level}] {event_type}"
        payload = {
            "title": title,
            "message": message,
            "text": f"{title}: {message}",
            "content": f"**{title}** — {message}",
            "event": event_type,
            "level": level,
            "vendor": vendor,
            "device_mac": device_mac,
        }
        try:
            if http_client is not None:
                resp = await http_client.post(alerts.webhook_url, json=payload)
                resp.raise_for_status()
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(6.0)) as cli:
                    resp = await cli.post(alerts.webhook_url, json=payload)
                    resp.raise_for_status()
            return True
        except Exception as exc:
            logger.debug("Webhook alert dispatch failed: %s", exc)
            return False

    async def _apply_unifi_port_overrides(
        self,
        system_cfg: Any,
        snapshot: DeviceSnapshot,
        adapter: VendorAdapter,
    ) -> None:
        """Parse UniFi switch.port.<idx> & radio.<n> lines from system_cfg and push real changes."""
        if not isinstance(system_cfg, str):
            return
        port_by_idx = {p.port_idx: p for p in snapshot.ports}
        radio_channel_updates: dict[str, int] = {}
        radio_txpower_updates: dict[str, int] = {}
        for line in system_cfg.splitlines():
            line = line.strip()
            m_status = re.match(r"^switch\.port\.(\d+)\.status=(enabled|disabled)$", line)
            if m_status:
                idx = int(m_status.group(1))
                want_en = m_status.group(2) == "enabled"
                port = port_by_idx.get(idx)
                if port is not None and port.enable != want_en:
                    await adapter.set_port_enabled(snapshot, idx, want_en)
                continue
            m_poe = re.match(r"^switch\.port\.(\d+)\.poe=(auto|off|pasv24)$", line)
            if m_poe:
                idx = int(m_poe.group(1))
                want_poe = m_poe.group(2) != "off"
                port = port_by_idx.get(idx)
                if port is not None and port.poe_capable and port.poe_enable != want_poe:
                    await adapter.set_port_poe(snapshot, idx, want_poe)
                continue
            m_vlan = re.match(r"^switch\.(?:port|vlan)\.(\d+)\.(?:pvid|native_vlan)=(\d+)$", line)
            if m_vlan:
                idx = int(m_vlan.group(1))
                want_vid = int(m_vlan.group(2))
                port = port_by_idx.get(idx)
                if port is not None and port.pvid != want_vid:
                    await adapter.set_port_vlan(snapshot, idx, pvid=want_vid)
                continue
            m_rch = re.match(r"^radio\.(\d+)\.channel=(\d+)$", line)
            if m_rch:
                r_key = {"1": "ng", "2": "na", "3": "6e"}.get(m_rch.group(1), "na")
                radio_channel_updates[r_key] = int(m_rch.group(2))
                continue
            m_rpwr = re.match(r"^radio\.(\d+)\.txpower=(\d+)$", line)
            if m_rpwr:
                r_key = {"1": "ng", "2": "na", "3": "6e"}.get(m_rpwr.group(1), "na")
                radio_txpower_updates[r_key] = int(m_rpwr.group(2))

        for r_key in set(radio_channel_updates) | set(radio_txpower_updates):
            await adapter.set_ap_radio(
                snapshot,
                radio=r_key,
                channel=radio_channel_updates.get(r_key),
                tx_power_dbm=radio_txpower_updates.get(r_key),
            )

    def get_status(self) -> dict[str, Any]:
        states = self.state_store.all_states()
        devices = []
        adopted_count = 0
        communicating_count = 0
        for mac, snap in self._snapshots.items():
            st = states.get(mac)
            is_adopted = bool(st and st.adopted)
            is_enabled = self.is_device_enabled(mac)
            if is_adopted:
                adopted_count += 1
            if is_enabled:
                communicating_count += 1
            sta_count = sum(len(v.stations) for v in snap.vaps)
            wan_iface = next((i for i in snap.interfaces if i.is_wan), None)
            devices.append(
                {
                    "vendor": snap.vendor,
                    "name": snap.name,
                    "mac": snap.mac,
                    "ip": snap.ip,
                    "role": snap.role.value,
                    "unifi_model": snap.unifi_model,
                    "firmware": snap.firmware_version,
                    "uptime_seconds": snap.uptime_seconds,
                    "communicating": is_enabled,
                    "adopted": is_adopted,
                    "cfgversion": st.cfgversion if st else "?",
                    "last_inform_ok": st.last_inform_ok if st else False,
                    "last_inform_ts": st.last_inform_ts if st else 0.0,
                    "last_error": st.last_error if st else "",
                    "ports": len(snap.ports),
                    "wireless_clients": sta_count,
                    "arp_entries": len(snap.arp_table),
                    "cpu_pct": round(snap.sys_stats.cpu_pct, 1),
                    "mem_pct": round(snap.sys_stats.mem_pct, 1),
                    "wan_rx_mbps": round((wan_iface.rx_bytes_r * 8) / 1_000_000, 2) if wan_iface else None,
                    "wan_tx_mbps": round((wan_iface.tx_bytes_r * 8) / 1_000_000, 2) if wan_iface else None,
                    "wan_latency_ms": round(snap.gateway_health.latency_ms, 1) if snap.gateway_health else None,
                    "locating": snap.locating,
                    "temperature_c": snap.sys_stats.temperature_c,
                    "fan_level": snap.sys_stats.fan_level,
                    "power_consumption_w": snap.sys_stats.power_consumption_w,
                    "ipv6_addresses": [a for i in snap.interfaces for a in i.ipv6_addresses][:6],
                    "vpn_tunnels": [
                        {
                            "name": v.name,
                            "type": v.vpn_type,
                            "up": v.up,
                            "peers": v.peers_online,
                            "rx_bytes": v.rx_bytes,
                            "tx_bytes": v.tx_bytes,
                        }
                        for v in snap.vpn_tunnels
                    ],
                    "speedtest": (
                        {
                            "download_mbps": round(snap.speedtest.download_mbps, 1),
                            "upload_mbps": round(snap.speedtest.upload_mbps, 1),
                            "latency_ms": round(snap.speedtest.latency_ms, 1),
                            "rundate": snap.speedtest.rundate,
                            "server": snap.speedtest.server,
                        }
                        if snap.speedtest
                        else None
                    ),
                    "line_telemetry": (
                        {
                            "access_type": snap.line_telemetry.access_type,
                            "down_sync_kbps": snap.line_telemetry.down_sync_kbps,
                            "up_sync_kbps": snap.line_telemetry.up_sync_kbps,
                            "snr_down_db": snap.line_telemetry.snr_down_db,
                            "crc_errors": snap.line_telemetry.crc_errors,
                            "cellular_rsrp_dbm": snap.line_telemetry.cellular_rsrp_dbm,
                            "cellular_band": snap.line_telemetry.cellular_band,
                            "cellular_operator": snap.line_telemetry.cellular_operator,
                        }
                        if snap.line_telemetry
                        else None
                    ),
                    "port_forwards_count": len(snap.port_forwards),
                    "port_forwards": [
                        {
                            "name": pf.name,
                            "protocol": pf.protocol,
                            "external_port": pf.external_port,
                            "internal_ip": pf.internal_ip,
                            "internal_port": pf.internal_port,
                            "enabled": pf.enabled,
                        }
                        for pf in snap.port_forwards
                    ],
                    "neighbor_aps_count": len(snap.scan_table),
                    "scan_table": [
                        {
                            "bssid": nb.bssid,
                            "essid": nb.essid,
                            "channel": nb.channel,
                            "rssi": nb.rssi,
                            "radio": nb.radio,
                        }
                        for nb in snap.scan_table[:20]
                    ],
                    "ports_detail": [
                        {
                            "port_idx": p.port_idx,
                            "name": p.name,
                            "up": p.up,
                            "enable": p.enable,
                            "speed_mbps": p.speed_mbps,
                            "media": p.media,
                            "poe_capable": p.poe_capable,
                            "poe_enable": p.poe_enable,
                            "poe_power_w": round(p.poe_power_w, 2),
                            "pvid": p.pvid,
                            "stp_state": p.stp_state,
                            "agg_port_idx": p.agg_port_idx,
                        }
                        for p in snap.ports
                    ],
                    "sfp_modules": [
                        {
                            "port": p.name,
                            "media": p.media,
                            "vendor": p.sfp.vendor,
                            "part": p.sfp.part_number,
                            "serial": p.sfp.serial,
                            "rx_dbm": p.sfp.rx_power_dbm,
                            "tx_dbm": p.sfp.tx_power_dbm,
                            "temp_c": p.sfp.temperature_c,
                        }
                        for p in snap.ports
                        if p.sfp and p.sfp.present
                    ],
                }
            )
        return {
            "status": "ok",
            "inform_url": self.config.unifi.inform_url,
            "adapters_configured": len(self._adapters),
            "adapter_errors": dict(self._adapter_errors),
            "security": {
                "auth_enabled": bool(self.config.api.admin_password),
                "tls_enabled": bool(self.config.api.tls_certfile and self.config.api.tls_keyfile),
                "ip_allowlist_enabled": bool(self.config.api.allowed_cidrs),
                "allowed_cidrs_count": len(self.config.api.allowed_cidrs),
            },
            "guardrails": {
                "safe_mode": not self.config.unifi.allow_unifi_provisioning,
                "poll_grace_failures": self.config.unifi.poll_grace_failures,
                "staged_rollout": self.config.unifi.staged_rollout,
                "auto_backup_keep": self.config.unifi.auto_backup_keep,
                "auto_backups_count": len(self.list_auto_backups()),
                "adapter_failures": dict(self._adapter_failures),
            },
            "database": {
                "enabled": self.database is not None,
                "connected": bool(self.database and self.database.connected),
                "backend": self.database.backend if self.database else "file",
            },
            "devices_total": len(devices),
            "devices_communicating": communicating_count,
            "devices_adopted": adopted_count,
            "devices": devices,
        }

    def get_clients(self) -> list[dict[str, Any]]:
        """Aggregate all live WiFi & wired clients across all managed devices."""
        clients: dict[str, dict[str, Any]] = {}
        # 1. WiFi clients (highest detail: RSSI, SSID, live throughput rates)
        for snap in self._snapshots.values():
            for vap in snap.vaps:
                for sta in vap.stations:
                    clients[sta.mac] = {
                        "mac": sta.mac,
                        "ip": sta.ip,
                        "hostname": sta.hostname or sta.mac,
                        "type": "wifi",
                        "device_mac": snap.mac,
                        "device_name": snap.name,
                        "vendor": snap.vendor,
                        "network": vap.essid,
                        "signal_dbm": sta.signal_dbm,
                        "rx_bytes": sta.rx_bytes,
                        "tx_bytes": sta.tx_bytes,
                        "rx_bytes_r": int(round(sta.rx_bytes_r)),
                        "tx_bytes_r": int(round(sta.tx_bytes_r)),
                        "uptime": sta.uptime,
                    }
        # 2. Wired clients from switch port FDBs (excluding managed infrastructure MACs)
        infra_macs = set(self._snapshots.keys())
        for snap in self._snapshots.values():
            for p in snap.ports:
                if p.is_uplink:
                    continue
                for entry in p.mac_table:
                    c_mac = str(entry.get("mac") or "").lower()
                    if not c_mac or c_mac in infra_macs or c_mac in clients:
                        continue
                    clients[c_mac] = {
                        "mac": c_mac,
                        "ip": str(entry.get("ip") or ""),
                        "hostname": str(entry.get("hostname") or c_mac),
                        "type": "wired",
                        "device_mac": snap.mac,
                        "device_name": snap.name,
                        "vendor": snap.vendor,
                        "network": f"{p.name} (VLAN {entry.get('vlan', p.pvid or 1)})",
                        "signal_dbm": None,
                        "rx_bytes": int(entry.get("rx_bytes") or 0),
                        "tx_bytes": int(entry.get("tx_bytes") or 0),
                        "rx_bytes_r": int(entry.get("rx_bytes-r") or 0),
                        "tx_bytes_r": int(entry.get("tx_bytes-r") or 0),
                        "uptime": 0,
                    }
        # 3. Gateway ARP clients not yet listed
        for snap in self._snapshots.values():
            for arp in snap.arp_table:
                if arp.mac in infra_macs or arp.mac in clients:
                    continue
                clients[arp.mac] = {
                    "mac": arp.mac,
                    "ip": arp.ip,
                    "hostname": arp.hostname or arp.mac,
                    "type": "wired",
                    "device_mac": snap.mac,
                    "device_name": snap.name,
                    "vendor": snap.vendor,
                    "network": arp.interface or "LAN",
                    "signal_dbm": None,
                    "rx_bytes": 0,
                    "tx_bytes": 0,
                    "rx_bytes_r": 0,
                    "tx_bytes_r": 0,
                    "uptime": 0,
                }
        return sorted(clients.values(), key=lambda c: (c["type"], c["hostname"].lower()))

    def get_topology(self) -> dict[str, Any]:
        """Return correlated live topology nodes & edges for the Pontaro WebUI SVG map."""
        nodes = []
        edges = []
        for snap in self._snapshots.values():
            sta_count = sum(len(v.stations) for v in snap.vaps)
            nodes.append(
                {
                    "mac": snap.mac,
                    "name": snap.name,
                    "vendor": snap.vendor,
                    "role": snap.role.value,
                    "unifi_model": snap.unifi_model,
                    "ip": snap.ip,
                    "clients": sta_count + sum(len(p.mac_table) for p in snap.ports if not p.is_uplink),
                    "ports": len(snap.ports),
                }
            )
            if snap.uplink is not None and snap.uplink.uplink_mac in self._snapshots:
                edges.append(
                    {
                        "source": snap.uplink.uplink_mac,
                        "target": snap.mac,
                        "speed_mbps": snap.uplink.speed_mbps,
                        "remote_port": snap.uplink.uplink_remote_port,
                        "local_port": snap.uplink.local_port_idx,
                        "type": snap.uplink.type,
                    }
                )
        return {"nodes": nodes, "edges": edges}

    async def sync_unifi_bandwidth_profiles(
        self,
        *,
        unifi_api: UnifiControllerApiClient | None = None,
    ) -> dict[str, Any]:
        """Read UniFi Bandwidth Profiles (rest/usergroup + rest/user) and enforce them live on vendor adapters."""
        owns_api = unifi_api is None
        api = unifi_api or UnifiControllerApiClient(self.config.unifi)
        try:
            groups = await api.list_usergroups()
            users = await api.list_users()
        finally:
            if owns_api:
                await api.close()

        limits_by_gid: dict[str, tuple[int | None, int | None]] = {}
        for g in groups:
            if not isinstance(g, dict) or not g.get("_id"):
                continue
            down = int(g["qos_rate_max_down"]) if g.get("qos_rate_max_down") and int(g["qos_rate_max_down"]) > 0 else None
            up = int(g["qos_rate_max_up"]) if g.get("qos_rate_max_up") and int(g["qos_rate_max_up"]) > 0 else None
            if down or up:
                limits_by_gid[str(g["_id"])] = (down, up)

        live_clients = {c["mac"]: c for c in self.get_clients()}
        applied: list[dict[str, Any]] = []
        for u in users:
            if not isinstance(u, dict) or not u.get("mac") or not u.get("usergroup_id"):
                continue
            gid = str(u["usergroup_id"])
            if gid not in limits_by_gid:
                continue
            try:
                c_mac = normalize_mac(str(u["mac"]))
            except ValueError:
                continue
            down_kbps, up_kbps = limits_by_gid[gid]
            live_c = live_clients.get(c_mac)
            c_ip = (live_c["ip"] if live_c else "") or str(u.get("fixed_ip") or "")
            # Apply to the client's owning device adapter, or fallback to first Gateway/MikroTik/Omada adapter
            target_mac = live_c["device_mac"] if live_c else next(iter(self._snapshots), None)
            snap = self._snapshots.get(target_mac) if target_mac else None
            adapter = self._owner_by_mac.get(target_mac) if target_mac else None
            if snap is None or adapter is None:
                continue
            ok = await adapter.set_client_rate_limit(
                snap,
                c_mac,
                down_kbps=down_kbps,
                up_kbps=up_kbps,
                client_ip=c_ip or None,
            )
            if ok:
                applied.append({"mac": c_mac, "down_kbps": down_kbps, "up_kbps": up_kbps, "device": snap.name})
        return {"profiles_found": len(limits_by_gid), "applied_count": len(applied), "applied": applied}
