/* Z9 Control Center — endpoint page, Security tab: who is an administrator on the endpoint, new ones since the
 * accepted list, and actions on a local account.
 */
(function () {
  "use strict";
  const { esc, t, tf, toast, when, can, api, run, statusLine } = window.Z9EpTools;

  function askPassword(user) {
    return new Promise((resolve) => {
      let answer = "";
      const form = document.createElement("form");
      form.style.cssText = "display:flex;flex-direction:column;gap:10px";
      form.innerHTML = `
        <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("adminAcctPromptPw", "Enter new password (min 8 chars):"))}</span>
          <input type="password" name="pw" autocomplete="new-password" minlength="8" maxlength="128" required /></label>
        <div style="display:flex;justify-content:flex-end"><button type="submit" class="btn xs primary">${esc(t("adminAcctResetPw", "Reset Password"))}</button></div>`;
      const id = window.Z9UI.openModal({
        title: `${t("adminAcctResetPw", "Reset Password")} — ${user}`, icon: "key", maxWidth: "420px", content: form, onClose: () => resolve(answer),
      });
      form.addEventListener("submit", (ev) => { ev.preventDefault(); answer = form.elements.pw.value; window.Z9UI.closeModal(id); });
      form.elements.pw.focus();
    });
  }

  async function mount(box, agent) {
    if (!box || !agent) return;
    let st;
    try { st = await api(`ops/admin-drift?agent_id=${encodeURIComponent(agent.agent_id)}`); } catch (e) { box.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
    const added = st.added || [];
    const cur = st.current || [];
    const exec = !!agent.capabilities?.remote_exec && can("rmm_scripting");
    const off = exec ? "" : "disabled";
    const state = !st.scanned ? ["warn", t("tlsRadarNotScanned", "Not scanned yet")]
      : added.length ? ["err", t("adminAcctDriftDetected", "Privileged Drift Detected")] : ["ok", t("adminAcctBaselineOk", "Baseline Clean")];
    const act = (a, label) => `<button type="button" class="btn xs" data-acc="${a}" ${off}>${esc(label)}</button>`;
    box.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;align-items:center;flex-wrap:wrap;gap:6px">
          <span>${esc(t("adminAcctTitle", "Local Admin / sudo Drift & Account Security Radar"))}</span>
          <span class="v24-pill ${state[0]}" style="font-size:10.5px">${esc(state[1])}</span>
          <span style="margin-inline-start:auto;display:flex;gap:6px;align-items:center">
            ${st.scanned_at ? `<span class="hint" style="margin:0;font-size:11px">${esc(t("commonAppsScanned", "Last scan"))}: ${esc(when(st.scanned_at))}</span>` : ""}
            <button type="button" class="btn xs" id="v2512-scan" ${off}>${esc(t("epSoftScan", "Scan now"))}</button>
          </span>
        </div>
        ${added.length ? `<div style="padding:8px 10px;border-radius:8px;border:1px solid var(--danger,#ef4444);background:rgba(239,68,68,.09);font-size:12px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
          <span><strong>${esc(t("adminAcctNewAdmins", "New privileged account(s) added"))}:</strong> <code>${esc(added.join(", "))}</code></span>
          ${can("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v2512-accept">${esc(t("adminAcctAcceptBase", "Accept as Baseline"))}</button>` : ""}
        </div>` : ""}
        <div style="font-size:12px;margin-bottom:8px"><strong>${esc(t("adminAcctCurrentAdmins", "Current Local Admins / sudoers"))}:</strong> ${cur.length ? cur.map((u) => `<code>${esc(u)}</code>`).join(", ") : `<span class="hint">—</span>`}</div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12px">
          <input id="v2512-user" type="text" maxlength="104" placeholder="${esc(t("adminAcctUserPh", "Username"))}" aria-label="${esc(t("adminAcctUserPh", "Username"))}" style="width:160px" ${off} />
          ${act("unlock", t("adminAcctUnlock", "Unlock"))}${act("enable", t("commonPlugEnable", "Enable"))}${act("disable", t("adminAcctDisable", "Disable"))}${act("reset_password", t("adminAcctResetPw", "Reset Password"))}
        </div>
        ${statusLine("v2512-line")}
      </div>`;
    const line = box.querySelector(".v2512-line");
    const again = () => { if (box.isConnected) mount(box, agent); };
    box.querySelector("#v2512-scan").addEventListener("click", async (ev) => {
      if (await run(agent.agent_id, "ops/inventory", {}, { line, buttons: [ev.currentTarget] })) again();
    });
    box.querySelector("#v2512-accept")?.addEventListener("click", async () => {
      try {
        await api("ops/account-action", { agent_id: agent.agent_id, action: "accept_baseline", seen: cur });
        toast(t("adminAcctBaseAccepted", "Admin baseline updated."));
        again();
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelectorAll("[data-acc]").forEach((b) => b.addEventListener("click", async () => {
      const username = box.querySelector("#v2512-user").value.trim();
      if (!username) { toast(t("adminAcctNeedUser", "Enter a username first."), "err"); return; }
      const body = { action: b.dataset.acc, username };
      if (b.dataset.acc === "reset_password") {
        body.new_password = await askPassword(username);
        if (!body.new_password) return;
      }
      await run(agent.agent_id, "ops/account-action", body, {
        line, stepUp: `${b.textContent}: ${username}`, buttons: [...box.querySelectorAll("[data-acc]")],
        done: tf("adminAcctAccDone", "{user}: the account was changed on the endpoint.", { user: username }),
      });
    }));
  }

  window.Z9AdminAccounts = { mount };
})();
