# Changelog — Pontaro

Versionsschema: **`Version.Milestone.Fix (Build N)`**
- **Version**: Major-Release / Architektur-Generation
- **Milestone**: Funktions-Meilenstein
- **Fix**: Fehlerbehebung / Patch innerhalb eines Meilensteins
- **Build**: Fortlaufende, streng monoton steigende Build-Nummer über alle Releases, Meilensteine und Fixes

---

## 1.42.1 (Build 80) — 2027-01-02 · *Fix*
**Echtzeit-WAN-Auslastung (`GetAddonInfos`) direkt von den FRITZ!Boxen in Gateway WAN1/WAN2 spiegeln**
- FRITZ!Box TR-064 liest jetzt `WANCommonInterfaceConfig:1#GetAddonInfos` (`NewByteReceiveRate`, `NewByteSendRate` & 64-Bit-Zähler) und spiegelt die exakte 1-Sekunden-Echtzeit-Auslastung direkt in WAN1/WAN2 des Gateways (`OPNsense-GW`).

## 1.42.0 (Build 79) — 2027-01-02 · *Milestone*
**UDM-Pro-verifizierte native Gateway-Telemetrie (`uptime_stats.uptime`, `alerting_monitors`, `uplink` & `rx_rate`/`tx_rate`)**
- 1:1 gegen eine native UDM Pro (UniFi Network 11.2) abgeglichen: ergänzt `uptime` und `alerting_monitors` (`health: "good"`) in `uptime_stats` (behebt `0%` in der Dashboard-Sidebar).
- Stellt `uplink`, `wan1`, `wan2` und `port_table` exakt auf das native Schema um (`name: eth2/eth3`, `comment`, `physical_ports`, `gateway_present`, `nameservers`, `availability`, `rx_rate`/`tx_rate`, `speedtest_status: "Idle"`, `last_wan_ip`, `ip_stale: false`).

## 1.41.6 (Build 78) — 2026-12-30 · *Fix*
**AVM TR-064 Kurzpfade (`/upnp/control/wanpppconn1` & `/upnp/control/wanipconn1`) für FRITZ!Box 5690 Pro PPPoE IPv4/IPv6**
- Fragt jetzt zuerst die offiziellen AVM TR-064 Kurzpfade `/upnp/control/wanpppconn1` und `/upnp/control/wanipconn1` (mit Fallback auf die Langpfade) ab, sodass PPPoE-Modelle wie die FRITZ!Box 5690 Pro ihre echte öffentliche IPv4 & IPv6 zuverlässig an das Gateway spiegeln.

## 1.41.5 (Build 77) — 2026-12-30 · *Fix*
**KRITISCH: FRITZ!Box Speichern & Persistenz gefixt (`collectMikrotikFromDOM` Selector-Kollision mit `.mt-card.fb-card`)**
- Scopet `collectMikrotikFromDOM()` auf `#mikrotik-list .mt-card` und `collectFritzboxFromDOM()` auf `#fritzbox-list .fb-card` — behebt den stillen `TypeError` in `saveFullConfig()`, der bisher verhinderte, dass FRITZ!Boxen gespeichert, persistiert und als Adapter gestartet wurden!
- Umschließt das gesamte `saveFullConfig()` mit `try/catch`, damit Fehler beim Speichern immer als roter Toast sichtbar sind.

## 1.41.4 (Build 76) — 2026-12-30 · *Fix*
**UniFi `www`-Subsystem Online-Status (`speedtest-status` aus echter `dpinger`-Latenz) & `system-stats` Dict (CPU/RAM)**
- Sendet `speedtest-status` (`status_ping: 2`, `status_summary: 2`) mit echter `dpinger`-Latenz auch ohne Speedtest-Lauf, damit UniFis `www`-Subsystem von `error` auf `ok` (Online) springt.
- Sendet `system-stats` im nativen UniFi-11.2-Dict-Format (`{cpu, mem, uptime}`) für CPU- & RAM-Anzeige im Controller.
- Ergänzt `ethernet_table`, `uplink`, `internet: true` und Fallback-`radio_table` für Access Points (`_attach_ap_fields`), damit FRITZ!Boxen im AP-Modus zuverlässig in UniFi Network 11.2 adoptiert werden.

## 1.41.3 (Build 75) — 2026-12-30 · *Fix*
**FRITZ!Box & MikroTik Persistenz-Härtung (`preserve_on_empty`, Profile-Ladereihenfolge & Save-Guard)**
- Schützt gespeicherte FRITZ!Box- & MikroTik-Passwörter in `api.py` auch bei leeren Feldern (Browser-Autofill).
- Lädt Modell-Profile vor `fetchConfig()` (alle 25 FRITZ!Box-Profile sofort im Dropdown verfügbar) und blockiert `saveFullConfig()`, solange `currentConfig` noch nicht geladen ist.

## 1.41.2 (Build 74) — 2026-12-30 · *Fix*
**Interne UniFi-Inform-Model-Codes (`U7PRO`/`UAL6`/`UAP6MP`/`U7PG2`/`US24P250`) statt Marketing-Namen**
- Übersetzt Marketing-Namen mit Bindestrich (`U7-Pro`, `U6-Lite`, `U6-Pro`, `UAP-AC-PRO`, `USW-Pro-24-PoE` etc.) in `payload.py` automatisch in die echten internen UniFi-Inform-Codes, damit FRITZ!Box-, Omada- und MikroTik-APs/Switches nicht mehr mit `HTTP 404` von UniFi Network 11.2 abgelehnt werden.
- FRITZ!Boxen im Switch-Modus nutzen jetzt sauber `US8P60` statt des Gateway-Modells.

## 1.41.1 (Build 73) — 2026-12-30 · *Fix*
**FRITZ!Box PPPoE-Fallback (`0.0.0.0`/`::`) & direktes Spiegeln der öffentlichen IPv4 in Gateway WAN1/WAN2**
- Fragt `WANPPPConnection:1` jetzt auch dann ab, wenn `WANIPConnection:1` `0.0.0.0` oder `::` liefert (wichtig für Telekom PPPoE auf der 5690 Pro).
- Spiegelt die öffentliche IPv4 der FRITZ!Box jetzt direkt in `wan1.ip` / `wan2.ip` / `port_table` des Gateways (statt nur in `geo_info.address`).

## 1.41.0 (Build 72) — 2026-12-30 · *Milestone*
**AVM FRITZ!Box Hybrid-Modus (AP / Gateway / Switch / Nur-WAN-Feed) + Gateway WAN1/WAN2 IPv4/IPv6 Mirroring**
- FRITZ!Box TR-064 liest jetzt zusätzlich zur öffentlichen IPv4 auch die echte öffentliche IPv6-Adresse & das IPv6-Präfix (`X_AVM_DE_GetExternalIPv6Address` / `X_AVM_DE_GetIPv6Prefix`) sowie Live-GeoIP/ASN-Providerdaten aus.
- Neue WebUI-Optionen pro FRITZ!Box: **UniFi-Rolle** (`Gateway`, `Access Point`, `Switch / Modem-Node`, `Nur WAN-Datenfeed`), **In Gateway-WAN spiegeln** (`WAN 1` / `WAN 2`) und **WAN IP-Protokolle** (`IPv4 + IPv6` / `Nur IPv4` / `Nur IPv6`).
- Der Daemon spiegelt öffentliche IPv4/IPv6, Provider/ASN & Leitungs-Telemetrie (Glasfaser/DSL/5G) automatisch in `WAN1`/`WAN2` des aktiven Gateways (OPNsense/pfSense), komplett ohne Gateway-Konflikt in UniFi.

## 1.40.1 (Build 71) — 2026-12-30 · *Fix*
**Gateway `internet: true`, `active_uplink` & `status: active/failover` für WAN1/WAN2**
- Setzt `internet: true` am Gateway-Inform sowie `status` (`active` / `failover` / `failed`) und `bytes-r` auf `wan1`, `wan2` und `if_table` (`eth2`/`eth3`) für den Online-/Active-Status in UniFi Network 11.2.

