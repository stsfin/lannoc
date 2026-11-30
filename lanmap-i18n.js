/* LAN NOC — Centralized Translation & Localization Module (`window.LanMapI18n`)
 * Add new languages or extend translation keys here so all UI text lives in one file.
 */
(() => {
  "use strict";

  const LANG_KEY = "lanmap_lang_v1";
  const TIME_FORMAT_KEY = "lanmap_time_format_v1";
  const DATE_FORMAT_KEY = "lanmap_date_format_v1";

  const TRANSLATIONS = {
    en: {
      ids: {
        "tab-map": "Map",
        "tab-table": "Table",
        "tab-rack": "🗄 Rack",
        "tab-ipam": "🔢 IPAM",
        "tab-zigbee": "📡 Zigbee",
        "tab-stats": "📊 Stats",
        "tab-settings": "⚙️ Settings",
        "btn-quick-scan": "🔄 Scan",
        "btn-fit": "⛶ Fit View",
        "btn-reset-view": "↺ Default View",
        "btn-save-default-view": "📌 Save View as Default",
        "btn-hide-inspector": "✕ Hide",
        "btn-help-menu": "❓ Help",
        "btn-apps-menu": "🚀 Apps ▾",
        "btn-toggle-wifi": "Hide Wi-Fi/Unconfirmed",
        "btn-show-zigbee-inline": "📡 Show Zigbee on LAN Map",
        "btn-zones": "🏠 Room Zones",
        "btn-compact": "▤ Compact Cards",
        "btn-anim-flow": "〰 Traffic Flow",
        "btn-minimap": "🗺 Minimap",
        "btn-ap-rings": "📶 AP Rings",
        "btn-wifi-planner": "📡 Wi-Fi Floorplan",
        "btn-replay-toggle": "⏮ Replay",
        "btn-wallboard": "📺 Wallboard",
        "btn-flyby-3d": "🛸 3D Flyby",
        "btn-exit-submap": "← Back to Main Map",
        "btn-restore-layout": "↩ Restore Layout",
        "btn-add-switch": "＋ Add Device",
        "btn-connect": "🔗 Connect",
        "btn-box-select": "⬚ Box Select",
        "btn-draw-wall": "🧱 Draw Wall",
        "btn-clear-walls": "🧹 Clear Walls",
        "btn-fp-calibrate": "📏 Calibrate Scale",
        "btn-asus-sync": "📡 Sync ASUS",
        "btn-sagemcom-toolbar-sync": "📶 Sync Sagemcom",
        "btn-dirigera-toolbar-sync": "🏠 Sync IKEA",
        "btn-hue-toolbar-sync": "💡 Sync Hue",
        "btn-ha-toolbar-sync": "🏡 Sync Home Assistant",
        "btn-service-check": "🩺 Probe Services",
        "btn-node-metrics": "📈 Node Metrics",
        "btn-discover-ssdp": "🔍 SSDP / UPnP",
        "btn-lldp-discover": "🔗 LLDP / CDP Auto-Wire",
        "btn-vpn-sync": "🛡 VPN Peers",
        "btn-undo": "↩ Undo",
        "btn-redo": "↪ Redo",
        "btn-health-report": "📄 Health Report",
        "btn-print-labels": "🏷 Print Cable Labels",
        "btn-export-svg": "🖼 Export SVG",
        "btn-export-png": "📸 Export PNG",
        "btn-export": "⬇ Download JSON",
        "btn-export-csv": "📄 Export CSV",
        "btn-export-md": "📝 Export Markdown",
        "btn-export-bundle": "📦 Export Bundle (.zip)",
        "btn-import": "⬆ Import JSON",
        "btn-import-bundle": "📥 Import Bundle (.zip)",
        "btn-reset": "↺ Reset Local Edits",
        "btn-baseline-diff": "📏 Baseline Diff",
        "btn-toggle-legend": "Legend ▾",
        "btn-zigbee-tab-open-submap": "🗺 Open Zigbee Sub-Map",
        "btn-matter-tab-open-submap": "🌐 Open Matter Sub-Map",
        "btn-save-bookmark": "+ Save View",
        "btn-stats-reset-order": "↺ Reset Order",
        "btn-refresh-dns": "🔄 Refresh",
        "btn-close-help-guide": "Close",
        "btn-wb-tour": "🔄 Auto-Tour",
        "btn-wb-mapcycle": "🔁 LAN/Zigbee/Matter",
        "btn-exit-wallboard": "✕ Exit Wallboard (Esc)",
        "btn-replay-play": "▶ Play",
        "btn-clear-focus": "✕ Clear",
        "stats-empty-msg": "Nothing to show yet! Go enable some integrations!"
      },
      searchPlaceholder: "Search IP, MAC, vendor, name...",
      menus: {
        view: "👁 View ▾",
        sync: "📡 Sync ▾",
        edit: "🛠 Edit ▾",
        export: "⬇ Export ▾"
      },
      viewLabels: ["Lens", "Routing", "Theme"],
      editLayoutLabel: "Layout",
      liveHudTitle: "📡 Live Telemetry",
      categories: {
        all: "All Categories",
        infra: "Networking & Switches",
        compute: "Servers, PCs & Cluster",
        media: "Media & Gaming",
        google: "Google / Nest",
        iot: "Smart Home / IoT",
        unknown: "Unknown Devices"
      },
      statusFilter: {
        all: "All Status",
        online: "Online Only",
        offline: "Offline Since Scan"
      },
      lens: {
        normal: "👁 Normal",
        wifi: "📶 Wi-Fi Heatmap",
        speed: "⚡ Speed Tiers",
        vlan: "🏷 VLANs",
        battery: "🔋 Battery & Mesh"
      },
      route: {
        bezier: "〰 Curved",
        ortho: "📐 90° Ortho",
        straight: "📏 Straight"
      },
      layoutOpts: {
        "": "🧭 Auto-Layout…",
        tree: "🌳 Hierarchy Tree",
        "room-grid": "🏠 Room Grid",
        "floorplan-rooms": "📐 Arrange Rooms + Fit Floorplan"
      },
      theme: {
        charcoal: "🌑 Dark (Charcoal)",
        navy: "🌌 Dark (Navy)",
        light: "☀️ Light"
      },
      ipamFilter: {
        all: "All Hosts (.1–.254)",
        used: "Assigned / Active Only",
        free: "Free IPs Only",
        offline: "Offline Only",
        conflicts: "Conflicts Only",
        dhcp: "Unmapped / DHCP"
      },
      tableHeaders: ["Device", "Room", "IP Address(es)", "MAC", "Uplink / Connection", "Status", "Quick Access"],
      zigbeeHeaders: ["Device", "Protocol / Hub", "Room", "Status", "Battery", "State / Info", "Action"],
      settingsSubtabs: {
        general: "⚙️ General & Display",
        network: "🌐 Routers, Modems & ISP",
        switches: "🔌 Switches & SNMP",
        servers: "🖥️ Servers & Homelab",
        smarthome: "🏠 Smart Home",
        backups: "🔔 Backups & Alerts",
        security: "🔐 Security & Access",
        about: "ℹ️ About",
        all: "📋 Show All"
      },
      ui: {
        topologyOverview: "Topology Overview",
        showPanel: "◧ Show Panel",
        hidePanel: "◧ Hide Panel",
        saved: "💾 Saved",
        saveDirty: "💾 Save*",
        onlyRoom: "🎯 Only Room",
        online: "Online",
        offline: "Offline",
        layer2: "Layer 2",
        webUi: "Web UI",
        metrics: "Metrics",
        inspect: "Inspect",
        allRoomsPrefix: "All Rooms",
        allFloorsPrefix: "All Floors / Bldgs",
        free: "Free",
        used: "Used",
        conflicts: "Conflicts",
        unmapped: "Unmapped",
        staticDhcp: "Static DHCP",
        dhcpPool: "ASUS DHCP Pool",
        otherSubnets: "Other subnets",
        loading: "Loading…",
        devices: "devices",
        device: "device",
        onlineLower: "online",
        offlineLower: "offline",
        unknown: "Unknown",
        editDevice: "Edit Device",
        editConnection: "Edit Connection",
        download: "Download ↓",
        upload: "Upload ↑",
        paused: "Paused",
        upPrefix: "Up ",
        nodesLabel: "Nodes:",
        linksLabel: "Links:",
        unapproved: "unapproved",
        zigbeeMap: "📡 Zigbee Map",
        onlyRoomOn: "🎯 Room Only: ON",
        saveView: "+ Save View",
        bmFullMap: "Full Map",
        noCustomIcons: "No custom icons uploaded yet. Click ⬆ Upload Custom Icon or upload directly from a device's Inspector.",
        noMergedDevices: "No merged devices yet. Merged devices keep their original card snapshot and links here so you can unmerge them anytime.",
        noDuplicatesFound: "No close-name duplicate devices detected right now. Use Manual Merge below to combine any two devices.",
        noDuplicatesBadge: "No Duplicates Detected",
        suggestedSuffix: "Suggested",
        resetIgnored: "↺ Reset Ignored",
        reviewMerge: "🔀 Review & Merge",
        ignoreBtn: "✕ Ignore",
        nameSimilarity: "Name similarity",
        keepsPrefix: "Keeps",
        asPrimarySuffix: "as primary",
        selectPrimary: "-- Select Primary Device (Keep) --",
        selectSecondary: "-- Select Secondary Device (Merge Into Primary) --",
        unmergeBtn: "↩ Unmerge",
        savedLeaveBlankPh: "•••••••• (saved — leave blank to keep)",
        prusaKeySaved: "PrusaLink API key saved on server (leave blank to keep existing).",
        noPrusaKey: "No PrusaLink API key saved yet.",
        truenasKeySaved: "TrueNAS API token saved on server (leave blank to keep existing).",
        noTruenasKey: "No TrueNAS API token saved yet.",
        winPassSaved: "Windows password saved on server (leave blank to keep).",
        noWinPass: "No Windows password saved yet.",
        winSshPassPh: "Windows SSH password",
        asusPassSaved: "Password is saved on server (leave blank to keep existing password, or enter a new one to replace it).",
        notConfigured: "Not Configured",
        disabled: "Disabled",
        configured: "Configured",
        connected: "Connected",
        rackChassis: "chassis",
        rackPortsUsed: "ports used",
        rackPorts: "ports",
        rackFiber: "10GbE/Fiber",
        snapshotSingular: "snapshot",
        snapshotPlural: "snapshots",
        pinOffline: "Offline (Local Mode)",
        pinLocked: "🔒 PIN Locked",
        pinUnlocked: "🔓 Unlocked (PIN Active)",
        pinReadOnly: "👁 Read-Only Default",
        pinOpen: "🔓 Open (No PIN)",
        authBtnLocked: "🔒 Locked",
        authBtnReadOnly: "👁 Read-Only",
        authBtnAdmin: "🔓 Admin",
        adminUnlockedBanner: "🔓 Admin mode unlocked",
        adminLockedBanner: "🔒 Admin session locked (Read-Only mode)",
        readOnlyEnabledBanner: "👁 Read-Only viewer mode enabled",
        adminEnabledBanner: "🔓 Admin edit mode enabled",
        wanLatDisabled: "WAN latency monitoring is disabled in Settings.",
        wanLatOneSample: "1 latency sample collected — click Refresh or wait ~60s for trend chart.",
        wanLatNoHistory: "No WAN latency history yet — click Refresh to run a quick burst probe.",
        uploadedUnit: "uploaded",
        nodesUnit: "nodes",
        linksUnit: "links",
        downloadBtn: "⬇ Download",
        restoreBtn: "↺ Restore",
        selectDeviceOpt: "Select device…",
        routerTelemetryTitle: "ASUS Router Telemetry",
        offlineSinceScan: "Offline Since Last Scan",
        connectionsLabel: "Connections",
        switchPatchPanel: "Switch Patch Panel",
        linksWord: "links",
        pinnedWord: "pinned",
        freeLower: "free",
        fullWord: "Full",
        usedWord: "used",
        cachedWord: "cached",
        noSnmpQueries: "No custom SNMP queries configured yet. Add one above (e.g., MikroTik CPU temp or switch OID).",
        noRouterOs: "No RouterOS devices added yet.",
        userWord: "User:",
        passwordSaved: "Password saved",
        noPassword: "No password",
        liveAsusEnabled: "Live ASUS API enabled",
        osScannerActive: "OS Scanner active (Router API not configured)",
        obBadge: "WELCOME TO LAN NOC",
        obTitle: "Set Up Your Network Map",
        obSubtitle: "Choose your language, theme, and how you want to start exploring your network.",
        obLangEn: "🇬🇧 English",
        obLangFi: "🇫🇮 Suomi",
        obThemeLabel: "Theme",
        obDetectedLabel: "Detected Local Network",
        obDemoTitle: "Load Sample Demo Network",
        obDemoDesc: "Explore a pre-built homelab topology with switches, PoE ports, Wi-Fi APs, NAS, and Zigbee devices — great for testing 3D Flyby, Lenses & Patch Panels.",
        obScanTitle: "Scan My Network Now",
        obScanDesc: "Create a clean map for your detected subnet and run an automatic OS discovery scan (ICMP + ARP / PowerShell / nmap) right away.",
        obBlankTitle: "Start with Blank Map",
        obBlankDesc: "Begin with just Internet (WAN) + Main Router and add or wire devices manually.",
        obApplying: "Setting up your workspace…",
        obScanning: "Scanning your local network…",
        obScanStage1: "Initializing clean topology…",
        obScanStage2: "Sweeping subnet (ICMP ping)…",
        obScanStage3: "Reading ARP / PowerShell / nmap neighbors…",
        obScanStage4: "Building device map…",
        obScanDone: "Scan complete! Opening map…",
        obErrorPrefix: "Setup failed: ",
        obTip: "Tip: Press W for Wallboard, F for 3D Flyby, or open ⚙️ Settings anytime to connect routers, switches, or smart-home hubs.",
        obDemoPill: "🎮 Demo Mode · Switch to Real Network / Setup",
        defaultRoomNetwork: "Network",
        promUrlCopied: "✓ Metrics URL copied to clipboard.",
        promCfgCopied: "✓ prometheus.yml scrape config copied to clipboard.",
        grafanaDownloaded: "✓ Downloaded lan-noc-grafana-dashboard.json.",
        clipboardErr: "Could not access clipboard.",
        noWebhookSaved: "No webhook URL saved yet.",
        webhookSavedHint: "Webhook URL saved ({masked} — leave blank to keep existing).",
        noAuthTokenSaved: "No auth / bot token saved yet.",
        authTokenSavedHint: "Auth / Bot token saved on server (leave blank to keep existing).",
        noPassSaved: "No password saved yet.",
        noArubaSwitches: "No Aruba switches added yet.",
        macKeySavedPh: "•••••••• (saved — leave blank to keep)",
        macKeyOptPh: "Optional — free v2 works without key",
        macKeySavedHint: "API key saved on server (leave blank to keep existing key, or enter a new one to replace it).",
        macKeyNoneHint: "No API key saved (using keyless maclookup.app v2).",
        haTokenSavedHint: "Long-Lived Access Token saved server-side (leave blank to keep).",
        haTokenNoneHint: "Paste a Home Assistant Long-Lived Access Token from your HA Profile page.",
        settingsSavedDocker: "Settings saved for Linux/Docker",
        portWord: "Port",
        editBtn: "🔗 Edit",
        downloadWord: "Download",
        uploadWord: "Upload",
        peakDown: "Peak ↓",
        avgDown: "Avg ↓",
        wiredLan: "Wired LAN",
        totalCpu: "Total CPU",
        uptimeWord: "Uptime",
        coreWord: "Core",
        memoryWord: "Memory",
        clientsLower: "clients",
        modelFw: "Model / FW",
        downstreamWord: "Downstream",
        upstreamWord: "Upstream",
        uncorrectablesWord: "Uncorrectables",
        chUnit: "ch",
        days7d: "7d:",
        evOffline: "OFFLINE",
        evCritical: "CRITICAL",
        evOnline: "ONLINE",
        evRoam: "ROAM",
        evNewMac: "NEW MAC",
        evSvcDown: "SVC DOWN",
        evWanDown: "WAN DOWN",
        evWanUp: "WAN UP",
        dirigeraTokenPh: "•••••••• (saved locally; leave blank or pair via button)",
        dirigeraTokenSaved: "Access token saved locally on server (hidden). Pair again or paste a token to replace.",
        notPaired: "Not Paired",
        pairedWord: "Paired",
        syncError: "Sync Error",
        reachableWord: "reachable",
        hueNoKeyHint: "No Philips Hue application key saved yet — press the round Link button on the Bridge and click Pair.",
        hueKeySavedHint: "Application key saved",
        hueLeaveBlankHint: "Leave blank to keep existing key.",
        dotConnected: "● Connected",
        dotDown: "● Down",
        dotDisconnected: "● Disconnected",
        dotOnline: "● Online",
        dotOfflineLastScan: "● Offline (Last Scan)",
        associatedWord: "associated",
        downloadMbps: "Download (Mbps)",
        uploadMbps: "Upload (Mbps)",
        loadWord: "Load",
        poolOnline: "ONLINE",
        poolDegraded: "DEGRADED",
        quickScanRunning: "Running quick LAN online/offline check (~2s)...",
        checkingBtn: "⏳ Checking...",
        newUnmappedSingular: "New Unmapped Device",
        newUnmappedPlural: "New Unmapped Devices",
        clearBtn: "Clear",
        addToMapBtn: "＋ Add to Map",
        dismissBtn: "Dismiss",
        privateRandMac: "Private / Randomized MAC",
        runSpeedtestBtn: "⚡ Run Speedtest",
        noIspSamples: "No ISP speedtest samples yet. Click ⚡ Run Speedtest.",
        samplesUnit: "sample(s)",
        svcUpWord: "up",
        svcDownWord: "down",
        svcWarnWord: "warn",
        zigbeePortalTitle: "📡 Zigbee Devices",
        matterPortalTitle: "🌐 Matter Devices",
        clickToOpenMap: "Click to open map",
        dayShort: "d",
        wpDragHint: "Drag AP / Mesh markers onto the floorplan (use 📏 Calibrate Scale in Edit for exact meters)",
        wpNoFp: "No floorplan uploaded yet — drag APs on grid or upload a floorplan in ⚙️ Settings",
        wpNoAps: "No Router or Access Point nodes found in topology.",
        wpCalibrated: "Calibrated",
        scanWord: "Scan",
        mapsWord: "Maps",
        zigbeeSubMapTitle: "📡 Zigbee Devices Sub-Map",
        matterSubMapTitle: "🌐 Matter Devices Sub-Map",
        flybyTitle: "LAN 3D Navigator",
        flybyHint: "WASD/Arrows: Fly · Q/E: Altitude · Drag: Look · Wheel: Zoom · Click: Focus Node · Esc: Exit",
        flybyJumpRoom: "🏠 Jump to Room…",
        flybyAutoOn: "🚀 Auto Flyby: ON",
        flybyAutoOff: "🚀 Auto Flyby: OFF",
        flybyResetCam: "🧭 Reset Cam",
        flybyExit: "✕ Exit 3D (Esc)",
        wanIspUplink: "WAN / ISP Uplink",
        syncingBtn: "⏳ Syncing...",
        asusQuerying: "Querying ASUS GT-AX6000 / AiMesh telemetry...",
        asusSynced: "📡 ASUS synced",
        roamedWord: "roamed",
        syncingSagBanner: "📶 Syncing Sagemcom Integration…",
        syncingSagMsg: "Syncing Sagemcom DOCSIS telemetry…",
        sagSynced: "Sagemcom synced",
        dirigeraSynced: "🏠 IKEA DIRIGERA synced",
        addedWord: "added",
        updatedWord: "updated",
        hueSyncPrefix: "⚠ Hue sync:",
        hueNotPairedErr: "Philips Hue Bridge not paired / configured (pair in Settings)",
        haSyncFailed: "HA sync failed:",
        haNotConfiguredErr: "Home Assistant host or Long-Lived Access Token is not configured",
        probingBtn: "⏳ Probing...",
        probingServices: "Probing homelab services (HTTP/TCP)...",
        probedWord: "🩺 Probed",
        servicesWord: "service(s) in",
        probeFailed: "Service probe failed",
        ssdpFound: "🔍 SSDP / UPnP scan found",
        ssdpEndpoints: "responding LAN endpoint(s)",
        ssdpFailed: "⚠ SSDP scan failed:",
        vpnNonePre: "🛡 VPN scan",
        vpnNonePost: "0 active WireGuard/Tailscale peers found",
        vpnPeersPost: "peer(s)",
        vpnFailed: "⚠ VPN sync failed:",
        metricsFetching: "⏳ Fetching…",
        metricsUpdated: "📈 Updated metrics for",
        hostsInWord: "host(s) in",
        metricsFailed: "⚠ Host metrics failed:",
        baselineComparing: "Comparing current topology against Golden Baseline…",
        baselineNone: "No Golden Baseline pinned yet. Click Pin Current as Baseline below.",
        baselineZeroDrift: "✅ Zero drift since baseline",
        testingBtn: "⏳ Testing…",
        savingBtn: "⏳ Saving…",
        testConnBtn: "🔌 Test Connection",
        saveBtn: "💾 Save",
        saveSettingsBtn: "💾 Save Settings",
        uploadingBtn: "⏳ Uploading…",
        cloudBackupBtn: "☁ Cloud Backup (Google Drive)",
        cloudBackupUploadBtn: "☁️ Upload Backup Now",
        connectedLabel: "Connected",
        configuredLabel: "Configured",
        configuredDockerLabel: "Configured (Docker sync)",
        disabledLabel: "Disabled",
        errorLabel: "Error",
        notConfiguredLabel: "Not Configured",
        pairedLabel: "Paired",
        notPairedLabel: "Not Paired",
        syncErrorLabel: "⚠ Sync Error",
        onlineWord: "online",
        uptimeWord: "uptime",
        reachableWord: "reachable",
        lowBatteryWord: "low battery",
        poolWord: "pool(s)",
        resultWord: "result(s)",
        deviceWord: "device(s)",
        apWord: "AP(s)",
        climateWord: "climate",
        entitiesWord: "entities",
        asusScannerSaved: "✓ ASUS & scanner settings saved.",
        asusDockerSaved: "✓ Settings saved to settings.json (live ASUS polling runs in Linux/Docker).",
        autoScanSaved: "✓ Auto-scan interval saved: every",
        autoScanDisabled: "✓ Background auto-scan disabled (manual scan only)",
        livePollSuffix: "live poll",
        connTestFailed: "Connection test failed",
        connFailedPrefix: "Connection failed",
        saveFailed: "Failed to save settings",
        creatingSnapshot: "Creating topology snapshot…",
        createdSnapshot: "✓ Created snapshot",
        integSaved: "✓ WAN monitor & wallboard settings saved.",
        autoBackupSaved: "✓ Auto-backup schedule saved.",
        prusaSaved: "✓ PrusaLink settings saved.",
        truenasSaved: "✓ TrueNAS settings saved.",
        windowsSaved: "✓ Windows Server settings saved.",
        enterWinIpFirst: "⚠ Enter a Windows IP or URL first.",
        alertsSaved: "✓ Webhook alert settings saved.",
        alertsTestFailed: "Test alert failed",
        macSaved: "✓ MAC Lookup settings saved.",
        macEnterPrompt: "Enter a MAC address or OUI prefix (e.g. 08:BF:B8:AA:BB:CC).",
        macEnrichedSummary: "✓ Enriched",
        macEnrichingMsg: "Enriching all devices with MAC addresses…",
        digestSentPrefix: "✓ Digest sent:",
        digestSummaryTitle: "LanMap Digest:",
        digestWanLatency: "WAN Latency:",
        digestLossWord: "loss",
        digestOfflineLabel: "Offline:",
        digestPoolWarnings: "Pool Warnings:",
        dnsSaved: "✓ DNS Guard settings saved.",
        dnsInvalidUrl: "⚠ Configure a valid Pi-hole or AdGuard Home URL (http://...)",
        gdriveSaved: "✓ Google Drive settings saved.",
        gdriveCleared: "✓ Google Drive credentials cleared.",
        gdriveConnected: "✓ Google Drive connected",
        gdriveUploaded: "✓ Uploaded to Google Drive",
        pinRemoveConfirm: "Remove the Admin PIN lock? Anyone with network access will be able to edit the topology unless Read-Only Default is enabled.",
        pinRemoved: "✓ Admin PIN removed.",
        pinSavedUnlocked: "✓ Admin PIN saved and session unlocked.",
        apiKeyCopyNow: "Copy your new API Key now (shown once):",
        apiKeyRevoked: "🗑 API Key revoked.",
        apiKeyActivePrefix: "🔑 Active API Key prefix: {prefix} (stored hashed on server)",
        fpNone: "None",
        fpHidden: "Hidden",
        fpActive: "Active",
        wbRotateBtn: "🔁 Rotate Views",
        wbViewLan: "🗺️ Main LAN Map",
        wbViewZigbee: "📡 Zigbee Sub-Map",
        wbViewMatter: "🔷 Matter Sub-Map",
        wbViewStats: "📊 Live Stats",
        wbViewRack: "🗄️ Rack View",
        wbViewIpam: "🔢 IPAM Subnet Grid",
        wbViewTable: "📋 Inventory Table",
        wbViewSmartHome: "🏠 Smart Home Devices",
        wbViewFlyby: "🛸 3D Flyby",
        scanUpdatedIn: "✓ Updated in {sec}s: {online} online, {offline} offline",
        cameOnline: "+{n} came online",
        wentOffline: "-{n} went offline",
        newDevicesFound: "🆕 {n} new device(s)",
        clientSingular: "client",
        clientPlural: "clients",
        onlineStatus: "Online",
        offlineStatus: "Offline",
        rowTestBtn: "🔌 Test",
        rowSyncBtn: "⚡ Sync",
        rowRosSyncBtn: "🛰 Sync",
        rowArubaSyncBtn: "🔷 Sync",
        rowSnmpTestBtn: "▶ Test",
        fullUpper: "FULL",
        sagTesting: "Testing Sagemcom /ws connection…",
        sagSaved: "Sagemcom F-3896 settings saved.",
        sagConnected: "Connected to",
        hueSaved: "Philips Hue settings saved.",
        hueConnected: "Connected to",
        iloSaved: "HP iLO settings saved.",
        iloHostRequired: "HP iLO host/IP is required",
        iloNotConfigured: "HP iLO not configured (enable and enter host/password in Settings)",
        swosSyncingAll: "Syncing all MikroTik SwOS switches…",
        swosSyncedWord: "Synced",
        swosSwitchWord: "SwOS switch(es) in",
        swosHostRequired: "Switch Host / IP is required.",
        rosSaved: "MikroTik RouterOS settings saved.",
        rosDisabled: "MikroTik RouterOS is disabled in Settings",
        rosHostRequired: "Host / IP is required.",
        nebulaSaved: "Zyxel Nebula settings saved.",
        nebulaKeyRequired: "Zyxel Nebula API key is required",
        nebulaNotConfigured: "Zyxel Nebula not configured (enable and enter API key + Org ID in Settings)",
        arubaSaved: "HP Aruba settings saved.",
        arubaDisabled: "HP Aruba Switch API is disabled in Settings",
        acSaved: "Aruba Central settings saved.",
        acTokenRequired: "Aruba Central Access Token (or OAuth2 refresh credentials) is required",
        homeySaved: "Homey settings saved.",
        homeyHostRequired: "Homey host/IP is required",
        homeyNotConfigured: "Homey not configured (enable and enter host + Bearer token in Settings)",
        homeyRemovedMap: "Removed {n} Homey sub-device(s) from map.",
        stSaved: "Speedtest Tracker settings saved.",
        stSyncedHist: "Synced {n} result(s) into ISP Speedtest History (latest ↓ {down} / ↑ {up} Mbps).",
        haSaved: "✓ Saved Home Assistant settings.",
        publishingHaSensors: "📡 Publishing LanMap sensors to Home Assistant…",
        publishedHaSensors: "📡 Published {n} LanMap sensor(s) to Home Assistant.",
        publishHaFailed: "Publish failed",
        snmpOidRequired: "OID is required.",
        snmpSaved: "SNMP settings & custom queries saved.",
        snmpPolling: "Polling SNMP devices…",
        snmpPolled: "Polled {n} device(s) in {ms}ms",
        snmpErrorsSuffix: "error(s)",
        snmpQueriesWord: "queries",
        snmpPolledWord: "polled",
        snmpSelectOrHost: "Select a device or enter a host/IP.",
        swosSwitchPlural: "switch(es)",
        upWord: "up",
        mergeKeepPrimary: "Keep Primary (stays on map)",
        mergeAbsorbHide: "Absorb & Hide (MAC/IP merged in)",
        mergeRoomLabel: "Room:",
        mergeVendorLabel: "Vendor:",
        mergeUnassigned: "Unassigned",
        mergeSimilarName: "Similar device name",
        baselineAuthReq: "Admin PIN or API Key required",
        invalidPin: "Invalid PIN",
        failedToFetch: "Network error: failed to reach server",
        discordUrlHttpErr: "Discord webhook URL must start with http:// or https://",
        gdriveNotConfiguredErr: "Google Drive not configured — add OAuth2 credentials in Settings → Google Drive.",
        gdriveClientIdRequired: "Enter and save your OAuth2 Client ID & Client Secret first (see Setup Guide).",
        copiedLabel: "Copied",
        winExHostPh: "Host / IP (e.g. 192.168.0.51)",
        winExUserPh: "Username",
        winExPassPh: "Password",
        winExPassSavedPh: "•••• (saved)",
        winExPortTitle: "SSH / Exporter Port",
        winExRemoveTitle: "Remove server",
        baselinePinnedAt: "Baseline pinned:",
        baselineMissingDev: "Missing Devices",
        baselineAddedDev: "Added Devices",
        baselineChangedDev: "Changed Devices",
        baselineMissingLink: "Missing Links",
        baselineAddedLink: "Added Links",
        baselinePinnedBanner: "📌 Pinned Golden Baseline",
        baselineSaveFailed: "⚠ Baseline save failed:",
        allSitesPrefix: "All Sites",
        siteLabel: "Site",
        ipv6Addresses: "IPv6 Addresses",
        noIpv6Assigned: "No IPv6 addresses assigned to devices yet. Edit any device in the Inspector to add IPv6 addresses.",
        noNetworksConfigured: "No custom networks defined yet. Auto-detected /24 subnets still appear in IPAM.",
        noIpamMatch: "No IP addresses match the selected IPAM filter.",
        portAccessOpt: "Access",
        portTrunkOpt: "Trunk",
        portVlanPh: "VLAN ID (e.g. 10 or 1,10,20)",
        lldpSummary: "🔗 LLDP/CDP",
        hostsWord: "hosts",
        neighborsWord: "neighbors",
        createdWord: "created",
        confirmedWord: "confirmed",
        noServiceHistory: "Run 🩺 Probe Services to record service latency & TLS expiry.",
        noAlertsHistory: "No webhook alerts recorded yet.",
        sentWord: "Sent",
        failedWord: "Failed",
        ackedWord: "Acked",
        ackBtn: "Ack",
        noDomainsCerts: "No domains or SSL certificates tracked yet. Add one above.",
        noVpnInventory: "No WireGuard, Tailscale, or Site-to-Site VPN peers detected yet.",
        reportsSaved: "✓ Report settings saved.",
        sendingReport: "⏳ Sending report…",
        reportSent: "✓ Report sent.",
        starLayoutBanner: "⭐ Applied Star / Radial layout (Ctrl+Z to undo)",
        routerApiNotConfigured: "Router telemetry paused (not configured)",
        hudSetupBtn: "Setup",
        waitingRouterTelemetry: "Waiting for router telemetry…"
      },
      textMap: {},
      hintMap: {}
    },
    fi: {
      ids: {
        "tab-map": "Kartta",
        "tab-table": "Taulukko",
        "tab-rack": "🗄 Räkki",
        "tab-ipam": "🔢 IPAM",
        "tab-zigbee": "📡 Zigbee",
        "tab-stats": "📊 Tilastot",
        "tab-settings": "⚙️ Asetukset",
        "btn-quick-scan": "🔄 Skannaa",
        "btn-fit": "⛶ Sovita",
        "btn-reset-view": "↺ Oletusnäkymä",
        "btn-save-default-view": "📌 Tallenna oletukseksi",
        "btn-hide-inspector": "✕ Piilota",
        "btn-help-menu": "❓ Ohje",
        "btn-apps-menu": "🚀 Sovellukset ▾",
        "btn-toggle-wifi": "Piilota Wi-Fi / Vahvistamattomat",
        "btn-show-zigbee-inline": "📡 Näytä Zigbee LAN-kartalla",
        "btn-zones": "🏠 Huonevyöhykkeet",
        "btn-compact": "▤ Tiiviit kortit",
        "btn-anim-flow": "〰 Liikennevirta",
        "btn-minimap": "🗺 Pikkukartta",
        "btn-ap-rings": "📶 AP-kehät",
        "btn-wifi-planner": "📡 Wi-Fi-pohjapiirros",
        "btn-replay-toggle": "⏮ Toisto",
        "btn-wallboard": "📺 Seinänäyttö",
        "btn-flyby-3d": "🛸 3D-lento",
        "btn-exit-submap": "← Takaisin pääkarttaan",
        "btn-restore-layout": "↩ Palauta asettelu",
        "btn-add-switch": "＋ Lisää laite",
        "btn-connect": "🔗 Yhdistä",
        "btn-box-select": "⬚ Valitse alue",
        "btn-draw-wall": "🧱 Piirrä seinä",
        "btn-clear-walls": "🧹 Tyhjennä seinät",
        "btn-fp-calibrate": "📏 Kalibroi mittakaava",
        "btn-asus-sync": "📡 Synkronoi ASUS",
        "btn-sagemcom-toolbar-sync": "📶 Synkronoi Sagemcom",
        "btn-dirigera-toolbar-sync": "🏠 Synkronoi IKEA",
        "btn-hue-toolbar-sync": "💡 Synkronoi Hue",
        "btn-ha-toolbar-sync": "🏡 Synkronoi Home Assistant",
        "btn-service-check": "🩺 Tarkista palvelut",
        "btn-node-metrics": "📈 Palvelintiedot",
        "btn-discover-ssdp": "🔍 SSDP / UPnP",
        "btn-lldp-discover": "🔗 LLDP / CDP -johdotus",
        "btn-vpn-sync": "🛡 VPN-yhteydet",
        "btn-undo": "↩ Kumoa",
        "btn-redo": "↪ Tee uudelleen",
        "btn-health-report": "📄 Kuntoraportti",
        "btn-print-labels": "🏷 Tulosta kaapelitarrat",
        "btn-export-svg": "🖼 Vie SVG",
        "btn-export-png": "📸 Vie PNG",
        "btn-export": "⬇ Lataa JSON",
        "btn-export-csv": "📄 Vie CSV",
        "btn-export-md": "📝 Vie Markdown",
        "btn-export-bundle": "📦 Vie paketti (.zip)",
        "btn-import": "⬆ Tuo JSON",
        "btn-import-bundle": "📥 Tuo paketti (.zip)",
        "btn-reset": "↺ Palauta paikalliset muutokset",
        "btn-baseline-diff": "📏 Peruslinjavertailu",
        "btn-toggle-legend": "Selite ▾",
        "btn-zigbee-tab-open-submap": "🗺 Avaa Zigbee-alikartta",
        "btn-matter-tab-open-submap": "🌐 Avaa Matter-alikartta",
        "btn-save-bookmark": "+ Tallenna näkymä",
        "btn-stats-reset-order": "↺ Palauta järjestys",
        "btn-refresh-dns": "🔄 Päivitä",
        "btn-close-help-guide": "Sulje",
        "btn-wb-tour": "🔄 Automaattikierros",
        "btn-wb-mapcycle": "🔁 LAN/Zigbee/Matter",
        "btn-exit-wallboard": "✕ Poistu seinänäytöstä (Esc)",
        "btn-replay-play": "▶ Toista",
        "btn-clear-focus": "✕ Tyhjennä",
        "stats-empty-msg": "Ei näytettävää vielä! Ota integraatioita käyttöön asetuksissa!"
      },
      searchPlaceholder: "Hae IP, MAC, valmistaja, nimi...",
      menus: {
        view: "👁 Näkymä ▾",
        sync: "📡 Synkronoi ▾",
        edit: "🛠 Muokkaa ▾",
        export: "⬇ Vie ▾"
      },
      viewLabels: ["Linssi", "Reititys", "Teema"],
      editLayoutLabel: "Asettelu",
      liveHudTitle: "📡 Reaaliaikainen telemetria",
      categories: {
        all: "Kaikki kategoriat",
        infra: "Verkko & Kytkimet",
        compute: "Palvelimet, PC:t & Klusteri",
        media: "Media & Pelaaminen",
        google: "Google / Nest",
        iot: "Älykoti / IoT",
        unknown: "Tuntemattomat laitteet"
      },
      statusFilter: {
        all: "Kaikki tilat",
        online: "Vain verkossa",
        offline: "Offline skannauksessa"
      },
      lens: {
        normal: "👁 Normaali",
        wifi: "📶 Wi-Fi-lämpökartta",
        speed: "⚡ Nopeustasot",
        vlan: "🏷 VLANit",
        battery: "🔋 Akku & Mesh"
      },
      route: {
        bezier: "〰 Kaareva",
        ortho: "📐 90° Kulma",
        straight: "📏 Suora"
      },
      layoutOpts: {
        "": "🧭 Automaattiasettelu…",
        tree: "🌳 Hierarkiapuu",
        star: "⭐ Tähti / Säde",
        "room-grid": "🏠 Huoneruudukko",
        "floorplan-rooms": "📐 Järjestä huoneet + sovita pohjapiirros"
      },
      theme: {
        charcoal: "🌑 Tumma (Hiili)",
        navy: "🌌 Tumma (Laivasto)",
        light: "☀️ Vaalea"
      },
      ipamFilter: {
        all: "Kaikki osoitteet (.1–.254)",
        used: "Vain varatut / aktiiviset",
        free: "Vain vapaat IP:t",
        offline: "Vain offline",
        conflicts: "Vain ristiriidat",
        dhcp: "Kartoittamattomat / DHCP"
      },
      tableHeaders: ["Laite", "Huone", "IP-osoite", "MAC", "Ylälinkki / Yhteys", "Tila", "Pikakäyttö"],
      zigbeeHeaders: ["Laite", "Protokolla / Keskitin", "Huone", "Tila", "Akku", "Tila / Tiedot", "Toiminto"],
      settingsSubtabs: {
        general: "⚙️ Yleiset & Näyttö",
        network: "🌐 Reitittimet, Modeemit & ISP",
        switches: "🔌 Kytkimet & SNMP",
        servers: "🖥️ Palvelimet & Kotilabra",
        smarthome: "🏠 Älykoti",
        backups: "🔔 Varmuuskopiot & Hälytykset",
        security: "🔐 Tietoturva & Pääsy",
        about: "ℹ️ Tietoja",
        all: "📋 Näytä kaikki"
      },
      ui: {
        topologyOverview: "Verkon yleiskatsaus",
        showPanel: "◧ Näytä paneeli",
        hidePanel: "◧ Piilota paneeli",
        saved: "💾 Tallennettu",
        saveDirty: "💾 Tallenna*",
        onlyRoom: "🎯 Vain huone",
        online: "Verkossa",
        offline: "Offline",
        layer2: "Taso 2",
        webUi: "Web-käyttöliittymä",
        metrics: "Mittarit",
        inspect: "Tarkastele",
        allRoomsPrefix: "Kaikki huoneet",
        allFloorsPrefix: "Kaikki kerrokset / rak.",
        free: "Vapaa",
        used: "Käytössä",
        conflicts: "Ristiriidat",
        unmapped: "Kartoittamattomat",
        staticDhcp: "Kiinteä DHCP",
        dhcpPool: "ASUS DHCP-alue",
        otherSubnets: "Muut aliverkot",
        loading: "Ladataan…",
        devices: "laitetta",
        device: "laite",
        onlineLower: "verkossa",
        offlineLower: "offline",
        unknown: "Tuntematon",
        editDevice: "Muokkaa laitetta",
        editConnection: "Muokkaa yhteyttä",
        download: "Lataus ↓",
        upload: "Lähetys ↑",
        paused: "Keskeytetty",
        upPrefix: "Käynnissä ",
        nodesLabel: "Laitteet:",
        linksLabel: "Linkit:",
        unapproved: "hyväksymätöntä",
        zigbeeMap: "📡 Zigbee-kartta",
        onlyRoomOn: "🎯 Vain huone: PÄÄLLÄ",
        saveView: "+ Tallenna näkymä",
        bmFullMap: "Koko kartta",
        noCustomIcons: "Mukautettuja kuvakkeita ei ole vielä ladattu. Klikkaa ⬆ Lataa mukautettu kuvake tai lataa suoraan laitteen tarkastajasta.",
        noMergedDevices: "Ei yhdistettyjä laitteita vielä. Yhdistetyt laitteet säilyttävät alkuperäisen korttikuvansa ja linkkinsä täällä, jotta voit purkaa yhdistämisen milloin tahansa.",
        noDuplicatesFound: "Samankaltaisia kaksoiskappaleita ei havaittu juuri nyt. Käytä manuaalista yhdistämistä alla.",
        noDuplicatesBadge: "Ei kaksoiskappaleita",
        suggestedSuffix: "ehdotettu",
        resetIgnored: "↺ Nollaa ohitetut",
        reviewMerge: "🔀 Tarkista & yhdistä",
        ignoreBtn: "✕ Ohita",
        nameSimilarity: "Nimien samankaltaisuus",
        keepsPrefix: "Säilyttää",
        asPrimarySuffix: "ensisijaisena",
        selectPrimary: "-- Valitse ensisijainen laite (säilytetään) --",
        selectSecondary: "-- Valitse toissijainen laite (yhdistetään ensisijaiseen) --",
        unmergeBtn: "↩ Pura yhdistäminen",
        savedLeaveBlankPh: "•••••••• (tallennettu — jätä tyhjäksi säilyttääksesi)",
        prusaKeySaved: "PrusaLink API-avain tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen).",
        noPrusaKey: "PrusaLink API-avainta ei ole vielä tallennettu.",
        truenasKeySaved: "TrueNAS API-tunnus tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen).",
        noTruenasKey: "TrueNAS API-tunnusta ei ole vielä tallennettu.",
        winPassSaved: "Windows-salasana tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi).",
        noWinPass: "Windows-salasanaa ei ole vielä tallennettu.",
        winSshPassPh: "Windows SSH-salasana",
        asusPassSaved: "Salasana on tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen tai syötä uusi).",
        notConfigured: "Ei määritetty",
        disabled: "Pois käytöstä",
        configured: "Määritetty",
        connected: "Yhdistetty",
        rackChassis: "laitetta",
        rackPortsUsed: "porttia käytössä",
        rackPorts: "porttia",
        rackFiber: "10GbE/Kuitu",
        snapshotSingular: "tilannevedos",
        snapshotPlural: "tilannevedosta",
        pinOffline: "Offline (paikallinen tila)",
        pinLocked: "🔒 PIN lukittu",
        pinUnlocked: "🔓 Avattu (PIN käytössä)",
        pinReadOnly: "👁 Vain luku (oletus)",
        pinOpen: "🔓 Avoin (ei PINiä)",
        authBtnLocked: "🔒 Lukittu",
        authBtnReadOnly: "👁 Vain luku",
        authBtnAdmin: "🔓 Ylläpito",
        adminUnlockedBanner: "🔓 Ylläpitotila avattu",
        adminLockedBanner: "🔒 Ylläpitoistunto lukittu (vain luku)",
        readOnlyEnabledBanner: "👁 Vain luku -tila käytössä",
        adminEnabledBanner: "🔓 Ylläpidon muokkaustila käytössä",
        wanLatDisabled: "WAN-viiveen seuranta on pois käytöstä asetuksissa.",
        wanLatOneSample: "1 viivenäyte kerätty — klikkaa Päivitä tai odota ~60s trendikaaviota varten.",
        wanLatNoHistory: "Ei WAN-viivehistoriaa vielä — klikkaa Päivitä ajaaksesi pikamittauksen.",
        uploadedUnit: "ladattu",
        nodesUnit: "laitetta",
        linksUnit: "linkkiä",
        downloadBtn: "⬇ Lataa",
        restoreBtn: "↺ Palauta",
        selectDeviceOpt: "Valitse laite…",
        routerTelemetryTitle: "ASUS-reitittimen telemetria",
        offlineSinceScan: "Offline viime skannauksesta",
        connectionsLabel: "Yhteydet",
        switchPatchPanel: "Kytkimen kytkentäpaneeli",
        linksWord: "linkkiä",
        pinnedWord: "kiinnitetty",
        freeLower: "vapaana",
        fullWord: "Täysi",
        usedWord: "käytössä",
        cachedWord: "välimuistissa",
        noSnmpQueries: "Mukautettuja SNMP-kyselyitä ei ole vielä määritetty. Lisää yksi yllä (esim. MikroTik CPU-lämpö tai kytkimen OID).",
        noRouterOs: "RouterOS-laitteita ei ole vielä lisätty.",
        userWord: "Käyttäjä:",
        passwordSaved: "Salasana tallennettu",
        noPassword: "Ei salasanaa",
        liveAsusEnabled: "Live ASUS API käytössä",
        osScannerActive: "Käyttöjärjestelmäskanneri käytössä (reitittimen API:a ei määritetty)",
        obBadge: "TERVETULOA LAN NOC -SOVELLUKSEEN",
        obTitle: "Määritä verkkokarttasi",
        obSubtitle: "Valitse kieli, teema ja miten haluat aloittaa verkon tutkimisen.",
        obLangEn: "🇬🇧 English",
        obLangFi: "🇫🇮 Suomi",
        obThemeLabel: "Teema",
        obDetectedLabel: "Havaittu lähiverkko",
        obDemoTitle: "Lataa esimerkkiverkko (Demo)",
        obDemoDesc: "Tutki valmista kotilaboratorioverkkoa kytkimineen, PoE-portteineen, Wi-Fi-tukiasemineen ja Zigbee-laitteineen — loistava 3D-lennon, linssien ja kytkentäpaneelien testaukseen.",
        obScanTitle: "Skannaa oma verkkoni nyt",
        obScanDesc: "Luo puhdas kartta havaitulle aliverkollesi ja suorita automaattinen lähiverkkoskannaus (ICMP + ARP / PowerShell / nmap) heti.",
        obBlankTitle: "Aloita tyhjällä kartalla",
        obBlankDesc: "Aloita pelkällä Internet (WAN) + Pääreititin -rakenteella ja lisää laitteet käsin.",
        obApplying: "Valmistellaan työtilaa…",
        obScanning: "Skannataan lähiverkkoa…",
        obScanStage1: "Alustetaan puhdasta topologiaa…",
        obScanStage2: "Skannataan aliverkkoa (ICMP ping)…",
        obScanStage3: "Luetaan ARP / PowerShell / nmap -naapureita…",
        obScanStage4: "Rakennetaan laitekarttaa…",
        obScanDone: "Skannaus valmis! Avataan karttaa…",
        obErrorPrefix: "Käyttöönotto epäonnistui: ",
        obTip: "Vinkki: Paina W avataksesi seinänäytön, F käynnistääksesi 3D-lennon tai avaa ⚙️ Asetukset yhdistääksesi reitittimet ja älykotilaitteet.",
        obDemoPill: "🎮 Demotila · Vaihda oikeaan verkkoon / Käyttöönotto",
        defaultRoomNetwork: "Verkko",
        promUrlCopied: "✓ Metriikka-URL kopioitu leikepöydälle.",
        promCfgCopied: "✓ prometheus.yml-konfiguraatio kopioitu leikepöydälle.",
        grafanaDownloaded: "✓ Ladattiin lan-noc-grafana-dashboard.json.",
        clipboardErr: "Leikepöytään ei saatu yhteyttä.",
        noWebhookSaved: "Webhook-URL:ää ei ole vielä tallennettu.",
        webhookSavedHint: "Webhook-URL tallennettu ({masked} — jätä tyhjäksi säilyttääksesi nykyisen).",
        noAuthTokenSaved: "Todennus- / Bot-tunnusta ei ole vielä tallennettu.",
        authTokenSavedHint: "Todennus- / Bot-tunnus tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen).",
        noPassSaved: "Salasanaa ei ole vielä tallennettu.",
        noArubaSwitches: "Aruba-kytkimiä ei ole vielä lisätty.",
        macKeySavedPh: "•••••••• (tallennettu — jätä tyhjäksi säilyttääksesi)",
        macKeyOptPh: "Valinnainen — ilmainen v2 toimii ilman avainta",
        macKeySavedHint: "API-avain tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen tai syötä uusi).",
        macKeyNoneHint: "API-avainta ei ole tallennettu (käytetään avaimetonta maclookup.app v2 -rajapintaa).",
        haTokenSavedHint: "Pitkäikäinen käyttövaltuus (Long-Lived Access Token) tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi).",
        haTokenNoneHint: "Liitä Home Assistantin pitkäikäinen käyttövaltuus (Long-Lived Access Token) HA-profiilisivultasi.",
        settingsSavedDocker: "Asetukset tallennettu Linux/Dockerille",
        portWord: "Portti",
        editBtn: "🔗 Muokkaa",
        downloadWord: "Lataus",
        uploadWord: "Lähetys",
        peakDown: "Huippu ↓",
        avgDown: "Keskiarvo ↓",
        wiredLan: "Kaapeli (LAN)",
        totalCpu: "CPU yhteensä",
        uptimeWord: "Käyntiaika",
        coreWord: "Ydin",
        memoryWord: "Muisti",
        clientsLower: "asiakasta",
        modelFw: "Malli / FW",
        downstreamWord: "Latauskanavat",
        upstreamWord: "Lähetyskanavat",
        uncorrectablesWord: "Korjaamattomat",
        chUnit: "kan.",
        days7d: "7vrk:",
        evOffline: "OFFLINE",
        evCritical: "KRIITTINEN",
        evOnline: "VERKOSSA",
        evRoam: "SIIRTYMÄ",
        evNewMac: "UUSI MAC",
        evSvcDown: "PALVELU ALAS",
        evWanDown: "WAN POIKKI",
        evWanUp: "WAN PÄÄLLÄ",
        dirigeraTokenPh: "•••••••• (tallennettu paikallisesti; jätä tyhjäksi tai parita painikkeella)",
        dirigeraTokenSaved: "Käyttövaltuus tallennettu paikallisesti palvelimelle (piilotettu). Parita uudelleen tai liitä tunnus korvataksesi.",
        notPaired: "Ei paritettu",
        pairedWord: "Paritettu",
        syncError: "Synkronointivirhe",
        reachableWord: "tavoitettavissa",
        hueNoKeyHint: "Philips Hue -sovellusavainta ei ole vielä tallennettu — paina sillan pyöreää Link-painiketta ja klikkaa Parita.",
        hueKeySavedHint: "Sovellusavain tallennettu",
        hueLeaveBlankHint: "Jätä tyhjäksi säilyttääksesi nykyisen avaimen.",
        dotConnected: "● Yhdistetty",
        dotDown: "● Poikki",
        dotDisconnected: "● Ei yhteyttä",
        dotOnline: "● Verkossa",
        dotOfflineLastScan: "● Offline (viime skannaus)",
        associatedWord: "yhdistettyä",
        downloadMbps: "Lataus (Mbps)",
        uploadMbps: "Lähetys (Mbps)",
        loadWord: "Kuorma",
        poolOnline: "VERKOSSA",
        poolDegraded: "HEIKENTYNYT",
        quickScanRunning: "Suoritetaan nopea LAN-tilatarkistus (~2s)...",
        checkingBtn: "⏳ Tarkistetaan...",
        newUnmappedSingular: "uusi kartoittamaton laite",
        newUnmappedPlural: "uutta kartoittamatonta laitetta",
        clearBtn: "Tyhjennä",
        addToMapBtn: "＋ Lisää kartalle",
        dismissBtn: "Ohita",
        privateRandMac: "Yksityinen / satunnainen MAC",
        runSpeedtestBtn: "⚡ Aja nopeustesti",
        noIspSamples: "Ei ISP-nopeustestinäytteitä vielä. Klikkaa ⚡ Aja nopeustesti.",
        samplesUnit: "näytettä",
        svcUpWord: "päällä",
        svcDownWord: "alhaalla",
        svcWarnWord: "varo",
        zigbeePortalTitle: "📡 Zigbee-laitteet",
        matterPortalTitle: "🌐 Matter-laitteet",
        clickToOpenMap: "Klikkaa avataksesi kartan",
        dayShort: "pv",
        wpDragHint: "Vedä tukiasema- / Mesh-merkit pohjapiirrokseen (käytä 📏 Kalibroi mittakaava Muokkaa-valikossa tarkkoja metrejä varten)",
        wpNoFp: "Pohjapiirrosta ei ole vielä ladattu — vedä tukiasemia ruudukkoon tai lataa pohjapiirros ⚙️ Asetuksissa",
        wpNoAps: "Topologiasta ei löytynyt reititin- tai tukiasemalaitteita.",
        wpCalibrated: "Kalibroitu",
        scanWord: "Skannaus",
        mapsWord: "Kartat",
        zigbeeSubMapTitle: "📡 Zigbee-laitteiden alikartta",
        matterSubMapTitle: "🌐 Matter-laitteiden alikartta",
        flybyTitle: "LAN 3D-navigaattori",
        flybyHint: "WASD/Nuolet: Lennä · Q/E: Korkeus · Vedä: Katso · Rulla: Zoom · Klikkaa: Tarkenna · Esc: Poistu",
        flybyJumpRoom: "🏠 Hyppää huoneeseen…",
        flybyAutoOn: "🚀 Automaattilento: PÄÄLLÄ",
        flybyAutoOff: "🚀 Automaattilento: POIS",
        flybyResetCam: "🧭 Nollaa kamera",
        flybyExit: "✕ Poistu 3D (Esc)",
        wanIspUplink: "WAN / Operaattorin ylälinkki",
        syncingBtn: "⏳ Synkronoidaan...",
        asusQuerying: "Haetaan ASUS GT-AX6000 / AiMesh -telemetriaa...",
        asusSynced: "📡 ASUS synkronoitu",
        roamedWord: "siirtyi",
        syncingSagBanner: "📶 Synkronoidaan Sagemcom-integraatiota…",
        syncingSagMsg: "Synkronoidaan Sagemcom DOCSIS -telemetriaa…",
        sagSynced: "Sagemcom synkronoitu",
        dirigeraSynced: "🏠 IKEA DIRIGERA synkronoitu",
        addedWord: "lisätty",
        updatedWord: "päivitetty",
        hueSyncPrefix: "⚠ Hue-synkronointi:",
        hueNotPairedErr: "Philips Hue -siltaa ei ole paritettu / määritetty (parita Asetuksissa)",
        haSyncFailed: "HA-synkronointi epäonnistui:",
        haNotConfiguredErr: "Home Assistant -isäntää tai pitkäikäistä käyttövaltuutta ei ole määritetty",
        probingBtn: "⏳ Tutkitaan...",
        probingServices: "Tutkitaan kotilabran palveluita (HTTP/TCP)...",
        probedWord: "🩺 Tutkittu",
        servicesWord: "palvelua ajassa",
        probeFailed: "Palvelutarkistus epäonnistui",
        ssdpFound: "🔍 SSDP / UPnP -skannaus löysi",
        ssdpEndpoints: "vastaavaa LAN-päätepistettä",
        ssdpFailed: "⚠ SSDP-skannaus epäonnistui:",
        vpnNonePre: "🛡 VPN-skannaus",
        vpnNonePost: "0 aktiivista WireGuard/Tailscale-vertaista",
        vpnPeersPost: "vertaista",
        vpnFailed: "⚠ VPN-synkronointi epäonnistui:",
        metricsFetching: "⏳ Haetaan…",
        metricsUpdated: "📈 Päivitettiin mittarit",
        hostsInWord: "isännälle ajassa",
        metricsFailed: "⚠ Laitemittarien haku epäonnistui:",
        baselineComparing: "Verrataan nykyistä topologiaa peruslinjaan…",
        baselineNone: "Peruslinjaa ei ole vielä kiinnitetty. Klikkaa Kiinnitä nykyinen peruslinjaksi alla.",
        baselineZeroDrift: "✅ Ei poikkeamaa peruslinjasta",
        testingBtn: "⏳ Testataan…",
        savingBtn: "⏳ Tallennetaan…",
        testConnBtn: "🔌 Testaa yhteys",
        saveBtn: "💾 Tallenna",
        saveSettingsBtn: "💾 Tallenna asetukset",
        uploadingBtn: "⏳ Lähetetään…",
        cloudBackupBtn: "☁ Pilvivarmuuskopio (Google Drive)",
        cloudBackupUploadBtn: "☁️ Lähetä varmuuskopio nyt",
        connectedLabel: "Yhdistetty",
        configuredLabel: "Määritetty",
        configuredDockerLabel: "Määritetty (Docker-synkronointi)",
        disabledLabel: "Pois käytöstä",
        errorLabel: "Virhe",
        notConfiguredLabel: "Ei määritetty",
        pairedLabel: "Paritettu",
        notPairedLabel: "Ei paritettu",
        syncErrorLabel: "⚠ Synkronointivirhe",
        onlineWord: "linjoilla",
        uptimeWord: "käyttöaika",
        reachableWord: "tavoitettavissa",
        lowBatteryWord: "alhainen akku",
        poolWord: "tallennusvaranto(a)",
        resultWord: "tulos(ta)",
        deviceWord: "laite(tta)",
        apWord: "tukiasema(a)",
        climateWord: "termostaatti",
        entitiesWord: "kohdetta",
        asusScannerSaved: "✓ ASUS- ja skanneriasetukset tallennettu.",
        asusDockerSaved: "✓ Asetukset tallennettu settings.json-tiedostoon (ASUS-pollaus toimii Linux/Dockerissa).",
        autoScanSaved: "✓ Automaattiskannaus tallennettu: joka",
        autoScanDisabled: "✓ Taustaskannaus poistettu käytöstä (vain manuaalinen skannaus)",
        livePollSuffix: "live-pollaus",
        connTestFailed: "Yhteystesti epäonnistui",
        connFailedPrefix: "Yhteys epäonnistui",
        saveFailed: "Asetusten tallennus epäonnistui",
        creatingSnapshot: "Luodaan topologian tilannevedosta…",
        createdSnapshot: "✓ Luotu tilannevedos",
        integSaved: "✓ WAN-valvonnan & seinänäytön asetukset tallennettu.",
        autoBackupSaved: "✓ Automaattivarmuuskopioinnin aikataulu tallennettu.",
        prusaSaved: "✓ PrusaLink-asetukset tallennettu.",
        truenasSaved: "✓ TrueNAS-asetukset tallennettu.",
        windowsSaved: "✓ Windows Server -asetukset tallennettu.",
        enterWinIpFirst: "⚠ Syötä Windows-palvelimen IP tai URL ensin.",
        alertsSaved: "✓ Webhook-hälytysasetukset tallennettu.",
        alertsTestFailed: "Testihälytys epäonnistui",
        macSaved: "✓ MAC-hakuasetukset tallennettu.",
        macEnterPrompt: "Syötä MAC-osoite tai OUI-etuliite (esim. 08:BF:B8:AA:BB:CC).",
        macEnrichedSummary: "✓ Rikastettu",
        macEnrichingMsg: "Rikastetaan kaikki laitteet MAC-osoitteilla…",
        digestSentPrefix: "✓ Yhteenveto lähetetty:",
        digestSummaryTitle: "LanMap-yhteenveto:",
        digestWanLatency: "WAN-viive:",
        digestLossWord: "häviö",
        digestOfflineLabel: "Poissa verkosta:",
        digestPoolWarnings: "Varantovaroitukset:",
        dnsSaved: "✓ DNS Guard -asetukset tallennettu.",
        dnsInvalidUrl: "⚠ Määritä kelvollinen Pi-hole- tai AdGuard Home -URL (http://...)",
        gdriveSaved: "✓ Google Drive -asetukset tallennettu.",
        gdriveCleared: "✓ Google Drive -tunnukset poistettu.",
        gdriveConnected: "✓ Google Drive yhdistetty",
        gdriveUploaded: "✓ Lähetetty Google Driveen",
        pinRemoveConfirm: "Poistetaanko Admin-PIN-lukitus? Kuka tahansa verkkoon pääsevä voi muokata topologiaa, ellei Vain luku -oletus ole käytössä.",
        pinRemoved: "✓ Admin-PIN poistettu.",
        pinSavedUnlocked: "✓ Admin-PIN tallennettu ja istunto avattu.",
        apiKeyCopyNow: "Kopioi uusi API-avain nyt (näytetään vain kerran):",
        apiKeyRevoked: "🗑 API-avain kumottu.",
        apiKeyActivePrefix: "🔑 Aktiivisen API-avaimen etuliite: {prefix} (tallennettu tiivisteenä palvelimelle)",
        fpNone: "Ei mitään",
        fpHidden: "Piilotettu",
        fpActive: "Aktiivinen",
        wbRotateBtn: "🔁 Kierrätä näkymiä",
        wbViewLan: "🗺️ Pää-LAN-kartta",
        wbViewZigbee: "📡 Zigbee-alikartta",
        wbViewMatter: "🔷 Matter-alikartta",
        wbViewStats: "📊 Reaaliaikatilastot",
        wbViewRack: "🗄️ Räkkikuvaus",
        wbViewIpam: "🔢 IPAM-aliverkkoruudukko",
        wbViewTable: "📋 Laitetaulukko",
        wbViewSmartHome: "🏠 Älykotilaitteet",
        wbViewFlyby: "🛸 3D-lento",
        scanUpdatedIn: "✓ Päivitetty ajassa {sec}s: {online} linjoilla, {offline} offline",
        cameOnline: "+{n} tuli linjoille",
        wentOffline: "-{n} siirtyi offline-tilaan",
        newDevicesFound: "🆕 {n} uutta laitetta",
        clientSingular: "asiakas",
        clientPlural: "asiakasta",
        onlineStatus: "Linjoilla",
        offlineStatus: "Offline",
        rowTestBtn: "🔌 Testaa",
        rowSyncBtn: "⚡ Synkronoi",
        rowRosSyncBtn: "🛰 Synkronoi",
        rowArubaSyncBtn: "🔷 Synkronoi",
        rowSnmpTestBtn: "▶ Testaa",
        fullUpper: "TÄYNNÄ",
        sagTesting: "Testataan Sagemcom /ws -yhteyttä…",
        sagSaved: "Sagemcom F-3896 -asetukset tallennettu.",
        sagConnected: "Yhdistetty laitteeseen",
        hueSaved: "Philips Hue -asetukset tallennettu.",
        hueConnected: "Yhdistetty:",
        iloSaved: "HP iLO -asetukset tallennettu.",
        iloHostRequired: "HP iLO -isäntä/IP vaaditaan",
        iloNotConfigured: "HP iLO ei ole määritetty (ota käyttöön ja syötä isäntä/salasana Asetuksissa)",
        swosSyncingAll: "Synkronoidaan kaikki MikroTik SwOS -kytkimet…",
        swosSyncedWord: "Synkronoitu",
        swosSwitchWord: "SwOS-kytkintä ajassa",
        swosHostRequired: "Kytkimen isäntä / IP vaaditaan.",
        rosSaved: "MikroTik RouterOS -asetukset tallennettu.",
        rosDisabled: "MikroTik RouterOS on poistettu käytöstä Asetuksissa",
        rosHostRequired: "Isäntä / IP vaaditaan.",
        nebulaSaved: "Zyxel Nebula -asetukset tallennettu.",
        nebulaKeyRequired: "Zyxel Nebula API-avain vaaditaan",
        nebulaNotConfigured: "Zyxel Nebula ei ole määritetty (ota käyttöön ja syötä API-avain + Org ID Asetuksissa)",
        arubaSaved: "HP Aruba -asetukset tallennettu.",
        arubaDisabled: "HP Aruba Switch API on poistettu käytöstä Asetuksissa",
        acSaved: "Aruba Central -asetukset tallennettu.",
        acTokenRequired: "Aruba Central -käyttövaltuus (tai OAuth2-päivitystunnukset) vaaditaan",
        homeySaved: "Homey-asetukset tallennettu.",
        homeyHostRequired: "Homey-isäntä/IP vaaditaan",
        homeyNotConfigured: "Homey ei ole määritetty (ota käyttöön ja syötä isäntä + Bearer-tunnus Asetuksissa)",
        homeyRemovedMap: "Poistettu {n} Homey-alilaitetta kartalta.",
        stSaved: "Speedtest Tracker -asetukset tallennettu.",
        stSyncedHist: "Synkronoitu {n} tulosta ISP-nopeustestihistoriaan (viimeisin ↓ {down} / ↑ {up} Mbps).",
        haSaved: "✓ Home Assistant -asetukset tallennettu.",
        publishingHaSensors: "📡 Lähetetään LanMap-anturit Home Assistantiin…",
        publishedHaSensors: "📡 Lähetetty {n} LanMap-anturia Home Assistantiin.",
        publishHaFailed: "Lähetys epäonnistui",
        snmpOidRequired: "OID vaaditaan.",
        snmpSaved: "SNMP-asetukset & mukautetut kyselyt tallennettu.",
        snmpPolling: "Kysellään SNMP-laitteita…",
        snmpPolled: "Kyselty {n} laitetta ajassa {ms}ms",
        snmpErrorsSuffix: "virhe(ttä)",
        snmpQueriesWord: "kyselyä",
        snmpPolledWord: "kyselty",
        snmpSelectOrHost: "Valitse laite tai syötä isäntä/IP.",
        swosSwitchPlural: "kytkintä",
        upWord: "päällä",
        mergeKeepPrimary: "Säilytä ensisijainen (pysyy kartalla)",
        mergeAbsorbHide: "Sulauta ja piilota (MAC/IP yhdistetään)",
        mergeRoomLabel: "Huone:",
        mergeVendorLabel: "Valmistaja:",
        mergeUnassigned: "Ei huonetta",
        mergeSimilarName: "Samankaltainen laitenimi",
        baselineAuthReq: "Admin-PIN tai API-avain vaaditaan",
        invalidPin: "Virheellinen PIN",
        failedToFetch: "Verkkovirhe: palvelimeen ei saatu yhteyttä",
        discordUrlHttpErr: "Discord-webhook-URL:n täytyy alkaa http:// tai https://",
        gdriveNotConfiguredErr: "Google Drive ei ole määritetty — lisää OAuth2-tunnukset kohdassa Asetukset → Google Drive.",
        gdriveClientIdRequired: "Syötä ja tallenna OAuth2-asiakastunnus ja -salaisuus ensin (katso ohje).",
        copiedLabel: "Kopioitu",
        winExHostPh: "Isäntä / IP (esim. 192.168.0.51)",
        winExUserPh: "Käyttäjänimi",
        winExPassPh: "Salasana",
        winExPassSavedPh: "•••• (tallennettu)",
        winExPortTitle: "SSH- / Exporter-portti",
        winExRemoveTitle: "Poista palvelin",
        baselinePinnedAt: "Peruslinja kiinnitetty:",
        baselineMissingDev: "Puuttuvat laitteet",
        baselineAddedDev: "Lisätyt laitteet",
        baselineChangedDev: "Muuttuneet laitteet",
        baselineMissingLink: "Puuttuvat linkit",
        baselineAddedLink: "Lisätyt linkit",
        baselinePinnedBanner: "📌 Peruslinja kiinnitetty",
        baselineSaveFailed: "⚠ Peruslinjan tallennus epäonnistui:",
        allSitesPrefix: "Kaikki kohteet",
        siteLabel: "Kohde",
        ipv6Addresses: "IPv6-osoitteet",
        noIpv6Assigned: "Laitteille ei ole vielä määritetty IPv6-osoitteita. Muokkaa laitetta tarkastajassa lisätäksesi IPv6-osoitteita.",
        noNetworksConfigured: "Mukautettuja verkkoja ei ole vielä määritetty. Automaattisesti havaitut /24-aliverkot näkyvät silti IPAMissa.",
        noIpamMatch: "Valittua IPAM-suodatinta vastaavia IP-osoitteita ei ole.",
        portAccessOpt: "Access",
        portTrunkOpt: "Trunk",
        portVlanPh: "VLAN-tunnus (esim. 10 tai 1,10,20)",
        lldpSummary: "🔗 LLDP/CDP",
        hostsWord: "isäntää",
        neighborsWord: "naapuria",
        createdWord: "luotu",
        confirmedWord: "vahvistettu",
        noServiceHistory: "Aja 🩺 Tutki palvelut tallentaaksesi palveluiden viive- & TLS-tiedot.",
        noAlertsHistory: "Webhook-hälytyksiä ei ole vielä tallennettu.",
        sentWord: "Lähetetty",
        failedWord: "Epäonnistui",
        ackedWord: "Kuitattu",
        ackBtn: "Kuittaa",
        noDomainsCerts: "Verkkotunnuksia tai SSL-varmenteita ei ole vielä seurannassa. Lisää yllä.",
        noVpnInventory: "WireGuard-, Tailscale- tai Site-to-Site VPN -yhteyksiä ei ole vielä havaittu.",
        reportsSaved: "✓ Raporttiasetukset tallennettu.",
        sendingReport: "⏳ Lähetetään raporttia…",
        reportSent: "✓ Raportti lähetetty.",
        starLayoutBanner: "⭐ Tähti- / Sädeasettelu otettu käyttöön (Ctrl+Z kumoaa)",
        routerApiNotConfigured: "Reitittimen telemetria keskeytetty (ei määritetty)",
        hudSetupBtn: "Asetukset",
        waitingRouterTelemetry: "Odotetaan reitittimen telemetriaa…"
      },
      textMap: {
        "Router / WAN": "Reititin / WAN",
        "AiMesh / AP": "AiMesh / Tukiasema",
        "Managed / Unmanaged Switch": "Hallittu / Hallitsematon kytkin",
        "Server / PC / Cluster": "Palvelin / PC / Klusteri",
        "Smart Home / Google": "Älykoti / Google",
        "Media / TV / Console": "Media / TV / Konsoli",
        "Unknown": "Tuntematon",
        "Confirmed Link": "Vahvistettu linkki",
        "Inferred / Needs Switch": "Päätelty / Tarvitsee kytkimen",
        "10GbE": "10GbE",
        "Zigbee / Matter": "Zigbee / Matter",
        "Online": "Verkossa",
        "Offline (Last Scan)": "Offline (viime skannaus)",
        "📡 Zigbee & Matter Devices": "📡 Zigbee- & Matter-laitteet",
        "🗄️ Rack & Switch Port Elevation": "🗄️ Räkki- ja kytkinporttinäkymä",
        "Click any active port or chassis to jump straight to it on the map.": "Klikkaa mitä tahansa porttia tai laitetta siirtyäksesi siihen kartalla.",
        "🔢 IPAM Subnet Map": "🔢 IPAM-aliverkkokartta",
        "📊 Live Telemetry & Network History": "📊 Reaaliaikainen telemetria & verkkohistoria",
        "Drag cards or use ◀ / ▶ to reorder": "Vedä kortteja tai käytä ◀ / ▶ järjestääksesi",
        "🌐 WAN Throughput": "🌐 WAN-liikenne",
        "🛡️ DNS Guard (Pi-hole / AdGuard)": "🛡️ DNS-suoja (Pi-hole / AdGuard)",
        "🗄️ TrueNAS Pools & Load": "🗄️ TrueNAS-altaat & kuorma",
        "🪟 Windows Server Hosts": "🪟 Windows-palvelimet",
        "⚡ ISP Speedtest": "⚡ ISP-nopeustesti",
        "📶 Sagemcom DOCSIS Modem": "📶 Sagemcom DOCSIS -modeemi",
        "📡 Radio & Wired Breakdown": "📡 Radio- & kaapelierittely",
        "🧠 System & CPU Cores": "🧠 Järjestelmä & suoritinytimet",
        "📶 AiMesh Nodes": "📶 AiMesh-solmut",
        "⏱ WAN Latency & Jitter": "⏱ WAN-viive & värinä",
        "🛡️ Critical Infrastructure Uptime (24h / 7d)": "🛡️ Kriittisen infran käytettävyys (24h / 7vrk)",
        "📜 Network Event Timeline": "📜 Verkon tapahtumaloki",
        "🩺 Service Latency & TLS Expiry": "🩺 Palveluiden viive & TLS-voimassaolo",
        "🔔 Alert History & Acknowledgments": "🔔 Hälytyshistoria & Kuittaukset",
        "🔐 Domain & SSL Certificate Renewals": "🔐 Verkkotunnusten & SSL-varmenteiden uusinnat",
        "🔄 Check All": "🔄 Tarkista kaikki",
        "🛡 VPN Inventory": "🛡 VPN-inventaario",
        "📄 Automated Reports & Email (PDF / XML)": "📄 Automaattiraportit & Sähköposti (PDF / XML)",
        "Enable Scheduled Reports": "Ota ajastetut raportit käyttöön",
        "Report Mode": "Raporttityyppi",
        "Report Format": "Tiedostomuoto",
        "Scheduled Delivery": "Ajastettu lähetys",
        "Mail Provider": "Sähköpostipalvelu",
        "Recipient Email(s)": "Vastaanottaja(t)",
        "From Email": "Lähettäjä",
        "SMTP Host": "SMTP-palvelin",
        "SMTP Port": "SMTP-portti",
        "M365 Tenant ID (optional)": "M365 Tenant ID (valinnainen)",
        "🔐 Connect OAuth2 Account": "🔐 Yhdistä OAuth2-tili",
        "💾 Save Report Settings": "💾 Tallenna raporttiasetukset",
        "📨 Send Report Now": "📨 Lähetä raportti nyt",
        "⬇ Download PDF": "⬇ Lataa PDF",
        "⬇ Download XML": "⬇ Lataa XML",
        "ℹ️ About LAN NOC": "ℹ️ Tietoja LAN NOC -sovelluksesta",
        "Developer": "Kehittäjä",
        "License": "Lisenssi",
        "MIT License": "MIT-lisenssi",
        "PSF License": "PSF-lisenssi",
        "BSD-3-Clause": "BSD-3-lauseke",
        "GPL-2.0-only": "GPL-2.0-vain",
        "openssh-client": "OpenSSH-asiakas",
        "GPL-2.0-or-later": "GPL-2.0-tai-uudempi",
        "Public Domain": "Vapaa käyttöoikeus (Public Domain)",
        "LGPL-3.0-or-later": "LGPL-3.0-tai-uudempi",
        "GPL-2.0+ (Bootloader Exception)": "GPL-2.0+ (käynnistyslataajan poikkeus)",
        "Inno Setup License (BSD-style)": "Inno Setup -lisenssi (BSD-tyylinen)",
        "pywebview (with Microsoft Edge WebView2)": "pywebview (Microsoft Edge WebView2:n kanssa)",
        "Open-Source Modules & Licenses (Docker / Web)": "Avoimen lähdekoodin moduulit & lisenssit (Docker / Web)",
        "Open-Source Modules (Windows Standalone)": "Avoimen lähdekoodin moduulit (itsenäinen Windows-versio)",
        "❓ LAN NOC Help, URL Hash Flags & Setup Guides": "❓ LAN NOC Ohje, URL-liput & asennusoppaat",
        "🔗 URL Hash Flags & Wallboard Kiosk URLs": "🔗 URL-liput & Seinänäyttö-URL:t",
        "⌨️ Keyboard Shortcuts": "⌨️ Pikanäppäimet",
        "🔌 Homelab Integration Guides": "🔌 Kotilabran integraatio-oppaat",
        "🌐 External REST API, Prometheus & Webhooks": "🌐 Ulkoinen REST API, Prometheus & Webhookit",
        "🌐 Interface Language / Kieli": "🌐 Käyttöliittymän kieli / Language",
        "📡 Router / AiMesh API": "📡 Reititin / AiMesh API",
        "⚙️ Scanner & Display Preferences": "⚙️ Skannerin & näytön asetukset",
        "🚀 Setup Wizard / Demo": "🚀 Käyttöönotto / Demo",
        "Prometheus Metrics Endpoint": "Prometheus-metriikkapäätepiste",
        "📋 Copy URL": "📋 Kopioi URL",
        "📋 Copy prometheus.yml": "📋 Kopioi prometheus.yml",
        "⬇ Grafana Dashboard (.json)": "⬇ Grafana-kojelauta (.json)",
        "Disabled": "Pois käytöstä",
        "Current PIN (required when PIN is enabled)": "Nykyinen PIN (vaaditaan kun PIN on käytössä)",
        "Scrape live device counts, WAN throughput/latency, and TrueNAS pool health from /metrics into Prometheus & Grafana (recommended on an always-on Docker/Linux host; authenticate with a Static API Key above when Admin PIN is enabled).": "Kerää reaaliaikaiset laitemäärät, WAN-siirtonopeus/viive ja TrueNAS-varantojen tila osoitteesta /metrics Prometheukseen & Grafanaan (suositellaan jatkuvasti päällä olevalle Docker/Linux-palvelimelle; tunnistaudu yllä olevalla staattisella API-avaimella, kun Admin-PIN on käytössä).",
        "🔔 Webhook Alerts": "🔔 Webhook-hälytykset",
        "🏷 MAC Lookup API (maclookup.app v2)": "🏷 MAC-haku API (maclookup.app v2)",
        "🗂 Topology Backups": "🗂 Topologian varmuuskopiot",
        "🎨 Custom Device Icons Library": "🎨 Mukautettujen laitekuvakkeiden kirjasto",
        "🔄 Auto-Backups, WAN Monitor & Wallboard": "🔄 Automaattikopiointi, WAN-valvonta & seinänäyttö",
        "🔄 WAN Monitor & Wallboard": "🔄 WAN-valvonta & seinänäyttö",
        "Wallboard: Auto-rotate selected views": "Seinänäyttö: kierrätä valittuja näkymiä automaattisesti",
        "Wallboard View Switch Interval (seconds)": "Seinänäytön näkymänvaihtoväli (sekuntia)",
        "Custom Wallboard View Rotation (check & drag to reorder)": "Mukautettu seinänäytön näkymäkierto (valitse & raahaa järjestys)",
        "🔁 Rotate Views": "🔁 Kierrätä näkymiä",
        "🖨️ PrusaLink 3D Printer": "🖨️ PrusaLink 3D-tulostin",
        "🗄️ TrueNAS SCALE": "🗄️ TrueNAS SCALE",
        "🪟 Windows Server Hosts (SSH)": "🪟 Windows-palvelimet (SSH)",
        "🏠 IKEA DIRIGERA Smart Home Hub": "🏠 IKEA DIRIGERA -älykotikeskitin",
        "💡 Philips Hue Bridge": "💡 Philips Hue -silta",
        "📶 Sagemcom Integration": "📶 Sagemcom-integraatio",
        "📡 SNMP Health & Custom Queries": "📡 SNMP-tila & mukautetut kyselyt",
        "🖥 HP iLO RESTful API (Redfish)": "🖥 HP iLO RESTful API (Redfish)",
        "⚡ MikroTik SwOS Switch": "⚡ MikroTik SwOS -kytkin",
        "🛰 MikroTik RouterOS (REST & API)": "🛰 MikroTik RouterOS (REST & API)",
        "☁ Zyxel Nebula Open API": "☁ Zyxel Nebula Open API",
        "🔷 HP ArubaOS-Switch REST API": "🔷 HP ArubaOS-Switch REST API",
        "📶 HPE Aruba Central (Access Points)": "📶 HPE Aruba Central (tukiasemat)",
        "🏠 Athom Homey Pro (Local API)": "🏠 Athom Homey Pro (paikallinen API)",
        "⚡ Speedtest Tracker": "⚡ Speedtest Tracker",
        "🏡 Home Assistant (Nedis Thermostats & Matter mDNS)": "🏡 Home Assistant (Nedis-termostaatit & Matter mDNS)",
        "🛡️ Pi-hole / AdGuard Home DNS": "🛡️ Pi-hole / AdGuard Home DNS",
        "📐 Floorplan Background Overlay": "📐 Pohjapiirroksen taustakuva",
        "🔐 Access Control & Admin PIN": "🔐 Pääsynhallinta & Admin-PIN",
        "🔀 Device Merging & Duplicates": "🔀 Laitteiden yhdistäminen & kaksoiskappaleet",
        "📸 Create Snapshot": "📸 Luo tilannevedos",
        "⬆ Import JSON": "⬆ Tuo JSON",
        "☁ Cloud Backup (Google Drive)": "☁ Pilvivarmuuskopio (Google Drive)",
        "💾 Save Settings": "💾 Tallenna asetukset",
        "💾 Save Preferences": "💾 Tallenna asetukset",
        "💾 Save Alert Settings": "💾 Tallenna hälytysasetukset",
        "💾 Save MAC Settings": "💾 Tallenna MAC-asetukset",
        "💾 Save Automations": "💾 Tallenna automaatiot",
        "💾 Save SNMP Settings": "💾 Tallenna SNMP-asetukset",
        "💾 Save iLO Settings": "💾 Tallenna iLO-asetukset",
        "💾 Save SwOS Settings": "💾 Tallenna SwOS-asetukset",
        "💾 Save RouterOS Settings": "💾 Tallenna RouterOS-asetukset",
        "💾 Save Nebula Settings": "💾 Tallenna Nebula-asetukset",
        "💾 Save Aruba Settings": "💾 Tallenna Aruba-asetukset",
        "💾 Save Central Settings": "💾 Tallenna Central-asetukset",
        "💾 Save Homey Settings": "💾 Tallenna Homey-asetukset",
        "💾 Save Floorplan": "💾 Tallenna pohjapiirros",
        "Enable Integration": "Ota integraatio käyttöön",
        "Auto-sync during status scans": "Automaattinen synkronointi tilaskannauksessa",
        "Host / IP": "Isäntä / IP",
        "Router Host / IP": "Reitittimen isäntä / IP",
        "Port": "Portti",
        "HTTP Port": "HTTP-portti",
        "HTTPS Port": "HTTPS-portti",
        "Username": "Käyttäjänimi",
        "Password": "Salasana",
        "Router Password": "Reitittimen salasana",
        "Use HTTPS": "Käytä HTTPS:ää",
        "Verify HTTPS SSL Certificate": "Varmenna HTTPS SSL-varmenne",
        "🔌 Test Connection": "🔌 Testaa yhteys",
        "🔄 Sync Now": "🔄 Synkronoi nyt",
        "🗑 Clear": "🗑 Tyhjennä",
        "🗑 Clear Password": "🗑 Tyhjennä salasana",
        "Enable SNMP Health Polling": "Ota SNMP-tilakysely käyttöön",
        "Default Community (RO)": "Oletusyhteisö (RO)",
        "SNMP Version": "SNMP-versio",
        "UDP Port / Timeout (s)": "UDP-portti / Aikakatkaisu (s)",
        "Auto-poll SNMP devices during status scans": "Kysele SNMP-laitteet automaattisesti skannauksessa",
        "+ Add Query": "+ Lisää kysely",
        "📡 Poll All Devices Now": "📡 Kysele kaikki laitteet nyt",
        "+ Add Switch": "+ Lisää kytkin",
        "🔌 Test": "🔌 Testaa",
        "⚡ Sync All Switches": "⚡ Synkronoi kaikki kytkimet",
        "Auto-sync all SwOS switches during status scans": "Synkronoi kaikki SwOS-kytkimet skannauksessa",
        "Switch Host / IP": "Kytkimen isäntä / IP",
        "Switch Name (Optional)": "Kytkimen nimi (valinnainen)",
        "Device Name (Optional)": "Laitteen nimi (valinnainen)",
        "Auto-Scan Interval": "Automaattiskannauksen väli",
        "Live Telemetry Poll Rate": "Reaaliaikaseurannan päivitysväli",
        "Use Speedtest Tracker API for ISP Speedtest button": "Käytä Speedtest Tracker API:a ISP-nopeustestipainikkeessa",
        "Upload Floorplan Image": "Lataa pohjapiirroskuva",
        "Show Floorplan Behind Map": "Näytä pohjapiirros kartan takana",
        "Opacity": "Läpinäkyvyys",
        "Scale": "Mittakaava",
        "Admin PIN": "Admin-PIN",
        "New Admin PIN (min 4 characters)": "Uusi Admin-PIN (väh. 4 merkkiä)",
        "🔒 Set / Update PIN": "🔒 Aseta / päivitä PIN",
        "🔓 Remove PIN": "🔓 Poista PIN",
        "🔑 Generate API Key": "🔑 Luo API-avain",
        "Topology Overview": "Verkon yleiskatsaus",
        "Edit Device": "Muokkaa laitetta",
        "Edit Connection": "Muokkaa yhteyttä",
        "Name": "Nimi",
        "Category": "Kategoria",
        "Room / Zone": "Huone / Alue",
        "Building": "Rakennus",
        "Floor / Level": "Kerros / Taso",
        "VLAN / Subnet Tag": "VLAN / Aliverkkotunniste",
        "Device Icon": "Laitekuvake",
        "⬆ Upload": "⬆ Lataa",
        "Vendor / Model": "Valmistaja / Malli",
        "Notes": "Muistiinpanot",
        "Confirmed & Identified": "Vahvistettu & tunnistettu",
        "Mark as Critical Device": "Merkitse kriittiseksi laitteeksi",
        "Homelab Service Health": "Kotilabran palveluiden tila",
        "No probed services recorded on this device.": "Laitteella ei ole tutkittuja palveluita.",
        "Probe Services": "Tutki palvelut",
        "Path & Dependency Focus": "Polku- & riippuvuustarkennus",
        "🧭 Trace to WAN": "🧭 Jäljitä WANiin",
        "💥 Blast Radius": "💥 Vaikutusalue",
        "Scan Status": "Skannaustila",
        "Internet Status": "Internet-tila",
        "Last Seen": "Viimeksi nähty",
        "Open Ports": "Avoimet portit",
        "Ping": "Viive (Ping)",
        "Quick Access": "Pikakäyttö",
        "Switch Ports": "Kytkinportit",
        "Total Port Capacity": "Porttikapasiteetti",
        "PoE Budget (W)": "PoE-budjetti (W)",
        "PoE Power": "PoE-teho",
        "Wi-Fi AP": "Wi-Fi-tukiasema",
        "Signal (RSSI)": "Signaali (RSSI)",
        "Link Rate": "Linkkinopeus",
        "DHCP Name": "DHCP-nimi",
        "AiMesh Clients": "AiMesh-asiakkaat",
        "Firmware": "Laiteohjelmisto",
        "🔗 Connect From Here": "🔗 Yhdistä tästä",
        "⚡ Wake": "⚡ Herätä (WoL)",
        "Delete": "Poista",
        "Delete Connection": "Poista yhteys",
        "Subnet": "Aliverkko",
        "Gateway": "Yhdyskäytävä",
        "Total Devices": "Laitteita yhteensä",
        "Last Scan": "Viimeisin skannaus",
        "Live Status": "Live-tila",
        "Unconfirmed Links": "Vahvistamattomat linkit",
        "WAN Status": "WAN-tila",
        "Uptime": "Käyntiaika",
        "CPU / RAM": "CPU / Muisti",
        "Devices by Room (click to filter)": "Laitteet huoneittain (klikkaa)",
        "No connections yet.": "Ei yhteyksiä vielä.",
        "Diagnostics & Discovery": "Diagnostiikka & etsintä",
        "MAC Vendor Lookup": "MAC-valmistajahaku",
        "Hardware Photo": "Laitekuva",
        "Device Merging": "Laitteiden yhdistäminen",
        "Suggested Similar Devices": "Ehdotetut samankaltaiset laitteet",
        "Merged Devices (Unmerge)": "Yhdistetyt laitteet (pura yhdistäminen)",
        "Server Background Auto-Scan Interval": "Palvelimen taustaskannausväli",
        "Live Telemetry Poll / Stream Interval": "Reaaliaikatelemetrian kysely- / striimiväli",
        "Color Theme": "Väriteema",
        "Show Floorplan on Map": "Näytä pohjapiirros kartalla",
        "Auto-Arrange by Room + Fit Floorplan": "Järjestä huoneittain + sovita pohjapiirros",
        "Offset X / Y (map units)": "Siirtymä X / Y (karttayksiköt)",
        "⛶ Scale Floorplan to Nodes": "⛶ Skaalaa pohjapiirros laitteisiin",
        "Upload floorplan": "Lataa pohjapiirros",
        "↺ Reset Layout & Scale": "↺ Nollaa asettelu & skaala",
        "Admin Username": "Järjestelmänvalvojan tunnus",
        "Admin Password": "Järjestelmänvalvojan salasana",
        "📄 .env Example": "📄 .env-esimerkki",
        "📡 Sync ASUS Now": "📡 Synkronoi ASUS nyt",
        "Sync ASUS Now": "Synkronoi ASUS nyt",
        "Not Configured": "Ei määritetty",
        "Disabled": "Pois käytöstä",
        "Configured": "Määritetty",
        "No Duplicates Detected": "Ei kaksoiskappaleita",
        "🔌 Test Modem": "🔌 Testaa modeemi",
        "📶 Sync Modem Now": "📶 Synkronoi modeemi nyt",
        "Modem Host / IP": "Modeemin isäntä / IP",
        "Port & Encryption": "Portti & salaus",
        "Auto-sync RouterOS devices during status scans": "Synkronoi RouterOS-laitteet tilaskannauksessa",
        "API Bearer Token (optional — only needed if your instance requires auth)": "API Bearer-tunnus (valinnainen — tarvitaan vain jos kirjautuminen käytössä)",
        "Speedtest Tracker Host / IP": "Speedtest Tracker -isäntä / IP",
        "🔄 Sync Results Now": "🔄 Synkronoi tulokset nyt",
        "Sync Results Now": "Synkronoi tulokset nyt",
        "API Token / Basic Auth (`user:pass` for AdGuard)": "API-avain / Basic Auth (`tunnus:salasana` AdGuardille)",
        "API Token / Basic Auth (user:pass for AdGuard)": "API-avain / Basic Auth (tunnus:salasana AdGuardille)",
        "Base URL": "Perus-URL",
        "DNS Server Type": "DNS-palvelintyyppi",
        "💾 Save DNS Guard": "💾 Tallenna DNS-suoja",
        "Save DNS Guard": "Tallenna DNS-suoja",
        "🔌 Test & Fetch Stats": "🔌 Testaa & hae tilastot",
        "Community Override": "Yhteisön ohitus",
        "Query Label": "Kyselyn nimi",
        "Unit & Action": "Yksikkö & toiminto",
        "Custom Per-Device SNMP Queries": "Mukautetut laitekohtaiset SNMP-kyselyt",
        "Organization ID": "Organisaatio-ID",
        "Site ID (Optional)": "Kohteen ID (valinnainen)",
        "Nebula API Key": "Nebula API-avain",
        "Auto-sync Nebula devices during status scans": "Synkronoi Nebula-laitteet tilaskannauksessa",
        "🔌 Test Nebula": "🔌 Testaa Nebula",
        "☁ Sync Nebula Now": "☁ Synkronoi Nebula nyt",
        "Add": "Lisää",
        "+ Add": "+ Lisää",
        "Auto-sync Aruba switches during status scans": "Synkronoi Aruba-kytkimet tilaskannauksessa",
        "🔷 Sync All Aruba Switches": "🔷 Synkronoi kaikki Aruba-kytkimet",
        "Access Token (Bearer)": "Käyttövaltuus (Bearer)",
        "Central API Gateway URL": "Central API -yhdyskäytävän URL",
        "OAuth2 Client ID (Optional)": "OAuth2 Client ID (valinnainen)",
        "OAuth2 Client Secret (Optional)": "OAuth2 Client Secret (valinnainen)",
        "OAuth2 Refresh Token (Optional)": "OAuth2 Refresh Token (valinnainen)",
        "Auto-sync Aruba Central APs during status scans": "Synkronoi Aruba Central -tukiasemat tilaskannauksessa",
        "🔌 Test Central API": "🔌 Testaa Central API",
        "📶 Sync APs Now": "📶 Synkronoi tukiasemat nyt",
        "PrusaLink Host / IP": "PrusaLink-isäntä / IP",
        "PrusaLink API Key (optional)": "PrusaLink API-avain (valinnainen)",
        "🗑 Clear Key": "🗑 Tyhjennä avain",
        "💾 Save PrusaLink": "💾 Tallenna PrusaLink",
        "🔌 Test PrusaLink": "🔌 Testaa PrusaLink",
        "Cache TTL (days, 1–365)": "Välimuistin kesto (pv, 1–365)",
        "Optional Legacy API Key": "Valinnainen vanha API-avain",
        "Auto-enrich devices missing MAC vendor info during scans": "Täydennä puuttuvat MAC-valmistajatiedot skannauksessa",
        "🔍 Enrich All Devices Now": "🔍 Täydennä kaikki laitteet nyt",
        "🗑 Clear MAC Cache": "🗑 Tyhjennä MAC-välimuisti",
        "Lookup Test": "Hakutesti",
        "🔎 Lookup Test": "🔎 Hakutesti",
        "TrueNAS Host / IP": "TrueNAS-isäntä / IP",
        "TrueNAS API Token": "TrueNAS API-tunnus",
        "💾 Save TrueNAS": "💾 Tallenna TrueNAS",
        "🔌 Test TrueNAS": "🔌 Testaa TrueNAS",
        "Primary Windows Server Host / IP": "Ensisijaisen Windows-palvelimen isäntä / IP",
        "SSH Port (22) or Exporter Port (9182)": "SSH-portti (22) tai Exporter-portti (9182)",
        "Windows Username (for SSH PowerShell Get-Counter)": "Windows-käyttäjänimi (SSH PowerShell Get-Counter)",
        "Windows Password": "Windows-salasana",
        "💾 Save Windows": "💾 Tallenna Windows",
        "➕ Add Extra Server": "➕ Lisää lisäpalvelin",
        "🔌 Test Windows": "🔌 Testaa Windows",
        "❓ Windows Setup Guide": "❓ Windows-asennusopas",
        "❓ Windows Server Setup Guide (SSH + PowerShell Metrics)": "❓ Windows Server -asennusopas (SSH + PowerShell-mittarit)",
        "1. Install & Start OpenSSH Server": "1. Asenna & käynnistä OpenSSH-palvelin",
        "2. Allow Port 22 in Windows Firewall (if not already added)": "2. Salli portti 22 Windowsin palomuurissa (jos ei jo sallittu)",
        "3. Optional: Verify Performance Counters Work Locally": "3. Valinnainen: Varmista suorituskykylaskurit paikallisesti",
        "Got it": "Selvä",
        "iLO Host / IP": "iLO-isäntä / IP",
        "🔌 Test iLO": "🔌 Testaa iLO",
        "🖥 Sync iLO Now": "🖥 Synkronoi iLO nyt",
        "🔗 1. Start Pairing": "🔗 1. Aloita paritus",
        "✅ 2. Complete Pairing": "✅ 2. Viimeistele paritus",
        "Access Token (saved automatically after pairing, or paste existing token)": "Käyttövaltuus (tallennetaan automaattisesti parituksen jälkeen tai liitä olemassa oleva)",
        "🗑 Clear Token": "🗑 Tyhjennä tunnus",
        "Sync Zigbee/Matter devices as child nodes on map": "Synkronoi Zigbee/Matter-laitteet alilaitteina kartalle",
        "🏠 Sync Devices Now": "🏠 Synkronoi laitteet nyt",
        "🗑 Remove Synced Sub-Devices": "🗑 Poista synkronoidut alilaitteet",
        "Philips Hue Bridge IP / Hostname": "Philips Hue -sillan IP / isäntänimi",
        "Port (443 HTTPS or 80 HTTP)": "Portti (443 HTTPS tai 80 HTTP)",
        "🔍 Discover Bridge": "🔍 Etsi silta",
        "🔗 Pair (Press Link Button First)": "🔗 Parita (paina Link-painiketta ensin)",
        "Application Key (saved automatically after pairing, or paste existing Hue key)": "Sovellusavain (tallennetaan automaattisesti parituksen jälkeen tai liitä olemassa oleva)",
        "Sync Hue Zigbee devices as child nodes on map": "Synkronoi Hue Zigbee -laitteet alilaitteina kartalle",
        "💡 Sync Devices Now": "💡 Synkronoi laitteet nyt",
        "Homey Host / IP": "Homey-isäntä / IP",
        "Port & Protocol": "Portti & protokolla",
        "API Key (Bearer Token)": "API-avain (Bearer-tunnus)",
        "Sync child devices onto map & Zigbee tab": "Synkronoi alilaitteet kartalle & Zigbee-välilehdelle",
        "🔌 Test Homey": "🔌 Testaa Homey",
        "🏠 Sync Homey Now": "🏠 Synkronoi Homey nyt",
        "🔀 Merge Devices": "🔀 Yhdistä laitteet",
        "🔀 Review & Merge": "🔀 Tarkista & yhdistä",
        "✕ Ignore": "✕ Ohita",
        "Auto-sync during Check Online Status scans": "Automaattinen synkronointi tilaskannauksessa",
        "No Windows password saved yet.": "Windows-salasanaa ei ole vielä tallennettu.",
        "No API key saved (using keyless maclookup.app v2).": "API-avainta ei ole tallennettu (käytetään avaimetonta maclookup.app v2:ta).",
        "No DIRIGERA token saved yet — use Start Pairing or paste an existing token.": "DIRIGERA-tunnusta ei ole vielä tallennettu — käytä Aloita paritus tai liitä olemassa oleva tunnus.",
        "No Philips Hue application key saved yet — press the round Link button on the Bridge and click Pair.": "Philips Hue -sovellusavainta ei ole vielä tallennettu — paina sillan pyöreää Link-painiketta ja klikkaa Parita.",
        "Press the round Link button on top of your Philips Hue Bridge, then click 🔗 Pair within 30 seconds.": "Paina Philips Hue -sillan päällä olevaa pyöreää Link-painiketta ja klikkaa 🔗 Parita 30 sekunnin sisällä.",
        "No PrusaLink API key saved yet.": "PrusaLink API-avainta ei ole vielä tallennettu.",
        "No TrueNAS API token saved yet.": "TrueNAS API-tunnusta ei ole vielä tallennettu.",
        "Access token saved locally on server (hidden). Pair again or paste a token to replace.": "Käyttövaltuus tallennettu paikallisesti palvelimelle (piilotettu). Parita uudelleen tai liitä tunnus korvataksesi.",
        "PrusaLink API key saved on server (leave blank to keep existing).": "PrusaLink API-avain tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen).",
        "TrueNAS API token saved on server (leave blank to keep existing).": "TrueNAS API-tunnus tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen).",
        "Windows password saved on server (leave blank to keep).": "Windows-salasana tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi).",
        "Password is saved on server (leave blank to keep existing password, or enter a new one to replace it).": "Salasana on tallennettu palvelimelle (jätä tyhjäksi säilyttääksesi nykyisen tai syötä uusi).",
        "Home Assistant Host / IP": "Home Assistant -isäntä / IP",
        "Long-Lived Access Token": "Pitkäikäinen käyttövaltuus (Long-Lived Token)",
        "💾 Save HA Settings": "💾 Tallenna HA-asetukset",
        "🔌 Test HA": "🔌 Testaa HA",
        "🌡️ Sync Thermostats": "🌡️ Synkronoi termostaatit",
        "📡 Push LanMap Sensors": "📡 Lähetä LanMap-anturit",
        "📡 Matter / Thread mDNS Scan": "📡 Matter / Thread mDNS-skannaus",
        "🗑 Remove Synced HA Nodes": "🗑 Poista synkronoidut HA-laitteet",
        "Alert Provider": "Hälytystarjoaja",
        "Alert Cooldown (minutes)": "Hälytysten jäähtymisaika (min)",
        "Webhook URL": "Webhook-URL",
        "🗑 Clear URL": "🗑 Tyhjennä URL",
        "No webhook URL saved yet.": "Webhook-URL:ää ei ole vielä tallennettu.",
        "Telegram Chat ID (if using Telegram)": "Telegram Chat ID (jos Telegram käytössä)",
        "Auth / Bot Token (optional)": "Todennus- / Bot-tunnus (valinnainen)",
        "No auth / bot token saved yet.": "Todennus- / Bot-tunnusta ei ole vielä tallennettu.",
        "New Unmapped MAC": "Uusi tuntematon MAC",
        "Critical Device Offline": "Kriittinen laite offline",
        "WAN Down / Restored": "WAN poikki / palautunut",
        "Service Probe Down": "Palvelutarkistus alhaalla",
        "Golden Baseline Drift": "Peruslinjan poikkeama",
        "📨 Send Test Alert": "📨 Lähetä testihälytys",
        "📋 Send Digest Now": "📋 Lähetä kooste nyt",
        "0 snapshots": "0 tilannevedosta",
        "Enable Webhook Notifications": "Ota webhook-ilmoitukset käyttöön",
        "Scheduled Auto-Backup": "Ajastettu automaattikopiointi",
        "Monitor WAN Latency & Jitter (~60s)": "Seuraa WAN-viivettä & värinää (~60s)",
        "Wallboard: Auto-switch LAN ↔ Zigbee ↔ Matter maps": "Seinänäyttö: Vaihda LAN ↔ Zigbee ↔ Matter automaattisesti",
        "Wallboard Map Switch Interval (seconds)": "Seinänäytön kartanvaihtoväli (sekuntia)",
        "Unlocked (PIN Active)": "Avattu (PIN käytössä)",
        "🔓 Unlocked (PIN Active)": "🔓 Avattu (PIN käytössä)",
        "🔐 Set / Update PIN": "🔐 Aseta / päivitä PIN",
        "🔓 Clear PIN": "🔓 Poista PIN",
        "🗑 Revoke API Key": "🗑 Kumoa API-avain",
        "🔄 Refresh": "🔄 Päivitä",
        "Refresh": "Päivitä",
        "🔄 Sync": "🔄 Synkronoi",
        "Sync": "Synkronoi",
        "⚡ Run Speedtest": "⚡ Aja nopeustesti",
        "Configure Pi-hole or AdGuard Home in ⚙️ Settings to view DNS block stats.": "Määritä Pi-hole tai AdGuard Home ⚙️ Asetuksissa nähdäksesi DNS-estotilastot.",
        "Click 📈 Node Metrics in Sync to load TrueNAS pool & CPU stats.": "Klikkaa 📈 Laitemittarit Synkronointi-valikossa ladataksesi TrueNAS-altaat & CPU-tilastot.",
        "Configure Windows SSH in ⚙️ Settings and click 📈 Node Metrics.": "Määritä Windows SSH ⚙️ Asetuksissa ja klikkaa 📈 Laitemittarit.",
        "Click ⚡ Run Speedtest to benchmark real ISP throughput.": "Klikkaa ⚡ Aja nopeustesti mitataksesi todellisen ISP-nopeuden.",
        "Configure Sagemcom Integration in ⚙️ Settings to view DOCSIS signal & channel health.": "Määritä Sagemcom-integraatio ⚙️ Asetuksissa nähdäksesi DOCSIS-signaalin & kanavat.",
        "Clock Format": "Kellonaikaformaatti",
        "Checking…": "Tarkistetaan…",
        "📅 30-Day Uptime Heatmap": "📅 30 päivän käytettävyyskartta",
        "Gateway ms": "Yhdyskäytävä ms",
        "Jitter ms": "Värinä ms",
        "Loss %": "Hävikki %",
        "🔐 Unlock Admin Mode": "🔐 Avaa ylläpitotila",
        "Enter the Admin PIN to enable topology editing, backups, image uploads, and server configuration.": "Syötä Admin-PIN salliaksesi topologian muokkauksen, varmuuskopiot, kuvien latauksen ja palvelinasetukset.",
        "Cancel": "Peruuta",
        "🔓 Unlock": "🔓 Avaa",
        "No password saved yet.": "Salasanaa ei ole vielä tallennettu.",
        "Show Room Zone Boxes on Map": "Näytä huonevyöhykkeet kartalla",
        "Save": "Tallenna",
        "⬆ Upload Custom Icon": "⬆ Lataa mukautettu kuvake",
        "0 uploaded": "0 ladattu",
        "Verify TLS Certificate": "Varmenna TLS-varmenne",
        "Auto-update Wi-Fi AP parent on AiMesh roam": "Päivitä Wi-Fi-tukiasema automaattisesti AiMesh-siirtymässä",
        "Manual Merge": "Manuaalinen yhdistäminen",
        "🔄 Rescan Names": "🔄 Skannaa nimet uudelleen",
        "↺ Reset Ignored": "↺ Nollaa ohitetut",
        "⬆ Upload Floorplan": "⬆ Lataa pohjapiirros",
        "🗑 Remove": "🗑 Poista",
        "📐 Auto-Arrange by Room + Fit Floorplan": "📐 Järjestä huoneittain + sovita pohjapiirros",
        "⚡ Sync Results Now": "⚡ Synkronoi tulokset nyt",
        "Loading apps…": "Ladataan sovelluksia…",
        "📊 Stats": "📊 Tilastot",
        "↩ Set Vendor": "↩ Aseta valmistaja",
        "🔍 Lookup MAC": "🔍 Hae MAC",
        "🩺 Probe Services": "🩺 Tutki palvelut",
        "Mark as Critical Device (alert if offline)": "Merkitse kriittiseksi laitteeksi (hälytys jos offline)",
        "PNG, JPG, WebP, GIF (max 1200px)": "PNG, JPG, WebP, GIF (maks. 1200px)",
        "📷 Upload Photo": "📷 Lataa kuva",
        "DHCP & Port Forwarding": "DHCP & porttiohjaukset",
        "DHCP Lease": "DHCP-vuokra",
        "Click any port to highlight or assign link": "Klikkaa porttia korostaaksesi tai liittääksesi linkin",
        "Host / IP Override": "Isäntä / IP-ohitus",
        "AiMesh Nodes": "AiMesh-solmut",
        "⚠ UNAPPROVED DEVICE": "⚠ HYVÄKSYMÄTÖN LAITE",
        "✅ Approve & Trust": "✅ Hyväksy & luota",
        "API Mode & Port": "API-tila & portti",
        "No Aruba switches added yet.": "Aruba-kytkimiä ei ole vielä lisätty.",
        "Live Diagnostics": "Reaaliaikadiagnostiikka",
        "📶 Ping 5x": "📶 Ping 5x",
        "🔎 Port Scan": "🔎 Porttiskannaus",
        "🛣 Traceroute": "🛣 Reitinjäljitys",
        "⚡ Speed Test": "⚡ Nopeustesti",
        "Block / Prefix": "Lohko / Etuliite",
        "Block Range": "Lohkoalue",
        "Updated": "Päivitetty",
        "Address": "Osoite",
        "Dynamic DHCP": "Dynaaminen DHCP",
        "📌 Static DHCP": "📌 Kiinteä DHCP",
        "✨ Auto (Category default)": "✨ Automaattinen (kategorian oletus)",
        "Custom Uploaded Icons": "Mukautetut ladatut kuvakkeet",
        "Built-in Vector Icons": "Sisäänrakennetut vektorikuvakkeet",
        "Standard Emojis": "Tavalliset emojit",
        "Uplink Oversubscription": "Ylälinkin ylivaraus",
        "⚡ Sync": "⚡ Synkronoi",
        "🔌 Test": "🔌 Testaa",
        "▶ Test": "▶ Testaa",
        "🛰 Sync All RouterOS": "🛰 Synkronoi kaikki RouterOS-laitteet",
        "Start sessions in Read-Only mode by default": "Käynnistä istunnot vain luku -tilassa oletuksena",
        "0 cached": "0 välimuistissa",
        "Enable automatic MAC vendor lookup": "Ota automaattinen MAC-valmistajahaku käyttöön",
        "Paste a Home Assistant Long-Lived Access Token from your HA Profile page.": "Liitä Home Assistantin pitkäikäinen käyttövaltuus (Long-Lived Access Token) profiilisivultasi.",
        "No custom SNMP queries configured yet. Add one above (e.g., MikroTik CPU temp or switch OID).": "Mukautettuja SNMP-kyselyitä ei ole vielä määritetty. Lisää yksi yllä (esim. MikroTik CPU-lämpö tai kytkimen OID).",
        "No RouterOS devices added yet.": "RouterOS-laitteita ei ole vielä lisätty.",
        "Open directly in full-screen Wallboard / Kiosk mode": "Avaa suoraan koko näytön Seinänäyttö- / Kioski-tilassa",
        "Wallboard locked & isolated to a specific room": "Seinänäyttö lukittu ja rajattu tiettyyn huoneeseen",
        "Wallboard auto-tour cycling rooms every 20s": "Seinänäytön automaattikierros huoneissa 20s välein",
        "Wallboard auto-switching LAN ↔ Zigbee ↔ Matter maps every 20s": "Seinänäyttö vaihtaa LAN ↔ Zigbee ↔ Matter -karttoja 20s välein",
        "Launch directly into SGI IRIX WebGL 3D Flyby mode": "Käynnistä suoraan SGI IRIX WebGL 3D-lentotilaan",
        "Toggle Wallboard / Kiosk mode": "Vaihda Seinänäyttö- / Kioski-tila",
        "Toggle 3D WebGL Flyby mode (WASD/Arrows + Mouse to fly)": "Vaihda 3D WebGL-lentotila (WASD/Nuolet + Hiiri)",
        "Undo / Redo topology edits (35-step stack)": "Kumoa / Tee uudelleen topologiamuokkaukset (35 askelta)",
        "Box multi-select & align/distribute devices": "Laatikkovalinta & laitteiden tasaus/jako",
        "Exit Wallboard, Sub-Map, Focus, or open modals": "Poistu Seinänäytöstä, alikartasta, tarkennuksesta tai ikkunoista",
        "OpenAPI 3.0.3 JSON specification": "OpenAPI 3.0.3 JSON -määrittely",
        "Prometheus scrape endpoint (Grafana)": "Prometheus-keräyspiste (Grafana)",
        "Compact online/offline/WAN summary JSON": "Tiivis verkossa/offline/WAN-yhteenveto JSON",
        "Send Wake-on-LAN packet by ID or name": "Lähetä Wake-on-LAN-paketti ID:llä tai nimellä",
        "Trigger an immediate LAN quick-scan": "Käynnistä välitön LAN-pikaskannaus",
        "Close": "Sulje",
        "None": "Ei mitään",
        "Scanning…": "Skannataan…",
        "Scanning...": "Skannataan...",
        "Layer 2 (Passive)": "Taso 2 (passiivinen)",
        "None (Layer 2)": "Ei mitään (Taso 2)",
        "Start Local Quick-Scan Server": "Käynnistä paikallinen pikaskannauspalvelin",
        "PowerShell Command (runs at http://localhost:8765)": "PowerShell-komento (ajetaan osoitteessa http://localhost:8765)",
        "📋 Copy Command": "📋 Kopioi komento",
        "From (Uplink)": "Lähtö (ylälinkki)",
        "To (Downlink)": "Kohde (alalinkki)",
        "Link Type": "Yhteystyyppi",
        "Port / Label": "Portti / Tunniste",
        "Confirmed Physical/Wi-Fi Link": "Vahvistettu fyysinen / Wi-Fi-yhteys",
        "🔀 Insert Unmanaged Switch Here": "🔀 Lisää hallitsematon kytkin tähän",
        "Tip: Changing \"From (Uplink)\" is the fastest way to move a device from the main router onto an unmanaged switch or AiMesh AP!": "Vinkki: \"Lähtö (ylälinkki)\"-valinnan muuttaminen on nopein tapa siirtää laite pääreitittimestä hallitsemattomaan kytkimeen tai AiMesh-tukiasemaan!",
        "📡 Wi-Fi Floorplan Planner": "📡 Wi-Fi-pohjapiirrossuunnittelija",
        "Teal = 5 GHz · Green dashed = 2.4 GHz · Positions save independently of diagram layout": "Turkoosi = 5 GHz · Vihreä katkoviiva = 2.4 GHz · Sijainnit tallentuvat kaavioasettelusta riippumatta",
        "↺ Reset AP Positions": "↺ Nollaa tukiasemien sijainnit",
        "Done": "Valmis",
        "🏠 IKEA DIRIGERA Device": "🏠 IKEA DIRIGERA -laite",
        "Hub": "Keskitin",
        "Protocol": "Protokolla",
        "Device Type": "Laitetyyppi",
        "Model": "Malli",
        "Live State": "Nykyinen tila",
        "Battery": "Akku",
        "🐳 Docker Containers": "🐳 Docker-säiliöt",
        "🐳 Discover": "🐳 Etsi",
        "🔋 UPS / Power (NUT)": "🔋 UPS / Virta (NUT)",
        "🔋 Query :3493": "🔋 Kysele :3493",
        "📏 Golden Baseline & Topology Drift": "📏 Peruslinja & topologian poikkeamat",
        "Configure ASUS GT-AX6000 API Sync": "Määritä ASUS GT-AX6000 API-synkronointi",
        ".env Configuration (stays local, never committed or baked into image)": ".env-määritys (pysyy paikallisena, ei koskaan tallenneta imageen)",
        "📋 Copy .env": "📋 Kopioi .env",
        "⚙️ Open Settings Tab": "⚙️ Avaa Asetukset-välilehti",
        "🔀 Do you want to merge these devices?": "🔀 Haluatko yhdistää nämä laitteet?",
        "⇄ Swap Primary": "⇄ Vaihda ensisijainen",
        "✕ Not the Same": "✕ Ei sama laite",
        "Later": "Myöhemmin",
        "🔀 Merge Devices": "🔀 Yhdistä laitteet",
        "🔀 Review & Merge": "🔀 Tarkista & yhdistä",
        "✕ Ignore": "✕ Ohita",
        "☁️ Google Drive Cloud Backup": "☁️ Google Drive -pilvivarmuuskopio",
        "OAuth2 Client ID": "OAuth2-asiakastunnus (Client ID)",
        "OAuth2 Client Secret": "OAuth2-asiakassalaisuus (Client Secret)",
        "OAuth2 Refresh Token": "OAuth2-päivitystunnus (Refresh Token)",
        "Target Folder ID (optional)": "Kohdekansion ID (valinnainen)",
        "Direct Access Token (optional, if not using Refresh Token)": "Suora käyttövaltuus (valinnainen, jos Refresh Token ei käytössä)",
        "💾 Save Google Drive": "💾 Tallenna Google Drive",
        "🔐 Sign in with Google": "🔐 Kirjaudu Google-tilillä",
        "❓ Setup Guide": "❓ Käyttöönotto-ohje",
        "☁️ Upload Backup Now": "☁️ Lähetä varmuuskopio nyt",
        "🗑 Clear Credentials": "🗑 Tyhjennä tunnukset",
        "🔌 Test Connection": "🔌 Testaa yhteys",
        "💾 Save": "💾 Tallenna",
        "Pin a known-good Golden Baseline and compare current devices, IPs, MACs, ports, and links against it.": "Kiinnitä toimiva peruslinja ja vertaa nykyisiä laitteita, IP-osoitteita, MAC-osoitteita, portteja ja linkkejä siihen.",
        "📌 Pin Current as Baseline": "📌 Kiinnitä nykyinen peruslinjaksi",
        "🔄 Re-Check": "🔄 Tarkista uudelleen",
        "🌐 Enable IPv6 Support (IPAM & Inspector)": "🌐 Ota IPv6-tuki käyttöön (IPAM & Tarkastaja)",
        "🌐 Multi-Site Networks & Subnets (CIDR / VPN)": "🌐 Monikohdeverkot & Aliverkot (CIDR / VPN)",
        "Network Name": "Verkon nimi",
        "IPv4 CIDR": "IPv4 CIDR",
        "Site": "Kohde",
        "VLAN / Gateway": "VLAN / Yhdyskäytävä",
        "IPv6 CIDR (Optional)": "IPv6 CIDR (valinnainen)",
        "+ Add Network": "+ Lisää verkko",
        "IPv6 Address(es)": "IPv6-osoitteet"
      },
      selectOptionMap: {
        "All Events": "Kaikki tapahtumat",
        "Offline / WAN Down": "Offline / WAN poikki",
        "Online / WAN Up": "Verkossa / WAN päällä",
        "AiMesh Roaming": "AiMesh-verkkovierailu",
        "New Devices": "Uudet laitteet",
        "Service Down": "Palvelu alhaalla",
        "10G Optical / Fiber SFP+": "10G Kuitu / SFP+",
        "Discord Webhook": "Discord-webhook",
        "Telegram Bot": "Telegram-botti",
        "Home Assistant Notify": "Home Assistant -ilmoitus",
        "Generic JSON Webhook": "Yleinen JSON-webhook",
        "Off (manual / on-save only)": "Pois (vain manuaalinen / tallennuksessa)",
        "Off (manual scan only)": "Pois (vain manuaalinen skannaus)",
        "Every 2 seconds (2s)": "Joka 2. sekunti (2s)",
        "Every 3 seconds (3s)": "Joka 3. sekunti (3s)",
        "Every 5 seconds (5s)": "Joka 5. sekunti (5s)",
        "Every 10 seconds (10s)": "Joka 10. sekunti (10s)",
        "Every 15 seconds (15s)": "Joka 15. sekunti (15s)",
        "Every 1 minute (60s)": "Joka 1 minuutti (60s)",
        "Every 5 minutes (300s)": "Joka 5 minuuttia (300s)",
        "Every 15 minutes (900s)": "Joka 15 minuuttia (900s)",
        "Every 30 minutes (1800s)": "Joka 30 minuuttia (1800s)",
        "Every 24 hours": "Joka 24 tuntia",
        "Every 7 days (168h)": "Joka 7 päivää (168h)",
        "Local Auto: Off": "Paikallinen autom.: Pois",
        "Local Auto: 24h": "Paikallinen autom.: 24h",
        "Local Auto: 7d": "Paikallinen autom.: 7vrk",
        "Cloud Auto: Off": "Pilvikopiointi: Pois",
        "Cloud Auto: 24h": "Pilvikopiointi: 24h",
        "Cloud Auto: 7d": "Pilvikopiointi: 7vrk",
        "🌑 Dark (Charcoal)": "🌑 Tumma (Hiili)",
        "🌌 Dark (Navy)": "🌌 Tumma (Laivasto)",
        "☀️ Light": "☀️ Vaalea",
        "🕒 24h (22:35)": "🕒 24h (22:35)",
        "🕒 12h (10:35 PM)": "🕒 12h (10:35 PM)",
        "📅 dd-mm-yyyy (FI)": "📅 pp-kk-vvvv (FI)",
        "📅 mm-dd-yyyy (US)": "📅 kk-pp-vvvv (US)",
        "Default (All Floors)": "Oletus (kaikki kerrokset)",
        "Auto (SHA-512 / MD5)": "Automaattinen (SHA-512 / MD5)",
        "SNMPv2c (recommended)": "SNMPv2c (suositeltu)",
        "REST (v7+)": "REST (v7+)",
        "Binary API (:8728/:8729)": "Binääri-API (:8728/:8729)",
        "Access Point / Mesh": "Tukiasema / Mesh",
        "ISP Modem / ONT": "Operaattorimodeemi / ONT",
        "Managed Switch": "Hallittu kytkin",
        "Unmanaged Switch": "Hallitsematon kytkin",
        "Patch Panel / Wall Jack": "Kytkentäpaneeli / Seinärasia",
        "PC / Laptop": "PC / Kannettava",
        "PoE Injector": "PoE-injektori",
        "Server / NAS": "Palvelin / NAS",
        "Smart Home / IoT": "Älykoti / IoT",
        "🌐 Internet / WAN": "🌐 Internet / WAN",
        "📡 ISP Modem / ONT": "📡 Operaattorimodeemi / ONT",
        "🛡️ Router / Gateway": "🛡️ Reititin / Yhdyskäytävä",
        "📶 Mesh / Access Point": "📶 Mesh / Tukiasema",
        "🔀 Managed Switch": "🔀 Hallittu kytkin",
        "🔀 Unmanaged Switch": "🔀 Hallitsematon kytkin",
        "⚡ PoE Injector": "⚡ PoE-injektori",
        "🧱 Patch Panel": "🧱 Kytkentäpaneeli",
        "🖥️ Server / NAS": "🖥️ Palvelin / NAS",
        "🧩 Pi / Cluster Node": "🧩 Pi / Klusterisolmu",
        "💻 PC / Workstation": "💻 PC / Työasema",
        "🏠 Smart Home Hub": "🏠 Älykotikeskitin",
        "🔊 Google / Nest": "🔊 Google / Nest",
        "💡 IoT / Appliance": "💡 IoT / Laite",
        "📺 Media / Gaming": "📺 Media / Pelaaminen",
        "❓ Unknown Device": "❓ Tuntematon laite",
        "ASUS Router / AiMesh": "ASUS-reititin / AiMesh",
        "Managed Switch (RJ45)": "Hallittu kytkin (RJ45)",
        "Unmanaged Switch (RJ45)": "Hallitsematon kytkin (RJ45)",
        "Prusa Hexagon": "Prusa-heksagoni",
        "3D Printer": "3D-tulostin",
        "DNA Gateway": "DNA-yhdyskäytävä",
        "1GbE Ethernet": "1GbE Ethernet",
        "PoE Ethernet": "PoE Ethernet",
        "2.5GbE / 2G Link": "2.5GbE / 2G-linkki",
        "10GbE Copper / DAC": "10GbE kupari / DAC",
        "Mesh Backhaul": "Mesh-runkoyhteys",
        "VM / Virtual Bridge": "VM / Virtuaalisilta",
        "Zigbee / Matter (Smart Home)": "Zigbee / Matter (Älykoti)",
        "WAN / Fiber / Coax": "WAN / Kuitu / Koaksiaali",
        "Site-to-Site VPN": "Site-to-Site VPN",
        "Inferred (Unverified)": "Päätelty (vahvistamaton)",
        "Domain (RDAP)": "Verkkotunnus (RDAP)",
        "SSL / TLS Host": "SSL / TLS -palvelin",
        "Executive Summary": "Johdon yhteenveto",
        "Full Report": "Täysi raportti",
        "Inventory Only": "Vain inventaario",
        "Changes & Drift Only": "Vain muutokset & poikkeamat",
        "Off (Manual only)": "Pois (vain manuaalinen)",
        "SMTP (STARTTLS :587)": "SMTP (STARTTLS :587)",
        "SMTPS (SSL :465)": "SMTPS (SSL :465)",
        "Gmail (OAuth2)": "Gmail (OAuth2)",
        "Microsoft 365 (OAuth2)": "Microsoft 365 (OAuth2)"
      },
      placeholderMap: {
        "Optional — free v2 works without key": "Valinnainen — ilmainen v2 toimii ilman avainta",
        "•••••••• (saved locally; leave blank to keep)": "•••••••• (tallennettu paikallisesti; jätä tyhjäksi säilyttääksesi)",
        "1//0g... (leave blank to keep)": "1//0g... (jätä tyhjäksi säilyttääksesi)",
        "Optional Google Drive folder ID": "Valinnainen Google Drive -kansion ID",
        "ya29.... (short-lived token)": "ya29.... (lyhytikäinen tunnus)",
        "•••••••• (saved — leave blank to keep)": "•••••••• (tallennettu — jätä tyhjäksi säilyttääksesi)",
        "Administrator": "Järjestelmänvalvoja",
        "Windows SSH password": "Windows SSH-salasana",
        "Enter iLO password (leave blank to keep)": "Syötä iLO-salasana (jätä tyhjäksi säilyttääksesi)",
        "•••••••• (saved locally; leave blank or pair via button)": "•••••••• (tallennettu paikallisesti; jätä tyhjäksi tai parita painikkeella)",
        "Generated via Link-button pairing or paste existing Hue application key": "Luodaan Link-painikeparituksella tai liitä olemassa oleva Hue-sovellusavain",
        "Generated via pairing or paste existing Bearer token": "Luodaan parituksella tai liitä olemassa oleva Bearer-tunnus",
        "Enter Homey API Key": "Syötä Homey API-avain",
        "Optional PrusaLink X-Api-Key": "Valinnainen PrusaLink X-Api-Key",
        "TrueNAS API Bearer token": "TrueNAS API Bearer-tunnus",
        "Paste Home Assistant Bearer token": "Liitä Home Assistant Bearer-tunnus",
        "Optional Bearer / Bot token": "Valinnainen Bearer- / Bot-tunnus",
        "Current PIN (required when PIN is enabled)": "Nykyinen PIN (vaaditaan kun PIN on käytössä)",
        "Current PIN (optional while unlocked)": "Nykyinen PIN (valinnainen kun lukitus avattu)",
        "Not needed (no PIN set)": "Ei tarvita (PINiä ei ole asetettu)",
        "Enter new PIN": "Syötä uusi PIN",
        "Enter PIN": "Syötä PIN",
        "Enter ASUS router admin password": "Syötä ASUS-reitittimen hallintasalasana",
        "Enter Sagemcom admin password": "Syötä Sagemcom-hallintasalasana",
        "Enter SwOS password": "Syötä SwOS-salasana",
        "RouterOS password": "RouterOS-salasana",
        "Aruba switch password": "Aruba-kytkimen salasana",
        "Enter Bearer access token": "Syötä Bearer-käyttövaltuus",
        "Leave blank if unauthenticated or keep existing token": "Jätä tyhjäksi jos ei todennusta tai säilytä nykyinen",
        "Optional API token or user:pass": "Valinnainen API-tunnus tai tunnus:salasana",
        "Optional": "Valinnainen",
        "Optional for auto-refresh": "Valinnainen automaattipäivitykseen",
        "All sites if blank": "Kaikki kohteet jos tyhjä",
        "Uses device IP if blank": "Käyttää laitteen IP:tä jos tyhjä",
        "public (leave blank to keep)": "public (jätä tyhjäksi säilyttääksesi)",
        "Nebula Org ID": "Nebula-organisaation ID",
        "e.g. 123456789": "esim. 123456789",
        "e.g. CPU Temp": "esim. CPU-lämpö",
        "e.g., 192.168.0.150": "esim. 192.168.0.150",
        "e.g., 192.168.0.174": "esim. 192.168.0.174",
        "e.g., 192.168.0.180": "esim. 192.168.0.180",
        "e.g., 192.168.0.183": "esim. 192.168.0.183",
        "e.g., 192.168.0.2": "esim. 192.168.0.2",
        "e.g., 192.168.0.252": "esim. 192.168.0.252",
        "e.g., 192.168.0.253": "esim. 192.168.0.253",
        "e.g., 192.168.0.50": "esim. 192.168.0.50",
        "e.g., 192.168.88.1": "esim. 192.168.88.1",
        "e.g., 8x 1GbE or 5x 2.5GbE": "esim. 8x 1GbE tai 5x 2.5GbE",
        "e.g., Administrator": "esim. Järjestelmänvalvoja",
        "e.g., Aruba 2930F": "esim. Aruba 2930F",
        "e.g., Core CSS326": "esim. Core CSS326",
        "e.g., Core RB5009": "esim. Core RB5009",
        "e.g., http://192.168.0.10": "esim. http://192.168.0.10",
        "e.g., Netgear GS108 / TP-Link TL-SG108": "esim. Netgear GS108 / TP-Link TL-SG108",
        "e.g., Office 8-Port Unmanaged Switch": "esim. Toimiston 8-porttinen kytkin",
        "e.g., Office, Rack, Living Room": "esim. Toimisto, Räkki, Olohuone",
        "e.g. 120": "esim. 120",
        "e.g. Office": "esim. Toimisto",
        "e.g. Main House": "esim. Päärakennus",
        "e.g. 1F, 2F, B1": "esim. 1. krs, 2. krs, Kellari",
        "e.g. 10, 20 (IoT), Guest": "esim. 10, 20 (IoT), Vieras",
        "e.g. Port 3": "esim. Portti 3",
        "e.g. HQ Corporate": "esim. Pääkonttori",
        "e.g. 10.10.0.0/22": "esim. 10.10.0.0/22",
        "e.g. HQ, Branch Office": "esim. Pääkonttori, Sivukonttori",
        "e.g. HQ, Branch": "esim. Pääkonttori, Sivukonttori",
        "Gateway IP": "Yhdyskäytävän IP",
        "e.g. fd00:10::/64": "esim. fd00:10::/64",
        "e.g. fd00:10::5, 2001:db8::5": "esim. fd00:10::5, 2001:db8::5"
      },
      hintMap: {
        "Switch the interface language between English and Finnish (Suomi). Saved automatically in your browser.": "Vaihda käyttöliittymän kieli englannin ja suomen välillä. Tallennetaan automaattisesti.",
        "Configure router credentials here to pull live Wi-Fi signal (RSSI), AiMesh node roaming, DHCP hostnames, and WAN/CPU/RAM telemetry without editing .env. Settings are saved in server-side settings.json (chmod 0600 in Docker) and never sent back in plaintext.": "Määritä reitittimen tunnukset hakeaksesi Wi-Fi-signaalin (RSSI), AiMesh-verkkovierailun, DHCP-nimet ja WAN/CPU/RAM-telemetrian ilman .env-muokkausta. Asetukset tallennetaan palvelimen settings.json-tiedostoon.",
        "Receive notifications via Discord, Telegram, Home Assistant, or generic JSON webhook on new unmapped devices, critical device outages, WAN drops, AiMesh roaming, or failed service probes. Secrets stay server-side and are never returned in plaintext.": "Vastaanota ilmoituksia Discordin, Telegramin, Home Assistantin tai yleisen JSON-webhookin kautta uusista tuntemattomista laitteista, kriittisistä katkoksista, WAN-pudotuksista, AiMesh-siirtymistä tai palveluvirheistä. Salaisuudet pysyvät palvelimella.",
        "Resolves MAC OUI vendor company, country, IEEE block type/range, and randomized MAC flags via api.maclookup.app/v2 with local prefix caching and built-in OUI fallback when offline or rate-limited.": "Selvittää MAC OUI -valmistajan, maan ja satunnaistetut MAC-osoitteet api.maclookup.app/v2-rajapinnalla paikallisella välimuistilla.",
        "Automatic snapshots are saved on every manual topology save or restore (up to 10 snapshots kept). Restoring automatically backs up your current topology.json first.": "Automaattiset tilannevedokset tallennetaan jokaisella manuaalisella tallennuksella tai palautuksella (enintään 10 kpl). Palautus varmuuskopioi nykyisen topology.json-tiedoston ensin.",
        "Upload PNG, SVG, WebP, JPG, or GIF icons. Raster images are automatically resized to 64×64 PNG and SVGs are sanitized before being embedded in topology.json (click 💾 Save * in the toolbar after editing).": "Lataa PNG-, SVG-, WebP-, JPG- tai GIF-kuvakkeita. Rasterikuvat pienennetään automaattisesti 64×64 PNG-kokoon ja SVG:t puhdistetaan ennen tallennusta.",
        "Configure scheduled topology backups, background WAN latency monitoring, and wallboard auto-switching.": "Määritä ajastetut topologiavarmuuskopiot, tausta-WAN-viiveen seuranta ja seinänäytön automaattinen vaihto.",
        "Connect to PrusaLink to display printer state, nozzle/bed temperatures, and print progress.": "Yhdistä PrusaLinkiin nähdäksesi tulostimen tilan, suuttimen/alustan lämpötilat ja tulostuksen etenemisen.",
        "Connect via REST or JSON-RPC 2.0 API token to pull pool sizes, free space, scrub errors, CPU load, temperature, and TrueNAS Apps.": "Yhdistä REST- tai JSON-RPC 2.0 API-avaimella hakeaksesi altaiden koot, vapaan tilan, scrub-virheet, CPU-kuorman, lämpötilan ja TrueNAS-sovellukset.",
        "Pull live CPU, RAM, and drive usage from Windows Server / PC hosts via OpenSSH PowerShell (Get-Counter on port 22) or windows_exporter (9182).": "Hae reaaliaikainen CPU-, RAM- ja levykäyttö Windows Server / PC -koneilta OpenSSH PowerShellin (portti 22) tai windows_exporterin (9182) kautta.",
        "Pair directly with your local IKEA DIRIGERA hub over HTTPS port 8443 using 2-step OAuth2 PKCE + the physical action button on the bottom of the hub. Pulls Zigbee/Matter devices, rooms, reachability, and battery levels.": "Parita suoraan paikallisen IKEA DIRIGERA -keskittimen kanssa HTTPS-portissa 8443 OAuth2 PKCE:llä ja pohjan painikkeella. Hakee Zigbee/Matter-laitteet, huoneet, tilan ja akkutasot.",
        "Pair directly with your local Philips Hue Bridge over CLIP API v2 (HTTPS port 443, or HTTP 80) using the physical Link button on top of the Bridge. Pulls Zigbee lights, plugs, switches, motion sensors, rooms, reachability, and battery levels.": "Parita paikallisen Philips Hue -sillan kanssa CLIP API v2:lla painamalla sillan Link-painiketta. Hakee valot, pistorasiat, kytkimet, liiketunnistimet, huoneet ja akkutasot.",
        "Connect to your Sagemcom F-3896 (/ws JSON-RPC API, e.g. http://192.168.100.1) to pull DOCSIS downstream/upstream channels, SNR (dB), power levels (dBmV), uncorrectables, and modem uptime.": "Yhdistä Sagemcom F-3896 -modeemiin (/ws JSON-RPC API, esim. http://192.168.100.1) hakeaksesi DOCSIS-kanavat, SNR-arvot, tehotasot, korjaamattomat virheet ja käyttöajan.",
        "Poll SNMPv1/v2c devices (MikroTik, managed switches, NAS, servers) for system health (sysName, sysDescr, sysUpTime, IF-MIB interfaces) and add custom per-device OID queries.": "Kysele SNMPv1/v2c-laitteita (MikroTik, hallitut kytkimet, NAS, palvelimet) järjestelmä- ja porttitietojen osalta sekä lisää mukautettuja OID-kyselyitä.",
        "Connect to HPE iLO 4 / iLO 5 / iLO 6 (/redfish/v1/) on MicroServers or ProLiant hosts to pull server model, iLO firmware, health, CPU/RAM, temperatures, fans, and power draw.": "Yhdistä HPE iLO 4/5/6 Redfish-rajapintaan (/redfish/v1/) hakeaksesi palvelimen mallin, iLO-version, kunnon, CPU/RAM-tiedot, lämpötilat, tuulettimet ja tehonkulutuksen.",
        "Connect to MikroTik SwitchOS / SwOS Lite (CSS326, CRS3xx, RB260GS) via HTTP Digest (/sys.b & /link.b) to pull board info, SwOS version, temperature, and live port states into the Switchpanel.": "Yhdistä MikroTik SwitchOS / SwOS Lite -kytkimiin HTTP Digestillä (/sys.b & /link.b) hakeaksesi mallin, SwOS-version, lämpötilan ja porttitilat kytkinpaneeliin.",
        "Connect to MikroTik RouterOS routers & CRS switches via v7 REST API (/rest/...) or classic Binary/TLS API (:8728/:8729) to pull CPU, RAM, uptime, and interface states into the Switchpanel.": "Yhdistä MikroTik RouterOS -reitittimiin & CRS-kytkimiin v7 REST API:lla (/rest/...) tai Binary/TLS API:lla (:8728/:8729) hakeaksesi CPU-, RAM- ja porttitiedot.",
        "Connect to Zyxel Nebula Control Center (api.nebula.zyxel.com) using your Open API key and Organization ID to sync Nebula-managed switches, gateways, and APs.": "Yhdistä Zyxel Nebula Control Centeriin (api.nebula.zyxel.com) API-avaimella ja organisaatio-ID:llä synkronoidaksesi Nebula-laitteet.",
        "Connect to HPE Aruba AOS-S switches (2530 / 2540 / 2930F / 3810M / 5400R) via REST API (/rest/v7/) to pull firmware, port states, speeds, and PoE draw into the Switchpanel.": "Yhdistä HPE Aruba AOS-S -kytkimiin REST API:lla (/rest/v7/) hakeaksesi laiteohjelmiston, porttitilat, nopeudet ja PoE-kulutuksen kytkinpaneeliin.",
        "Connect to HPE Aruba Central REST API (/monitoring/v2/aps) via Bearer Access Token (and optional OAuth2 refresh credentials) to sync Aruba Access Points, firmware, sites, and client counts.": "Yhdistä HPE Aruba Central REST API:in (/monitoring/v2/aps) Bearer-tunnuksella synkronoidaksesi Aruba-tukiasemat, laiteohjelmiston, kohteet ja asiakasmäärät.",
        "Connect to your local Athom Homey / Homey Pro (https://api.developer.homey.app/) using a Bearer API key to sync zones, Zigbee/Z-Wave/Matter devices, battery levels, and states onto the map & Zigbee tab.": "Yhdistä paikalliseen Athom Homey / Homey Prohon API-avaimella synkronoidaksesi huoneet, Zigbee/Z-Wave/Matter-laitteet, akkutasot ja tilat kartalle & Zigbee-välilehdelle.",
        "Connect to your self-hosted Speedtest Tracker instance (e.g. http://192.168.0.2) to pull download/upload Mbps, ping latency, and historical results into 📊 Stats → ISP Speedtest History.": "Yhdistä omaan Speedtest Tracker -palvelimeen (esim. http://192.168.0.2) tuodaksesi lataus-/lähetysnopeudet, viiveet ja historian Tilastot-välilehdelle.",
        "Connect to Home Assistant (e.g. 192.168.0.115:8123) with a Long-Lived Access Token to pull per-room Nedis Zigbee thermostat temperatures/states, plus optional passive Matter / Thread mDNS discovery.": "Yhdistä Home Assistantiin (esim. 192.168.0.115:8123) Long-Lived-tunnuksella hakeaksesi huonekohtaiset Nedis-termostaatit sekä valinnaisen Matter / Thread mDNS-etsinnän.",
        "Overlay a home floorplan (PNG, JPG, WebP, or sanitized SVG) behind room zones and device cards. Click 💾 Save * in the toolbar after adjusting position/scale to persist to topology.json.": "Aseta kodin pohjapiirros (PNG, JPG, WebP tai SVG) huonevyöhykkeiden ja laitekorttien taustalle. Klikkaa 💾 Tallenna* muokkauksen jälkeen.",
        "Protect mutating actions (saving topology, backups, settings, image uploads, Wake-on-LAN) with a salted PBKDF2-SHA256 Admin PIN. Read-only viewers can still browse the map, IPAM grid, Live Stats, and exports.": "Suojaa muokkaustoiminnot (tallennus, varmuuskopiot, asetukset, kuvien lataus, Wake-on-LAN) PBKDF2-SHA256 Admin-PIN-koodilla.",
        "Combine randomized-MAC / dual-NIC duplicates (e.g. a phone's new IP card and its saved device card) without losing data. Every merge keeps a reversible snapshot so you can unmerge anytime.": "Yhdistä satunnaistetun MAC-osoitteen tai kahden verkkokortin kaksoiskappaleet menettämättä tietoja. Jokainen yhdistäminen on peruttavissa.",
        "Short-press the round action button on the bottom of your IKEA DIRIGERA hub within 60 seconds, then click ✅ 2. Complete Pairing.": "Paina IKEA DIRIGERA -keskittimen pohjassa olevaa pyöreää painiketta lyhyesti 60 sekunnin sisällä ja klikkaa ✅ 2. Viimeistele paritus.",
        "Press the round Link button on top of your Philips Hue Bridge, then click 🔗 Pair within 30 seconds.": "Paina Philips Hue -sillan päällä olevaa pyöreää Link-painiketta ja klikkaa 🔗 Parita 30 sekunnin sisällä.",
        "Connect directly to Google Drive v3 API using OAuth2 credentials so cloud backups work inside Docker without the external gdrive CLI.": "Yhdistä suoraan Google Drive v3 API:in OAuth2-tunnuksilla, jotta pilvivarmuuskopiot toimivat Dockerissa ilman ulkoista gdrive CLI:tä.",
        "Configure background WAN latency monitoring and wallboard auto-switching.": "Määritä tausta-WAN-viiveen seuranta ja seinänäytön automaattinen vaihto.",
        "Define named networks and custom CIDRs (e.g., 10.10.0.0/22, 192.168.50.0/24) across multiple Sites and Site-to-Site VPNs for IPAM and multi-site filtering.": "Määritä nimetyt verkot ja mukautetut CIDR-aliverkot (esim. 10.10.0.0/22, 192.168.50.0/24) useiden kohteiden ja Site-to-Site VPN -yhteyksien välillä IPAMia ja kohdesuodatusta varten.",
        "Generate Executive Summary, Full, Inventory Only, or Changes & Drift reports in PDF or XML and deliver them on a schedule via SMTP/SMTPS, Gmail OAuth2, or Microsoft 365 OAuth2.": "Luo johdon yhteenveto-, täysi-, inventaario- tai muutosraportti PDF- tai XML-muodossa ja lähetä se ajastetusti SMTP/SMTPS:n, Gmail OAuth2:n tai Microsoft 365 OAuth2:n kautta."
      }
    }
  };

  let currentLang = "en";
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && TRANSLATIONS[saved]) currentLang = saved;
  } catch {}

  let currentTimeFormat = "24h";
  try {
    const savedTf = localStorage.getItem(TIME_FORMAT_KEY);
    if (savedTf === "12h" || savedTf === "24h") currentTimeFormat = savedTf;
  } catch {}

  function getTimeFormat() {
    return currentTimeFormat;
  }

  function setTimeFormat(fmt) {
    if (fmt !== "12h" && fmt !== "24h") return;
    currentTimeFormat = fmt;
    try { localStorage.setItem(TIME_FORMAT_KEY, fmt); } catch {}
  }

  let currentDateFormat = "dmy";
  try {
    const savedDf = localStorage.getItem(DATE_FORMAT_KEY);
    if (savedDf === "dmy" || savedDf === "mdy") currentDateFormat = savedDf;
  } catch {}

  function getDateFormat() {
    return currentDateFormat;
  }

  function setDateFormat(fmt) {
    if (fmt !== "dmy" && fmt !== "mdy") return;
    currentDateFormat = fmt;
    try { localStorage.setItem(DATE_FORMAT_KEY, fmt); } catch {}
  }

  function formatDate(val) {
    if (!val) return "";
    const s = String(val).trim();
    const isoMatch = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (isoMatch) {
      const [, y, m, d] = isoMatch;
      return currentDateFormat === "mdy" ? `${m}-${d}-${y}` : `${d}-${m}-${y}`;
    }
    const dObj = val instanceof Date ? val : new Date(val);
    if (isNaN(dObj.getTime())) return s;
    const dd = String(dObj.getDate()).padStart(2, "0");
    const mm = String(dObj.getMonth() + 1).padStart(2, "0");
    const yyyy = String(dObj.getFullYear());
    return currentDateFormat === "mdy" ? `${mm}-${dd}-${yyyy}` : `${dd}-${mm}-${yyyy}`;
  }

  function getLocaleTag() {
    if (currentLang === "fi") return "fi-FI";
    if (currentLang === "sv") return "sv-SE";
    if (currentLang === "de") return "de-DE";
    return "en-US";
  }

  function formatTime(tsOrMs, extraOpts = {}) {
    if (!tsOrMs) return "";
    const d = tsOrMs instanceof Date ? tsOrMs : new Date(tsOrMs);
    if (isNaN(d.getTime())) return "";
    const hour12 = currentTimeFormat === "12h";
    return d.toLocaleTimeString(getLocaleTag(), { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12, ...extraOpts });
  }

  function formatDateTime(tsOrMs, extraOpts = {}) {
    if (!tsOrMs) return "";
    const d = tsOrMs instanceof Date ? tsOrMs : new Date(tsOrMs);
    if (isNaN(d.getTime())) return String(tsOrMs);
    const datePart = formatDate(d);
    const hour12 = currentTimeFormat === "12h";
    const timePart = d.toLocaleTimeString(getLocaleTag(), { hour: "2-digit", minute: "2-digit", hour12, ...extraOpts });
    return `${datePart} ${timePart}`;
  }

  function formatUptime(str) {
    const s = String(str || "");
    if (!s || currentLang === "en") return s;
    const dayUnit = getDict(currentLang).ui?.dayShort || "d";
    return s.replace(/(\d+)\s*d\b/g, `$1${dayUnit}`);
  }

  function getLang() {
    return currentLang;
  }

  function getDict(lang = currentLang) {
    return TRANSLATIONS[lang] || TRANSLATIONS.en;
  }

  function t(path, fallback = "") {
    const parts = String(path || "").split(".");
    let cur = getDict(currentLang);
    for (const p of parts) {
      if (cur && typeof cur === "object" && p in cur) cur = cur[p];
      else { cur = undefined; break; }
    }
    if (typeof cur === "string") return cur;
    let enCur = TRANSLATIONS.en;
    for (const p of parts) {
      if (enCur && typeof enCur === "object" && p in enCur) enCur = enCur[p];
      else { enCur = undefined; break; }
    }
    return typeof enCur === "string" ? enCur : (fallback || path);
  }

  function translateElementsByTextMap(selectors, map) {
    document.querySelectorAll(selectors).forEach(el => {
      if (el.classList?.contains("settings-subtab-btn")) return;
      if (el.id && el.id.endsWith("-badge")) {
        const cur = el.textContent.trim();
        if (!el.dataset.i18nBadgeOrig && (cur === "Not Paired" || cur === "Not Configured")) {
          el.dataset.i18nBadgeOrig = cur;
        }
        const orig = el.dataset.i18nBadgeOrig || cur;
        if (orig === "Not Paired") el.textContent = t("ui.notPairedLabel", "Not Paired");
        else if (orig === "Not Configured") el.textContent = t("ui.notConfiguredLabel", "Not Configured");
        return;
      }
      if (el.hasAttribute && el.hasAttribute("data-i18n-skip")) return;
      if (el.tagName === "LABEL" && el.querySelector("input, select")) {
        const nodes = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
        nodes.forEach(tn => {
          if (!tn._origI18n) tn._origI18n = tn.textContent;
          const trimmed = tn._origI18n.trim();
          tn.textContent = (map[trimmed] ? ` ${map[trimmed]}` : tn._origI18n);
        });
        return;
      }
      if (el.classList?.contains("leg-item")) {
        const nodes = [...el.childNodes].filter(n => n.nodeType === 3 && n.textContent.trim());
        nodes.forEach(tn => {
          if (!tn._origI18n) tn._origI18n = tn.textContent;
          const trimmed = tn._origI18n.trim();
          tn.textContent = map[trimmed] || tn._origI18n;
        });
        return;
      }
      if (el.children.length > 0) {
        if (el.closest?.("#settings-about-card") && el.tagName === "SPAN") {
          if (!el.dataset.i18nHtmlOrig) el.dataset.i18nHtmlOrig = el.innerHTML;
          if (!el.dataset.i18nOrig) el.dataset.i18nOrig = el.textContent.trim();
          const orig = el.dataset.i18nOrig;
          if (currentLang === "en" || !map[orig]) {
            el.innerHTML = el.dataset.i18nHtmlOrig;
          } else {
            el.textContent = map[orig];
          }
        }
        return;
      }
      if (!el.dataset.i18nOrig) el.dataset.i18nOrig = el.textContent.trim();
      const orig = el.dataset.i18nOrig;
      el.textContent = map[orig] || orig;
    });
  }

  let isApplying = false;
  function apply(lang = currentLang, opts = {}) {
    if (isApplying) return;
    isApplying = true;
    try {
    if (TRANSLATIONS[lang]) currentLang = lang;
    const dict = getDict(currentLang);

    for (const [id, txt] of Object.entries(dict.ids || {})) {
      const el = document.getElementById(id);
      if (el) el.textContent = txt;
    }

    const searchEl = document.getElementById("search");
    if (searchEl && dict.searchPlaceholder) searchEl.placeholder = dict.searchPlaceholder;

    const menuMap = {
      "#menu-view .tb-menu-btn": dict.menus?.view,
      "#menu-sync .tb-menu-btn": dict.menus?.sync,
      "#menu-edit .tb-menu-btn": dict.menus?.edit,
      "#menu-export .tb-menu-btn": dict.menus?.export
    };
    for (const [sel, txt] of Object.entries(menuMap)) {
      const el = document.querySelector(sel);
      if (el && txt) el.textContent = txt;
    }

    const viewLabels = document.querySelectorAll("#menu-view .tb-drop-row > span:not(#lbl-viz-layout)");
    viewLabels.forEach((sp, i) => {
      if (dict.viewLabels?.[i]) sp.textContent = dict.viewLabels[i];
    });
    const editLayoutSpan = document.getElementById("lbl-viz-layout") || document.querySelector("#menu-edit .tb-drop-row > span");
    if (editLayoutSpan && dict.editLayoutLabel) editLayoutSpan.textContent = dict.editLayoutLabel;

    const hudTitleSpan = document.querySelector("#live-hud .hud-head > span");
    if (hudTitleSpan && dict.liveHudTitle) hudTitleSpan.textContent = dict.liveHudTitle;

    const siteAllOpt = document.querySelector("#filter-site option[value='all']");
    if (siteAllOpt && dict.ui?.allSitesPrefix) {
      const m = siteAllOpt.textContent.match(/\(\d+\)/);
      siteAllOpt.textContent = m ? `${dict.ui.allSitesPrefix} ${m[0]}` : dict.ui.allSitesPrefix;
    }

    document.querySelectorAll("#filter-cat option").forEach(opt => {
      if (dict.categories?.[opt.value]) opt.textContent = dict.categories[opt.value];
    });
    document.querySelectorAll("#filter-status option").forEach(opt => {
      if (dict.statusFilter?.[opt.value]) opt.textContent = dict.statusFilter[opt.value];
    });
    document.querySelectorAll("#viz-lens option").forEach(opt => {
      if (dict.lens?.[opt.value]) opt.textContent = dict.lens[opt.value];
    });
    document.querySelectorAll("#viz-route option").forEach(opt => {
      if (dict.route?.[opt.value]) opt.textContent = dict.route[opt.value];
    });
    document.querySelectorAll("#viz-layout option").forEach(opt => {
      if (dict.layoutOpts && (opt.value in dict.layoutOpts)) opt.textContent = dict.layoutOpts[opt.value];
    });
    document.querySelectorAll("#viz-theme option, #theme-select option").forEach(opt => {
      if (dict.theme?.[opt.value]) opt.textContent = dict.theme[opt.value];
    });
    document.querySelectorAll("#ipam-filter option").forEach(opt => {
      if (dict.ipamFilter?.[opt.value]) opt.textContent = dict.ipamFilter[opt.value];
    });

    document.querySelectorAll("#table-view .inv-table thead th").forEach((th, i) => {
      if (dict.tableHeaders?.[i]) th.textContent = dict.tableHeaders[i];
    });
    document.querySelectorAll("#zigbee-view .inv-table thead th").forEach((th, i) => {
      if (dict.zigbeeHeaders?.[i]) th.textContent = dict.zigbeeHeaders[i];
    });
    document.querySelectorAll("#settings-jump-bar .settings-subtab-btn").forEach(btn => {
      const c = btn.dataset.cat;
      if (c && dict.settingsSubtabs?.[c]) btn.textContent = dict.settingsSubtabs[c];
    });

    translateElementsByTextMap(
      "#map-legend .leg-item, #apps-menu .hint, #stats-view h2, #stats-view .hint, #stats-view button.btn, #stats-view .badge, #stats-view div[style*='font-weight:600'], #rack-view h2, #rack-view .hint, #ipam-view h2, #zigbee-view h2, #help-guide-modal h3, #help-guide-modal .kv-box > div:first-child, #help-guide-modal .kv-row > span:last-child, #help-guide-modal button.btn, #win-help-modal h3, #win-help-modal .kv-box > div > b, #win-help-modal button.btn, #scan-help-modal h3, #scan-help-modal label, #scan-help-modal button.btn, #asus-help-modal h3, #asus-help-modal label, #asus-help-modal button.btn, #merge-suggest-modal h3, #merge-suggest-modal button.btn, #merge-suggest-modal .merge-reason-badge, #baseline-modal h3, #baseline-modal p.hint, #baseline-modal button.btn, #wifi-planner-modal h3, #wifi-planner-modal .modal-actions .hint, #wifi-planner-modal button.btn, #pin-modal h3, #pin-modal p.hint, #pin-modal label, #pin-modal button.btn, #merge-modal h3, #settings-view h2, #settings-view button.btn, #settings-view label, #settings-view .badge, #settings-view div.hint, #settings-view div[style*='font-weight:600'], #settings-about-card .kv-row > span",
      dict.textMap || {}
    );

    const asusHelpHints = document.querySelectorAll("#asus-help-modal p.hint");
    if (asusHelpHints.length >= 2) {
      if (!asusHelpHints[0]._origI18nHtml) asusHelpHints[0]._origI18nHtml = asusHelpHints[0].innerHTML;
      if (!asusHelpHints[1]._origI18nHtml) asusHelpHints[1]._origI18nHtml = asusHelpHints[1].innerHTML;
      const customAsus = dict.htmlSnippets?.asusHelpHints;
      if (currentLang !== "en" && Array.isArray(customAsus) && customAsus.length >= 2) {
        asusHelpHints[0].innerHTML = customAsus[0];
        asusHelpHints[1].innerHTML = customAsus[1];
      } else if (currentLang === "fi") {
        asusHelpHints[0].innerHTML = "Lisää nämä rivit <code>.env</code>-tiedostoon <code>docker-compose.yml</code>-tiedoston viereen Docker-isännällä ja käynnistä kontti uudelleen hakeaksesi AiMesh-verkkovierailun, RSSI:n, DHCP-vuokrat ja WAN/CPU/RAM-telemetrian:";
        asusHelpHints[1].innerHTML = "Aja sitten <code>docker compose up -d --build</code> ja klikkaa <b>📡 Synkronoi ASUS</b> uudelleen.";
      } else {
        asusHelpHints[0].innerHTML = asusHelpHints[0]._origI18nHtml;
        asusHelpHints[1].innerHTML = asusHelpHints[1]._origI18nHtml;
      }
    }

    const mergeSuggestHint = document.querySelector("#merge-suggest-modal p.hint");
    if (mergeSuggestHint) {
      if (!mergeSuggestHint._origI18nHtml) mergeSuggestHint._origI18nHtml = mergeSuggestHint.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.mergeSuggestHint) {
        mergeSuggestHint.innerHTML = dict.htmlSnippets.mergeSuggestHint;
      } else if (currentLang === "fi") {
        mergeSuggestHint.innerHTML = "Nämä kaksi laitetta näyttävät edustavan samaa fyysistä laitteistoa. Yhdistäminen säilyttää ensisijaisen kortin nimen, kuvakkeen, kuvan ja sijainnin samalla kun MAC- ja IP-osoitteet sekä tila yhdistetään (peruttavissa milloin tahansa Asetuksissa).";
      } else {
        mergeSuggestHint.innerHTML = mergeSuggestHint._origI18nHtml;
      }
    }

    const gdriveGuideBox = document.getElementById("gdrive-guide-box");
    if (gdriveGuideBox) {
      const gt = document.getElementById("gdrive-guide-title");
      const gw = document.getElementById("gdrive-guide-why");
      const gs = document.getElementById("gdrive-guide-steps");
      const cb = document.getElementById("btn-copy-gdrive-redirect");
      const customGd = dict.htmlSnippets?.gdriveGuide;
      if (gt) {
        if (!gt._orig) gt._orig = gt.textContent;
        gt.textContent = (currentLang !== "en" && customGd?.title)
          ? customGd.title
          : (currentLang === "fi" ? "Google Driven yhdistäminen (kertaluontoinen asennus)" : gt._orig);
      }
      if (gw) {
        if (!gw._orig) gw._orig = gw.textContent;
        gw.textContent = (currentLang !== "en" && customGd?.why)
          ? customGd.why
          : (currentLang === "fi"
            ? "Google ei salli itseisännöityjen lähiverkkosovellusten sisällyttää jaettua Client Secretiä tai käyttää lähiverkon IP-osoitteita ilman omaa OAuth2-asiakastunnusta. Kun luot maksuttoman henkilökohtaisen OAuth2-tunnuksen, voit kirjautua sisään yhdellä klikkauksella Google-tililläsi."
            : gw._orig);
      }
      if (gs) {
        if (!gs._orig) gs._orig = gs.innerHTML;
        const curUri = `${location.origin}/api/cloud-backup/oauth-callback`;
        if (currentLang !== "en" && customGd?.stepsHtml) {
          gs.innerHTML = customGd.stepsHtml.replace(/__CUR_URI__/g, curUri);
          document.getElementById("btn-copy-gdrive-redirect")?.addEventListener("click", async () => {
            try { await navigator.clipboard.writeText(curUri); } catch {}
          });
        } else if (currentLang === "fi") {
          gs.innerHTML =
            `<li>Avaa <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com" target="_blank" rel="noopener">Google Cloud Console → Google Drive API</a> ja klikkaa <b>Enable</b> (Ota käyttöön).</li>` +
            `<li>Siirry kohtaan <b>APIs &amp; Services → OAuth consent screen</b> (External → lisää oma Gmailisi kohtaan <i>Test users</i>).</li>` +
            `<li>Siirry kohtaan <b>Credentials → Create Credentials → OAuth client ID</b> (Tyyppi: <b>Web application</b>) ja lisää tämä <b>Authorized redirect URI</b>:<br/><code id="gdrive-redirect-uri-code">${curUri}</code> <button type="button" class="btn xs" id="btn-copy-gdrive-redirect">📋 Kopioi</button></li>` +
            `<li>Liitä <b>Client ID</b> ja <b>Client Secret</b> ylle, klikkaa <b>💾 Tallenna Google Drive</b> ja sen jälkeen <b>🔐 Kirjaudu Google-tilillä</b>.</li>`;
          document.getElementById("btn-copy-gdrive-redirect")?.addEventListener("click", async () => {
            try { await navigator.clipboard.writeText(curUri); } catch {}
          });
        } else {
          gs.innerHTML = gs._orig;
          const codeEl = document.getElementById("gdrive-redirect-uri-code");
          if (codeEl) codeEl.textContent = curUri;
        }
      }
      if (cb) {
        if (currentLang !== "en" && customGd?.copyBtn) cb.textContent = customGd.copyBtn;
        else if (currentLang === "fi") cb.textContent = "📋 Kopioi";
      }
    }

    const scanHelpHints = document.querySelectorAll("#scan-help-modal p.hint");
    if (scanHelpHints.length >= 2) {
      if (!scanHelpHints[0]._origI18nHtml) scanHelpHints[0]._origI18nHtml = scanHelpHints[0].innerHTML;
      if (!scanHelpHints[1]._origI18nHtml) scanHelpHints[1]._origI18nHtml = scanHelpHints[1].innerHTML;
      const customScan = dict.htmlSnippets?.scanHelpHints;
      if (currentLang !== "en" && Array.isArray(customScan) && customScan.length >= 2) {
        scanHelpHints[0].innerHTML = customScan[0];
        scanHelpHints[1].innerHTML = customScan[1];
      } else if (currentLang === "fi") {
        scanHelpHints[0].innerHTML = "Selaimet eivät voi ajaa ICMP/ARP-skannauksia suoraan. Käynnistä kevyt paikallinen apuskripti Lanmap-kansiossa kerran ja klikkaa <b>Skannaa</b> milloin tahansa:";
        scanHelpHints[1].innerHTML = "Tai aja kertaluontoinen pikaskannaus PowerShellissä ja päivitä sivu: <code>.\\quick-check.ps1</code>";
      } else {
        scanHelpHints[0].innerHTML = scanHelpHints[0]._origI18nHtml;
        scanHelpHints[1].innerHTML = scanHelpHints[1]._origI18nHtml;
      }
    }

    const helpGuideBody = document.querySelector("#help-guide-modal .modal > div");
    if (helpGuideBody) {
      helpGuideBody.querySelectorAll(".kv-box").forEach((box, idx) => {
        if (idx === 2) {
          box.querySelectorAll(":scope > div:not(:first-child)").forEach((d, j) => {
            if (!d._origI18nHtml) d._origI18nHtml = d.innerHTML;
            if (currentLang === "en") { d.innerHTML = d._origI18nHtml; return; }
            const guides = dict.htmlSnippets?.helpGuideItems || (currentLang === "fi" ? [
              "<b>Windows Server (SSH Get-Counter):</b> Ota OpenSSH Server käyttöön (<code>Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0</code>, <code>Start-Service sshd</code>), avaa TCP <code>22</code> ja syötä tunnus/salasana asetuksissa.",
              "<b>TrueNAS SCALE (24.x / 25.x+):</b> Luo API-avain kohdassa <i>Credentials → API Keys</i>, syötä IP asetuksissa ja klikkaa <b>🔌 Testaa TrueNAS</b>. Tukee REST &amp; WebSocket JSON-RPC 2.0 (<code>pool.query</code>, <code>app.query</code>).",
              "<b>IKEA DIRIGERA:</b> Syötä keskittimen IP, klikkaa <b>1. Aloita paritus</b>, paina keskittimen pohjapainiketta lyhyesti ja klikkaa <b>2. Viimeistele paritus</b>.",
              "<b>Philips Hue -silta:</b> Klikkaa <b>Etsi silta</b> (tai syötä IP), paina sillan päällä olevaa pyöreää <b>Link</b>-painiketta ja klikkaa <b>🔗 Parita</b> 30s sisällä.",
              "<b>NUT UPS / Pi-hole / AdGuard:</b> Kysele NUT-tilaa TCP-portissa <code>:3493</code> laitteen tarkastajassa tai määritä Pi-hole/AdGuard-URL asetuksissa nähdäksesi DNS-tilastot."
            ] : null);
            if (guides?.[j]) d.innerHTML = guides[j];
          });
        } else if (idx === 3) {
          const hintDiv = box.querySelector(":scope > .hint");
          if (hintDiv) {
            if (!hintDiv._origI18nHtml) hintDiv._origI18nHtml = hintDiv.innerHTML;
            if (currentLang !== "en" && dict.htmlSnippets?.helpGuideApiHint) {
              hintDiv.innerHTML = dict.htmlSnippets.helpGuideApiHint;
            } else if (currentLang === "fi") {
              hintDiv.innerHTML = "Luo staattinen API-avain kohdassa <b>⚙️ Asetukset → Admin-PIN</b> ja välitä se muodossa <code>X-Api-Key: lm_...</code> tai <code>Authorization: Bearer lm_...</code>.";
            } else {
              hintDiv.innerHTML = hintDiv._origI18nHtml;
            }
          }
          const rows = box.querySelectorAll(".kv-row");
          const apiRows = dict.htmlSnippets?.helpGuideApiRows;
          rows.forEach(r => {
            const code = r.querySelector("code")?.textContent?.trim();
            const sp = r.querySelector("span");
            if (!sp) return;
            if (!sp._origI18nHtml) sp._origI18nHtml = sp.innerHTML;
            if (currentLang === "en") { sp.innerHTML = sp._origI18nHtml; return; }
            if (apiRows && code && apiRows[code]) {
              sp.innerHTML = apiRows[code];
            } else if (currentLang === "fi") {
              if (code === "GET /api/v1/devices") sp.innerHTML = "Listaa kaikki laitteet (tai <code>/api/v1/devices/{id}</code>)";
              else if (code === "POST /api/v1/webhook/event") sp.innerHTML = "Lähetä tapahtuma <code>{\"nodeId\",\"title\",\"detail\",\"kind\"}</code>";
            }
          });
        }
      });
    }

    const optMap = dict.selectOptionMap || {};
    document.querySelectorAll("#settings-view select option, #stats-view select option").forEach(opt => {
      if (!opt.dataset.i18nOptOrig) opt.dataset.i18nOptOrig = opt.textContent.trim();
      const orig = opt.dataset.i18nOptOrig;
      opt.textContent = currentLang === "en" ? orig : (optMap[orig] || orig);
    });

    const phMap = dict.placeholderMap || {};
    document.querySelectorAll("#settings-view input[placeholder], #pin-modal input[placeholder]").forEach(inp => {
      if (!inp.dataset.i18nPhOrig) inp.dataset.i18nPhOrig = inp.placeholder;
      const orig = inp.dataset.i18nPhOrig;
      inp.placeholder = currentLang === "en" ? orig : (phMap[orig] || orig);
    });

    const winHelpP = document.querySelector("#win-help-modal p.hint");
    if (winHelpP) {
      if (!winHelpP._origI18nHtml) winHelpP._origI18nHtml = winHelpP.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.winHelpP) {
        winHelpP.innerHTML = dict.htmlSnippets.winHelpP;
      } else if (currentLang === "fi") {
        winHelpP.innerHTML = "Suorita nämä komennot <b>järjestelmänvalvojan PowerShell</b>-ikkunassa Windows-palvelimella / PC:llä, jotta LanMap voi kysellä <code>Get-Counter</code> &amp; <code>Get-CimInstance</code> -tietoja SSH-portissa 22.";
      } else {
        winHelpP.innerHTML = winHelpP._origI18nHtml;
      }
    }
    const winHelpNote = document.querySelector("#win-help-modal .kv-box > div.hint");
    if (winHelpNote) {
      if (!winHelpNote._origI18nHtml) winHelpNote._origI18nHtml = winHelpNote.innerHTML;
      if (currentLang !== "en" && dict.htmlSnippets?.winHelpNote) {
        winHelpNote.innerHTML = dict.htmlSnippets.winHelpNote;
      } else if (currentLang === "fi") {
        winHelpNote.innerHTML = "<b>Huom:</b> Käytä Windowsin paikallista tai toimialuetunnusta (esim. <code>Administrator</code> tai <code>DOMAIN\\user</code>) ja salasanaa asetuksissa, aseta portiksi <code>22</code> ja klikkaa <b>🔌 Testaa Windows</b>. (Vaihtoehtoisesti voit ajaa Prometheus <code>windows_exporter</code>-palvelua portissa <code>9182</code> tai LibreHardwareMonitoria portissa <code>8085</code>.)";
      } else {
        winHelpNote.innerHTML = winHelpNote._origI18nHtml;
      }
    }

    const hMap = dict.hintMap || {};
    const fiHMap = TRANSLATIONS.fi?.hintMap || {};
    document.querySelectorAll("#settings-view p.hint, #settings-view div.hint").forEach(p => {
      if (!p._origI18nHtml) p._origI18nHtml = p.innerHTML;
      const norm = p.textContent.replace(/\s+/g, " ").trim();
      if (!p.dataset.i18nNorm) p.dataset.i18nNorm = norm;
      const key = p.dataset.i18nNorm;
      if (currentLang === "en") {
        if (fiHMap[key]) p.innerHTML = p._origI18nHtml;
      } else if (hMap[key]) {
        p.textContent = hMap[key];
      }
    });

    const rackSum = document.getElementById("rack-summary");
    if (rackSum && ["Loading…", "Ladataan…", "Laddar…", "Wird geladen…"].includes(rackSum.textContent.trim()) && dict.ui?.loading) {
      rackSum.textContent = dict.ui.loading;
    }

    const inspTitle = document.getElementById("insp-title");
    if (inspTitle && !opts.hasSelection && dict.ui?.topologyOverview) {
      inspTitle.textContent = dict.ui.topologyOverview;
    }
    const btnToggleInsp = document.getElementById("btn-toggle-inspector");
    if (btnToggleInsp && dict.ui) {
      const hidden = document.body.classList.contains("insp-collapsed");
      btnToggleInsp.textContent = hidden ? dict.ui.showPanel : dict.ui.hidePanel;
    }
    translateInspector();
    window.LanMapViz?.renderWbRotationList?.();
    window.LanMapMerge?.renderSettingsMerge?.();
    window.LanMapLive?.refreshBadges?.();
    window.LanMapPro?.refreshBadges?.();
    window.LanMapDirigera?.refreshBadge?.();
    window.LanMapHue?.refreshBadge?.();
    window.LanMapHA?.refreshBadge?.();
    window.LanMapMedia?.syncFloorplanUi?.();
    window.LanMapApp?.refreshSettingsBadges?.();
    } finally {
      isApplying = false;
    }
  }

  function translateInspector() {
    const dict = getDict(currentLang);
    const map = dict.textMap || {};
    translateElementsByTextMap(
      "#insp-body label, #insp-body button.btn, #insp-body .kv-box > div, #insp-body .kv-row > span:first-child, #insp-body .hint, #insp-body .patch-head > span, #insp-body div[style*='text-transform:uppercase'], #insp-body span[style*='text-transform:uppercase']",
      map
    );
    const phMap = dict.placeholderMap || {};
    document.querySelectorAll("#insp-body input[placeholder], #insp-body textarea[placeholder]").forEach(inp => {
      if (!inp.dataset.i18nPhOrig) inp.dataset.i18nPhOrig = inp.placeholder;
      const orig = inp.dataset.i18nPhOrig;
      inp.placeholder = currentLang === "en" ? orig : (phMap[orig] || orig);
    });
    const optMap = dict.selectOptionMap || {};
    document.querySelectorAll("#insp-body optgroup[label]").forEach(og => {
      if (!og.dataset.i18nOgOrig) og.dataset.i18nOgOrig = og.label;
      const orig = og.dataset.i18nOgOrig;
      og.label = currentLang === "en" ? orig : (map[orig] || orig);
    });
    document.querySelectorAll("#insp-body select option").forEach(opt => {
      if (!opt.dataset.i18nOptOrig) opt.dataset.i18nOptOrig = opt.textContent.trim();
      const orig = opt.dataset.i18nOptOrig;
      if (currentLang === "en") {
        opt.textContent = orig;
      } else if (optMap[orig]) {
        opt.textContent = optMap[orig];
      } else if (map[orig]) {
        opt.textContent = map[orig];
      } else if (orig === "⬆ Upload Custom Icon…") {
        opt.textContent = t("ui.uploadCustomIconOpt", "⬆ Upload Custom Icon…");
      } else if (orig === "(Auto by Category)") {
        opt.textContent = t("ui.autoByCategoryOpt", "(Auto by Category)");
      }
    });
    const overviewTip = document.getElementById("insp-overview-tip");
    if (overviewTip) {
      if (!overviewTip._origI18nHtml) overviewTip._origI18nHtml = overviewTip.innerHTML;
      if (currentLang === "en") {
        overviewTip.innerHTML = overviewTip._origI18nHtml;
      } else if (dict.ui?.overviewTipHtml) {
        overviewTip.innerHTML = dict.ui.overviewTipHtml;
      } else if (currentLang === "fi") {
        overviewTip.innerHTML = "<b>Vinkki:</b> Klikkaa <b>🔄 Skannaa</b> päivittääksesi tilan &amp; löytääksesi uudet MAC-osoitteet. Raahaa laitteita tai muokkaa kenttiä ja paina <b>💾 Tallenna</b> tallentaaksesi muutokset palvelimen <code>topology.json</code>-tiedostoon.";
      }
    }
  }

  function setLang(lang, opts = {}) {
    if (!TRANSLATIONS[lang]) return;
    currentLang = lang;
    try { localStorage.setItem(LANG_KEY, lang); } catch {}
    apply(lang, opts);
    try { window.LanMapApp?.render?.(); } catch {}
    try { window.LanMapApp?.renderInspector?.(); } catch {}
    try { window.LanMapApp?.renderNewDevices?.(); } catch {}
    try { window.LanMapApp?.renderCustomIconsGallery?.(); } catch {}
    try { window.LanMapLive?.refreshAlertHints?.(); } catch {}
    try { window.LanMapMedia?.onDataLoaded?.(); } catch {}
    try { window.LanMapOnboarding?.refreshDemoBanner?.(); } catch {}
  }

  function translateMsg(text) {
    let s = String(text || "");
    if (!s || currentLang === "en") return s;
    const customPairs = getDict(currentLang).msgPairs;
    if (Array.isArray(customPairs) && customPairs.length) {
      for (const [re, rep] of customPairs) s = s.replace(re, rep);
      return s;
    }
    if (currentLang !== "fi") return s;
    const pairs = [
      [/Admin PIN or API Key required/gi, t("ui.baselineAuthReq", "Admin-PIN tai API-avain vaaditaan")],
      [/Invalid PIN/gi, t("ui.invalidPin", "Virheellinen PIN")],
      [/Failed to fetch/gi, t("ui.failedToFetch", "Verkkovirhe: palvelimeen ei saatu yhteyttä")],
      [/Enter a .* IP or URL first\.?/gi, t("ui.enterWinIpFirst", "Syötä isäntänimi tai IP-osoite ensin.").replace(/^⚠\s*/, "")],
      [/Discord webhook URL must start with http:\/\/ or https:\/\//gi, t("ui.discordUrlHttpErr", "Discord-webhook-URL:n täytyy alkaa http:// tai https://")],
      [/Google Drive not configured — add OAuth2 credentials in Settings → Google Drive\.?/gi, t("ui.gdriveNotConfiguredErr", "Google Drive ei ole määritetty — lisää OAuth2-tunnukset kohdassa Asetukset → Google Drive.")],
      [/Google Drive OAuth2 credentials are not configured/gi, t("ui.gdriveNotConfiguredErr", "Google Drive ei ole määritetty — lisää OAuth2-tunnukset kohdassa Asetukset → Google Drive.")],
      [/HP iLO host\/IP is required/gi, t("ui.iloHostRequired", "HP iLO -isäntä/IP vaaditaan")],
      [/HP iLO not configured \(enable and enter host\/password in Settings\)/gi, t("ui.iloNotConfigured", "HP iLO ei ole määritetty (ota käyttöön ja syötä isäntä/salasana Asetuksissa)")],
      [/MikroTik RouterOS is disabled in Settings/gi, t("ui.rosDisabled", "MikroTik RouterOS on poistettu käytöstä Asetuksissa")],
      [/Zyxel Nebula API key is required/gi, t("ui.nebulaKeyRequired", "Zyxel Nebula API-avain vaaditaan")],
      [/Zyxel Nebula not configured \(enable and enter API key \+ Org ID in Settings\)/gi, t("ui.nebulaNotConfigured", "Zyxel Nebula ei ole määritetty (ota käyttöön ja syötä API-avain + Org ID Asetuksissa)")],
      [/HP Aruba Switch API is disabled in Settings/gi, t("ui.arubaDisabled", "HP Aruba Switch API on poistettu käytöstä Asetuksissa")],
      [/HP Aruba switch host\/IP is required/gi, "HP Aruba -kytkimen isäntä/IP vaaditaan"],
      [/Invalid HP Aruba host/gi, "Virheellinen HP Aruba -isäntä"],
      [/HP Aruba password is required/gi, "HP Aruba -salasana vaaditaan"],
      [/HP Aruba authentication failed \(check username\/password\)/gi, "HP Aruba -todennus epäonnistui (tarkista käyttäjätunnus/salasana)"],
      [/HP Aruba HTTP (\d+) on ([^ ]+)/gi, "HP Aruba HTTP $1 osoitteessa $2"],
      [/HP Aruba login-sessions failed/gi, "HP Aruba -kirjautumisistunto epäonnistui"],
      [/No active pairing session — click Start Pairing first\.?/gi, "Ei aktiivista paritusistuntoa — klikkaa Aloita paritus ensin."],
      [/Action button on the bottom of the IKEA DIRIGERA hub was not pressed yet \(or pairing timed out\) \[HTTP ([^\]]+)\]\. Short-press the button on the bottom of the hub and click Complete Pairing again\.?/gi, "IKEA DIRIGERA -keskittimen pohjassa olevaa toimintopainiketta ei ole vielä painettu (tai paritus aikakatkaistiin) [HTTP $1]. Paina lyhyesti keskittimen pohjassa olevaa painiketta ja klikkaa Viimeistele paritus uudelleen."],
      [/DIRIGERA token exchange failed \(([^)]+)\)/gi, "DIRIGERA-tunnuksen vaihto epäonnistui ($1)"],
      [/DIRIGERA hub did not return an OAuth pairing code/gi, "DIRIGERA-keskitin ei palauttanut OAuth-parituskoodia"],
      [/DIRIGERA hub did not return an access_token/gi, "DIRIGERA-keskitin ei palauttanut access_token-tunnusta"],
      [/DIRIGERA authorize HTTP (\d+): (.+)/gi, "DIRIGERA-valtuutus HTTP $1: $2"],
      [/DIRIGERA access token is required \(pair the hub first\)/gi, "DIRIGERA-käyttövaltuus vaaditaan (parita keskitin ensin)"],
      [/DIRIGERA rejected the access token \(HTTP 401\/403\) — re-pair the hub/gi, "DIRIGERA hylkäsi käyttövaltuuden (HTTP 401/403) — parita keskitin uudelleen"],
      [/DIRIGERA API error \(HTTP (\d+)\)/gi, "DIRIGERA API -virhe (HTTP $1)"],
      [/Unexpected DIRIGERA \/v1\/devices payload \(expected JSON array\)/gi, "Odottamaton DIRIGERA /v1/devices -vastaus (odotettiin JSON-taulukkoa)"],
      [/DIRIGERA request failed:\s*(.+)/gi, "DIRIGERA-pyyntö epäonnistui: $1"],
      [/(?:Valid )?DIRIGERA host \/ IP is required/gi, "DIRIGERA-isäntä / IP vaaditaan"],
      [/Invalid domain name/gi, "Virheellinen verkkotunnus"],
      [/RDAP HTTP (\d+)/gi, "RDAP HTTP $1"],
      [/Invalid hostname/gi, "Virheellinen isäntänimi"],
      [/Invalid Home Assistant host/gi, "Virheellinen Home Assistant -isäntä"],
      [/Host name too long/gi, "Isäntänimi on liian pitkä"],
      [/Invalid Home Assistant IP address/gi, "Virheellinen Home Assistant -IP-osoite"],
      [/Invalid Home Assistant hostname/gi, "Virheellinen Home Assistant -isäntänimi"],
      [/Home Assistant host or Long-Lived Access Token is not configured/gi, "Home Assistant -isäntää tai pitkäikäistä käyttöoikeustietuetta (Long-Lived Access Token) ei ole määritetty"],
      [/Homey host\/IP is required/gi, "Homey-isäntä / IP vaaditaan"],
      [/Invalid Homey host/gi, "Virheellinen Homey-isäntä"],
      [/Homey API token unauthorized \(401\/403\)/gi, "Homey API -tunnus ei ole valtuutettu (401/403)"],
      [/Homey HTTP (\d+) on ([^\s]+)/gi, "Homey HTTP $1 kohteessa $2"],
      [/Homey API Bearer token is required/gi, "Homey API Bearer -tunnus vaaditaan"],
      [/Invalid Philips Hue port/gi, "Virheellinen Philips Hue -portti"],
      [/Philips Hue port must be between 1 and 65535/gi, "Philips Hue -portin on oltava välillä 1–65535"],
      [/(?:Valid )?Philips Hue Bridge host \/ IP is required/gi, "Kelvollinen Philips Hue Bridge -isäntä / IP vaaditaan"],
      [/Philips Hue host must be an IPv4 address or hostname \(without http:\/\/, port, or path\)/gi, "Philips Hue -isännän on oltava IPv4-osoite tai isäntänimi (ilman http://, porttia tai polkua)"],
      [/Invalid Philips Hue hostname or IPv4 address/gi, "Virheellinen Philips Hue -isäntänimi tai IPv4-osoite"],
      [/Philips Hue request failed:/gi, "Philips Hue -pyyntö epäonnistui:"],
      [/Philips Hue Bridge HTTP (\d+):/gi, "Philips Hue Bridge HTTP $1:"],
      [/Unexpected response from Philips Hue Bridge \/api/gi, "Odottamaton vastaus Philips Hue Bridge /api -rajapinnasta"],
      [/Link button on top of the Philips Hue Bridge has not been pressed yet\.?\s*Press the round Link button on top of the Hue Bridge, then click Pair within 30 seconds\.?/gi, "Philips Hue Bridgen päällä olevaa Link-painiketta ei ole vielä painettu. Paina Hue Bridgen päällä olevaa pyöreää Link-painiketta ja napsauta sitten Parita 30 sekunnin kuluessa."],
      [/Philips Hue pairing error \(([^)]+)\):/gi, "Philips Hue -paritusvirhe ($1):"],
      [/Philips Hue Bridge did not return an application key/gi, "Philips Hue Bridge ei palauttanut sovellusavainta"],
      [/Philips Hue application key is required \(pair the Bridge first\)/gi, "Philips Hue -sovellusavain vaaditaan (parita Bridge ensin)"],
      [/Philips Hue Bridge rejected the application key \(HTTP 401\/403\)\s*[—-]\s*re-pair the Bridge/gi, "Philips Hue Bridge hylkäsi sovellusavaimen (HTTP 401/403) — parita Bridge uudelleen"],
      [/Philips Hue CLIP v2 error \(HTTP (\d+)\)/gi, "Philips Hue CLIP v2 -virhe (HTTP $1)"],
      [/Unknown Hue error/gi, "Tuntematon Hue-virhe"],
      [/HP iLO host\/IP is required/gi, "HP iLO -isäntä / IP vaaditaan"],
      [/Invalid HP iLO host/gi, "Virheellinen HP iLO -isäntä"],
      [/HP iLO authentication failed \(check username\/password\)/gi, "HP iLO -todennus epäonnistui (tarkista käyttäjätunnus ja salasana)"],
      [/HP iLO HTTP (\d+) on ([^\s]+)/gi, "HP iLO HTTP $1 kohteessa $2"],
      [/HP iLO password is required/gi, "HP iLO -salasana vaaditaan"],
      [/Zyxel Nebula API key rejected \(401\/403\)/gi, "Zyxel Nebula API -avain hylättiin (401/403)"],
      [/Zyxel Nebula HTTP (\d+) on ([^\s]+)/gi, "Zyxel Nebula HTTP $1 kohteessa $2"],
      [/Zyxel Nebula API key is required/gi, "Zyxel Nebula API -avain vaaditaan"],
      [/Zyxel Nebula Organization ID is required/gi, "Zyxel Nebula -organisaatiotunnus vaaditaan"],
      [/SNMP host\/IP is required/gi, "SNMP-isäntä / IP vaaditaan"],
      [/Invalid SNMP host/gi, "Virheellinen SNMP-isäntä"],
      [/Invalid OID:/gi, "Virheellinen OID:"],
      [/Invalid SNMP message/gi, "Virheellinen SNMP-viesti"],
      [/Unexpected SNMP PDU/gi, "Odottamaton SNMP PDU"],
      [/SNMP error status (\d+)/gi, "SNMP-virhetila $1"],
      [/MikroTik SwOS host\/IP is required/gi, "MikroTik SwOS -isäntä / IP vaaditaan"],
      [/Invalid MikroTik SwOS host/gi, "Virheellinen MikroTik SwOS -isäntä"],
      [/MikroTik SwOS authentication failed \(check username\/password\)/gi, "MikroTik SwOS -todennus epäonnistui (tarkista käyttäjätunnus ja salasana)"],
      [/MikroTik SwOS HTTP (\d+) on ([^\s]+)/gi, "MikroTik SwOS HTTP $1 kohteessa $2"],
      [/MikroTik SwOS password is required/gi, "MikroTik SwOS -salasana vaaditaan"],
      [/Unsupported OAuth provider:/gi, "Ei-tuettu OAuth-palveluntarjoaja:"],
      [/Recipient email address is required/gi, "Vastaanottajan sähköpostiosoite vaaditaan"],
      [/SMTP host is required/gi, "SMTP-palvelin vaaditaan"],
      [/Gmail OAuth2 token not configured/gi, "Gmail OAuth2 -tunnusta ei ole määritetty"],
      [/Microsoft 365 OAuth2 token not configured/gi, "Microsoft 365 OAuth2 -tunnusta ei ole määritetty"],
      [/Unsupported mail provider:/gi, "Ei-tuettu sähköpostipalveluntarjoaja:"],
      [/Invalid backup filename/gi, "Virheellinen varmuuskopiotiedoston nimi"],
      [/Backup path cannot be a symlink/gi, "Varmuuskopion polku ei voi olla symbolinen linkki"],
      [/Invalid backup path/gi, "Virheellinen varmuuskopion polku"],
      [/Backup not found:/gi, "Varmuuskopiota ei löytynyt:"],
      [/Backup not found/gi, "Varmuuskopiota ei löytynyt"],
      [/Corrupt backup JSON:/gi, "Vioittunut varmuuskopio-JSON:"],
      [/Backup file does not contain valid topology nodes and links/gi, "Varmuuskopiotiedosto ei sisällä kelvollisia topologiasolmuja ja linkkejä"],
      [/Unsupported alert provider:/gi, "Ei-tuettu hälytyspalveluntarjoaja:"],
      [/Telegram bot token or webhook URL is required/gi, "Telegram-botin tunnus tai webhook-URL vaaditaan"],
      [/Home Assistant URL must start with http:\/\/ or https:\/\//gi, "Home Assistant -URL-osoitteen on alettava http:// tai https://"],
      [/Invalid webhook URL/gi, "Virheellinen webhook-URL"],
      [/MAC address must be a string/gi, "MAC-osoitteen on oltava merkkijono"],
      [/Invalid MAC address \(expected 6-12 hex characters\)/gi, "Virheellinen MAC-osoite (odotettiin 6–12 heksadesimaalimerkkiä)"],
      [/Invalid MAC address/gi, "Virheellinen MAC-osoite"],
      [/Rate-limit cooldown active \((\d+)s remaining\)/gi, "Nopeusrajoituksen jäähy aktiivinen ($1 s jäljellä)"],
      [/MACLookup HTTP 429 rate limited; backing off (\d+)s/gi, "MACLookup HTTP 429 nopeusrajoitettu; odotetaan $1 s"],
      [/Unexpected MACLookup API response format/gi, "Odottamaton MACLookup API -vastausmuoto"],
      [/MACLookup API returned success=false/gi, "MACLookup API palautti success=false"],
      [/Node not found:/gi, "Solmua ei löytynyt:"],
      [/Invalid image filename/gi, "Virheellinen kuvatiedoston nimi"],
      [/Image path cannot be a symlink/gi, "Kuvan polku ei voi olla symbolinen linkki"],
      [/Invalid image path/gi, "Virheellinen kuvan polku"],
      [/SVG payload does not contain an <svg> element/gi, "SVG-sisältö ei sisällä <svg>-elementtiä"],
      [/dataUrl is required/gi, "dataUrl vaaditaan"],
      [/Unsupported image dataUrl format/gi, "Ei-tuettu kuvan dataUrl-muoto"],
      [/Image exceeds 2 MB limit/gi, "Kuva ylittää 2 Mt:n rajan"],
      [/Invalid base64 image data/gi, "Virheellinen base64-kuvadata"],
      [/Non-SVG images must use base64 encoding/gi, "Muiden kuin SVG-kuvien on käytettävä base64-koodausta"],
      [/Decoded image must be between 1 byte and 2 MB/gi, "Dekoodatun kuvan koon on oltava 1 tavu – 2 Mt"],
      [/Invalid JPEG magic bytes/gi, "Virheelliset JPEG-tunnistetavut"],
      [/Invalid PNG magic bytes/gi, "Virheelliset PNG-tunnistetavut"],
      [/Invalid WebP magic bytes/gi, "Virheelliset WebP-tunnistetavut"],
      [/SVG image must be valid UTF-8/gi, "SVG-kuvan on oltava kelvollista UTF-8:aa"],
      [/Sanitized SVG exceeds 2 MB limit/gi, "Puhdistettu SVG ylittää 2 Mt:n rajan"],
      [/Unsupported image type/gi, "Ei-tuettu kuvatyyppi"],
      [/Image not found/gi, "Kuvaa ei löytynyt"],
      [/Unsupported image extension/gi, "Ei-tuettu kuvatiedostopääte"],
      [/filename is required/gi, "Tiedostonimi vaaditaan"],
      [/Valid IPv4 address string is required/gi, "Kelvollinen IPv4-osoitemerkkijono vaaditaan"],
      [/Failed to execute ping:/gi, "Pingin suorittaminen epäonnistui:"],
      [/Invalid diagnostics mode \(expected 'ping', 'ports', 'dns', 'traceroute', or 'speedtest'\)/gi, "Virheellinen diagnostiikkatila (odotettiin 'ping', 'ports', 'dns', 'traceroute' tai 'speedtest')"],
      [/Unexpected PowerShell output:/gi, "Odottamaton PowerShell-tuloste:"],
      [/WebSocket closed/gi, "WebSocket suljettu"],
      [/WebSocket close frame/gi, "WebSocket-sulkukehys"],
      [/WebSocket handshake failed/gi, "WebSocket-kättely epäonnistui"],
      [/TrueNAS API key rejected/gi, "TrueNAS API -avain hylättiin"],
      [/No Speedtest Tracker results returned/gi, "Speedtest Tracker ei palauttanut tuloksia"],
      [/Speedtest Tracker returned no parseable download results/gi, "Speedtest Tracker ei palauttanut jäsennettäviä lataustuloksia"],
      [/Google OAuth2 token error HTTP (\d+):/gi, "Google OAuth2 -tunnusvirhe HTTP $1:"],
      [/Google OAuth2 response missing access_token/gi, "Google OAuth2 -vastauksesta puuttuu access_token"],
      [/Google Drive OAuth2 credentials are not configured/gi, "Google Drive OAuth2 -tunnistetietoja ei ole määritetty"],
      [/Google OAuth2 exchange HTTP (\d+):/gi, "Google OAuth2 -vaihto HTTP $1:"],
      [/Google OAuth2 response did not include tokens/gi, "Google OAuth2 -vastaus ei sisältänyt tunnuksia"],
      [/No Docker API \(:2375\) or \/var\/run\/docker\.sock reachable/gi, "Docker API (:2375) tai /var/run/docker.sock ei ole saavutettavissa"],
      [/No Golden Baseline pinned yet\.?/gi, "Kultaista perustasoa ei ole vielä kiinnitetty."],
      [/No NUT variables returned for '([^']+)'/gi, "Kohteelle '$1' ei palautettu NUT-muuttujia"],
      [/Windows Server not reachable at ([^\s]+) \(enable OpenSSH Server :22 with login, or windows_exporter :9182\)/gi, "Windows Server ei ole saavutettavissa osoitteessa $1 (ota käyttöön OpenSSH Server :22 kirjautumisella tai windows_exporter :9182)"],
      [/Action must be reboot or shutdown/gi, "Toiminnon on oltava uudelleenkäynnistys tai sammutus"],
      [/Windows SSH username and password are required/gi, "Windows SSH -käyttäjätunnus ja salasana vaaditaan"],
      [/SSH power command failed/gi, "SSH-virtakomento epäonnistui"],
      [/Unsupported host kind:/gi, "Ei-tuettu isäntätyyppi:"],
      [/Google Drive HTTP (\d+):/gi, "Google Drive HTTP $1:"],
      [/Google Drive upload HTTP (\d+):/gi, "Google Drive -lähetys HTTP $1:"],
      [/Omada Controller ID not found/gi, "Omada-ohjaimen tunnusta ei löytynyt"],
      [/Fritz!Box login challenge not found/gi, "Fritz!Box-kirjautumishaastetta ei löytynyt"],
      [/Unsupported router type:/gi, "Ei-tuettu reititintyyppi:"],
      [/ASUS router not configured \(set ASUS_HOST, ASUS_USER, ASUS_PASS in \.env\)/gi, "ASUS-reititintä ei ole määritetty (aseta ASUS_HOST, ASUS_USER, ASUS_PASS .env-tiedostoon)"],
      [/ASUS router not configured/gi, "ASUS-reititintä ei ole määritetty"],
      [/IKEA DIRIGERA hub not paired \/ configured \(pair in Settings\)/gi, "IKEA DIRIGERA -keskitintä ei ole paritettu / määritetty (parita asetuksissa)"],
      [/Sagemcom modem not configured \(enter credentials in Settings\)/gi, "Sagemcom-modeemia ei ole määritetty (syötä tunnistetiedot asetuksissa)"],
      [/(\S+) router host\/IP is not configured/gi, "$1-reitittimen isäntää / IP-osoitetta ei ole määritetty"],
      [/Enter and save your OAuth2 Client ID first\.?/gi, "Syötä ja tallenna OAuth2 Client ID ensin."],
      [/Save OAuth2 Client ID and Client Secret in Settings first\.?/gi, "Tallenna OAuth2 Client ID ja Client Secret asetuksissa ensin."],
      [/Save OAuth2 Client ID first\.?/gi, "Tallenna OAuth2 Client ID ensin."],
      [/Admin PIN or API Key required/gi, "Järjestelmänvalvojan PIN tai API-avain vaaditaan"],
      [/Admin PIN required/gi, "Järjestelmänvalvojan PIN vaaditaan"],
      [/Invalid backup name/gi, "Virheellinen varmuuskopion nimi"],
      [/Device or MAC not found for ([^\s]+)/gi, "Laitetta tai MAC-osoitetta ei löytynyt kohteelle $1"],
      [/Device not found:/gi, "Laitetta ei löytynyt:"],
      [/Invalid onboarding action/gi, "Virheellinen käyttöönottotoiminto"],
      [/Unlock Admin PIN first to manage API keys/gi, "Avaa järjestjestelmänvalvojan PIN ensin hallitaksesi API-avaimia"],
      [/Invalid integration kind/gi, "Virheellinen integraatiotyyppi"],
      [/Unsupported power kind/gi, "Ei-tuettu virtatyyppi"],
      [/Invalid settings JSON/gi, "Virheellinen asetus-JSON"],
      [/ASUS client module is unavailable/gi, "ASUS-asiakasmoduuli ei ole käytettävissä"],
      [/Invalid topology JSON/gi, "Virheellinen topologia-JSON"],
      [/No valid MAC address provided/gi, "Kelvollista MAC-osoitetta ei annettu"],
      [/Unknown endpoint/gi, "Tuntematon päätepiste"],
      [/Backup name is required/gi, "Varmuuskopion nimi vaaditaan"],
      [/Invalid alerts JSON/gi, "Virheellinen hälytys-JSON"],
      [/Query parameter 'mac' is required/gi, "Kyselyparametri 'mac' vaaditaan"],
      [/Invalid JSON body/gi, "Virheellinen JSON-runko"],
      [/Current PIN or valid admin token required/gi, "Nykyinen PIN tai kelvollinen järjestelmänvalvojan tunnus vaaditaan"],
      [/New PIN must be at least 4 characters/gi, "Uuden PIN-koodin on oltava vähintään 4 merkkiä"],
      [/New PIN is too long/gi, "Uusi PIN-koodi on liian pitkä"],
      [/Failed to transmit WoL UDP broadcast packet/gi, "WoL UDP -yleislähetyspaketin lähetys epäonnistui"],
      [/Invalid alert provider:/gi, "Virheellinen hälytyspalveluntarjoaja:"],
      [/autoBackupHours must be 0, 24, or 168/gi, "autoBackupHours-arvon on oltava 0, 24 tai 168"],
      [/Invalid (scanIntervalSeconds|livePollSeconds|cooldownMinutes|cacheTtlDays|autoBackupHours) value/gi, "Virheellinen $1-arvo"],
      [/Invalid Content-Length/gi, "Virheellinen Content-Length"],
      [/Empty request body/gi, "Tyhjä pyynnön runko"],
      [/MikroTik SwOS is disabled in Settings/gi, "MikroTik SwOS on poistettu käytöstä asetuksissa"],
      [/No configured MikroTik SwOS switches \(add a switch with host & password in Settings\)/gi, "Ei määritettyjä MikroTik SwOS -kytkimiä (lisää kytkin isännällä ja salasanalla asetuksissa)"],
      [/No configured MikroTik RouterOS devices/gi, "Ei määritettyjä MikroTik RouterOS -laitteita"],
      [/No configured HP Aruba switches/gi, "Ei määritettyjä HP Aruba -kytkimiä"],
      [/Invalid bundle size \(max 25 MB\)/gi, "Virheellinen paketin koko (enintään 25 Mt)"],
      [/Bundle missing topology\.json/gi, "Paketista puuttuu topology.json"],
      [/Invalid topology\.json in bundle/gi, "Virheellinen topology.json paketissa"],
      [/Invalid ZIP archive/gi, "Virheellinen ZIP-arkisto"],
      [/Aruba Central Access Token \(or OAuth2 refresh credentials\) is required/gi, t("ui.acTokenRequired", "Aruba Central -käyttövaltuus (tai OAuth2-päivitystunnukset) vaaditaan")],
      [/Aruba Central not configured \(enable and enter Base URL \+ Token in Settings\)/gi, "Aruba Central ei ole määritetty (ota käyttöön ja syötä Base URL + tunnus Asetuksissa)"],
      [/Aruba Central Base URL must start with https:\/\/ or http:\/\//gi, "Aruba Central Base URL:n täytyy alkaa https:// tai http://"],
      [/Aruba Central OAuth2 refresh returned no access_token/gi, "Aruba Central OAuth2 -päivitys ei palauttanut access_token-tunnusta"],
      [/Aruba Central token unauthorized\/expired \(401\/403\)/gi, "Aruba Central -käyttövaltuus ei kelpaa tai on vanhentunut (401/403)"],
      [/Aruba Central HTTP (\d+) on ([^ ]+)/gi, "Aruba Central HTTP $1 polussa $2"],
      [/Configure a valid Pi-hole or AdGuard Home URL \(http:\/\/\.\.\.\)/gi, t("ui.dnsInvalidUrl", "⚠ Configure a valid Pi-hole or AdGuard Home URL (http://...)").replace(/^⚠\s*/, "")],
      [/Homey host\/IP is required/gi, t("ui.homeyHostRequired", "Homey-isäntä/IP vaaditaan")],
      [/Homey not configured \(enable and enter host \+ Bearer token in Settings\)/gi, t("ui.homeyNotConfigured", "Homey ei ole määritetty (ota käyttöön ja syötä isäntä + Bearer-tunnus Asetuksissa)")],
      [/MikroTik SwOS settings & switch list saved\.?/gi, "MikroTik SwOS -asetukset & kytkinlista tallennettu."],
      [/Syncing all MikroTik SwOS switches…/gi, "Synkronoidaan kaikki MikroTik SwOS -kytkimet…"],
      [/Syncing all RouterOS devices…/gi, "Synkronoidaan kaikki RouterOS-laitteet…"],
      [/Syncing all HP Aruba switches…/gi, "Synkronoidaan kaikki HP Aruba -kytkimet…"],
      [/Synced (\d+) SwOS switch\(es\) in (\d+)ms/gi, "Synkronoitu $1 SwOS-kytkintä ajassa $2ms"],
      [/^Connected to ([^()]+?)\s*\((\d+\/\d+)\s*ports up([^)]*)\)\.?$/i, "Yhdistetty: $1 ($2 porttia päällä$3)."],
      [/^Synced ([^()]+?)\s*\((\d+\/\d+)\s*ports up([^)]*)\)\.?$/i, "Synkronoitu $1 ($2 porttia päällä$3)."],
      [/^Syncing ([^…]+)([….]*)$/i, "Synkronoidaan $1$2"],
      [/^Testing ([^…]+)([….]*)$/i, "Testataan $1$2"],
      [/TrueNAS ([^ ]+) connected \((\d+) pool\(s\)\) at (.+)/gi, "TrueNAS $1 yhdistetty ($2 tallennusvarantoa) osoitteessa $3"],
      [/PrusaLink connected at ([^()]+) \(([^)]+)\)/gi, "PrusaLink yhdistetty osoitteessa $1 ($2)"],
      [/Windows SSH connected at (.+)/gi, "Windows SSH yhdistetty osoitteessa $1"],
      [/Philips Hue application key is required \(pair the Bridge first\)/gi, "Philips Hue -sovellusavain vaaditaan (parita silta ensin)"],
      [/Philips Hue Bridge not paired \/ configured \(pair in Settings\)/gi, t("ui.hueNotPairedErr", "Philips Hue -siltaa ei ole paritettu / määritetty (parita Asetuksissa)")],
      [/Removing synced Philips Hue sub-devices…/gi, "Poistetaan synkronoituja Philips Hue -alilaitteita…"],
      [/Removed (\d+) synced Philips Hue sub-device\(s\)\.?/gi, "Poistettu $1 synkronoitua Philips Hue -alilaitetta."],
      [/Read-Only mode active — switch to Admin mode to ([^.]+)\.?/gi, "Vain luku -tila käytössä — vaihda ylläpitotilaan ($1)."],
      [/Unlock Admin PIN to ([^.]+)\.?/gi, "Avaa Admin-PIN ($1)."],
      [/ASUS sync failed:\s*(.+)/gi, "ASUS-synkronointi epäonnistui: $1"],
      [/ASUS router credentials not configured/gi, "ASUS-reitittimen tunnuksia ei ole määritetty"],
      [/ASUS router host, username, and password are required/gi, "ASUS-reitittimen isäntä, käyttäjätunnus ja salasana vaaditaan"],
      [/Invalid ASUS router username or password/gi, "Virheellinen ASUS-reitittimen käyttäjätunnus tai salasana"],
      [/ASUS router login temporarily locked out/gi, "ASUS-reitittimen kirjautuminen tilapäisesti lukittu"],
      [/ASUS router login HTTP (\d+)/gi, "ASUS-reitittimen kirjautuminen HTTP $1"],
      [/ASUS router login rejected \(error_status=([^)]+)\)/gi, "ASUS-reitittimen kirjautuminen hylätty (error_status=$1)"],
      [/ASUS router did not return an asus_token/gi, "ASUS-reititin ei palauttanut asus_token-tunnusta"],
      [/ASUS router HTTP (\d+) after re-login/gi, "ASUS-reititin HTTP $1 uudelleenkirjautumisen jälkeen"],
      [/ASUS appGet HTTP (\d+)/gi, "ASUS appGet HTTP $1"],
      [/ASUS appGet rejected \(error_status=([^)]+)\)/gi, "ASUS appGet hylätty (error_status=$1)"],
      [/Sagemcom login failed \(XMO_LOGIN_RETRY_ERR\): You have entered an incorrect user id\/password\. If you enter the incorrect credentials 3 times you will be locked out of the modem for 1 minute\.?/gi, "Sagemcom-kirjautuminen epäonnistui (XMO_LOGIN_RETRY_ERR): Syötit virheellisen käyttäjätunnuksen/salasanan. Jos syötät virheelliset tunnukset 3 kertaa, modeemi lukittuu 1 minuutiksi."],
      [/Sagemcom login failed \(([^)]+)\)/gi, "Sagemcom-kirjautuminen epäonnistui ($1)"],
      [/Sagemcom login failed/gi, "Sagemcom-kirjautuminen epäonnistui"],
      [/Unexpected Sagemcom \/ws login reply/gi, "Odottamaton Sagemcom /ws -kirjautumisvastaus"],
      [/Sagemcom ([^ ]+) returned non-JSON response/gi, "Sagemcom $1 palautti muun kuin JSON-vastauksen"],
      [/Sagemcom HTTP (\d+) at ([^ ]+)/gi, "Sagemcom HTTP $1 osoitteessa $2"],
      [/Sagemcom request failed:\s*(.+)/gi, "Sagemcom-pyyntö epäonnistui: $1"],
      [/Sagemcom request failed/gi, "Sagemcom-pyyntö epäonnistui"],
      [/(?:Valid )?Sagemcom host \/ IP is required/gi, "Sagemcom-isäntä / IP vaaditaan"],
      [/Sagemcom password is required/gi, "Sagemcom-salasana vaaditaan"],
      [/RouterOS REST auth failed \(check username\/password\)/gi, "RouterOS REST -todennus epäonnistui (tarkista käyttäjätunnus/salasana)"],
      [/RouterOS REST HTTP (\d+) on ([^ ]+)/gi, "RouterOS REST HTTP $1 polussa $2"],
      [/RouterOS API (closed|EOF)/gi, "RouterOS API -yhteys katkesi ($1)"],
      [/RouterOS API ([^ ]+)/gi, "RouterOS API -virhe ($1)"],
      [/MikroTik RouterOS host\/IP is required/gi, "MikroTik RouterOS -isäntä/IP vaaditaan"],
      [/Invalid MikroTik RouterOS host/gi, "Virheellinen MikroTik RouterOS -isäntä"],
      [/MikroTik RouterOS password is required/gi, "MikroTik RouterOS -salasana vaaditaan"],
    ];
    for (const [re, rep] of pairs) s = s.replace(re, rep);
    return s;
  }

  function registerLang(code, dict) {
    if (!code || !dict) return;
    TRANSLATIONS[code] = dict;
    try {
      const saved = localStorage.getItem(LANG_KEY);
      if (saved === code) currentLang = code;
    } catch {}
  }

  window.LanMapI18n = {
    TRANSLATIONS,
    registerLang,
    getLang,
    setLang,
    getTimeFormat,
    setTimeFormat,
    getDateFormat,
    setDateFormat,
    formatDate,
    formatTime,
    formatDateTime,
    formatUptime,
    t,
    translateMsg,
    apply,
    translateInspector
  };
})();
