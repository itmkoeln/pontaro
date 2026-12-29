"""Tests for async SQLAlchemy database persistence (config, adoption state, snapshots, audit events)."""

from __future__ import annotations

from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from unifi_bridge.adapters.base import DeviceRole, DeviceSnapshot, SystemStats
from unifi_bridge.api import create_web_app
from unifi_bridge.config import BridgeConfig, UnifiConfig
from unifi_bridge.daemon import BridgeDaemon
from unifi_bridge.db import Database, normalize_database_url
from unifi_bridge.protocol.state import DeviceAdoptState


def test_normalize_database_url() -> None:
    assert (
        normalize_database_url("postgres://u:p@host:5432/db")
        == "postgresql+asyncpg://u:p@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://u:p@host:5432/db")
        == "postgresql+asyncpg://u:p@host:5432/db"
    )


@pytest.mark.asyncio
async def test_database_persistence_and_events_api(tmp_path: Path) -> None:
    db_file = tmp_path / "bridge.db"
    db = Database(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    await db.init_schema()
    assert await db.ping() is True

    # 1. Config persistence
    cfg = BridgeConfig(
        state_file=str(tmp_path / "state.json"),
        runtime_config_file=str(tmp_path / "config.json"),
        unifi=UnifiConfig(inform_url="http://192.168.1.10:8080/inform"),
    )
    await db.save_config(cfg)
    loaded_cfg = await db.load_config()
    assert loaded_cfg is not None
    assert loaded_cfg.unifi.inform_url == "http://192.168.1.10:8080/inform"

    # 2. Adoption state persistence
    st = DeviceAdoptState(
        mac="aa:bb:cc:11:22:33",
        authkey="0123456789abcdef0123456789abcdef",
        cfgversion="abcd1234",
        adopted=True,
        last_inform_ok=True,
    )
    await db.upsert_state(st)
    states = await db.load_all_states()
    assert states["aa:bb:cc:11:22:33"].adopted is True
    assert states["aa:bb:cc:11:22:33"].authkey == "0123456789abcdef0123456789abcdef"

    # 3. Daemon + WebUI API integration with DB
    daemon = BridgeDaemon(cfg, database=db)
    await daemon.start()

    mac = "aa:bb:cc:11:22:33"
    snap = DeviceSnapshot(
        vendor="mikrotik",
        device_id=f"mikrotik:{mac}",
        mac=mac,
        name="CRS328",
        ip="192.168.1.2",
        role=DeviceRole.SWITCH,
        unifi_model="US24P250",
        firmware_version="RouterOS 7.16",
        sys_stats=SystemStats(cpu_pct=5.0, mem_pct=20.0),
    )
    daemon._snapshots[mac] = snap
    await db.upsert_snapshot(snap, communicating=True)

    app = create_web_app(daemon)
    async with TestClient(TestServer(app)) as client:
        health = await (await client.get("/health")).json()
        assert health["database"]["enabled"] is True
        assert health["database"]["connected"] is True

        await client.post(f"/api/devices/{mac}/toggle", json={"enabled": False})

        ev_resp = await client.get("/api/events?limit=20")
        assert ev_resp.status == 200
        ev_data = await ev_resp.json()
        assert ev_data["database_enabled"] is True
        event_types = [e["event_type"] for e in ev_data["events"]]
        assert "device_toggle" in event_types
        assert "daemon_started" in event_types

    await daemon.stop()
    await db.close()