## 1.40.0 (Build 70) — 2026-12-30 · *Milestone*
**WAN ISP / Provider-Erkennung & GeoIP/ASN-Attribution (`geo_info` & `active_geo_info` für WAN1 & WAN2)**
- Automatische GeoIP/ASN-Erkennung via `ipwho.is` (6h-Cache) für öffentliche WAN-IPs bzw. das aktive Default-WAN1 sowie DNS-Auflösung für konfigurierbare öffentliche IPs / DynDNS-Hostnamen je WAN hinter NAT.
- Neue optionale Felder **ISP / Provider WAN1 & WAN2** und **Öffentliche IP / DynDNS WAN1 & WAN2** in der OPNsense-WebUI (inkl. automatischer DACH-ASN-Zuordnung wie `Deutsche Telekom AG` → AS3320, `O2 Deutschland` → AS6805 für UniFi-Provider-Icons).
- Überträgt `geo_info` und `active_geo_info` sowie `wan1`/`wan2` `isp_name` & `isp_organization` im UniFi Inform-Payload.

## 1.39.17 (Build 69) — 2026-12-30 · *Fix*
**`UXGPRO` WAN-Online-Telemetrie (`if_table` `gateways`/`is_uplink`/`latency`, `uptime_stats` `time_period`, `last_wan_interfaces`)**
- Ergänzt `gateways`, `dns`, `is_uplink`, `latency`, `drops` und `uptime` direkt in `if_table` (`eth2`/`eth3`) sowie in `wan1`/`wan2`, ergänzt `time_period: 86400` & `alerting_monitors: []` in `uptime_stats` und sendet `last_wan_interfaces` / `last_wan_status`, damit UniFi Network 11.2 beide WANs als **Online** anzeigt.

## 1.39.16 (Build 68) — 2026-12-30 · *Fix*
**`UXGPRO` Gateway-Port-Mapping im Importer immer kanonisch schreiben (`eth2=WAN`, `eth3=WAN2`)**
- Beim Geräte-Sync in UniFi überschreibt der Importer für `UXGPRO` jetzt vorhandene vertauschte/kaputte `ethernet_overrides` atomar per `PUT rest/device/{id}` mit der sauberen Zuordnung (`eth0=LAN`, `eth1=LAN2`, `eth2=WAN`, `eth3=WAN2` bzw. `LAN2`).

## 1.39.15 (Build 67) — 2026-12-30 · *Fix*
**`UXGPRO` `port_table[].name` auf `eth0..eth3` umgestellt (behebt `pattern: eth[0-9]{1,2}` endgültig!)**
- UniFi Network 11.2 kopiert `port_table[].name` beim Speichern von *Gateway Ports* direkt in `ethernet_overrides[].ifname`. Durch die Umstellung von `"Port 1 (LAN)"` auf `"eth0"`..`"eth3"` gehen alle WAN-/LAN-Port-Zuweisungen jetzt ohne `400 InvalidValue` durch!

## 1.39.14 (Build 66) — 2026-12-30 · *Fix*
**`UXGPRO` `ethernet_table` (behebt `ifname`-Validierungsfehler `eth[0-9]{1,2}`) & freie WAN-Failover-Priorität**
- Sendet `ethernet_table` (`eth0..eth3` mit 4 strikt eindeutigen Port-MACs) im Inform-Modus, sodass UniFis *Settings → Internet*-UI beim Speichern gültige `eth0..eth3`-`ifname`-Werte übermittelt.
- Importer ermittelt automatisch eine freie `wan_failover_priority` (behebt `WanFailOverPriorityAlreadyExists`).

## 1.39.13 (Build 65) — 2026-12-30 · *Fix*
**`UXGPRO` Inform-WAN-Verknüpfung (`if_table` `eth0..eth3` + Schutz vor `6.x` RabbitMQ-Modus)**
- Sendet `if_table` mit `eth0..eth3` exakt passend zu `ethernet_overrides` (`eth2=WAN`, `eth3=WAN2`), damit UniFi 11.2 `wan1`/`wan2`, `Port`, `Uptime`, `Latency` und `Downstream-/Upstream-Aktivität` aus den Inform-Paketen ableitet.
- Blockiert das Auto-Learn von UniFi-OS-`4.x`/`6.x`-Versionen beim `UXGPRO` (hält `UXGPRO` dauerhaft im Inform-Modus inkl. Port Manager & `port_table`).

## 1.39.12 (Build 64) — 2026-12-30 · *Fix*
**Verlustsichere Secret-Speicherung (UniFi API-Key & Hersteller-Secrets)**
- Verhindert, dass Browser-Autofill oder leere Passwortfelder beim Speichern bestehende UniFi API-Keys, Passwörter oder OPNsense/pfSense/Omada-Secrets löschen (`preserve_on_empty` + `autocomplete="new-password"`).

## 1.39.11 (Build 63) — 2026-12-30 · *Fix*
**Robuster Sync-Endpunkt (`POST /api/sync`) mit direkter Adapter-Fehleranzeige**
- `trigger_sync()` und `POST /api/sync` fangen Fehler pro Adapter sauber ab (kein HTTP `500` mehr) und zeigen die exakte Ursache direkt im WebUI-Toast an.

## 1.39.10 (Build 62) — 2026-12-30 · *Fix*
**Stellt volle 4-Port `UXGPRO` `port_table` in UniFi 11.2 wieder her**
- Entfernt das Überschreiben von `if_table` und `ethernet_table` beim `UXGPRO` (Regression seit `v1.39.3`), sodass UniFi 11.2 wieder alle 4 Ports inkl. Live-Tx/Rx-Zählern und den gesetzten 🌐-WAN-Ports (`Port 3 = WAN1`, `Port 4 = WAN2`) anzeigt.

## 1.39.9 (Build 61) — 2026-12-30 · *Fix*
**Secret-Wiederherstellung (`__REDACTED__`) für alle Hersteller-Verbindungstests**
- `POST /api/test/{opnsense|pfsense|omada|mikrotik|fritzbox}` stellt gespeicherte Secrets/Passwörter ab sofort automatisch wieder her, wenn die WebUI den maskierten Platzhalter `__REDACTED__` übermittelt — Secrets müssen beim Testen oder erneutem Aufrufen der Einstellungen nie wieder neu eingetippt werden.

## 1.39.8 (Build 60) — 2026-12-30 · *Fix*
**Exaktes `UXGPRO` WAN1/WAN2-Alignment (`Port 3=eth2 WAN1`, `Port 4=eth3 WAN2`) mit eindeutigen Port-MACs**
- Richtet `wan1`/`wan2`, `port_table`, `if_table` und `ethernet_table` exakt auf die von UniFi gesetzten Globus-WAN-Ports (`Port 3 = eth2 = WAN1`, `Port 4 = eth3 = WAN2`) aus und garantiert eindeutige MACs für alle 4 Ports (auch für ungenutzte Ports).

## 1.39.7 (Build 59) — 2026-12-30 · *Fix*
**Fix für leere `UXGPRO` `port_table` nach Re-Adopt, `pfsync0`/`Unassigned`-Filter & CIDR `address`**
- Entfernt die fehlerhafte `ethernet_table` mit doppelter Fallback-MAC (verhinderte, dass UniFi 11.2 `port_table` übernimmt).
- Filtert `pfsync0` und `Unassigned Interface` sauber aus OPNsense heraus und ergänzt das CIDR-Feld `address` (`10.0.0.2/24`) in `network_table`.

## 1.39.6 (Build 58) — 2026-12-30 · *Fix*
**Behebt `UXGPRO` `GbE` / `10 GbE` Speed-Mismatch (`Port 1 & 3 = 1 GbE`, `Port 2 & 4 = 10 GbE SFP+`)**
- Begrenzt die RJ45-Ports (`Port 1` & `Port 3`) auf max. `1000 Mbps` (`GbE`) und legt `WAN1` (`eth1`) sowie `WAN2` (`eth3`) sauber auf die beiden `10 GbE`-SFP+-Ports (`Port 2` & `Port 4`).

