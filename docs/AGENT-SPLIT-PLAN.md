# Agent split plan

How the agents get split into files with one topic each, and read through on the way. The server and the web page have their own plan: [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md). The agents were left out of it because they are separate programs, which run on other computers and update themselves.

Written 2026-12-27 for v5.38.0. Line counts are from that day; measure again before starting a batch.

## Progress

| Batch | Status |
|---|---|
| 1 Safety net | Done (pushed to `dev`, verified via Python suite + `rust-check.yml` on Linux/Windows/macOS). |
| 2 Security: signatures and certificate pin | Done (pushed to `dev`, verified via Python suite + `rust-check.yml`). |
| 3 `collectors.rs` | Done (pushed to `dev`, verified via Python suite + `rust-check.yml`). |
| 4 `main.rs` | Done (pushed to `dev`, verified via Python suite + `rust-check.yml`). |
| 5 `win_native.rs` and `win_service.rs` | Done (pushed to `dev`, verified via Python suite + `rust-check.yml`). |
| 6 `win_rd.rs` | Done (fixed security/safety issues first, then split into `remote_desktop/windows/`). |
| 7 `mac_rd.rs` | Done (fixed TLS pin & AppleScript escaping first, then split into `remote_desktop/macos/`). |
| 8 Video, WebRTC, companion and files | Done (moved into `remote_desktop/` and `companion/`, deduplicated shared tiles/hash). |
| 9 The two Python agents | Done (fixed Python 3.6 compat & atomic update cleanup, added shared tests for both). |

## 1. Where we are

| Program | What it is for | Size |
|---|---|---|
| Rust agent (`agent-rust/`) | RMM on Windows, macOS and Linux, Remote Desktop, Tech Companion | 12 files, 8,847 lines |
| `modules/rmm/lannoc-rmm-agent.py` | RMM on Linux devices without a native build | 1 file, 702 lines |
| `modules/rmm/lannoc-agent.py` | Network probe for another site, looks only | 1 file, 505 lines |

**Five of the 12 Rust files are over 600 lines**, and they hold three quarters of the code.

| File | Lines | What is mixed in it |
|---|---|---|
| `win_rd.rs` | 1,843 | Screens, picture, tiles, mouse and keyboard, clipboard, chat window, Ctrl+Alt+Del, starting a helper in the user's session |
| `main.rs` | 1,546 | Command line, settings file, enrolling, main loop, scripts, update, uninstall, tray icon, decoy ports, wake port |
| `collectors.rs` | 1,333 | Hardware, disks, users, packages, updates, event log and restart checks, for three systems in one file |
| `mac_rd.rs` | 1,049 | Permissions, screens, picture, keyboard, consent, and the helper as one function of about 470 lines |
| `win_native.rs` | 669 | Registry, hardware, users, services, software |

**Nothing runs the tests.** The Rust files have 7 tests in 4 files, but `rust-check.yml` only runs `cargo check`, which compiles and runs nothing. `security.rs` (signatures) and `tls_pin.rs` (certificate pin) have no test at all.

**Some Python tests read the Rust source.** `test_agent_builtin_scripts.py`, `test_mac_agent.py` and `test_rmm_agent_removal.py` look for text in `main.rs`, `collectors.rs` and `mac_rd.rs`. They have to follow every move.

## 2. The Python agents stay one file each

- *Why*: the server hands out one file, and the installers and the self-update compare one SHA-256 with it. An agent of several files could be half updated.
- They have 505 and 702 lines, under the limit of 1,000 for Python in [MODULE-LAYOUT.md](MODULE-LAYOUT.md).
- Both have their own code for the certificate pin and for updating. That stays doubled, but one test has to try both with the same cases.
- So batch 9 reads them through, tests them and fixes them. It does not split them.

## 3. Target layout of the Rust agent

One program and one binary, as now. Only the source moves.

| Folder in `agent-rust/src/` | What goes there |
|---|---|
| `main.rs` | Command line and start only |
| `agent/` | Settings file, enrolling, main loop, signed scripts, built-in scans, update, uninstall, wake port, decoy ports |
| `security/` | Signatures, protection against replays, certificate pin |
| `telemetry/` | One file per topic. Where the systems differ, one file per system |
| `windows/` | Service, registry, tray icon, starting something in the user's session |
| `remote_desktop/` | What all systems share: messages, video, WebRTC. Below it `windows/` and `macos/`: screens, picture, input, clipboard, consent |
| `companion/` | The local server of the Tech Companion, and the file helper |

- Files are named by topic, never by phase or version. The aim is at most 600 lines.
- `agent-rust/scripts/` stays where it is: `packaging/gen_agent_scripts.py` writes it from the server's copies. `main.rs` builds the scripts in with `include_str!`, so that path changes when the scans move.

