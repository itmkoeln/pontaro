"""Persistent adoption & session state store for virtual UniFi devices."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from unifi_bridge.protocol.packet import DEFAULT_AUTHKEY_HEX


@dataclass
class DeviceAdoptState:
    mac: str
    authkey: str = DEFAULT_AUTHKEY_HEX
    cfgversion: str = "?"
    adopted: bool = False
    bootid: int = 1
    inform_url: str = ""
    interval: int = 15
    last_inform_ts: float = 0.0
    last_inform_ok: bool = False
    last_error: str = ""


class StateStore:
    """Thread-safe / atomic JSON persistence for device adoption keys and cfgversions."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._devices: dict[str, DeviceAdoptState] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for mac, entry in raw.items():
                    if isinstance(entry, dict):
                        self._devices[mac.lower()] = DeviceAdoptState(
                            mac=mac.lower(),
                            authkey=entry.get("authkey", DEFAULT_AUTHKEY_HEX),
                            cfgversion=entry.get("cfgversion", "?"),
                            adopted=bool(entry.get("adopted", False)),
                            bootid=int(entry.get("bootid", 1)),
                            inform_url=str(entry.get("inform_url", "")),
                            interval=int(entry.get("interval", 15)),
                            last_inform_ts=float(entry.get("last_inform_ts", 0.0)),
                            last_inform_ok=bool(entry.get("last_inform_ok", False)),
                            last_error=str(entry.get("last_error", "")),
                        )
        except Exception:
            # Start clean if state file is unreadable; do not crash boot.
            self._devices = {}

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(self._path.suffix + ".tmp")
        serialized = {mac: asdict(state) for mac, state in self._devices.items()}
        tmp_path.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    def get_or_create(self, mac: str, default_inform_url: str = "") -> DeviceAdoptState:
        key = mac.lower()
        state = self._devices.get(key)
        if state is None:
            state = DeviceAdoptState(
                mac=key,
                authkey=DEFAULT_AUTHKEY_HEX,
                cfgversion="?",
                adopted=False,
                bootid=int(time.time()),
                inform_url=default_inform_url,
            )
            self._devices[key] = state
            self.save()
        return state

    def reset_adoption(self, mac: str) -> DeviceAdoptState | None:
        key = mac.lower()
        state = self._devices.get(key)
        if state is None:
            return None
        state.authkey = DEFAULT_AUTHKEY_HEX
        state.cfgversion = "?"
        state.adopted = False
        state.last_error = ""
        self.save()
        return state

    def all_states(self) -> dict[str, DeviceAdoptState]:
        return dict(self._devices)
