"""Real UniFi Network Controller Management REST API client (UniFi OS & Classic Controller)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import httpx

from unifi_bridge.config import UnifiConfig

logger = logging.getLogger(__name__)


class UnifiControllerApiClient:
    """Authenticates against UniFi Network Controller and reads/writes networks, WLANs, clients, and devices."""

    def __init__(self, config: UnifiConfig, http_client: httpx.AsyncClient | None = None) -> None:
        self._config = config
        self._base_url = self._resolve_controller_url(config).rstrip("/")
        self._site = config.site or "default"
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=self._base_url,
            verify=config.verify_ssl,
            timeout=httpx.Timeout(config.request_timeout_seconds),
        )
        self._is_unifi_os: bool | None = (
            True if config.is_unifi_os == "true" else (False if config.is_unifi_os == "false" else None)
        )
        self._csrf_token: str | None = None
        self._authenticated: bool = False

    @staticmethod
    def _resolve_controller_url(config: UnifiConfig) -> str:
        if config.controller_url:
            return config.controller_url
        parsed = urlparse(config.inform_url)
        host = parsed.hostname or "127.0.0.1"
        return f"https://{host}:8443"

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    def _api_prefix(self) -> str:
        if self._is_unifi_os:
            return f"/proxy/network/api/s/{self._site}"
        return f"/api/s/{self._site}"

    async def authenticate(self) -> None:
        if self._authenticated:
            return

        # 1. API Key mode (UniFi Network 9.x+ / 11.x Integration API)
        if self._config.api_key:
            self._http.headers["X-API-KEY"] = self._config.api_key
            if self._is_unifi_os is None:
                try:
                    probe = await self._http.get(f"/proxy/network/api/s/{self._site}/rest/networkconf")
                    self._is_unifi_os = probe.status_code == 200
                except httpx.HTTPError as exc:
                    raise RuntimeError(f"Verbindung zu {self._base_url} fehlgeschlagen: {exc}") from exc
            self._authenticated = True
            return

        if not self._config.username or not self._config.password:
            raise ValueError(
                "UniFi Controller Management API requires either 'api_key' or 'username' + 'password'"
            )

        creds = {"username": self._config.username, "password": self._config.password}

        # 2. Try UniFi OS login first if auto or true
        if self._is_unifi_os in (None, True):
            resp = await self._http.post("/api/auth/login", json=creds)
            if resp.status_code == 200:
                self._is_unifi_os = True
                csrf = resp.headers.get("x-csrf-token") or resp.headers.get("X-CSRF-Token")
                if csrf:
                    self._csrf_token = csrf
                    self._http.headers["X-CSRF-Token"] = csrf
                self._authenticated = True
                return
            if self._is_unifi_os is True:
                raise RuntimeError(f"UniFi OS login failed (HTTP {resp.status_code}): {resp.text[:200]}")

        # 3. Classic UniFi Controller login
        resp = await self._http.post("/api/login", json=creds)
        if resp.status_code != 200:
            raise RuntimeError(f"UniFi Controller login failed (HTTP {resp.status_code}): {resp.text[:200]}")
        self._is_unifi_os = False
        csrf = resp.cookies.get("csrf_token") or resp.headers.get("x-csrf-token")
        if csrf:
            self._csrf_token = csrf
            self._http.headers["X-CSRF-Token"] = csrf
        self._authenticated = True

    async def _request(self, method: str, endpoint: str, json_body: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        await self.authenticate()
        url = f"{self._api_prefix()}/{endpoint.lstrip('/')}"
        try:
            resp = await self._http.request(method, url, json=json_body)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Verbindung zu {self._base_url}{url} fehlgeschlagen: {exc}") from exc
        if resp.status_code == 401:
            self._authenticated = False
            await self.authenticate()
            resp = await self._http.request(method, url, json=json_body)
        if resp.status_code == 403 and method.upper() != "GET" and self._config.api_key and self._config.username and self._config.password:
            # UniFi Network 11.x Integration API keys can be read-only on legacy /rest/ endpoints;
            # fall back to local Admin session + CSRF token for write operations when configured.
            self._http.headers.pop("X-API-KEY", None)
            self._authenticated = False
            creds = {"username": self._config.username, "password": self._config.password}
            login_url = "/api/auth/login" if self._is_unifi_os else "/api/login"
            lresp = await self._http.post(login_url, json=creds)
            if lresp.status_code == 200:
                csrf = lresp.headers.get("x-csrf-token") or lresp.headers.get("X-CSRF-Token") or lresp.cookies.get("csrf_token")
                if csrf:
                    self._csrf_token = csrf
                    self._http.headers["X-CSRF-Token"] = csrf
                self._authenticated = True
                resp = await self._http.request(method, url, json=json_body)
        if resp.status_code >= 400:
            raise RuntimeError(f"UniFi API {method} {url} failed (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        if isinstance(data, dict):
            meta = data.get("meta", {})
            if isinstance(meta, dict) and meta.get("rc") == "error":
                raise RuntimeError(f"UniFi API error on {endpoint}: {meta.get('msg') or meta}")
            items = data.get("data", [])
            return items if isinstance(items, list) else []
        return []

    # ------------------------------------------------------------------
    # Read existing UniFi site objects
    # ------------------------------------------------------------------
    async def list_networks(self) -> list[dict[str, Any]]:
        return await self._request("GET", "rest/networkconf")

    async def list_wlans(self) -> list[dict[str, Any]]:
        return await self._request("GET", "rest/wlanconf")

    async def list_users(self) -> list[dict[str, Any]]:
        return await self._request("GET", "rest/user")

    async def list_usergroups(self) -> list[dict[str, Any]]:
        return await self._request("GET", "rest/usergroup")

    async def list_devices(self) -> list[dict[str, Any]]:
        return await self._request("GET", "stat/device")

    # ------------------------------------------------------------------
    # Write / Import objects into UniFi Controller
    # ------------------------------------------------------------------
    async def create_network(self, payload: dict[str, Any]) -> dict[str, Any]:
        items = await self._request("POST", "rest/networkconf", json_body=payload)
        return items[0] if items else payload

    async def update_network(self, network_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        items = await self._request("PUT", f"rest/networkconf/{network_id}", json_body=payload)
        return items[0] if items else payload

    async def create_wlan(self, payload: dict[str, Any]) -> dict[str, Any]:
        items = await self._request("POST", "rest/wlanconf", json_body=payload)
        return items[0] if items else payload

    async def create_or_update_user(self, payload: dict[str, Any], user_id: str | None = None) -> dict[str, Any]:
        if user_id:
            items = await self._request("PUT", f"rest/user/{user_id}", json_body=payload)
        else:
            items = await self._request("POST", "rest/user", json_body=payload)
        return items[0] if items else payload

    async def rename_device(
        self,
        device_id: str,
        name: str,
        *,
        extra_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"name": name}
        if extra_fields:
            body.update(extra_fields)
        items = await self._request("PUT", f"rest/device/{device_id}", json_body=body)
        return items[0] if items else body
