/* Z9 Control Center — The Tech Companion: a small program on the technician's own computer that lets the file manager open its drives. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;
  const BASE = "http://127.0.0.1:17945";
  let cachedSecret = "";

  async function ensureSecret() {
    if (cachedSecret) return cachedSecret;
    try {
      const res = await fetchJson("/api/v56/rmm-agent/companion-secret", { headers: authHeaders() });
      if (res?.secret) cachedSecret = String(res.secret);
    } catch (_) {}
    return cachedSecret;
  }

  async function call(path, body, signal) {
    const sec = await ensureSecret();
    const hdrs = sec ? { "X-Z9-Companion-Secret": sec } : {};
    let r;
    try {
      const opts = body
        ? { method: "POST", headers: { "Content-Type": "application/json", ...hdrs }, body: JSON.stringify(body), signal }
        : { headers: hdrs, signal };
      r = await (await fetch(BASE + path, opts)).json();
    } catch (_) {
      throw new Error(t("fmErrCompanionGone", "The Tech Companion on this computer no longer answers."));
    }
    if (!r.ok) throw new Error(t("fmErrLocal", "This computer's file helper reported: {why}", { why: r.error || "?" }));
    return r;
  }

  // { os, home, mode, … } when it runs on this computer, else null.
  async function find() {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 900);
    try { return await call("/ping", null, ctl.signal); } catch (_) { return null; } finally { clearTimeout(timer); }
  }

  const list = async (dir) => (await call(dir ? `/list?path=${encodeURIComponent(dir)}` : "/roots")).entries || [];
  const read = (path, offset, length) => call("/read", { path, offset, length });
  const write = (path, offset, dataB64, final) => call("/write", { path, offset, data_b64: dataB64, final });

  // How to install it: the commands accept this server's own certificate, agree on a shared secret, and nothing runs as root.
  async function showInstall() {
    let pins = null;
    let instTok = "";
    try { pins = (await fetchJson("/api/tls/status", { headers: authHeaders() })).pins; } catch (_) {}
    try {
      const s = await fetchJson("/api/v56/rmm-agent/companion-secret", { headers: authHeaders() });
      if (s?.secret) cachedSecret = String(s.secret);
      if (s?.install_token) instTok = String(s.install_token);
    } catch (_) {}
    const q = instTok ? `?t=${encodeURIComponent(instTok)}` : "";
    const cmd = (kind, file) => window.LanMapPinnedInstallCmd(kind, `${location.origin}/api/v56/rmm-agent/${file}${q}`, pins?.cert_sha256 ? pins : null);
    const block = (os, text) => `<div><strong>${os}:</strong><pre style="margin:4px 0 0;padding:8px;background:var(--panel2);border:1px solid var(--border);border-radius:6px;overflow:auto;user-select:all">${esc(text)}</pre></div>`;
    window.LanMapUI.openModal({
      title: t("v79CompTitle", "Z9 Control Center Tech Companion Helper"), icon: "download", maxWidth: "620px",
      content: `<div style="display:flex;flex-direction:column;gap:10px;font-size:12.5px">
        <p style="margin:0">${esc(t("v80CompDesc", "Install the lightweight Tech Companion helper on your technician PC to browse its local drives over HTTP without enrolling it in RMM. Run it as your own user, not as root or SYSTEM: it can open the files your account can open, and it only answers this Control Center."))}</p>
        ${block("Windows (PowerShell)", cmd("windows", "companion-install.ps1"))}
        ${block("macOS / Linux", cmd("user", "companion-install.sh"))}
      </div>`,
    });
  }

  window.LanMapTechCompanion = { find, list, read, write, showInstall };
})();
