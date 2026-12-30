# Contributing to Z9 Control Center

Thanks for taking an interest in **Z9 Control Center** (`stsfin/lannoc`)! Bug reports, translations, documentation fixes, and pull requests are all welcome.

## Ways to Contribute

- **Report bugs or request features** using the [GitHub Issue templates](https://github.com/stsfin/lannoc/issues/new/choose).
- **Ask questions or share ideas** on the [Z9 Control Center Discord](https://discord.gg/Cs68Wfebny).
- **Improve translations** in `lang/z9-i18n-*.js` (see [Languages and language packs](docs/manual/languages.md)). AI translated most of them, so corrections by native speakers are especially welcome.
- **Submit code or documentation** via a Pull Request targeting the `dev` branch.

## Branching Workflow

- **`dev`** is the active integration branch — **target all Pull Requests to `dev`**, not `main`.
- **`main`** holds released versions and triggers automated Docker, Windows installer/MSIX, Rust agent, and WinGet releases on `v*.*.*` tags.

## Local Setup & Running Tests

Requirements: Python 3.12, the version that the tests and the Docker image use. The server needs only the standard library, so there is nothing to install.

```bash
git clone https://github.com/stsfin/lannoc.git
cd lannoc
git checkout dev

# Run the full test suite (Linux / macOS)
python3 tests/run_all.py

# Run the full test suite (Windows)
py -3 tests/run_all.py
```

The full test suite must pass (`ALL TESTS PASSED`) before a PR can be merged. [How to test](docs/TESTING-GUIDE.md) explains the details, and [the module layout](docs/MODULE-LAYOUT.md) says where a new file goes.

## Guidelines for Pull Requests

1. **Test against realistic synthetic data** — never commit real LAN or public IP addresses, hostnames, MACs, credentials, or secrets. Use RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and names such as `example.com` or `Synthetic NAS` for examples and tests.
2. **Keep inventories up to date**:
   - Added or changed HTTP routes → run `python3 tests/route_inventory.py --update` and `python3 scripts/generate_api_reference.py`.
   - Added or changed UI cards, controls, or saved settings → run `python3 tests/page_inventory.py --update`.
3. **41-language i18n parity**:
   - Do not hardcode user-visible strings in the UI; add keys to `lang/z9-i18n-en.js` and all other `lang/z9-i18n-*.js` packs, translated.
   - Serbian (`lang/z9-i18n-sr.js`) uses Latin script only; only Bulgarian (`bg`) and Ukrainian (`uk`) use Cyrillic.
   - Verify with `python3 -m unittest test_lang_pack_encoding test_i18n_parity test_i18n_server_text` inside `tests/`.
4. **Docs & Changelog**:
   - New or changed user-facing features should update `docs/manual/` and add a plain-language entry under `## [Unreleased]` in `CHANGELOG.md` (see `docs/CHANGELOG-GUIDE.md`).
5. **Security**:
   - Do not open public issues for security vulnerabilities — follow [SECURITY.md](SECURITY.md).

## Code of Conduct

All participation is governed by our [Code of Conduct](CODE_OF_CONDUCT.md).
