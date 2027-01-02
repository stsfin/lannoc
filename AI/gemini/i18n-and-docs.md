# 41-Language i18n, Roadmap, Manual & Changelog Rules

## 1. 41-Language i18n Parity & Script Rules
Whenever UI strings or `t("...")` keys are added or changed:
1. **No hardcoded UI strings**: Route all user-visible strings through `t("key", "English fallback")` and server-side error responses through `KeyedError` (`error_key` + `error_params`).
2. **Serbian (`lang/z9-i18n-sr.js`) uses Latin letters only** (`č ć š ž đ`, e.g., `"Uredi"`, `"Otkaži"`, `"Uređivanje"`) — never Cyrillic.
3. **Only two packs use Cyrillic**: Bulgarian (`bg`) and Ukrainian (`uk`).
4. **Match local style**: Before adding strings to a pack, read surrounding lines to match script, tone, form of address, and terminology.
5. **Native translations in all 41 packs**: Never copy English strings into non-English packs (CI enforces `tests/i18n_english_copies.js`).
6. **Verify before every push**: Run inside `tests/`:
   ```powershell
   py -3 -m unittest test_lang_pack_encoding test_i18n_parity test_i18n_server_text
   ```
   All tests must pass — if one fails, fix the translation text, never the test.

## 2. Roadmap Hygiene (`docs/ROADMAP.md`)
- **Search the code before adding an item**: Run `git grep -i` for keywords first to confirm whether a feature is already built or partly built.
- **Document existing vs. remaining scope**: Use `*exists*: … *To do*: …` so nobody builds the same thing twice.
- **Module-grouped open work only**: Keep `docs/ROADMAP.md` grouped by module folder with open work only — no phase numbers and no "shipped" list.
- **Sync on ship**: In the same commit that ships a feature, remove or shrink its bullet in `docs/ROADMAP.md`, add its `CHANGELOG.md` entry, and create or update its manual page.

## 3. Manual Pages (`docs/manual/`)
- **Every new feature gets a manual page** at `docs/manual/<feature>.md` (named after the feature, never a version or phase) and a row in `docs/manual/README.md` in the **same commit**.
- **Update existing pages on changes** in the same commit.
- **Required code-verified content**:
  - Where it lives in the UI (*Menu → Submenu*).
  - What the code actually does today (no unverified claims).
  - Where data is stored (exact file in the data folder or key in `settings.json`, for backup awareness).
  - Edge cases and what is not supported or untested on real hardware, stated plainly.

## 4. Changelog Entries (`CHANGELOG.md` & `docs/CHANGELOG-GUIDE.md`)
- **Audience**: Write for Z9 users, not developers — state what they notice after updating, not internal implementation details.
- **Sections under `## [Unreleased]` in order**: `### Security`, `### Added & Changed` (never put new features under `### Fixed`), `### Fixed`. Omit empty sections.
- **Format**: `- **Short Title**: ...` (2–7 word title, 1–3 short sentences; 4th only for a limit or required user step; *Menu → Submenu* in italics; at most one file name in backticks; one change per entry).
- **Leave out**: Function/variable/key/column names, lists of routes or files, RFC/crypto jargon (unless user-chosen), filler words ("wired into", "unified", "canonical", "pipeline", "robust", "seamless", "strict", "pure Python"), "across all 41 languages", and phase/batch numbers.
- **Only promise what works end-to-end**: Keep unfinished parts in `docs/ROADMAP.md` and untested hardware items in `docs/TO-TEST.md`.
