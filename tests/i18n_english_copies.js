// Fails when a language pack's `ui` value is a copy of the English text, unless that key is listed in
// tests/i18n_english_copies_allowed.json (product names, codes and terms that stay in English on purpose).
// The parity audit only checks that keys exist, so untranslated copies used to pass unnoticed.
//
//   node tests/i18n_english_copies.js          check (CI)
//   node tests/i18n_english_copies.js --write  rewrite the allowlist from the current packs
const fs = require("fs");
const path = require("path");

const root = path.join(__dirname, "..", "lang");
const allowFile = path.join(__dirname, "i18n_english_copies_allowed.json");
const packs = {};
// TRANSLATIONS too: most texts are added to the registered pack further down in the same file.
global.window = { LanMapI18n: { TRANSLATIONS: packs, registerLang: (code, data) => { packs[code] = data; } } };
for (const f of fs.readdirSync(root).filter((f) => /^lannoc-i18n-[a-z]{2}\.js$/.test(f))) {
  eval(fs.readFileSync(path.join(root, f), "utf8")); // eslint-disable-line no-eval
}
const en = (packs.en && packs.en.ui) || {};
// Only real wording counts: two words of 3+ letters, not a URL, path or all-caps code.
const wordy = (s) => typeof s === "string" && /[A-Za-z]{3,}[^A-Za-z]+[A-Za-z]{3,}/.test(s) && !/^(https?:|\/|[A-Z0-9_.:\/ -]+$)/.test(s);

const copies = {};
for (const [code, p] of Object.entries(packs)) {
  if (code === "en") continue;
  copies[code] = Object.keys(en).filter((k) => wordy(en[k]) && (p.ui || {})[k] === en[k]).sort();
}

if (process.argv.includes("--write")) {
  fs.writeFileSync(allowFile, JSON.stringify(copies, null, 1) + "\n");
  console.log(`Allowlist written: ${Object.values(copies).reduce((a, l) => a + l.length, 0)} entries`);
  process.exit(0);
}

const allowed = fs.existsSync(allowFile) ? JSON.parse(fs.readFileSync(allowFile, "utf8")) : {};
let failures = 0;
for (const [code, keys] of Object.entries(copies)) {
  const ok = new Set(allowed[code] || []);
  const bad = keys.filter((k) => !ok.has(k));
  if (bad.length) {
    failures++;
    console.log(`FAIL lannoc-i18n-${code}.js: ${bad.length} ui value(s) are copies of the English text: ${bad.slice(0, 12).join(", ")}${bad.length > 12 ? ", ..." : ""}`);
  }
}
if (failures) {
  console.log("Translate these values. If a string must stay in English (a product name, for example), add its key to tests/i18n_english_copies_allowed.json.");
  process.exit(1);
}
console.log(`OK: no untranslated English copies in ${Object.keys(copies).length} language packs`);
