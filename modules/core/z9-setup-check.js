/* Z9 Control Center — Whether the first setup is needed, the note under the demo map, and the tour after the setup. Setup and tour load when they open. */
(() => {
  "use strict";

  const { t, authHeaders } = window.Z9Core;
  const { onFirstClick } = window.Z9Features;
  const app = () => window.Z9App;
  const isDemo = () => Boolean(app()?.getData()?.meta?.demo);
  const openSetup = () => window.Z9Features.open("setup", () => window.Z9Onboarding.open());
  const onScreen = () => /wallboard|flyby/i.test(window.location.hash); // a screen on the wall gets no questions

  onFirstClick(document.getElementById("btn-open-onboarding"), "setup");

  let note = null;
  function showDemoNote() {
    const none = !isDemo() || onScreen();
    document.body.classList.toggle("z9-demo-note", !none); // what stands at the bottom of the map moves up
    if (none) {
      note?.remove();
      note = null;
      return;
    }
    if (!note) {
      note = document.createElement("button");
      note.type = "button";
      note.style.cssText = "position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:1200;padding:7px 14px;border-radius:999px;background:var(--panel2);color:var(--accent);border:1px solid rgba(56,189,248,0.45);box-shadow:0 8px 24px rgba(0,0,0,0.4);font-size:12.5px;font-weight:600;cursor:pointer";
      note.addEventListener("click", openSetup);
      document.body.appendChild(note);
    }
    note.textContent = t("obDemoPill", "🎮 Demo Mode · Switch to Real Network / Setup");
  }

  // Escape on the demo map opens the setup, when nothing else is open that it would close.
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !isDemo() || app().getProtocolSubMap()) return;
    if (document.querySelector(".ob-backdrop, .modal-backdrop.open, .tb-menu.open") || /\b(wallboard|connect)-mode\b/.test(document.body.className)) return;
    e.preventDefault();
    e.stopPropagation();
    openSetup();
  }, true);

  window.addEventListener("z9:ready", async () => {
    if (onScreen()) return;
    const st = await fetch("/api/onboarding/status", { headers: authHeaders() }).then((r) => r.json()).catch(() => null); // offline: no setup
    if (!st?.ok) return;
    showDemoNote();
    window.addEventListener("z9:langchange", showDemoNote);
    if (st.needsOnboarding) window.Z9Features.open("setup", () => {}); // it reads the same and opens by itself
  });

  // The setup reloads the page when it finishes; it leaves this flag so that the tour runs once after that.
  try {
    if (sessionStorage.getItem("z9_tour_pending_v1") === "1" && localStorage.getItem("z9_tour_done_v1") !== "1") {
      setTimeout(() => window.Z9Features.open("tour", () => window.Z9Tour.start()), 1500);
    }
    sessionStorage.removeItem("z9_tour_pending_v1");
  } catch (_) { /* no storage: no tour by itself */ }
})();