## 4. Rules for every batch

- **Read first.** Every line of a file is read before it moves. Bugs found are fixed in commits of their own, before the move.
- **No behaviour changes inside a move.** No command, option, message, file path, service name or registry key changes. Installed agents and older servers depend on them.
- **Old and new have to understand each other.** A new agent works with the server version before it, and an old agent with the new server.
- **An agent that does not start can't repair itself.** So before a release, each system takes the update from the last released agent and reports in afterwards.
- **Tried on real systems.** Windows, macOS and Linux (x86_64 and ARM), as a service and not only from the command line. What was not tried is written down.
- Synthetic data for the tests, in both directions: what the agent sends, and what it is told to do.
- Every batch is noted here with what moved, what was fixed, how it was checked and what was not tried.

## 5. The batches

- [x] *Batch 1, safety net*
  - `cargo test --all-targets`, `cargo clippy --all-targets`, and debug binary size reporting added for Linux, Windows (plus ARM64 check), and macOS in `.github/workflows/rust-check.yml`.
  - CLI command/option/help snapshot saved in `agent-rust/cli_inventory.txt` and verified by `cli_inventory_matches_snapshot` in `agent-rust/src/main.rs` plus `tests/test_agent_safety_net.py`.
  - Synthetic RFC 5737 telemetry report fixtures for Windows, macOS, and Linux saved under `tests/fixtures/agent_report_{windows,macos,linux}.json`; `tests/test_agent_safety_net.py` checks every field name/type against `struct TelemetryReport` and verifies the live server accepts and stores all three via `POST /api/v56/rmm-agent/telemetry`, while `telemetry_report_serializes_all_expected_fields` in `agent-rust/src/collectors.rs` checks Rust serialization.
  - Shared `tests/_rust_src.py` helper updated `test_agent_builtin_scripts.py`, `test_mac_agent.py`, and `test_rmm_agent_removal.py` to search all `agent-rust/src/**/*.rs` files instead of hardcoded filenames.
  - *Not tried locally*: `cargo test` / `cargo clippy` (no local Rust toolchain on this Windows host — verified via GitHub Actions `rust-check.yml`).
- [x] *Batch 2, security* (`security.rs` 246, `tls_pin.rs` 143 → `agent-rust/src/security/{mod,signatures,tls_pin}.rs`)
  - Moved `security.rs` and `tls_pin.rs` into `agent-rust/src/security/` (`pub use security::tls_pin;` kept in `main.rs` so existing callers keep working cleanly).
  - Fixed two small gaps found while reading: `signatures.rs` now rejects empty nonces (`p.nonce.trim().is_empty()`, matching the Python agent), and `main.rs` now logs rejected `verify_uninstall` directives to stderr.
  - Added Rust unit tests in `security/signatures.rs` (valid/invalid HMAC-SHA256 & Ed25519, missing Ed25519 when pinned, tampered payload, expired, excessive TTL, empty nonce, replay, wrong `agent_id`, `verify_update`, `verify_uninstall`) and `security/tls_pin.rs` (v1 & v3 DER SPKI extraction, malformed DER safety, `PinVerifier` cert/SPKI match & mismatch).
  - Added `tests/test_agent_security.py` covering the same `ReplayGuard` and cert/SPKI pin cases across both Python agents (`lannoc-rmm-agent.py` and `lannoc-agent.py`), plus an end-to-end `LiveServerCase` test confirming that a refused command (`exit_code: -2` + rejection reason) reaches the server and is returned to the operator via `GET /api/v56/rmm-agent/commands/history`.
  - *Not tried locally*: `cargo test` on the new Rust security unit tests (verified via GitHub Actions `rust-check.yml`).
- [x] *Batch 3, `collectors.rs`* into `agent-rust/src/telemetry/`
  - Split `collectors.rs` (1,401 lines) with zero behavior changes into 9 focused files under `agent-rust/src/telemetry/`: `mod.rs` (types, `collect_telemetry`, package managers, `run_capture`, `has_bin`), `disks.rs`, `hardware.rs` (SMBIOS/DMI/ioreg + macOS local warranty), `users.rs`, `updates.rs` (background update-scan cache), `reboot.rs`, `linux.rs`, `windows.rs` (services, Event Log, Windows Update, AV/BitLocker), and `macos.rs`.
  - Added Rust unit tests for `mount_key` (`disks.rs`), `clean_hw_str` & `classify_form_factor` (`hardware.rs`), and `is_service_account` (`users.rs`), while preserving `telemetry_contract_tests` and `event_log_tests`.
  - Re-exported `use telemetry as collectors;` in `main.rs` so existing callers remain clean.
  - *Not tried locally*: `cargo test` / `cargo clippy` across all 3 OS targets (verified via GitHub Actions `rust-check.yml`).
