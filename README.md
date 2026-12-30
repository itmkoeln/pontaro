# Pontaro — Multi-Vendor UniFi Inform Proxy

*(Esperanto: **Pontaro** = Brückenverbund)*

Produktiv nutzbarer **UniFi-Inform-Proxy-Daemon** für Docker & Portainer, der folgende Systeme über ihre echten APIs anbindet und direkt als adoptierbare Geräte im **UniFi Network Controller** erscheinen lässt:

- **OPNsense** (Gateway / Firewall) → erscheint als UniFi Gateway (`UGW3` / `UXGPRO`) inkl. WAN/LAN-Interfaces, Traffic-Zählern, CPU/RAM/Uptime, ARP + ISC/Kea DHCP-Leases, Reboot und Firewall-Alias-Blocking.
- **TP-Link Omada SDN** (APs, Switches, Gateways) → per **OpenAPI v1 (OAuth2 `client_credentials` + Auto-Refresh)** oder Web-API-Fallback inkl. Wireless-Clients (`vap_table`/`sta_table`), Switch-Port-Zählern, PoE-Daten, Reboot, Reconnect und Block/Unblock.
- **MikroTik RouterOS v7+** (Switches, APs, Router) → per nativer **RouterOS REST API (`/rest/...`)** inkl. System-Ressourcen, Temperatur, Ethernet-Ports, PoE, Bridge-Host-FDB, ARP, DHCP, `wifi` / `wireless` Registration-Tables, Reboot, Client-Disconnect und Firewall-Address-List-Blocking.

## Schnellstart mit Docker

1. Konfiguration und Secrets anlegen:
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. `config.yaml` (IP-Adressen von UniFi Controller, OPNsense, Omada, MikroTik) und `.env` (API-Keys/Passwörter) ausfüllen.
3. Container bauen und starten:
   ```bash
   docker compose up -d --build
   ```
4. Status prüfen:
   ```bash
   curl http://localhost:8090/status
   ```
5. Im **UniFi Network Controller** unter **UniFi Devices** erscheinen die Geräte als *Pending Adoption* → auf **Adopt** klicken. Der empfangene `mgmt.authkey` wird persistent in `/data/state.json` gespeichert und überlebt Container-Neustarts.

## Deployment als Portainer Stack

Die Datei `portainer-stack.yml` funktioniert **komplett ohne `config.yaml` auf dem Host** – alle Einstellungen werden über die Portainer Environment Variables geladen:

1. Image einmalig auf dem Docker-Host bauen (oder in eine eigene Registry wie GHCR pushen):
   ```bash
   docker build -t unifi-bridge:latest .
   ```
2. In Portainer: **Stacks → Add stack → Web editor** öffnen und den Inhalt von `portainer-stack.yml` einfügen.
3. Unter **Environment variables** die eigenen Zugangsdaten setzen (`UNIFI_INFORM_URL`, `OPNSENSE_*`, `OMADA_*`, `MIKROTIK_1_*` … `MIKROTIK_32_*`).
4. **Deploy the stack** klicken. Der Healthcheck meldet Portainer automatisch den Status `healthy`, und `/data` persistiert alle UniFi-Adoption-Keys im Volume `unifi_bridge_data`.

## Voraussetzungen auf den Zielgeräten

- **UniFi Controller**: Port `8080/tcp` (`/inform`) vom Docker-Host erreichbar.
- **OPNsense**: Unter *System → Access → Users* einen API-Key/Secret erzeugen. Für Client-Blocking einen Firewall-Alias `unifi_bridge_blocked` (Typ *Host(s)*) mit entsprechender Block-Regel anlegen.
- **TP-Link Omada**: Unter *Global View → Settings → Platform Integration → Open API* eine App anlegen (`Client ID`, `Client Secret`, `omadacId`, `siteId`) oder `auth_mode: webapi` verwenden.
- **MikroTik RouterOS v7+**: REST-API-Dienst aktivieren:
  ```routeros
  /ip/service enable www-ssl
  ```
  (Der verwendete Benutzer benötigt API-/Lese- und für Aktionen Schreibrechte.)

## WebUI & HTTP-API (Port `8090`)

Nach dem Start ist die integrierte WebUI direkt im Browser erreichbar unter:

```text
http://<docker-host>:8090/
```

Darüber kannst du:
- pro erkanntem **OPNsense / Omada / MikroTik**-Gerät per Live-Schalter festlegen, ob es mit dem UniFi Controller kommuniziert,
- alle Zugangsdaten und Geräte ohne Container-Neustart per **Hot-Reload** speichern (`/data/config.json`),
- direkte **Verbindungstests** gegen OPNsense, Omada und MikroTik ausführen und Adoption-States zurücksetzen.

Endpunkte:
- `GET /` — Moderne WebUI
- `GET /health` — Docker-Healthcheck-Endpunkt
- `GET /status` — Live-Übersicht aller gebrückten Geräte, Adoption-Status, Client-Zahlen und letzter Inform-Status
- `GET /api/config` & `PUT /api/config` — Laufzeitkonfiguration lesen/speichern (inkl. Hot-Reload)
- `POST /api/devices/{mac}/toggle` — Kommunikation eines einzelnen Geräts mit dem UniFi Controller ein-/ausschalten
- `POST /api/test/{opnsense|omada|mikrotik}` — Live-Verbindungstest gegen die echte Hersteller-API
- `POST /api/sync` — Sofortigen Poll- & Inform-Zyklus auslösen
- `POST /api/devices/{mac}/adopt-reset` — Persistierten `authkey` eines Geräts zurücksetzen, um eine Neu-Adoption zu erzwingen

---

## Lizenz

Dieses Projekt steht unter der **MIT-Lizenz** — siehe [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Markenrechts-Hinweis

**UniFi®** ist eine eingetragene Marke von Ubiquiti Inc. **OPNsense®** ist eine Marke von Deciso B.V. **pfSense®** ist eine eingetragene Marke von Electric Sheep Fencing LLC / Netgate. **Omada®** ist eine Marke von TP-Link. **MikroTik®** und **RouterOS®** sind eingetragene Marken von SIA Mikrotīkls. **FRITZ!Box®** und **FRITZ!OS®** sind eingetragene Marken der AVM GmbH.

**Pontaro** ist ein unabhängiges Open-Source-Projekt und steht in keinerlei geschäftlicher Verbindung zu den genannten Herstellern.

