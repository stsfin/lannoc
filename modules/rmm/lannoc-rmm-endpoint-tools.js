/* Z9 Control Center — shared by the cards on an endpoint's page: requests with the chosen role and the step-up
 * verification, and following a command until the endpoint has carried it out.
 */
(function () {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => window.LanMapI18n?.t?.(k, fb) || fb || k;
  const tf = (k, fb, p) => String(t(k, fb)).replace(/\{(\w+)\}/g, (m, x) => (p && Object.prototype.hasOwnProperty.call(p, x) ? String(p[x]) : m));
  const toast = (msg, kind) => window.LanMapUI?.toast?.(msg, kind || "ok");
  const when = (ts) => (ts ? window.LanMapI18n?.formatTs?.(ts) || String(ts).slice(0, 19).replace("T", " ") : "");
  const can = (perm) => window.LanMapRmmConsole?.can?.(perm) !== false;
  // "darwin" contains "win", so a search for "win" also finds Macs.
  const isWindows = (os) => /^win/i.test(String(os || "").trim());
  const headers = () => window.LanMapRmmConsole?.headers?.() || { "Content-Type": "application/json" };

  async function api(path, body) {
    return window.LanMapCore.fetchJson(`/api/v56/rmm-agent/${path}`, body ? { method: "POST", headers: headers(), body: JSON.stringify(body) } : { headers: headers() });
  }

  const stageText = (stage) => (stage === "running"
    ? t("v68OpRunning", "Running on the endpoint…")
    : t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…"));

  // Waits until a command has ended: { ok, output, code }, or null when no answer came in time.
  async function follow(agentId, cmdId, onStage, minutes = 20) {
    const until = Date.now() + minutes * 60000;
    let delay = 1000;
    let shown = "";
    while (Date.now() < until) {
      await new Promise((r) => setTimeout(r, delay));
      delay = Math.min(delay + 400, 3000);
      let c;
      try { c = (await api(`commands/history?agent_id=${encodeURIComponent(agentId)}&cmd_id=${encodeURIComponent(cmdId)}`)).command; } catch (_) { continue; }
      if (!c) return { ok: true, output: "", code: 0 }; // a check that repeats by itself leaves the history once it has worked
      if (["queued", "dispatched", "running"].includes(c.status)) {
        const stage = c.status === "queued" ? "queued" : "running";
        if (stage !== shown && onStage) onStage(stage);
        shown = stage;
        continue;
      }
      const ok = c.status === "completed" && !c.exit_code;
      return { ok, code: c.exit_code, output: String((ok ? c.stdout : c.stderr || c.stdout) || "").trim() };
    }
    return null;
  }

  // Why a command failed, in the endpoint's own words where it gave any.
  function failText(res) {
    if (!res) return t("v68OpNoAnswer", "No result from the endpoint yet. It may be offline; the command stays queued.");
    const why = res.output.split("\n").map((l) => l.trim()).filter(Boolean).slice(0, 3).join(" ").slice(0, 400);
    return tf("v90CmdFailed", "The endpoint could not do it: {why}", { why: why || tf("v90CmdExit", "it ended with code {n}", { n: res.code ?? "?" }) });
  }

  // Sends one command and shows how it goes in `line`. Resolves to the result when the endpoint did it, else to null.
  async function run(agentId, path, body, { line = null, stepUp = "", buttons = [], done = "" } = {}) {
    const say = (msg, bad) => { if (line) { line.textContent = msg; line.style.color = bad ? "var(--danger,#ef4444)" : ""; } };
    if (stepUp && window.ensureRmmStepUp && !(await window.ensureRmmStepUp(stepUp))) return null;
    buttons.forEach((b) => { b.disabled = true; });
    try {
      const sent = await api(path, { agent_id: agentId, ...body });
      say(stageText("queued"));
      const res = sent.command?.cmd_id ? await follow(agentId, sent.command.cmd_id, (s) => say(stageText(s))) : { ok: true, output: "" };
      if (!res || !res.ok) {
        say(failText(res), true);
        if (!line?.isConnected) toast(failText(res), "err");
        return null;
      }
      const msg = done || t("v87Done", "Done.");
      say(msg);
      if (!line?.isConnected) toast(msg);
      return res;
    } catch (e) {
      say(e.message, true);
      if (!line?.isConnected) toast(e.message, "err");
      return null;
    } finally {
      buttons.forEach((b) => { b.disabled = false; });
    }
  }

  // The line under a card's buttons that says how its last command is going.
  const statusLine = (cls) => `<div class="hint ${cls}" role="status" aria-live="polite" style="margin:6px 0 0;font-size:11.5px;overflow-wrap:anywhere"></div>`;

  window.LanNocEpTools = { esc, t, tf, toast, when, can, isWindows, headers, api, follow, failText, run, stageText, statusLine };
})();
