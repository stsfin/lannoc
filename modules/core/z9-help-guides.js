/* Z9 Control Center — Help & Setup Guides (Tools): address flags, shortcuts, integrations and the API at a glance. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;

  function draw(box) {
    box.innerHTML = `
      <div id="v47-help-guide-body" style="display:flex;flex-direction:column;gap:12px;font-size:12.5px">
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🔗 URL Hash Flags &amp; Wallboard Kiosk URLs</div>
          <div class="kv-row"><code>#wallboard</code><span>Open directly in full-screen Wallboard / Kiosk mode</span></div>
          <div class="kv-row"><code>#wallboard&amp;room=Office</code><span>Wallboard locked &amp; isolated to a specific room</span></div>
          <div class="kv-row"><code>#wallboard&amp;cycle=20</code><span>Wallboard auto-tour cycling rooms every 20s</span></div>
          <div class="kv-row"><code>#wallboard&amp;maps=20</code><span>Wallboard auto-switching LAN ↔ Zigbee ↔ Matter maps every 20s</span></div>
          <div class="kv-row"><code>#flyby</code><span>Launch directly into SGI IRIX WebGL 3D Flyby mode</span></div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">⌨️ Keyboard Shortcuts</div>
          <div class="kv-row"><code>W</code><span>Toggle Wallboard / Kiosk mode</span></div>
          <div class="kv-row"><code>F</code><span>Toggle 3D WebGL Flyby mode (WASD/Arrows + Mouse to fly)</span></div>
          <div class="kv-row"><code>Ctrl+Z / Ctrl+Y</code><span>Undo / Redo topology edits (35-step stack)</span></div>
          <div class="kv-row"><code>Shift + Drag</code><span>Box multi-select &amp; align/distribute devices</span></div>
          <div class="kv-row"><code>Esc</code><span>Exit Wallboard, Sub-Map, Focus, or open modals</span></div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🔌 Homelab Integration Guides</div>
          <div><b>Windows Server (SSH Get-Counter):</b> Enable OpenSSH Server (<code>Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0</code>, <code>Start-Service sshd</code>), open TCP <code>22</code>, and enter Username/Password in Settings.</div>
          <div style="margin-top:4px"><b>TrueNAS SCALE (24.x / 25.x+):</b> Create an API Key in <i>Credentials → API Keys</i>, enter IP in Settings, and click <b>🔌 Test TrueNAS</b>. Supports REST &amp; WebSocket JSON-RPC 2.0 (<code>pool.query</code>, <code>app.query</code>).</div>
          <div style="margin-top:4px"><b>IKEA DIRIGERA:</b> Enter Hub IP, click <b>1. Start Pairing</b>, short-press the bottom hub button, then click <b>2. Complete Pairing</b>.</div>
          <div style="margin-top:4px"><b>Philips Hue Bridge:</b> Click <b>Discover Bridge</b> (or enter IP), press the round <b>Link</b> button on top of the Bridge, then click <b>🔗 Pair</b> within 30s.</div>
          <div style="margin-top:4px"><b>NUT UPS / Pi-hole / AdGuard:</b> Query NUT on TCP <code>:3493</code> in Node Inspector, or configure Pi-hole/AdGuard URL in Settings for live DNS Stats.</div>
        </div>
        <div class="kv-box">
          <div style="font-weight:700;color:var(--accent);margin-bottom:4px">🌐 External REST API, Prometheus &amp; Webhooks</div>
          <div class="hint" style="margin-bottom:4px">Generate a static API key in <b>⚙️ Settings → Admin PIN</b> and pass it as <code>X-Api-Key: lm_...</code> or <code>Authorization: Bearer lm_...</code>.</div>
          <div class="kv-row"><code>GET /api/docs</code><span>OpenAPI 3.0.3 JSON specification</span></div>
          <div class="kv-row"><code>GET /metrics</code><span>Prometheus scrape endpoint (Grafana)</span></div>
          <div class="kv-row"><code>GET /api/v1/summary</code><span>Compact online/offline/WAN summary JSON</span></div>
          <div class="kv-row"><code>GET /api/v1/devices</code><span>List all devices (or <code>/api/v1/devices/{id}</code>)</span></div>
          <div class="kv-row"><code>POST /api/v1/devices/{id}/wol</code><span>Send Wake-on-LAN packet by ID or name</span></div>
          <div class="kv-row"><code>POST /api/v1/scan</code><span>Trigger an immediate LAN quick-scan</span></div>
          <div class="kv-row"><code>POST /api/v1/webhook/event</code><span>Push event <code>{"nodeId","title","detail","kind"}</code></span></div>
          <pre style="margin:6px 0 0;padding:8px;background:var(--surface);border:1px solid var(--border);border-radius:6px;overflow:auto;font-size:10.5px">curl -s -H "X-Api-Key: lm_xxx" http://&lt;host&gt;:8765/api/v1/summary
curl -X POST -H "X-Api-Key: lm_xxx" http://&lt;host&gt;:8765/api/v1/devices/srv-nas/wol
curl -X POST -H "X-Api-Key: lm_xxx" -H "Content-Type: application/json" -d '{"title":"Backup OK","detail":"TrueNAS snapshot done"}' http://&lt;host&gt;:8765/api/v1/webhook/event</pre>
        </div>
      </div>
    `;
    try { window.LanMapI18n?.apply?.(); } catch (_) {}
    try { window.LanMapIcons?.applyIcons?.(); } catch (_) {}
  }

  // For the "?" help window: opens the guides, and gives them as plain text for its search.
  window.LanMapHelpGuides = {
    open() {
      document.getElementById("tab-tools")?.click();
      window.LanMapToolsTab.openPage("help");
    },
    sections() {
      const tmp = document.createElement("div");
      draw(tmp);
      return [...tmp.querySelectorAll(".kv-box")].map((box) => {
        const [head, ...rest] = box.children;
        return { title: (head?.textContent || "").trim(), items: rest.map((c) => c.textContent.replace(/\s+/g, " ").trim()).filter(Boolean) };
      });
    },
  };

  window.LanMapToolsTab.addPage({ id: "help", order: 40, label: () => `❓ ${t("v47ToolsHelpTab", "Help & Setup Guides")}`, draw });
})();