- [x] *Batch 4, `main.rs`* into `agent-rust/src/agent/` and `agent-rust/src/windows/`
  - Split `main.rs` (1,587 lines → 278 lines, CLI & dispatch only, zero behavior changes) into:
    - `agent-rust/src/agent/{mod,config,decoys,wake,scans,scripts,update,uninstall,enroll,loop_run}.rs` (updated `include_str!` paths in `scans.rs` to `../../scripts/...`).
    - `agent-rust/src/windows/{mod,tray}.rs` (updated `TRAY_ICON_ICO` `include_bytes!` path to `../../../lannoc-agent.ico`).
  - *Not tried locally*: `cargo test` / `cargo clippy` across all 3 OS targets (verified via GitHub Actions `rust-check.yml`).
- [x] *Batch 5, `win_native.rs` and `win_service.rs`* into `agent-rust/src/telemetry/` and `agent-rust/src/windows/`
  - Split `win_native.rs` (669 lines) into `agent-rust/src/windows/registry.rs` (registry/SafeBoot/Safe Mode/installed software) and `agent-rust/src/telemetry/win_native.rs` (SMBIOS/PowerStatus, WTS/NetUserEnum users, SCM stopped auto services); moved `win_service.rs` (477 lines) into `agent-rust/src/windows/service.rs`.
  - Added `// SAFETY:` comments on every `unsafe` block and fixed 4 safety/buffer issues found during the read-through:
    1. `collect_stopped_auto_services_native()`: switched `buf` and `cfg_buf` from `Vec<u8>` to 8-byte-aligned `Vec<u64>` and bounds-checked `count` against `buf_bytes / size_of::<EnumServiceStatusProcessW>()` and `cfg_bytes >= size_of::<QueryServiceConfigWStruct>()`.
    2. `reg_read_sz` / `reg_read_hkey_sz`: clamped the second `RegQueryValueExW` returned byte count to `buf.len()` before decoding UTF-16.
    3. `RegEnumKeyExW` loops in `scan_uninstall_hive` and `collect_installed_software_native`: clamped `nlen` to `name_buf.len()` / `sid_buf.len()`.
    4. `SingleInstance::acquire` (`windows/service.rs`): closed the Win32 mutex handle `h` before returning `None` on timeout or stop (previously leaked the handle).
  - *Not tried locally*: Windows `cargo test` / `cargo clippy` (verified via GitHub Actions `rust-check.yml`) and real Windows service migration.
- [x] *Batch 6, `win_rd.rs`* into `remote_desktop/windows/`
  - Security & safety fixes committed first (`04ee049c`), before the move:
    1. Explicit `app_name` (`exe_w.as_ptr()`) passed to `CreateProcessAsUserW` and `CreateProcessW` when spawning the SYSTEM helper, preventing unquoted-path / binary-hijack attacks.
    2. Pointer-aligned `Vec<usize>` for `PROC_THREAD_ATTRIBUTE_LIST` in `spawn_under_winlogon`.
    3. Proper Windows `CommandLineToArgvW` quoting (`quote_win_arg`, with unit tests) for the `session_moved()` handover command line (including quoting `--session-id` and escaping trailing backslashes/quotes).
    4. Resolved `powershell.exe` (chat popup) and `tscon.exe` (session switch) via `%SystemRoot%\System32\...` instead of `PATH`, and added `CREATE_NO_WINDOW` to `tscon.exe`.
    5. Clamped `GetUserNameW` length in `running_as_system()`, guarded `ow <= 0 || oh <= 0` in `capture_rgb()`, freed `sas.dll` with `FreeLibrary` after `SendSAS`, notified `input_wake_in` on `fails > 10`, and added `// SAFETY:` comments on all `unsafe` blocks.
  - Split `win_rd.rs` (1,867 lines) into `agent-rust/src/remote_desktop/mod.rs` and `agent-rust/src/remote_desktop/windows/{mod,ffi,capture,input,chat,spawn}.rs` (all under 420 lines).
  - Updated `docs/manual/live-sessions.md` to accurately note that the consent dialog and chat title follow the operator's language while the chat buttons remain in English.
  - *Not tried locally*: Windows `cargo test` / `cargo clippy` (verified via GitHub Actions `rust-check.yml`) and live Windows Remote Desktop / SYSTEM session handover.
