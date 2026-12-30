/* Z9 Control Center — The spelling alphabet in the Tools tab. The code words are the same in every language: that is their purpose. */
(() => {
  "use strict";

  const { t, esc } = window.Z9Core;
  const WORDS = ("Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliet Kilo Lima Mike November Oscar Papa Quebec Romeo "
    + "Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu").split(" ").map((w) => [w[0], w]);
  const DIGITS = "Zero One Two Three Four Five Six Seven Eight Niner".split(" ").map((w, n) => [String(n), w]);

  const list = (rows) => `<div lang="en" dir="ltr" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-top:12px">
    ${rows.map(([sign, word]) => `<div class="kv-box" style="display:flex;flex-direction:row;align-items:baseline;gap:12px;margin:0;padding:8px 12px">
      <b style="font-size:24px;line-height:1.2;color:var(--accent);min-width:24px;text-align:center">${sign}</b><span style="font-size:16px">${word}</span></div>`).join("")}
  </div>`;

  function draw(box) {
    box.innerHTML = `<div class="settings-card" style="margin:0">
      <h3 style="margin:0 0 4px;font-size:14.5px">${esc(t("natoTitle", "Spelling alphabet (NATO)"))}</h3>
      <div class="hint" style="font-size:12px">${esc(t("natoHint", "For spelling names and serial numbers on the phone."))}</div>
      ${list(WORDS)}${list(DIGITS)}
    </div>`;
  }

  window.Z9ToolsTab.addPage({ id: "spelling", order: 35, label: () => `📖 ${t("natoTitle", "Spelling alphabet (NATO)")}`, draw });
})();
