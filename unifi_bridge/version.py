"""Single source of truth for Version.Milestone.Fix (Build N) and retrospective changelog."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ChangelogEntry:
    version: int
    milestone: int
    fix: int
    build: int
    date: str
    kind: str  # "release" | "milestone" | "fix"
    title: str
    changes: tuple[str, ...]

    @property
    def semver(self) -> str:
        return f"{self.version}.{self.milestone}.{self.fix}"

    @property
    def display(self) -> str:
        return f"{self.semver} (Build {self.build})"

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["semver"] = self.semver
        data["display"] = self.display
        data["changes"] = list(self.changes)
        return data


CHANGELOG: tuple[ChangelogEntry, ...] = (
    ChangelogEntry(
        version=1,
        milestone=0,
        fix=0,
        build=1,
        date="2026-12-29",
        kind="release",
        title="Initialer UniFi-Inform-Proxy & Multi-Vendor-Adapter",
        changes=(
            "Echtes binäres TNBU UniFi-Inform-Protokoll (AES-128-GCM, AES-128-CBC, Zlib, Adoption & authkey-Persistenz).",
            "Produktive Adapter für OPNsense (REST API), TP-Link Omada SDN (OpenAPI v1 OAuth2 + Web-API v2) und MikroTik RouterOS v7+ (/rest/...).",
            "Asynchroner Bridge-Daemon, Status/Health-API (Port 8090) und Docker-Basis-Setup (Dockerfile, docker-compose.yml).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=0,
        fix=1,
        build=2,
        date="2026-12-29",
        kind="fix",
        title="OPNsense Interface-Status & Pytest-Asyncio Fix",
        changes=(
            "Chained-Comparison-SyntaxWarning bei der OPNsense Interface-Up-Auswertung behoben.",
            "asyncio_default_fixture_loop_scope explizit in pyproject.toml konfiguriert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=1,
        fix=0,
        build=3,
        date="2026-12-29",
        kind="milestone",
        title="Portainer Stack & Zero-File Environment-Konfiguration",
        changes=(
            "portainer-stack.yml für direktes Deployment im Portainer Web-Editor erstellt.",
            "Vollständige Konfiguration über Environment Variables (load_config_from_env) ohne config.yaml auf dem Host.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=2,
        fix=0,
        build=4,
        date="2026-12-29",
        kind="milestone",
        title="Moderne WebUI, Hot-Reload & Geräte-Toggles",
        changes=(
            "Offline-fähige Dark-Mode WebUI unter GET / (Port 8090) mit Dashboard und Hersteller-Tabs.",
            "Persistente Laufzeitkonfiguration (/data/config.json) inkl. Hot-Reload ohne Container-Neustart.",
            "Einzel-Schalter pro Gerät (disabled_macs / POST /api/devices/{mac}/toggle) und Live-Verbindungstests (POST /api/test/{vendor}).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=3,
        fix=0,
        build=5,
        date="2026-12-29",
        kind="milestone",
        title="PostgreSQL-16-Datenbankkomponente & Audit-Log",
        changes=(
            "PostgreSQL 16 (postgres:16-alpine) mit Healthcheck und persistentem Volume an Portainer Stack & docker-compose gekoppelt.",
            "Asynchrone SQLAlchemy-2.0-Schicht (asyncpg/aiosqlite) mit 4 Tabellen: bridge_config, device_states, device_snapshots, audit_events.",
            "DB-Status-Indikator in der WebUI-Sidebar und neuer Audit-Log-Tab (GET /api/events).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=3,
        fix=1,
        build=6,
        date="2026-12-29",
        kind="fix",
        title="SQLAlchemy Asyncio Dependency Fix",
        changes=(
            "SQLAlchemy[asyncio] (inkl. greenlet) explizit in pyproject.toml ergänzt.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=4,
        fix=0,
        build=7,
        date="2026-12-29",
        kind="milestone",
        title="Live-Konfigurations-Import in den UniFi Controller",
        changes=(
            "UniFi Controller Management API Client (Auto-Erkennung UniFi OS vs. Classic Controller, API-Key & Admin-Login).",
            "Konfigurations-Extraktion & Live-Diff für OPNsense, Omada und MikroTik (VLANs/Netze, WLANs/SSIDs, statische DHCP-Clients, Gerätenamen).",
            "Zweistufiger Workflow (Vorschau → Selektiver Import) in der WebUI (POST /api/import/preview & /api/import/apply) inkl. DB-Audit-Log.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=5,
        fix=0,
        build=8,
        date="2026-12-29",
        kind="milestone",
        title="Versionskette (Version.Milestone.Fix / Build) & Retrospektives Changelog",
        changes=(
            "Durchgängige Versionskette Version.Milestone.Fix (Build N) mit fortlaufender Build-Nummer eingeführt.",
            "Retrospektives CHANGELOG.md sowie maschinenlesbare Endpunkte GET /api/version und GET /api/changelog ergänzt.",
            "Versionsanzeige und Changelog-Tab direkt in der WebUI integriert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=6,
        fix=0,
        build=9,
        date="2026-12-29",
        kind="milestone",
        title="OPNsense Gateway Traffic- & Latenz-Graphen für UniFi",
        changes=(
            "Echte Delta-Durchsatzraten (rx_bytes-r, tx_bytes-r, rx_packets-r, tx_packets-r) in OpnsenseAdapter berechnet.",
            "OPNsense dpinger Gateway-Status (/api/routes/gateway/status) für RTT-Latenz (ms) und Packet Loss (%) angebunden.",
            "UniFi Gateway Inform-Payload um uplink-Block und uptime_stats.WAN für Dashboard-Traffic- und Internet-Health-Graphen erweitert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=7,
        fix=0,
        build=10,
        date="2026-12-29",
        kind="milestone",
        title="Rebranding auf Pontaro (Esperanto: Brückenverbund)",
        changes=(
            "Anwendungsname auf Pontaro in WebUI, REST-API, Docker/Portainer-Stack, CLI-Alias (pontaro) und Dokumentation umgestellt.",
            "Container-, Volume- und Netzwerk-Namen im Stack konsistent auf pontaro / pontaro-db vereinheitlicht.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=8,
        fix=0,
        build=11,
        date="2026-12-29",
        kind="milestone",
        title="Switch Port-Mapping & SFP-Hersteller/DDM-Telemetrie für UniFi",
        changes=(
            "SfpInfo-Modell und Port-VLAN-Mapping (native_vlan/PVID, tagged_vlans, portconf_name) in port_table integriert.",
            "MikroTik RouterOS: Live-Auslesung von Bridge-Port-VLANs und SFP/SFP+/SFP28-EEPROM-Daten (Hersteller, Teilenummer, Seriennummer, Temp, Rx/Tx dBm) via /rest/interface/ethernet/monitor.",
            "TP-Link Omada: Übernahme von Port-Profilen, PVID und gemeldeten SFP-Hersteller-/DDM-Feldern in die UniFi port_table.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=8,
        fix=1,
        build=12,
        date="2026-12-29",
        kind="fix",
        title="QSFP+ (40G) & QSFP28 (100G) Port-Media-Erkennung für MikroTik",
        changes=(
            "Korrekte Media-Zuordnung für Ports über 10 Gbit/s: 25G -> SFP28, 40G -> QSFP+, 100G -> QSFP28.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=9,
        fix=0,
        build=13,
        date="2026-12-29",
        kind="milestone",
        title="TP-Link Switch Port-Designer (TL-SG2210P, TL-SG2008P, EAP660/620 HD, EAP610)",
        changes=(
            "Exakte Hardware-Profile für TL-SG2210P (US8P150, 61 W PoE+, 2x SFP), TL-SG2008P (US8P60, 62 W PoE+ Ports 1-4), EAP660 HD (2.5G, U6-Enterprise), EAP620 HD (U6-Pro) und EAP610 (U6-Lite).",
            "Visueller Switch-Port-Designer in der Pontaro WebUI mit 1-Klick-AP-Presets, PoE-Budget-Validierung und Live-Push an Omada (POST /api/omada/ports/apply).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=10,
        fix=0,
        build=14,
        date="2026-12-29",
        kind="milestone",
        title="TP-Link SG3428MP / TL-SG3428MP Hardware-Profil ergänzt",
        changes=(
            "SG3428MP (24x GbE PoE+ 802.3at, 384 W PoE-Budget + 4x SFP Ports 25-28 -> UniFi US24P500) in omada_profiles.py und TP-Link Port-Designer integriert.",
            "Präfix-tolerantes Matching für Modellnamen mit und ohne 'TL-'-Präfix (z. B. SG3428MP / TL-SG3428MP).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=10,
        fix=1,
        build=15,
        date="2026-12-29",
        kind="fix",
        title="SG3428MP UniFi-Modell auf USW-Pro-HD-24-POE (exakt 24+4 SFP = 28 Ports) korrigiert",
        changes=(
            "UniFi-Modell-Mapping für SG3428MP von US24P500 (26 Ports) auf USW-Pro-HD-24-POE (28 Ports: 24x RJ45 PoE + 4x SFP) umgestellt, damit alle 4 SFP-Ports (25-28) auch grafisch in aktuellen UniFi Controllern dargestellt werden.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=11,
        fix=0,
        build=16,
        date="2026-12-29",
        kind="milestone",
        title="TP-Link TL-SG3210 / SG3210 Hardware-Profil ergänzt",
        changes=(
            "TL-SG3210 (8x GbE Non-PoE + 2x SFP Ports 9-10 -> 10-Port-Layout US8P150 mit port_poe=false) im Profil-Katalog und TP-Link Port-Designer ergänzt.",
            "PoE-Budget-Anzeige im Port-Designer sauber für Non-PoE-Switches (0 W Budget) angepasst.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=12,
        fix=0,
        build=17,
        date="2026-12-29",
        kind="milestone",
        title="OPNsense Dual-WAN (WAN1 + WAN2) Support & Unassigned-Interface-Filter",
        changes=(
            "wan2_interface (z. B. opt1) in OpnsenseConfig, WebUI und Portainer Stack ergänzt; Standard-Gateway-Modell auf UXGPRO (Dual-WAN-fähig) umgestellt.",
            "dpinger Gateway-Latenz & Packet Loss separat für WAN1 und WAN2 (uptime_stats.WAN & uptime_stats.WAN2 + wan1/wan2 Traffic-Graphen).",
            "Nicht zugewiesene VMware/FreeBSD-Interfaces (z. B. vmx3..vmx7 ohne IP/Beschreibung) werden sauber ausgefiltert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=12,
        fix=1,
        build=18,
        date="2026-12-29",
        kind="fix",
        title="10 Gbit/s Link-Speed-Erkennung für OPNsense VMXNET3 (vmx*) & 10G-NICs",
        changes=(
            "OPNsense-Adapter erkennt VMware vmx* (VMXNET3) sowie ix*/ixl*/mlx*-Interfaces bei 'autoselect' automatisch als 10.000 Mbit/s (10 Gbit/s) für das UXGPRO-Gateway.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=13,
        fix=0,
        build=19,
        date="2026-12-29",
        kind="milestone",
        title="AVM FRITZ!Box TR-064 Adapter (5690 Pro, 6850 5G v1, 6850 LTE v1)",
        changes=(
            "Nativer asynchroner TR-064 SOAP-Adapter (httpx + DigestAuth) ohne Zusatz-Dependencies.",
            "Hardware-Profile für FRITZ!Box 5690 Pro (2.5G, Tri-Band Wi-Fi 7 -> UXGPRO/U7-Pro), 6850 5G v1 und 6850 LTE v1 (UGW3/U6-Lite).",
            "Liest Systeminfo, WAN-Traffic inkl. Delta-Raten, externe IP, WLAN-SSIDs/Clients, Hosts-Tabelle und unterstützt TR-064 Reboot.",
            "Eigener AVM FRITZ!Box Tab in der Pontaro WebUI inkl. Live-TR-064-Test und Portainer-Stack-Variablen.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=14,
        fix=0,
        build=20,
        date="2026-12-29",
        kind="milestone",
        title="UniFi-Update-Trigger (Opt-In) für FRITZ!Box, OPNsense, Omada & MikroTik",
        changes=(
            "FRITZ!Box TR-064 Firmware-Update (UserInterface:1 CheckUpdate, GetInfo, X_AVM-DE_DoUpdate) sowie native Updates für OPNsense, Omada (start-online-upgrade) und MikroTik (/rest/system/package/update/install).",
            "UniFi 'upgrade'-Befehl wird sicher abgefangen (Ubiquiti-.bin-URL ignoriert) und bei aktiviertem Opt-In (allow_unifi_updates) an das native Hersteller-Update weitergeleitet.",
            "Neue Endpunkte POST /api/devices/{mac}/check-update und POST /api/devices/{mac}/start-update inkl. PostgreSQL-Audit-Log.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=15,
        fix=0,
        build=21,
        date="2026-12-29",
        kind="milestone",
        title="TP-Link EAP773 (BE9300 Wi-Fi 7 · 10G · PoE++) Profil ergänzt",
        changes=(
            "EAP773 (10G Uplink, Tri-Band Wi-Fi 7, 24.3 W PoE++ 802.3bt -> UniFi U7-Pro-Max) in omada_profiles.py und im TP-Link Port-Designer ergänzt.",
            "Automatische PoE++- (802.3bt) und 10G-Warnhinweise bei Betrieb an 1G-PoE+-Switch-Ports.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=16,
        fix=0,
        build=22,
        date="2026-12-29",
        kind="milestone",
        title="MikroTik CRS326-24G-2S+RM Hardware-Profil & Port-Designer ergänzt",
        changes=(
            "Automatische RouterBOARD-Erkennung für CRS326-24G-2S+RM (24x GbE Non-PoE + 2x 10G SFP+ -> exaktes 26-Port UniFi-Modell USW-Pro-24).",
            "CRS326-24G-2S+RM (ether1..ether24 + sfp-sfpplus1/2) direkt im visuellen Switch Port-Designer auswählbar.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=17,
        fix=0,
        build=23,
        date="2026-12-29",
        kind="milestone",
        title="MikroTik CRS317-1G-16S+RM Hardware-Profil & Port-Designer ergänzt",
        changes=(
            "Automatische RouterBOARD-Erkennung für CRS317-1G-16S+RM (1x GbE + 16x 10G SFP+ = 17 Ports -> UniFi USW-Pro-Aggregation).",
            "CRS317-1G-16S+RM (ether1 + sfp-sfpplus1..16) inkl. 10G SFP+ EEPROM-Telemetrie im Switch Port-Designer auswählbar.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=18,
        fix=0,
        build=24,
        date="2026-12-29",
        kind="milestone",
        title="MikroTik CRS312-4C+8XG-RM Hardware-Profil & Combo-SFP+-Support ergänzt",
        changes=(
            "Automatische RouterBOARD-Erkennung für CRS312-4C+8XG-RM (8x 10G RJ45 + 4x 10G Combo + 1x 1G Mgmt -> UniFi US16XG).",
            "SFP+-EEPROM- & DDM-Auslesung in mikrotik.py auch für combo1..combo4-Ports aktiviert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=19,
        fix=0,
        build=25,
        date="2026-12-29",
        kind="milestone",
        title="MikroTik CRS305-1G-4S+ (CRS305-1G-4S+IN) Hardware-Profil ergänzt",
        changes=(
            "Automatische RouterBOARD-Erkennung für CRS305-1G-4S+ / CRS305-1G-4S+IN (1x GbE + 4x 10G SFP+ = 5 Ports -> UniFi USW-Aggregation).",
            "CRS305-1G-4S+ (ether1 + sfp-sfpplus1..4) im visuellen Switch Port-Designer auswählbar.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=20,
        fix=0,
        build=26,
        date="2026-12-29",
        kind="milestone",
        title="Production Hardening & Audit-Fixes",
        changes=(
            "HTTP Basic Auth Middleware (PONTARO_ADMIN_USER/PASS mit hmac.compare_digest) + Security-Header (X-Frame-Options, nosniff, Referrer-Policy, no-store).",
            "Secret-Maskierung (__REDACTED__) in GET /api/config (database_url wird nie ausgeliefert) inkl. automatischer Wiederherstellung bei PUT /api/config.",
            "PostgreSQL-Sync bei adopt-reset, Erhalt von database_url beim Config-Save, HTTP 503 bei DB-Ausfall in /health.",
            "XML-Escaping für FRITZ!Box TR-064 SOAP, MikroTik-Guard im Omada-Port-Push, Stale-Snapshot-Bereinigung und ENTRYPOINT ['pontaro'] im Dockerfile.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=21,
        fix=0,
        build=27,
        date="2026-12-29",
        kind="milestone",
        title="Vollständige TP-Link Omada Switch-Palette (40 Modelle: SX, SG6, SG3, SG2, ES2)",
        changes=(
            "Kompletter Omada-Switch-Katalog (SX6632YF, SX3032F/16F/08F, SX3206HPP, SG6654X/XHP, SG6428X/XHP, SG3452*/3428*/3218*/3210*, SG2428P/2218*/2210*/2016P/2008*/2005P-PD, ES228/220/210/208/206/205) mit exakten Port-, 2.5G/10G/25G- & PoE/PoE++-Budgets.",
            "Longest-Match-Erkennung für alle Modell-Präfixe (z. B. SG3428XPP-M2 vs. SG3428XMP vs. SG3428X vs. SG3428).",
            "Dynamisch nach Serien gruppiertes Dropdown (<optgroup>) im Switch Port-Designer der WebUI.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=22,
        fix=0,
        build=28,
        date="2026-12-29",
        kind="milestone",
        title="Vollständige MikroTik RouterOS Switch- & Ethernet-Router-Palette (34 Modelle, ohne SwOS CSS*)",
        changes=(
            "Neues Modul mikrotik_profiles.py mit 20 RouterOS-Switches (CRS304..CRS354, CRS418, CRS504..CRS520, netPower 16P) und 14 RouterOS-Ethernet-Routern (CCR2004/2116/2216, RB5009/4011/3011, L009, hEX/S/PoE, PowerBox Pro).",
            "Automatische RouterBOARD- & Rollen-Erkennung (Gateway vs. Switch) inkl. 25G/40G/100G-Mapping und Einbindung im Port-Designer.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=23,
        fix=0,
        build=29,
        date="2026-12-29",
        kind="milestone",
        title="Vollständige Omada AP- (24 Modelle) & MikroTik Wireless/LTE/5G-Palette (19 Modelle)",
        changes=(
            "24 TP-Link Omada Ceiling-Mount- & Wall-Plate-APs (EAP783/773/772/723/725-Wall, EAP690E/683/673/670/660/655/653/650/620/615/613/610, EAP265/245/235/225) inkl. dynamischem AP-Preset-Dropdown im Port-Designer.",
            "19 MikroTik RouterOS Indoor-Wireless-, Mesh- & LTE/5G-Modelle (cAP ax/ac, wAP ax/ac, hAP ax3/ax2/ax lite/ac3/ac2, Audience, Chateau PRO ax/5G ax/LTE18 ax/LTE12, ATL 5G, LHG LTE, SXT LTE, LtAP).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=24,
        fix=0,
        build=30,
        date="2026-12-29",
        kind="milestone",
        title="Vollständiger AVM FRITZ!Box Katalog (25 Modelle: Glasfaser, DSL, Kabel, Mobilfunk & Netzwerk)",
        changes=(
            "FRITZBOX_PROFILES auf 25 Modelle über alle 5 Anschlussarten erweitert: Glasfaser (5690 XGS, 5690 Pro, 5690, 5590/5530 Fiber), DSL (7690, 7682, 7590 AX/7590, 7530 AX/7530, 7510), Kabel (6690/6670/6660/6591 Cable), Mobilfunk (6860 5G, 6850 5G/LTE, 6890/6820 LTE) und Netzwerk (4690, 4060, 4050, 4040).",
            "Longest-Match-Erkennung für verschachtelte Modellnamen (z. B. 5690 XGS / 5690 Pro vor 5690, 7590 AX vor 7590) sowie neuer Endpunkt GET /api/fritzbox/profiles und gruppiertes <optgroup>-Dropdown in der WebUI.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=25,
        fix=0,
        build=31,
        date="2026-12-30",
        kind="milestone",
        title="Echtes LLDP-, FDB- & Uplink-Topologie-Mapping für die UniFi Topologie-Grafik",
        changes=(
            "Neuer herstellerübergreifender Topologie-Korrelator (topology.py): verknüpft reale MikroTik LLDP-/CDP-/MNDP-Nachbarn (/rest/ip/neighbor), Omada uplinkMac/uplinkPort-Daten und Switch-FDBs (mac_table) zu einer kanonischen Gateway → Core-Switch → Access-Switch → AP-Hierarchie.",
            "UniFi Inform Payload (payload.py) um lldp_table und Switch/AP-uplink (uplink_mac, uplink_remote_port, port_idx) erweitert.",
            "OmadaAdapter um natives check_update() und set_port_poe() ergänzt.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=26,
        fix=0,
        build=32,
        date="2026-12-30",
        kind="milestone",
        title="Live-Client-Traffic-Graphen (rx_bytes-r / tx_bytes-r) für WLAN- & Kabel-Clients",
        changes=(
            "Echte Delta-Durchsatzraten (rx_bytes-r, tx_bytes-r, bytes-r) pro WLAN-Client in sta_table sowie pro kabelgebundenem Client in port_table[].mac_table (Omada Wired trafficDown/Up & MikroTik Single-Host-Access-Ports).",
            "MikroTik WiFi-Adapter erweitert um echte packets-Zähler sowie tx-rate/rx-rate Link-Geschwindigkeiten; Omada WiFi-Adapter um packetsDown/packetsUp.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=27,
        fix=0,
        build=33,
        date="2026-12-30",
        kind="milestone",
        title="Paket A+B+C: Port-/AP-Graphen, Hardware-Health, PoE Power-Cycle, Locate, FRITZ!Box Block & Rate-Limits",
        changes=(
            "Paket A: Switch-Port Live-Traffic-Raten (rx_bytes-r/tx_bytes-r/rx_packets-r), Omada AP-Airtime/Interferenz/Retries (cu_total, cu_self_rx/tx, tx_retries, satisfaction), MikroTik Lüfter/Watt/Sensoren (fan_level, temps, total_used_power) und FRITZ!Box DSL-CRC-Fehler.",
            "Paket B: Echter PoE Power-Cycle (Omada & MikroTik), Locate/LED-Blinken (Omada & MikroTik) sowie FRITZ!Box Client-Block/Unblock per TR-064 X_AVM-DE_HostFilter:1.",
            "Paket C: Bidirektionales Port Enable/Disable & PoE-Override aus UniFi system_cfg / Befehlen sowie Client-Bandbreitenlimits (MikroTik Simple Queues & Omada Client Rate-Limits).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=28,
        fix=0,
        build=34,
        date="2026-12-30",
        kind="milestone",
        title="100 % Live-Backend-Komplettierung: VPN-Tunnel, Speedtest, OPNsense Temp/Shaper, MikroTik RF/VLAN & Bidirektionaler Exporter",
        changes=(
            "OPNsense: System-Temperatursensoren (/api/diagnostics/system/systemTemperature), WireGuard/IPsec/OpenVPN Tunnel-Status & Traffic (vpn_table), Speedtest-Historie & Live-Trigger (speedtest-status / os-speedtest-community) sowie Traffic-Shaper Client-Limits.",
            "MikroTik & Omada: Port-Broadcast/Multicast-Zähler, MikroTik WiFi RF-Monitor (noise-floor, CCQ, channel-utilization), MikroTik WireGuard/IPsec VPN-Tunnel und natives VLAN-Switching (set_port_vlan) aus UniFi system_cfg.",
            "FRITZ!Box: Vollständige DSL/WAN-Leitungstelemetrie (Sync-Rate, SNR-Margin, Dämpfung, CRC/FEC-Fehler via WANDSLInterfaceConfig:1).",
            "Bidirektionaler Config-Exporter (exporter.py + POST /api/export/preview & /api/export/apply): Synchronisiert UniFi VLANs & WLANs live auf OPNsense, MikroTik RouterOS und TP-Link Omada.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=29,
        fix=0,
        build=35,
        date="2026-12-30",
        kind="milestone",
        title="Switch/AP/Modem Feinschliff (STP, LAG, 320 MHz, scan_table, IPv6, NAT, 5G) & UniFi Network Controller v9 WebUI",
        changes=(
            "Switch & AP: STP/RSTP-Portstatus (stp_state), LAG/LACP-Bonding (agg_port_idx), Port-Isolation, Kanalbreite (ht: 20/40/80/160/320 MHz) sowie Nachbar-AP-Umgebungsscan (scan_table).",
            "Modem & Gateway: IPv6-WAN/LAN-Adressen (OPNsense & MikroTik), Port-Forwarding/NAT-Auslesung (OPNsense D-NAT & FRITZ!Box TR-064) sowie 5G/LTE-Zellwerte (RSRP, RSRQ, SINR, Band, Netzbetreiber).",
            "UniFi Network Controller v9 WebUI: Obsidian + UniFi-Blue (#006fff) Design, Live-Hero-Cards (WAN, Speedtest-Trigger, VPN, Modem/5G-Leitung), Locate-LED-Buttons pro Gerät und bidirektionaler Config-Sync (Import & Export) direkt im UI.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=30,
        fix=0,
        build=36,
        date="2026-12-30",
        kind="milestone",
        title="Vollausbau 1+2+3: Geräte-Drawer, Update/PoE-Buttons, MikroTik Port-Push, AP-Radio-Push, RF-Scan, NAT-Export, Prometheus, Alerts, Backup/Restore & HTTPS",
        changes=(
            "WebUI-Vollausbau: Firmware-Update-Buttons pro Gerät, UniFi-v9 Slide-Over Geräte-Detail-Drawer (Ports inkl. PoE Power-Cycle, SFP-DDM, VPN, NAT, RF-Scan), MikroTik Port-Push im Port-Designer (/api/mikrotik/ports/apply) und Backup/Restore + Webhook-Alerting im UI.",
            "Protokoll & Exporter: AP-Kanal & TX-Power-Push aus UniFi system_cfg auf Omada & MikroTik, On-Demand RF-Scan (/api/devices/{mac}/rf-scan) sowie NAT/Port-Forwarding-Export auf OPNsense & FRITZ!Box.",
            "Betrieb & Ops: Prometheus /metrics Endpunkt für Grafana, JSON Backup/Restore (/api/backup & /api/restore), natives HTTPS/TLS (API_TLS_CERTFILE / API_TLS_KEYFILE), Webhook-Alerting (Discord/Slack/Gotify) und aktualisierter portainer-stack.yml.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=31,
        fix=0,
        build=37,
        date="2026-12-30",
        kind="milestone",
        title="UniFi Bandwidth-Profile-Sync & 5 neue WebUI-Prozesse (Clients-Tab, Live-Topologie-SVG, Drawer-Reboot/Port-Toggle, NAT-Export & WAN-Sparkline)",
        changes=(
            "UniFi Bandwidth-Profile Auto-Sync (POST /api/sync/bandwidth-profiles): Liest rest/usergroup & rest/user aus dem UniFi Controller und setzt Limits live auf MikroTik, Omada & OPNsense um.",
            "Neuer Clients-Tab (/api/clients + Kick, Block/Unblock, Bandbreitenlimit) und neuer interaktiver Live-Topologie-Tab (SVG-Karte aus /api/topology).",
            "Geräte-Drawer um Reboot-Button & Port-Enable/Disable-Toggle erweitert, Export-Tab um NAT/Port-Forwarding-Editor ergänzt sowie Live-WAN-Sparkline, Auto-Refresh-Pause und Security-Status in der Sidebar.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=31,
        fix=1,
        build=38,
        date="2026-12-30",
        kind="fix",
        title="MIT Open-Source-Release-Vorbereitung (LICENSE, Metadaten, Markenrechts-Disclaimer & IPv6-Anonymisierung)",
        changes=(
            "Offizielle MIT-Lizenzdatei (LICENSE, Copyright © 2026-2027 Thomas Müller (itm)) sowie Lizenz-/Autor-Metadaten in pyproject.toml ergänzt.",
            "Markenrechts- und Lizenz-Hinweise in README.md hinzugefügt.",
            "Test-IPv6-Präfix in tests/test_full_backend_live.py auf das offizielle RFC-3849-Dokumentationspräfix 2001:db8::2/64 anonymisiert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=32,
        fix=0,
        build=39,
        date="2026-12-30",
        kind="milestone",
        title="Vollständige pfSense CE / Plus Unterstützung (REST API v2) mit 100 % OPNsense-Parität",
        changes=(
            "Neuer produktiver PfsenseAdapter (pfsense.py) für pfSense-pkg-RESTAPI v2: Dual-WAN, 10G VMXNET3, IPv6, dpinger Latenz/Loss, ARP/DHCP, WireGuard/IPsec/OpenVPN VPN-Tunnel, NAT/Port-Forwards, Temp-Sensor, Reboot, Block/Unblock-Alias, Traffic-Shaper-Limiter und natives pfSense-Update.",
            "Volle Einbindung in Daemon, Importer (VLANs + Static DHCP), Bidirektionaler Exporter (VLANs + NAT), API-Secret-Redaction, WebUI (eigener pfSense-Tab + Filter) und portainer-stack.yml.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=33,
        fix=0,
        build=40,
        date="2026-12-30",
        kind="milestone",
        title="UniFi Network 11.2 WebUI Redesign (44px Topbar, 54px Icon-Rail, Activity-Chart & Signal-Density-Skala)",
        changes=(
            "Pixel-treues UniFi Network 11.2 Dark-Design (#0c0d10 / #131418): 44px Topbar mit Network-Pill, 54px SVG-Icon-Rail links, flache Tabellenzeilen mit grünen Status-Dots.",
            "Neuer vollbreiter Activity-SVG-Graph (Download in Blau #3898ff, Upload in Lila #a87ffb) sowie die UniFi-typische WiFi-Signal-Density-Leiste (-90 bis -30 dBm).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=34,
        fix=0,
        build=41,
        date="2026-12-30",
        kind="milestone",
        title="Interaktiver Guided Setup Assistent (7 Schritte mit Live-Checklisten & Kopierbefehlen)",
        changes=(
            "Neuer 7-Schritte Guided Setup Assistent direkt in der WebUI (UniFi Controller, OPNsense, pfSense, TP-Link Omada, MikroTik RouterOS, AVM FRITZ!Box, Abschluss & Adoption).",
            "Zeigt exakt, was im jeweiligen Zielsystem eingestellt werden muss (inkl. 1-Klick-Kopierbefehlen für MikroTik RouterOS & pfSense, Live-Verbindungstests pro Schritt und direktem Hot-Reload + Sync).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=35,
        fix=0,
        build=42,
        date="2026-12-30",
        kind="milestone",
        title="Eingebettete Komponenten-Assistenten direkt in jedem Hersteller-Tab (UniFi, OPNsense, pfSense, Omada, MikroTik, FRITZ!Box)",
        changes=(
            "Jeder einzelne Konfigurations-Tab (UniFi Controller, OPNsense, pfSense, TP-Link Omada, MikroTik RouterOS, AVM FRITZ!Box) enthält ab sofort einen eigenen aufklappbaren Komponenten-Assistenten mit Checklisten & 1-Klick-CLI-Kopierbefehlen — jederzeit nutzbar, nicht nur beim First Run.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=35,
        fix=1,
        build=43,
        date="2026-12-30",
        kind="fix",
        title="Production-Stability-Patch (API-Error-Handling, Cache-TTL-Pruning, Webhook-Redaction, TLS-Healthcheck & NPM Portainer Stack)",
        changes=(
            "11 API-Aktionshandler (Locate, Speedtest, RF-Scan, Port-Toggle/Power-Cycle, Reboot, Client-Kick/Block/Rate-Limit, Port-Plan) liefern bei ungültigen Eingaben oder Gerätefehlern sauberes JSON 400/502 statt HTTP 500.",
            "TTL-Pruning für _client_counters, _port_counters und _alert_last_sent im BridgeDaemon verhindert unbegrenztes Speicherwachstum im 24/7-Dauerbetrieb.",
            "alerts.webhook_url wird in /api/config sauber maskiert (__REDACTED__) und beim Speichern wiederhergestellt.",
            "Dockerfile- und Portainer-Healthcheck prüfen automatisch HTTPS, sobald API_TLS_CERTFILE + API_TLS_KEYFILE gesetzt sind.",
            "Neuer gehärteter Portainer-Stack portainer-stack-npm.yml für den Betrieb hinter Nginx Proxy Manager (ohne offenen Host-Port 8090, isoliertes DB-Netz, Log-Rotation).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=36,
        fix=0,
        build=44,
        date="2026-12-30",
        kind="milestone",
        title="Mehrsprachige WebUI & Dokumentation in 5 Sprachen (DE, EN, ES, FR, IT)",
        changes=(
            "Neue Zero-Dependency WebUI-i18n-Engine (unifi_bridge/web/i18n.js, Endpunkt /i18n.js) mit Live-Sprachumschalter (DE / EN / ES / FR / IT) in der Topbar, Browser-Spracherkennung und localStorage-Persistenz.",
            "Vollständige, aktuelle Dokumentation in 5 Sprachen: README.md (DE), README.en.md (EN), README.es.md (ES), README.fr.md (FR) und README.it.md (IT) inkl. Sprachwechsler.",
            "pyproject.toml package-data um web/*.js erweitert, sodass i18n.js in allen Docker- und Wheel-Builds enthalten ist.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=36,
        fix=1,
        build=45,
        date="2026-12-30",
        kind="fix",
        title="Automatisierter Multi-Arch Docker-Container-Autobuild (GHCR) & OPNsense mimugmail-Repo-Anleitung",
        changes=(
            "GitHub Actions CI/CD-Workflow (.github/workflows/docker-publish.yml): Führt bei jedem Commit/Tag automatisch pytest aus, verifiziert den gebauten Container per Live-Smoke-Test (/health & /i18n.js) und veröffentlicht Multi-Arch-Images (linux/amd64 + linux/arm64) auf ghcr.io/itmkoeln/pontaro.",
            "portainer-stack.yml, portainer-stack-npm.yml, docker-compose.yml und alle 5 READMEs direkt auf ghcr.io/itmkoeln/pontaro:latest umgestellt (kein manuelles docker build mehr nötig).",
            "OPNsense Setup- & Komponenten-Assistent um die exakten Befehle für das mimugmail Community-Repo (os-speedtest-community) ergänzt.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=37,
        fix=0,
        build=46,
        date="2026-12-30",
        kind="milestone",
        title="Production Guardrails: Provisioning Safe-Mode, Poll Grace-Period, Staged Rollout & Rotierende Auto-Backups",
        changes=(
            "Provisioning Safe-Mode (allow_unifi_provisioning=false als Standard): Blockiert und auditiert automatische UniFi system_cfg Port-/PoE-/VLAN-/Radio-Änderungen bis zur expliziten Freigabe in WebUI oder ENV.",
            "Anti-Flapping Poll Grace-Period (poll_grace_failures=2): Puffert kurzzeitige Geräte-API-Hänger mit Zero-Rate-Heartbeats ab und löst erst nach Überschreiten der Schwelle Offline-Status + Webhook-Alert aus.",
            "Staged Rollout (staged_rollout): Neu erkannte, noch nicht adoptierte Geräte starten auf Wunsch pausiert und werden einzeln per Live-Toggle in UniFi freigeschaltet.",
            "Automatische rotierende State/Config-Backups (auto_backup_keep=7) inkl. aller UniFi mgmt.authkeys unter /data/backups/ + neue Endpunkte GET /api/backups & POST /api/backups/now.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=37,
        fix=1,
        build=47,
        date="2026-12-30",
        kind="fix",
        title="Konfigurierbare IP-Allowlist (CIDRs + alternative IP-Bereiche), Proxy-Trust & UniFi 11.2 Integrations-Hinweis",
        changes=(
            "Neue konfigurierbare IP-Allowlist (api.allowed_cidrs / API_ALLOWED_CIDRS) für primäres Management-VLAN + beliebige alternative IP-Bereiche/VPNs (IPv4 & IPv6) inkl. X-Forwarded-For-Auswertung hinter Nginx Proxy Manager (trust_proxy_headers).",
            "Live in der WebUI konfigurierbare Karte 'Zugriff & Sicherheit' (IP-Bereiche, Reverse-Proxy-Trust, Basic Auth).",
            "UniFi Setup- & Komponenten-Assistent auf UniFi Network 11.2 / UniFi OS Server aktualisiert (Einstellungen -> System -> Integrations, Web-Port z. B. :11443).",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=37,
        fix=2,
        build=48,
        date="2026-12-30",
        kind="fix",
        title="Auto-HTTPS URL-Normalisierung, klare OPNsense-Fehlerdiagnose & OPNsense 26.x /api/interfaces/overview/export Fallback",
        changes=(
            "Alle Geräte-URLs (OPNsense, pfSense, Omada, MikroTik, FRITZ!Box) ergänzen fehlendes 'https://' automatisch (z. B. '10.11.0.1' -> 'https://10.11.0.1').",
            "OpnsenseAdapter meldet Verbindungs- und Auth-Fehler (401/403/Timeout) jetzt klar statt irreführender MAC-Fehlermeldung und nutzt /api/interfaces/overview/export als Fallback für OPNsense 25.x/26.x.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=38,
        fix=0,
        build=49,
        date="2026-12-30",
        kind="milestone",
        title="Dynamisches UniFi Firmware-Version-Alignment (Geräte erscheinen als 'Aktuell', automatisches Lernen aus stat/device)",
        changes=(
            "Neue Option align_unifi_firmware_version (Standard: true, Env UNIFI_ALIGN_FIRMWARE_VERSION): Meldet dem UniFi Controller automatisch die aktuelle Ziel-Firmware-Version je Modell (z. B. 1.13.8 für UXGPRO), sodass kein falsches 'Update Available'-Badge mehr erscheint.",
            "Auto-Learn direkt vom UniFi Controller: Liest upgrade_to_firmware aus stat/device (alle 10 Min.) und passt sich automatisch an künftige UniFi-Controller-Updates an; die echte Hersteller-Version (z. B. OPNsense 26.7.11) bleibt in Pontaro & /status sichtbar.",
            "Sobald ein echtes Hersteller-Update vorliegt (und allow_unifi_updates aktiv ist), wird weiterhin gezielt der UniFi Update-Button aktiviert.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=38,
        fix=1,
        build=50,
        date="2026-12-30",
        kind="fix",
        title="OPNsense Dual-WAN Device-Mapping (vmx0/vmx1 -> wan/opt1), UXGPRO Port-Table (eth2/eth3) & WAN1/WAN2 UniFi-Import",
        changes=(
            "OpnsenseAdapter kombiniert getInterfaceConfig + /api/interfaces/overview/export, damit FreeBSD-Gerätenamen wie vmx0/vmx1 zuverlässig als wan (WAN1) und opt1 (WAN2) erkannt werden.",
            "UXGPRO Inform-Payload mappt WAN1 -> eth2 (Port 3) und WAN2 -> eth3 (Port 4) inkl. vollständiger 4-Port port_table für UniFi Network 11.2 Downstream/Upstream-Aktivität.",
            "Config-Importer (Gerät -> UniFi) extrahiert ab sofort auch OPNsense WAN1 & WAN2 und legt sie per 1-Klick direkt unter UniFi Settings -> Internet (rest/networkconf purpose=wan) an.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=38,
        fix=2,
        build=51,
        date="2026-12-30",
        kind="fix",
        title="Sofortiges Firmware-Auto-Learn aus UniFi-Upgrade-Befehl (löst hängenden Adoption-Balken), HTTP-404 Re-Adopt & WAN-Deduplizierung",
        changes=(
            "Schickt UniFi während der Adoption einen Zwangs-Upgrade-Befehl, lernt Pontaro die exakte Zielversion sofort aus cmd.params['version']/url und sendet direkt ein passendes Bestätigungs-Inform — der Adoption-Balken schließt innerhalb von Sekunden grün ab.",
            "UnifiInformClient behandelt nun auch HTTP 404 (UniFi OS 6 / Network 11.2) mit automatischem Re-Adoption-Fallback statt hängender Fehler-Schleife.",
            "OPNsense Config-Importer dedupliziert bereits als WAN/WAN2 erkannte vmx0/vmx1-Subnetze sauber aus der vlan-only-Liste.",
        ),
    ),
    ChangelogEntry(
        version=1,
        milestone=39,
        fix=0,
        build=52,
        date="2026-12-30",
        kind="milestone",
        title="OPNsense x UniFi Live-Härtung: Dual-WAN Failover, Client-Deduplizierung, UniFi-API-Live-Test & Persistente Ziel-Firmware",
        changes=(
            "Gelernte UniFi Ziel-Firmware-Versionen (z. B. UXGPRO 6.1.13.37539) überleben Hot-Reloads und sind direkt als Standard hinterlegt.",
            "UnifiConfig.controller_url ergänzt fehlendes 'https://' automatisch, meldet die exakt angefragte URL/Port bei Verbindungsfehlern und bietet jetzt einen eigenen 1-Klick-Button 'UniFi Management API testen' (POST /api/test/unifi).",
            "Aktive Dual-WAN dpinger Failover-Erkennung: schaltet payload.uplink bei WAN1-Ausfall automatisch auf WAN2 um und sendet wan_failover / wan_recovered Webhook-Alerts.",
            "Automatische Client-Deduplizierung: Gateway ARP-Tabellen filtern MACs heraus, die bereits aktiv als WLAN-Client an einem AP hängen.",
        ),
    ),
)

APP_NAME: str = "Pontaro"
APP_TAGLINE: str = "Multi-Vendor UniFi Network Bridge"
CURRENT_RELEASE: ChangelogEntry = CHANGELOG[-1]
VERSION_MAJOR: int = CURRENT_RELEASE.version
VERSION_MILESTONE: int = CURRENT_RELEASE.milestone
VERSION_FIX: int = CURRENT_RELEASE.fix
BUILD_NUMBER: int = CURRENT_RELEASE.build
VERSION_STRING: str = CURRENT_RELEASE.semver
FULL_VERSION: str = CURRENT_RELEASE.display
