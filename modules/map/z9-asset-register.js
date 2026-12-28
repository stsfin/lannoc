/* Z9 Control Center — The settings card with serial number, price and warranty of each device. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility, say } = window.LanMapCore;

  let _assetsData = null;
  let _assetTyped = false;  // typed and not saved yet: a fresh list leaves the fields alone

  function mountAssetsCard(again) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-assets-card");
    if (card && !again) return;
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-assets-card";
      card.dataset.v26Cat = "rmm";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📋 ${esc(t("v40AssetsTitle", "MSP Hardware Asset Register"))}</h2>
          <span class="badge" id="v40-as-total"></span>
        </div>
        <div style="display:flex;gap:6px">
          <a href="/api/v40/assets.csv" class="btn xs" style="text-decoration:none">⬇ CSV</a>
          <button type="button" class="btn xs primary" id="v40-as-save" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v40AssetsHint", "Track serial numbers, purchase dates, warranty end dates, and replacement cost per device with 1-click CSV export."))}</p>
      <div class="v24-row">
        <select id="v40-as-node" style="flex:1.2;min-width:160px"></select>
        <input id="v40-as-ser" type="text" placeholder="${esc(t("v40AssetsSerPh", "Serial Number"))}" style="flex:1;min-width:130px" />
        <input id="v40-as-cost" type="number" min="0" step="1" placeholder="${esc(_assetsData?.currency || window.LanMapCurrency?.code || "EUR")}" style="width:88px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-as-pdate" type="date" title="${esc(t("v40AssetsBought", "Purchase date"))}" style="flex:1" />
        <input id="v40-as-wdate" type="date" title="${esc(t("v40AssetsWarranty", "Warranty ends"))}" style="flex:1" />
      </div>
      <div class="hint" id="v40-as-msg" style="margin-top:6px"></div>
    `;
    card.addEventListener("input", (e) => { _assetTyped = e.target.id !== "v40-as-node"; });
    card.querySelector("#v40-as-node")?.addEventListener("change", fillAsset);
    card.querySelector("#v40-as-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v40-as-msg");
      try {
        await fetchJson("/api/v40/assets/save", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            nodeId: card.querySelector("#v40-as-node")?.value,
            serial: card.querySelector("#v40-as-ser")?.value?.trim() || "",
            cost: Number(card.querySelector("#v40-as-cost")?.value || 0),
            purchaseDate: card.querySelector("#v40-as-pdate")?.value || "",
            warrantyEnd: card.querySelector("#v40-as-wdate")?.value || "",
          }),
        });
        _assetTyped = false;
        _assetsData = await fetchJson("/api/v40/assets");
        renderAssets();
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    _assetTyped = false;
    renderAssets();
  }

  function fillAsset() {
    const a = (_assetsData?.assets || []).find((x) => x.id === document.getElementById("v40-as-node")?.value);
    if (!a) return;
    document.getElementById("v40-as-ser").value = a.serial || "";
    document.getElementById("v40-as-cost").value = a.cost || "";
    document.getElementById("v40-as-pdate").value = a.purchaseDate || "";
    document.getElementById("v40-as-wdate").value = a.warrantyEnd || "";
  }

  function renderAssets() {
    const sel = document.getElementById("v40-as-node");
    if (!sel || !_assetsData) return;
    const total = _assetsData.totalCost || 0;
    const sym = _assetsData.currencySymbol || window.LanMapCurrency?.symbol || "€";
    const curCode = _assetsData.currency || window.LanMapCurrency?.code || "EUR";
    const costInp = document.getElementById("v40-as-cost");
    if (costInp) costInp.placeholder = curCode;
    const badge = document.getElementById("v40-as-total");
    badge.className = `badge ${total > 0 ? "ok" : ""}`;
    badge.textContent = `${sym}${total.toFixed(0)}`;
    const cur = sel.value;
    const list = _assetsData.assets || [];
    sel.innerHTML = list.map((a) => `<option value="${esc(a.id)}">${esc(a.label)}${a.serial ? ` (${esc(a.serial)})` : ""}</option>`).join("");
    if (list.some((a) => a.id === cur)) sel.value = cur;
    document.getElementById("v40-as-save").disabled = !list.length;
    say("v40-as-msg", "");
    if (!_assetTyped) fillAsset();
  }

  function loadAssets() {
    mountAssetsCard();
    fetchJson("/api/v40/assets").then((a) => { _assetsData = a; renderAssets(); }).catch((e) => say("v40-as-msg", "❌ " + e.message));
  }

  function boot() {
    loadAssets();
    document.getElementById("tab-settings")?.addEventListener("click", loadAssets);
    window.addEventListener("lanmap:signed-in", loadAssets);
    window.addEventListener("lanmap:langchange", () => mountAssetsCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