- [x] *Batch 7, `mac_rd.rs`* into `remote_desktop/macos/`
  - Fixes committed first (`8af59d7d`), before the move:
    1. Switched macOS Live Support Chat replies from `reqwest::blocking::Client::new()` to `crate::tls_pin::server_client_builder()` so replies work with self-signed/Private CA servers and never bypass TLS certificate pinning.
    2. Used `/usr/bin/osascript` for chat dialogs and added `escape_applescript_str` (with unit tests) to safely escape `\`, `"`, `\r`, `\n`, and `\0`.
    3. Guarded `ow == 0 || oh == 0` in `capture_rgb()` and notified `input_wake_in` when `input_thread` exits on `fails > 10`.
  - Split `mac_rd.rs` (1,073 lines) into `agent-rust/src/remote_desktop/macos/{mod,ffi,permissions,capture,input,consent}.rs`.
  - *Not tried locally*: macOS `cargo test` / `cargo clippy` (verified via GitHub Actions `rust-check.yml`) and live macOS Screen Recording / Accessibility permissions & consent dialogs on a real Mac.
- [x] *Batch 8, video, WebRTC, companion and files*
  - Moved `video_enc.rs` → `agent-rust/src/remote_desktop/video_enc.rs`, `rd_webrtc.rs` → `agent-rust/src/remote_desktop/webrtc.rs`, `companion.rs` → `agent-rust/src/companion/server.rs`, and `fs_helper.rs` → `agent-rust/src/companion/fs_helper.rs` (with `companion/mod.rs` re-exporting the public API).
  - Deduplicated `quality_profile`, `frame_hash`, and `encode_dirty_tiles` shared between `remote_desktop/windows/capture.rs` and `remote_desktop/macos/capture.rs` into `agent-rust/src/remote_desktop/tiles.rs` with unit tests.
  - Fixed off-by-one trailing NAL check (`i + 3 < buf.len()`) in `h264_has_idr` / `h264_has_vcl` and added unit tests in `remote_desktop/video_enc.rs`.
  - *Not tried locally*: `cargo test` / `cargo clippy` across all 3 OS targets (verified via GitHub Actions `rust-check.yml`).
- [x] *Batch 9, the two Python agents*
  - Read through `modules/rmm/lannoc-rmm-agent.py` (Python 3.6+) and `modules/rmm/lannoc-agent.py` (Python 3.8+) in place (not split, per Section 2).
  - Fixed 3 issues found during the read-through:
    1. `lannoc-rmm-agent.py` `_reboot_pending()` used `subprocess.run(..., capture_output=True)`, which requires Python 3.7+ despite promising Python 3.6+; switched to `stdout=subprocess.PIPE, stderr=subprocess.PIPE`.
    2. `lannoc-rmm-agent.py` `self_update()` now syntax-checks with `compile(...)`, uses atomic `os.replace(...)`, and cleans up the temp file on any write/replace failure.
    3. `lannoc-agent.py` `_maybe_self_update()` now cleans up `.py.new` if writing or `os.replace(...)` fails mid-update.
  - Added shared test suite `tests/test_agent_python_updates.py` exercising both Python agents on the same cases: certificate & SPKI pin verification, wrong-SHA-256 update rejection, mid-transfer truncated download & failed `os.replace` cleanup, valid atomic self-update + idempotency, and AST version-floor compatibility checks (3.6 / 3.8).
  - *Not tried locally*: running directly under real Python 3.6 / 3.8 interpreters (host has Python 3.12; compatibility verified via AST/API floor checks).

## 6. What can go wrong

- *Only one system compiles*: code for macOS is not even read by the compiler on Windows. A move is done when all three have built it.
- *Rights*: the service runs as SYSTEM or root. A file or pipe that a user can write to is a way in.
- *Updates*: the agent replaces its own program while it runs, and each system does that in its own way.
- *Remote Desktop*: it depends on the session, on the lock screen and on the graphics card. A test on a virtual machine does not prove it for a laptop.

## 7. Not part of this plan

- New features for the agents. They go to [ROADMAP.md](ROADMAP.md).
- The server's side of RMM, which is split already.
- The Android app (`android-app/`).

## 8. Order and size

| Batch | Size |
|---|---|
| 1 Safety net | small to medium |
| 2 Security | small |
| 3 `collectors.rs` | medium |
| 4 `main.rs` | medium to large |
| 5 `win_native.rs` and `win_service.rs` | medium |
| 6 `win_rd.rs` | large |
| 7 `mac_rd.rs` | medium to large |
| 8 Video, WebRTC, companion and files | medium |
| 9 The two Python agents | small to medium |

Batches 1 and 2 are worth doing even if the rest waits: they put tests on the code that decides whether a command may run.
