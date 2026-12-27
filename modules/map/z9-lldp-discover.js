/* Z9 Control Center — The button that finds cables between switches with LLDP and CDP. */
(() => {
  "use strict";

  const { t, trMsg, postJson, errorFrom, serverText } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  async function runLldpDiscover() {
    const btn = byId("btn-lldp-discover");
    if (btn) { btn.disabled = true; btn.textContent = t("ui.probingBtn", "⏳ Probing..."); }
    try {
      const res = await postJson("/api/lldp/discover", {}).catch((err) => { if (err.data?.ok === false) return err.data; throw err; });
      if ((res.linksCreated || 0) > 0 || (res.linksConfirmed || 0) > 0) {
        await window.LanMapApp?.reloadTopology?.();
      }
      if (!res.ok) throw errorFrom(res, "");
      const silent = Array.isArray(res.silent) ? res.silent : [];
      const more = Number(res.silentCount || 0) - Math.min(6, silent.length);
      const who = silent.length ? ` · ⚠ ${serverText("noAnswerFrom", "No answer from: {list}", { list: silent.slice(0, 6).join(", ") + (more > 0 ? ` +${more}` : "") })}` : "";
      const msg = `${t("ui.lldpSummary", "🔗 LLDP/CDP")}: ${res.polled || 0} ${t("ui.hostsWord", "hosts")}, ${res.neighborsFound || 0} ${t("ui.neighborsWord", "neighbors")}, +${res.linksCreated || 0} ${t("ui.createdWord", "created")}, ${res.linksConfirmed || 0} ${t("ui.confirmedWord", "confirmed")}${who}`;
      window.LanMapApp?.flashBanner?.(msg, who ? 10000 : 6000);
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ LLDP/CDP: ${trMsg(err.message)}`, 6000);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = t("ids.btn-lldp-discover", "🔗 LLDP / CDP Auto-Wire");
      }
    }
  }

  byId("btn-lldp-discover")?.addEventListener("click", runLldpDiscover);
})();