## 1.39.5 (Build 57) — 2026-12-30 · *Fix*
**`UXGPRO` Port-Layout (`1..4 = eth0..eth3`) & `WAN`/`WAN2` in `network_table`**
- Behebt den doppelten `2 SFP`-Port im UniFi-11.2-Diagramm (`eth0=1, eth1=2 SFP+, eth2=3 WAN1, eth3=4 WAN2 SFP+`).
- Ergänzt `WAN` und `WAN2` (`purpose=wan`, `networkgroup=WAN/WAN2`) mit Live-Durchsatz (`rx_bytes-r`/`tx_bytes-r`) direkt in `payload.network_table`.

## 1.39.4 (Build 56) — 2026-12-30 · *Fix*
**Korrekte `UXG Pro` Hardware-Port-Belegung (`Port 1=eth0 WAN1`, `Port 2=eth2 WAN2`, `Port 3=eth1 LAN1`, `Port 4=eth3 LAN2`)**
- Richtet `wan1`, `wan2`, `port_table`, `if_table`, `ethernet_table` und `ethernet_overrides` exakt auf das echte Ubiquiti UXG Pro Hardware-Layout aus.

## 1.39.3 (Build 55) — 2026-12-30 · *Fix*
**`UXGPRO` `if_table` & `ethernet_table` Alignment (`eth0`..`eth3`) für Live-WAN-Aktivität in UniFi 11.2**
- Richtet `if_table` und `ethernet_table` beim `UXGPRO` exakt auf `eth0..eth3` aus (passend zu `wan1.ifname=eth2`, `wan2.ifname=eth3` und `port_table`), damit UniFi Network 11.2 Downstream-/Upstream-Aktivität, Uptime & Latenz direkt zuordnen kann.

## 1.39.2 (Build 54) — 2026-12-30 · *Fix*
**UniFi 11.2 WAN- & `UXGPRO`-Import-Fix (`WanLoadBalanceTypeMissing` & `WanEthernetOverrideRequired`)**
- **WAN1 / WAN2 Import:** Ergänzt `wan_load_balance_type` (`failover-only` / `weighted`), `wan_load_balance_weight` und `wan_failover_priority` für UniFi Network 11.2 `POST rest/networkconf`.
- **`UXGPRO` Rename:** Sendet `ethernet_overrides` (`eth0`..`eth3` → `LAN`/`LAN2`/`WAN`/`WAN2`) bei `PUT rest/device/{id}` mit.

## 1.39.1 (Build 53) — 2026-12-30 · *Fix*
**Detaillierte Import-Fehleranzeige, UniFi-11.2 Write-Fallback (`403` → Admin-Session) & WAN-Import-Payload**
- **Exakte Fehler pro Eintrag:** Der WebUI-Importer listet jetzt direkt jede einzelne UniFi-Fehlermeldung unter dem Ergebnisbanner auf.
- **UniFi 11.2 Write-Fallback:** Bei `HTTP 403` auf Schreib-Endpunkten mit `X-API-KEY` wechselt `UnifiControllerApiClient` automatisch auf lokale Admin-Session + `X-CSRF-Token` (sofern Benutzername & Passwort gepflegt sind).
- **Sauberer WAN- & VLAN-Import:** Ergänzt UniFi-11.2-WAN-Pflichtfelder (`wan_type_v6`, `wan_dns_preference`, `wan_provider_capabilities`) und überspringt untagged Default-LANs ohne VLAN-ID.

## 1.39.0 (Build 52) — 2026-12-30 · *Milestone*
**OPNsense × UniFi Live-Härtung: Dual-WAN Failover, Client-Deduplizierung, UniFi-API-Live-Test & Persistente Ziel-Firmware**
- **UniFi Management API Diagnose & 1-Klick-Test:** `controller_url` ergänzt fehlendes `https://` automatisch, zeigt bei Verbindungsfehlern exakt die versuchte URL + Port an und bietet im UniFi-Tab jetzt den Button **„UniFi Management API testen“** (`POST /api/test/unifi`).
- **Persistente Ziel-Firmware (`UXGPRO: 6.1.13.37539`):** Gelernte Ziel-Firmware-Versionen bleiben über Hot-Reloads hinweg erhalten.
- **Aktives Dual-WAN `dpinger`-Failover:** Schaltet `payload.uplink` bei WAN1-Ausfall / 100 % Packet-Loss automatisch auf WAN2 um und feuert `wan_failover` / `wan_recovered` Webhook-Alerts.
- **Automatische Client-Deduplizierung:** Gateway-ARP-Tabellen schließen MACs aus, die bereits aktiv an einem WLAN-AP hängen.

## 1.38.2 (Build 51) — 2026-12-30 · *Fix*
**Adoption-Hang-Fix (Auto-Learn aus UniFi-Upgrade-Command), HTTP-404 Re-Adoption & WAN-Deduplizierung**
- **Kein hängender blauer Adoption-/Update-Balken mehr:** Wenn UniFi bei der Adoption automatisch ein `upgrade`-Kommando sendet, liest Pontaro die exakte Zielversion sofort aus `cmd.params["version"]`/`url` und sendet direkt ein passendes Bestätigungs-Inform — Adoption schließt sofort grün ab (auch ohne Management-API!).
- **HTTP-404 Self-Healing:** `UnifiInformClient` setzt bei `HTTP 404` (UniFi OS 6 / Network 11.2) ebenso wie bei `HTTP 400` automatisch den `authkey` zurück.
- **Sauberer OPNsense-Import:** Bereits als `WAN` / `WAN2` erkannte `vmx0`/`vmx1`-Subnetze erscheinen nicht mehr doppelt als `vlan-only`.

## 1.38.1 (Build 50) — 2026-12-30 · *Fix*
**OPNsense Dual-WAN Matching (`vmx0`/`vmx1` → `wan`/`opt1`), `UXGPRO` Port-Table & WAN-Import nach UniFi `Settings → Internet`**
- **OPNsense Interface-Auflösung:** Kombiniert `getInterfaceConfig` mit `/api/interfaces/overview/export`, damit FreeBSD-Interfaces (`vmx0`/`vmx1`) zuverlässig `wan` (WAN1) und `opt1` (WAN2) zugeordnet werden.
- **`UXGPRO` WAN-Port-Mapping:** Sendet `wan1.ifname=eth2` (Port 3) und `wan2.ifname=eth3` (Port 4) inkl. 4-Port `port_table` für Live-Downstream/Upstream-Aktivität in UniFi Network 11.2.
- **WAN1/WAN2-Import in UniFi:** Der Config-Importer (*Gerät → UniFi*) extrahiert OPNsense WAN1 & WAN2 und legt sie direkt unter **Settings → Internet** (`rest/networkconf`, `purpose=wan`) im UniFi Controller an.

## 1.38.0 (Build 49) — 2026-12-30 · *Milestone*
**Dynamisches UniFi Firmware-Version-Alignment („Aktuell“ im UniFi Controller)**
- **Kein falsches „Update Available“-Badge mehr:** `align_unifi_firmware_version=true` (Standard, Env `UNIFI_ALIGN_FIRMWARE_VERSION`) meldet dem UniFi Controller automatisch die passende aktuelle UniFi-Zielversion je Modell (z. B. `1.13.8` für `UXGPRO`, `7.0.50` für Switches, `6.6.77` für U6-APs).
- **Live Auto-Learn aus dem UniFi Controller (`stat/device`):** Liest `upgrade_to_firmware` automatisch alle 10 Minuten direkt vom Controller — passt sich damit selbstständig an zukünftige UniFi-Controller-Updates an.
- **Echte Hersteller-Version bleibt erhalten:** In der Pontaro WebUI, `/status` und `/metrics` bleibt weiterhin die echte Version (z. B. OPNsense `26.7.11`) sichtbar; bei einem echten Hersteller-Update (`allow_unifi_updates=true`) wird der UniFi-Update-Button weiterhin gezielt aktiviert.

## 1.37.2 (Build 48) — 2026-12-30 · *Fix*
**Auto-HTTPS URL-Normalisierung & OPNsense 26.x Live-Kompatibilität**
- **Auto-`https://` für alle Geräte-URLs:** Wird in der WebUI oder Config nur eine IP wie `10.11.0.1` ohne Schema eingetragen, ergänzt Pontaro automatisch `https://`.
- **Klare OPNsense-Fehlerdiagnose:** Verbindungs- und Authentifizierungsfehler (`HTTP 401`/`403`/Timeout) werden im Verbindungstest direkt angezeigt statt der irreführenden Meldung *„no interfaces with MAC addresses“*.
- **OPNsense 25.x/26.x Fallback:** Unterstützt zusätzlich `/api/interfaces/overview/export` sowie `macaddr_hw`, falls `getInterfaceConfig` leer zurückkommt.

