"""Async UniFi Inform HTTP client handling adoption, key rotation, and controller commands."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from unifi_bridge.adapters.base import DeviceSnapshot
from unifi_bridge.config import UnifiConfig
from unifi_bridge.protocol.packet import (
    DEFAULT_AUTHKEY_HEX,
    InformPacketError,
    decode_packet,
    encode_packet,
)
from unifi_bridge.protocol.payload import build_inform_payload
from unifi_bridge.protocol.state import DeviceAdoptState, StateStore

logger = logging.getLogger(__name__)


@dataclass
class ControllerCommand:
    cmd_type: str  # "noop", "setparam", "reboot", "kick-sta", "block-sta", "unblock-sta", "set-default", etc.
    params: dict[str, Any] = field(default_factory=dict)


def parse_mgmt_cfg(mgmt_cfg: Any) -> dict[str, str]:
    """Parse UniFi mgmt_cfg which may be either a newline-delimited key=value string or a dict."""
    result: dict[str, str] = {}
    if isinstance(mgmt_cfg, dict):
        for k, v in mgmt_cfg.items():
            result[str(k).strip()] = str(v).strip()
        return result
    if isinstance(mgmt_cfg, str):
        for line in mgmt_cfg.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            result[k.strip()] = v.strip()
    return result


class UnifiInformClient:
    """Sends encrypted TNBU Inform packets to a UniFi Network Controller and parses responses."""

    def __init__(self, config: UnifiConfig, state_store: StateStore, http_client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._state = state_store
        self._owns_client = http_client is None
        self.learned_model_versions: dict[str, str] = {}
        self._http = http_client or httpx.AsyncClient(
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
            headers={
                "Content-Type": "application/x-binary",
                "User-Agent": "AirControl Agent v1.0",
            },
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    async def send_inform(self, snapshot: DeviceSnapshot) -> list[ControllerCommand]:
        """Send an Inform packet for a device, update adoption state, and return controller commands."""
        state = self._state.get_or_create(snapshot.mac, default_inform_url=self._config.inform_url)
        target_url = state.inform_url or self._config.inform_url
        payload = build_inform_payload(
            snapshot,
            state,
            target_url,
            allow_unifi_updates=self._config.allow_unifi_updates,
            align_unifi_firmware_version=self._config.align_unifi_firmware_version,
            learned_model_versions=self.learned_model_versions,
        )

        packet_bytes = encode_packet(
            mac=snapshot.mac,
            payload=payload,
            authkey_hex=state.authkey,
            cipher=self._config.cipher,
            compress=self._config.compress,
        )

        try:
            response = await self._http.post(target_url, content=packet_bytes)
        except httpx.HTTPError as exc:
            state.last_inform_ts = time.time()
            state.last_inform_ok = False
            state.last_error = f"HTTP transport error: {exc}"
            self._state.save()
            raise

        # HTTP 400 or 404 can occur if controller forgot the device or expects default key
        if response.status_code in (400, 404) and state.adopted:
            logger.warning(
                "UniFi Controller rejected adopted key for %s (HTTP %d); retrying with default key",
                snapshot.mac,
                response.status_code,
            )
            state.authkey = DEFAULT_AUTHKEY_HEX
            state.adopted = False
            state.cfgversion = "?"
            self._state.save()
            retry_payload = build_inform_payload(
                snapshot,
                state,
                target_url,
                allow_unifi_updates=self._config.allow_unifi_updates,
                align_unifi_firmware_version=self._config.align_unifi_firmware_version,
                learned_model_versions=self.learned_model_versions,
            )
            retry_bytes = encode_packet(
                mac=snapshot.mac,
                payload=retry_payload,
                authkey_hex=DEFAULT_AUTHKEY_HEX,
                cipher=self._config.cipher,
                compress=self._config.compress,
            )
            response = await self._http.post(target_url, content=retry_bytes)

        if response.status_code != 200:
            state.last_inform_ts = time.time()
            state.last_inform_ok = False
            state.last_error = f"HTTP {response.status_code} from UniFi Controller"
            self._state.save()
            raise RuntimeError(f"UniFi inform failed for {snapshot.mac}: HTTP {response.status_code}")

        if not response.content:
            state.last_inform_ts = time.time()
            state.last_inform_ok = True
            state.last_error = ""
            self._state.save()
            return [ControllerCommand(cmd_type="noop")]

        decoded = self._decode_response(response.content, state)
        state.last_inform_ts = time.time()
        state.last_inform_ok = True
        state.last_error = ""

        commands = self._handle_response_payload(decoded.payload, state)
        self._state.save()
        return commands

    def _decode_response(self, raw: bytes, state: DeviceAdoptState):
        try:
            return decode_packet(raw, authkey_hex=state.authkey)
        except InformPacketError:
            if state.authkey != DEFAULT_AUTHKEY_HEX:
                return decode_packet(raw, authkey_hex=DEFAULT_AUTHKEY_HEX)
            raise

    def _handle_response_payload(
        self, resp: dict[str, Any], state: DeviceAdoptState
    ) -> list[ControllerCommand]:
        msg_type = str(resp.get("_type", "noop")).lower()
        commands: list[ControllerCommand] = []

        if "interval" in resp:
            try:
                interval = int(resp["interval"])
                if 5 <= interval <= 300:
                    state.interval = interval
            except (TypeError, ValueError):
                pass

        if msg_type == "noop":
            commands.append(ControllerCommand(cmd_type="noop", params=resp))
            return commands

        if msg_type == "setparam":
            mgmt_map = parse_mgmt_cfg(resp.get("mgmt_cfg"))
            new_authkey = mgmt_map.get("mgmt.authkey") or mgmt_map.get("authkey")
            new_cfgversion = (
                resp.get("cfgversion")
                or mgmt_map.get("mgmt.cfgversion")
                or mgmt_map.get("cfgversion")
            )
            new_inform_url = (
                mgmt_map.get("mgmt.servers.1.url")
                or mgmt_map.get("fwd_loc")
                or resp.get("inform_url")
            )

            if new_authkey and len(new_authkey) == 32:
                logger.info("Adopted device %s: received new authkey from UniFi Controller", state.mac)
                state.authkey = new_authkey
                state.adopted = True

            if new_cfgversion:
                state.cfgversion = str(new_cfgversion)

            if new_inform_url:
                state.inform_url = str(new_inform_url)

            commands.append(ControllerCommand(cmd_type="setparam", params=resp))
            return commands

        if msg_type == "cmd":
            cmd_name = str(resp.get("cmd", "")).lower()
            if cmd_name == "set-default":
                state.authkey = DEFAULT_AUTHKEY_HEX
                state.adopted = False
                state.cfgversion = "?"
            commands.append(ControllerCommand(cmd_type=cmd_name or "cmd", params=resp))
            return commands

        # Handle direct command types (e.g. _type: "reboot" or "upgrade")
        commands.append(ControllerCommand(cmd_type=msg_type, params=resp))
        return commands
