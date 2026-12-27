/* Z9 Control Center — Mobile page (/mobile): IPv4 subnet calculator with known-device and free-address lookup. */
(() => {
  "use strict";

  const M = window.LanMapMobile;
  const { t, esc, $, S } = M;

  const ip2n = (x) => {
    const p = String(x).trim().split(".");
    if (p.length !== 4 || p.some((o) => !/^\d{1,3}$/.test(o) || +o > 255)) return null;
    return ((+p[0] << 24) >>> 0) + (+p[1] << 16) + (+p[2] << 8) + +p[3];
  };
  const n2ip = (n) => [n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255].join(".");
  const maskToPrefix = (m) => {
    const n = ip2n(m);
    if (n === null) return null;
    const bits = n.toString(2).padStart(32, "0");
    return /^1*0*$/.test(bits) ? (bits.indexOf("0") === -1 ? 32 : bits.indexOf("0")) : null;
  };

  function renderCalc() {
    const raw = ($("m-calc-in")?.value || "").trim();
    const out = $("m-calc-out");
    if (!out) return;
    if (!raw) { out.innerHTML = ""; return; }
    const m = raw.match(/^([\d.]+)\s*(?:\/\s*(\d{1,2})|\s+([\d.]+))?$/);
    const ip = m ? ip2n(m[1]) : null;
    const prefix = !m ? null : (m[2] !== undefined ? +m[2] : (m[3] ? maskToPrefix(m[3]) : 24));
    if (ip === null || prefix === null || prefix > 32) {
      out.innerHTML = `<div class="muted" style="color:var(--err)">${esc(t("v69CalcBad", "Enter an IPv4 address with /prefix or a subnet mask."))}</div>`;
      return;
    }
    const mask = prefix === 0 ? 0 : ((0xFFFFFFFF << (32 - prefix)) >>> 0);
    const net = (ip & mask) >>> 0;
    const bc = (net | (~mask >>> 0)) >>> 0;
    const first = prefix >= 31 ? net : net + 1;
    const last = prefix >= 31 ? bc : bc - 1;
    const usable = prefix === 32 ? 1 : (prefix === 31 ? 2 : Math.max(0, bc - net - 1));
    const inRange = S.nodes.filter((n) => (n.ips || [n.ip]).some((a) => { const v = ip2n(a || ""); return v !== null && v >= net && v <= bc; }));
    const used = new Set(S.nodes.flatMap((n) => (n.ips || [n.ip]).map((a) => ip2n(a || ""))).filter((v) => v !== null));
    const free = [];
    for (let v = first; v <= last && free.length < 5 && v - first < 65536; v++) if (!used.has(v)) free.push(n2ip(v));
    const rows = [
      [t("v69CalcNet", "Network"), `${n2ip(net)}/${prefix}`],
      [t("v69CalcMask", "Mask"), `${n2ip(mask)}`],
      [t("v69CalcWild", "Wildcard"), n2ip(~mask >>> 0)],
      [t("v69CalcRange", "Host range"), usable ? `${n2ip(first)} – ${n2ip(last)}` : "–"],
      [t("v69CalcBcast", "Broadcast"), prefix >= 31 ? "–" : n2ip(bc)],
      [t("v69CalcHosts", "Usable hosts"), usable.toLocaleString()],
      [t("v69CalcKnown", "Known devices here"), `${inRange.length} (${inRange.filter((n) => n.online === true).length} ${t("v47MobOnline", "Online").toLowerCase()})`],
      [t("v69CalcFree", "First free addresses"), free.join(", ") || "–"],
    ];
    out.innerHTML = `<div class="detail" style="margin:0"><dl style="margin:0">${rows.map((r) => `<dt>${esc(r[0])}</dt><dd>${esc(r[1])}</dd>`).join("")}</dl></div>
      <div class="muted" style="margin-top:6px">${esc(t("v69CalcFreeHint", "Free means no known device uses it; check before assigning it."))}</div>`;
  }

  $("m-calc-in")?.addEventListener("input", renderCalc);
  M.renderCalc = renderCalc;
})();
