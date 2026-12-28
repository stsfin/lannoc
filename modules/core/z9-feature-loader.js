/* Z9 Control Center — Loads the scripts of a feature when it is opened, not at the start.
 *
 * Which scripts wait is written in network-map.html, in the order they run:
 *   <script src="modules/security/z9-dns-control.js" type="text/plain" data-feature="dns"></script>
 * The browser leaves such a tag alone. A script that several features share names them all: data-feature="files terminal". A script that is loaded late must not wait for DOMContentLoaded: it has passed.
 * Styles of its own wait in the head, where their place among the others is:
 *   <link rel="stylesheet" href="modules/map/z9-flyby.css" disabled data-feature="flyby" /> */
(() => {
  "use strict";

  const { t, esc, fetchJson, authHeaders, newSettingsCard, toast } = window.LanMapCore;

  // Cards of the Settings page that wait. Until its scripts are there, a card has a title and a text of its own, so that the
  // search, the sections and their counts know it. It loads when it is shown for the first time.
  // off: the module switch. Switched off, it is never loaded.
  const CARDS = [
    {
      feature: "dns", id: "dns-control-card", cat: "security", off: "dns_zones",
      title: () => t("v87DnsTitle", "Domain & DNS Zones (DNSControl) + ACME DNS-01"),
      text: () => t("v87DnsSub", "Manage DNS records across 40+ providers via upstream DNSControl and reuse the same credentials for zero-port-80 Let's Encrypt ACME DNS-01 certificates."),
      words: "dns zone zones module domain domains records acme dnscontrol lego certificate letsencrypt dns-01",
    },
  ];

  const scriptsOf = (feature) => [...document.querySelectorAll(`script[type="text/plain"][data-feature~="${feature}"]`)].map((el) => el.getAttribute("src"));
  const stylesOf = (feature) => [...document.querySelectorAll(`link[disabled][data-feature~="${feature}"]`)];
  const notLoaded = () => new Error(t("featLoadFailed", "This part of the page could not be loaded. Check the connection to the server and try again."));

  // The server sends the fingerprint of the file with it. Another one than this page asked for: the server has been updated.
  async function fetchFile(src) {
    let r;
    try {
      r = await fetch(src);
      await r.arrayBuffer(); // the browser keeps it, and the script tag takes it from there
    } catch (_) { throw notLoaded(); }
    if (!r.ok) throw notLoaded();
    const asked = (/\?v=([0-9a-f]+)$/.exec(src) || [])[1];
    const got = (/"([0-9a-f]+)/.exec(r.headers.get("ETag") || "") || [])[1];
    if (asked && got && asked !== got) {
      const err = new Error(t("featOldPage", "Z9 Control Center has been updated since this page was opened. Reload the page to continue."));
      err.oldPage = true;
      throw err;
    }
  }

  // Features share scripts: each runs once, also when two features ask for it at the same time.
  const runs = new Map();
  function runScript(src) {
    if (!runs.has(src)) {
      runs.set(src, new Promise((done, fail) => {
        const el = document.createElement("script");
        el.src = src;
        el.onload = done;
        el.onerror = () => { el.remove(); runs.delete(src); fail(notLoaded()); };
        document.head.appendChild(el);
      }));
    }
    return runs.get(src);
  }

  // Puts the styles in the place of the tag that waits. After a failure the tag is still there for the next try.
  const applied = new Map();
  function applyStyle(tag) {
    if (!applied.has(tag)) {
      applied.set(tag, new Promise((done, fail) => {
        const el = tag.cloneNode();
        el.removeAttribute("data-feature");
        el.disabled = false;
        el.removeAttribute("disabled");
        el.onload = done;
        el.onerror = () => { el.remove(); applied.delete(tag); fail(notLoaded()); };
        tag.after(el);
      }));
    }
    return applied.get(tag);
  }

  async function loadAll(feature) {
    const scripts = scriptsOf(feature), styles = stylesOf(feature);
    if (!scripts.length) throw new Error(`No scripts for "${feature}" in the page`);
    await Promise.all([...scripts.filter((src) => !runs.has(src)), ...styles.filter((tag) => !applied.has(tag)).map((tag) => tag.getAttribute("href"))].map(fetchFile));
    await Promise.all(styles.map(applyStyle)); // before the scripts: they may measure what they draw
    for (const src of scripts) await runScript(src);
  }

  // Loads a feature once, however often it is asked for. After a failure the next call tries again.
  const loads = new Map(), ready = new Set();
  function load(feature) {
    if (!loads.has(feature)) {
      const run = loadAll(feature);
      loads.set(feature, run);
      run.then(() => ready.add(feature), () => loads.delete(feature));
    }
    return loads.get(feature);
  }

  // For a button that opens a window: loads its feature and then runs show(). When that fails, a message says why.
  async function open(feature, show) {
    try {
      await load(feature);
      await show();
    } catch (e) { toast(e.message, "err"); }
  }

  // For a button of the page whose script waits: the first click loads it and is then passed on to it.
  function onFirstClick(button, feature) {
    button?.addEventListener("click", async (e) => {
      if (ready.has(feature)) return;
      e.stopImmediatePropagation();
      button.disabled = true;
      await open(feature, () => { button.disabled = false; button.click(); });
      button.disabled = false;
    }, true);
  }

  // What a place says until its feature is there. fault: why it could not be loaded, with a button that tries again.
  function drawWaiting(box, above, fault, again) {
    box.innerHTML = above + (fault
      ? `<div role="alert" style="color:var(--amber);font-size:12px;margin-bottom:8px">⚠️ ${esc(fault.message)}</div>
        <button type="button" class="btn xs primary" style="align-self:flex-start" data-feature-again>${esc(fault.oldPage ? t("featReload", "Reload page") : t("featTryAgain", "Try again"))}</button>`
      : `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`);
    box.querySelector("[data-feature-again]")?.addEventListener("click", () => (fault.oldPage ? window.location.reload() : again()));
  }

  // Loads the feature that is drawn in box: a tab or a window. True when it is there; else the box says why, and again() is its button.
  async function loadInto(box, feature, again) {
    if (ready.has(feature)) return true;
    drawWaiting(box, "", null);
    try {
      await load(feature);
      window.dispatchEvent(new CustomEvent("lanmap:page-loaded", { detail: feature }));
      return true;
    } catch (e) {
      drawWaiting(box, "", e, again);
      return false;
    }
  }

  // Loads the rest of a page (Stats, Rack, …) that has content of its own already. Until then a line above it says so, or why it
  // could not be loaded, with a button that tries again. The page may be opened again while it still loads, also with another part
  // of it (a section of Settings): then the line is about that one. features: one, or a list.
  async function loadPage(features, viewId) {
    const view = document.getElementById(viewId);
    const wanted = [features].flat().filter((name) => !ready.has(name));
    const feature = wanted.join(" ");
    const before = view?.querySelector(":scope > [data-page-waits]");
    if (!view || (before && !before.dataset.failed && before.dataset.pageWaits === feature)) return;
    before?.remove();
    if (!wanted.length) return;
    const line = document.createElement("div");
    line.dataset.pageWaits = feature;
    line.style.cssText = "max-width:1180px;margin:0 auto 12px";
    drawWaiting(line, "", null);
    view.prepend(line);
    try {
      await Promise.all(wanted.map(load));
      line.remove();
      window.dispatchEvent(new CustomEvent("lanmap:page-loaded", { detail: feature }));
    } catch (e) {
      line.dataset.failed = "1";
      drawWaiting(line, "", e, () => loadPage(features, viewId));
    }
  }

  async function isOff(name) {
    const mods = window.Z9_ENABLED_MODULES || (await fetchJson("/api/v56/modules", { headers: authHeaders() }).catch(() => ({}))).modules;
    return mods?.[name] === false;
  }

  function mountCard(spec) {
    const card = newSettingsCard(spec.id, spec.cat);
    if (!card) return;
    card.dataset.searchWords = spec.words;
    let loaded = false, busy = false, shown = false, fault = null;

    const draw = () => {
      if (loaded) return;
      drawWaiting(card, `
        <div class="settings-card-head"><h3 style="margin:0">${esc(spec.title())}</h3></div>
        <p class="hint" style="margin:4px 0 8px;font-size:12px">${esc(spec.text())}</p>`, fault, open);
    };

    async function open() {
      if (loaded || busy) return;
      busy = true;
      try {
        if (await isOff(spec.off)) return;
        fault = null;
        draw();
        await load(spec.feature);
        loaded = true;
        seen.disconnect();
      } catch (e) {
        fault = e;
        draw();
      } finally { busy = false; }
    }

    // A card gets a size when its section is opened, the search finds it, or its module is switched on.
    const seen = new ResizeObserver(() => {
      const now = card.offsetHeight > 0;
      if (now && !shown) open();
      shown = now;
    });
    draw();
    seen.observe(card);
    window.addEventListener("lanmap:langchange", draw);
  }

  window.LanMapFeatures = { load, loadInto, loadPage, open, onFirstClick };

  const boot = () => setTimeout(() => CARDS.forEach(mountCard), 350);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
