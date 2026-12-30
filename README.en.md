# Pontaro — Multi-Vendor UniFi Inform Proxy

🌐 [Deutsch](README.md) | **English** | [Español](README.es.md) | [Français](README.fr.md) | [Italiano](README.it.md)

*(Esperanto: **Pontaro** = network of bridges)*

> [!NOTE]
> **Hardware Testing Status:** So far, this project has been actively tested against real hardware exclusively with **OPNsense**, **AVM FRITZ!Box 5690 Pro**, and **AVM FRITZ!Box 6850 5G** (connected to UniFi Network). Adapters for pfSense, TP-Link Omada SDN, MikroTik RouterOS, and other FRITZ!Box models are implemented against their official vendor APIs but have not yet been extensively verified on physical hardware — feedback and issues are welcome!

Production-ready **UniFi Inform Proxy Daemon** for Docker & Portainer that bridges heterogeneous network infrastructure via real vendor APIs (zero stubs, zero mocks, zero simulations) directly into your **UniFi Network Controller** as adoptable devices:

- **OPNsense** (Gateway / Firewall) → appears as a UniFi Gateway (`UXGPRO` / `UGW3`) with Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, live traffic graphs, latency/packet loss, VPN tunnels (WireGuard/IPsec/OpenVPN), port forwards/NAT, speedtests, system temperature, ARP/DHCP leases, reboot, traffic shaping, and firewall-alias client blocking.
- **pfSense CE / Plus** (Gateway / Firewall) → full **REST API v2** (`pfSense-pkg-RESTAPI`) integration with 100% OPNsense feature parity including Dual-WAN, dpinger latency/loss, VPN, NAT, temperature, limiters, updates, and client blocking.
- **TP-Link Omada SDN** (Switches, Access Points, Gateways) → via **OpenAPI v1 (OAuth2 `client_credentials` + auto-refresh)** or Web API v2 fallback including live port throughput, PoE & PoE power-cycle, STP/LAG, wireless clients (`vap_table`/`sta_table`), channel utilization/interference, RF scan, locate LED, client rate limits, reboot, and block/unblock.
- **MikroTik RouterOS v7+** (Routers, Switches, Wireless/LTE/5G — strictly RouterOS) → via native **RouterOS REST API (`/rest/...`)** including system health (temperature, fans, voltage, wattage), SFP/SFP+ DDM optical diagnostics, PoE & power-cycle, bridge FDB/LLDP topology, WireGuard/IPsec, WiFi RF monitor, Simple Queues, reboot, and firewall address-list blocking.
- **AVM FRITZ!Box** (25 models: Fiber, DSL, Cable, 5G/LTE, Network) → via **TR-064** including WAN throughput, DSL sync/SNR/CRC errors, 5G/LTE cellular telemetry (`RSRP`/`RSRQ`/`SINR`), LAN clients, updates, and `X_AVM-DE_HostFilter:1` client blocking.

## Features & WebUI

- **UniFi Network 11.2 Dark Design:** Modern WebUI (port `8090`) in **5 languages** (**DE, EN, ES, FR, IT**) featuring live activity graphs, WiFi signal density bar, slide-over device drawer, interactive SVG topology, and client management.
- **Guided Setup Assistant & Component Assistants:** Interactive 7-step onboarding wizard plus collapsible per-vendor setup guides directly inside every configuration tab with 1-click CLI copy commands and live connection tests.
- **Bidirectional Config Sync:** Import VLANs/static DHCP leases into the UniFi Controller and export UniFi VLANs, WLANs, NAT rules, and bandwidth profiles back to your vendor devices.
- **Switch Port Designer:** Visual faceplate designer for Omada and MikroTik switches with live push.
- **Production Hardening:** PostgreSQL 16 (with SQLite fallback), HTTP Basic Auth, secret redaction, native HTTPS/TLS, Prometheus `/metrics`, webhook alerting (Discord/Slack/Gotify), and JSON backup/restore.

## Quick Start with Docker

1. Create configuration and secrets:
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. Fill in `config.yaml` and `.env` with your credentials (or configure everything live in the WebUI after startup).
3. Build and start the container:
   ```bash
   docker compose up -d --build
   ```
4. Open the WebUI in your browser:
   ```text
   http://<docker-host>:8090/
   ```
5. In the **UniFi Network Controller** under **UniFi Devices**, your devices appear as *Pending Adoption* → click **Adopt**. The assigned `mgmt.authkey` is persisted in `/data/state.json` and PostgreSQL across container restarts.

## Deployment as a Portainer Stack

* **Direct Deployment (Port `8090`):** [portainer-stack.yml](portainer-stack.yml)
* **Behind Nginx Proxy Manager (no exposed host port `8090`, isolated DB network):** [portainer-stack-npm.yml](portainer-stack-npm.yml)

1. Pull the pre-built multi-arch image (`linux/amd64` + `linux/arm64`) directly from GHCR (no manual build required):
   ```bash
   docker pull ghcr.io/itmkoeln/pontaro:latest
   ```
2. In Portainer, open **Stacks → Add stack → Web editor** and paste the stack file.
3. Under **Environment variables**, set at least `POSTGRES_PASSWORD`, `PONTARO_ADMIN_USER`, `PONTARO_ADMIN_PASS` (and `NPM_NETWORK` when using NPM).
4. Click **Deploy the stack**.

## Target Device Prerequisites

- **UniFi Controller:** Port `8080/tcp` (`/inform`) reachable from the Docker host; optional API key for config import/export and bandwidth profiles.
- **OPNsense:** Create an API key/secret under *System → Access → Users*; optional firewall alias `unifi_bridge_blocked`, `os-lldpd` & `os-speedtest-community`.
- **pfSense CE / Plus:** Install `pfSense-pkg-RESTAPI` (v2) and generate an `X-API-Key`.
- **TP-Link Omada:** Create an OpenAPI app under *Global View → Settings → Platform Integration → Open API* (no device factory reset required).
- **MikroTik RouterOS v7+:** Enable `/ip/service enable www-ssl` and LLDP/MNDP discovery.
- **AVM FRITZ!Box:** Enable *Home Network → Network → Network Settings → Allow access for applications (TR-064)*.

## Key HTTP API Endpoints

- `GET /` — Multilingual WebUI (DE / EN / ES / FR / IT)
- `GET /health` — TLS-aware Docker healthcheck endpoint
- `GET /metrics` — Prometheus metrics for Grafana
- `GET /status` — Live overview of all bridged devices, adoption states, telemetry & errors
- `GET /api/config` & `PUT /api/config` — Read/save runtime configuration (with hot-reload & secret redaction)
- `GET /api/clients` & `GET /api/topology` — Live clients & correlated multi-vendor topology
- `GET /api/backup` & `POST /api/restore` — Full JSON backup & restore

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Trademark Notice

**UniFi®** is a registered trademark of Ubiquiti Inc. **OPNsense®** is a trademark of Deciso B.V. **pfSense®** is a registered trademark of Electric Sheep Fencing LLC / Netgate. **Omada®** is a trademark of TP-Link. **MikroTik®** and **RouterOS®** are registered trademarks of SIA Mikrotīkls. **FRITZ!Box®** and **FRITZ!OS®** are registered trademarks of AVM GmbH.

**Pontaro** is an independent open-source project and is not affiliated with or endorsed by any of the vendors listed above.