## 1.37.1 (Build 47) — 2026-12-30 · *Fix*
**Konfigurierbare IP-Allowlist (CIDRs + alternative IP-Bereiche), Reverse-Proxy-Trust & UniFi 11.2 Integrations-Pfad**
- **Konfigurierbare IP-Allowlist (`API_ALLOWED_CIDRS` / `api.allowed_cidrs`):** Unterstützt beliebige IPv4/IPv6-Subnetze (z. B. Management-VLAN `10.11.0.0/24` + alternative Netze/VPNs wie `192.168.178.0/24`, `10.8.0.0/24`); leer = offen für alle. `/health` und Loopback bleiben immer erreichbar.
- **Reverse-Proxy-Support (`API_TRUST_PROXY_HEADERS=true`):** Wertet `X-Forwarded-For` / `X-Real-IP` hinter Nginx Proxy Manager sauber aus.
- **WebUI-Sektion „Zugriff & Sicherheit“:** IP-Bereiche, Proxy-Trust und Basic Auth direkt live in der WebUI pflegbar.
- **UniFi 11.2 Guide-Update:** Korrigierter Pfad für den API Key (*Einstellungen → System → Integrations*) sowie Hinweis auf benutzerdefinierte Web-Ports (`:11443`).

## 1.37.0 (Build 46) — 2026-12-30 · *Milestone*
**Production Guardrails: Provisioning Safe-Mode, Poll Grace-Period, Staged Rollout & Rotierende Auto-Backups**
- **1. Provisioning Safe-Mode (`UNIFI_ALLOW_PROVISIONING=false`):** UniFi `system_cfg` Port-/PoE-/VLAN-/Radio-Overrides werden standardmäßig sicher blockiert und geloggt, bis der Schalter im UniFi-Tab explizit aktiviert wird (Adoption selbst läuft weiterhin 100 % normal durch).
- **2. Anti-Flapping Poll Grace-Period (`UNIFI_POLL_GRACE_FAILURES=2`):** Kurzzeitige API-Aussetzer von Zielgeräten werden für bis zu 2 Polls mit genullten Delta-Raten gepuffert, bevor UniFi das Gerät als offline sieht und ein `adapter_offline`-Webhook-Alert ausgelöst wird.
- **3. Staged Rollout & Rotierende Auto-Backups (`UNIFI_STAGED_ROLLOUT`, `AUTO_BACKUP_KEEP=7`):** Automatische JSON-Snapshots von Config + allen UniFi `mgmt.authkey`s unter `/data/backups/` (bei Start, Reload und täglich) inkl. `GET /api/backups` & `POST /api/backups/now`, sowie optionales schrittweises Freischalten neuer Geräte.

## 1.36.1 (Build 45) — 2026-12-30 · *Fix*
**Automatisierter Multi-Arch Docker-Container-Autobuild (GHCR) & OPNsense `mimugmail`-Repo-Hinweis**
- **GitHub Actions Autobuild (`.github/workflows/docker-publish.yml`):** Führt bei jedem Commit auf `main` und jedem `v*`-Tag automatisch `pytest` aus, startet den gebauten Container für einen Live-Smoke-Test (`/health` & `/i18n.js`) und pusht Multi-Arch-Images (`linux/amd64`, `linux/arm64`) direkt nach `ghcr.io/itmkoeln/pontaro:latest` + Versions-Tags.
- **Direkt-Pull in Portainer:** `portainer-stack.yml`, `portainer-stack-npm.yml`, `docker-compose.yml` und alle 5 READMEs nutzen jetzt direkt `ghcr.io/itmkoeln/pontaro:latest`.
- **OPNsense Speedtest-Hinweis:** Der OPNsense Setup- und Komponenten-Assistent dokumentiert nun direkt die 2 Befehle zum Einbinden des `mimugmail` Community-Repos für `os-speedtest-community`.

## 1.36.0 (Build 44) — 2026-12-30 · *Milestone*
**Mehrsprachige WebUI & Dokumentation in 5 Sprachen (DE, EN, ES, FR, IT)**
- **WebUI i18n-Engine (`/i18n.js`):** Neuer Live-Sprachumschalter (`DE | EN | ES | FR | IT`) in der Topbar mit automatischer Browser-Spracherkennung, verlustfreiem Live-Wechsel ohne Reload und `localStorage`-Persistenz.
- **5-sprachige README-Dokumentation:** Aktualisierte `README.md` (Deutsch) sowie vollständige Übersetzungen in `README.en.md` (Englisch), `README.es.md` (Spanisch), `README.fr.md` (Französisch) und `README.it.md` (Italienisch) inkl. Sprach-Navigationsleiste.
- **Packaging:** `web/*.js` in `pyproject.toml` aufgenommen.

## 1.35.1 (Build 43) — 2026-12-30 · *Fix*
**Production-Stability-Patch & Nginx Proxy Manager Portainer-Stack**
- **API-Error-Handling gehärtet:** Alle 11 Aktions-Endpunkte (`locate`, `speedtest`, `rf-scan`, `ports/toggle`, `ports/power-cycle`, `reboot`, `clients/kick|block|rate-limit`, `omada/ports/validate`, `mikrotik/ports/apply`) liefern bei ungültigen Eingaben oder temporären Gerätefehlern sauberes JSON `400`/`502` statt unbehandelter `500`-Tracebacks.
- **24/7 Memory-Stabilität:** Automatisches TTL-Pruning für `_client_counters`, `_port_counters` (1 h) und `_alert_last_sent` (24 h) im `BridgeDaemon` verhindert unbegrenztes Speicherwachstum (z. B. durch WiFi-MAC-Randomisierung).
- **Webhook-Secret-Maskierung:** `alerts.webhook_url` wird in `GET /api/config` ab sofort als `__REDACTED__` maskiert und bei `PUT /api/config` verlustfrei wiederhergestellt.
- **TLS-fähiger Docker-Healthcheck:** `Dockerfile` und `portainer-stack.yml` prüfen automatisch `https://`, sobald natives TLS (`API_TLS_CERTFILE` + `API_TLS_KEYFILE`) aktiviert ist.
- **Nginx Proxy Manager Stack:** Neuer gehärteter Stack `portainer-stack-npm.yml` ohne offenen Host-Port `8090`, mit isoliertem `pontaro_internal`-DB-Netz, externem `npm_proxy`-Netz, `no-new-privileges:true` und JSON-Log-Rotation.

## 1.35.0 (Build 42) — 2026-12-30 · *Milestone*
**Eingebettete Komponenten-Assistenten direkt in jedem Hersteller-Tab**
- Jeder Konfigurations-Tab (**UniFi Controller**, **OPNsense**, **pfSense**, **TP-Link Omada**, **MikroTik RouterOS** und **AVM FRITZ!Box**) besitzt ab sofort seinen eigenen aufklappbaren **Komponenten-Assistenten** mit exakter Schritt-für-Schritt-Anleitung und 1-Klick-CLI-Kopierbefehlen — jederzeit nutzbar, auch beim späteren Nachrüsten einzelner Geräte.

## 1.34.0 (Build 41) — 2026-12-30 · *Milestone*
**Interaktiver Guided Setup Assistent (7 Schritte mit Live-Checklisten & Kopierbefehlen)**
- Neuer 7-Schritte **Guided Setup Assistent** in der WebUI (UniFi Controller, OPNsense, pfSense, TP-Link Omada, MikroTik RouterOS, AVM FRITZ!Box, Abschluss & Adoption).
- Zeigt für jedes System Schritt für Schritt, **was wo eingestellt werden muss**, inkl. 1-Klick-Kopierbefehlen (RouterOS CLI / pfSense REST API v2), Live-Verbindungstests pro Schritt und direktem Speichern + Hot-Reload.

