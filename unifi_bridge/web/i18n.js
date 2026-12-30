/* Pontaro WebUI i18n Engine — Deutsch (de), English (en), Español (es), Français (fr), Italiano (it) */
(function () {
  "use strict";

  const SUPPORTED_LANGS = ["de", "en", "es", "fr", "it"];
  const STORAGE_KEY = "pontaro_lang";

  // Canonical German UI strings -> { en, es, fr, it }
  const DICT = {
    // Topbar & Navigation Tooltips
    "UniFi · Multi-Vendor Bridge": {
      en: "UniFi · Multi-Vendor Bridge",
      es: "UniFi · Puente Multi-Fabricante",
      fr: "UniFi · Pont Multi-Constructeurs",
      it: "UniFi · Bridge Multi-Vendor",
    },
    "Dashboard & UniFi Geräte": {
      en: "Dashboard & UniFi Devices",
      es: "Panel y Dispositivos UniFi",
      fr: "Tableau de bord & Équipements UniFi",
      it: "Dashboard e Dispositivi UniFi",
    },
    "Guided Setup Assistent — Schritt-für-Schritt Einrichtung": {
      en: "Guided Setup Assistant — Step-by-Step Setup",
      es: "Asistente de Configuración Guiado — Paso a Paso",
      fr: "Assistant de Configuration Guidé — Étape par étape",
      it: "Assistente di Configurazione Guidata — Passo dopo passo",
    },
    "Live-Topologie": {
      en: "Live Topology",
      es: "Topología en Vivo",
      fr: "Topologie en Direct",
      it: "Topologia Live",
    },
    "Aktive Clients (WLAN & LAN)": {
      en: "Active Clients (WiFi & LAN)",
      es: "Clientes Activos (WiFi y LAN)",
      fr: "Clients Actifs (WiFi & LAN)",
      it: "Client Attivi (WiFi e LAN)",
    },
    "OPNsense Gateway": {
      en: "OPNsense Gateway",
      es: "Pasarela OPNsense",
      fr: "Passerelle OPNsense",
      it: "Gateway OPNsense",
    },
    "pfSense Gateway": {
      en: "pfSense Gateway",
      es: "Pasarela pfSense",
      fr: "Passerelle pfSense",
      it: "Gateway pfSense",
    },
    "Bidirektionaler Config-Sync (UniFi ↔ Geräte)": {
      en: "Bidirectional Config Sync (UniFi ↔ Devices)",
      es: "Sincronización Bidireccional (UniFi ↔ Dispositivos)",
      fr: "Synchronisation Bidirectionnelle (UniFi ↔ Équipements)",
      it: "Sincronizzazione Bidirezionale (UniFi ↔ Dispositivi)",
    },
    "Switch Port-Designer (Omada & MikroTik)": {
      en: "Switch Port Designer (Omada & MikroTik)",
      es: "Diseñador de Puertos de Switch (Omada y MikroTik)",
      fr: "Concepteur de Ports Switch (Omada & MikroTik)",
      it: "Switch Port Designer (Omada e MikroTik)",
    },
    "Datenbank & Audit-Log": {
      en: "Database & Audit Log",
      es: "Base de Datos y Registro de Auditoría",
      fr: "Base de Données & Journal d'Audit",
      it: "Database e Registro Audit",
    },
    "UniFi Controller, Alerts, Backup & Einstellungen": {
      en: "UniFi Controller, Alerts, Backup & Settings",
      es: "UniFi Controller, Alertas, Backup y Ajustes",
      fr: "UniFi Controller, Alertes, Sauvegarde & Paramètres",
      it: "UniFi Controller, Avvisi, Backup e Impostazioni",
    },
    "Versionskette & Changelog": {
      en: "Version Chain & Changelog",
      es: "Cadena de Versiones y Cambios",
      fr: "Chaîne de Versions & Journal des Modifications",
      it: "Catena di Versioni e Changelog",
    },

    // Dashboard & KPIs
    "Geräte-Kommunikation mit UniFi": {
      en: "Device Communication with UniFi",
      es: "Comunicación de Dispositivos con UniFi",
      fr: "Communication des Équipements avec UniFi",
      it: "Comunicazione Dispositivi con UniFi",
    },
    "Steuere pro Gerät live, welche OPNsense-, Omada- und MikroTik-Komponenten an den UniFi Controller melden.": {
      en: "Control live per device which OPNsense, pfSense, Omada, MikroTik, and FRITZ!Box devices report to your UniFi Controller.",
      es: "Controla en vivo por dispositivo qué equipos OPNsense, pfSense, Omada, MikroTik y FRITZ!Box reportan al UniFi Controller.",
      fr: "Contrôlez en direct par équipement quels appareils OPNsense, pfSense, Omada, MikroTik et FRITZ!Box communiquent avec le UniFi Controller.",
      it: "Controlla in tempo reale per dispositivo quali apparati OPNsense, pfSense, Omada, MikroTik e FRITZ!Box inviano dati al UniFi Controller.",
    },
    "Setup-Assistent": {
      en: "Setup Assistant",
      es: "Asistente de Configuración",
      fr: "Assistant de Configuration",
      it: "Assistente Setup",
    },
    "Setup-Assistent starten": {
      en: "Start Setup Assistant",
      es: "Iniciar Asistente",
      fr: "Démarrer l'Assistant",
      it: "Avvia Assistente",
    },
    "Auto-Refresh: AN": {
      en: "Auto-Refresh: ON",
      es: "Auto-Refresco: SÍ",
      fr: "Actualisation Auto : OUI",
      it: "Auto-Aggiorna: ON",
    },
    "Auto-Refresh: AUS": {
      en: "Auto-Refresh: OFF",
      es: "Auto-Refresco: NO",
      fr: "Actualisation Auto : NON",
      it: "Auto-Aggiorna: OFF",
    },
    "Jetzt synchronisieren": {
      en: "Sync Now",
      es: "Sincronizar Ahora",
      fr: "Synchroniser Maintenant",
      it: "Sincronizza Ora",
    },
    "Erkannte Geräte": {
      en: "Discovered Devices",
      es: "Dispositivos Detectados",
      fr: "Équipements Détectés",
      it: "Dispositivi Rilevati",
    },
    "Aktiv → UniFi": {
      en: "Active → UniFi",
      es: "Activos → UniFi",
      fr: "Actifs → UniFi",
      it: "Attivi → UniFi",
    },
    "Senden Inform-Pakete": {
      en: "Sending Inform packets",
      es: "Enviando paquetes Inform",
      fr: "Envoi de paquets Inform",
      it: "Invio pacchetti Inform",
    },
    "Adoptiert in UniFi": {
      en: "Adopted in UniFi",
      es: "Adoptados en UniFi",
      fr: "Adoptés dans UniFi",
      it: "Adottati in UniFi",
    },
    "Persistenter authkey": {
      en: "Persistent authkey",
      es: "authkey persistente",
      fr: "authkey persistant",
      it: "authkey persistente",
    },
    "Clients / ARP": {
      en: "Clients / ARP",
      es: "Clientes / ARP",
      fr: "Clients / ARP",
      it: "Client / ARP",
    },
    "WLAN + Gateway ARP": {
      en: "WiFi + Gateway ARP",
      es: "WiFi + ARP de Pasarela",
      fr: "WiFi + ARP Passerelle",
      it: "WiFi + ARP Gateway",
    },

    // Common Filters, Table Headers & Actions
    "Alle": { en: "All", es: "Todos", fr: "Tous", it: "Tutti" },
    "Aktualisieren": { en: "Refresh", es: "Actualizar", fr: "Actualiser", it: "Aggiorna" },
    "Schließen": { en: "Close", es: "Cerrar", fr: "Fermer", it: "Chiudi" },
    "Speichern & Hot-Reload": {
      en: "Save & Hot-Reload",
      es: "Guardar y Recargar",
      fr: "Enregistrer & Recharger",
      it: "Salva e Ricarica",
    },
    "Speichern, Hot-Reload & Jetzt synchronisieren": {
      en: "Save, Hot-Reload & Sync Now",
      es: "Guardar, Recargar y Sincronizar Ahora",
      fr: "Enregistrer, Recharger & Synchroniser",
      it: "Salva, Ricarica e Sincronizza Ora",
    },
    "Alles speichern & synchronisieren": {
      en: "Save All & Sync",
      es: "Guardar Todo y Sincronizar",
      fr: "Tout Enregistrer & Synchroniser",
      it: "Salva Tutto e Sincronizza",
    },
    "Verbindung testen": {
      en: "Test Connection",
      es: "Probar Conexión",
      fr: "Tester la Connexion",
      it: "Testa Connessione",
    },
    "Weiter →": { en: "Next →", es: "Siguiente →", fr: "Suivant →", it: "Avanti →" },
    "← Zurück": { en: "← Back", es: "← Atrás", fr: "← Retour", it: "← Indietro" },
    "Gerät": { en: "Device", es: "Dispositivo", fr: "Équipement", it: "Dispositivo" },
    "Gerätename": { en: "Device Name", es: "Nombre del Dispositivo", fr: "Nom de l'Équipement", it: "Nome Dispositivo" },
    "Gerätedetails": { en: "Device Details", es: "Detalles del Dispositivo", fr: "Détails de l'Équipement", it: "Dettagli Dispositivo" },
    "Hersteller": { en: "Vendor", es: "Fabricante", fr: "Constructeur", it: "Produttore" },
    "Rolle": { en: "Role", es: "Rol", fr: "Rôle", it: "Ruolo" },
    "Rolle / Modell": { en: "Role / Model", es: "Rol / Modelo", fr: "Rôle / Modèle", it: "Ruolo / Modello" },
    "Telemetrie": { en: "Telemetry", es: "Telemetría", fr: "Télémétrie", it: "Telemetria" },
    "UniFi Status": { en: "UniFi Status", es: "Estado UniFi", fr: "Statut UniFi", it: "Stato UniFi" },
    "UniFi Sync": { en: "UniFi Sync", es: "Sinc. UniFi", fr: "Sync UniFi", it: "Sync UniFi" },
    "Aktionen": { en: "Actions", es: "Acciones", fr: "Actions", it: "Azioni" },
    "Client": { en: "Client", es: "Cliente", fr: "Client", it: "Client" },
    "Verbunden mit": { en: "Connected To", es: "Conectado a", fr: "Connecté à", it: "Connesso a" },
    "Netzwerk / Signal": { en: "Network / Signal", es: "Red / Señal", fr: "Réseau / Signal", it: "Rete / Segnale" },
    "Traffic": { en: "Traffic", es: "Tráfico", fr: "Trafic", it: "Traffico" },
    "Kabel (LAN)": { en: "Wired (LAN)", es: "Cable (LAN)", fr: "Filaire (LAN)", it: "Cablato (LAN)" },
    "WLAN": { en: "WiFi", es: "WiFi", fr: "WiFi", it: "WiFi" },
    "Sicherheit": { en: "Security", es: "Seguridad", fr: "Sécurité", it: "Sicurezza" },
    "Zeitpunkt": { en: "Timestamp", es: "Fecha/Hora", fr: "Horodatage", it: "Data/Ora" },
    "Nachricht": { en: "Message", es: "Mensaje", fr: "Message", it: "Messaggio" },
    "Typ": { en: "Type", es: "Tipo", fr: "Type", it: "Tipo" },
    "Subnetz": { en: "Subnet", es: "Subred", fr: "Sous-réseau", it: "Sottorete" },
    "Protokoll": { en: "Protocol", es: "Protocolo", fr: "Protocole", it: "Protocollo" },
    "Ziel-IP": { en: "Target IP", es: "IP Destino", fr: "IP Cible", it: "IP Destinazione" },
    "Status auf Ziel": { en: "Target Status", es: "Estado en Destino", fr: "Statut sur Cible", it: "Stato Destinazione" },

    // Guided Setup Wizard
    "Guided Setup Assistent": {
      en: "Guided Setup Assistant",
      es: "Asistente de Configuración Guiado",
      fr: "Assistant de Configuration Guidé",
      it: "Assistente di Configurazione Guidata",
    },
    "1. UniFi Ziel konfigurieren": {
      en: "1. Configure UniFi Target",
      es: "1. Configurar Destino UniFi",
      fr: "1. Configurer la Cible UniFi",
      it: "1. Configura Destinazione UniFi",
    },
    "2. OPNsense verbinden": {
      en: "2. Connect OPNsense",
      es: "2. Conectar OPNsense",
      fr: "2. Connecter OPNsense",
      it: "2. Connetti OPNsense",
    },
    "3. pfSense verbinden": {
      en: "3. Connect pfSense",
      es: "3. Conectar pfSense",
      fr: "3. Connecter pfSense",
      it: "3. Connetti pfSense",
    },
    "4. TP-Link Omada verbinden": {
      en: "4. Connect TP-Link Omada",
      es: "4. Conectar TP-Link Omada",
      fr: "4. Connecter TP-Link Omada",
      it: "4. Connetti TP-Link Omada",
    },
    "5. MikroTik Gerät hinzufügen": {
      en: "5. Add MikroTik Device",
      es: "5. Añadir Dispositivo MikroTik",
      fr: "5. Ajouter un Équipement MikroTik",
      it: "5. Aggiungi Dispositivo MikroTik",
    },
    "6. FRITZ!Box hinzufügen": {
      en: "6. Add FRITZ!Box",
      es: "6. Añadir FRITZ!Box",
      fr: "6. Ajouter une FRITZ!Box",
      it: "6. Aggiungi FRITZ!Box",
    },
    "7. Zusammenfassung deiner Konfiguration": {
      en: "7. Configuration Summary",
      es: "7. Resumen de tu Configuración",
      fr: "7. Résumé de votre Configuration",
      it: "7. Riepilogo Configurazione",
    },
    "Was muss ich im UniFi Controller einstellen?": {
      en: "What do I need to configure in UniFi Controller?",
      es: "¿Qué debo configurar en el UniFi Controller?",
      fr: "Que dois-je configurer dans le UniFi Controller ?",
      it: "Cosa devo configurare nel UniFi Controller?",
    },
    "Was muss ich in OPNsense einstellen?": {
      en: "What do I need to configure in OPNsense?",
      es: "¿Qué debo configurar en OPNsense?",
      fr: "Que dois-je configurer dans OPNsense ?",
      it: "Cosa devo configurare in OPNsense?",
    },
    "Was muss ich in pfSense einstellen?": {
      en: "What do I need to configure in pfSense?",
      es: "¿Qué debo configurar en pfSense?",
      fr: "Que dois-je configurer dans pfSense ?",
      it: "Cosa devo configurare in pfSense?",
    },
    "Was muss ich im TP-Link Omada Controller einstellen?": {
      en: "What do I need to configure in TP-Link Omada Controller?",
      es: "¿Qué debo configurar en el TP-Link Omada Controller?",
      fr: "Que dois-je configurer dans le TP-Link Omada Controller ?",
      it: "Cosa devo configurare nel TP-Link Omada Controller?",
    },
    "Was muss ich auf jedem MikroTik (RouterOS v7+) einstellen?": {
      en: "What do I need to configure on each MikroTik (RouterOS v7+)?",
      es: "¿Qué debo configurar en cada MikroTik (RouterOS v7+)?",
      fr: "Que dois-je configurer sur chaque MikroTik (RouterOS v7+) ?",
      it: "Cosa devo configurare su ogni MikroTik (RouterOS v7+)?",
    },
    "Was muss ich in der AVM FRITZ!Box einstellen?": {
      en: "What do I need to configure in AVM FRITZ!Box?",
      es: "¿Qué debo configurar en la AVM FRITZ!Box?",
      fr: "Que dois-je configurer dans l'AVM FRITZ!Box ?",
      it: "Cosa devo configurare nell'AVM FRITZ!Box?",
    },
    "Letzter Schritt: Adoption im UniFi Controller": {
      en: "Final Step: Adoption in UniFi Controller",
      es: "Último Paso: Adopción en el UniFi Controller",
      fr: "Dernière Étape : Adoption dans le UniFi Controller",
      it: "Ultimo Passaggio: Adozione nel UniFi Controller",
    },
    "OPNsense Verbindung testen": {
      en: "Test OPNsense Connection",
      es: "Probar Conexión OPNsense",
      fr: "Tester la Connexion OPNsense",
      it: "Testa Connessione OPNsense",
    },
    "pfSense Verbindung testen": {
      en: "Test pfSense Connection",
      es: "Probar Conexión pfSense",
      fr: "Tester la Connexion pfSense",
      it: "Testa Connessione pfSense",
    },
    "Omada Verbindung testen": {
      en: "Test Omada Connection",
      es: "Probar Conexión Omada",
      fr: "Tester la Connexion Omada",
      it: "Testa Connessione Omada",
    },
    "RouterOS-Befehle kopieren": {
      en: "Copy RouterOS Commands",
      es: "Copiar Comandos RouterOS",
      fr: "Copier les Commandes RouterOS",
      it: "Copia Comandi RouterOS",
    },
    "Installationsbefehl kopieren": {
      en: "Copy Install Command",
      es: "Copiar Comando de Instalación",
      fr: "Copier la Commande d'Installation",
      it: "Copia Comando di Installazione",
    },
    "Testen & zur Liste hinzufügen": {
      en: "Test & Add to List",
      es: "Probar y Añadir a la Lista",
      fr: "Tester & Ajouter à la Liste",
      it: "Testa e Aggiungi alla Lista",
    },
    "TR-064 testen & hinzufügen": {
      en: "Test TR-064 & Add",
      es: "Probar TR-064 y Añadir",
      fr: "Tester TR-064 & Ajouter",
      it: "Testa TR-064 e Aggiungi",
    },

    // Vendor Tabs & Forms
    "OPNsense Gateway / Firewall": {
      en: "OPNsense Gateway / Firewall",
      es: "OPNsense Gateway / Firewall",
      fr: "Passerelle / Pare-feu OPNsense",
      it: "Gateway / Firewall OPNsense",
    },
    "OPNsense Adapter": {
      en: "OPNsense Adapter",
      es: "Adaptador OPNsense",
      fr: "Adaptateur OPNsense",
      it: "Adattatore OPNsense",
    },
    "pfSense CE / Plus Gateway (REST API v2)": {
      en: "pfSense CE / Plus Gateway (REST API v2)",
      es: "Pasarela pfSense CE / Plus (REST API v2)",
      fr: "Passerelle pfSense CE / Plus (REST API v2)",
      it: "Gateway pfSense CE / Plus (REST API v2)",
    },
    "pfSense Adapter": {
      en: "pfSense Adapter",
      es: "Adaptador pfSense",
      fr: "Adaptateur pfSense",
      it: "Adattatore pfSense",
    },
    "TP-Link Omada SDN Controller": {
      en: "TP-Link Omada SDN Controller",
      es: "Controlador TP-Link Omada SDN",
      fr: "Contrôleur TP-Link Omada SDN",
      it: "Controller TP-Link Omada SDN",
    },
    "Omada SDN Adapter": {
      en: "Omada SDN Adapter",
      es: "Adaptador Omada SDN",
      fr: "Adaptateur Omada SDN",
      it: "Adattatore Omada SDN",
    },
    "MikroTik RouterOS v7+ Geräte": {
      en: "MikroTik RouterOS v7+ Devices",
      es: "Dispositivos MikroTik RouterOS v7+",
      fr: "Équipements MikroTik RouterOS v7+",
      it: "Dispositivi MikroTik RouterOS v7+",
    },
    "+ MikroTik hinzufügen": {
      en: "+ Add MikroTik",
      es: "+ Añadir MikroTik",
      fr: "+ Ajouter un MikroTik",
      it: "+ Aggiungi MikroTik",
    },
    "+ FRITZ!Box hinzufügen": {
      en: "+ Add FRITZ!Box",
      es: "+ Añadir FRITZ!Box",
      fr: "+ Ajouter une FRITZ!Box",
      it: "+ Aggiungi FRITZ!Box",
    },
    "+ NAT-Regel hinzufügen": {
      en: "+ Add NAT Rule",
      es: "+ Añadir Regla NAT",
      fr: "+ Ajouter une Règle NAT",
      it: "+ Aggiungi Regola NAT",
    },
    "Benutzername": { en: "Username", es: "Usuario", fr: "Nom d'utilisateur", it: "Nome utente" },
    "Benutzername (Admin)": { en: "Username (Admin)", es: "Usuario (Admin)", fr: "Nom d'utilisateur (Admin)", it: "Nome utente (Admin)" },
    "Passwort": { en: "Password", es: "Contraseña", fr: "Mot de passe", it: "Password" },
    "Anzeigename": { en: "Display Name", es: "Nombre Mostrado", fr: "Nom Affiché", it: "Nome Visualizzato" },
    "TLS-Zertifikat prüfen": {
      en: "Verify TLS Certificate",
      es: "Verificar Certificado TLS",
      fr: "Vérifier le Certificat TLS",
      it: "Verifica Certificato TLS",
    },
    "Poll-Intervall (s)": { en: "Poll Interval (s)", es: "Intervalo de Sondeo (s)", fr: "Intervalle de Sonde (s)", it: "Intervallo Polling (s)" },
    "Inform-Intervall (Sekunden)": { en: "Inform Interval (seconds)", es: "Intervalo Inform (segundos)", fr: "Intervalle Inform (secondes)", it: "Intervallo Inform (secondi)" },
    "Verschlüsselung (Cipher)": { en: "Encryption (Cipher)", es: "Cifrado (Cipher)", fr: "Chiffrement (Cipher)", it: "Crittografia (Cipher)" },
    "Zlib-Kompression aktivieren": {
      en: "Enable Zlib Compression",
      es: "Activar Compresión Zlib",
      fr: "Activer la Compression Zlib",
      it: "Abilita Compressione Zlib",
    },
    "Auth-Modus": { en: "Auth Mode", es: "Modo de Autenticación", fr: "Mode d'Authentification", it: "Modalità Autenticazione" },
    "Controller-Typ": { en: "Controller Type", es: "Tipo de Controlador", fr: "Type de Contrôleur", it: "Tipo Controller" },
    "Site-Name": { en: "Site Name", es: "Nombre del Sitio", fr: "Nom du Site", it: "Nome Sito" },
    "Alerting, Prometheus-Metriken & Backup / Restore": {
      en: "Alerting, Prometheus Metrics & Backup / Restore",
      es: "Alertas, Métricas Prometheus y Backup / Restore",
      fr: "Alertes, Métriques Prometheus & Sauvegarde / Restauration",
      it: "Avvisi, Metriche Prometheus e Backup / Ripristino",
    },
    "Webhook-Alerting aktivieren (Discord / Slack / Gotify / HTTP POST)": {
      en: "Enable Webhook Alerting (Discord / Slack / Gotify / HTTP POST)",
      es: "Activar Alertas Webhook (Discord / Slack / Gotify / HTTP POST)",
      fr: "Activer les Alertes Webhook (Discord / Slack / Gotify / HTTP POST)",
      it: "Abilita Avvisi Webhook (Discord / Slack / Gotify / HTTP POST)",
    },
    "UniFi „Update“-Button für echte Hersteller-Updates (FRITZ!Box / OPNsense / Omada / MikroTik) freigeben": {
      en: "Allow UniFi \"Update\" button to trigger real vendor updates (FRITZ!Box / OPNsense / pfSense / Omada / MikroTik)",
      es: "Permitir que el botón \"Update\" de UniFi ejecute actualizaciones reales del fabricante",
      fr: "Autoriser le bouton « Update » d'UniFi à lancer de vraies mises à jour constructeur",
      it: "Consenti al pulsante \"Update\" di UniFi di avviare aggiornamenti reali del produttore",
    },
    "UniFi Management API (für Config-Import in UniFi)": {
      en: "UniFi Management API (for Config Import/Export)",
      es: "API de Gestión UniFi (para Importar/Exportar Config)",
      fr: "API de Gestion UniFi (pour Import/Export Config)",
      it: "API di Gestione UniFi (per Import/Export Config)",
    },

    // Topology, Import/Export & Port Designer
    "Live-Topologie (LLDP · FDB · Uplink)": {
      en: "Live Topology (LLDP · FDB · Uplink)",
      es: "Topología en Vivo (LLDP · FDB · Uplink)",
      fr: "Topologie en Direct (LLDP · FDB · Uplink)",
      it: "Topologia Live (LLDP · FDB · Uplink)",
    },
    "Topologie aktualisieren": {
      en: "Refresh Topology",
      es: "Actualizar Topología",
      fr: "Actualiser la Topologie",
      it: "Aggiorna Topologia",
    },
    "UniFi Bandwidth-Profile synchronisieren": {
      en: "Sync UniFi Bandwidth Profiles",
      es: "Sincronizar Perfiles de Ancho de Banda UniFi",
      fr: "Synchroniser les Profils de Bande Passante UniFi",
      it: "Sincronizza Profili Banda UniFi",
    },
    "Gerät → UniFi (Import)": {
      en: "Device → UniFi (Import)",
      es: "Dispositivo → UniFi (Importar)",
      fr: "Équipement → UniFi (Importer)",
      it: "Dispositivo → UniFi (Importa)",
    },
    "UniFi → Gerät (Export)": {
      en: "UniFi → Device (Export)",
      es: "UniFi → Dispositivo (Exportar)",
      fr: "UniFi → Équipement (Exporter)",
      it: "UniFi → Dispositivo (Esporta)",
    },
    "Quellgerät / System auswählen": {
      en: "Select Source Device / System",
      es: "Seleccionar Dispositivo / Sistema Origen",
      fr: "Sélectionner l'Équipement / Système Source",
      it: "Seleziona Dispositivo / Sistema Sorgente",
    },
    "Konfiguration auslesen (Vorschau)": {
      en: "Read Configuration (Preview)",
      es: "Leer Configuración (Vista Previa)",
      fr: "Lire la Configuration (Aperçu)",
      it: "Leggi Configurazione (Anteprima)",
    },
    "Ausgewählte in UniFi importieren": {
      en: "Import Selected into UniFi",
      es: "Importar Seleccionados en UniFi",
      fr: "Importer la Sélection dans UniFi",
      it: "Importa Selezionati in UniFi",
    },
    "Zielsystem für UniFi-Export": {
      en: "Target System for UniFi Export",
      es: "Sistema Destino para Exportación UniFi",
      fr: "Système Cible pour l'Export UniFi",
      it: "Sistema Destinazione per Export UniFi",
    },
    "UniFi-Config laden (Diff)": {
      en: "Load UniFi Config (Diff)",
      es: "Cargar Config UniFi (Diff)",
      fr: "Charger Config UniFi (Diff)",
      it: "Carica Config UniFi (Diff)",
    },
    "Ausgewählte auf Gerät pushen": {
      en: "Push Selected to Device",
      es: "Enviar Seleccionados al Dispositivo",
      fr: "Pousser la Sélection vers l'Équipement",
      it: "Invia Selezionati al Dispositivo",
    },
    "VLANs & Netzwerke": { en: "VLANs & Networks", es: "VLANs y Redes", fr: "VLANs & Réseaux", it: "VLAN e Reti" },
    "Statische DHCP-Clients / Fixed IPs": {
      en: "Static DHCP Clients / Fixed IPs",
      es: "Clientes DHCP Estáticos / IPs Fijas",
      fr: "Clients DHCP Statiques / IPs Fixes",
      it: "Client DHCP Statici / IP Fissi",
    },
    "Gerätenamen (Adoptierte Geräte)": {
      en: "Device Names (Adopted Devices)",
      es: "Nombres de Dispositivos (Adoptados)",
      fr: "Noms des Équipements (Adoptés)",
      it: "Nomi Dispositivi (Adottati)",
    },
    "Port-Forwarding / NAT (für OPNsense & FRITZ!Box)": {
      en: "Port Forwarding / NAT (OPNsense / pfSense / FRITZ!Box)",
      es: "Redirección de Puertos / NAT (OPNsense / pfSense / FRITZ!Box)",
      fr: "Redirection de Ports / NAT (OPNsense / pfSense / FRITZ!Box)",
      it: "Port Forwarding / NAT (OPNsense / pfSense / FRITZ!Box)",
    },
    "TP-Link Switch Port-Designer": {
      en: "Switch Port Designer",
      es: "Diseñador de Puertos de Switch",
      fr: "Concepteur de Ports Switch",
      it: "Switch Port Designer",
    },
    "Switch-Modell (40× Omada + MikroTik)": {
      en: "Switch Model (Omada + MikroTik)",
      es: "Modelo de Switch (Omada + MikroTik)",
      fr: "Modèle de Switch (Omada + MikroTik)",
      it: "Modello Switch (Omada + MikroTik)",
    },
    "PoE-Budget prüfen": { en: "Check PoE Budget", es: "Comprobar Presupuesto PoE", fr: "Vérifier le Budget PoE", it: "Verifica Budget PoE" },
    "An Omada Switch senden": { en: "Push to Switch", es: "Enviar al Switch", fr: "Envoyer au Switch", it: "Invia allo Switch" },
    "Port auswählen": { en: "Select Port", es: "Seleccionar Puerto", fr: "Sélectionner un Port", it: "Seleziona Porta" },
    "Port-Name": { en: "Port Name", es: "Nombre de Puerto", fr: "Nom du Port", it: "Nome Porta" },
    "Port aktiv (Admin Up)": { en: "Port Enabled (Admin Up)", es: "Puerto Activo (Admin Up)", fr: "Port Actif (Admin Up)", it: "Porta Attiva (Admin Up)" },
    "PoE+ (802.3af/at) aktivieren": { en: "Enable PoE+ (802.3af/at)", es: "Activar PoE+ (802.3af/at)", fr: "Activer PoE+ (802.3af/at)", it: "Abilita PoE+ (802.3af/at)" },
    "Geräte-Preset (1-Klick)": { en: "Device Preset (1-Click)", es: "Preajuste de Dispositivo (1 Clic)", fr: "Préréglage d'Appareil (1 Clic)", it: "Preset Dispositivo (1 Clic)" },
    "Benutzerdefiniert": { en: "Custom", es: "Personalizado", fr: "Personnalisé", it: "Personalizzato" },
    "Tagged VLANs (Komma-getrennt)": {
      en: "Tagged VLANs (comma-separated)",
      es: "VLANs Etiquetadas (separadas por coma)",
      fr: "VLANs Tagués (séparés par virgule)",
      it: "VLAN Tagged (separati da virgola)",
    },
    "Ziel-Switch MAC (für Live-Push an Omada)": {
      en: "Target Switch MAC (for Live Push)",
      es: "MAC del Switch Destino (para Envío en Vivo)",
      fr: "MAC du Switch Cible (pour Envoi en Direct)",
      it: "MAC Switch Destinazione (per Invio Live)",
    },
  };

  // Dynamic pattern translations (regex on original German text -> replacement per lang)
  const PATTERNS = [
    {
      re: /^Komponenten-Assistent:\s*(.+)$/,
      fmt: {
        en: (m) => `Component Assistant: ${m[1]}`,
        es: (m) => `Asistente de Componente: ${m[1]}`,
        fr: (m) => `Assistant de Composant : ${m[1]}`,
        it: (m) => `Assistente Componente: ${m[1]}`,
      },
    },
    {
      re: /^(\d+)\s+Adapter aktiv$/,
      fmt: {
        en: (m) => `${m[1]} active adapter(s)`,
        es: (m) => `${m[1]} adaptador(es) activo(s)`,
        fr: (m) => `${m[1]} adaptateur(s) actif(s)`,
        it: (m) => `${m[1]} adattatore/i attivo/i`,
      },
    },
    {
      re: /^Auto-Refresh:\s*(\d+)s$/,
      fmt: {
        en: (m) => `Auto-Refresh: ${m[1]}s`,
        es: (m) => `Auto-Refresco: ${m[1]}s`,
        fr: (m) => `Actualisation Auto : ${m[1]}s`,
        it: (m) => `Auto-Aggiorna: ${m[1]}s`,
      },
    },
  ];

  const origTextMap = new WeakMap();
  let currentLang = "de";
  let observer = null;
  let rafScheduled = false;

  function detectInitialLang() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved && SUPPORTED_LANGS.includes(saved)) return saved;
    } catch (_) {}
    const nav = ((navigator.language || "de").slice(0, 2) || "de").toLowerCase();
    return SUPPORTED_LANGS.includes(nav) ? nav : "de";
  }

  function translateString(raw, lang) {
    if (!raw || lang === "de") return raw;
    const trimmed = raw.trim();
    if (!trimmed) return raw;
    const entry = DICT[trimmed];
    if (entry && entry[lang]) {
      return raw.replace(trimmed, entry[lang]);
    }
    for (let i = 0; i < PATTERNS.length; i++) {
      const m = trimmed.match(PATTERNS[i].re);
      if (m && PATTERNS[i].fmt[lang]) {
        return raw.replace(trimmed, PATTERNS[i].fmt[lang](m));
      }
    }
    return raw;
  }

  function applyToNode(root, lang) {
    if (!root) return;
    // 1. Translate text nodes
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent) return NodeFilter.FILTER_REJECT;
        const tag = parent.tagName;
        if (tag === "SCRIPT" || tag === "STYLE" || tag === "CODE" || tag === "PRE" || tag === "TEXTAREA") {
          return NodeFilter.FILTER_REJECT;
        }
        return node.nodeValue && node.nodeValue.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    let textNode;
    while ((textNode = walker.nextNode())) {
      let orig = origTextMap.get(textNode);
      if (orig === undefined) {
        orig = textNode.nodeValue;
        origTextMap.set(textNode, orig);
      }
      const nextVal = translateString(orig, lang);
      if (textNode.nodeValue !== nextVal) {
        textNode.nodeValue = nextVal;
      }
    }

    // 2. Translate title & placeholder attributes
    const elems = root.querySelectorAll ? root.querySelectorAll("[title],[placeholder]") : [];
    for (let i = 0; i < elems.length; i++) {
      const el = elems[i];
      if (el.hasAttribute("title")) {
        if (!el.hasAttribute("data-i18n-orig-title")) {
          el.setAttribute("data-i18n-orig-title", el.getAttribute("title") || "");
        }
        const origTitle = el.getAttribute("data-i18n-orig-title") || "";
        const nextTitle = translateString(origTitle, lang);
        if (el.getAttribute("title") !== nextTitle) el.setAttribute("title", nextTitle);
      }
      if (el.hasAttribute("placeholder")) {
        if (!el.hasAttribute("data-i18n-orig-placeholder")) {
          el.setAttribute("data-i18n-orig-placeholder", el.getAttribute("placeholder") || "");
        }
        const origPh = el.getAttribute("data-i18n-orig-placeholder") || "";
        const nextPh = translateString(origPh, lang);
        if (el.getAttribute("placeholder") !== nextPh) el.setAttribute("placeholder", nextPh);
      }
    }
  }

  function apply(lang) {
    const target = SUPPORTED_LANGS.includes(lang) ? lang : "de";
    currentLang = target;
    document.documentElement.lang = target;
    const sel = document.getElementById("lang-switcher");
    if (sel && sel.value !== target) sel.value = target;
    if (observer) observer.disconnect();
    applyToNode(document.body, target);
    if (observer) {
      observer.observe(document.body, { childList: true, subtree: true });
    }
  }

  function setLang(lang) {
    const target = SUPPORTED_LANGS.includes(lang) ? lang : "de";
    try {
      localStorage.setItem(STORAGE_KEY, target);
    } catch (_) {}
    apply(target);
  }

  function t(key) {
    return translateString(key, currentLang);
  }

  function init() {
    currentLang = detectInitialLang();
    observer = new MutationObserver(() => {
      if (currentLang === "de" || rafScheduled) return;
      rafScheduled = true;
      requestAnimationFrame(() => {
        rafScheduled = false;
        apply(currentLang);
      });
    });
    apply(currentLang);
  }

  window.PontaroI18n = {
    SUPPORTED_LANGS,
    getLang: () => currentLang,
    setLang,
    t,
    apply,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
