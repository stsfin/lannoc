/* Z9 Control Center — Asks a Proxmox VE host once for the virtual machines and containers of its cluster. Nothing is saved. */
(() => {
  "use strict";

  const { t, esc } = window.LanMapCore;
  const { addBox, boxHead, post, fillOut } = window.LanMapNocSuite;

  const statusWord = (status) => ({ running: t("runningWord", "Running"), stopped: t("stoppedWord", "Stopped") }[status] || status);

  const guestsHtml = (guests) => `<table class="nocp-table"><thead><tr><th>VMID</th><th>${esc(t("colName", "Name"))}</th><th>${esc(t("colType", "Type"))}</th><th>${esc(t("v24ColNode", "Node"))}</th><th>${esc(t("colStatus", "Status"))}</th><th>CPU / RAM</th></tr></thead><tbody>${
    guests.map((g) => `<tr><td>${esc(g.vmid)}</td><td>${esc(g.name)}</td><td>${esc(g.type)}</td><td>${esc(g.node)}</td><td><span class="badge ${g.status === "running" ? "ok" : ""}">${esc(statusWord(g.status))}</span></td><td>${esc(g.cpuPct)}% / ${esc(g.memPct)}%</td></tr>`).join("")
  }</tbody></table>`;

  function draw(box) {
    box.innerHTML = `
      ${boxHead("server", t("proxmoxTitle", "Proxmox VE Cluster & VM/LXC Discovery"), t("proxmoxDesc", "Connect to a Proxmox VE host with a read-only API token to enumerate cluster nodes, QEMU VMs, and LXC containers."))}
      <div class="nocp-row">
        <input type="text" id="nocp-pve-host" placeholder="192.168.0.10" style="width:140px" />
        <input type="text" id="nocp-pve-tid" placeholder="root@pam!lanmap" style="width:150px" />
        <input type="password" id="nocp-pve-sec" autocomplete="new-password" placeholder="${esc(t("tokenSecretPh", "API Token Secret"))}" style="width:150px" />
        <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-pve-verify" checked /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
        <button type="button" class="btn primary xs" id="nocp-pve-run">${esc(t("queryProxmoxBtn", "Fetch Cluster"))}</button>
      </div>
      <div id="nocp-pve-out"></div>
    `;
    const q = (sel) => box.querySelector(sel);
    q("#nocp-pve-run").onclick = (ev) => fillOut(q("#nocp-pve-out"), async () => guestsHtml((await post("/api/noc/proxmox", {
      host: q("#nocp-pve-host").value.trim(), tokenId: q("#nocp-pve-tid").value.trim(),
      tokenSecret: q("#nocp-pve-sec").value.trim(), verifySsl: q("#nocp-pve-verify").checked,
    })).guests || []), ev.currentTarget);
  }

  addBox("infra", 20, draw);
})();
