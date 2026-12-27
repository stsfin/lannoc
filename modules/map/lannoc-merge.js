/* LAN Map — Smart Similar-Name Device Merge Detection & Reversible Unmerge
 * Exposes window.LanMapMerge and integrates with window.LanMapApp.
 */
(() => {
  "use strict";

  const GENERIC_VENDOR_RE = /^(Unknown|Unknown Vendor|Private \/ Randomized MAC|Generic)$/i;
  const INFRA_CATS = new Set(["wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel"]);
  const STOPWORDS = new Set([
    "samsung", "google", "apple", "asus", "sony", "ikea", "nedis", "tuya", "philips",
    "hue", "shelly", "prusa", "nest", "mini", "hub", "home", "smart", "switch", "router",
    "modem", "gateway", "cluster", "repeater", "injector", "server", "device",
    "unknown", "mobile", "living", "office", "bedroom", "kitchen", "hallway",
    "balcony", "outdoor", "master", "kids", "room", "desk", "yard", "front",
    "wifi", "ethernet", "poe", "light", "lamp", "bulb", "plug", "sensor",
    "thermostat", "speaker", "camera", "printer", "node", "mesh", "bridge",
    "adapter", "unmanaged", "managed", "lab", "rack", "new", "the", "and", "for",
    "tv", "pc", "pro", "max", "plus", "ultra", "air", "one", "two", "gen"
  ]);

  let app = null;
  let initialized = false;
  let activePair = null; // { primaryId, secondaryId, reason }
  const promptedKeys = new Set();

  const byId = (id) => document.getElementById(id);

  function esc(s) {
    if (s === null || s === undefined) return "";
    if (app && typeof app.escapeHtml === "function") return app.escapeHtml(String(s));
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function clone(v) {
    if (app && typeof app.clone === "function") return app.clone(v);
    return JSON.parse(JSON.stringify(v));
  }

  function isReadOnly() {
    return Boolean(app && typeof app.isReadOnly === "function" && app.isReadOnly());
  }

  function pairKey(idA, idB) {
    return [String(idA || ""), String(idB || "")].sort().join("|");
  }

  function collectNodeMacs(node) {
    const out = [];
    const seen = new Set();
    const add = (val) => {
      if (!val) return;
      for (const part of String(val).split(/[/,;\s]+/)) {
        const m = part.trim().toUpperCase();
        if (m && !seen.has(m)) {
          seen.add(m);
          out.push(m);
        }
      }
    };
    if (Array.isArray(node?.macs)) node.macs.forEach(add);
    if (node?.mac) add(node.mac);
    return out;
  }

  function stripIpSuffix(label) {
    return String(label || "")
      .replace(/\(\s*(?:\d{1,3}\.){3}\d{1,3}\s*\)/g, " ")
      .replace(/\(\s*\.\d{1,3}\s*\)/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function extractExplicitIndex(label) {
    const raw = String(label || "").trim();
    const hashMatch = raw.match(/(?:^|\s)#(\d+)\b/);
    if (hashMatch) return { kind: "hash", num: hashMatch[1], base: raw.replace(/(?:^|\s)#\d+\b/g, " ").trim().toLowerCase() };
    const dotMatch = raw.match(/(?:\s|\()\.(\d{1,3})\)?$/);
    if (dotMatch) return { kind: "dot", num: dotMatch[1], base: raw.replace(/(?:\s|\()\.\d{1,3}\)?$/g, " ").trim().toLowerCase() };
    const unitMatch = raw.match(/\b(?:unit|node|ap|sw|cam|pi)\s*(\d+)\s*$/i);
    if (unitMatch) return { kind: "unit", num: unitMatch[1], base: raw.replace(/\b(?:unit|node|ap|sw|cam|pi)\s*\d+\s*$/i, " ").trim().toLowerCase() };
    return null;
  }

  function tokenizeName(text) {
    const cleaned = stripIpSuffix(text)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
    if (!cleaned) return { cleaned: "", compact: "", tokens: new Set(), models: new Set(), strongWords: new Set() };
    const parts = cleaned.split(/\s+/).filter(Boolean);
    const tokens = new Set();
    const models = new Set();
    const strongWords = new Set();

    const registerTok = (tok) => {
      if (!tok || STOPWORDS.has(tok)) return;
      tokens.add(tok);
      if (/^[a-z]{2,}\d+[a-z0-9]*$/.test(tok) && tok.length >= 4) {
        models.add(tok);
      } else if (/^[a-z]+$/.test(tok) && tok.length >= 5) {
        strongWords.add(tok);
      }
    };

    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      registerTok(p);
      // Split alpha+digit combos like "fold7" -> "fold", "7"
      const m = p.match(/^([a-z]{2,})(\d+[a-z0-9]*)$/);
      if (m) {
        registerTok(m[1]);
        registerTok(m[2]);
      }
      // Fuse adjacent alpha + short number like "fold" + "7" -> "fold7"
      if (i + 1 < parts.length && /^[a-z]{2,}$/.test(p) && /^\d{1,3}$/.test(parts[i + 1])) {
        const fused = p + parts[i + 1];
        registerTok(fused);
      }
    }

    return {
      cleaned,
      compact: parts.join(""),
      tokens,
      models,
      strongWords
    };
  }

  function buildNodeProfile(node) {
    const combinedText = [node.label || "", node.dhcpName || ""].filter(Boolean).join(" ");
    const info = tokenizeName(combinedText);
    const labelOnly = tokenizeName(node.label || "");
    const macs = new Set(collectNodeMacs(node));
    const room = String(node.room || "").trim();
    const isUnknown = node.category === "unknown" || node.confirmed === false || /^dev-/.test(String(node.id || ""));
    return {
      node,
      info,
      labelOnly,
      macs,
      room,
      isUnknown,
      explicitIdx: extractExplicitIndex(node.label || "")
    };
  }

  function diceCoefficient(a, b) {
    if (!a || !b) return 0;
    if (a === b) return 1;
    if (a.length < 2 || b.length < 2) return 0;
    const bigramsA = new Map();
    for (let i = 0; i < a.length - 1; i++) {
      const bg = a.slice(i, i + 2);
      bigramsA.set(bg, (bigramsA.get(bg) || 0) + 1);
    }
    let hit = 0;
    for (let i = 0; i < b.length - 1; i++) {
      const bg = b.slice(i, i + 2);
      const cnt = bigramsA.get(bg) || 0;
      if (cnt > 0) {
        hit++;
        bigramsA.set(bg, cnt - 1);
      }
    }
    return (2 * hit) / ((a.length - 1) + (b.length - 1));
  }

  function curationScore(node) {
    let s = 0;
    if (node.confirmed !== false) s += 4;
    if (node.category && node.category !== "unknown") s += 3;
    if (String(node.room || "").trim()) s += 2;
    if (node.icon) s += 1;
    if (node.photo) s += 2;
    if (!/^dev-/.test(String(node.id || ""))) s += 2;
    if (node.notes) s += 1;
    return s;
  }

  function pickPrimarySecondary(a, b) {
    const sa = curationScore(a);
    const sb = curationScore(b);
    if (sa >= sb) return { primary: a, secondary: b };
    return { primary: b, secondary: a };
  }

  function scorePair(pa, pb) {
    const a = pa.node;
    const b = pb.node;
    if (a.id === b.id) return null;

    // Shared MAC is always an immediate match
    let sharedMac = "";
    for (const m of pa.macs) {
      if (pb.macs.has(m)) {
        sharedMac = m;
        break;
      }
    }
    if (sharedMac) {
      const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
      return { score: 0.99, reason: t("ui.mergeSharedMac", "Shared MAC {mac}").replace("{mac}", sharedMac) };
    }

    // Never merge two infrastructure devices automatically unless same MAC
    if (INFRA_CATS.has(a.category) && INFRA_CATS.has(b.category)) return null;

    // Distinct Zigbee / Matter hardware from DIRIGERA should never auto-merge
    if (a.dirigeraId && b.dirigeraId && a.dirigeraId !== b.dirigeraId) return null;

    // Sibling numbered devices (#1 vs #2, .101 vs .102, AP 1 vs AP 2) are distinct hardware
    if (pa.explicitIdx && pb.explicitIdx && pa.explicitIdx.num !== pb.explicitIdx.num) {
      if (pa.explicitIdx.base && pa.explicitIdx.base === pb.explicitIdx.base) return null;
      if (pa.node.confirmed !== false && pb.node.confirmed !== false && !pa.isUnknown && !pb.isUnknown) {
        return null;
      }
    }

    // Two curated confirmed devices in DIFFERENT non-Mobile rooms are usually separate room devices (e.g. Nest Mini Kitchen vs Office)
    if (!pa.isUnknown && !pb.isUnknown && pa.room && pb.room && pa.room !== pb.room && pa.room !== "Mobile" && pb.room !== "Mobile") {
      return null;
    }

    // Neither device should match against pure WAN/ISP nodes unless shared MAC
    if (a.category === "wan" || b.category === "wan") return null;

    let bestScore = 0;
    let bestReason = "";

    // 1. Shared distinctive alphanumeric model code (e.g. fold7, s24, qn85aa, ps5)
    for (const m of pa.info.models) {
      if (pb.info.models.has(m)) {
        const sc = (pa.isUnknown || pb.isUnknown) ? 0.97 : 0.91;
        if (sc > bestScore) {
          bestScore = sc;
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          bestReason = t("ui.mergeSharedModel", 'Shared model "{m}"').replace("{m}", m);
        }
      }
    }

    // 2. Shared distinctive strong word (>= 5 chars, non-stopword, non-room)
    const bothCurated = !pa.isUnknown && !pb.isUnknown;
    for (const w of pa.info.strongWords) {
      if (pb.info.strongWords.has(w)) {
        // Prevent false positives when both nodes share only an owner's first name (e.g. "Jonne")
        // while having conflicting device/model identifiers (e.g. "fold7" vs "macbook"/"iphone").
        const extraDistA = [...pa.labelOnly.strongWords].filter((t) => t !== w && !pb.info.tokens.has(t)).length +
          [...pa.labelOnly.models].filter((t) => !pb.info.tokens.has(t)).length;
        const extraDistB = [...pb.labelOnly.strongWords].filter((t) => t !== w && !pa.info.tokens.has(t)).length +
          [...pb.labelOnly.models].filter((t) => !pa.info.tokens.has(t)).length;
        if (extraDistA > 0 && extraDistB > 0) continue;

        if (bothCurated && pa.labelOnly.cleaned !== pb.labelOnly.cleaned) {
          const onlyA = [...pa.labelOnly.tokens].filter((t) => t !== w && !pb.labelOnly.tokens.has(t));
          const onlyB = [...pb.labelOnly.tokens].filter((t) => t !== w && !pa.labelOnly.tokens.has(t));
          if (onlyA.length > 0 || onlyB.length > 0) continue;
        }
        const sc = (pa.isUnknown || pb.isUnknown) ? 0.91 : 0.82;
        if (sc > bestScore) {
          bestScore = sc;
          const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
          bestReason = t("ui.mergeSimilarNameWord", 'Similar name "{w}"').replace("{w}", w);
        }
      }
    }

    // 3. Dice bigram similarity on cleaned names
    if (pa.labelOnly.compact.length >= 5 && pb.labelOnly.compact.length >= 5) {
      const dice = diceCoefficient(pa.labelOnly.compact, pb.labelOnly.compact);
      let hasNonStopOverlap = false;
      for (const t of pa.info.tokens) {
        if (pb.info.tokens.has(t) && t.length >= 3) {
          hasNonStopOverlap = true;
          break;
        }
      }
      const threshold = (pa.isUnknown || pb.isUnknown) && hasNonStopOverlap ? 0.56 : 0.78;
      if (dice >= threshold) {
        const sc = bothCurated ? Math.min(0.88, Math.round(dice * 100) / 100) : (Math.round(dice * 100) / 100);
        if (sc > bestScore) {
          bestScore = sc;
          bestReason = `Name similarity ${Math.round(dice * 100)}%`;
        }
      }
    }

    if (bestScore < 0.56) return null;
    return { score: bestScore, reason: bestReason };
  }

  function findCandidates(nodesOverride) {
    const d = app?.getData?.() || {};
    const nodes = Array.isArray(nodesOverride) ? nodesOverride : (d.nodes || []);
    const dismissed = new Set(Array.isArray(d.meta?.dismissedMergePairs) ? d.meta.dismissedMergePairs : []);
    const profiles = nodes.map(buildNodeProfile);
    const matches = [];

    for (let i = 0; i < profiles.length; i++) {
      for (let j = i + 1; j < profiles.length; j++) {
        const key = pairKey(profiles[i].node.id, profiles[j].node.id);
        if (dismissed.has(key)) continue;
        const res = scorePair(profiles[i], profiles[j]);
        if (!res) continue;
        const ordered = pickPrimarySecondary(profiles[i].node, profiles[j].node);
        matches.push({
          key,
          primaryId: ordered.primary.id,
          secondaryId: ordered.secondary.id,
          score: res.score,
          reason: res.reason
        });
      }
    }

    matches.sort((x, y) => y.score - x.score);
    return matches;
  }

  function dismissPair(idA, idB) {
    const d = app?.getData?.();
    if (!d) return;
    if (!d.meta) d.meta = {};
    if (!Array.isArray(d.meta.dismissedMergePairs)) d.meta.dismissedMergePairs = [];
    const key = pairKey(idA, idB);
    if (!d.meta.dismissedMergePairs.includes(key)) {
      d.meta.dismissedMergePairs.push(key);
    }
    app?.saveData?.(true);
    renderSettingsMerge();
  }

  function resetDismissedPairs() {
    const d = app?.getData?.();
    if (!d?.meta) return;
    d.meta.dismissedMergePairs = [];
    promptedKeys.clear();
    app?.saveData?.(true);
    renderSettingsMerge();
    app?.flashBanner?.(window.LanMapI18n?.t?.("ui.mergeClearedIgnored", "✓ Cleared ignored merge pairs and rescanned") || "✓ Cleared ignored merge pairs and rescanned", 3500);
  }

  function nodeSummaryHtml(node, roleLabel) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const macs = collectNodeMacs(node);
    const ips = (node.ips || []).join(", ") || t("ui.noIpWord", "No IP");
    const onlineState = app?.getNodeOnlineState?.(node);
    const statusText = onlineState === true ? t("ui.onlineWord", "Online") : (onlineState === false ? t("ui.offlineWord", "Offline") : t("ui.passiveWord", "Passive"));
    const statusColor = onlineState === true ? "var(--green)" : (onlineState === false ? "var(--red)" : "var(--muted)");
    const icon = app?.iconHtml?.(node, 18) || "";
    return `
      <div class="merge-dev-role">${esc(roleLabel)}</div>
      <div class="merge-dev-head">
        ${icon}
        <span class="merge-dev-title">${esc(node.label || node.id)}</span>
      </div>
      <div class="merge-dev-meta">
        <div><b>IP:</b> <code>${esc(ips)}</code></div>
        <div><b>MAC:</b> <code>${esc(macs.join(" / ") || "—")}</code></div>
        <div><b>${esc(window.LanMapI18n?.t?.("ui.mergeRoomLabel", "Room:") || "Room:")}</b> ${esc(node.room || (window.LanMapI18n?.t?.("ui.mergeUnassigned", "Unassigned") || "Unassigned"))} · <span style="color:${statusColor};font-weight:600">${statusText}</span></div>
        ${node.vendor ? `<div><b>${esc(window.LanMapI18n?.t?.("ui.mergeVendorLabel", "Vendor:") || "Vendor:")}</b> ${esc(node.vendor)}</div>` : ""}
      </div>
    `;
  }

  function renderMergeModalContent() {
    if (!activePair) return;
    const primary = app?.getNode?.(activePair.primaryId);
    const secondary = app?.getNode?.(activePair.secondaryId);
    if (!primary || !secondary) {
      closeMergeModal();
      return;
    }
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const reasonEl = byId("merge-modal-reason");
    const pCard = byId("merge-card-primary");
    const sCard = byId("merge-card-secondary");
    // The reason is worked out again each time, so it follows a language change while the dialog is open.
    let fresh = null;
    try { fresh = scorePair(buildNodeProfile(primary), buildNodeProfile(secondary)); } catch (_) {}
    const rawReason = (fresh && fresh.reason) || activePair.reason || t("ui.mergeSimilarName", "Similar device name");
    if (reasonEl) reasonEl.textContent = String(rawReason).replace("Name similarity", t("ui.nameSimilarity", "Name similarity"));
    if (pCard) pCard.innerHTML = nodeSummaryHtml(primary, t("ui.mergeKeepPrimary", "Keep Primary (stays on map)"));
    if (sCard) sCard.innerHTML = nodeSummaryHtml(secondary, t("ui.mergeAbsorbHide", "Absorb & Hide (MAC/IP merged in)"));
    const addressRow = byId("merge-address-row");
    if (addressRow) window.LanMapMovedDevice?.fillMergeRow?.(addressRow, primary, secondary);
  }

  function openMergeModal(primaryId, secondaryId, reason = (window.LanMapI18n?.t?.("ui.mergeSimilarName", "Similar device name") || "Similar device name")) {
    const modal = byId("merge-suggest-modal");
    if (!modal || isReadOnly()) return false;
    const primary = app?.getNode?.(primaryId);
    const secondary = app?.getNode?.(secondaryId);
    if (!primary || !secondary || primary.id === secondary.id) return false;
    activePair = { primaryId, secondaryId, reason };
    promptedKeys.add(pairKey(primaryId, secondaryId));
    renderMergeModalContent();
    modal.classList.add("open");
    return true;
  }

  function closeMergeModal() {
    const modal = byId("merge-suggest-modal");
    if (modal) modal.classList.remove("open");
    activePair = null;
  }

  function checkAndPrompt(opts = {}) {
    if (!app || isReadOnly()) return false;
    if (!opts.force && (document.body.classList.contains("wallboard-mode") || /^#(?:wallboard|kiosk)(?:\b|$)/i.test(window.location.hash || ""))) {
      return false;
    }
    if (document.querySelector(".modal-backdrop.open") && !opts.force) return false;
    const candidates = findCandidates();
    if (!candidates.length) {
      renderSettingsMerge();
      return false;
    }
    let pick = null;
    if (opts.focusNodeId) {
      pick = candidates.find(
        (c) =>
          (c.primaryId === opts.focusNodeId || c.secondaryId === opts.focusNodeId) &&
          (opts.force || !promptedKeys.has(c.key))
      );
    }
    if (!pick) {
      pick = candidates.find((c) => opts.force || !promptedKeys.has(c.key));
    }
    renderSettingsMerge();
    if (!pick) return false;
    return openMergeModal(pick.primaryId, pick.secondaryId, pick.reason);
  }

  function addUniqueStrings(list, items) {
    const out = [];
    const seen = new Set();
    for (const v of [...(list || []), ...(items || [])]) {
      const s = String(v || "").trim();
      if (s && !seen.has(s)) {
        seen.add(s);
        out.push(s);
      }
    }
    return out;
  }

  function mergeNodes(primaryId, secondaryId) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!app || isReadOnly()) return { ok: false, error: t("ui.readOnlyModeErr", "Read-only mode") };
    const d = app.getData?.();
    if (!d) return { ok: false, error: t("ui.noTopologyLoadedErr", "No topology loaded") };
    const primary = d.nodes.find((n) => n.id === primaryId);
    const secondary = d.nodes.find((n) => n.id === secondaryId);
    if (!primary || !secondary || primary.id === secondary.id) {
      return { ok: false, error: t("ui.invalidDeviceSelErr", "Invalid device selection") };
    }

    app.pushUndoState?.(t("ui.undoMergeReason", "Merge {sec} into {pri}").replace("{sec}", secondary.label).replace("{pri}", primary.label));

    const secLinks = (d.links || [])
      .filter((l) => l.from === secondary.id || l.to === secondary.id)
      .map((l) => clone(l));

    if (!Array.isArray(primary.mergedNodes)) primary.mergedNodes = [];
    primary.mergedNodes.push({
      mergedAt: new Date().toISOString(),
      node: clone(secondary),
      links: secLinks
    });

    // Combine MACs & IPs & Ports
    const mergedMacs = addUniqueStrings(collectNodeMacs(primary), collectNodeMacs(secondary)).map((m) => m.toUpperCase());
    if (mergedMacs.length) {
      primary.macs = mergedMacs;
      primary.mac = mergedMacs.join(" / ");
    }

    const mergedIps = addUniqueStrings(primary.ips || [], secondary.ips || []);
    primary.ips = mergedIps;

    const mergedPorts = [...new Set([...(primary.ports || []), ...(secondary.ports || [])].map(Number).filter((p) => p > 0))].sort((a, b) => a - b);
    if (mergedPorts.length) primary.ports = mergedPorts;
    if (!primary.switchPorts?.length && secondary.switchPorts?.length) primary.switchPorts = secondary.switchPorts;

    const nextMap = Object.assign({}, primary.macIpMap || {}, secondary.macIpMap || {});
    for (const m of collectNodeMacs(secondary)) {
      if (!nextMap[m] && (secondary.ips || []).length) {
        nextMap[m] = [...secondary.ips];
      }
    }
    if (Object.keys(nextMap).length) primary.macIpMap = nextMap;

    // Inherit live online telemetry when primary was offline
    if (secondary.online === true && primary.online !== true) {
      primary.online = true;
      if (secondary.pingMs != null) primary.pingMs = secondary.pingMs;
      if (secondary.lastSeen) primary.lastSeen = secondary.lastSeen;
      if (secondary.wifi) primary.wifi = clone(secondary.wifi);
    } else if (!primary.lastSeen && secondary.lastSeen) {
      primary.lastSeen = secondary.lastSeen;
    }

    if (!primary.dhcpName && secondary.dhcpName) primary.dhcpName = secondary.dhcpName;
    if (!primary.macInfo && secondary.macInfo) primary.macInfo = clone(secondary.macInfo);
    if ((!primary.vendor || GENERIC_VENDOR_RE.test(primary.vendor)) && secondary.vendor && !GENERIC_VENDOR_RE.test(secondary.vendor)) {
      primary.vendor = secondary.vendor;
    }

    // Rewire non-duplicate links from secondary -> primary
    const existingPairs = new Set();
    for (const l of d.links || []) {
      if (l.from === secondary.id || l.to === secondary.id) continue;
      existingPairs.add(pairKey(l.from, l.to));
    }

    const keptLinks = [];
    for (const l of d.links || []) {
      if (l.from !== secondary.id && l.to !== secondary.id) {
        keptLinks.push(l);
        continue;
      }
      const nextFrom = l.from === secondary.id ? primary.id : l.from;
      const nextTo = l.to === secondary.id ? primary.id : l.to;
      if (nextFrom === nextTo) continue;
      const pk = pairKey(nextFrom, nextTo);
      if (existingPairs.has(pk)) continue;
      existingPairs.add(pk);
      l.from = nextFrom;
      l.to = nextTo;
      keptLinks.push(l);
    }
    d.links = keptLinks;

    // Remove secondary node
    d.nodes = d.nodes.filter((n) => n.id !== secondary.id);

    app.setSelected?.({ kind: "node", id: primary.id });
    app.saveData?.(true);
    app.renderNewDevices?.();
    app.render?.();
    app.renderInspector?.();
    renderSettingsMerge();
    app.flashBanner?.(t("ui.mergedBanner", '🔀 Merged "{sec}" into "{pri}" (reversible in Settings)').replace("{sec}", secondary.label).replace("{pri}", primary.label), 5500);
    return { ok: true, primaryId: primary.id, secondaryId: secondary.id };
  }

  function unmergeNode(primaryId, mergeIdx) {
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    if (!app || isReadOnly()) return { ok: false, error: t("ui.readOnlyModeErr", "Read-only mode") };
    const d = app.getData?.();
    if (!d) return { ok: false, error: t("ui.noTopologyLoadedErr", "No topology loaded") };
    const primary = d.nodes.find((n) => n.id === primaryId);
    if (!primary || !Array.isArray(primary.mergedNodes) || !primary.mergedNodes[mergeIdx]) {
      return { ok: false, error: t("ui.mergedEntryNotFound", "Merged entry not found") };
    }

    const entry = primary.mergedNodes[mergeIdx];
    const restored = clone(entry.node || {});
    if (!restored.id) restored.id = `dev-restored-${Date.now()}`;
    app.pushUndoState?.(t("ui.undoUnmergeReason", "Unmerge {name}").replace("{name}", restored.label || restored.id));

    // Remove entry first so remaining mergedNodes can be checked for shared MACs/IPs
    primary.mergedNodes.splice(mergeIdx, 1);
    if (!primary.mergedNodes.length) delete primary.mergedNodes;

    // Ensure unique ID & non-overlapping coordinates
    if (d.nodes.some((n) => n.id === restored.id)) {
      restored.id = `${restored.id}-${Date.now()}`;
    }
    if (typeof restored.x !== "number" || typeof restored.y !== "number") {
      restored.x = (Number(primary.x) || 900) + 190;
      restored.y = Number(primary.y) || 460;
    } else if (Math.abs(restored.x - primary.x) < 50 && Math.abs(restored.y - primary.y) < 40) {
      restored.x += 190;
    }

    // Recompute primary MACs/IPs by removing values exclusive to the restored node
    const secMacs = new Set(collectNodeMacs(restored));
    const keepOtherMacs = new Set();
    for (const rem of primary.mergedNodes || []) {
      for (const m of collectNodeMacs(rem.node)) keepOtherMacs.add(m);
    }

    const nextPrimaryMacs = collectNodeMacs(primary).filter((m) => !secMacs.has(m) || keepOtherMacs.has(m));
    if (nextPrimaryMacs.length) {
      primary.macs = nextPrimaryMacs;
      primary.mac = nextPrimaryMacs.join(" / ");
    } else {
      // Fall back to at least keeping empty if all came from restored
      delete primary.macs;
      primary.mac = null;
    }

    const secIps = new Set((restored.ips || []).map((s) => String(s).trim()).filter(Boolean));
    const keepOtherIps = new Set();
    for (const rem of primary.mergedNodes || []) {
      for (const ip of rem.node?.ips || []) keepOtherIps.add(String(ip).trim());
    }
    if (primary.ips && primary.ips.length) {
      const filteredIps = primary.ips.filter((ip) => !secIps.has(String(ip).trim()) || keepOtherIps.has(String(ip).trim()));
      // Only strip IPs if primary originally had other IPs or if restored owns those IPs cleanly
      if (filteredIps.length || !(primary.ips || []).length) {
        primary.ips = filteredIps;
      }
    }

    if (primary.macIpMap && typeof primary.macIpMap === "object") {
      for (const m of secMacs) {
        if (!keepOtherMacs.has(m)) delete primary.macIpMap[m];
      }
    }

    d.nodes.push(restored);

    // Restore valid links from snapshot if endpoint exists & doesn't duplicate
    const nodeIds = new Set(d.nodes.map((n) => n.id));
    const existingPairs = new Set((d.links || []).map((l) => pairKey(l.from, l.to)));
    const existingLinkIds = new Set((d.links || []).map((l) => l.id));
    for (const sl of entry.links || []) {
      const lCopy = clone(sl);
      if (entry.node?.id && restored.id !== entry.node.id) {
        if (lCopy.from === entry.node.id) lCopy.from = restored.id;
        if (lCopy.to === entry.node.id) lCopy.to = restored.id;
      }
      if (!nodeIds.has(lCopy.from) || !nodeIds.has(lCopy.to) || lCopy.from === lCopy.to) continue;
      const pk = pairKey(lCopy.from, lCopy.to);
      if (existingPairs.has(pk)) continue;
      if (!lCopy.id || existingLinkIds.has(lCopy.id)) lCopy.id = `l-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
      existingPairs.add(pk);
      existingLinkIds.add(lCopy.id);
      d.links.push(lCopy);
    }

    // Prevent immediate re-suggesting of this pair after explicit unmerge
    if (!d.meta) d.meta = {};
    if (!Array.isArray(d.meta.dismissedMergePairs)) d.meta.dismissedMergePairs = [];
    const dk = pairKey(primary.id, restored.id);
    if (!d.meta.dismissedMergePairs.includes(dk)) d.meta.dismissedMergePairs.push(dk);

    app.setSelected?.({ kind: "node", id: restored.id });
    app.saveData?.(true);
    app.render?.();
    app.renderInspector?.();
    renderSettingsMerge();
    app.flashBanner?.(t("ui.unmergedBanner", '↩ Unmerged "{name}" back onto the map').replace("{name}", restored.label || restored.id), 4500);
    return { ok: true, restoredId: restored.id };
  }

  function renderInspectorMergedHtml(node) {
    const list = Array.isArray(node?.mergedNodes) ? node.mergedNodes : [];
    if (!list.length) return "";
    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const noIp = t("ui.noIpWord", "No IP");
    const noMac = t("ui.noMacWord", "No MAC");
    const devWord = t("ui.deviceWord", "Device");
    const restoreTitle = t("ui.restoreSeparateTitle", "Restore as separate device");
    const unmergeBtn = t("ui.unmergeBtn", "↩ Unmerge");
    const rows = list.map((entry, idx) => {
      const n = entry.node || {};
      const ips = (n.ips || []).join(", ") || noIp;
      const mac = collectNodeMacs(n).join(" / ") || noMac;
      return `<div class="merge-insp-row">
        <div class="merge-insp-meta">
          <div style="font-weight:600">${esc(n.label || n.id || devWord)}</div>
          <div class="hint" style="font-size:10.5px">${esc(ips)} · ${esc(mac)}</div>
        </div>
        <button type="button" class="btn xs danger btn-insp-unmerge" data-merge-idx="${idx}" title="${esc(restoreTitle)}">${esc(unmergeBtn)}</button>
      </div>`;
    }).join("");
    return `<div class="field">
      <label>${esc(t("ui.mergedDevicesCount", "Merged Devices ({n})").replace("{n}", String(list.length)))}</label>
      <div class="kv-box">${rows}</div>
    </div>`;
  }

  function bindInspectorMerged(container, node) {
    if (!container || !node) return;
    container.querySelectorAll(".btn-insp-unmerge").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.mergeIdx);
        unmergeNode(node.id, idx);
      });
    });
  }

  function renderSettingsMerge() {
    const card = byId("settings-merge-card");
    if (!card || !app) return;
    const d = app.getData?.() || {};
    const nodes = d.nodes || [];
    const badge = byId("merge-suggestions-badge");
    const sugBox = byId("merge-suggestions-list");
    const pSel = byId("merge-primary-sel");
    const sSel = byId("merge-secondary-sel");
    const mergedBox = byId("merged-devices-list");
    const resetBtn = byId("btn-merge-reset-ignored");

    const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
    const candidates = findCandidates();
    const dismissedCount = Array.isArray(d.meta?.dismissedMergePairs) ? d.meta.dismissedMergePairs.length : 0;

    if (badge) {
      badge.textContent = candidates.length
        ? `${candidates.length} ${t("ui.suggestedSuffix", "Suggested")}`
        : t("ui.noDuplicatesBadge", "No Duplicates Detected");
    }
    if (resetBtn) {
      resetBtn.disabled = dismissedCount === 0;
      const resetBase = t("ui.resetIgnored", "↺ Reset Ignored");
      resetBtn.textContent = dismissedCount ? `${resetBase} (${dismissedCount})` : resetBase;
    }

    if (sugBox) {
      if (!candidates.length) {
        sugBox.innerHTML = `<div class="hint">${esc(t("ui.noDuplicatesFound", "No close-name duplicate devices detected right now. Use Manual Merge below to combine any two devices."))}</div>`;
      } else {
        sugBox.innerHTML = candidates.map((c) => {
          const p = app.getNode?.(c.primaryId);
          const s = app.getNode?.(c.secondaryId);
          if (!p || !s) return "";
          const pIp = (p.ips || [])[0] || "—";
          const sIp = (s.ips || [])[0] || "—";
          const reasonTxt = String(c.reason || "").replace("Name similarity", t("ui.nameSimilarity", "Name similarity"));
          return `<div class="merge-item-row">
            <div class="merge-item-meta">
              <div><b>${esc(p.label)}</b> <code>(${esc(pIp)})</code> ← <b>${esc(s.label)}</b> <code>(${esc(sIp)})</code></div>
              <div class="hint">${esc(reasonTxt)} · ${esc(t("ui.keepsPrefix", "Keeps"))} "${esc(p.label)}" ${esc(t("ui.asPrimarySuffix", "as primary"))}</div>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn xs primary btn-sug-review" data-p="${esc(p.id)}" data-s="${esc(s.id)}" data-r="${esc(c.reason)}">${esc(t("ui.reviewMerge", "🔀 Review & Merge"))}</button>
              <button type="button" class="btn xs btn-sug-ignore" data-p="${esc(p.id)}" data-s="${esc(s.id)}">${esc(t("ui.ignoreBtn", "✕ Ignore"))}</button>
            </div>
          </div>`;
        }).join("");

        sugBox.querySelectorAll(".btn-sug-review").forEach((btn) => {
          btn.addEventListener("click", () => {
            openMergeModal(btn.dataset.p, btn.dataset.s, btn.dataset.r || t("ui.suggestedMatch", "Suggested match"));
          });
        });
        sugBox.querySelectorAll(".btn-sug-ignore").forEach((btn) => {
          btn.addEventListener("click", () => {
            dismissPair(btn.dataset.p, btn.dataset.s);
          });
        });
      }
    }

    if (pSel && sSel) {
      const sorted = [...nodes].sort((a, b) => String(a.label || "").localeCompare(String(b.label || "")));
      const optsHtml = sorted.map((n) => {
        const ip = (n.ips || [])[0] || t("ui.layer2", "Layer 2");
        return `<option value="${esc(n.id)}">${esc(n.label || n.id)} (${esc(ip)})</option>`;
      }).join("");
      const prevP = pSel.value;
      const prevS = sSel.value;
      pSel.innerHTML = `<option value="">${esc(t("ui.selectPrimary", "-- Select Primary Device (Keep) --"))}</option>${optsHtml}`;
      sSel.innerHTML = `<option value="">${esc(t("ui.selectSecondary", "-- Select Secondary Device (Merge Into Primary) --"))}</option>${optsHtml}`;
      if (nodes.some((n) => n.id === prevP)) pSel.value = prevP;
      if (nodes.some((n) => n.id === prevS)) sSel.value = prevS;
    }

    if (mergedBox) {
      const mergedEntries = [];
      for (const n of nodes) {
        if (Array.isArray(n.mergedNodes) && n.mergedNodes.length) {
          n.mergedNodes.forEach((entry, idx) => {
            mergedEntries.push({ primary: n, entry, idx });
          });
        }
      }
      if (!mergedEntries.length) {
        mergedBox.innerHTML = `<div class="hint">${esc(t("ui.noMergedDevices", "No merged devices yet. Merged devices keep their original card snapshot and links here so you can unmerge them anytime."))}</div>`;
      } else {
        mergedBox.innerHTML = mergedEntries.map(({ primary, entry, idx }) => {
          const sn = entry.node || {};
          const macs = collectNodeMacs(sn).join(" / ") || t("ui.noMacWord", "No MAC");
          const ips = (sn.ips || []).join(", ") || t("ui.noIpWord", "No IP");
          const mergedInto = t("ui.mergedIntoWord", "merged into");
          const mergedWord = t("ui.mergedWord", "merged");
          return `<div class="merge-item-row">
            <div class="merge-item-meta">
              <div><b>${esc(sn.label || sn.id)}</b> → ${esc(mergedInto)} <b>${esc(primary.label)}</b></div>
              <div class="hint">${esc(ips)} · ${esc(macs)} · ${esc(mergedWord)} ${esc(app.formatScanTime?.(entry.mergedAt) || entry.mergedAt || "")}</div>
            </div>
            <button type="button" class="btn xs danger btn-settings-unmerge" data-primary="${esc(primary.id)}" data-idx="${idx}">${esc(t("ui.unmergeBtn", "↩ Unmerge"))}</button>
          </div>`;
        }).join("");

        mergedBox.querySelectorAll(".btn-settings-unmerge").forEach((btn) => {
          btn.addEventListener("click", () => {
            unmergeNode(btn.dataset.primary, Number(btn.dataset.idx));
          });
        });
      }
      if (app.getActiveTab?.() === "settings") window.LanMapMovedDevice?.fillList?.(mergedBox);
    }
  }

  function showMergeMsg(kind, text) {
    const box = byId("set-merge-msg");
    if (!box) return;
    if (!text) {
      box.className = "settings-msg hidden";
      box.textContent = "";
      return;
    }
    box.className = `settings-msg ${kind || "info"}`;
    box.textContent = text;
    box.classList.remove("hidden");
  }

  function bindEvents() {
    const swapBtn = byId("btn-merge-swap");
    const confirmBtn = byId("btn-merge-confirm");
    const ignoreBtn = byId("btn-merge-ignore");
    const laterBtn = byId("btn-merge-later");
    const modal = byId("merge-suggest-modal");

    if (swapBtn) {
      swapBtn.addEventListener("click", () => {
        if (!activePair) return;
        const tmp = activePair.primaryId;
        activePair.primaryId = activePair.secondaryId;
        activePair.secondaryId = tmp;
        renderMergeModalContent();
      });
    }
    if (confirmBtn) {
      confirmBtn.addEventListener("click", () => {
        if (!activePair) return;
        const pId = activePair.primaryId;
        const sId = activePair.secondaryId;
        const changeSettings = window.LanMapMovedDevice?.mergeChoice?.(byId("merge-address-row"));
        closeMergeModal();
        if (mergeNodes(pId, sId).ok) changeSettings?.();
      });
    }
    if (ignoreBtn) {
      ignoreBtn.addEventListener("click", () => {
        if (!activePair) return;
        const pId = activePair.primaryId;
        const sId = activePair.secondaryId;
        closeMergeModal();
        dismissPair(pId, sId);
      });
    }
    if (laterBtn) laterBtn.addEventListener("click", closeMergeModal);
    if (modal) {
      modal.addEventListener("click", (e) => {
        if (e.target === modal) closeMergeModal();
      });
    }

    const rescanBtn = byId("btn-merge-rescan");
    const resetIgnoredBtn = byId("btn-merge-reset-ignored");
    const manualBtn = byId("btn-manual-merge");

    if (rescanBtn) {
      rescanBtn.addEventListener("click", () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        renderSettingsMerge();
        const found = findCandidates();
        const msg = found.length
          ? t("ui.foundSimilarPairs", "🔍 Found {n} similar device pair(s)").replace("{n}", String(found.length))
          : t("ui.noSimilarPairs", "✓ No similar duplicate devices found");
        showMergeMsg("ok", msg);
        app?.flashBanner?.(msg, 3500);
      });
    }
    if (resetIgnoredBtn) {
      resetIgnoredBtn.addEventListener("click", () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        resetDismissedPairs();
        showMergeMsg("ok", t("ui.ignoredPairsReset", "✓ Ignored duplicate pairs reset."));
      });
    }
    if (manualBtn) {
      manualBtn.addEventListener("click", async () => {
        const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
        const pId = byId("merge-primary-sel")?.value || "";
        const sId = byId("merge-secondary-sel")?.value || "";
        if (!pId || !sId) {
          const msg = t("ui.selectPrimaryAndSecondary", "Select both a Primary device and a Secondary device to merge.");
          showMergeMsg("err", msg);
          app?.flashBanner?.(msg, 3500);
          return;
        }
        if (pId === sId) {
          const msg = t("ui.primarySecondaryDistinct", "Primary and Secondary must be two different devices.");
          showMergeMsg("err", msg);
          app?.flashBanner?.(msg, 3500);
          return;
        }
        const primary = app?.getNode?.(pId), secondary = app?.getNode?.(sId);
        const askSettings = primary && secondary ? await window.LanMapMovedDevice?.askAfterMerge?.(primary, secondary) : null;
        const done = mergeNodes(pId, sId);
        showMergeMsg(done.ok ? "ok" : "err", done.ok ? t("ui.devicesMergedOk", "✓ Devices merged.") : done.error);
        if (done.ok) askSettings?.();
      });
    }
  }

  function onTabChanged(tab) {
    if (tab === "settings") renderSettingsMerge();
  }

  function onDataLoaded() {
    renderSettingsMerge();
  }

  function init(appBridge) {
    app = appBridge;
    if (!initialized) {
      initialized = true;
      bindEvents();
    }
    onDataLoaded();
  }

  // Language changed: redraw the suggestion dialog if it is open (its cards are built in JS).
  function refreshLanguage() {
    if (activePair && byId("merge-suggest-modal")?.classList.contains("open")) renderMergeModalContent();
  }

  window.LanMapMerge = {
    init,
    refreshLanguage,
    findCandidates,
    checkAndPrompt,
    openMergeModal,
    closeMergeModal,
    mergeNodes,
    unmergeNode,
    dismissPair,
    resetDismissedPairs,
    renderSettingsMerge,
    renderInspectorMergedHtml,
    bindInspectorMerged,
    onTabChanged,
    onDataLoaded
  };
})();
