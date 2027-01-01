/* Z9 Control Center — Files in tickets: below each message those that came with it, to download, and below the field those that go out with the
 * next answer or note. What was chosen stays with its ticket until it is sent, like the text. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, press, authHeaders, errorFrom, saveFile } = window.Z9Core;
  const Desk = window.Z9TicketDesk;
  const MOST = 20, MAX = 15 * 1024 * 1024; // as in z9_ticket_files.py
  const chosen = new Map(); // ticket id or "new" -> the files that are not sent yet

  const size = (n) => { const [x, unit] = n < 1024 * 1024 ? [Math.ceil(n / 1024), "KB"] : [n / 1024 / 1024, "MB"]; return `${x.toLocaleString(window.Z9I18n.getLang(), { maximumFractionDigits: 1, minimumFractionDigits: 0 })} ${unit}`; };

  // Below a message: its files.
  const list = (files) => (files?.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">${files.map((f) => `<button type="button" class="btn xs" data-get-file="${esc(f.id)}" data-name="${esc(f.name)}" title="${esc(t("tktFileGet", "Download {name}", { name: f.name }))}" style="max-width:100%;gap:5px">
      ${ico("download", 12)} <span data-i18n-skip style="overflow:hidden;text-overflow:ellipsis">${esc(f.name)}</span> <span class="hint" style="margin:0">${esc(size(f.size))}</span></button>`).join("")}</div>` : "");

  const button = () => `<button type="button" class="btn xs" data-attach>${ico("paperclip", 13)} ${esc(t("tktFileAdd", "Attach files"))}</button><input type="file" multiple data-attach-file hidden />`;
  const place = () => "<div data-attached hidden></div>";

  function draw(box, key) {
    const el = box.querySelector("[data-attached]"), files = chosen.get(key) || [];
    el.hidden = !files.length;
    el.style.cssText = files.length ? "display:flex;gap:6px;flex-wrap:wrap" : "";
    el.innerHTML = files.map((f, i) => `<span class="badge" style="display:inline-flex;gap:5px;align-items:center;max-width:100%">${ico("paperclip", 12)}<span data-i18n-skip style="overflow:hidden;text-overflow:ellipsis">${esc(f.name)}</span> ${esc(size(f.size))}
      <button type="button" class="btn xs" data-off="${i}" title="${esc(t("tktFileOff", "Remove {name}", { name: f.name }))}" aria-label="${esc(t("tktFileOff", "Remove {name}", { name: f.name }))}" style="padding:0 3px;border:0">${ico("close", 11, true)}</button></span>`).join("");
    el.querySelectorAll("[data-off]").forEach((b) => b.addEventListener("click", () => {
      files.splice(Number(b.dataset.off), 1);
      if (!files.length) chosen.delete(key);
      draw(box, key);
      el.dispatchEvent(new Event("z9:attached"));
    }));
  }

  function add(box, key, some) {
    const files = [...(chosen.get(key) || []), ...some];
    if (files.length > MOST || files.reduce((n, f) => n + f.size, 0) > MAX) {
      toast(t("tktErrFiles", "One message can have {n} files with {mb} MB in all.", { n: MOST, mb: MAX / 1024 / 1024 }), "err");
      return;
    }
    if (files.length) chosen.set(key, files);
    draw(box, key);
    box.querySelector("[data-attached]").dispatchEvent(new Event("z9:attached"));
  }

  // key: the ticket, or "new". changed: called when files were added or taken away.
  function bindField(box, key, changed) {
    const input = box.querySelector("[data-attach-file]");
    box.querySelector("[data-attach]").addEventListener("click", () => input.click());
    input.addEventListener("change", () => { add(box, key, input.files); input.value = ""; });
    box.querySelector("[data-editor]").addEventListener("z9:files", (e) => add(box, key, e.detail));
    box.querySelector("[data-attached]").addEventListener("z9:attached", changed);
    draw(box, key);
  }

  function bindList(box, id) {
    box.querySelectorAll("[data-get-file]").forEach((b) => press(b, async () => {
      const r = await fetch(`/api/v57/tickets/file?id=${encodeURIComponent(id)}&file=${b.dataset.getFile}`, { headers: authHeaders() });
      if (!r.ok) { toast(trMsg(errorFrom(await r.json().catch(() => ({})), r.status).message), "err"); return; }
      saveFile(b.dataset.name, await r.blob());
    }));
  }

  // What is chosen, as the server takes it.
  const ready = (key) => Promise.all((chosen.get(key) || []).map((f) => new Promise((done, fail) => {
    const reader = new FileReader();
    reader.onload = () => done({ name: f.name, data: reader.result.slice(reader.result.indexOf(",") + 1) });
    reader.onerror = () => fail(new Error(t("tktErrFileGone", "The file {name} is no longer there.", { name: f.name })));
    reader.readAsDataURL(f);
  })));

  const move = (from, to) => { if (chosen.has(from)) { chosen.set(to, chosen.get(from)); chosen.delete(from); } };

  Desk.files = { list, button, place, bindField, bindList, ready, move, any: (key) => chosen.has(key), forget: (key) => chosen.delete(key) };
})();