## 1.33.0 (Build 40) — 2026-12-30 · *Milestone*
**UniFi Network 11.2 WebUI Redesign (44 px Topbar, 54 px SVG-Icon-Rail, Activity-Chart & Signal-Density-Skala)**
- Komplette Umstellung auf das flache **UniFi Network 11.2 Dark-Design** (`#0c0d10` / `#131418` / `#141519`) mit 44 px Topbar, 54 px SVG-Icon-Rail links und kompakten Tabellenzeilen mit grünen Status-Dots.
- Vollbreiter **Activity-SVG-Graph** (Avg. Download in Blau `#3898ff`, Avg. Upload in Lila `#a87ffb`) sowie die **WiFi Signal Density Skala (`-90` bis `-30 dBm`)** direkt auf dem Dashboard.

## 1.32.0 (Build 39) — 2026-12-30 · *Milestone*
**Vollständige pfSense CE / Plus Unterstützung (REST API v2) mit 100 % OPNsense-Parität**
- **Neuer `PfsenseAdapter`** (`unifi_bridge/adapters/pfsense.py`) für `pfSense-pkg-RESTAPI` v2 (`X-API-Key` & Basic Auth): Dual-WAN (`wan`/`opt1`), 10G VMXNET3, IPv6, dpinger Latenz/Loss, ARP/DHCP, WireGuard/IPsec/OpenVPN VPN-Tunnel, Port-Forwards/NAT, System-Temperatur, Reboot, Firewall-Alias Block/Unblock, Traffic-Shaper-Limiter und natives pfSense-Update.
- **Volle Integration:** Daemon, Config-Import (`VLANs` + `Static DHCP`), Bidirektionaler Exporter (`VLANs` + `NAT`), Secret-Maskierung, eigener **pfSense-Tab** in der WebUI und `PFSENSE_*`-Variablen im `portainer-stack.yml`.

## 1.31.1 (Build 38) — 2026-12-30 · *Fix*
**MIT Open-Source-Release-Vorbereitung (`LICENSE`, Metadaten, Markenrechts-Disclaimer & IPv6-Anonymisierung)**
- Offizielle `LICENSE`-Datei (MIT, `Copyright (c) 2026-2027 Thomas Müller (itm)`) und `pyproject.toml`-Metadaten ergänzt.
- Markenrechts-Disclaimer & Lizenzhinweis in `README.md` aufgenommen.
- Test-IPv6-Präfix in `tests/test_full_backend_live.py` auf RFC-3849 `2001:db8::2/64` anonymisiert.

## 1.31.0 (Build 37) — 2026-12-30 · *Milestone*
**UniFi Bandwidth-Profile-Sync & 5 neue WebUI-Prozesse (Clients-Tab, Live-Topologie-SVG, Drawer-Reboot/Port-Toggle, NAT-Export & WAN-Sparkline)**
- **UniFi Bandwidth-Profile-Sync:** Liest `rest/usergroup` & `rest/user` direkt aus dem UniFi Controller (`POST /api/sync/bandwidth-profiles`) und setzt Client-Bandbreitenlimits live auf MikroTik, Omada & OPNsense durch.
- **Neuer Clients-Tab:** Live-Liste aller WLAN- & Kabel-Clients (`GET /api/clients`) mit 1-Klick **Kick**, **Block/Unblock** und **Limit (Down/Up Mbps)**.
- **Neuer Live-Topologie-Tab:** Interaktive **SVG-Topologie-Grafik** (`GET /api/topology`) mit Link-Speed-Badges und Klick-zu-Detail-Drawer.
- **Drawer, NAT & Dashboard:** Reboot-Button & Port-Enable/Disable-Toggle im Detail-Drawer, NAT/Port-Forwarding-Editor im Export-Tab, Live-WAN-Sparkline-SVG, Auto-Refresh-Pause und Sidebar-Security-Indikator (`Auth` / `HTTPS`).

## 1.30.0 (Build 36) — 2026-12-30 · *Milestone*
**Vollausbau 1+2+3: Geräte-Drawer, Update/PoE-Buttons, MikroTik Port-Push, AP-Radio-Push, RF-Scan, NAT-Export, Prometheus, Alerts, Backup/Restore & HTTPS**
- **WebUI-Komplettierung:** Firmware-Update-Buttons pro Gerät, UniFi-v9 Slide-Over Detail-Drawer (Live-Ports + PoE Power-Cycle, SFP-DDM, VPN, Port-Forwards, RF-Scan), MikroTik Port-Push (`/api/mikrotik/ports/apply`) im Port-Designer sowie Backup/Restore & Webhook-Alerting im UI.
- **Backend & Protokoll:** AP-Kanal & TX-Power-Push aus UniFi `system_cfg` auf Omada & MikroTik, On-Demand RF-Scan (`/api/devices/{mac}/rf-scan`), NAT/Port-Forwarding-Export auf OPNsense & FRITZ!Box.
- **Ops & Monitoring:** Prometheus `/metrics`-Endpunkt für Grafana, JSON Backup/Restore (`/api/backup`, `/api/restore`), natives HTTPS/TLS (`API_TLS_CERTFILE`/`API_TLS_KEYFILE`), Webhook-Alerting (`ALERT_WEBHOOK_URL`) und aktualisierter `portainer-stack.yml`.

## 1.29.0 (Build 35) — 2026-12-30 · *Milestone*
**Switch/AP/Modem Feinschliff (STP, LAG, 320 MHz, `scan_table`, IPv6, NAT, 5G) & UniFi Network Controller v9 WebUI**
- **Switch & AP:** STP/RSTP-Status (`stp_state`, `stp_pathcost`), LAG/LACP-Gruppen (`agg_port_idx`), Port-Isolation, AP-Kanalbreite (`ht`: 20/40/80/160/320 MHz) und Nachbar-AP-Umgebungsscan (`scan_table`).
- **Modem & Gateway:** IPv6-WAN/LAN-Adressen (OPNsense & MikroTik), Port-Forwarding/NAT-Regeln (OPNsense D-NAT & FRITZ!Box TR-064) sowie 5G/LTE-Zellwerte (RSRP, RSRQ, SINR, Band, Netzbetreiber via `WANMobileConnection:1`).
- **UniFi Network Controller v9 WebUI:** Überarbeitetes Obsidian + UniFi-Blue (`#006fff`) Design mit Live-Hero-Strip (WAN, Speedtest-Button, VPN-Tunnel, Modem/5G-Leitung), Locate-LED-Buttons pro Gerät und bidirektionalem Config-Sync (`Import` ↔ `Export`) direkt in der Oberfläche.

## 1.28.0 (Build 34) — 2026-12-30 · *Milestone*
**100 % Live-Backend-Komplettierung: VPN-Tunnel, Speedtest, OPNsense Temp/Shaper, MikroTik RF/VLAN & Bidirektionaler Exporter**
- **OPNsense:** Live-Temperatursensoren (`/api/diagnostics/system/systemTemperature`), WireGuard/IPsec/OpenVPN Tunnel-Status & Durchsatz (`vpn_table` + `network_table`), Speedtest-Historie & Live-Trigger (`speedtest-status` / `cmd: speedtest`) sowie Traffic-Shaper Client-Bandbreitenlimits.
- **MikroTik & Omada:** Port-Broadcast/Multicast-Zähler, MikroTik WiFi RF-Monitor (`noise-floor`, `tx-ccq`, `channel-utilization`), MikroTik WireGuard/IPsec VPN-Tunnel sowie echter VLAN-Wechsel (`set_port_vlan`) direkt aus UniFi `system_cfg`.
- **FRITZ!Box:** Vollständige Leitungs-Telemetrie (`LineTelemetry`: Sync-Rate, SNR-Margin, Dämpfung, CRC-/FEC-Fehler, Modulation über TR-064 `WANDSLInterfaceConfig:1`).
- **Bidirektionaler Config-Sync (`exporter.py`):** Neue Endpunkte `POST /api/export/preview` und `POST /api/export/apply` zum Ausrollen von UniFi-VLANs & -WLANs auf OPNsense, MikroTik RouterOS und TP-Link Omada.

