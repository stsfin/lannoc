# Flow builder

A flow starts when something happens and then runs its blocks one after another, for example: a device goes offline, wait, ping it, restart its plug, tell you about it.

## Where

- **⚡ Automation → Visual Flow Builder**.
- **Search All** finds a flow by its name and opens it.
- Flows that start by the clock, and the text box that writes a flow for you: [Flow schedules and AI Build](flow-schedules-and-ai-build.md).

## Build a flow

1. Press **＋ New Flow**, or pick one from **Templates…**.
2. Click a block in the **Node Palette** to add it, and drag it to its place. At first the list may leave out blocks whose integration is not set up: **Show All** shows them too.
3. Connect the blocks: each has a connection for success (OK, green) and one for failure (red). Click a connection to remove it.
4. Click a block and fill in its settings under **Inspector & Live Trace**: the device, the script, the SSH key.
5. **▶ Dry-Run** walks through the flow without doing what the action blocks would do. **Live Run** runs it for real, after a question.
6. **Save**. A flow only starts by itself when **Enabled** is ticked and the scheduler is on.

**{ } JSON** shows the same flow as text, to edit, copy or move to another Z9.

## Blocks

| Group | What it holds |
|---|---|
| Triggers | Device offline, high latency, a schedule, spot price, presence, UPS battery low, certificate or cipher alert, inbound webhook, RMM endpoint alert, SNMP trap, Windows event ID |
| Pull & Pipelines | Data from IT Glue, the CMDB or JSM, RMM alerts and open tickets |
| Logic & Checks | IF / ELSE, AND / OR / NOT, maintenance, time of day, wait, ping or port, HTTP status, fields, flap guard, administrator approval, wait until a service recovers |
| Recovery & Scripts | Bash and PowerShell over SSH, Ansible, Semaphore or AWX, RMM scripts and repairs, smart plug, Docker, Proxmox, Wake-on-LAN, webhook, ticket, post-mortem, AI summary, plugin, quarantine list, another flow |
| CMDB (in the same group) | Look up, create and change items of the [CMDB](cmdb.md) |
| Notifications | Routed alert, e-mail, sound or speech |

## Good to know

- **Inbound webhooks**: the card below the canvas gives each flow an address of its own. How to call it: [Public API and webhooks](public-api.md).
- **Device locks**: an action does not touch a device that somebody has locked in the [War Room](war-room-alerts-and-reports.md).
- **Approval**: the flow waits, and goes on when an administrator approves it on the **24/7 Autonomous Flow Scheduler & Approvals** card in *Settings → Automation & Power*.
- What a failed block does to the rest of the flow, and how long scripts may run: [Failed steps](flow-schedules-and-ai-build.md#failed-steps).

- **CMDB blocks**: *CMDB Lookup Item* puts the details of an item into the variables `cmdb.owner`, `cmdb.name` and so on. The blocks after it use them in double curly brackets. It also finds an item by a part of its name, if only one item has it. *CMDB Update Item* needs the whole name, the ID or the address, so that it does not change the wrong one. An empty field stays as it is.

## Where it is kept

- `settings.json` in the data folder: the flows (`v41Flows`).
- The last 40 runs are shown under **Recent Runs**.

## Limits

- 25 flows, each with up to 60 blocks and 120 connections. A flow can call another one, up to 5 deep, and never itself.
- Blocks can't be dragged on a touch screen.
- Only an administrator sees and changes flows.

## Program files

- `modules/automation/z9_flows.py`: The saved flows, the templates and the history of runs
- `modules/automation/z9_flow_engine.py`: Runs a flow block by block
- `modules/automation/z9_flow_blocks.py`: The blocks of a flow, one function for each
- `modules/automation/z9_flow_conditions.py`: Conditions of the flow blocks IF, AND/OR and RMM branch
- `modules/automation/z9_flow_endpoint_blocks.py`: Flow blocks that work on an RMM endpoint: check the disk, clear temp files, restart a service, wait for one, branch on the result
- `modules/automation/z9_flow_scheduler.py`: Starts flows by their triggers: schedules, devices, endpoints, prices and events, with a limit on the runs
- `modules/automation/z9_flow_approvals.py`: Approval gates: a flow waits until an admin says yes or no
- `modules/automation/z9_flow_integrations.py`: Which integrations are set up: the flow builder offers their blocks
- `modules/automation/z9_automation_locks.py`: War room locks for flows and self-healing: nobody is there to answer a question, so a locked device is left alone
- `modules/automation/z9_flow_cmdb_blocks.py`: The blocks that look up, create and change items of the CMDB
