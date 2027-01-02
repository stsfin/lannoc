# Engineering & Verification Guardrails

## 1. No UI-Only Stubs or Over-Promises
- **Never ship UI controls without real backend execution**: Do not add a card, toggle, schedule, or action button that only saves JSON, flips a status field, or logs a fake "queued" result. The backend handler, background loop/scheduler, and downstream action must be wired end-to-end before exposing the UI control.
- **Test every new API and integration with realistic synthetic data**: Never stop at `py_compile`, lint, or static inspection. Exercise the actual functions and live HTTP routes (`LiveServerCase` in `tests/live_server.py`) covering:
  1. Primary happy path (realistic payload, status codes, persisted output, real side effects).
  2. Bidirectional flows (save/load, export/import, encrypt/decrypt, block/unblock, enable/disable).
  3. Negative paths & edge cases (no sign-in, wrong role/customer scope, missing/empty/malformed inputs, offline/rate-limited upstream responses).
  4. Security & idempotency (secrets redacted on read, `__KEEP__` preserved on partial update, repeated runs do not duplicate or overwrite user data).
- **Zero over-promises**: UI copy, manual pages, changelogs, and replies must claim only what the code genuinely executes and what was verified. State plainly what has not been tested on real hardware/OS and record it in `docs/TO-TEST.md`.

## 2. End-to-End Wiring Verification
- **Producer ↔ consumer in real code**: Never read a telemetry, inventory, or state field unless `git grep` confirms a real producer or parser writes that exact field. Mocked dicts in unit tests do not prove live data exists.
- **Sender ↔ receiver over live HTTP**: Any Z9 URL constructed in code (redirects, SSO jumps, webhooks, callbacks) must be registered in `ROUTES` and exercised via `LiveServerCase`.
- **DOM selectors against real markup**: Before calling `document.getElementById(...)` or `document.querySelector(...)` against existing HTML, verify the exact `id=` / selector in `network-map.html` (or the target page) so controls never silently no-op on `null`.
- **Consolidation**: Merging duplicate features means consolidating both the backend store and the UI so only one control surface remains.
- **Permissions, Step-Up & error handling**: Every state-changing route must have an explicit permission check (RBAC / customer scope / admin check), plus a fresh Step-Up confirmation (`confirmed_actor` / `stepUpHeaders`) for risky actions (remote commands, power/PoE, secrets, auth policy, backups/restores, move exports). Never swallow errors with bare `except Exception: pass`.

## 3. Pre-Push Workflow & Failure Handling (`docs/TESTING-GUIDE.md`)
1. Pull latest `dev` (`git pull`) and read what changed before editing.
2. Update inventories whenever routes or UI elements change:
   - API route changed → `py -3 tests/route_inventory.py --update` **and** `py -3 scripts/generate_api_reference.py`.
   - Page card, button, field, address, or saved setting changed → `py -3 tests/page_inventory.py --update`.
   - Always inspect `git diff tests/route_inventory.txt tests/page_inventory.txt` afterward; any unintended removed line is a bug.
3. Commit on `dev`, run the **full** test suite (`py -3 tests/run_all.py`, or `python3 tests/run_all.py` on Linux/macOS) on the **exact committed tree**, and confirm it ends with `ALL TESTS PASSED`. After any further edit, re-run the full suite.
4. **When an existing test fails**:
   - Read the failing test first and assume the new change is wrong, not the test.
   - Only update an existing test when the new behavior is explicitly wanted; document in the commit message what it checked before, what it checks now, and why.
   - Never delete, skip, or loosen a test just to get a green run.
   - Never ignore intermittent failures — report them clearly as bugs.
5. **Test hygiene**:
   - Name test files after the feature (`tests/test_<feature>.py`, never after a phase or version) and start with `import _paths  # noqa: F401`.
   - Use RFC 5737 documentation IPs (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and synthetic names only (`192.168.50.0/24` for sample topology). Leave no temp files behind and keep tests cross-platform (Windows + Linux).
   - Confirm a bug-fix test fails without the fix before shipping.

## 4. Proactive Bug Reporting & Mandatory Final Report
- **Always report bugs found while exploring or testing code** — even outside the current task or introduced by earlier edits — with file path, symbol/line, and impact. Never silently gloss over mistakes.
- **Mandatory final report after running tests**:
  - Paste the **exact last two lines** of `py -3 tests/run_all.py` (`… tests, … skipped, … s` and `ALL TESTS PASSED`).
  - List any existing tests changed (and why), what was **not** tested (live browser UI in English + another language, Rust agent, Android app, real hardware/OS), and any bugs found.
