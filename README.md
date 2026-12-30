# Pontaro — Multi-Vendor UniFi Inform Proxy

🌐 **Deutsch** | [English](README.en.md) | [Español](README.es.md) | [Français](README.fr.md) | [Italiano](README.it.md)

*(Esperanto: **Pontaro** = Brückenverbund)*

> [!NOTE]
> **Hardware-Teststatus:** Dieses Projekt wurde bislang aktiv gegen reale Hardware ausschließlich mit **OPNsense**, **AVM FRITZ!Box 5690 Pro** und **AVM FRITZ!Box 6850 5G** (an UniFi Network) getestet. Die Adapter für pfSense, TP-Link Omada SDN, MikroTik RouterOS sowie weitere FRITZ!Box-Modelle sind vollständig gegen die jeweiligen Hersteller-APIs implementiert, aber noch nicht umfassend auf realer Hardware verifiziert — Feedback und Issues sind willkommen!

Produktiv nutzbarer **UniFi-Inform-Proxy-Daemon** für Docker & Portainer, der heterogene Netzwerkinfrastruktur über echte Hersteller-APIs (ohne Stubs, Mockups oder Simulationen) anbindet und direkt als adoptierbare Geräte im **UniFi Network Controller** erscheinen lässt:

- **OPNsense** (Gateway / Firewall) → erscheint als UniFi Gateway (`UXGPRO` / `UGW3`) inkl. Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, Live-Traffic-Graphen, Latenz/Packet-Loss, VPN-Tunnel (WireGuard/IPsec/OpenVPN), Port-Forwards/NAT, Speedtest, System-Temperatur, ARP/DHCP-Leases, Reboot, Traffic-Shaper und Firewall-Alias-Blocking.
- **pfSense CE / Plus** (Gateway / Firewall) → vollständige **REST API v2** (`pfSense-pkg-RESTAPI`) Anbindung mit 100 % OPNsense-Parität inkl. Dual-WAN, dpinger Latenz/Loss, VPN, NAT, Temperatur, Limiter, Updates und Client-Blocking.
- **TP-Link Omada SDN** (Switches, Access Points, Gateways) → per **OpenAPI v1 (OAuth2 `client_credentials` + Auto-Refresh)** oder Web-API-v2-Fallback inkl. Live-Port-Traffic, PoE & PoE-Power-Cycle, STP/LAG, Wireless-Clients (`vap_table`/`sta_table`), Kanalauslastung/Interferenz, RF-Scan, Locate-LED, Client-Rate-Limits, Reboot und Block/Unblock.
- **MikroTik RouterOS v7+** (Router, Switches, Wireless/LTE/5G — ausschließlich RouterOS) → per nativer **RouterOS REST API (`/rest/...`)** inkl. System-Health (Temp, Lüfter, Spannung, Watt), SFP/SFP+ DDM-Optikwerte, PoE & Power-Cycle, Bridge-FDB/LLDP-Topologie, WireGuard/IPsec, WiFi RF-Monitor, Simple Queues, Reboot und Firewall-Address-List-Blocking.
- **AVM FRITZ!Box** (25 Modelle: Glasfaser, DSL, Kabel, 5G/LTE, Netzwerk) → per **TR-064** inkl. WAN-Traffic, DSL-Sync/SNR/CRC-Fehler, 5G/LTE-Mobilfunkwerte (`RSRP`/`RSRQ`/`SINR`), Heimnetz-Clients, Updates und `X_AVM-DE_HostFilter:1` Client-Blocking.

## Funktionen & WebUI

- **UniFi Network 11.2 Dark-Design:** Moderne WebUI (Port `8090`) in **5 Sprachen** (**DE, EN, ES, FR, IT**) mit Live-Activity-Graph, WiFi-Signal-Density-Skala, Slide-Over-Device-Drawer, Live-Topologie-SVG und Client-Verwaltung.
- **Guided Setup Assistent & Komponenten-Assistenten:** Interaktiver 7-Schritte-Assistent sowie aufklappbare Anleitungen direkt in jedem Hersteller-Tab mit 1-Klick-CLI-Befehlen und Live-Verbindungstests.
- **Bidirektionaler Config-Sync:** Import von VLANs/Static-DHCP in den UniFi Controller sowie Export von UniFi-VLANs, WLANs, NAT-Regeln und Bandbreitenprofilen zurück auf die Zielgeräte.
- **Switch Port-Designer:** Visuelles Faceplate-Design für Omada- und MikroTik-Switches inkl. Live-Push.
- **Production-Hardening:** PostgreSQL 16 (mit SQLite-Fallback), HTTP Basic Auth, Secret-Redaction, natives HTTPS/TLS, Prometheus `/metrics`, Webhook-Alerting (Discord/Slack/Gotify) und JSON Backup/Restore.

