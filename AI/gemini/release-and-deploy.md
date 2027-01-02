# Release, Branching & Deployment Guardrails

## 1. Branch & Deployment Discipline
- **Default to `dev`**: Always push changes to `origin dev` by default. This runs CI and builds `ghcr.io/stsfin/lannoc:dev` without affecting `:latest`, production, or demo.
- **Never push to `main`, merge `dev` into `main`, tag `v*.*.*`, or publish a GitHub Release** unless the user explicitly instructs a release.
- **Never manually touch production or demo deployments**: Do not SSH into, `kubectl` restart, or manually update production or demo instances unless explicitly instructed — they pull updates automatically from GitHub/Docker.
- **Never add `Co-authored-by` trailers** to commits.
- **Synthetic sample data guard**: Never commit real LAN or public IPs into `topology.json`, `topology-data.js`, or `public-ip-history.json` (`ci.yml` enforces `192.168.50.0/24` and RFC 5737 ranges only).

## 2. PowerShell-Safe UTF-8 Markdown
- **Never** pass Markdown containing backticks (`` ` ``) inside PowerShell double-quoted strings (`"..."` or `@"..."@`) for `git commit`, `git tag`, or GitHub Release notes — PowerShell expands `` `0 ``, `` `a ``, `` `b ``, `` `f ``, `` `v ``, `` `n ``, `` `r ``, `` `t `` into control characters and strips closing backticks.
- Always use a UTF-8 Python script, a file (`git commit -F <file>` / `--notes-file`), or a PowerShell **single-quoted** literal here-string (`@' ... '@`), and verify the resulting text has zero control characters and balanced backticks.

## 3. Automated CI Release Pipelines (Only When Merging `dev` → `main` + Tagging `vX.Y.Z`)
- Do **not** build the Windows installer locally. Pushing `main` + tag `vX.Y.Z` automatically triggers:
  - `docker-release.yml` — Docker images (`ghcr.io/stsfin/lannoc` & Docker Hub).
  - `rust-agent-release.yml` — Linux/Windows/macOS native Rust RMM agents + `SHA256SUMS.txt`.
  - `windows-installer.yml` — `Z9-Setup-X.Y.Z.exe`, smoke tests, and `SHA256SUMS.txt`.
  - `winget-release.yml` — WinGet manifest submission.
  - Microsoft Store MSIX build/submission (when triggered).
- **Version bump locations** (verified by `tests/test_z9_core.py`):
  - `serve_map.py` (`APP_VERSION`), `agent-rust/Cargo.toml` (`version`), `modules/rmm/z9-rmm-agent.py` (`AGENT_VERSION = "X.Y.Z-py"`), `CHANGELOG.md`, `release-notes/vX.Y.Z.md` (`Title: Z9 Control Center vX.Y.Z — ...` on line 1), plus `README.md` and `FEATURES.md` when features change.
- **Prune old Windows installer assets**: Keep the **4 newest** releases' `Z9-Setup-*.exe` / `LAN-NOC-Setup-*.exe` assets and download lines; prune older installer assets (never agent binaries) and their download lines.
- **Monitor post-release CI**: After pushing `main` + `vX.Y.Z`, monitor all triggered GitHub Actions workflows until completion (using timers, not busy-polling), verify every expected asset attached cleanly to the GitHub Release, and immediately flag/fix any failed job.
