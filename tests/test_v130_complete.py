"""Tests for v1.30.0 (Build 36): Prometheus /metrics, Backup/Restore, Webhook Alerts, AP Radio Push, RF Scan & NAT Export."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from aiohttp.test_utils import TestClient, TestServer

from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot, PortInfo, SfpInfo, SystemStats
from unifi_bridge.adapters.mikrotik import MikrotikAdapter
from unifi_bridge.api import create_web_app
from unifi_bridge.config import (
    AlertConfig,
    BridgeConfig,
    FritzboxDeviceConfig,
    MikrotikDeviceConfig,
    OpnsenseConfig,
    UnifiConfig,
)
from unifi_bridge.daemon import BridgeDaemon
from unifi_bridge.exporter import apply_export_to_vendor


@pytest.mark.asyncio
async def test_prometheus_metrics_and_backup_restore(tmp_path: Path) -> None:
    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform"),
        alerts=AlertConfig(enabled=True, webhook_url="https://hooks.example.local/pontaro"),
    )
    daemon = BridgeDaemon(cfg)
    sw_mac = "d4:01:c3:11:22:01"
    daemon._snapshots[sw_mac] = DeviceSnapshot(
        vendor="mikrotik",
        device_id=f"mikrotik:{sw_mac}",
        mac=sw_mac,
        name="CRS317-Core",
        ip="10.11.0.2",
        role=DeviceRole.SWITCH,
        unifi_model="USW-Pro-Aggregation",
        firmware_version="RouterOS 7.18",
        sys_stats=SystemStats(cpu_pct=12.5, mem_pct=34.0, temperature_c=44.0),
        ports=[
            PortInfo(
                port_idx=1,
                name="sfp-sfpplus1",
                up=True,
                speed_mbps=10000,
                poe_capable=True,
                poe_power_w=14.2,
                sfp=SfpInfo(present=True, vendor="FS", rx_power_dbm=-3.5),
            )
        ],
    )
    st = daemon.state_store.get_or_create(sw_mac)
    st.adopted = True
    st.authkey = "11223344556677889900aabbccddeeff"
    daemon.state_store.save()

    app = create_web_app(daemon)
    async with TestClient(TestServer(app)) as client:
        # 1. Prometheus /metrics
        m_resp = await client.get("/metrics")
        assert m_resp.status == 200
        m_text = await m_resp.text()
        assert "pontaro_devices_total 1" in m_text
        assert "pontaro_device_cpu_percent{" in m_text
        assert "pontaro_sfp_rx_power_dbm{" in m_text
        assert "-3.50" in m_text
        assert "pontaro_port_poe_watts{" in m_text

        # 2. Backup & Restore
        b_resp = await client.get("/api/backup")
        assert b_resp.status == 200
        backup_bundle = await b_resp.json()
        assert backup_bundle["adoption_states"][sw_mac]["adopted"] is True

        # Reset adoption state, then restore from backup
        daemon.state_store.reset_adoption(sw_mac)
        assert daemon.state_store.get_or_create(sw_mac).adopted is False

        r_resp = await client.post("/api/restore", json=backup_bundle)
        assert r_resp.status == 200
        assert (await r_resp.json())["restored_states"] >= 1
        assert daemon.state_store.get_or_create(sw_mac).adopted is True
        assert daemon.state_store.get_or_create(sw_mac).authkey == "11223344556677889900aabbccddeeff"

    await daemon.stop()


@pytest.mark.asyncio
async def test_webhook_alert_ap_radio_push_rf_scan_and_nat_export() -> None:
    # 1. Webhook alert dispatch
    webhook_posts: list[dict] = []

    def wh_handler(request: httpx.Request) -> httpx.Response:
        webhook_posts.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    cfg = BridgeConfig(
        unifi=UnifiConfig(inform_url="http://10.11.0.10:8080/inform"),
        alerts=AlertConfig(enabled=True, webhook_url="https://hooks.example.local/alert"),
        opnsense=OpnsenseConfig(enabled=True, url="https://10.11.0.1", api_key="k", api_secret="s"),
        fritzbox=[FritzboxDeviceConfig(name="FB-5690", url="https://10.0.0.1:49443", username="fb", password="pw")],
    )
    daemon = BridgeDaemon(cfg)
    async with httpx.AsyncClient(transport=httpx.MockTransport(wh_handler)) as wh_http:
        ok = await daemon.dispatch_alert("sfp_rx_fault", "SFP RX-Loss auf CRS317", http_client=wh_http)
        assert ok is True
        assert webhook_posts[0]["event"] == "sfp_rx_fault"

    # 2. MikroTik AP radio push + On-Demand RF Scan
    mt_calls: list[tuple[str, str, dict | None]] = []

    def mt_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        mt_calls.append((request.method, request.url.path, body))
        if request.url.path == "/rest/interface/wifi" and request.method == "GET":
            return httpx.Response(200, json=[{".id": "*5", "name": "wifi1", "channel.frequency": "5180", "disabled": "false"}])
        if request.url.path == "/rest/interface/wifi/scan":
            return httpx.Response(200, json=[{"address": "AA:BB:CC:DD:EE:11", "ssid": "Neighbor-5G", "channel": "5200/ax", "sig": "-68"}])
        return httpx.Response(200, json={})

    mt_cfg = MikrotikDeviceConfig(name="cAP-ax", url="https://10.11.0.25", username="admin", password="pw")
    ap_snap = DeviceSnapshot(
        vendor="mikrotik",
        device_id="mikrotik:d4:01:c3:99:88:77",
        mac="d4:01:c3:99:88:77",
        name="cAP-ax",
        ip="10.11.0.25",
        role=DeviceRole.AP,
        unifi_model="U6-Pro",
        firmware_version="7.18",
    )
    async with httpx.AsyncClient(base_url=mt_cfg.url, transport=httpx.MockTransport(mt_handler)) as mt_http:
        mt = MikrotikAdapter(mt_cfg, http_client=mt_http)
        await daemon._apply_unifi_port_overrides("radio.2.channel=44\nradio.2.txpower=18\n", ap_snap, mt)
        assert any(m == "PATCH" and p == "/rest/interface/wifi/*5" and b == {"channel.frequency": "5220", "configuration.tx-power": "18"} for m, p, b in mt_calls)
        neighbors = await mt.run_rf_scan(ap_snap)
        assert len(neighbors) == 1
        assert neighbors[0].essid == "Neighbor-5G"

    # 3. NAT Port-Forwarding export to OPNsense & FRITZ!Box
    opn_paths: list[str] = []

    def opn_handler(request: httpx.Request) -> httpx.Response:
        opn_paths.append(request.url.path)
        return httpx.Response(200, json={"result": "saved"})

    async with httpx.AsyncClient(base_url="https://10.11.0.1", transport=httpx.MockTransport(opn_handler)) as opn_http:
        res = await apply_export_to_vendor(
            cfg,
            "opnsense",
            networks=[],
            wlans=[],
            port_forwards=[{"name": "HTTPS", "protocol": "tcp", "external_port": "443", "internal_ip": "10.11.0.50", "internal_port": "443"}],
            http_client=opn_http,
        )
        assert res["created_port_forwards"] == ["HTTPS"]
        assert "/api/firewall/d_nat/add_rule" in opn_paths
        assert "/api/firewall/filter/apply" in opn_paths
