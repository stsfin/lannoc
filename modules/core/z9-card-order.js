/* Z9 Control Center — The order of the cards on Stats and Audit: moved by dragging or with ◀ ▶, and kept on the server. */
(() => {
  "use strict";

  const { t, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  // The order of a page that nobody has sorted: its cards arrive one after another. One that is not listed comes last.
  const DEFAULT_ORDER = {
    statsOrder: [
      "empty", "wan", "dns", "truenas", "windows", "isp", "sagemcom", "radio", "sys", "aimesh", "latency", "uptime", "services",
      "v42-speed-card", "v42-docker-card", "v24-containers-card", "v24-truenas-apps-card", "v24-perf-card", "v28-dnsblocker-card",
      "v49-wifi-radar-card", "v49-presence-card", "v49-spot-price-card", "v29-zfs-card", "v30-rmm-card", "v50-tco-card", "v51-ai-exec-card",
      "v25-vpn-card", "v25-talkers-card", "v45-proxy-card", "v45-watchdog-card", "v39-routing-card", "v46-fed-card", "v46-cameras-card",
      "v46-smart-card", "v46-blame-card", "v46-ipv6-card", "v46-ping-matrix-card", "v46-poe-card", "v44-net-intel", "v52-netflow-card",
      "v41-power-cost-card", "v33-pubip", "v38-ping-matrix-card",
    ],
    auditOrder: [
      "v53-warroom-card", "v26-health-card", "v40-dns-studio-card", "v42-arp-card", "v42-runbooks-card", "domains-certs",
      "vpn-inventory", "alert-history", "events", "v24-expiry-card", "v59-dnsbl-audit-card", "v59-net-intel-audit-card", "v63-honeypot-card",
      "v28-incidents-card", "v49-crypto-audit-card", "v49-postmortem-card", "v29-portdiff-card", "v50-quarantine-card", "v50-syslog-rules-card",
      "v50-dr-drill-card", "v51-ai-incident-card", "v51-ai-explainer-card", "v25-sla-card", "v25-vlan-card", "v45-fw-matrix-card",
      "v54-netbrain-card", "v41-backup-audit-card", "v46-canary-card", "v46-cve-card", "v46-changes-card", "v44-config-drift-card",
      "v52-isp-sla-card", "v38-changes-card", "v40-advisor-card", "v63-golden-card", "v63-finops-card", "v63-corr-card", "z9-cis-nis2-card",
      "z9-threat-radar-card",
    ],
  };

  const initMovableGrid = (gridEl, storageKey, prefKey, scrollViewId, resetBtnId) => {
    if (!gridEl || gridEl.dataset.v53MovableInit) return;
    gridEl.dataset.v53MovableInit = "1";
    const isMovableCardEl = (c) => Boolean(
      c && c.nodeType === 1 &&
      (c.classList?.contains("stats-chart-card") || c.classList?.contains("v24-card") || c.classList?.contains("settings-card"))
    );
    const ensureKey = (c) => {
      if (!c.dataset.statsId && c.id) c.dataset.statsId = c.id;
      return c.dataset.statsId || "";
    };
    const movableCards = () => [...gridEl.children].filter(c => {
      if (!isMovableCardEl(c)) return false;
      const k = ensureKey(c);
      return Boolean(k && k !== "header" && c.id !== "stats-header-card");
    });
    const defaultOrder = DEFAULT_ORDER[prefKey];
    let currentSavedOrder = null;
    try {
      const ls = JSON.parse(localStorage.getItem(storageKey) || "null");
      if (Array.isArray(ls) && ls.length) currentSavedOrder = ls;
    } catch {}

    let isReordering = false;
    const persistOrderToServer = (orderArr) => window.LanMapUiPreferences.save({ [prefKey]: orderArr });
    const saveOrder = () => {
      const order = movableCards().map(c => ensureKey(c));
      currentSavedOrder = order;
      try { localStorage.setItem(storageKey, JSON.stringify(order)); } catch {}
      persistOrderToServer(order);
    };
    let obs = null;
    const applyOrder = (orderArr) => {
      if (!Array.isArray(orderArr) || !orderArr.length) return;
      const current = movableCards();
      const byKey = new Map(current.map(c => [ensureKey(c), c]));
      const desired = [];
      for (const id of orderArr) {
        const el = byKey.get(id);
        if (el) desired.push(el);
      }
      for (const [id, el] of byKey.entries()) {
        if (!orderArr.includes(id)) desired.push(el);
      }
      if (current.length === desired.length && current.every((el, i) => el === desired[i])) return;
      const sv = byId(scrollViewId);
      const savedTop = sv ? sv.scrollTop : 0;
      isReordering = true;
      if (obs) obs.disconnect();
      try {
        for (const el of desired) {
          gridEl.appendChild(el);
        }
      } finally {
        isReordering = false;
        if (obs) {
          obs.takeRecords();
          obs.observe(gridEl, { childList: true, subtree: true });
        }
        if (sv && savedTop > 0) sv.scrollTop = savedTop;
      }
    };

    let dragSrc = null;
    const wireCard = (card) => {
      if (!isMovableCardEl(card)) return;
      if (card.dataset.statsId === "header" || card.id === "stats-header-card") return;
      const key = ensureKey(card);
      if (!key) return;

      const head = card.querySelector(".settings-card-head") || card.querySelector(".v24-head");
      if (head) {
        // Unify header into clean 2-zone layout: Left (Title + Badges) | Right (Actions + ◀ ▶)
        let leftZone = head.querySelector(":scope > .ln-head-left");
        let rightZone = head.querySelector(":scope > .ln-head-right");
        if (!leftZone || !rightZone) {
          const kids = [...head.children];
          leftZone = document.createElement("div");
          leftZone.className = "ln-head-left";
          rightZone = document.createElement("div");
          rightZone.className = "ln-head-right";
          for (const ch of kids) {
            if (ch.classList?.contains("stats-move-btns")) {
              rightZone.appendChild(ch);
            } else if (ch.matches?.("h2, h3, .badge") || (ch.tagName === "DIV" && ch.querySelector("h2, h3"))) {
              leftZone.appendChild(ch);
            } else {
              rightZone.appendChild(ch);
            }
          }
          head.appendChild(leftZone);
          head.appendChild(rightZone);
        }
        const existingBox = head.querySelector(".stats-move-btns");
        // Replace if wired for a different grid (e.g., card moved from #stats-grid -> #audit-grid)
        if (existingBox && existingBox.dataset.gridKey !== prefKey) {
          existingBox.remove();
        }
        if (!head.querySelector(".stats-move-btns")) {
          const box = document.createElement("div");
          box.className = "stats-move-btns";
          box.dataset.gridKey = prefKey;
          box.style.cssText = "display:inline-flex;gap:3px;flex-shrink:0";
          const bPrev = document.createElement("button");
          bPrev.type = "button"; bPrev.className = "btn xs"; bPrev.textContent = "◀"; bPrev.title = t("ui.moveBoxEarlier", "Move box earlier");
          const bNext = document.createElement("button");
          bNext.type = "button"; bNext.className = "btn xs"; bNext.textContent = "▶"; bNext.title = t("ui.moveBoxLater", "Move box later");
          bPrev.addEventListener("click", (ev) => {
            ev.stopPropagation();
            let prev = card.previousElementSibling;
            while (prev && (!isMovableCardEl(prev) || prev.dataset.statsId === "header")) prev = prev.previousElementSibling;
            if (prev && card.parentNode === gridEl) {
              gridEl.insertBefore(card, prev);
              saveOrder();
            }
          });
          bNext.addEventListener("click", (ev) => {
            ev.stopPropagation();
            let nxt = card.nextElementSibling;
            while (nxt && !isMovableCardEl(nxt)) nxt = nxt.nextElementSibling;
            if (nxt && card.parentNode === gridEl) {
              gridEl.insertBefore(nxt, card);
              saveOrder();
            }
          });
          box.appendChild(bPrev);
          box.appendChild(bNext);
          rightZone.appendChild(box);
        } else {
          // Ensure move arrows stay at the far right of rightZone
          const box = head.querySelector(".stats-move-btns");
          if (box && box.parentNode !== rightZone) rightZone.appendChild(box);
        }
      }

      if (card.dataset.v33MoveWired === prefKey) return;
      card.dataset.v33MoveWired = prefKey;
      card.draggable = false;
      card.addEventListener("pointerdown", (e) => {
        const onHead = e.target?.closest?.(".settings-card-head, .v24-head");
        const onInteractive = e.target?.closest?.("button, input, select, textarea, a, label");
        card.draggable = Boolean(onHead && !onInteractive);
      });
      card.addEventListener("pointerup", () => { card.draggable = false; });
      card.addEventListener("dragstart", (e) => {
        if (!card.draggable || (e.target && e.target.closest && e.target.closest("button, input, select, textarea, a"))) {
          e.preventDefault();
          card.draggable = false;
          return;
        }
        dragSrc = card;
        card.classList.add("dragging");
        if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      });
      card.addEventListener("dragover", (e) => {
        if (!dragSrc || dragSrc === card || dragSrc.parentNode !== gridEl) return;
        e.preventDefault();
        card.classList.add("drag-over");
      });
      card.addEventListener("dragleave", () => card.classList.remove("drag-over"));
      card.addEventListener("drop", (e) => {
        e.preventDefault();
        card.classList.remove("drag-over");
        if (!dragSrc || dragSrc === card || dragSrc.parentNode !== gridEl) return;
        const all = movableCards();
        if (all.indexOf(dragSrc) < all.indexOf(card)) gridEl.insertBefore(dragSrc, card.nextSibling);
        else gridEl.insertBefore(dragSrc, card);
        saveOrder();
      });
      card.addEventListener("dragend", () => {
        card.draggable = false;
        card.classList.remove("dragging");
        movableCards().forEach(c => c.classList.remove("drag-over"));
        dragSrc = null;
      });
    };

    const wireAllCards = () => {
      [...gridEl.children].forEach(wireCard);
    };
    wireAllCards();
    applyOrder(currentSavedOrder || defaultOrder);

    // The order kept on the server (survives updates & browsers), once: later answers may be older than what was moved since
    let fromServer = false;
    onSettings((s) => {
      const srvOrder = s.uiPreferences?.[prefKey];
      if (fromServer || !Array.isArray(srvOrder)) return;
      fromServer = true;
      if (!srvOrder.length) return;
      currentSavedOrder = srvOrder;
      try { localStorage.setItem(storageKey, JSON.stringify(srvOrder)); } catch {}
      wireAllCards();
      applyOrder(srvOrder);
    });

    // Auto-wire & re-apply saved order whenever cards mount or re-render their headers
    let wireTimer = null;
    let reorderTimer = null;
    obs = new MutationObserver((mutations) => {
      if (isReordering) return;
      clearTimeout(wireTimer);
      wireTimer = setTimeout(wireAllCards, 60);
      const hasChildAdd = mutations.some(m => m.target === gridEl && m.addedNodes && m.addedNodes.length > 0);
      if (hasChildAdd) {
        clearTimeout(reorderTimer);
        reorderTimer = setTimeout(() => applyOrder(currentSavedOrder || defaultOrder), 90);
      }
    });
    obs.observe(gridEl, { childList: true, subtree: true });

    if (resetBtnId) {
      byId(resetBtnId)?.addEventListener("click", () => {
        currentSavedOrder = null;
        applyOrder(defaultOrder);
        try { localStorage.removeItem(storageKey); } catch {}
        persistOrderToServer([]);
      });
    }
  };

  window.addEventListener("lanmap:ready", () => {
    const statsGrid = byId("stats-grid");
    if (statsGrid) initMovableGrid(statsGrid, "lanmap_stats_order_v1", "statsOrder", "stats-view", "btn-stats-reset-order");

    const tryInitAuditGrid = () => {
      const ag = byId("audit-grid");
      if (ag) initMovableGrid(ag, "lanmap_audit_order_v1", "auditOrder", "audit-view");
    };
    tryInitAuditGrid();
    setTimeout(tryInitAuditGrid, 500);
    setTimeout(tryInitAuditGrid, 1500);
    byId("tab-audit")?.addEventListener("click", () => setTimeout(tryInitAuditGrid, 80));
  });
})();
