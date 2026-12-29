"""Async relational database layer (PostgreSQL via asyncpg, SQLite via aiosqlite fallback)."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from sqlalchemy import (
    Boolean,
    Float,
    Integer,
    String,
    Text,
    desc,
    func,
    select,
)
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from unifi_bridge.adapters.base import DeviceSnapshot
from unifi_bridge.config import BridgeConfig
from unifi_bridge.protocol.state import DeviceAdoptState

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class ConfigRecord(Base):
    __tablename__ = "bridge_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)


class DeviceStateRecord(Base):
    __tablename__ = "device_states"

    mac: Mapped[str] = mapped_column(String(17), primary_key=True)
    authkey: Mapped[str] = mapped_column(String(64), nullable=False)
    cfgversion: Mapped[str] = mapped_column(String(64), nullable=False, default="?")
    adopted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bootid: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    inform_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    last_inform_ts: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_inform_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)


class DeviceSnapshotRecord(Base):
    __tablename__ = "device_snapshots"

    mac: Mapped[str] = mapped_column(String(17), primary_key=True)
    vendor: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    ip: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    unifi_model: Mapped[str] = mapped_column(String(64), nullable=False)
    firmware: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    uptime_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    communicating: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cpu_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mem_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ports_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wireless_clients: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    arp_entries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_seen: Mapped[float] = mapped_column(Float, nullable=False, default=time.time)


class AuditEventRecord(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False, default=time.time, index=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    vendor: Mapped[str] = mapped_column(String(32), nullable=False, default="system")
    device_mac: Mapped[str] = mapped_column(String(17), nullable=False, default="")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)


def normalize_database_url(url: str) -> str:
    """Normalize standard postgres:// or postgresql:// URLs to SQLAlchemy asyncpg driver."""
    u = url.strip()
    if u.startswith("postgres://"):
        return "postgresql+asyncpg://" + u[len("postgres://") :]
    if u.startswith("postgresql://"):
        return "postgresql+asyncpg://" + u[len("postgresql://") :]
    if u.startswith("sqlite:///") and "+aiosqlite" not in u:
        return "sqlite+aiosqlite:///" + u[len("sqlite:///") :]
    return u


