/* Z9 Control Center — emergency sign-in: the window for the one-time code that --break-glass makes on the server.
 * It opens from the two sign-in windows, whose button shows only while a code is waiting, and by itself at the address /#break-glass.
 */
(() => {
  "use strict";
  const t = (key, fb) => window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb;
  const el = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

  function open() {
    if (document.getElementById("break-glass-dialog")) return;
    const code = el("input", { type: "password", autocomplete: "one-time-code", spellcheck: false, required: true });
    code.setAttribute("aria-label", t("bgCode", "Emergency code"));
    const msg = el("div", { className: "hint" });
    msg.style.minHeight = "16px";
    msg.setAttribute("role", "alert");
    const go = el("button", { type: "submit", className: "btn primary", textContent: t("v34SignInBtn", "Sign In") });
    const cancel = el("button", { type: "button", className: "btn", textContent: t("cancel", "Cancel") });
    const buttons = el("div", {}, cancel, go);
    buttons.style.cssText = "display:flex;justify-content:flex-end;gap:8px";
    const form = el("form", {}, el("h3", { textContent: t("bgCode", "Emergency code") }),
      el("p", { className: "hint", textContent: t("bgHint", "Enter the code that Z9 gives when it is started on the server with --break-glass. It works once.") }), code, msg, buttons);
    form.style.cssText = "display:flex;flex-direction:column;gap:10px";
    form.querySelector("h3").style.margin = form.querySelector("p").style.margin = "0";
    // A dialog of the browser: it lies above the full-screen sign-in too.
    const box = el("dialog", { id: "break-glass-dialog" }, form);
    box.style.cssText = "margin:auto;max-width:400px;width:calc(100% - 32px);padding:20px;border-radius:14px;border:1px solid var(--border);background:var(--panel,#111827);color:var(--text)";
    document.body.append(box);
    box.addEventListener("close", () => box.remove());
    cancel.addEventListener("click", () => box.close());
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      go.disabled = true;
      msg.textContent = "";
      try {
        const r = await fetch("/api/auth/break-glass", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: code.value.trim() }) });
        const res = await r.json().catch(() => ({}));
        if (!r.ok || !res.token) throw window.LanMapCore.errorFrom(res, r.status);
        try {
          localStorage.setItem("lanmap_admin_token_v1", res.token);
          sessionStorage.setItem("lanmap_auth_token_v1", res.token);
          sessionStorage.setItem("lanmap_unlocked_admin_v1", "1");
        } catch (_) {}
        window.location.replace(window.location.pathname + window.location.search);
      } catch (e) {
        msg.textContent = e.message || String(e);
        go.disabled = false;
        code.select();
      }
    });
    box.showModal();
    code.focus();
  }

  // Shows the button while the server has a code that nobody has used, also when it is made while the window is open.
  function follow(btn) {
    btn.style.display = "none";
    const look = async () => {
      if (!btn.isConnected) { clearInterval(timer); return; }
      if (document.hidden || !btn.parentElement.getClientRects().length) return;  // its window is closed
      try { btn.style.display = (await (await fetch("/api/auth/status")).json()).emergencyCode ? "" : "none"; } catch (_) {}
    };
    const timer = setInterval(look, 3000);
    look();
  }

  window.LanNocBreakGlass = { open, follow };

  function boot() {
    const btn = document.getElementById("btn-pin-emergency");
    if (btn) follow(btn);
    btn?.addEventListener("click", () => { document.getElementById("btn-pin-cancel")?.click(); open(); });
    if (window.location.hash === "#break-glass") {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      open();
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
