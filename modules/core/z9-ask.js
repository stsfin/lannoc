/* Z9 Control Center — Ask Z9: the answer to a question in plain words, with what is wrong with an endpoint and the action it asks for.
 * Drawn in the command palette (Ctrl+K) and in Audit → Ask My Network. Nothing is changed before the user presses the button of an action. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, rmmHeaders, postConfirmed, serverText, press, moreRows, nodeIp } = window.Z9Core;
  const MINUTES = [30, 60, 120, 240, 480, 1440];

  // A text the server names by its key, with what the endpoint said behind it: "Free disk space 9 % (C:)".
  const words = (x) => serverText(x.key, x.text, x.params).replace(/\s+/g, " ").trim() + (x.detail ? ` (${x.detail})` : "");
  const chip = (text, tone = "") => `<span class="badge ${tone}" style="margin:2px 2px 0 0">${esc(text)}</span>`;
  const when = (iso) => { const d = new Date(iso); return iso && !Number.isNaN(d.getTime()) ? d.toLocaleString() : ""; };
  const note = (text) => `<div class="hint" style="font-size:11.5px;margin-top:4px">${esc(text)}</div>`;
  const head = (text) => `<div style="font-weight:600;margin:10px 0 4px">${esc(text)}</div>`;

  function understood(u) {
    const or = ` <span class="hint">${esc(t("askOr", "or"))}</span> `;
    const names = (u.words || []).map((row) => row.map((w) => chip(w)).join("")).join(or);
    const ways = (u.any || []).map((way) => way.map((c) => chip(words(c), "ok")).join("")).join(or);
    const all = names + (u.all || []).map((c) => chip(words(c), "ok")).join("") + ways;
    return (all ? `<div style="margin-bottom:6px"><span class="hint">${esc(t("askUnderstood", "Z9 looked for:"))}</span> ${all}</div>` : "")
      + (u.ignored?.length ? `<div class="hint" style="color:var(--warn,#f59e0b)">${esc(t("askIgnored", "Not used, because no endpoint has it: {words}", { words: u.ignored.join(", ") }))}</div>` : "");
  }

  const row = (attrs, name, sub, extra = "") => `
    <div style="display:flex;gap:8px;align-items:center;padding:6px 0;border-bottom:1px solid var(--border)">
      <button type="button" class="btn xs" ${attrs} style="flex:1;min-width:0;text-align:start;white-space:normal"><b>${esc(name)}</b> <span class="hint">${esc(sub)}</span></button>${extra}
    </div>`;
  const state = (on) => (on === true ? "🟢" : on === false ? "🔴" : "⚪");

  function agentRow(a) {
    const why = (a.why || []).map(words).join(" · ");
    return row(`data-ask-agent="${esc(a.agent_id)}"`, `${state(a.online)} ${a.hostname || a.agent_id}`, [a.os, why].filter(Boolean).join(" · "),
      `<button type="button" class="btn xs" data-ask-check="${esc(a.agent_id)}">${esc(t("askCheck", "What is wrong?"))}</button>`);
  }

  function nodeRow(n) {
    const kind = window.Z9App?.categoryLabel?.(n.category) || n.category;
    const node = (window.Z9App?.getData?.()?.nodes || []).find((x) => x.id === n.id);
    return row(`data-ask-node="${esc(n.id)}"`, `${state(n.online)} ${n.label}`, [kind, node && nodeIp(node)].filter(Boolean).join(" · "));
  }

  // ---- what is wrong with this computer ----
  async function showSummary(box, agentId, inWords = false) {
    box.innerHTML = `<div class="hint">${esc(t("loadingWord", "Loading..."))}</div>`;
    let r;
    try {
      const lang = window.Z9I18n?.getLang?.() || "en";
      r = await fetchJson(`/api/v60/ask/summary?agent_id=${encodeURIComponent(agentId)}${inWords ? `&words=1&lang=${encodeURIComponent(lang)}` : ""}`, { headers: rmmHeaders() });
    } catch (e) {
      box.innerHTML = note(`✕ ${e.message}`);
      return;
    }
    const parts = { services: t("nocProSvcColName", "Service"), disk: t("epPageDisk", "Disk"), events: t("flowBlkCfgLogName", "Event log"), encrypted: t("commonEncryption", "Disk encryption"), antivirus: t("epOverAntivirus", "Antivirus") };
    const list = (rows) => `<ul style="margin:0;padding-inline-start:18px">${rows.map((x) => `<li style="overflow-wrap:anywhere">${x}</li>`).join("")}</ul>`;
    box.innerHTML = `
      <div class="settings-card" style="margin:8px 0">
        <b>${esc(r.hostname)}</b>
        ${r.summary ? `<div style="margin-top:6px;white-space:pre-wrap">${esc(r.summary)}</div>${note(t("askAiNote", "Written by the Local AI from the list below. Check it before you act."))}` : ""}
        ${r.aiError ? note(`✕ ${serverText(r.aiError.error_key, r.aiError.error, r.aiError.error_params)}`) : ""}
        ${r.found.length || r.events.length ? "" : `<div style="margin-top:6px">${esc(t("askNothing", "Nothing wrong in what this computer has reported."))}</div>`}
        ${r.found.length ? head(t("askFound", "What it reports")) + list(r.found.map((x) => esc(words(x) + (x.at ? ` · ${when(x.at)}` : "")))) : ""}
        ${r.events.length ? head(t("askErrors", "Errors in the last {n} days", { n: r.days })) + list(r.events.map((e) => `<b>${e.count}×</b> ${esc([e.source, e.event_id].filter(Boolean).join(" "))} <span class="hint">${esc(e.message)}</span>`)) : ""}
        ${r.changes.length ? head(t("askChanges", "Changes in the last {n} days", { n: r.days })) + list(r.changes.map((c) => esc([when(c.at), c.what || c.action.replace(/_/g, " "), c.actor].filter(Boolean).join(" · ")))) : ""}
        ${r.missing.length ? note(t("askMissing", "Not reported by this computer: {what}", { what: r.missing.map((m) => parts[m]).join(", ") })) : ""}
        ${r.ai && !r.summary ? `<button type="button" class="btn xs" data-ask-words style="margin-top:8px">${ico("bot", 13)} ${esc(t("slogAiSumBtn", "Summarise with AI"))}</button>` : ""}
      </div>`;
    press(box.querySelector("[data-ask-words]"), () => showSummary(box, agentId, true));
  }

  // ---- the action the question asks for ----
  const field = (label, input) => `<label style="display:flex;flex-direction:column;gap:3px;margin-top:8px">${esc(label)}${input}</label>`;
  const text = (name, value, max) => `<input type="text" data-ask-f="${name}" value="${esc(value)}" maxlength="${max}" />`;
  const span = (min) => (min % 60 ? `${min} min` : `${min / 60} h`);
  const CARDS = {
    restart_service: { title: () => t("askRestartSvc", "Restart a service"), draw: (a) => field(t("nocProSvcColName", "Service"), text("service", a.service, 128)), sent: true },
    isolate: {
      title: () => t("isolateBtn", "Isolate Host Now"), sent: true,
      draw: (a) => note(t("isolateIsoQ", "Cut {host} off from the network? Only this Z9 server can reach it until you restore the network.", { host: a.hostname })) + field(t("slogReason", "Reason"), text("reason", "", 200)),
    },
    maintenance: {
      title: () => t("commonUpcMaint", "Maintenance window"),
      draw: (a) => note(t("askMaintNote", "It starts now and mutes the alerts of this computer.")) + field(t("slogDuration", "Duration"), `<select data-ask-f="minutes">${[...new Set([...MINUTES, a.minutes])].sort((x, y) => x - y)
        .map((m) => `<option value="${m}" ${m === a.minutes ? "selected" : ""}>${span(m)}</option>`).join("")}</select>`),
    },
    ticket: { title: () => t("ticketCreateBtn", "Create ticket"), draw: (a) => field(t("flowBlkCfgTitle", "Title"), text("title", a.title, 180)) },
  };

  function showAction(box, action) {
    const card = CARDS[action?.kind];
    if (!card) return;
    const box2 = document.createElement("div");
    box2.className = "settings-card";
    box2.style.cssText = "margin:0 0 10px;border-color:var(--accent)";
    box2.innerHTML = `
      <b>${esc(card.title())} · ${esc(action.hostname)}</b>
      ${card.draw(action)}
      ${card.sent && !action.online ? note(t("askOffline", "This computer is offline. The command waits until it is back.")) : ""}
      <div style="display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap">
        <button type="button" class="btn xs ${action.kind === "isolate" ? "danger" : "primary"}" data-ask-do>${esc(card.title())}</button>
        <span class="hint" role="status" aria-live="polite" data-ask-line>${esc(t("askWaits", "Nothing happens until you press the button."))}</span>
      </div>`;
    box.prepend(box2);
    const line = box2.querySelector("[data-ask-line]"), go = box2.querySelector("[data-ask-do]");
    press(go, async () => {
      const body = { kind: action.kind, agent_id: action.agent_id };
      box2.querySelectorAll("[data-ask-f]").forEach((el) => { body[el.dataset.askF] = el.dataset.askF === "minutes" ? Number(el.value) : el.value.trim(); });
      try {
        const r = await postConfirmed("/api/v56/rmm-agent/ask/act", body, `${card.title()}: ${action.hostname}`);
        if (!r) return;
        line.textContent = r.ticket_id ? `${t("commonDone", "Done.")} ${r.ticket_id}` : card.sent ? t("askSent", "Sent. The result is in the command history of {host}.", { host: action.hostname }) : t("commonDone", "Done.");
        go.remove();
        box2.querySelectorAll("[data-ask-f]").forEach((el) => { el.disabled = true; });
      } catch (e) { line.textContent = `✕ ${e.message}`; }
    });
  }

  // Draws the answer in box. leave() runs before the page goes to a device or an endpoint.
  let latest = 0;
  async function answer(box, question, leave = () => {}) {
    const mine = ++latest;
    box.innerHTML = `<div class="hint" style="padding:8px 0">${esc(t("loadingWord", "Loading..."))}</div>`;
    let r;
    try { r = await fetchJson(`/api/v60/ask?q=${encodeURIComponent(question)}`, { headers: rmmHeaders(), timeoutMs: 60000 }); } catch (e) {
      if (mine === latest) box.innerHTML = note(`✕ ${e.message}`);
      return;
    }
    if (mine !== latest || !box.isConnected) return;
    if (r.action) {
      box.innerHTML = "";
      showAction(box, r.action);
      return;
    }
    const rows = [...r.matched_agents.map(agentRow), ...r.matched_nodes.map(nodeRow)];
    box.innerHTML = `<div data-ask-main>${understood(r.understood)}
      ${rows.join("") || `<div>${esc(t("askNone", "No matching devices or agents found."))}</div>${r.parser_mode === "local_ai" ? "" : note(t("askLangNotice", "This search understands keywords in the language of the page and in English, and does not use Local AI."))}`}${moreRows(r.total_matches, rows.length)}
      ${r.not_reported ? note(t("askNotReported", "Not in the list, because they never reported this: {n}", { n: r.not_reported })) : ""}</div><div data-ask-sum></div>`;
    const summary = box.querySelector("[data-ask-sum]");
    const see = async (id) => { await showSummary(summary, id); summary.scrollIntoView({ block: "nearest" }); };
    box.querySelectorAll("[data-ask-agent]").forEach((b) => b.addEventListener("click", () => { leave(); window.Z9RmmConsole?.openAgent(b.dataset.askAgent); }));
    box.querySelectorAll("[data-ask-node]").forEach((b) => b.addEventListener("click", () => { leave(); window.Z9Jump.toDevice(b.dataset.askNode); }));
    box.querySelectorAll("[data-ask-check]").forEach((b) => press(b, () => see(b.dataset.askCheck)));
    if (r.named_agents.length === 1 && r.matched_agents.length === 1) await see(r.named_agents[0].agent_id);
  }

  window.Z9Ask = { answer };
})();
