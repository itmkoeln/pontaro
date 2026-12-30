# Pontaro — Proxy UniFi Inform Multi-Vendor

🌐 [Deutsch](README.md) | [English](README.en.md) | [Español](README.es.md) | [Français](README.fr.md) | **Italiano**

*(Esperanto: **Pontaro** = rete di ponti)*

> [!NOTE]
> **Stato dei test su hardware reale:** Finora questo progetto è stato testato attivamente su hardware reale esclusivamente con **OPNsense**, **AVM FRITZ!Box 5690 Pro** e **AVM FRITZ!Box 6850 5G** (con UniFi Network). Gli adattatori per pfSense, TP-Link Omada SDN, MikroTik RouterOS e altri modelli FRITZ!Box sono implementati rispetto alle rispettive API ufficiali, ma non sono ancora stati verificati estensivamente su hardware fisico — feedback e segnalazioni sono benvenuti!

**Demone Proxy UniFi Inform** pronto per la produzione con Docker e Portainer, che collega infrastrutture di rete eterogenee tramite vere API dei produttori (senza stub, mock o simulazioni) direttamente nel tuo **UniFi Network Controller** come dispositivi adottabili:

- **OPNsense** (Gateway / Firewall) → appare come gateway UniFi (`UXGPRO` / `UGW3`) con Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, grafici di traffico in tempo reale, latenza/perdita pacchetti, tunnel VPN (WireGuard/IPsec/OpenVPN), port forwarding/NAT, speedtest, temperatura di sistema, lease ARP/DHCP, riavvio, traffic shaping e blocco client tramite alias firewall.
- **pfSense CE / Plus** (Gateway / Firewall) → integrazione completa **REST API v2** (`pfSense-pkg-RESTAPI`) con parità al 100 % con OPNsense: Dual-WAN, latenza/perdita dpinger, VPN, NAT, temperatura, limiter, aggiornamenti e blocco client.
- **TP-Link Omada SDN** (Switch, Access Point, Gateway) → tramite **OpenAPI v1 (OAuth2 `client_credentials` + rinnovo automatico)** o Web API v2: traffico per porta in tempo reale, PoE e PoE power-cycle, STP/LAG, client WiFi (`vap_table`/`sta_table`), utilizzo canale/interferenze, scansione RF, LED di localizzazione, limiti di banda, riavvio e blocco/sblocco.
- **MikroTik RouterOS v7+** (Router, Switch, Wireless/LTE/5G — esclusivamente RouterOS) → tramite **REST API nativa RouterOS (`/rest/...`)**: stato hardware (temperatura, ventole, tensione, watt), diagnostica ottica SFP/SFP+ DDM, PoE e power-cycle, topologia Bridge-FDB/LLDP, WireGuard/IPsec, monitor RF WiFi, Simple Queues, riavvio e blocco tramite address-list.
- **AVM FRITZ!Box** (25 modelli: Fibra, DSL, Cavo, 5G/LTE, Rete) → tramite **TR-064**: traffico WAN, sincronizzazione DSL/SNR/errori CRC, telemetria cellulare 5G/LTE (`RSRP`/`RSRQ`/`SINR`), client LAN, aggiornamenti e blocco client `X_AVM-DE_HostFilter:1`.

## Funzionalità e WebUI

- **Design Scuro UniFi Network 11.2:** WebUI moderna (porta `8090`) in **5 lingue** (**DE, EN, ES, FR, IT**) con grafico attività in tempo reale, barra densità segnale WiFi, pannello laterale dispositivo, topologia SVG interattiva e gestione client.
- **Assistente di Configurazione Guidata e Assistenti per Componente:** Procedura guidata interattiva in 7 passaggi più guide espandibili direttamente in ogni scheda produttore con comandi CLI copiabili in 1 clic e test di connessione in tempo reale.
- **Sincronizzazione Bidirezionale:** Importa VLAN e DHCP statici nel UniFi Controller ed esporta VLAN, WLAN, regole NAT e profili di banda sui dispositivi di rete.
- **Switch Port Designer:** Designer grafico del pannello frontale per switch Omada e MikroTik con applicazione live.
- **Hardening per la Produzione:** PostgreSQL 16 (con fallback SQLite), HTTP Basic Auth, mascheramento dei segreti, HTTPS/TLS nativo, Prometheus `/metrics`, avvisi webhook (Discord/Slack/Gotify) e Backup/Restore JSON.

