/* Z9 Control Center — The TLS radar, a tab of the operations hub: which certificates in the network expire soon. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, rmmHeaders, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;
  const { ops, reset } = window.LanNocRmmHubs;
  const URL = "/api/v56/tls-radar";

  const sevLabel = (s) => ({ ok: t("v83SevOk", "OK"), warning: t("v83SevWarn", "warning"), urgent: t("v83SevUrgent", "urgent"), critical: t("v83SevCritical", "critical"), expired: t("v83SevExpired", "expired"), error: t("v83SevError", "error"), pending: t("v83SevPending", "pending") }[s] || s);
  const pill = (sev) => (sev === "ok" ? "ok" : sev === "warning" ? "warn" : "err");
  const day = (iso) => window.LanMapI18n?.formatTs?.(iso) || iso || "—";

  async function render(box, again, fresh) {
    const data = await fetchJson(URL, { headers: rmmHeaders() });
    const rows = data.targets || [];
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("v2513TlsTitle", "Internal & External TLS Certificate Expiry Radar"))}</strong>
          <span class="v24-pill ${data.expiring_count ? "err" : "ok"}" style="margin-left:6px;font-size:10.5px">${data.expiring_count} ${esc(t("v2513ExpiringSoon", "Expiring ≤30d"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v2513-scan">${esc(t("v2513ScanNow", "Scan All Certificates Now"))}</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <input id="v2513-host" type="text" placeholder="${esc(t("v83TlsHostPh", "example.com or 192.168.50.10"))}" style="flex:1;min-width:180px" />
        <input id="v2513-port" type="number" min="1" max="65535" value="443" aria-label="Port" title="Port" style="width:90px" />
        <input id="v2513-lbl" type="text" placeholder="${esc(t("v2513LabelPh", "Label (e.g. Proxmox Web)"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs" id="v2513-add">+ ${esc(t("v2513AddTarget", "Add Target"))}</button>
      </div>
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("v2513ColTarget", "Target"))}</th><th>${esc(t("v2513ColSubject", "Subject / Issuer"))}</th><th>${esc(t("v2513ColExpiry", "Expires"))}</th><th>${esc(t("v259ColStatus", "Status"))}</th><th></th></tr></thead>
          <tbody>
            ${rows.length ? rows.map((row) => {
              const r = row.result || {};
              const dl = typeof r.days_left === "number" ? t("v83DaysShort", "{n} d", { n: r.days_left }) : "—";
              return `<tr>
                <td><strong>${esc(row.label)}</strong><div class="hint" style="margin:0;font-size:11px"><code>${esc(row.host)}:${Number(row.port)}</code> ${row.source === "topology" ? `(${esc(t("v74TabMap", "Map"))})` : ""}</div></td>
                <td>${r.subject_cn ? `${esc(r.subject_cn)}<div class="hint" style="margin:0;font-size:11px">${esc(r.issuer_cn || "")}${r.self_signed ? ` · ${esc(t("v83SelfSigned", "Self-signed"))}` : ""}</div>` : `<span class="hint">${esc(trMsg(r.error) || t("v2513NotScanned", "Not scanned yet"))}</span>`}</td>
                <td>${esc((r.not_after || "").slice(0, 10) || "—")} (${esc(dl)})</td>
                <td><span class="v24-pill ${pill(r.severity || "")}" style="font-size:10.5px">${esc(sevLabel(r.severity || "pending"))}</span></td>
                <td style="white-space:nowrap">
                  ${r.sha256 ? `<button type="button" class="btn xs v2513-insp" data-id="${esc(row.id)}">${esc(t("v2513Inspect", "Inspect"))}</button>` : ""}
                  ${row.source === "custom" ? `<button type="button" class="btn xs v2513-del" data-id="${esc(row.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}" title="${esc(t("deleteBtn", "Delete"))}">✕</button>` : ""}
                </td>
              </tr>`;
            }).join("") : `<tr><td colspan="5" class="hint">${esc(t("v2513Empty", "No TLS targets found. Add a domain or internal host above."))}</td></tr>`}
          </tbody>
        </table>
      </div>
      <div id="v2513-detail" style="margin-top:8px"></div>`, fresh);
    const $ = (id) => box.querySelector(`#v2513-${id}`);
    press($("add"), async () => {
      await postJson(`${URL}/targets/add`, { host: $("host").value, port: Number($("port").value || 443), label: $("lbl").value });
      toast(t("v2513AddedToast", "TLS target added."), "ok");
      reset(box, "v2513-host", "v2513-port", "v2513-lbl");
      await again();
    });
    press($("scan"), async () => {
      toast(t("v2513ScanningToast", "Probing TLS certificates…"));
      await postJson(`${URL}/scan`, {});
      toast(t("v2513ScannedToast", "TLS certificate scan complete."), "ok");
      await again();
    });
    box.querySelectorAll(".v2513-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(rows.find((x) => x.id === b.dataset.id)?.label || ""))) return;
      await postJson(`${URL}/targets/delete`, { id: b.dataset.id });
      await again();
    }));
    box.querySelectorAll(".v2513-insp").forEach((b) => b.addEventListener("click", () => {
      const r = rows.find((x) => x.id === b.dataset.id).result;
      $("detail").innerHTML = `<div style="padding:10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:11.5px;font-family:monospace">
        <div><strong>${esc(t("v83TlsSubject", "Subject"))}:</strong> ${esc(r.subject_cn)} | <strong>${esc(t("v83TlsIssuer", "Issuer"))}:</strong> ${esc(r.issuer_cn)}</div>
        <div><strong>${esc(t("v83TlsValid", "Valid"))}:</strong> ${esc(day(r.not_before))} → ${esc(day(r.not_after))} (${esc(t("v83DaysShort", "{n} d", { n: r.days_left }))})</div>
        <div><strong>${esc(t("v83TlsProtocol", "Protocol"))}:</strong> ${esc(r.protocol)} / ${esc(r.cipher)} | <strong>${esc(t("v83TlsVerified", "Verified"))}:</strong> ${esc(r.verified ? t("v75Yes", "Yes") : t("v83No", "No"))}</div>
        <div><strong>${esc(t("v83TlsSans", "Alternative names (SAN)"))}:</strong> ${esc((r.sans || []).join(", ") || "—")}</div>
        <div><strong>SHA-256:</strong> ${esc(r.sha256)}</div>
      </div>`;
    }));
  }

  ops.addTab("tls", () => t("v2513TabTls", "TLS Cert Radar"), render, "ops_radars");
  window.LanMapHelp.registerTopic("rmm_tls", "v2513TabTls", "TLS Cert Radar", [
    ["v85HelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."],
    ["v85HelpTls2", "The status changes 30, 14 and 7 days before expiry. The radar checks only when you start a scan and sends no alerts. For alerts, add the name to the certificate renewals on the Audit tab."],
  ]);
})();
