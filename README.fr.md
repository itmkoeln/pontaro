# Pontaro — Proxy UniFi Inform Multi-Constructeurs

🌐 [Deutsch](README.md) | [English](README.en.md) | [Español](README.es.md) | **Français** | [Italiano](README.it.md)

*(Espéranto : **Pontaro** = réseau de ponts)*

> [!NOTE]
> **État des tests sur matériel réel :** À ce jour, ce projet a été testé activement sur matériel réel uniquement avec **OPNsense**, **AVM FRITZ!Box 5690 Pro** et **AVM FRITZ!Box 6850 5G** (avec UniFi Network). Les adaptateurs pour pfSense, TP-Link Omada SDN, MikroTik RouterOS ainsi que les autres modèles FRITZ!Box sont implémentés selon leurs API officielles, mais n'ont pas encore été largement vérifiés sur du matériel physique — vos retours et issues sont les bienvenus !

**Démon Proxy UniFi Inform** prêt pour la production sous Docker et Portainer, qui connecte votre infrastructure réseau hétérogène via de véritables API constructeurs (sans stubs, sans mocks, sans simulations) directement dans votre **UniFi Network Controller** comme équipements adoptables :

- **OPNsense** (Passerelle / Pare-feu) → apparaît comme passerelle UniFi (`UXGPRO` / `UGW3`) avec Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, graphiques de trafic en temps réel, latence/perte de paquets, tunnels VPN (WireGuard/IPsec/OpenVPN), redirections de ports/NAT, speedtest, température système, baux ARP/DHCP, redémarrage, traffic shaping et blocage de clients par alias pare-feu.
- **pfSense CE / Plus** (Passerelle / Pare-feu) → intégration complète **REST API v2** (`pfSense-pkg-RESTAPI`) avec 100 % de parité OPNsense : Dual-WAN, latence/perte dpinger, VPN, NAT, température, limiteurs, mises à jour et blocage de clients.
- **TP-Link Omada SDN** (Commutateurs, Points d'accès, Passerelles) → via **OpenAPI v1 (OAuth2 `client_credentials` + renouvellement automatique)** ou Web API v2 : trafic par port en direct, PoE et redémarrage PoE (power-cycle), STP/LAG, clients WiFi (`vap_table`/`sta_table`), occupation de canal/interférences, scan RF, LED de localisation, limitation de débit, redémarrage et blocage/déblocage.
- **MikroTik RouterOS v7+** (Routeurs, Switches, Wireless/LTE/5G — strictement RouterOS) → via la **REST API native RouterOS (`/rest/...`)** : santé matérielle (température, ventilateurs, tension, puissance), diagnostics optiques SFP/SFP+ DDM, PoE et power-cycle, topologie Bridge-FDB/LLDP, WireGuard/IPsec, moniteur RF WiFi, Simple Queues, redémarrage et blocage par address-list.
- **AVM FRITZ!Box** (25 modèles : Fibre, DSL, Câble, 5G/LTE, Réseau) → via **TR-064** : trafic WAN, synchro DSL/SNR/erreurs CRC, télémétrie mobile 5G/LTE (`RSRP`/`RSRQ`/`SINR`), clients LAN, mises à jour et blocage `X_AVM-DE_HostFilter:1`.

## Fonctionnalités & Interface Web

- **Design Sombre UniFi Network 11.2 :** Interface web moderne (port `8090`) en **5 langues** (**DE, EN, ES, FR, IT**) avec graphique d'activité en direct, barre de densité du signal WiFi, panneau latéral d'équipement, topologie SVG interactive et gestion des clients.
- **Assistant de Configuration Guidé & Assistants par Composant :** Assistant interactif en 7 étapes ainsi que des guides dépliables directement dans chaque onglet constructeur avec commandes CLI copiables en 1 clic et tests de connexion en direct.
- **Synchronisation Bidirectionnelle :** Importez les VLANs/baux DHCP statiques vers le UniFi Controller et exportez les VLANs, WLANs, règles NAT et profils de bande passante vers vos équipements.
- **Concepteur de Ports Switch :** Éditeur visuel de façade pour switches Omada et MikroTik avec application en direct.
- **Durcissement Production :** PostgreSQL 16 (avec repli SQLite), HTTP Basic Auth, masquage des secrets, HTTPS/TLS natif, Prometheus `/metrics`, alertes webhook (Discord/Slack/Gotify) et sauvegarde/restauration JSON.

## Démarrage Rapide avec Docker

1. Créer la configuration et les secrets :
   ```bash
   cp config.example.yaml config.yaml
   cp .env.example .env
   ```
2. Renseigner `config.yaml` et `.env` (ou tout configurer directement dans l'interface web après le démarrage).
3. Construire et démarrer le conteneur :
   ```bash
   docker compose up -d --build
   ```
4. Ouvrir l'interface web dans votre navigateur :
   ```text
   http://<docker-host>:8090/
   ```
5. Dans le **UniFi Network Controller** sous **UniFi Devices**, les équipements apparaissent en *Pending Adoption* → cliquez sur **Adopt**. Le `mgmt.authkey` est stocké de manière persistante dans `/data/state.json` et PostgreSQL.

## Déploiement en tant que Stack Portainer

* **Déploiement Direct (Port `8090`) :** [portainer-stack.yml](portainer-stack.yml)
* **Derrière Nginx Proxy Manager (aucun port `8090` exposé sur l'hôte, réseau BDD isolé) :** [portainer-stack-npm.yml](portainer-stack-npm.yml)

1. Télécharger l'image multi-architecture précompilée (`linux/amd64` + `linux/arm64`) directement depuis GHCR :
   ```bash
   docker pull ghcr.io/itmkoeln/pontaro:latest
   ```
2. Dans Portainer, ouvrir **Stacks → Add stack → Web editor** et coller le fichier stack.
3. Sous **Environment variables**, définir au minimum `POSTGRES_PASSWORD`, `PONTARO_ADMIN_USER`, `PONTARO_ADMIN_PASS` (et `NPM_NETWORK` avec NPM).
4. Cliquer sur **Deploy the stack**.

## Prérequis sur les Équipements Cibles

- **UniFi Controller :** Port `8080/tcp` (`/inform`) joignable depuis l'hôte Docker ; clé API facultative pour l'import/export et les profils de bande passante.
- **OPNsense :** Créer une clé/secret API dans *System → Access → Users* ; alias pare-feu optionnel `unifi_bridge_blocked`, `os-lldpd` et `os-speedtest-community`.
- **pfSense CE / Plus :** Installer `pfSense-pkg-RESTAPI` (v2) et générer une `X-API-Key`.
- **TP-Link Omada :** Créer une application OpenAPI dans *Global View → Settings → Platform Integration → Open API* (aucune réinitialisation d'usine requise).
- **MikroTik RouterOS v7+ :** Activer `/ip/service enable www-ssl` et la découverte LLDP/MNDP.
- **AVM FRITZ!Box :** Activer *Réseau domestique → Réseau → Paramètres réseau → Autoriser l'accès aux applications (TR-064)*.

## Principaux Endpoints de l'API HTTP

- `GET /` — Interface web multilingue (DE / EN / ES / FR / IT)
- `GET /health` — Healthcheck Docker compatible TLS
- `GET /metrics` — Métriques Prometheus pour Grafana
- `GET /status` — Vue en direct de tous les équipements, états d'adoption, télémétrie et erreurs
- `GET /api/config` & `PUT /api/config` — Lire/enregistrer la configuration à chaud (Hot-Reload)
- `GET /api/clients` & `GET /api/topology` — Clients actifs et topologie corrélée multi-constructeurs
- `GET /api/backup` & `POST /api/restore` — Sauvegarde et restauration JSON complètes

---

## Licence

Ce projet est distribué sous **licence MIT** — voir [LICENSE](LICENSE).

Copyright © 2026-2027 Thomas Müller (itm).

## Avis sur les Marques Déposées

**UniFi®** est une marque déposée d'Ubiquiti Inc. **OPNsense®** est une marque de Deciso B.V. **pfSense®** est une marque déposée d'Electric Sheep Fencing LLC / Netgate. **Omada®** est une marque de TP-Link. **MikroTik®** et **RouterOS®** sont des marques déposées de SIA Mikrotīkls. **FRITZ!Box®** et **FRITZ!OS®** sont des marques déposées d'AVM GmbH.

**Pontaro** est un projet open-source indépendant et n'est affilié à aucun des constructeurs mentionnés ci-dessus.
