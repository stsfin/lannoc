/* Z9 Control Center — The card in Settings → Local AI & Copilot that lets other AIs ask Z9 over MCP. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, authHeaders, newSettingsCard, keepCard, drawCard } = window.Z9Core;

  async function mountMcpCard(fresh) {
    const card = newSettingsCard("settings-mcp-card", "ai");
    if (!card) return;
    const title = `${ico("plug", 16)} ${esc(t("mcpTitle", "Connection for other AIs (MCP)"))}`;
    let cfg;
    try {
      cfg = await fetchJson("/api/mcp/config", { headers: authHeaders() });
    } catch (e) {
      drawCard(card, `<div class="settings-card-head"><h3>${title}</h3></div><p class="hint" style="margin:0">${esc(e.message)}</p>`, fresh);
      return;
    }
    const address = window.location.origin + cfg.path;
    const line = (lbl, text) => `<div><div class="hint" style="margin:0 0 2px">${esc(lbl)}</div><code style="display:block;padding:6px 8px;background:var(--panel2);border:1px solid var(--border);border-radius:6px;font-size:11.5px;overflow-wrap:anywhere;user-select:all">${esc(text)}</code></div>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <span class="v24-pill ${cfg.enabled ? "ok" : ""}">${esc(cfg.enabled ? t("epListOn", "On") : t("epListOff", "Off"))}</span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("mcpDesc", "An AI program such as Claude Code can ask Z9 by itself about devices, alerts, outages, tickets and endpoints. It can only read, and every question is in the audit log."))}</p>
      <label class="chk" style="margin:0 0 8px"><input type="checkbox" id="mcp-on" ${cfg.enabled ? "checked" : ""} /> <span>${esc(t("mcpOnLbl", "Let other AIs connect"))}</span></label>
      <div style="display:flex;flex-direction:column;gap:8px">
        ${line(t("mcpAddressLbl", "Address for the AI program"), address)}
        ${line(t("mcpHeaderLbl", "Sign-in header, with an API token from Z9"), "Authorization: Bearer z9t_…")}
        ${line(t("mcpClaudeLbl", "Command for Claude Code"), `claude mcp add --transport http z9 ${address} --header "Authorization: Bearer z9t_…"`)}
        <p class="hint" style="margin:0">${esc(t("mcpTokenHint", "Make a separate token for each AI; read-only is enough. A token limited to certain customers shows only their tickets, endpoints and hosts."))}</p>
        <p class="hint" style="margin:0;color:var(--amber)">⚠ ${esc(t("mcpCloudWarn", "What an AI reads here is sent to the company that runs it, unless the AI runs on your own computer."))}</p>
        <div><button type="button" class="btn xs" id="mcp-tokens">${ico("key", 12)} ${esc(t("tokCreateTitle", "Create API token"))}</button></div>
      </div>`, fresh);

    card.querySelector("#mcp-tokens").addEventListener("click", () => window._openSettingsCategory?.("security"));
    card.querySelector("#mcp-on").addEventListener("change", async (e) => {
      e.target.disabled = true;
      try {
        await postJson("/api/mcp/config", { enabled: e.target.checked });
        toast(t("commonSaved", "Saved"), "ok");
      } catch (err) { toast(err.message, "err"); }
      mountMcpCard(true);
    });
  }

  keepCard(mountMcpCard);
})();
