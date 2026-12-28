/* Z9 Control Center — Icons and colours of devices and connections, and the list to choose an icon from. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const { S } = P;

  const CAT_STYLE = {
    wan:              { color: "#38bdf8", icon: "🌐", label: "Internet / WAN" },
    modem:            { color: "#0ea5e9", icon: "📡", label: "ISP Modem / ONT" },
    router:           { color: "#38bdf8", icon: "🛡️", label: "Router / Gateway" },
    ap:               { color: "#2dd4bf", icon: "📶", label: "Mesh / Access Point" },
    switch:           { color: "#fbbf24", icon: "🔀", label: "Managed Switch" },
    unmanaged_switch: { color: "#f59e0b", icon: "🔀", label: "Unmanaged Switch" },
    poe_injector:     { color: "#f97316", icon: "⚡", label: "PoE Injector" },
    patch_panel:      { color: "#eab308", icon: "🧱", label: "Patch Panel" },
    server:           { color: "#a78bfa", icon: "🖥️", label: "Server / NAS" },
    ups:              { color: "#f59e0b", icon: "🔋", label: "UPS / Power" },
    cluster:          { color: "#818cf8", icon: "🧩", label: "Pi / Cluster Node" },
    pc:               { color: "#60a5fa", icon: "💻", label: "PC / Workstation" },
    smarthome:        { color: "#34d399", icon: "🏠", label: "Smart Home Hub" },
    google:           { color: "#4ade80", icon: "🔊", label: "Google / Nest" },
    iot:              { color: "#22c55e", icon: "💡", label: "IoT / Appliance" },
    media:            { color: "#f472b6", icon: "📺", label: "Media / Gaming" },
    unknown:          { color: "#64748b", icon: "❓", label: "Unknown Device" }
  };

  const LINK_STYLE = {
    wan:      { color: "#38bdf8", width: 3 },
    "10gbe":  { color: "#fbbf24", width: 3.2 },
    optical:  { color: "#facc15", width: 3.4 },
    "2.5gbe": { color: "#f97316", width: 2.6 },
    ethernet: { color: "#38bdf8", width: 2 },
    poe:      { color: "#fb923c", width: 2.3 },
    virtual:  { color: "#a78bfa", width: 2.2 },
    backhaul: { color: "#2dd4bf", width: 2.4 },
    wifi:     { color: "#4ade80", width: 1.5 },
    zigbee:   { color: "#c084fc", width: 1.5 },
    "s2s-vpn":{ color: "#8b5cf6", width: 2.8 },
    // types written by syncs / the enterprise demo that used to fall back to grey "Inferred"
    lan:      { color: "#38bdf8", width: 2 },
    vpn:      { color: "#8b5cf6", width: 2.8 },
    vm:       { color: "#a78bfa", width: 2.2 },
    matter:   { color: "#c084fc", width: 1.5 },
    inferred: { color: "#64748b", width: 1.4 }
  };

  const CUSTOM_SVG = {
    cluster: `<path d="M12 6.8C10.5 4 7.3 2.8 5.2 3.8C4.8 6 6.8 8.2 10.2 8.2Z" fill="#6CC04A"/><path d="M12 6.8C13.5 4 16.7 2.8 18.8 3.8C19.2 6 17.2 8.2 13.8 8.2Z" fill="#6CC04A"/><circle cx="12" cy="10.2" r="2.1" fill="#C51A4A"/><circle cx="8.6" cy="11.6" r="2.1" fill="#C51A4A"/><circle cx="15.4" cy="11.6" r="2.1" fill="#C51A4A"/><circle cx="12" cy="14.2" r="2.3" fill="#C51A4A"/><circle cx="7.8" cy="15.4" r="2.1" fill="#C51A4A"/><circle cx="16.2" cy="15.4" r="2.1" fill="#C51A4A"/><circle cx="9.6" cy="18.6" r="2.1" fill="#C51A4A"/><circle cx="14.4" cy="18.6" r="2.1" fill="#C51A4A"/><circle cx="12" cy="20.2" r="2.0" fill="#C51A4A"/>`,
    nintendo: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#E60012"/><path d="M10.5 5H8.5C6.8 5 5.5 6.3 5.5 8V16C5.5 17.7 6.8 19 8.5 19H10.5V5ZM9 17.3H8.5C7.8 17.3 7.2 16.7 7.2 16V8C7.2 7.3 7.8 6.7 8.5 6.7H9V17.3Z" fill="#fff"/><circle cx="8.1" cy="9.5" r="1.15" fill="#fff"/><path d="M13.5 5H15.5C17.2 5 18.5 6.3 18.5 8V16C18.5 17.7 17.2 19 15.5 19H13.5V5Z" fill="#fff"/><circle cx="15.9" cy="14.2" r="1.25" fill="#E60012"/>`,
    playstation: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#0070D1"/><path d="M9.6 5.4V18.6L11.7 19.3V8.7C11.7 8.1 12.1 7.9 12.6 8.1C13.3 8.3 13.7 9 13.7 10.2C13.7 11.4 13.2 12 12.4 11.8V13.9C14.7 14.5 16.2 13.2 16.2 10.4C16.2 7.8 14.5 6.4 11.8 5.6L9.6 5.4Z" fill="#fff"/><path d="M8.8 14.3L5.1 15.6C4.2 15.9 4.2 16.7 5.2 17C6.2 17.3 7.5 17.2 8.8 16.7V15.3L6.8 16C6.4 16.1 6.3 15.9 6.6 15.7L8.8 14.9V14.3Z" fill="#fff"/><path d="M12.5 16.4L16.8 14.9C17.8 14.6 18.8 14.7 19.4 15.1C20 15.5 19.8 16.2 18.8 16.6L14.5 18.1V16.7L17.4 15.7C17.8 15.5 17.6 15.3 17.1 15.5L12.5 17.1V16.4Z" fill="#fff"/>`,
    windows: `<rect x="2.5" y="2.5" width="8.8" height="8.8" rx="1.2" fill="#0078D4"/><rect x="12.7" y="2.5" width="8.8" height="8.8" rx="1.2" fill="#0078D4"/><rect x="2.5" y="12.7" width="8.8" height="8.8" rx="1.2" fill="#0078D4"/><rect x="12.7" y="12.7" width="8.8" height="8.8" rx="1.2" fill="#0078D4"/>`,
    google: `<path d="M21.8 12.2c0-.7-.1-1.4-.2-2H12v3.9h5.5c-.2 1.2-.9 2.3-2 3v2.5h3.2c1.9-1.7 3.1-4.3 3.1-7.4z" fill="#4285F4"/><path d="M12 22c2.7 0 5-.9 6.7-2.4l-3.2-2.5c-.9.6-2.1 1-3.5 1-2.7 0-5-1.8-5.8-4.3H2.9v2.6C4.6 19.8 8 22 12 22z" fill="#34A853"/><path d="M6.2 13.8c-.2-.6-.3-1.2-.3-1.8s.1-1.2.3-1.8V7.6H2.9C2.3 8.9 2 10.4 2 12s.3 3.1.9 4.4l3.3-2.6z" fill="#FBBC05"/><path d="M12 5.9c1.5 0 2.8.5 3.9 1.5l2.9-2.9C17 2.9 14.7 2 12 2 8 2 4.6 4.2 2.9 7.6l3.3 2.6C7 7.7 9.3 5.9 12 5.9z" fill="#EA4335"/>`,
    apple: `<path d="M16.6 12.7c0-2.1 1.7-3.1 1.8-3.2-1-1.4-2.5-1.6-3-1.7-1.3-.1-2.5.8-3.1.8-.6 0-1.6-.7-2.7-.7-1.4 0-2.7.8-3.4 2.1-1.5 2.5-.4 6.3 1 8.3.7 1 1.5 2.1 2.6 2.1 1 0 1.4-.7 2.7-.7 1.3 0 1.6.7 2.7.7 1.1 0 1.8-1 2.5-2 .8-1.1 1.1-2.2 1.1-2.3 0 0-2.2-.8-2.2-3.4zM14.5 6.4c.6-.7 1-1.7.9-2.7-.9 0-1.9.6-2.5 1.3-.5.6-1 1.6-.9 2.6 1 .1 1.9-.5 2.5-1.2z" fill="var(--card-title)"/>`,
    android: `<path d="M6.8 6.4L5.3 4C5.1 3.7 5.2 3.3 5.5 3.1C5.8 2.9 6.2 3 6.4 3.3L8 5.8C9.2 5.2 10.6 4.9 12 4.9C13.4 4.9 14.8 5.2 16 5.8L17.6 3.3C17.8 3 18.2 2.9 18.5 3.1C18.8 3.3 18.9 3.7 18.7 4L17.2 6.4C19.5 7.8 21.1 10.2 21.3 13H2.7C2.9 10.2 4.5 7.8 6.8 6.4ZM8.5 9.8A1 1 0 1 0 8.5 11.8A1 1 0 1 0 8.5 9.8ZM15.5 9.8A1 1 0 1 0 15.5 11.8A1 1 0 1 0 15.5 9.8Z" fill="#3DDC84"/><rect x="4" y="14" width="16" height="6.5" rx="2" fill="#3DDC84"/>`,
    tux: `<ellipse cx="12" cy="13.8" rx="6.6" ry="7.6" fill="#0f172a" stroke="#64748b" stroke-width="0.6"/><circle cx="12" cy="6.8" r="4.6" fill="#0f172a" stroke="#64748b" stroke-width="0.6"/><ellipse cx="5.2" cy="13.5" rx="1.8" ry="4" transform="rotate(14 5.2 13.5)" fill="#0f172a"/><ellipse cx="18.8" cy="13.5" rx="1.8" ry="4" transform="rotate(-14 18.8 13.5)" fill="#0f172a"/><ellipse cx="12" cy="14.5" rx="4.2" ry="5.5" fill="#f8fafc"/><circle cx="10.2" cy="5.8" r="1.15" fill="#fff"/><circle cx="13.8" cy="5.8" r="1.15" fill="#fff"/><circle cx="10.4" cy="5.8" r="0.55" fill="#0f172a"/><circle cx="13.6" cy="5.8" r="0.55" fill="#0f172a"/><path d="M9.6 7.8Q12 6.8 14.4 7.8Q12 10.2 9.6 7.8Z" fill="#f59e0b"/><ellipse cx="8.6" cy="21" rx="2.6" ry="1.4" fill="#f59e0b"/><ellipse cx="15.4" cy="21" rx="2.6" ry="1.4" fill="#f59e0b"/>`,
    printer3d: `<rect x="3" y="3" width="18" height="18" rx="2.5" fill="none" stroke="#FA6831" stroke-width="2.2"/><line x1="4" y1="8.5" x2="20" y2="8.5" stroke="#FA6831" stroke-width="1.6"/><rect x="9.5" y="6.2" width="5" height="4.2" rx="0.8" fill="#FA6831"/><path d="M10.7 10.4L12 13L13.3 10.4Z" fill="#FA6831"/><rect x="6" y="17.2" width="12" height="1.8" rx="0.6" fill="#94a3b8"/><rect x="9.5" y="13.5" width="5" height="3.7" rx="0.5" fill="#FA6831" opacity="0.85"/>`,
    prusa: `<polygon points="12,1.5 21,6.7 21,17.3 12,22.5 3,17.3 3,6.7" fill="#FA6831"/><path d="M8.4 6.4H13.6C16.1 6.4 17.6 7.8 17.6 10.1C17.6 12.4 16.1 13.8 13.6 13.8H11V17.8H8.4V6.4ZM11 8.8V11.4H13.3C14.4 11.4 15 10.9 15 10.1C15 9.3 14.4 8.8 13.3 8.8H11Z" fill="#fff"/>`,
    dna: `<rect x="1.5" y="3.5" width="21" height="17" rx="5" fill="#EC008C"/><text x="12" y="15.1" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="8.4" letter-spacing="-0.3">DNA</text>`,
    telia: `<rect x="1.5" y="3.5" width="21" height="17" rx="5" fill="#990AE3"/><text x="12" y="14.9" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.8" letter-spacing="-0.2">Telia</text>`,
    cinia: `<rect x="1.5" y="3.5" width="21" height="17" rx="4" fill="#0B1F3A" stroke="#00C2D1" stroke-width="1.3"/><text x="12" y="14.7" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="5.5" letter-spacing="0.3">CINIA</text>`,
    elisa: `<rect x="1.5" y="3.5" width="21" height="17" rx="5" fill="#0019AF"/><text x="12" y="15.0" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="7.1" letter-spacing="-0.2">elisa</text>`,
    globalconnect: `<rect x="1.5" y="3.5" width="21" height="17" rx="4" fill="#0B132B" stroke="#38BDF8" stroke-width="1.3"/><text x="12" y="15.1" text-anchor="middle" fill="#38BDF8" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="8.2" letter-spacing="0.2">GC</text>`,
    valoo: `<rect x="1.5" y="3.5" width="21" height="17" rx="5" fill="#FACC15"/><text x="12" y="14.6" text-anchor="middle" fill="#111827" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.2" letter-spacing="0.1">VALOO</text>`,
    valokuitunen: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#100717" stroke="#E47865" stroke-width="1.3"/><path d="M6.8 7.5L12 16.8L17.2 7.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="12" cy="8.2" r="1.7" fill="#E47865"/>`,
    kuitunen: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#100717" stroke="#E47865" stroke-width="1.3"/><path d="M6.8 7.5L12 16.8L17.2 7.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="12" cy="8.2" r="1.7" fill="#E47865"/>`,
    tnnet: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#111827" stroke="#10B981" stroke-width="1.3"/><text x="12" y="14.7" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.8" letter-spacing="0.1">TNNet</text>`,
    s1networks: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#0B4F9C" stroke="#F97316" stroke-width="1.3"/><text x="12" y="15.3" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="9.4" letter-spacing="0.2">S1</text>`,
    vodafone: `<circle cx="12" cy="12" r="9.5" fill="#E60000"/><circle cx="12" cy="13.2" r="4.1" fill="#fff"/><path d="M12.2 6.2C14.8 6.2 16.5 8.2 16.2 11.2C15.2 9.4 13.7 8.8 12.1 9.1C11.6 7.5 11.7 6.5 12.2 6.2Z" fill="#fff"/>`,
    telekom: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#E20074"/><path d="M8.2 7.2H15.8V9.4H13.1V16.8H10.9V9.4H8.2V7.2Z" fill="#fff"/><rect x="5" y="11.4" width="1.9" height="1.9" rx="0.4" fill="#fff"/><rect x="17.1" y="11.4" width="1.9" height="1.9" rx="0.4" fill="#fff"/>`,
    telefonica: `<rect x="1.5" y="3.5" width="21" height="17" rx="4.5" fill="#0066FF"/><circle cx="8" cy="8.5" r="1.5" fill="#fff"/><circle cx="12" cy="8.5" r="1.5" fill="#fff"/><circle cx="16" cy="8.5" r="1.5" fill="#fff"/><circle cx="12" cy="12" r="1.5" fill="#fff"/><circle cx="12" cy="15.5" r="1.5" fill="#fff"/>`,
    o2: `<circle cx="12" cy="12" r="9.5" fill="#0019A5"/><text x="10.2" y="15.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="9.6">O</text><text x="16.4" y="17.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.8">2</text>`,
    bt: `<circle cx="12" cy="12" r="9.5" fill="#5514B4"/><text x="12" y="15.3" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="9.2" letter-spacing="0.2">BT</text>`,
    ikea: `<rect x="1.5" y="4" width="21" height="16" rx="3" fill="#0058A3"/><ellipse cx="12" cy="12" rx="9" ry="5.5" fill="#FFDA1A"/><text x="12" y="14.5" text-anchor="middle" fill="#0058A3" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.4" letter-spacing="0.2">IKEA</text>`,
    asus: `<path d="M12 2L3.5 21.2L6.7 21.2L12 9.1L17.3 21.2L20.5 21.2L12 2Z" fill="#0088FF"/><path d="M12 12.6L8.4 20.5C10.5 19.3 13.5 19.3 15.6 20.5L12 12.6Z" fill="#0088FF"/>`,
    tplink: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#00B4B8"/><path d="M6.5 7.5H17.5V10.2H13.4V17.5H10.6V10.2H6.5V7.5Z" fill="#fff"/>`,
    intel: `<rect x="1.5" y="4" width="21" height="16" rx="4" fill="#0068B5"/><text x="12" y="14.8" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="7.4">intel</text>`,
    dyson: `<circle cx="12" cy="11" r="7.5" fill="none" stroke="#9333EA" stroke-width="2.6"/><circle cx="12" cy="11" r="3.6" fill="none" stroke="#C084FC" stroke-width="1.2"/><rect x="8.5" y="18.2" width="7" height="3.2" rx="1.2" fill="#9333EA"/>`,
    roborock: `<circle cx="12" cy="12" r="9" fill="#1e293b" stroke="#EF4444" stroke-width="2"/><circle cx="12" cy="12" r="3.2" fill="#EF4444"/><circle cx="12" cy="12" r="1.2" fill="#fff"/><path d="M7.5 16.5A6.5 6.5 0 0 0 16.5 16.5" fill="none" stroke="#94a3b8" stroke-width="1.3" stroke-linecap="round"/>`,
    bosch: `<circle cx="12" cy="12" r="9.2" fill="#1e293b" stroke="#E20015" stroke-width="2"/><rect x="7" y="10.2" width="10" height="3.6" rx="1" fill="#E20015"/><circle cx="12" cy="12" r="4.5" fill="none" stroke="#cbd5e1" stroke-width="1.2"/>`,
    tuya: `<rect x="2" y="2" width="20" height="20" rx="6" fill="#FF4800"/><path d="M7 8.5H17V11H13.3V17.5H10.7V11H7V8.5Z" fill="#fff"/>`,
    nanoleaf: `<polygon points="12,2.2 20.5,7.1 20.5,16.9 12,21.8 3.5,16.9 3.5,7.1" fill="#22C55E"/><polygon points="12,5.5 17.5,8.7 17.5,15.3 12,18.5 6.5,15.3 6.5,8.7" fill="none" stroke="#fff" stroke-width="1.5"/>`,
    unifi: `<circle cx="12" cy="12" r="9.2" fill="#006FFF"/><path d="M8.5 7.5V12.8C8.5 14.9 10 16.4 12 16.4C14 16.4 15.5 14.9 15.5 12.8V7.5H13.3V12.6C13.3 13.6 12.7 14.2 12 14.2C11.3 14.2 10.7 13.6 10.7 12.6V7.5H8.5Z" fill="#fff"/>`,
    proxmox: `<rect x="2" y="2" width="20" height="20" rx="4" fill="#1e293b" stroke="#E57000" stroke-width="1.8"/><path d="M7.2 7.2L12 12L16.8 7.2M7.2 16.8L12 12L16.8 16.8" fill="none" stroke="#E57000" stroke-width="2.4" stroke-linecap="round"/>`,
    hue: `<circle cx="12" cy="9.5" r="5.5" fill="#FACC15"/><path d="M9.5 14.5H14.5L13.8 18.2H10.2L9.5 14.5Z" fill="#94a3b8"/><rect x="10.2" y="19" width="3.6" height="1.8" rx="0.8" fill="#64748b"/>`,
    synology: `<rect x="3" y="4" width="18" height="16" rx="2.5" fill="#1e293b" stroke="#10B981" stroke-width="1.8"/><rect x="6" y="7" width="3" height="10" rx="0.6" fill="#334155"/><rect x="10.5" y="7" width="3" height="10" rx="0.6" fill="#334155"/><rect x="15" y="7" width="3" height="10" rx="0.6" fill="#334155"/><circle cx="7.5" cy="8.5" r="0.7" fill="#10B981"/><circle cx="12" cy="8.5" r="0.7" fill="#10B981"/><circle cx="16.5" cy="8.5" r="0.7" fill="#10B981"/>`,
    samsung: `<ellipse cx="12" cy="12" rx="10" ry="6.2" fill="#1428A0"/><text x="12" y="14.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="4.6">SAMSUNG</text>`,
    sony: `<rect x="2" y="5" width="20" height="14" rx="3" fill="#0f172a" stroke="#64748b" stroke-width="1.4"/><text x="12" y="14.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="6.4">SONY</text>`,
    lg: `<circle cx="12" cy="12" r="9.4" fill="#A50034"/><path d="M12 5.2A6.8 6.8 0 1 0 18.8 12H13.6" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><path d="M11 8.5V13.8H14" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><circle cx="9.2" cy="9.4" r="1" fill="#fff"/>`,
    lenovo: `<rect x="1.5" y="5" width="21" height="14" rx="2.5" fill="#E2231A"/><text x="12" y="14.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="5.2">Lenovo</text>`,
    xbox: `<circle cx="12" cy="12" r="9.4" fill="#107C10"/><path d="M7.2 6.6C9.6 8.1 11.1 10.1 12 11.4C12.9 10.1 14.4 8.1 16.8 6.6M6.4 16.8C7.7 13.8 9.8 11.8 12 10.7C14.2 11.8 16.3 13.8 17.6 16.8" fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>`,
    syncro: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#0A2240" stroke="#00BFA5" stroke-width="1.3"/><path d="M16.2 8.2A5.4 5.4 0 0 0 7.4 8.8M7.8 15.8A5.4 5.4 0 0 0 16.6 15.2" fill="none" stroke="#00BFA5" stroke-width="2" stroke-linecap="round"/><path d="M16.6 5.8v2.8h-2.8M7.4 18.2v-2.8h2.8" fill="none" stroke="#00BFA5" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>`,
    datto: `<circle cx="12" cy="12" r="9.4" fill="#199ED9"/><text x="12" y="15.8" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="12">d</text>`,
    ansible: `<circle cx="12" cy="12" r="9.4" fill="#1A1A1A" stroke="#EE0000" stroke-width="1.5"/><path d="M12.3 6.2L16.4 16.6L11.4 12.6L9.1 16.6L12.3 6.2Z" fill="none" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/>`,
    azure: `<path d="M13.05 3.2L6.6 18.8H2.2l6.9-14.3a1.3 1.3 0 0 1 1.18-.75h2.77z" fill="#50E6FF"/><path d="M13.55 3.2l6.9 14.3a1.1 1.1 0 0 1-.98 1.6H9.9l4.2-3.4 2.1.4-4.1-9.8 1.45-3.1z" fill="#0078D4"/><path d="M9.9 19.1h9.57l-2.6-3.1-7.95-1.15-2.32 4.25z" fill="#005BA1"/>`,
    genexis: `<rect x="2" y="4.5" width="20" height="15" rx="3" fill="#00A651"/><text x="12" y="14" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="4.9">Genexis</text>`,
    inteno: `<rect x="2" y="4.5" width="20" height="15" rx="3" fill="#005596"/><text x="12" y="14" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.4">Inteno</text>`,
    airlink: `<rect x="2" y="4.5" width="20" height="15" rx="3" fill="#E31837"/><text x="12" y="14" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.0">AirLink</text>`,
    aws: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#232F3E"/><text x="12" y="13.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.8">AWS</text><path d="M6 16.5c3.5 2 8.5 2 12 0" fill="none" stroke="#FF9900" stroke-width="1.8" stroke-linecap="round"/>`,
    cloudflare: `<path d="M18.6 15.8H6.4a3.2 3.2 0 0 1-.4-6.37A4.8 4.8 0 0 1 15.2 8a3.6 3.6 0 0 1 3.4 7.8z" fill="#F38020"/>`,
    postgresql: `<path d="M16.9 4.4c-1.3-.7-2.8-.6-4 .1-.7-.4-1.6-.6-2.5-.5-2.6.2-4.6 2.3-4.6 5.2 0 1.9.7 3.7 1.7 5 .5.6.9 1.6.9 2.6v2.1c0 .9.7 1.6 1.6 1.6.7 0 1.3-.5 1.5-1.1l.4-1.4c.4.1.8.1 1.2.1.5 0 1-.1 1.4-.2.3 1 .9 2.1 1.9 2.1.8 0 1.4-.6 1.4-1.4 0-.4-.2-.7-.4-1-.4-.5-.5-1.2-.3-1.8.7-1.2 1.2-2.8 1.4-4.5.3.2.7.3 1.1.2.9-.2 1.5-1.1 1.3-2-.2-1-.9-1.7-1.6-2.1-.1-1.3-.6-2.4-1.4-3z" fill="#336791" stroke="#fff" stroke-width="1.1" stroke-linejoin="round"/><circle cx="9.6" cy="8.2" r="0.9" fill="#fff"/><circle cx="14.1" cy="8.2" r="0.9" fill="#fff"/>`,
    tailscale: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#1E293B" stroke="#60A5FA" stroke-width="1.4"/><circle cx="7.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="12" cy="8.5" r="1.6" fill="#fff"/><circle cx="16.5" cy="8.5" r="1.6" fill="#94A3B8"/><circle cx="7.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="13" r="1.6" fill="#60A5FA"/><circle cx="16.5" cy="13" r="1.6" fill="#fff"/><circle cx="12" cy="17.5" r="1.6" fill="#fff"/>`,
    gcp: `<path d="M12.2 5.2a5.2 5.2 0 0 1 4.9 3.4l2.4-1.4A7.8 7.8 0 0 0 5.4 8.7l2.5 1.4a5.2 5.2 0 0 1 4.3-4.9z" fill="#EA4335"/><path d="M18.6 10.6h-6.4v2.6h3.7a3.6 3.6 0 0 1-3.6 3.1 4 4 0 0 1-3.9-2.8L5.9 15a6.6 6.6 0 0 0 6.4 4.1c3.8 0 6.6-2.6 6.6-6.5 0-.7-.1-1.4-.3-2z" fill="#4285F4"/><path d="M8.4 13.5a3.9 3.9 0 0 1 0-2.6L5.9 9.5a6.6 6.6 0 0 0 0 5.5l2.5-1.5z" fill="#FBBC05"/><path d="M12.3 16.3a3.8 3.8 0 0 1-3.9-2.8L5.9 15a6.6 6.6 0 0 0 6.4 4.1c1.8 0 3.4-.6 4.6-1.7l-2.3-1.8a4 4 0 0 1-2.3.7z" fill="#34A853"/>`,
    openwrt: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#00B5E2"/><path d="M7.5 16.5a6.5 6.5 0 1 1 9 0" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="12" r="2.2" fill="#fff"/>`,
    pfsense: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#212121" stroke="#38BDF8" stroke-width="1.3"/><text x="12" y="15.2" text-anchor="middle" font-size="8.5" font-weight="800" font-family="system-ui,sans-serif" fill="#38BDF8">pf</text>`,
    vyos: `<rect x="2" y="2" width="20" height="20" rx="5" fill="#1E293B" stroke="#F59E0B" stroke-width="1.4"/><path d="M6.5 7.5L12 17l5.5-9.5" fill="none" stroke="#F59E0B" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>`,
    steam: `<circle cx="12" cy="12" r="9.4" fill="#1B2838" stroke="#66C0F4" stroke-width="1.4"/><circle cx="14.8" cy="9.2" r="2.7" fill="none" stroke="#fff" stroke-width="1.6"/><circle cx="14.8" cy="9.2" r="1.1" fill="#fff"/><circle cx="9.2" cy="15" r="2.1" fill="none" stroke="#fff" stroke-width="1.5"/><line x1="10.7" y1="13.6" x2="13.1" y2="11" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/><line x1="4.2" y1="12.8" x2="7.4" y2="14.4" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>`,
    hp: `<circle cx="12" cy="12" r="9.4" fill="#0096D6"/><text x="12" y="15.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="9.5">hp</text>`,
    dell: `<circle cx="12" cy="12" r="9.4" fill="#007DB8"/><text x="12" y="14.5" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="6.4">DELL</text>`,
    cisco: `<rect x="2" y="4" width="20" height="16" rx="3.5" fill="#049FD9"/><line x1="5.5" y1="10" x2="5.5" y2="14" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><line x1="8.7" y1="7.5" x2="8.7" y2="15" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><line x1="12" y1="6" x2="12" y2="16.5" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><line x1="15.3" y1="7.5" x2="15.3" y2="15" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><line x1="18.5" y1="10" x2="18.5" y2="14" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/>`,
    zyxel: `<rect x="2" y="4" width="20" height="16" rx="3.5" fill="#0076B6"/><path d="M6.8 8H17.2L7.2 16H17.2" fill="none" stroke="#fff" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>`,
    truenas: `<polygon points="12,2 21,7 21,17 12,22 3,17 3,7" fill="#0095D5"/><polygon points="12,6 17.5,9.2 17.5,14.8 12,18 6.5,14.8 6.5,9.2" fill="#fff" opacity="0.22"/><path d="M7.5 11.5L12 8.8L16.5 11.5V15.2L12 17.8L7.5 15.2Z" fill="none" stroke="#fff" stroke-width="1.5"/>`,
    homey: `<circle cx="12" cy="12" r="9.4" fill="#1e293b" stroke="#38bdf8" stroke-width="1.8"/><path d="M7 12.2L12 7.5L17 12.2V16.8H13.5V13.5H10.5V16.8H7Z" fill="#fff"/>`,
    mikrotik: `<rect x="2" y="4" width="20" height="16" rx="3.5" fill="#29323D" stroke="#64748b" stroke-width="1.4"/><path d="M5.5 16V8L9 13L12 8.5L15 13L18.5 8V16" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>`,
    aruba: `<circle cx="12" cy="12" r="9.4" fill="#FF8300"/><path d="M7.5 16.5L12 6.8L16.5 16.5M9.2 13.4H14.8" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>`,
    opnsense: `<polygon points="12,2.2 20.8,7.1 20.8,16.9 12,21.8 3.2,16.9 3.2,7.1" fill="#D94F00"/><path d="M12 6.5L16.8 9.3V14.7L12 17.5L7.2 14.7V9.3Z" fill="none" stroke="#fff" stroke-width="1.8"/>`,
    linksys: `<rect x="2" y="5" width="20" height="14" rx="3.5" fill="#0072CE"/><circle cx="7.5" cy="12" r="1.4" fill="#fff"/><circle cx="12" cy="12" r="1.4" fill="#fff"/><circle cx="16.5" cy="12" r="1.4" fill="#fff"/>`,
    homeassistant: `<circle cx="12" cy="12" r="9.4" fill="#18BCF2"/><path d="M6.5 12.2L12 7L17.5 12.2V17H13.6V13.5H10.4V17H6.5Z" fill="#fff"/>`,
    pihole: `<circle cx="12" cy="12" r="9.4" fill="#96060C"/><circle cx="12" cy="12" r="4.5" fill="#fff"/><circle cx="12" cy="12" r="2" fill="#96060C"/>`,
    adguard: `<path d="M12 2.4L19.8 5.8V11.8C19.8 16.5 16.4 20.2 12 21.6C7.6 20.2 4.2 16.5 4.2 11.8V5.8L12 2.4Z" fill="#68BC71"/><path d="M8.5 12.2L11 14.7L15.8 9.6" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`,
    shelly: `<circle cx="12" cy="12" r="9.4" fill="#0095D9"/><path d="M8.5 9.5C9.5 8 14.5 8 15.5 9.5C16.2 10.6 14.8 11.8 12 12.2C9.2 12.6 7.8 13.8 8.5 15C9.5 16.5 14.5 16.5 15.5 15" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>`,
    qnap: `<rect x="3" y="4" width="18" height="16" rx="2.8" fill="#0F172A" stroke="#38BDF8" stroke-width="1.8"/><circle cx="12" cy="12" r="4.2" fill="none" stroke="#38BDF8" stroke-width="1.8"/><line x1="14.5" y1="14.5" x2="17" y2="17" stroke="#38BDF8" stroke-width="1.8" stroke-linecap="round"/>`,
    sonos: `<rect x="2" y="5" width="20" height="14" rx="3.5" fill="#18181B" stroke="#94a3b8" stroke-width="1.4"/><text x="12" y="14.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="5.3">SONOS</text>`,
    nvidia: `<rect x="2" y="4" width="20" height="16" rx="3.5" fill="#76B900"/><path d="M6.5 12.2C8.2 8.8 15.8 8.8 17.5 12.2C15.8 15.6 8.2 15.6 6.5 12.2Z" fill="none" stroke="#fff" stroke-width="1.7"/><circle cx="12" cy="12.2" r="1.8" fill="#fff"/>`,
    nokia: `<rect x="2" y="5" width="20" height="14" rx="3" fill="#005AFF"/><text x="12" y="14.3" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="5.6" letter-spacing="0.4">NOKIA</text>`,
    huawei: `<circle cx="12" cy="12" r="9.2" fill="#CF0A2C"/><path d="M12 6.5L10.4 13.5H13.6L12 6.5ZM7.5 10.5L11 14.5L9 16L7.5 10.5ZM16.5 10.5L13 14.5L15 16L16.5 10.5Z" fill="#fff"/>`,
    zte: `<rect x="2" y="5" width="20" height="14" rx="3.5" fill="#0066B3"/><text x="12" y="14.6" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="7.4">ZTE</text>`,
    netgear: `<rect x="2" y="4" width="20" height="16" rx="3.5" fill="#0f172a" stroke="#38bdf8" stroke-width="1.6"/><text x="12" y="14.4" text-anchor="middle" fill="#38bdf8" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="6.8">NG</text>`,
    fortinet: `<rect x="3" y="3" width="18" height="18" rx="3" fill="#EE3124"/><rect x="6.5" y="6.5" width="3" height="3" fill="#fff"/><rect x="10.5" y="6.5" width="3" height="3" fill="#fff"/><rect x="14.5" y="6.5" width="3" height="3" fill="#fff"/><rect x="6.5" y="10.5" width="3" height="3" fill="#fff"/><rect x="14.5" y="10.5" width="3" height="3" fill="#fff"/><rect x="6.5" y="14.5" width="3" height="3" fill="#fff"/><rect x="10.5" y="14.5" width="3" height="3" fill="#fff"/><rect x="14.5" y="14.5" width="3" height="3" fill="#fff"/>`,
    sagemcom: `<circle cx="12" cy="12" r="9" fill="#0284C7"/><text x="12" y="15.2" text-anchor="middle" fill="#fff" font-family="Arial,Helvetica,sans-serif" font-weight="900" font-size="9">S</text>`,
    unmanaged_switch: `<rect x="2" y="2.5" width="20" height="19" rx="3" fill="#1e293b" stroke="#f59e0b" stroke-width="1.8"/><path d="M5.5 7.5H18.5V15.5H15.8V17.5H14V19H10V17.5H8.2V15.5H5.5Z" fill="#0f172a" stroke="#fbbf24" stroke-width="1.2"/><line x1="8" y1="8.2" x2="8" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="10.7" y1="8.2" x2="10.7" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="13.3" y1="8.2" x2="13.3" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="16" y1="8.2" x2="16" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><rect x="4.5" y="4.5" width="2.4" height="1.6" rx="0.5" fill="#22c55e"/><rect x="17.1" y="4.5" width="2.4" height="1.6" rx="0.5" fill="#fbbf24"/>`,
    switch: `<rect x="2" y="2.5" width="20" height="19" rx="3" fill="#1e293b" stroke="#fbbf24" stroke-width="1.8"/><path d="M5.5 7.5H18.5V15.5H15.8V17.5H14V19H10V17.5H8.2V15.5H5.5Z" fill="#0f172a" stroke="#fbbf24" stroke-width="1.2"/><line x1="8" y1="8.2" x2="8" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="10.7" y1="8.2" x2="10.7" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="13.3" y1="8.2" x2="13.3" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><line x1="16" y1="8.2" x2="16" y2="11.2" stroke="#fbbf24" stroke-width="1.3"/><rect x="4.5" y="4.5" width="2.4" height="1.6" rx="0.5" fill="#22c55e"/><rect x="17.1" y="4.5" width="2.4" height="1.6" rx="0.5" fill="#fbbf24"/>`
  };
  const BUILTIN_ICON_CATALOG = [
    { key: "asus",             label: "ASUS Router / AiMesh" },
    { key: "tplink",           label: "TP-Link" },
    { key: "unifi",            label: "Ubiquiti / UniFi" },
    { key: "netgear",          label: "NETGEAR" },
    { key: "fortinet",         label: "Fortinet / FortiGate" },
    { key: "huawei",           label: "Huawei" },
    { key: "zte",              label: "ZTE" },
    { key: "sagemcom",         label: "Sagemcom" },
    { key: "proxmox",          label: "Proxmox VE" },
    { key: "synology",         label: "Synology / NAS" },
    { key: "intel",            label: "Intel" },
    { key: "dyson",            label: "Dyson" },
    { key: "roborock",         label: "Roborock" },
    { key: "bosch",            label: "Bosch / BSH" },
    { key: "tuya",             label: "Tuya Smart" },
    { key: "nanoleaf",         label: "Nanoleaf" },
    { key: "hue",              label: "Philips Hue" },
    { key: "samsung",          label: "Samsung" },
    { key: "sony",             label: "Sony" },
    { key: "lg",               label: "LG Electronics" },
    { key: "lenovo",           label: "Lenovo" },
    { key: "xbox",             label: "Xbox" },
    { key: "syncro",           label: "Syncro MSP" },
    { key: "datto",            label: "Datto RMM" },
    { key: "ansible",          label: "Ansible" },
    { key: "azure",            label: "Microsoft Azure" },
    { key: "genexis",          label: "Genexis FiberTwist" },
    { key: "inteno",           label: "Inteno / IOPSYS" },
    { key: "airlink",          label: "Sierra Wireless AirLink" },
    { key: "aws",              label: "Amazon AWS" },
    { key: "cloudflare",       label: "Cloudflare" },
    { key: "postgresql",       label: "PostgreSQL" },
    { key: "tailscale",        label: "Tailscale / VPN Mesh" },
    { key: "gcp",              label: "Google Cloud (GCP)" },
    { key: "openwrt",          label: "OpenWrt" },
    { key: "pfsense",          label: "pfSense" },
    { key: "vyos",             label: "VyOS" },
    { key: "steam",            label: "Steam / Steam Deck" },
    { key: "hp",               label: "HP" },
    { key: "dell",             label: "Dell" },
    { key: "cisco",            label: "Cisco" },
    { key: "zyxel",            label: "Zyxel" },
    { key: "truenas",          label: "TrueNAS" },
    { key: "homey",            label: "Athom Homey" },
    { key: "mikrotik",         label: "MikroTik" },
    { key: "aruba",            label: "HPE Aruba" },
    { key: "opnsense",         label: "OPNsense / pfSense" },
    { key: "linksys",          label: "Linksys" },
    { key: "homeassistant",    label: "Home Assistant" },
    { key: "pihole",           label: "Pi-hole" },
    { key: "adguard",          label: "AdGuard Home" },
    { key: "shelly",           label: "Shelly / Sonoff" },
    { key: "qnap",             label: "QNAP NAS" },
    { key: "sonos",            label: "Sonos" },
    { key: "nvidia",           label: "NVIDIA" },
    { key: "nokia",            label: "Nokia Switch / NSP" },
    { key: "switch",           label: "Managed Switch (RJ45)" },
    { key: "unmanaged_switch", label: "Unmanaged Switch (RJ45)" },
    { key: "cluster",          label: "Raspberry Pi" },
    { key: "tux",              label: "Linux / Tux" },
    { key: "windows",          label: "Windows" },
    { key: "apple",            label: "Apple" },
    { key: "android",          label: "Android" },
    { key: "google",           label: "Google / Nest" },
    { key: "prusa",            label: "Prusa Hexagon" },
    { key: "printer3d",        label: "3D Printer" },
    { key: "playstation",      label: "PlayStation" },
    { key: "nintendo",         label: "Nintendo Switch" },
    { key: "ikea",             label: "IKEA DIRIGERA" }
  ];
  const ISP_ICON_CATALOG = [
    { key: "dna",              label: "DNA Oyj" },
    { key: "telia",            label: "Telia Finland Oyj" },
    { key: "cinia",            label: "Cinia Oy" },
    { key: "elisa",            label: "Elisa Oyj" },
    { key: "globalconnect",    label: "GlobalConnect" },
    { key: "valoo",            label: "Valoo Oy" },
    { key: "valokuitunen",     label: "Valokuitunen Oy" },
    { key: "tnnet",            label: "TNNet Oy" },
    { key: "s1networks",       label: "S1Networks" },
    { key: "vodafone",         label: "Vodafone" },
    { key: "telekom",          label: "Deutsche Telekom" },
    { key: "telefonica",       label: "Telefónica" },
    { key: "o2",               label: "O2" },
    { key: "bt",               label: "BT Group" }
  ];
  const EMOJI_ICON_CATALOG = [
    "router", "ap", "modem", "wan", "poe_injector", "patch_panel",
    "server", "pc", "smarthome", "google", "iot", "media", "unknown"
  ];

  // The line icon that stands for each emoji of CAT_STYLE and of the smart home hubs. Only an emoji that somebody chose is shown as one.
  const LINE_ICON = {
    "🌐": "globe", "📡": "radio", "🛡️": "router", "📶": "wifi", "🔀": "network", "⚡": "zap", "🧱": "grid", "🖥️": "server", "🔋": "battery",
    "🧩": "cpu", "💻": "monitor", "🏠": "home", "🔊": "speaker", "💡": "lightbulb", "📺": "tv", "❓": "help",
    "🔌": "plug", "🎛️": "sliders", "🔘": "circleDot", "👁️": "activity", "🌡️": "thermometer", "🚪": "doorOpen", "💧": "droplet", "🪟": "blinds", "🌬️": "waves",
  };
  const lineIcon = (emoji, category) => ({
    kind: "svg", key: LINE_ICON[emoji] || "help",
    svg: window.LanMapIcons.strokes(LINE_ICON[emoji] || "help", (CAT_STYLE[category] || CAT_STYLE.unknown).color),
  });

  // For the lists of a hub: the icon of a kind of device, in the colour of the text.
  const typeIcon = (emoji, size) => window.LanMapIcons.svgIcon(LINE_ICON[emoji] || "help", size, true);

  function ensureCustomIcons() {
    if (!S.data) return {};
    if (!S.data.customIcons || typeof S.data.customIcons !== "object" || Array.isArray(S.data.customIcons)) {
      S.data.customIcons = {};
    }
    return S.data.customIcons;
  }

  function isSafeIconDataUrl(url) {
    return typeof url === "string" && /^data:image\/(?:png|jpeg|jpg|gif|webp|svg\+xml);base64,[A-Za-z0-9+/=\s]+$/i.test(url.trim());
  }

  function getNodeIconInfo(node) {
    const ic = node?.icon || "";
    const customMap = S.data?.customIcons || {};
    if (ic && customMap[ic] && isSafeIconDataUrl(customMap[ic].dataUrl)) {
      return { kind: "image", key: ic, dataUrl: customMap[ic].dataUrl.trim(), name: customMap[ic].name || ic };
    }
    if (ic && CUSTOM_SVG[ic]) {
      return { kind: "svg", key: ic, svg: CUSTOM_SVG[ic] };
    }
    if (ic && ic.startsWith("emoji:")) {
      const catKey = ic.slice(6);
      return { kind: "emoji", emoji: CAT_STYLE[catKey]?.icon || CAT_STYLE[node?.category]?.icon || "❓" };
    }
    if (!ic && node?.category && CUSTOM_SVG[node.category]) {
      return { kind: "svg", key: node.category, svg: CUSTOM_SVG[node.category] };
    }
    if (!ic && node?.dirigeraMeta && window.LanMapDirigera?.deviceEmoji) {
      return lineIcon(window.LanMapDirigera.deviceEmoji(node.dirigeraMeta.type, node.dirigeraMeta.deviceType), node.category);
    }
    if (!ic && node?.hueMeta && window.LanMapHue?.deviceEmoji) {
      return lineIcon(window.LanMapHue.deviceEmoji(node.hueMeta.type, node.hueMeta.deviceType), node.category);
    }
    return lineIcon(CAT_STYLE[node?.category]?.icon, node?.category);
  }

  function iconHtml(node, size = 14) {
    const info = getNodeIconInfo(node);
    if (info.kind === "image") {
      return `<img src="${esc(info.dataUrl)}" alt="" width="${size}" height="${size}" style="width:${size}px;height:${size}px;object-fit:contain;vertical-align:-2px;flex-shrink:0;border-radius:3px" />`;
    }
    if (info.kind === "svg") {
      return `<svg viewBox="0 0 24 24" width="${size}" height="${size}" style="width:${size}px;height:${size}px;display:inline-block;vertical-align:-2px;flex-shrink:0">${info.svg}</svg>`;
    }
    return `<span style="font-size:${Math.max(12, size)}px;line-height:1">${info.emoji}</span>`;
  }

  function buildIconOptionsHtml(currentVal = "") {
    const customMap = ensureCustomIcons();
    const cur = currentVal || "";
    const ispOpts = ISP_ICON_CATALOG.map(it =>
      `<option value="${it.key}" ${cur === it.key ? "selected" : ""}>${esc(it.label)}</option>`
    ).join("");
    const builtinOpts = BUILTIN_ICON_CATALOG.map(it =>
      `<option value="${it.key}" ${cur === it.key ? "selected" : ""}>${esc(it.label)}</option>`
    ).join("");
    const emojiOpts = EMOJI_ICON_CATALOG.map(k => {
      const val = `emoji:${k}`;
      const meta = CAT_STYLE[k] || { icon: "❓", label: k };
      return `<option value="${val}" ${cur === val ? "selected" : ""}>${meta.icon} ${esc(meta.label)}</option>`;
    }).join("");
    const customEntries = Object.entries(customMap);
    const customGroup = customEntries.length
      ? `<optgroup label="Custom Uploaded Icons">${customEntries.map(([k, v]) =>
          `<option value="${esc(k)}" ${cur === k ? "selected" : ""}>🖼 ${esc(v.name || k)}</option>`
        ).join("")}</optgroup>`
      : "";
    return `
      <option value="" ${cur === "" ? "selected" : ""}>✨ Auto (Category default)</option>
      <optgroup label="ISP / WAN Providers">${ispOpts}</optgroup>
      <optgroup label="Built-in Vector Icons">${builtinOpts}</optgroup>
      <optgroup label="Standard Emojis">${emojiOpts}</optgroup>
      ${customGroup}
      <option value="__upload__">⬆ Upload Custom Icon…</option>
    `;
  }

  Object.assign(P, { CAT_STYLE, LINK_STYLE, ensureCustomIcons, isSafeIconDataUrl, getNodeIconInfo, iconHtml, buildIconOptionsHtml });
  window.LanMapDeviceIcons = { typeIcon };
})();
