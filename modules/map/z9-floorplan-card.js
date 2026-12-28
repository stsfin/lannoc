/* Z9 Control Center — The floor plan card in Settings: upload, placement, visibility and removal, for all floors or for one. */
(() => {
  "use strict";

  const { t } = window.LanMapCore;
  const { planUrl, resize, cleanSvg, upload, sameMap } = window.LanMapImages;
  const FP = window.LanMapFloorplan;
  const byId = (id) => document.getElementById(id);
  const app = () => window.LanMapApp;
  let editing = false;  // one undo step for a whole drag of the slider

  // The floor picked on the card, "" for all floors.
  const pickedKey = () => { const v = byId("set-fp-floor")?.value || ""; return v === "__default__" ? "" : v; };
  const picked = () => { const key = pickedKey(); return { key, plan: FP.planOf(key) }; };

  function showFpMsg(kind, text) {
    const el = byId("set-fp-msg");
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    el.classList.add(text ? kind : "hidden");
    el.textContent = text || "";
  }

  function sync() {
    const { plan } = picked();
    const has = Boolean(planUrl(plan?.url));
    const badge = byId("fp-status-badge");
    if (badge) {
      const look = !has ? ["fpNone", "None", "var(--muted)", "var(--border)", "var(--surface)"]
        : plan.visible !== true ? ["fpHidden", "Hidden", "var(--amber)", "rgba(251, 191, 36, 0.45)", "rgba(251, 191, 36, 0.12)"]
        : ["fpActive", "Active", "var(--green)", "rgba(52, 211, 153, 0.45)", "rgba(52, 211, 153, 0.12)"];
      badge.textContent = t(look[0], look[1]);
      Object.assign(badge.style, { color: look[2], borderColor: look[3], background: look[4] });
    }
    for (const id of ["btn-remove-floorplan", "btn-fp-arrange-fit", "btn-fp-fit-only", "btn-fp-reset"]) if (byId(id)) byId(id).disabled = !has;
    if (byId("btn-fp-arrange-fit")) {
      byId("btn-fp-arrange-fit").title = t("fpArrangeTip", "Tidies up the devices of each room around the place where they are now, and enlarges the plan when a room needs more space. Drag the devices roughly to their rooms first.");
    }
    if (byId("set-fp-visible")) Object.assign(byId("set-fp-visible"), { checked: plan?.visible === true, disabled: !has });
    const values = { "set-fp-opacity": plan?.opacity ?? 0.35, "set-fp-scale": plan?.scale ?? 1, "set-fp-x": plan?.x ?? 0, "set-fp-y": plan?.y ?? 0 };
    for (const [id, value] of Object.entries(values)) {
      const el = byId(id);
      if (!el) continue;
      el.disabled = !has;
      if (document.activeElement !== el || !editing) el.value = String(Number(value) || 0);
    }
  }

  function bindValue(id, key, min, max) {
    const el = byId(id);
    if (!el) return;
    const take = () => {
      const { plan } = picked();
      const raw = parseFloat(el.value);
      if (app().isReadOnly() || !plan?.url || !Number.isFinite(raw)) return;
      const value = Math.max(min, Math.min(max, raw));
      if (value === plan[key]) return;
      if (!editing) window.LanMapUndo.push(t("undoPlan", "Floor plan"));
      editing = true;
      plan[key] = value;
      FP.changed();
    };
    el.addEventListener("input", take);
    el.addEventListener("change", () => { take(); editing = false; sync(); });
  }

  async function addPlan(file, key) {
    const isSvg = file.type === "image/svg+xml" || /\.svg$/i.test(file.name || "");
    if (!isSvg && !/^image\/(png|jpeg|jpg|webp)$/i.test(file.type || "") && !/\.(png|jpe?g|webp)$/i.test(file.name || "")) {
      throw new Error(t("unsupportedFpFmt", "Unsupported floorplan format. Choose PNG, JPG, WebP, or SVG."));
    }
    const checkMap = sameMap();
    let picture;
    if (isSvg) {
      if (file.size > 1.5 * 1024 * 1024) throw new Error(t("svgFpTooLarge", "SVG floorplan must be 1.5 MB or smaller."));
      picture = cleanSvg(await file.text());
    } else {
      if (file.size > 15 * 1024 * 1024) throw new Error(t("rasterFpTooLarge", "Raster floorplan must be 15 MB or smaller."));
      const pngLike = /png|webp/i.test(file.type || "") || /\.(png|webp)$/i.test(file.name || "");
      picture = await resize(file, 2000, pngLike ? "image/png" : "image/jpeg", 0.86);
      if (picture.dataUrl.length > 2_350_000) picture = await resize(file, 2000, "image/jpeg", 0.85);
    }
    const sent = await upload(picture.dataUrl, "floorplan", async () => (isSvg ? picture : resize(file, 1200, "image/jpeg", 0.78)));
    checkMap();

    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const d = app().getData();
    const old = FP.planOf(key) || {};
    const plan = {
      url: sent.url, opacity: old.opacity ?? 0.35, scale: Number(old.scale) || 1, x: Number(old.x) || 0, y: Number(old.y) || 0,
      visible: true, width: sent.width || picture.width, height: sent.height || picture.height,
    };
    if (!d.meta || typeof d.meta !== "object") d.meta = {};
    if (key) d.meta.floorplans = Object.assign({}, d.meta.floorplans, { [key]: plan });
    else d.meta.floorplan = plan;
    FP.changed();
    showFpMsg("ok", sent.offline
      ? t("fpLoadedOffline", "✓ Floorplan loaded locally (offline mode) — click 💾 Save * when connected.")
      : t("fpUploadedOk", "✓ Floorplan uploaded — click 💾 Save * in toolbar to persist to topology.json."));
  }

  function removePlan() {
    const { key, plan } = picked();
    if (app().isReadOnly() || !plan) return;
    // Its file stays: undo and the map's backups point to it.
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    const meta = app().getData().meta;
    if (key) delete meta.floorplans[key];
    else delete meta.floorplan;
    FP.changed();
    showFpMsg("ok", t("fpRemovedOk", "✓ Floorplan overlay removed."));
  }

  const upBtn = byId("btn-upload-floorplan");
  const input = byId("floorplan-upload-input");
  let uploadKey = "";
  upBtn?.addEventListener("click", () => {
    if (app().isReadOnly() || !input) return;
    showFpMsg("", "");
    uploadKey = pickedKey();
    input.value = "";
    input.click();
  });
  input?.addEventListener("change", async () => {
    const file = input.files?.[0];
    if (!file || upBtn?.disabled) return;
    if (upBtn) upBtn.disabled = true;
    try {
      await addPlan(file, uploadKey);
    } catch (err) {
      showFpMsg("err", `${t("fpUploadFailed", "Floorplan upload failed:")} ${err?.message || err}`);
    } finally {
      if (upBtn) upBtn.disabled = false;
      input.value = "";
    }
  });

  byId("btn-remove-floorplan")?.addEventListener("click", removePlan);
  byId("set-fp-floor")?.addEventListener("change", () => { editing = false; showFpMsg("", ""); sync(); });
  byId("set-fp-visible")?.addEventListener("change", (e) => {
    const { plan } = picked();
    if (app().isReadOnly() || !plan) return sync();
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    plan.visible = e.target.checked;
    FP.changed();
  });
  bindValue("set-fp-opacity", "opacity", 0, 1);
  bindValue("set-fp-scale", "scale", 0.05, 10);
  bindValue("set-fp-x", "x", -10000, 10000);
  bindValue("set-fp-y", "y", -10000, 10000);
  byId("btn-fp-arrange-fit")?.addEventListener("click", () => window.LanMapAutoLayout.run("floorplan-rooms", picked()));
  byId("btn-fp-fit-only")?.addEventListener("click", () => FP.fit(picked()));
  byId("btn-fp-reset")?.addEventListener("click", () => {
    const { plan } = picked();
    if (app().isReadOnly() || !plan || window.LanMapAutoLayout.restore()) return;
    window.LanMapUndo.push(t("undoPlan", "Floor plan"));
    Object.assign(plan, { scale: 1, x: 0, y: 0, opacity: 0.35, visible: true });
    FP.changed();
    app().flashBanner(t("resetFpDefaults", "↺ Reset floorplan alignment & scale to defaults"), 4000);
  });
  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") sync(); });
  window.addEventListener("lanmap:langchange", sync);
  sync();

  window.LanMapFloorplanCard = { sync };
})();
