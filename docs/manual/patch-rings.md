# Canary Patch Rings

Roll OS and third-party application updates to a **Pilot** asset group first, verify real command results and endpoint health during a configurable soak window, halt with an alert if anything fails, and promote updates to the **Production** asset group only when the pilot stays healthy.

## Where it is in the UI

- *RMM → Ops & Radars → Canary Patch Rings*

## What it does

- **Starting a rollout**:
  - Pick a **Pilot** asset group and a different **Production** asset group (created under *RMM → Asset Groups & Scheduled Runs*), choose **OS + 3rd-Party**, **OS Updates Only**, or **3rd-Party Apps Only**, and set a soak window (1–168 hours).
  - Requires a fresh Step-Up confirmation, then immediately dispatches OS updates (`install_agent_updates`) and/or allowed third-party app updates (`dispatch_app_patching`) to every online pilot endpoint with remote execution enabled.
- **Pilot health evaluation (automatic & manual)**:
  - The background scheduler evaluates active soaking rollouts periodically, and you can run **Check Health** manually at any time.
  - Checks four real signals on the pilot group:
    1. Dispatched pilot command outcomes (only a command that completed without an error code counts as good; failed, timed-out, cancelled and vanished ones do not).
    2. Dispatched pilot endpoints that have been offline for more than 30 minutes (a restart after an update is no failure).
    3. Stopped watched services on pilot endpoints.
    4. Reported failed patches or critical crash events.
  - **Auto-halt with alert**: if any check fails, the rollout immediately changes to **Halted**, records the exact failure counts, logs an audit entry, and sends a `patch_ring_halted` alert through your configured alert channels (webhooks, Web Push, Android Companion).
  - **Promotion to Production**: once all pilot commands finish cleanly and the soak window ends without failures (or immediately when an operator clicks **Promote** with Step-Up confirmation), Z9 dispatches updates to the Production asset group (idempotently — never double-dispatching an already-promoted rollout).
  - **No pilot updated**: if no pilot endpoint got an update, nothing was tested. The rollout then halts at the end of the soak window, and only **Promote** sends the updates on.
  - Nothing is evaluated or promoted while the **Patching** module is switched off.

## Where the data is kept

- `rmm_patch_rings.json` in the Z9 data folder — stores up to 100 rollouts, their pilot/production dispatch records (`sent_agents`, `command_ids`), and health summaries.
- `rmm_agents.json` — stores the asset groups, queued/completed commands, and audit log entries (`patch_ring_started`, `patch_ring_promoted`, `patch_ring_halted`).

## Limits

- Only online endpoints with **Remote Exec** enabled receive updates when a ring dispatches; offline endpoints are skipped and counted in `skipped`.
- Verified end-to-end with synthetic endpoints, mock command results, health-failure halts, alert callbacks, and production promotion; real-hardware multi-ring rollouts depend on the underlying OS/third-party patch scripts on each platform.

## Program files

- `modules/rmm/z9_patch_rings.py`: Updates in rings: first a few endpoints, then the rest
- `modules/rmm/z9_patch_approval.py`: Rules that approve, hold back or decline the updates of endpoints, and the job that installs the approved ones
