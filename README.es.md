# Pontaro — Proxy UniFi Inform Multi-Fabricante

🌐 [Deutsch](README.md) | [English](README.en.md) | **Español** | [Français](README.fr.md) | [Italiano](README.it.md)

*(Esperanto: **Pontaro** = red de puentes)*

> [!NOTE]
> **Estado de pruebas en hardware:** Hasta el momento, este proyecto solo se ha probado activamente en hardware real con **OPNsense**, **AVM FRITZ!Box 5690 Pro** y **AVM FRITZ!Box 6850 5G** (junto con UniFi Network). Los adaptadores para pfSense, TP-Link Omada SDN, MikroTik RouterOS y otros modelos de FRITZ!Box están implementados frente a sus APIs oficiales, pero aún no se han verificado exhaustivamente en hardware físico — ¡los comentarios e issues son bienvenidos!

**Demonio Proxy UniFi Inform** listo para producción en Docker y Portainer, que integra infraestructura de red heterogénea mediante APIs reales de cada fabricante (sin stubs, mocks ni simulaciones) directamente en tu **UniFi Network Controller** como dispositivos adoptables:

- **OPNsense** (Gateway / Firewall) → aparece como UniFi Gateway (`UXGPRO` / `UGW3`) con Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, gráficos de tráfico en vivo, latencia/pérdida de paquetes, túneles VPN (WireGuard/IPsec/OpenVPN), redirección de puertos/NAT, speedtest, temperatura del sistema, leases ARP/DHCP, reinicio, traffic shaping y bloqueo de clientes por alias de firewall.
- **pfSense CE / Plus** (Gateway / Firewall) → integración completa con **REST API v2** (`pfSense-pkg-RESTAPI`) con 100 % de paridad con OPNsense: Dual-WAN, latencia/pérdida dpinger, VPN, NAT, temperatura, limitadores, actualizaciones y bloqueo de clientes.
- **TP-Link Omada SDN** (Switches, Puntos de Acceso, Gateways) → mediante **OpenAPI v1 (OAuth2 `client_credentials` + renovación automática)** o Web API v2, incluyendo tráfico por puerto en vivo, PoE y reinicio PoE (power-cycle), STP/LAG, clientes WiFi (`vap_table`/`sta_table`), uso de canal/interferencias, escaneo RF, LED de localización, límites de velocidad, reinicio y bloqueo/desbloqueo.
- **MikroTik RouterOS v7+** (Routers, Switches, Wireless/LTE/5G — estrictamente RouterOS) → mediante la **REST API nativa de RouterOS (`/rest/...`)** con salud del sistema (temperatura, ventiladores, voltaje, vatios), diagnóstico óptico SFP/SFP+ DDM, PoE y power-cycle, topología Bridge-FDB/LLDP, WireGuard/IPsec, monitor RF WiFi, Simple Queues, reinicio y bloqueo por address-list.
- **AVM FRITZ!Box** (25 modelos: Fibra, DSL, Cable, 5G/LTE, Red) → mediante **TR-064** con tráfico WAN, sincronización DSL/SNR/errores CRC, telemetría móvil 5G/LTE (`RSRP`/`RSRQ`/`SINR`), clientes LAN, actualizaciones y bloqueo de clientes `X_AVM-DE_HostFilter:1`.

## Funciones y WebUI

- **Diseño Oscuro UniFi Network 11.2:** WebUI moderna (puerto `8090`) en **5 idiomas** (**DE, EN, ES, FR, IT**) con gráfico de actividad en vivo, escala de densidad de señal WiFi, panel lateral de dispositivo, topología SVG interactiva y gestión de clientes.
- **Asistente de Configuración Guiado y Asistentes por Componente:** Asistente interactivo de 7 pasos más guías desplegables dentro de cada pestaña de fabricante con comandos CLI copiables en 1 clic y pruebas de conexión en vivo.
- **Sincronización Bidireccional:** Importa VLANs y DHCP estático al UniFi Controller y exporta VLANs, WLANs, reglas NAT y perfiles de ancho de banda de vuelta a tus dispositivos.
- **Diseñador de Puertos de Switch:** Diseño visual de paneles frontales para switches Omada y MikroTik con aplicación en vivo.
- **Endurecimiento para Producción:** PostgreSQL 16 (con respaldo SQLite), HTTP Basic Auth, ocultación de secretos, HTTPS/TLS nativo, Prometheus `/metrics`, alertas por webhook (Discord/Slack/Gotify) y Backup/Restore JSON.