## Avvio Rapido con Docker

1. Creare configurazione e segreti:
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. Compilare `config.yaml` e `.env` con le proprie credenziali (oppure configurare tutto live dalla WebUI dopo l'avvio).
3. Compilare e avviare il container:
   ```bash
   docker compose up -d --build
   ```
4. Aprire la WebUI nel browser:
   ```text
   http://<docker-host>:8090/
   ```
5. Nel **UniFi Network Controller** sotto **UniFi Devices**, i dispositivi compaiono come *Pending Adoption* → fare clic su **Adopt**. Il `mgmt.authkey` viene salvato in modo persistente in `/data/state.json` e PostgreSQL.

## Distribuzione come Portainer Stack

* **Distribuzione Diretta (Porta `8090`):** [portainer-stack.yml](portainer-stack.yml)
* **Dietro Nginx Proxy Manager (nessuna porta `8090` esposta sull'host, rete DB isolata):** [portainer-stack-npm.yml](portainer-stack-npm.yml)

1. Scaricare l'immagine multi-architettura precompilata (`linux/amd64` + `linux/arm64`) direttamente da GHCR:
   ```bash
   docker pull ghcr.io/itmkoeln/pontaro:latest
   ```
2. In Portainer, aprire **Stacks → Add stack → Web editor** e incollare il file dello stack.
3. In **Environment variables**, impostare almeno `POSTGRES_PASSWORD`, `PONTARO_ADMIN_USER`, `PONTARO_ADMIN_PASS` (e `NPM_NETWORK` con NPM).
4. Fare clic su **Deploy the stack**.

## Prerequisiti sui Dispositivi

- **UniFi Controller:** Porta `8080/tcp` (`/inform`) raggiungibile dall'host Docker; chiave API opzionale per import/export e profili di banda.
- **OPNsense:** Creare chiave/segreto API in *System → Access → Users*; alias firewall opzionale `unifi_bridge_blocked`, `os-lldpd` e `os-speedtest-community`.
- **pfSense CE / Plus:** Installare `pfSense-pkg-RESTAPI` (v2) e generare una `X-API-Key`.
- **TP-Link Omada:** Creare un'app OpenAPI in *Global View → Settings → Platform Integration → Open API* (nessun reset di fabbrica necessario).
- **MikroTik RouterOS v7+:** Abilitare `/ip/service enable www-ssl` e il rilevamento LLDP/MNDP.
- **AVM FRITZ!Box:** Abilitare *Rete domestica → Rete → Impostazioni di rete → Consenti accesso alle applicazioni (TR-064)*.

## Endpoint Principali dell'API HTTP

- `GET /` — WebUI multilingua (DE / EN / ES / FR / IT)
- `GET /health` — Healthcheck Docker compatibile con TLS
- `GET /metrics` — Metriche Prometheus per Grafana
- `GET /status` — Panoramica live di tutti i dispositivi, stato adozione, telemetria ed errori
- `GET /api/config` e `PUT /api/config` — Lettura/salvataggio configurazione runtime (con hot-reload)
- `GET /api/clients` e `GET /api/topology` — Client live e topologia correlata multi-vendor
- `GET /api/backup` e `POST /api/restore` — Backup e ripristino JSON completi

---

## Licenza

Questo progetto è distribuito con **licenza MIT** — vedi [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Avviso sui Marchi Registrati

**UniFi®** è un marchio registrato di Ubiquiti Inc. **OPNsense®** è un marchio di Deciso B.V. **pfSense®** è un marchio registrato di Electric Sheep Fencing LLC / Netgate. **Omada®** è un marchio di TP-Link. **MikroTik®** e **RouterOS®** sono marchi registrati di SIA Mikrotīkls. **FRITZ!Box®** e **FRITZ!OS®** sono marchi registrati di AVM GmbH.

**Pontaro** è un progetto open-source indipendente e non è affiliato né sponsorizzato da alcuno dei produttori sopra indicati.
