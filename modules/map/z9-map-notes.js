/* Z9 Control Center — Notes and wall-jack labels on the map. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, postJson, serverText, toast } = window.LanMapCore;

  let annotations = [];

  async function loadAnnotations() {
    try {
      const j = await fetchJson("/api/v29/annotations");
      if (j.ok && Array.isArray(j.annotations)) annotations = j.annotations;
      renderAnnotationsOnMap();
    } catch (_) {}
  }

  // Sends one note only, so that notes somebody else added in the meantime stay.
  async function sendNote(change) {
    try {
      const j = await postJson("/api/v29/annotations", change, authHeaders());
      if (Array.isArray(j.annotations)) annotations = j.annotations;
      renderAnnotationsOnMap();
    } catch (err) {
      const text = err.data ? err.message : serverText("noteNotSaved", "The note was not saved: {error}", { error: trMsg(err.message || err) });
      toast(text, "error");
      loadAnnotations();
    }
  }

  const askNote = (key, english, now) => window.LanMapUI.prompt(t(key, english), now, { title: t("v29AddNoteBtn", "Add Map Note / Wall Jack") });

  function renderAnnotationsOnMap() {
    const layer = document.getElementById("nodes-layer");
    if (!layer) return;
    layer.querySelectorAll(".v29-ann-group").forEach((el) => el.remove());
    const ns = "http://www.w3.org/2000/svg";
    for (const ann of annotations) {
      const g = document.createElementNS(ns, "g");
      g.classList.add("v29-ann-group");
      g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
      g.style.cursor = "move";
      const icon = ann.kind === "jack" ? "🔌" : ann.kind === "warning" ? "⚠️" : "📌";
      const label = `${icon} ${ann.text}`;
      const w = Math.max(120, Math.min(280, label.length * 6.8 + 26));
      const h = 28;
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("width", String(w));
      rect.setAttribute("height", String(h));
      rect.setAttribute("rx", "7");
      rect.setAttribute("fill", "rgba(15, 23, 42, 0.92)");
      rect.setAttribute("stroke", ann.color || "#f59e0b");
      rect.setAttribute("stroke-width", "1.5");
      rect.setAttribute("stroke-dasharray", ann.kind === "jack" ? "3 2" : "");
      const txt = document.createElementNS(ns, "text");
      txt.setAttribute("x", "9");
      txt.setAttribute("y", "18");
      txt.setAttribute("fill", "#f8fafc");
      txt.setAttribute("font-size", "11");
      txt.setAttribute("font-weight", "600");
      txt.textContent = label.length > 38 ? label.slice(0, 37) + "…" : label;
      g.appendChild(rect);
      g.appendChild(txt);

      // Drag to reposition, double-click to edit/delete
      g.addEventListener("dblclick", async (e) => {
        e.stopPropagation();
        if (document.body.classList.contains("readonly-mode")) return;
        const next = await askNote("v29AnnEditPrompt", "Edit note text (leave empty to delete):", ann.text);
        if (next === null || next === undefined) return;
        sendNote(next.trim() ? { put: { ...ann, text: next.trim() } } : { remove: ann.id });
      });
      g.addEventListener("mousedown", (e) => {
        if (e.button !== 0 || document.body.classList.contains("readonly-mode")) return;
        e.stopPropagation();
        const sx = e.clientX, sy = e.clientY, ox = ann.x, oy = ann.y;
        const sc = window.LanMapApp?.getView?.()?.scale || 1;
        let moved = false;
        const onMove = (ev) => {
          const dx = (ev.clientX - sx) / sc;
          const dy = (ev.clientY - sy) / sc;
          if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
          ann.x = Math.round((ox + dx) / 10) * 10;
          ann.y = Math.round((oy + dy) / 10) * 10;
          g.setAttribute("transform", `translate(${ann.x}, ${ann.y})`);
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          if (moved) sendNote({ put: ann });
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
      layer.appendChild(g);
    }
  }

  function mountAddButton() {
    const addSwBtn = document.getElementById("btn-add-switch");
    if (addSwBtn) {
      let b = document.getElementById("btn-v29-add-note");
      if (!b) {
        b = document.createElement("button");
        b.type = "button";
        b.id = "btn-v29-add-note";
        b.className = "btn admin-only";
        b.addEventListener("click", async () => {
          const text = await askNote("v29AnnNewPrompt", "Note or Wall-Jack label (e.g. Patch #14 → Living Room):", "");
          if (!text || !text.trim()) return;
          const kind = text.toLowerCase().includes("patch") || text.includes("→") ? "jack" : "note";
          const at = 120 + (annotations.length % 10) * 40;  // not on top of the one before it
          sendNote({ put: { id: `ann-${Date.now()}`, x: 180, y: at, text: text.trim(), kind, color: kind === "jack" ? "#38bdf8" : "#f59e0b" } });
        });
        addSwBtn.parentElement?.appendChild(b);
      }
      b.innerHTML = `${window.LanMapIcons?.svg?.("pin", 13) || ""} ${esc(t("v29AddNoteBtn", "Add Map Note / Wall Jack"))}`;
    }
  }

  window.LanMapNotes = { render: renderAnnotationsOnMap };

  function boot() {
    mountAddButton();
    loadAnnotations();
    window.addEventListener("lanmap:signed-in", loadAnnotations);
    window.addEventListener("lanmap:langchange", mountAddButton);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