## Schnellstart mit Docker

1. Konfiguration und Secrets anlegen:
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. `config.yaml` und `.env` mit deinen Zugangsdaten ausfüllen (oder alles bequem nach dem Start in der WebUI konfigurieren).
3. Container bauen und starten:
   ```bash
   docker compose up -d --build
   ```
4. WebUI im Browser öffnen:
   ```text
   http://<docker-host>:8090/
   ```
5. Im **UniFi Network Controller** unter **UniFi Devices** erscheinen die Geräte als *Pending Adoption* → auf **Adopt** klicken. Der `mgmt.authkey` wird persistent in `/data/state.json` und PostgreSQL gespeichert.

## Deployment als Portainer Stack

* **Direkt-Deployment (Port `8090`):** [portainer-stack.yml](portainer-stack.yml)
* **Hinter Nginx Proxy Manager (ohne offenen Host-Port `8090`, isoliertes DB-Netz):** [portainer-stack-npm.yml](portainer-stack-npm.yml)

1. Fertiges Multi-Arch-Image (`linux/amd64` + `linux/arm64`) direkt aus GHCR ziehen (kein manuelles Bauen nötig):
   ```bash
   docker pull ghcr.io/itmkoeln/pontaro:latest
   ```
2. In Portainer unter **Stacks → Add stack → Web editor** den gewünschten Stack einfügen.
3. Unter **Environment variables** mindestens `POSTGRES_PASSWORD`, `PONTARO_ADMIN_USER`, `PONTARO_ADMIN_PASS` (und bei NPM zusätzlich `NPM_NETWORK`) setzen.
4. **Deploy the stack** klicken.

## Voraussetzungen auf den Zielgeräten

- **UniFi Controller:** Port `8080/tcp` (`/inform`) vom Docker-Host erreichbar; optional API-Key für Config-Import/Export & Bandbreitenprofile.
- **OPNsense:** API-Key/Secret unter *System → Access → Users*; optional Firewall-Alias `unifi_bridge_blocked`, `os-lldpd` & `os-speedtest-community`.
- **pfSense CE / Plus:** Paket `pfSense-pkg-RESTAPI` (v2) installieren und `X-API-Key` erzeugen.
- **TP-Link Omada:** OpenAPI-App unter *Global View → Settings → Platform Integration → Open API* anlegen (kein Geräte-Reset nötig).
- **MikroTik RouterOS v7+:** `/ip/service enable www-ssl` und LLDP/MNDP Discovery aktivieren.
- **AVM FRITZ!Box:** *Heimnetz → Netzwerk → Netzwerkeinstellungen → Zugriff für Anwendungen zulassen (TR-064)* aktivieren.

## Wichtige HTTP-API-Endpunkte

- `GET /` — Mehrsprachige WebUI (DE / EN / ES / FR / IT)
- `GET /health` — TLS-fähiger Docker-Healthcheck
- `GET /metrics` — Prometheus-Metriken für Grafana
- `GET /status` — Live-Übersicht aller Geräte, Adoption-Status, Telemetrie & Fehler
- `GET /api/config` & `PUT /api/config` — Konfiguration lesen/speichern (inkl. Hot-Reload & Secret-Redaction)
- `GET /api/clients` & `GET /api/topology` — Live-Clients & korrelierte Multi-Vendor-Topologie
- `GET /api/backup` & `POST /api/restore` — Vollständiges JSON-Backup & Restore

---

## Lizenz

Dieses Projekt steht unter der **MIT-Lizenz** — siehe [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Markenrechts-Hinweis

**UniFi®** ist eine eingetragene Marke von Ubiquiti Inc. **OPNsense®** ist eine Marke von Deciso B.V. **pfSense®** ist eine eingetragene Marke von Electric Sheep Fencing LLC / Netgate. **Omada®** ist eine Marke von TP-Link. **MikroTik®** und **RouterOS®** sind eingetragene Marken von SIA Mikrotīkls. **FRITZ!Box®** und **FRITZ!OS®** sind eingetragene Marken der AVM GmbH.

**Pontaro** ist ein unabhängiges Open-Source-Projekt und steht in keinerlei geschäftlicher Verbindung zu den genannten Herstellern.