## Inicio Rápido con Docker

1. Crear configuración y secretos:
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. Rellenar `config.yaml` y `.env` con tus credenciales (o configurarlo todo en vivo desde la WebUI tras iniciar).
3. Construir e iniciar el contenedor:
   ```bash
   docker compose up -d --build
   ```
4. Abrir la WebUI en el navegador:
   ```text
   http://<docker-host>:8090/
   ```
5. En el **UniFi Network Controller** en **UniFi Devices**, los dispositivos aparecerán como *Pending Adoption* → pulsa **Adopt**. El `mgmt.authkey` se guarda de forma persistente en `/data/state.json` y PostgreSQL.

## Despliegue como Portainer Stack

* **Despliegue Directo (Puerto `8090`):** [portainer-stack.yml](portainer-stack.yml)
* **Detrás de Nginx Proxy Manager (sin puerto `8090` expuesto en el host, red de BD aislada):** [portainer-stack-npm.yml](portainer-stack-npm.yml)

1. Descargar la imagen multi-arquitectura precompilada (`linux/amd64` + `linux/arm64`) directamente desde GHCR:
   ```bash
   docker pull ghcr.io/itmkoeln/pontaro:latest
   ```
2. En Portainer, abrir **Stacks → Add stack → Web editor** y pegar el archivo del stack.
3. En **Environment variables**, definir al menos `POSTGRES_PASSWORD`, `PONTARO_ADMIN_USER`, `PONTARO_ADMIN_PASS` (y `NPM_NETWORK` si usas NPM).
4. Pulsar **Deploy the stack**.

## Requisitos Previos en los Dispositivos

- **UniFi Controller:** Puerto `8080/tcp` (`/inform`) accesible desde el host Docker; API Key opcional para importación/exportación y perfiles de ancho de banda.
- **OPNsense:** Generar API Key/Secret en *System → Access → Users*; alias de firewall opcional `unifi_bridge_blocked`, `os-lldpd` y `os-speedtest-community`.
- **pfSense CE / Plus:** Instalar `pfSense-pkg-RESTAPI` (v2) y crear una `X-API-Key`.
- **TP-Link Omada:** Crear una app OpenAPI en *Global View → Settings → Platform Integration → Open API* (sin restablecer los dispositivos).
- **MikroTik RouterOS v7+:** Activar `/ip/service enable www-ssl` y el descubrimiento LLDP/MNDP.
- **AVM FRITZ!Box:** Activar *Red doméstica → Red → Configuración de red → Permitir acceso a aplicaciones (TR-064)*.

## Endpoints Principales de la API HTTP

- `GET /` — WebUI multilingüe (DE / EN / ES / FR / IT)
- `GET /health` — Healthcheck Docker compatible con TLS
- `GET /metrics` — Métricas Prometheus para Grafana
- `GET /status` — Vista en vivo de todos los dispositivos, estado de adopción, telemetría y errores
- `GET /api/config` y `PUT /api/config` — Leer/guardar configuración en ejecución (con recarga en caliente)
- `GET /api/clients` y `GET /api/topology` — Clientes en vivo y topología correlacionada multi-fabricante
- `GET /api/backup` y `POST /api/restore` — Copia de seguridad y restauración JSON completa

---

## Licencia

Este proyecto se distribuye bajo la **Licencia MIT** — consulta [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Aviso de Marcas Comerciales

**UniFi®** es una marca registrada de Ubiquiti Inc. **OPNsense®** es una marca comercial de Deciso B.V. **pfSense®** es una marca registrada de Electric Sheep Fencing LLC / Netgate. **Omada®** es una marca de TP-Link. **MikroTik®** y **RouterOS®** son marcas registradas de SIA Mikrotīkls. **FRITZ!Box®** y **FRITZ!OS®** son marcas registradas de AVM GmbH.

**Pontaro** es un proyecto independiente de código abierto y no tiene ninguna afiliación ni relación comercial con los fabricantes mencionados.