## 1.27.0 (Build 33) — 2026-12-30 · *Milestone*
**Paket A+B+C: Port-/AP-Graphen, Hardware-Health, PoE Power-Cycle, Locate, FRITZ!Box Block & Rate-Limits**
- **Paket A (Graphen & Health):** Switch-Port Live-Traffic-Raten (`rx_bytes-r`/`tx_bytes-r`/`rx_packets-r`), Omada AP-Airtime & WiFi-Experience (`cu_total`, `cu_self_rx/tx`, `tx_retries`, `satisfaction`), MikroTik Lüfter/Watt/Temp-Sensoren (`fan_level`, `temps`, `total_used_power`) und FRITZ!Box DSL-CRC-Fehler.
- **Paket B (Alltags-Buttons aus UniFi):** Echter PoE Power-Cycle (`power-cycle` auf Omada & MikroTik), Locate/LED-Blinken (`set-locate`/`unset-locate` auf Omada & MikroTik) sowie FRITZ!Box Client-Block/Unblock per TR-064 `X_AVM-DE_HostFilter:1#DisallowWANAccessByIP`.
- **Paket C (Bidirektionale Steuerung):** Port Enable/Disable & PoE-Overrides direkt aus UniFi `system_cfg` (`setparam`) / Befehlen sowie Client-Bandbreitenlimits (MikroTik `/rest/queue/simple` & Omada Client Rate-Limits).

## 1.26.0 (Build 32) — 2026-12-30 · *Milestone*
**Live-Client-Traffic-Graphen (`rx_bytes-r` / `tx_bytes-r`) für WLAN- & Kabel-Clients**
- **Echte Live-Durchsatzraten für WLAN-Clients:** `BridgeDaemon` berechnet aus aufeinanderfolgenden echten Byte-Zählern die realen Raten `rx_bytes-r`, `tx_bytes-r` und `bytes-r` und pusht sie in `vap_table[].sta_table[]` (für UniFi v8/v9 Client-Activity & Echtzeit-Graphen).
- **MikroTik & Omada WiFi-Telemetrie erweitert:** MikroTik liest zusätzlich `packets` (`rx_packets`/`tx_packets`) und `tx-rate`/`rx-rate` aus der Registration-Table; Omada liest `packetsDown`/`packetsUp`.
- **Kabelgebundene Client-Traffic-Zähler:** Omada Wired Clients liefern `trafficDown`/`trafficUp` und MikroTik Single-Host-Access-Ports (ohne Uplink-Ports) liefern die realen Port-Counter inkl. Live-Raten im `port_table[].mac_table`.

## 1.25.0 (Build 31) — 2026-12-30 · *Milestone*
**Echtes LLDP-, FDB- & Uplink-Topologie-Mapping für die UniFi Topologie-Grafik**
- **Cross-Vendor Topologie-Korrelator** (`unifi_bridge/topology.py`): Verbindet echte MikroTik-Nachbarn (`/rest/ip/neighbor`), Omada-Uplink-Metadaten (`uplinkMac` / `uplinkPort`) und Switch-FDBs (`mac_table`) per BFS ab dem Gateway zu einer sauberen Hierarchie (`Gateway → Core-Switch → Access-Switch → AP`), inkl. Kanonisierung von Interface-MACs (z. B. OPNsense `vmx2` → Inform-MAC).
- **UniFi Inform `lldp_table` & Switch/AP `uplink`:** Übermittelt `lldp_table` und `uplink` (`uplink_mac`, `uplink_remote_port`, `port_idx`, `speed`) im Inform-Payload für eine vollständig nutzbare UniFi Topologie-Grafik.
- **OmadaAdapter Parität:** Natives `check_update()` und `set_port_poe()` ergänzt.

## 1.24.0 (Build 30) — 2026-12-29 · *Milestone*
**Vollständiger AVM FRITZ!Box Katalog (25 Modelle: Glasfaser, DSL, Kabel, Mobilfunk & Netzwerk)**
- **25 AVM FRITZ!Box Hardware-Profile** über alle 5 Anschlussarten:
  - **Glasfaser:** `5690 XGS` (10G XGS-PON), `5690 Pro`, `5690`, `5590 Fiber`, `5530 Fiber`
  - **DSL:** `7690`, `7682`, `7590 AX`, `7590`, `7530 AX`, `7530`, `7510`
  - **Kabel:** `6690 Cable`, `6670 Cable`, `6660 Cable`, `6591 Cable`
  - **Mobilfunk:** `6860 5G`, `6850 5G`, `6850 LTE`, `6890 LTE`, `6820 LTE`
  - **Netzwerk:** `4690` (10G WAN/LAN), `4060`, `4050`, `4040`
- Longest-Match-Erkennung (`5690 Pro`/`XGS` vor `5690`, `7590 AX` vor `7590`), Endpunkt `GET /api/fritzbox/profiles` und gruppiertes `<optgroup>`-Dropdown in der WebUI.

## 1.23.0 (Build 29) — 2026-12-29 · *Milestone*
**Vollständige Omada AP- (24 Modelle) & MikroTik Wireless/LTE/5G-Palette (19 Modelle)**
- **24 TP-Link Omada Ceiling-Mount & Wall-Plate APs** (`EAP783`/`773`/`772`/`723`/`725-Wall`, `EAP690E HD`/`683`/`673`/`670`/`660 HD`/`655-Wall`/`653`/`650`/`650-Wall`/`620 HD`/`615-Wall`/`613`/`610`, `EAP265 HD`/`245`/`235-Wall`/`225`/`225-Wall`) inkl. dynamischer 1-Klick-AP-Presets im Port-Designer.
- **19 MikroTik RouterOS Wireless-, Indoor-AP- & LTE/5G-Modelle** (`cAP ax`/`XL ac`/`ac`, `wAP ax`/`ac`, `hAP ax³`/`ax²`/`ax lite`/`ac³`/`ac²`, `Audience`, `Chateau PRO ax`/`5G ax`/`LTE18 ax`/`LTE12`, `ATL 5G R16`, `LHG LTE18`, `SXT LTE6`, `LtAP LTE6`).

## 1.22.0 (Build 28) — 2026-12-29 · *Milestone*
**Vollständige MikroTik RouterOS Switch- & Ethernet-Router-Palette (34 Modelle, ohne SwOS `CSS*`)**
- Neues Modul `mikrotik_profiles.py` mit **20 RouterOS-Switches** (`CRS304`–`CRS354`, `CRS418`, `CRS504`–`CRS520`, `netPower 16P`) und **14 RouterOS-Ethernet-Routern** (`CCR2004`/`2116`/`2216`, `RB5009`/`4011`/`3011`, `L009`, `hEX`/`S`/`PoE`, `PowerBox Pro`).
- Automatische RouterBOARD-Erkennung & UniFi-Modell-/Rollen-Mapping (`Gateway` vs. `Switch`) inkl. 25G/40G/100G-Ports und Einbindung im Port-Designer.

## 1.21.0 (Build 27) — 2026-12-29 · *Milestone*
**Vollständige TP-Link Omada Switch-Palette (40 Modelle: SX, SG6, SG3, SG2, ES2)**
- Kompletter Katalog aller aktuellen Omada-Switch-Serien (`SX6632YF`, `SX3032F`/`16F`/`08F`, `SX3206HPP`, `SG6654X`/`XHP`, `SG6428X`/`XHP`, `SG3452*`, `SG3428XPP-M2`/`XMP`/`MP`/`XF`/`X`, `SG3218XP-M2`, `SG3210XHP-M2`/`X-M2`, `SG2428P`, `SG2218*`, `SG2210XMP-M2`/`MP`/`P`, `SG2016P`, `SG2008*`, `SG2005P-PD`, `ES228GMP`, `ES220GMP`, `ES210GMP`, `ES208G`, `ES206XPP-M2`, `ES205GP`/`G`) mit exakten Port-, 2.5G/10G/25G- & PoE/PoE++-Specs.
- Longest-Match-Erkennung für verschachtelte Modellnamen (`SG3428XPP-M2` vs. `SG3428X` vs. `SG3428`).
- Dynamisch nach Serien gruppiertes `<optgroup>`-Dropdown im Switch Port-Designer der Pontaro WebUI.