class Database:
    """Async PostgreSQL / SQLite persistence manager for UniFi Bridge."""

    def __init__(self, database_url: str) -> None:
        self.raw_url = database_url
        self.url = normalize_database_url(database_url)
        self.backend = "postgresql" if self.url.startswith("postgresql") else "sqlite"
        self._engine: AsyncEngine = create_async_engine(self.url, pool_pre_ping=True)
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)
        self.connected: bool = False

    async def init_schema(self) -> None:
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.connected = True
        logger.info("Database initialized (%s)", self.backend)

    async def close(self) -> None:
        await self._engine.dispose()
        self.connected = False

    async def ping(self) -> bool:
        try:
            async with self._session_factory() as session:
                await session.execute(select(func.count(AuditEventRecord.id)))
            self.connected = True
            return True
        except Exception as exc:
            logger.warning("Database health check failed: %s", exc)
            self.connected = False
            return False

    # ------------------------------------------------------------------
    # Config persistence
    # ------------------------------------------------------------------
    async def load_config(self) -> BridgeConfig | None:
        async with self._session_factory() as session:
            rec = await session.get(ConfigRecord, 1)
            if rec is None:
                return None
            return BridgeConfig.model_validate(json.loads(rec.config_json))

    async def save_config(self, config: BridgeConfig) -> None:
        payload = json.dumps(config.model_dump(mode="json"))
        now = time.time()
        async with self._session_factory() as session:
            rec = await session.get(ConfigRecord, 1)
            if rec is None:
                session.add(ConfigRecord(id=1, config_json=payload, updated_at=now))
            else:
                rec.config_json = payload
                rec.updated_at = now
            await session.commit()

    # ------------------------------------------------------------------
    # Adoption State persistence
    # ------------------------------------------------------------------
    async def load_all_states(self) -> dict[str, DeviceAdoptState]:
        async with self._session_factory() as session:
            rows = (await session.execute(select(DeviceStateRecord))).scalars().all()
            return {
                row.mac: DeviceAdoptState(
                    mac=row.mac,
                    authkey=row.authkey,
                    cfgversion=row.cfgversion,
                    adopted=row.adopted,
                    bootid=row.bootid,
                    inform_url=row.inform_url,
                    interval=row.interval,
                    last_inform_ts=row.last_inform_ts,
                    last_inform_ok=row.last_inform_ok,
                    last_error=row.last_error,
                )
                for row in rows
            }

    async def upsert_state(self, state: DeviceAdoptState) -> None:
        now = time.time()
        async with self._session_factory() as session:
            rec = await session.get(DeviceStateRecord, state.mac.lower())
            if rec is None:
                session.add(
                    DeviceStateRecord(
                        mac=state.mac.lower(),
                        authkey=state.authkey,
                        cfgversion=state.cfgversion,
                        adopted=state.adopted,
                        bootid=state.bootid,
                        inform_url=state.inform_url,
                        interval=state.interval,
                        last_inform_ts=state.last_inform_ts,
                        last_inform_ok=state.last_inform_ok,
                        last_error=state.last_error,
                        updated_at=now,
                    )
                )
            else:
                rec.authkey = state.authkey
                rec.cfgversion = state.cfgversion
                rec.adopted = state.adopted
                rec.bootid = state.bootid
                rec.inform_url = state.inform_url
                rec.interval = state.interval
                rec.last_inform_ts = state.last_inform_ts
                rec.last_inform_ok = state.last_inform_ok
                rec.last_error = state.last_error
                rec.updated_at = now
            await session.commit()

    # ------------------------------------------------------------------
    # Device Snapshots persistence
    # ------------------------------------------------------------------
    async def upsert_snapshot(self, snap: DeviceSnapshot, communicating: bool) -> None:
        now = time.time()
        sta_count = sum(len(v.stations) for v in snap.vaps)
        async with self._session_factory() as session:
            rec = await session.get(DeviceSnapshotRecord, snap.mac.lower())
            if rec is None:
                session.add(
                    DeviceSnapshotRecord(
                        mac=snap.mac.lower(),
                        vendor=snap.vendor,
                        name=snap.name,
                        ip=snap.ip,
                        role=snap.role.value,
                        unifi_model=snap.unifi_model,
                        firmware=snap.firmware_version,
                        uptime_seconds=snap.uptime_seconds,
                        communicating=communicating,
                        cpu_pct=snap.sys_stats.cpu_pct,
                        mem_pct=snap.sys_stats.mem_pct,
                        ports_count=len(snap.ports),
                        wireless_clients=sta_count,
                        arp_entries=len(snap.arp_table),
                        last_seen=now,
                    )
                )
            else:
                rec.vendor = snap.vendor
                rec.name = snap.name
                rec.ip = snap.ip
                rec.role = snap.role.value
                rec.unifi_model = snap.unifi_model
                rec.firmware = snap.firmware_version
                rec.uptime_seconds = snap.uptime_seconds
                rec.communicating = communicating
                rec.cpu_pct = snap.sys_stats.cpu_pct
                rec.mem_pct = snap.sys_stats.mem_pct
                rec.ports_count = len(snap.ports)
                rec.wireless_clients = sta_count
                rec.arp_entries = len(snap.arp_table)
                rec.last_seen = now
            await session.commit()

    # ------------------------------------------------------------------
    # Audit Events
    # ------------------------------------------------------------------
    async def log_event(
        self,
        event_type: str,
        message: str,
        *,
        level: str = "INFO",
        vendor: str = "system",
        device_mac: str = "",
    ) -> None:
        async with self._session_factory() as session:
            session.add(
                AuditEventRecord(
                    created_at=time.time(),
                    level=level.upper(),
                    vendor=vendor,
                    device_mac=device_mac.lower() if device_mac else "",
                    event_type=event_type,
                    message=message,
                )
            )
            await session.commit()

    async def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        async with self._session_factory() as session:
            stmt = select(AuditEventRecord).order_by(desc(AuditEventRecord.id)).limit(limit)
            rows = (await session.execute(stmt)).scalars().all()
            return [
                {
                    "id": r.id,
                    "created_at": r.created_at,
                    "level": r.level,
                    "vendor": r.vendor,
                    "device_mac": r.device_mac,
                    "event_type": r.event_type,
                    "message": r.message,
                }
                for r in rows
            ]

    async def count_events(self) -> int:
        async with self._session_factory() as session:
            result = await session.execute(select(func.count(AuditEventRecord.id)))
            return int(result.scalar() or 0)
