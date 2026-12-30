"""Configuration schema and YAML loader with environment variable expansion."""

from __future__ import annotations

import ipaddress
import json
import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-(.*?))?\}")


def _expand_env(value: object) -> object:
    if isinstance(value, str):
        def _repl(match: re.Match[str]) -> str:
            var_name = match.group(1)
            default = match.group(2)
            env_val = os.environ.get(var_name)
            if env_val is not None:
                return env_val
            if default is not None:
                return default
            raise ValueError(f"Environment variable '{var_name}' is not set and has no default")

        return _ENV_PATTERN.sub(_repl, value)
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    return value


def normalize_mac(mac: str) -> str:
    """Normalize any MAC string to lowercase colon-separated format."""
    cleaned = re.sub(r"[^0-9a-fA-F]", "", mac).lower()
    if len(cleaned) != 12:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))


def _normalize_http_url(value: Any, *, default_scheme: str = "https") -> Any:
    if not isinstance(value, str):
        return value
    raw = value.strip().rstrip("/")
    if not raw:
        return raw
    if "://" not in raw:
        return f"{default_scheme}://{raw}"
    return raw


class UnifiConfig(BaseModel):
    inform_url: str = Field(
        ...,
        description="Full UniFi Controller inform URL, e.g. http://192.168.1.10:8080/inform",
    )
    verify_ssl: bool = False
    cipher: Literal["gcm", "cbc"] = "gcm"
    compress: bool = True
    inform_interval_seconds: int = Field(default=15, ge=5, le=300)
    request_timeout_seconds: float = Field(default=10.0, ge=2.0, le=60.0)
    # UniFi Controller Management API (for Config Import -> UniFi)
    controller_url: str | None = Field(
        default=None,
        description="UniFi Controller Management URL, e.g. https://192.168.1.10:8443 or https://192.168.1.10:11443",
    )

    @field_validator("controller_url", mode="before")
    @classmethod
    def _norm_controller_url(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _normalize_http_url(v, default_scheme="https")
    site: str = Field(default="default", description="UniFi site name (usually 'default')")
    username: str | None = None
    password: str | None = None
    api_key: str | None = Field(
        default=None,
        description="Optional UniFi Network API Key (X-API-KEY)",
    )
    is_unifi_os: Literal["auto", "true", "false"] = "auto"
    allow_unifi_updates: bool = Field(
        default=False,
        description="Opt-in: allow UniFi Controller 'upgrade' button to trigger native vendor firmware updates",
    )
    align_unifi_firmware_version: bool = Field(
        default=True,
        description="Report the UniFi Controller's expected current firmware version per model so devices appear 'Up to Date' (auto-learned from stat/device)",
    )
    allow_unifi_provisioning: bool = Field(
        default=False,
        description="Safe-Mode (default False): only push UniFi system_cfg port/PoE/VLAN/radio overrides to hardware when explicitly enabled",
    )
    poll_grace_failures: int = Field(
        default=2,
        ge=0,
        le=20,
        description="Consecutive transient adapter poll failures buffered with heartbeat informs before marking devices offline",
    )
    staged_rollout: bool = Field(
        default=False,
        description="Pause newly discovered (unadopted) devices initially so they can be enabled 1-by-1 in the WebUI",
    )
    auto_backup_keep: int = Field(
        default=7,
        ge=0,
        le=90,
        description="Number of automatic rotating JSON config+authkey backups kept in <state_dir>/backups/ (0 disables)",
    )


class ApiServerConfig(BaseModel):
    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = Field(default=8090, ge=1, le=65535)
    admin_username: str | None = Field(
        default=None,
        description="Optional HTTP Basic Auth username for WebUI/API (env: PONTARO_ADMIN_USER)",
    )
    admin_password: str | None = Field(
        default=None,
        description="Optional HTTP Basic Auth password for WebUI/API (env: PONTARO_ADMIN_PASS)",
    )
    tls_certfile: str | None = Field(
        default=None,
        description="Optional TLS certificate PEM path for native HTTPS on port 8090 (env: API_TLS_CERTFILE)",
    )
    tls_keyfile: str | None = Field(
        default=None,
        description="Optional TLS private key PEM path for native HTTPS on port 8090 (env: API_TLS_KEYFILE)",
    )
    allowed_cidrs: list[str] = Field(
        default_factory=list,
        description="Optional IP/CIDR allowlist for WebUI & API (e.g. 10.11.0.0/24, 10.8.0.0/24); empty allows all",
    )
    trust_proxy_headers: bool = Field(
        default=True,
        description="Evaluate X-Forwarded-For / X-Real-IP headers behind reverse proxies like Nginx Proxy Manager",
    )

    @field_validator("allowed_cidrs", mode="before")
    @classmethod
    def _validate_allowed_cidrs(cls, value: Any) -> list[str]:
        if value is None or value == "":
            return []
        raw_items = (
            [p.strip() for p in re.split(r"[\s,;]+", value) if p.strip()]
            if isinstance(value, str)
            else [str(x).strip() for x in value if str(x).strip()]
        )
        normalized: list[str] = []
        for item in raw_items:
            try:
                net = ipaddress.ip_network(item, strict=False)
            except ValueError as exc:
                raise ValueError(f"Ungültiger IP-Bereich/CIDR: '{item}'") from exc
            normalized.append(str(net))
        return normalized


class AlertConfig(BaseModel):
    enabled: bool = False
    webhook_url: str | None = Field(
        default=None,
        description="Webhook URL for Discord, Slack, Gotify, or generic HTTP POST alerts (env: ALERT_WEBHOOK_URL)",
    )


class OpnsenseConfig(BaseModel):
    enabled: bool = True
    name: str = "OPNsense-Gateway"
    url: str = Field(..., description="OPNsense base URL, e.g. https://192.168.1.1")
    api_key: str
    api_secret: str
    verify_ssl: bool = False
    poll_interval_seconds: int = Field(default=15, ge=5, le=300)
    request_timeout_seconds: float = Field(default=10.0, ge=2.0, le=60.0)
    mac: str | None = Field(
        default=None,
        description="Optional override MAC address for UniFi adoption; auto-detected from WAN/LAN if omitted",
    )
    unifi_model: str = Field(
        default="UXGPRO",
        description="UniFi model identifier to present (e.g. UXGPRO, UGW4, UGW3)",
    )
    wan_interface: str = Field(default="wan", description="OPNsense primary WAN interface name")
    wan2_interface: str | None = Field(
        default=None,
        description="Optional OPNsense secondary WAN interface name (e.g. 'opt1' for Dual-WAN)",
    )
    wan_mode: Literal["failover", "load_balance"] = Field(
        default="failover",
        description="Dual-WAN mode: 'failover' (active/backup via dpinger) or 'load_balance' (combined throughput)",
    )
    wan1_isp_name: str | None = Field(
        default=None,
        description="Optional WAN1 ISP/provider name for UniFi Internet view (e.g. 'Deutsche Telekom AG')",
    )
    wan2_isp_name: str | None = Field(
        default=None,
        description="Optional WAN2 ISP/provider name for UniFi Internet view (e.g. 'O2 Deutschland')",
    )
    wan1_public_ip: str | None = Field(
        default=None,
        description="Optional WAN1 public IPv4 or DynDNS hostname for live GeoIP/ASN lookup behind NAT",
    )
    wan2_public_ip: str | None = Field(
        default=None,
        description="Optional WAN2 public IPv4 or DynDNS hostname for live GeoIP/ASN lookup behind NAT",
    )
    auto_isp_lookup: bool = Field(
        default=True,
        description="Resolve real ISP/ASN/GeoIP via ipwho.is (cached 6h) for public WAN IPs or active default WAN1",
    )
    block_alias: str = Field(
        default="unifi_bridge_blocked",
        description="OPNsense firewall alias name used for client blocking",
    )

    @field_validator("url", mode="before")
    @classmethod
    def _norm_url(cls, v: Any) -> Any:
        return _normalize_http_url(v, default_scheme="https")

    @field_validator("mac")
    @classmethod
    def _validate_mac(cls, v: str | None) -> str | None:
        return normalize_mac(v) if v else None


class PfsenseConfig(BaseModel):
    enabled: bool = True
    name: str = "pfSense-Gateway"
    url: str = Field(..., description="pfSense base URL (with pfSense-pkg-RESTAPI v2), e.g. https://192.168.1.1")
    api_key: str | None = Field(default=None, description="X-API-Key token from pfSense REST API v2")
    username: str | None = Field(default=None, description="Optional Basic Auth username")
    password: str | None = Field(default=None, description="Optional Basic Auth password")
    verify_ssl: bool = False
    poll_interval_seconds: int = Field(default=15, ge=5, le=300)
    request_timeout_seconds: float = Field(default=10.0, ge=2.0, le=60.0)
    mac: str | None = Field(default=None, description="Optional override MAC address for UniFi adoption")
    unifi_model: str = Field(default="UXGPRO", description="UniFi model identifier to present (e.g. UXGPRO, UGW4, UGW3)")
    wan_interface: str = Field(default="wan", description="pfSense primary WAN interface name")
    wan2_interface: str | None = Field(default=None, description="Optional pfSense secondary WAN interface (e.g. opt1)")
    block_alias: str = Field(default="unifi_bridge_blocked", description="pfSense firewall alias name used for client blocking")

    @field_validator("url", mode="before")
    @classmethod
    def _norm_url(cls, v: Any) -> Any:
        return _normalize_http_url(v, default_scheme="https")

    @field_validator("mac")
    @classmethod
    def _validate_mac(cls, v: str | None) -> str | None:
        return normalize_mac(v) if v else None


class OmadaConfig(BaseModel):
    enabled: bool = True
    name: str = "Omada-Controller"
    url: str = Field(..., description="Omada Controller base URL, e.g. https://192.168.1.20:8043")
    omadac_id: str = Field(..., description="Omada Controller ID (omadacId)")
    site_id: str = Field(..., description="Omada Site ID (or 'Default' for Web API)")
    auth_mode: Literal["openapi", "webapi"] = "openapi"
    # OpenAPI OAuth2 client_credentials
    client_id: str | None = None
    client_secret: str | None = None
    # Web API fallback credentials
    username: str | None = None
    password: str | None = None
    verify_ssl: bool = False
    poll_interval_seconds: int = Field(default=15, ge=5, le=300)
    request_timeout_seconds: float = Field(default=12.0, ge=2.0, le=60.0)
    ap_model: str = Field(default="U6-Pro", description="UniFi model for Omada EAPs")
    switch_model: str = Field(default="US24P250", description="UniFi model for Omada Switches")
    gateway_model: str = Field(default="UGW3", description="UniFi model for Omada Gateways")
    include_macs: list[str] = Field(default_factory=list)
    exclude_macs: list[str] = Field(default_factory=list)

    @field_validator("url", mode="before")
    @classmethod
    def _norm_url(cls, v: Any) -> Any:
        return _normalize_http_url(v, default_scheme="https")

    @field_validator("include_macs", "exclude_macs")
    @classmethod
    def _validate_mac_list(cls, values: list[str]) -> list[str]:
        return [normalize_mac(m) for m in values]


class MikrotikDeviceConfig(BaseModel):
    name: str
    url: str = Field(..., description="RouterOS v7 base URL, e.g. https://192.168.1.2")
    username: str
    password: str
    verify_ssl: bool = False
    role: Literal["auto", "switch", "ap", "gateway"] = "auto"
    mac: str | None = Field(
        default=None,
        description="Optional override MAC for UniFi adoption; auto-detected from bridge/ether1 if omitted",
    )
    unifi_model: str | None = Field(
        default=None,
        description="Optional UniFi model override (defaults by role: US24P250 / U6-Pro / UGW3)",
    )
    poll_interval_seconds: int = Field(default=15, ge=5, le=300)
    request_timeout_seconds: float = Field(default=10.0, ge=2.0, le=60.0)
    block_address_list: str = Field(
        default="unifi_bridge_blocked",
        description="RouterOS firewall address-list used for client blocking",
    )

    @field_validator("url", mode="before")
    @classmethod
    def _norm_url(cls, v: Any) -> Any:
        return _normalize_http_url(v, default_scheme="https")

    @field_validator("mac")
    @classmethod
    def _validate_mac(cls, v: str | None) -> str | None:
        return normalize_mac(v) if v else None


class FritzboxDeviceConfig(BaseModel):
    name: str

    @field_validator("url", mode="before")
    @classmethod
    def _norm_url(cls, v: Any) -> Any:
        return _normalize_http_url(v, default_scheme="https")
    url: str = Field(..., description="FRITZ!Box TR-064 URL, e.g. https://10.0.0.1:49443 or http://10.0.0.1:49000")
    username: str = ""
    password: str = ""
    verify_ssl: bool = False
    role: Literal["auto", "gateway", "ap", "switch", "wan_feed_only"] = "auto"
    mirror_to_gateway_wan: Literal["none", "wan1", "wan2"] = Field(
        default="none",
        description="Mirror this FRITZ!Box's real public IPv4/IPv6, GeoIP/ISP & line telemetry into the active Gateway's WAN1 or WAN2",
    )
    mirror_ip_families: Literal["both", "ipv4", "ipv6"] = Field(
        default="both",
        description="Which public IP families to mirror to the Gateway WAN (both, ipv4, ipv6)",
    )
    model_hint: str = "auto"
    mac: str | None = Field(
        default=None,
        description="Optional override MAC address for UniFi adoption",
    )
    unifi_model: str | None = None
    poll_interval_seconds: int = Field(default=20, ge=5, le=300)
    request_timeout_seconds: float = Field(default=10.0, ge=2.0, le=60.0)

    @field_validator("mac")
    @classmethod
    def _validate_mac(cls, v: str | None) -> str | None:
        return normalize_mac(v) if v else None


class BridgeConfig(BaseModel):
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str | None = Field(
        default=None,
        description="Optional SQLAlchemy/PostgreSQL URL, e.g. postgresql+asyncpg://user:pass@postgres:5432/unifi_bridge",
    )
    state_file: str = "/data/state.json"
    runtime_config_file: str = "/data/config.json"
    disabled_macs: list[str] = Field(
        default_factory=list,
        description="Device MACs paused from communicating with the UniFi Controller",
    )
    unifi: UnifiConfig
    api: ApiServerConfig = Field(default_factory=ApiServerConfig)
    alerts: AlertConfig = Field(default_factory=AlertConfig)
    opnsense: OpnsenseConfig | None = None
    pfsense: PfsenseConfig | None = None
    omada: OmadaConfig | None = None
    mikrotik: list[MikrotikDeviceConfig] = Field(default_factory=list)
    fritzbox: list[FritzboxDeviceConfig] = Field(default_factory=list)

    @field_validator("disabled_macs")
    @classmethod
    def _validate_disabled_macs(cls, values: list[str]) -> list[str]:
        return sorted({normalize_mac(m) for m in values})


def save_runtime_config(config: BridgeConfig, path: str | Path | None = None) -> Path:
    """Persist BridgeConfig atomically to /data/config.json for WebUI changes."""
    target = Path(path or config.runtime_config_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_suffix(target.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(config.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    os.replace(tmp_path, target)
    return target


def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None or val == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def load_config_from_env() -> BridgeConfig:
    """Build BridgeConfig directly from environment variables (ideal for Portainer Stacks)."""
    inline_yaml = os.environ.get("UNIFI_BRIDGE_CONFIG_YAML", "").strip()
    if inline_yaml:
        raw = yaml.safe_load(inline_yaml)
        if not isinstance(raw, dict):
            raise ValueError("UNIFI_BRIDGE_CONFIG_YAML must be a YAML mapping")
        return BridgeConfig.model_validate(_expand_env(raw))

    inform_url = os.environ.get("UNIFI_INFORM_URL", "").strip()
    if not inform_url:
        raise ValueError(
            "Neither config file nor UNIFI_INFORM_URL / UNIFI_BRIDGE_CONFIG_YAML is configured"
        )

    data: dict[str, object] = {
        "log_level": os.environ.get("LOG_LEVEL", "INFO").upper(),
        "database_url": os.environ.get("DATABASE_URL") or None,
        "state_file": os.environ.get("STATE_FILE", "/data/state.json"),
        "unifi": {
            "inform_url": inform_url,
            "verify_ssl": _env_bool("UNIFI_VERIFY_SSL", False),
            "cipher": os.environ.get("UNIFI_CIPHER", "gcm").lower(),
            "compress": _env_bool("UNIFI_COMPRESS", True),
            "inform_interval_seconds": int(os.environ.get("UNIFI_INFORM_INTERVAL", "15")),
            "controller_url": os.environ.get("UNIFI_CONTROLLER_URL") or None,
            "site": os.environ.get("UNIFI_SITE", "default"),
            "username": os.environ.get("UNIFI_USERNAME") or None,
            "password": os.environ.get("UNIFI_PASSWORD") or None,
            "api_key": os.environ.get("UNIFI_API_KEY") or None,
            "is_unifi_os": os.environ.get("UNIFI_IS_OS", "auto").lower(),
            "allow_unifi_updates": _env_bool("UNIFI_ALLOW_UPDATES", False),
            "align_unifi_firmware_version": _env_bool("UNIFI_ALIGN_FIRMWARE_VERSION", True),
            "allow_unifi_provisioning": _env_bool("UNIFI_ALLOW_PROVISIONING", False),
            "poll_grace_failures": int(os.environ.get("UNIFI_POLL_GRACE_FAILURES", "2")),
            "staged_rollout": _env_bool("UNIFI_STAGED_ROLLOUT", False),
            "auto_backup_keep": int(os.environ.get("AUTO_BACKUP_KEEP", "7")),
        },
        "api": {
            "enabled": _env_bool("API_ENABLED", True),
            "host": os.environ.get("API_HOST", "0.0.0.0"),
            "port": int(os.environ.get("API_PORT", "8090")),
            "admin_username": os.environ.get("PONTARO_ADMIN_USER") or None,
            "admin_password": os.environ.get("PONTARO_ADMIN_PASS") or None,
            "allowed_cidrs": os.environ.get("API_ALLOWED_CIDRS", ""),
            "trust_proxy_headers": _env_bool("API_TRUST_PROXY_HEADERS", True),
        },
    }

    if _env_bool("OPNSENSE_ENABLED", bool(os.environ.get("OPNSENSE_URL"))):
        opn_url = os.environ.get("OPNSENSE_URL", "").strip()
        if opn_url:
            opn_cfg: dict[str, object] = {
                "enabled": True,
                "name": os.environ.get("OPNSENSE_NAME", "OPNsense-GW"),
                "url": opn_url,
                "api_key": os.environ.get("OPNSENSE_API_KEY", ""),
                "api_secret": os.environ.get("OPNSENSE_API_SECRET", ""),
                "verify_ssl": _env_bool("OPNSENSE_VERIFY_SSL", False),
                "poll_interval_seconds": int(os.environ.get("OPNSENSE_POLL_INTERVAL", "15")),
                "unifi_model": os.environ.get("OPNSENSE_UNIFI_MODEL", "UXGPRO"),
                "wan_interface": os.environ.get("OPNSENSE_WAN_INTERFACE", "wan"),
                "wan2_interface": os.environ.get("OPNSENSE_WAN2_INTERFACE") or None,
                "block_alias": os.environ.get("OPNSENSE_BLOCK_ALIAS", "unifi_bridge_blocked"),
            }
            if os.environ.get("OPNSENSE_MAC"):
                opn_cfg["mac"] = os.environ["OPNSENSE_MAC"]
            data["opnsense"] = opn_cfg

    if _env_bool("OMADA_ENABLED", bool(os.environ.get("OMADA_URL"))):
        omada_url = os.environ.get("OMADA_URL", "").strip()
        if omada_url:
            omada_cfg: dict[str, object] = {
                "enabled": True,
                "name": os.environ.get("OMADA_NAME", "Omada-SDN"),
                "url": omada_url,
                "omadac_id": os.environ.get("OMADA_ID", ""),
                "site_id": os.environ.get("OMADA_SITE_ID", ""),
                "auth_mode": os.environ.get("OMADA_AUTH_MODE", "openapi").lower(),
                "client_id": os.environ.get("OMADA_CLIENT_ID") or None,
                "client_secret": os.environ.get("OMADA_CLIENT_SECRET") or None,
                "username": os.environ.get("OMADA_USERNAME") or None,
                "password": os.environ.get("OMADA_PASSWORD") or None,
                "verify_ssl": _env_bool("OMADA_VERIFY_SSL", False),
                "poll_interval_seconds": int(os.environ.get("OMADA_POLL_INTERVAL", "15")),
                "ap_model": os.environ.get("OMADA_AP_MODEL", "U6-Pro"),
                "switch_model": os.environ.get("OMADA_SWITCH_MODEL", "US24P250"),
                "gateway_model": os.environ.get("OMADA_GATEWAY_MODEL", "UGW3"),
            }
            data["omada"] = omada_cfg

    pf_url = os.environ.get("PFSENSE_URL", "").strip()
    if pf_url and _env_bool("PFSENSE_ENABLED", True):
        pf_cfg: dict[str, object] = {
            "enabled": True,
            "name": os.environ.get("PFSENSE_NAME", "pfSense-Gateway"),
            "url": pf_url,
            "api_key": os.environ.get("PFSENSE_API_KEY", "").strip() or None,
            "username": os.environ.get("PFSENSE_USERNAME", "").strip() or None,
            "password": os.environ.get("PFSENSE_PASSWORD", "").strip() or None,
            "verify_ssl": _env_bool("PFSENSE_VERIFY_SSL", False),
            "poll_interval_seconds": int(os.environ.get("PFSENSE_POLL_INTERVAL", "15")),
            "unifi_model": os.environ.get("PFSENSE_UNIFI_MODEL", "UXGPRO"),
            "wan_interface": os.environ.get("PFSENSE_WAN_INTERFACE", "wan"),
            "wan2_interface": os.environ.get("PFSENSE_WAN2_INTERFACE", "").strip() or None,
            "block_alias": os.environ.get("PFSENSE_BLOCK_ALIAS", "unifi_bridge_blocked"),
        }
        if os.environ.get("PFSENSE_MAC"):
            pf_cfg["mac"] = os.environ["PFSENSE_MAC"]
        data["pfsense"] = pf_cfg

    # MikroTik devices: numbered MIKROTIK_1_URL, MIKROTIK_2_URL, ... (up to 32)
    mikrotik_list: list[dict[str, object]] = []
    for idx in range(1, 33):
        mt_url = os.environ.get(f"MIKROTIK_{idx}_URL", "").strip()
        if not mt_url:
            continue
        mt_cfg: dict[str, object] = {
            "name": os.environ.get(f"MIKROTIK_{idx}_NAME", f"MikroTik-{idx}"),
            "url": mt_url,
            "username": os.environ.get(f"MIKROTIK_{idx}_USER") or os.environ.get("MIKROTIK_USER", "admin"),
            "password": os.environ.get(f"MIKROTIK_{idx}_PASS") or os.environ.get("MIKROTIK_PASS", ""),
            "verify_ssl": _env_bool(f"MIKROTIK_{idx}_VERIFY_SSL", False),
            "role": os.environ.get(f"MIKROTIK_{idx}_ROLE", "auto").lower(),
            "poll_interval_seconds": int(os.environ.get(f"MIKROTIK_{idx}_POLL_INTERVAL", "15")),
            "block_address_list": os.environ.get(f"MIKROTIK_{idx}_BLOCK_LIST", "unifi_bridge_blocked"),
        }
        if os.environ.get(f"MIKROTIK_{idx}_MAC"):
            mt_cfg["mac"] = os.environ[f"MIKROTIK_{idx}_MAC"]
        if os.environ.get(f"MIKROTIK_{idx}_MODEL"):
            mt_cfg["unifi_model"] = os.environ[f"MIKROTIK_{idx}_MODEL"]
        mikrotik_list.append(mt_cfg)
    if mikrotik_list:
        data["mikrotik"] = mikrotik_list

    # AVM FRITZ!Box devices: numbered FRITZBOX_1_URL .. FRITZBOX_16_URL
    fritz_list: list[dict[str, object]] = []
    for idx in range(1, 17):
        fb_url = os.environ.get(f"FRITZBOX_{idx}_URL", "").strip()
        if not fb_url:
            continue
        fb_cfg: dict[str, object] = {
            "name": os.environ.get(f"FRITZBOX_{idx}_NAME", f"FRITZ!Box-{idx}"),
            "url": fb_url,
            "username": os.environ.get(f"FRITZBOX_{idx}_USER") or os.environ.get("FRITZBOX_USER", ""),
            "password": os.environ.get(f"FRITZBOX_{idx}_PASS") or os.environ.get("FRITZBOX_PASS", ""),
            "verify_ssl": _env_bool(f"FRITZBOX_{idx}_VERIFY_SSL", False),
            "role": os.environ.get(f"FRITZBOX_{idx}_ROLE", "auto").lower(),
            "model_hint": os.environ.get(f"FRITZBOX_{idx}_MODEL", "auto"),
            "poll_interval_seconds": int(os.environ.get(f"FRITZBOX_{idx}_POLL_INTERVAL", "20")),
        }
        if os.environ.get(f"FRITZBOX_{idx}_MAC"):
            fb_cfg["mac"] = os.environ[f"FRITZBOX_{idx}_MAC"]
        fritz_list.append(fb_cfg)
    if fritz_list:
        data["fritzbox"] = fritz_list

    return BridgeConfig.model_validate(data)


def default_bootstrap_config() -> BridgeConfig:
    """Minimal fallback config so the WebUI can boot and let the user configure everything."""
    return BridgeConfig(
        database_url=os.environ.get("DATABASE_URL") or None,
        state_file=os.environ.get("STATE_FILE", "/data/state.json"),
        runtime_config_file=os.environ.get("RUNTIME_CONFIG_FILE", "/data/config.json"),
        unifi=UnifiConfig(inform_url="http://192.168.1.10:8080/inform"),
        api=ApiServerConfig(
            enabled=True,
            host=os.environ.get("API_HOST", "0.0.0.0"),
            port=int(os.environ.get("API_PORT", "8090")),
            admin_username=os.environ.get("PONTARO_ADMIN_USER") or None,
            admin_password=os.environ.get("PONTARO_ADMIN_PASS") or None,
            tls_certfile=os.environ.get("API_TLS_CERTFILE") or None,
            tls_keyfile=os.environ.get("API_TLS_KEYFILE") or None,
        ),
        alerts=AlertConfig(
            enabled=bool(os.environ.get("ALERT_WEBHOOK_URL", "").strip()),
            webhook_url=os.environ.get("ALERT_WEBHOOK_URL", "").strip() or None,
        ),
    )


def load_config(path: str | Path, *, allow_bootstrap: bool = False) -> BridgeConfig:
    """Load config from runtime WebUI file, YAML file, or environment variables."""
    runtime_path = Path(os.environ.get("RUNTIME_CONFIG_FILE", "/data/config.json"))
    if runtime_path.exists():
        raw_rt = json.loads(runtime_path.read_text(encoding="utf-8"))
        return BridgeConfig.model_validate(raw_rt)

    if os.environ.get("UNIFI_BRIDGE_CONFIG_YAML", "").strip():
        return load_config_from_env()
    config_path = Path(path)
    if not config_path.exists():
        if os.environ.get("UNIFI_INFORM_URL", "").strip():
            return load_config_from_env()
        if allow_bootstrap:
            return default_bootstrap_config()
        raise FileNotFoundError(
            f"Configuration file not found: {config_path} (and UNIFI_INFORM_URL is not set)"
        )
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a YAML mapping")
    expanded = _expand_env(raw)
    return BridgeConfig.model_validate(expanded)
