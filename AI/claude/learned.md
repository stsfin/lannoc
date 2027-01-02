# Learned

## How it is built

- `serve_map.py` starts the server and hands requests to the modules. A module has a list `ROUTES = [(method, path, handler, module switch, permission)]`.
- Accounts that have only the permissions for the CMDB and ITAM are refused every other address (`modules/core/z9_register_rights.py`). If both pages need another address, add it there, and give its route a permission.
- `modules/core/z9_common.py` has `KeyedError(key, english, params)`: a refusal that the page shows in the user's language.
- What belongs in a database goes through `modules/core/z9_data_store.py`: into the database of Business Mode, or the SQLite file that comes with Z9.
- In the browser, `window.Z9Core` has the shared helpers (`t`, `esc`, `postJson`, `press`, `toast`, `drawCard`). A new settings card also needs a line in `modules/core/z9-settings-cards.js`.
- Scripts of a feature load when its page opens: `type="text/plain" data-feature="…"` in `network-map.html`. Only what every page needs loads at the start. `tests/page_load.py` limits the size of the start; raise the limit only with a reason.
- Once the first account exists, everything asks for a sign-in. A test that makes accounts needs a test class of its own.

## Before a push

1. `python tests/run_all.py` runs everything, with names behind it only those files. It takes about three minutes.
2. After new routes or pages: `python tests/route_inventory.py --update`, `python tests/page_inventory.py --update` and `python scripts/generate_api_reference.py`.
3. A new manual page also goes into `docs/manual/README.md` and into the lists in `modules/core/z9-help-manual.js`.
4. Look at a changed page in a browser. Tests don't see a button without a function or a text that runs out of its box.

## Release

1. On `dev`: raise the version everywhere (server, page, agents, issue template), and move *Unreleased* in the changelog below the new version.
2. Write `release-notes/vX.Y.Z.md`, and update README, FEATURES and the web page.
3. Run all tests, push `dev`, and wait until GitHub has passed.
4. Merge into `main` without fast-forward, make an annotated tag, and push both.
5. Watch the builds: installers, Docker image, Android app and Microsoft Store. Then look at the release and at z9.fi.

The store takes a "What's new" text of 1,500 characters at most. `packaging/windows/msix/store_notes.py` shows it beforehand.

## Pitfalls

- **A name that is not imported**: Python notices it only when the line runs, often in an error path that no test takes. `tests/test_python_names.py` finds these.
- **An `id` that lost its beginning**: a renaming left `id="-le-search"`, and the language editor did nothing for several versions. `tests/test_page_inventory.py` now looks for these.
- **A search that finds nothing** may be a broken search: quotes inside a `git grep` pattern get lost in Windows PowerShell. Check with a pattern that must be found.
- **`git grep` does not see new files** before they are added, unless you pass `--untracked`.
- **Regular expressions**: `$` also matches before a line break at the end. Use `fullmatch` for addresses and file paths.
- **Old data of a browser**: a browser with an old copy of the map can save it over newer data. Server data that changes by itself needs a check for that.
- **A list that looks empty**: when loading fails, say so. An empty list makes people save over data that was never loaded.
- **Passwords of a device**: when its address changes, the saved password must not go to the new address.
- **Time zones, commas and right-to-left**: use the helpers for dates and numbers, and look at one page in Arabic.
- **Manual pages on z9.fi** go through Jekyll: double curly brackets in a `.md` file disappear.
- **Windows PowerShell 5.1** has no `&&`, and writes files with another encoding unless told. Python needs `PYTHONUTF8=1`.
- **Lists in the data store** are saved by adding at the end: after `insert(0, …)` the newest entries are the first to be thrown away.
- **`Z9Core.openModal(id, title, body)`** takes the id first. With the title first, the window opens but cannot be found or closed.
- **Routes with GET**: the router checks the permission of a route only for POST. A GET route has to check it itself.
- **Accounts with few rights**: one check for "nothing else" per feature goes wrong for somebody in two such groups. There is one check for all, in `modules/core/z9_register_rights.py`.
- **Updated agents** on a Mac lose the permission for screen recording and accessibility, and the user has to give it again.

## Other programs and devices

- **DYMO LabelWriter 550 series** has a command language of its own and asks for the printer to be taken before a job. The 450 is different. DYMO publishes a technical reference for both.
- **UniFi**: a key made on the console works for the older interface too. A key made in the cloud does not.
- **Home Assistant, routers and switches** refuse in many ways. Pass on what the device said, and count a change as done only after reading it back.
- **Microsoft Store and WinGet** have people who review. A change can wait for days, and `.github/workflows/winget-release.yml` works only once WinGet knows the package.