## 1.20.0 (Build 26) — 2026-12-29 · *Milestone*
**Production Hardening & Audit-Fixes**
- **WebUI-/API-Authentifizierung:** HTTP Basic Auth Middleware (`PONTARO_ADMIN_USER` / `PONTARO_ADMIN_PASS`, Constant-Time `hmac.compare_digest`) + Security-Header (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`).
- **Secret-Maskierung:** `GET /api/config` entfernt `database_url` und maskiert alle Passwörter/Secrets (`__REDACTED__`); `PUT /api/config` behält unveränderte Secrets sowie `database_url` automatisch bei.
- **Audit-Bugfixes:** PostgreSQL-Sync bei `adopt-reset`, HTTP `503` in `/health` bei DB-Ausfall, XML-Escaping in FRITZ!Box TR-064 SOAP, MikroTik-Guard in `POST /api/omada/ports/apply`, Stale-Snapshot-Bereinigung im Daemon und `ENTRYPOINT ["pontaro"]` im `Dockerfile`.

## 1.19.0 (Build 25) — 2026-12-29 · *Milestone*
**MikroTik CRS305-1G-4S+ (`CRS305-1G-4S+IN`) Hardware-Profil ergänzt**
- Automatische RouterBOARD-Erkennung in `mikrotik.py` für **CRS305-1G-4S+ / CRS305-1G-4S+IN** (1× GbE + 4× 10G SFP+ = 5 Ports → UniFi **`USW-Aggregation`**).
- **CRS305-1G-4S+** (`ether1` + `sfp-sfpplus1`–`4`) im visuellen **Switch Port-Designer** ergänzt.

## 1.18.0 (Build 24) — 2026-12-29 · *Milestone*
**MikroTik CRS312-4C+8XG-RM Hardware-Profil & Combo-SFP+-Support ergänzt**
- Automatische RouterBOARD-Erkennung in `mikrotik.py` für **CRS312-4C+8XG-RM** (8× 10G RJ45 + 4× 10G Combo + 1× 1G Mgmt = 13 Ports → UniFi **`US16XG`**).
- SFP+-EEPROM-Hersteller- & DDM-Auslesung in `mikrotik.py` auch für `combo1`–`combo4`-Ports aktiviert; Switch im visuellen **Port-Designer** auswählbar.

## 1.17.0 (Build 23) — 2026-12-29 · *Milestone*
**MikroTik CRS317-1G-16S+RM Hardware-Profil & Port-Designer ergänzt**
- Automatische RouterBOARD-Erkennung in `mikrotik.py` für **CRS317-1G-16S+RM** (1× GbE + 16× 10G SFP+ = 17 Ports → UniFi **`USW-Pro-Aggregation`**).
- **CRS317-1G-16S+RM** (`ether1` + `sfp-sfpplus1`–`16`) im visuellen **Switch Port-Designer** ergänzt.

## 1.16.0 (Build 22) — 2026-12-29 · *Milestone*
**MikroTik CRS326-24G-2S+RM Hardware-Profil & Port-Designer ergänzt**
- Automatische RouterBOARD-Erkennung in `mikrotik.py` für **CRS326-24G-2S+RM** (24× GbE Non-PoE + 2× 10G SFP+ → exaktes 26-Port-UniFi-Modell **`USW-Pro-24`**).
- **CRS326-24G-2S+RM** (`ether1`–`ether24` + `sfp-sfpplus1`/`sfp-sfpplus2`) im visuellen **Switch Port-Designer** ergänzt.

## 1.15.0 (Build 21) — 2026-12-29 · *Milestone*
**TP-Link EAP773 (BE9300 Wi-Fi 7 · 10G · PoE++) Profil ergänzt**
- **EAP773** (10G Uplink, Tri-Band Wi-Fi 7, 24.3 W PoE++ 802.3bt → UniFi `U7-Pro-Max`) in `omada_profiles.py` und als 1-Klick-Preset im **TP-Link Port-Designer** ergänzt.
- Automatische Hinweise bei Betrieb eines 10G-/PoE++-APs an einem 1G-/PoE+-Switch-Port.

## 1.14.0 (Build 20) — 2026-12-29 · *Milestone*
**UniFi-Update-Trigger (Opt-In) für FRITZ!Box, OPNsense, Omada & MikroTik**
- **AVM FRITZ!Box**: TR-064 `UserInterface:1` (`CheckUpdate`, `GetInfo` → `NewUpgradeAvailable`, `X_AVM-DE_DoUpdate`).
- **OPNsense, Omada & MikroTik**: Native Update-Prüfung & -Auslösung (`/api/core/firmware/update`, `/start-online-upgrade`, `/rest/system/package/update/install`).
- Sicherer Opt-In-Schalter `allow_unifi_updates` im UniFi-Tab: Fängt UniFi-`upgrade`-Befehle ab, ignoriert die Ubiquiti-`.bin`-URL und löst stattdessen das signierte Hersteller-Update aus (inkl. `POST /api/devices/{mac}/check-update` & `start-update` + Audit-Log).

## 1.13.0 (Build 19) — 2026-12-29 · *Milestone*
**AVM FRITZ!Box TR-064 Adapter (5690 Pro, 6850 5G v1, 6850 LTE v1)**
- Nativer asynchroner **TR-064 SOAP-Adapter** (`fritzbox.py`) mit HTTP Digest Auth über `httpx` (keine Zusatz-Dependencies).
- Exakte Hardware-Profile für **FRITZ!Box 5690 Pro** (2.5G + Tri-Band Wi-Fi 7 → `UXGPRO` / `U7-Pro`), **6850 5G v1** und **6850 LTE v1** (`UGW3` / `U6-Lite`).
- Liest DeviceInfo, WAN-Byte-Zähler + Delta-Raten, externe IP, WLAN-SSIDs/Clients (2.4/5/6 GHz), aktive Hosts und unterstützt TR-064 Reboot.
- Eigener **AVM FRITZ!Box**-Tab in der Pontaro WebUI inkl. Live-TR-064-Test (`POST /api/test/fritzbox`) und Portainer-Variablen (`FRITZBOX_1_*`).

## 1.12.1 (Build 18) — 2026-12-29 · *Fix*
**10 Gbit/s Link-Speed-Erkennung für OPNsense VMXNET3 (`vmx*`)**
- `OpnsenseAdapter` meldet VMware `vmx*` (VMXNET3) sowie `ix*`/`ixl*`/`mlx*`-Interfaces auch bei `media: "autoselect"` sauber mit **10.000 Mbit/s (10 Gbit/s)** an das `UXGPRO`-Modell.

## 1.12.0 (Build 17) — 2026-12-29 · *Milestone*
**OPNsense Dual-WAN (WAN1 + WAN2) & Unassigned-Interface-Filter**
- Neues `wan2_interface` (z. B. `opt1`) in `OpnsenseConfig`, WebUI und Portainer Stack; Standard-Gateway-Modell auf `UXGPRO` (nativ Dual-WAN-fähig) umgestellt.
- Separates dpinger-Monitoring & Durchsatz-Graphen für **WAN1** (`wan1`, `uptime_stats.WAN`) und **WAN2** (`wan2`, `uptime_stats.WAN2`).
- Nicht zugewiesene VM-Interfaces (z. B. `vmx3`–`vmx7` ohne IP/Zuweisung) werden sauber ausgefiltert.

## 1.11.0 (Build 16) — 2026-12-29 · *Milestone*
**TP-Link TL-SG3210 / SG3210 Hardware-Profil ergänzt**
- **TL-SG3210** (8× GbE Non-PoE + 2× SFP Ports 9–10, 0 W PoE-Budget → 10-Port-Layout `US8P150` mit `port_poe: false`) im Profil-Katalog und **TP-Link Port-Designer** ergänzt.
- PoE-Budget-Anzeige im Port-Designer sauber für Non-PoE-Switches angepasst.

## 1.10.1 (Build 15) — 2026-12-29 · *Fix*
**SG3428MP UniFi-Modell auf `USW-Pro-HD-24-POE` (28 Ports) korrigiert**
- Standard-UniFi-Modell für den **SG3428MP** von `US24P500` (26 Ports) auf **`USW-Pro-HD-24-POE`** (24× RJ45 PoE + 4× SFP = 28 Ports) umgestellt, damit alle 4 SFP-Ports (25–28) in aktuellen UniFi Controllern auch grafisch 1:1 abgebildet werden.

## 1.10.0 (Build 14) — 2026-12-29 · *Milestone*
**TP-Link SG3428MP / TL-SG3428MP Hardware-Profil ergänzt**
- **SG3428MP** (24× GbE PoE+ 802.3at, 384 W PoE-Budget + 4× SFP Ports 25–28 → UniFi `US24P500`) im Profil-Katalog und im visuellen **TP-Link Port-Designer** ergänzt.
- Präfix-tolerantes Matching für Modellnamen mit und ohne `TL-` (`SG3428MP` / `TL-SG3428MP`).

## 1.9.0 (Build 13) — 2026-12-29 · *Milestone*
**TP-Link Switch Port-Designer (TL-SG2210P, TL-SG2008P, EAP660 HD, EAP620 HD, EAP610)**
- Exakte Hardware-Profile (`omada_profiles.py`) mit automatischem UniFi-Modell-, Port- und PoE-Mapping für `TL-SG2210P`, `TL-SG2008P`, `EAP660 HD`, `EAP620 HD` und `EAP610`.
- Visueller **TP-Link Port-Designer** in der Pontaro WebUI mit klickbarer Switch-Frontblende, 1-Klick-AP-Presets, PoE-Budget-Prüfung (`POST /api/omada/ports/validate`) und direktem Push an den Omada Controller (`POST /api/omada/ports/apply`).

## 1.8.1 (Build 12) — 2026-12-29 · *Fix*
**QSFP+ (40G) & QSFP28 (100G) Port-Media-Erkennung für MikroTik**
- Korrekte Media-Zuordnung für High-Speed-Ports über 10 Gbit/s: `25G` → `SFP28`, `40G` → `QSFP+`, `100G` → `QSFP28`.

## 1.8.0 (Build 11) — 2026-12-29 · *Milestone*
**Switch Port-Mapping & SFP-Hersteller/DDM-Telemetrie für UniFi**
- `SfpInfo`-Modell und Port-VLAN-Mapping (`native_vlan`/PVID, `tagged_vlans`, `portconf_name`) in der UniFi `port_table` ergänzt.
- **MikroTik RouterOS**: Liest Bridge-Port-VLANs (`/rest/interface/bridge/port` & `vlan`) sowie echte SFP/SFP+/SFP28-EEPROM-Daten (`sfp_vendor`, `sfp_part`, `sfp_serial`, Temperatur, Spannung, Rx/Tx dBm) via `POST /rest/interface/ethernet/monitor`.
- **TP-Link Omada**: Übernimmt Port-Profile, PVID und gemeldete SFP-Hersteller-/DDM-Felder in `port_table` sowie `sfp_modules` in `/status`.

## 1.7.0 (Build 10) — 2026-12-29 · *Milestone*
**Rebranding auf Pontaro *(Esperanto: Brückenverbund)***
- Anwendungsname auf **Pontaro** in WebUI, REST-API, Docker-/Portainer-Stack, CLI (`pontaro`) und Dokumentation umgestellt.
- Container-, Volume- und Netzwerk-Namen im Stack konsistent auf `pontaro` / `pontaro-db` vereinheitlicht.

## 1.6.0 (Build 9) — 2026-12-29 · *Milestone*
**OPNsense Gateway Traffic- & Latenz-Graphen für UniFi**
- Echte Delta-Durchsatzraten (`rx_bytes-r`, `tx_bytes-r`, `rx_packets-r`, `tx_packets-r`) pro Interface in `OpnsenseAdapter` berechnet.
- OPNsense dpinger Gateway-Status (`/api/routes/gateway/status`) für echte WAN-Latenz (ms) und Packet Loss (%) angebunden.
- UniFi Gateway Inform-Payload um `uplink`-Objekt und `uptime_stats.WAN` für UniFi-Dashboard-Traffic- & Internet-Health-Graphen erweitert.

## 1.5.0 (Build 8) — 2026-12-29 · *Milestone*
**Versionskette (Version.Milestone.Fix / Build) & Retrospektives Changelog**
- Durchgängige Versionskette `Version.Milestone.Fix (Build N)` mit fortlaufender Build-Nummer eingeführt (`unifi_bridge/version.py`).
- Retrospektives `CHANGELOG.md` sowie Endpunkte `GET /api/version` und `GET /api/changelog` ergänzt.
- Live-Versionsanzeige in der Sidebar und **Changelog**-Tab direkt in der WebUI integriert.

## 1.4.0 (Build 7) — 2026-12-29 · *Milestone*
**Live-Konfigurations-Import in den UniFi Controller**
- UniFi Controller Management API Client (`controller_api.py`) mit Auto-Erkennung für UniFi OS & Classic Self-Hosted Controller (API-Key & Admin-Login).
- Konfigurations-Extraktion & Live-Diff für OPNsense, TP-Link Omada und MikroTik RouterOS (VLANs/Netze, WLANs/SSIDs, statische DHCP-Clients, Gerätenamen).
- Zweistufiger Import-Workflow (`POST /api/import/preview` → `POST /api/import/apply`) inkl. WebUI-Tab **Config-Import → UniFi** und PostgreSQL-Audit-Log.

## 1.3.1 (Build 6) — 2026-12-29 · *Fix*
**SQLAlchemy Asyncio Dependency Fix**
- `SQLAlchemy[asyncio]` (inkl. `greenlet`) explizit als Abhängigkeit in `pyproject.toml` hinterlegt.

## 1.3.0 (Build 5) — 2026-12-29 · *Milestone*
**PostgreSQL-16-Datenbankkomponente & Audit-Log**
- `postgres:16-alpine` mit Healthcheck und persistentem Volume (`unifi_bridge_pgdata`) an `portainer-stack.yml` & `docker-compose.yml` gekoppelt.
- Asynchrone SQLAlchemy-2.0-Schicht (`asyncpg` / `aiosqlite`) mit 4 Tabellen: `bridge_config`, `device_states`, `device_snapshots`, `audit_events`.
- DB-Status-Anzeige in der Sidebar und neuer WebUI-Tab **Datenbank & Events** (`GET /api/events`).

## 1.2.0 (Build 4) — 2026-12-29 · *Milestone*
**Moderne WebUI, Hot-Reload & Geräte-Toggles**
- Offline-fähige Dark-Mode WebUI unter `GET /` (Port `8090`) mit Geräte-Dashboard und Hersteller-Konfigurations-Tabs.
- Persistente Laufzeitkonfiguration (`/data/config.json`) inkl. Hot-Reload ohne Container-Neustart (`PUT /api/config`).
- Live-Schalter pro Gerät (`disabled_macs` / `POST /api/devices/{mac}/toggle`) sowie echte Verbindungstests (`POST /api/test/{vendor}`).

## 1.1.0 (Build 3) — 2026-12-29 · *Milestone*
**Portainer Stack & Zero-File Environment-Konfiguration**
- `portainer-stack.yml` für direktes Deployment im Portainer Web-Editor erstellt.
- Vollständige Environment-Variable-Konfiguration (`load_config_from_env`) ohne zwingende `config.yaml` auf dem Host.

## 1.0.1 (Build 2) — 2026-12-29 · *Fix*
**OPNsense Interface-Status & Pytest-Asyncio Fix**
- Chained-Comparison-`SyntaxWarning` bei der Interface-Status-Auswertung in `OpnsenseAdapter` behoben.
- `asyncio_default_fixture_loop_scope = "function"` in `pyproject.toml` konfiguriert.

## 1.0.0 (Build 1) — 2026-12-29 · *Release*
**Initialer UniFi-Inform-Proxy & Multi-Vendor-Adapter**
- Echtes binäres `TNBU` UniFi-Inform-Protokoll (AES-128-GCM, AES-128-CBC, Zlib, Adoption-Handshake & persistenter `authkey`-State).
- Echte Adapter für OPNsense (REST API), TP-Link Omada SDN (OpenAPI v1 OAuth2 + Web-API v2) und MikroTik RouterOS v7+ (`/rest/...`).
- Asynchroner Bridge-Daemon, Status/Health-API (Port `8090`) und Docker-Basis-Setup (`Dockerfile`, `docker-compose.yml`).
