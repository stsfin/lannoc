/* Z9 Control Center — @username in a note of a ticket: suggestions while typing, the names in the conversation, and who was told. */
(() => {
  "use strict";

  const { t, esc, toast } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const plain = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  // The text of a note as HTML, with the people it names marked. The same rule as named_in() in z9_ticket_people.py.
  function marked(text, people) {
    const names = people.filter((p) => p.active).map((p) => p.username).sort((a, b) => b.length - a.length);
    if (!names.length || !text.includes("@")) return esc(text);
    const find = new RegExp(`(?<![\\p{L}\\p{N}_@])@(?:${names.map(plain).join("|")})(?![\\p{L}\\p{N}_]|[.\\-@][\\p{L}\\p{N}_])`, "giu");
    let html = "", at = 0;
    for (const m of text.matchAll(find)) {
      html += `${esc(text.slice(at, m.index))}<b style="color:var(--accent)">${esc(m[0])}</b>`;
      at = m.index + m[0].length;
    }
    return html + esc(text.slice(at));
  }

  // While a word with @ is typed, the people it can mean are below the field.
  function bind(box, text, d) {
    const list = document.createElement("div");
    list.id = "tkt-names";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    list.style.cssText = "display:flex;gap:4px;flex-wrap:wrap";
    text.after(list);
    text.setAttribute("aria-controls", "tkt-names");
    let found = [], now = 0;
    const word = () => /(?:^|[\s(])@([^\s@]*)$/.exec(text.value.slice(0, text.selectionStart));
    const close = () => { found = []; draw(); };
    function draw() {
      list.hidden = !found.length;
      list.style.display = found.length ? "flex" : "none";
      list.innerHTML = found.map((p, i) => `<button type="button" role="option" id="tkt-name-${i}" aria-selected="${i === now}" class="btn xs ${i === now ? "primary" : ""}" data-name="${esc(p.username)}" data-i18n-skip>${window.Z9People.face(p, 16)} ${esc(p.displayName || p.username)}</button>`).join("");
      if (found.length) text.setAttribute("aria-activedescendant", `tkt-name-${now}`); else text.removeAttribute("aria-activedescendant");
      list.querySelectorAll("[data-name]").forEach((b) => {
        b.addEventListener("mousedown", (e) => e.preventDefault()); // the field keeps the cursor
        b.addEventListener("click", () => take(b.dataset.name));
      });
    }
    function take(name) {
      const typed = word();
      if (!typed) return;
      text.setRangeText(`${name} `, text.selectionStart - typed[1].length, text.selectionStart, "end");
      text.focus();
      close();
      text.dispatchEvent(new Event("input", { bubbles: true }));
    }
    const look = () => {
      const part = word()?.[1].toLowerCase();
      found = part === undefined ? [] : d.people.filter((p) => p.active && p.username !== "Admin PIN" && [p.username, p.displayName].some((n) => String(n || "").toLowerCase().includes(part))).slice(0, 8);
      if (found.length === 1 && found[0].username.toLowerCase() === part) found = []; // it is written out
      now = 0;
      draw();
    };
    text.addEventListener("input", look);
    text.addEventListener("click", look);
    text.addEventListener("blur", close);
    text.addEventListener("keydown", (e) => {
      if (!found.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") now = (now + (e.key === "ArrowDown" ? 1 : found.length - 1)) % found.length;
      else if (e.key === "Enter" || e.key === "Tab") take(found[now].username);
      else if (e.key === "Escape") { e.stopPropagation(); close(); } else return;
      e.preventDefault();
      draw();
    });
  }

  // After a note: who was told, and who may not see this ticket.
  function report({ told = [], blocked = [] } = {}) {
    if (told.length) toast(t("tktNamedTold", "Told: {names}", { names: told.join(", ") }), "ok");
    if (blocked.length) toast(t("tktNamedBlocked", "Not told, because they may not see this ticket: {names}", { names: blocked.join(", ") }), "err");
  }

  Desk.people = { marked, bind, report };
})();
