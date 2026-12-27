/* Z9 Control Center — The RMM page is drawn again whenever new data comes in. This keeps what somebody is doing there: what is typed and not
 * saved, what is folded open, the text cursor and how far the page is scrolled. */
(() => {
  "use strict";

  // Parts with buttons and lists of their own: they stay the same element.
  const SAME = ["#v2511-log-tailer", "#v274-reg-editor"];
  // Filled a moment after the page: they show their last content until then.
  const LATER = ["#v68-cmd-hist", "#v74-upc-body", "#v2512-admin-radar", "#v282-sec-ops", "#v76-pol-folder"];
  // Fields that show, hide or filter other parts of the page. The others must not be told: some send their change to the server.
  const LEADS = ["v56-sch-type", "v56-onb-type", "v56-lg-src", "v55-rmm-os", "v55-rmm-tok-mode", "v79-svc-filter", "v79-svc-only-watched", "v56-rmm-upd-filter"];

  const given = new WeakMap(); // field -> what the page put into it
  const isBox = (el) => el.type === "checkbox" || el.type === "radio";
  const valueOf = (el) => (isBox(el) ? el.checked : el.value);
  const fieldsOf = (view) => [...view.querySelectorAll("input:not([type=file]), select, textarea")].filter((el) => !SAME.some((s) => el.closest(s)));
  const fieldKey = (el) => el.id || [el.className, el.name, isBox(el) ? el.value : ""].join("|");
  const foldsOf = (view) => [...view.querySelectorAll("details")].filter((el) => !SAME.some((s) => el.closest(s)));
  const foldKey = (el) => el.id || el.dataset.cmd || el.querySelector("summary")?.textContent.trim() || "";

  const settled = (el) => given.set(el, valueOf(el));
  const edited = (el) => given.has(el) && given.get(el) !== valueOf(el);

  // Call it before the page is drawn again; then parts() right after, and fields() when all is in place.
  function remember(view) {
    const same = SAME.map((s) => [s, view.querySelector(s)]).filter(([, el]) => el?.firstElementChild);
    const later = LATER.map((s) => [s, view.querySelector(s)?.innerHTML]).filter(([, html]) => html);
    const typed = new Map(fieldsOf(view).filter(edited).map((el) => [fieldKey(el), valueOf(el)]));
    const open = new Set(foldsOf(view).filter((el) => el.open).map(foldKey));
    const top = view.scrollTop;
    const at = view.contains(document.activeElement) ? document.activeElement : null;
    const cursor = at && { el: at, key: at.matches("input, select, textarea") ? fieldKey(at) : at.id, from: at.selectionStart, to: at.selectionEnd, dir: at.selectionDirection };
    return {
      parts() {
        same.forEach(([s, el]) => view.querySelector(s)?.replaceWith(el));
        later.forEach(([s, html]) => { const el = view.querySelector(s); if (el) el.innerHTML = html; });
      },
      fields() {
        for (const el of fieldsOf(view)) {
          const key = fieldKey(el);
          if (!typed.has(key) || valueOf(el) === typed.get(key)) continue;
          if (isBox(el)) el.checked = typed.get(key);
          else el.value = typed.get(key);
          if (LEADS.includes(el.id)) el.dispatchEvent(new Event(el.type === "search" ? "input" : "change"));
        }
        foldsOf(view).forEach((el) => { if (open.has(foldKey(el))) el.open = true; });
        view.scrollTop = top;
        if (!cursor) return;
        const el = cursor.el.isConnected ? cursor.el : fieldsOf(view).find((x) => fieldKey(x) === cursor.key) || (cursor.key && document.getElementById(cursor.key));
        if (!el) return;
        el.focus({ preventScroll: true });
        try { if (cursor.from != null) el.setSelectionRange(cursor.from, cursor.to, cursor.dir); } catch (_) {}
      },
    };
  }

  const settle = (view) => fieldsOf(view).forEach(settled);

  window.LanMapRmmRedraw = { remember, settle, settled, edited };
})();
