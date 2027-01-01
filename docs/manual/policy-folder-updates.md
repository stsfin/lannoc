# Updates planned by a policy folder

A policy folder can install updates on its endpoints at a fixed time, so you don't need a schedule for each computer.

## Where

**RMM → Policies & PSA → Policy Folders.** In the form of a folder:

- **Updates**: *as the parent folder*, *not by this folder*, *every day*, or a day of the week.
- **Time by the server's clock**: when the updates start. It is the time of the Z9 server, not of the endpoint.
- **Restart when the updates need it**: without the tick, a computer waits for its next restart.

Changing the times also needs the right to run scripts, because Z9 then starts updates by itself.

## How it works

- A folder without a choice of its own takes the plan of the folder above it. *Not by this folder* ends that for the folder and what is below it.
- Z9 sends the updates to every endpoint of the folder that allows *Remote Exec*. One that is offline gets them if it comes back within an hour. After that it waits for the next time.
- If the Z9 server itself was off at the planned time, it sends the updates up to an hour late. After that it waits for the next time.
- Drivers, firmware, previews and new versions of Windows are left out, and so are updates that you blocked for an endpoint.
- The list of folders shows when the last updates were sent. *Upcoming runs* of an endpoint shows the next time, marked *policy folder*.

Folders saved in an older version had a plan that no agent used. It does nothing. Choose the day and the time again.

## What is stored

The plan is saved with the folder in `rmm_policies.json`, together with the time of the last run.

## Program files

- `modules/rmm/z9_policies.py`: The tree of policy folders, and what a folder inherits
- `modules/rmm/z9_policy_updates.py`: Updates planned by a policy folder: the server sends them to the endpoints of the folder when the time has come
- `modules/rmm/z9_rmm_rolling_runs.py`: One endpoint after the other: the next one starts when the one before is done and has come back
