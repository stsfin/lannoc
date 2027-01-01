# Flow schedules and AI Build

A flow can start on a schedule with the **Schedule (Cron)** block. **AI Build** writes a whole flow from a sentence such as "on weekdays at 18:30 run the backup playbook", with the Local AI model or, without one, with a built-in keyword builder.

## Where

- **⚡ Automation → Visual Flow Builder**: the flow builder. **Schedule (Cron)** is in the block list; **🧠 AI Build** opens the prompt box.
- **Settings → Automation & Power → 24/7 Autonomous Flow Scheduler & Approvals**: runs scheduled flows. It is off by default, and nothing runs on a schedule until it is switched on. It also limits each flow to **Max Runs / hr** (3 by default) with a **Cooldown** between runs (300 seconds by default). A trigger during the cooldown is not lost: the flow runs when the cooldown is over, unless the reason, such as an outage, has passed. **Evaluate now** shows what would start, without starting it. Every flow runs on its own, so a slow one holds up no other. A flow that is still running is not started a second time: the new start waits.
- **Settings → Local AI & Copilot**: the model AI Build uses, and the **AI Response Language**.

Flows are kept in `settings.json` under `v41Flows`, the scheduler's settings under `v50Scheduler`. What the triggers remember is in `flow_trigger_state.json`, so a restart of Z9 does not start flows again.

## Schedule format

Standard 5-field cron: `minute hour day-of-month month day-of-week`.

| Written | Meaning |
|---|---|
| `30 18 * * 1-5` | 18:30 Monday to Friday |
| `0 9 * * 6,0` or `0 9 * * SAT,SUN` | 09:00 on weekends |
| `*/15 * * * *` | every 15 minutes |
| `15 6 1 * *` | 06:15 on the 1st of every month |
| `0 0 * * 7` | midnight on Sunday (`0` and `7` are both Sunday) |

Each field takes `*`, a number, a range `a-b`, a list `a,b`, a step `*/n` or `a-b/n`, and day or month names (`MON`, `JAN`). A 6- or 7-field cron with a seconds field first (and a year last), as Quartz and many AI models write it, is read with those fields dropped, and `?` is read as `*`. A schedule that still cannot be read never fires.

Times are the **Z9 server's local time**. The Docker image and `docker-compose.yml` set `TZ=Europe/Helsinki`; change `TZ` for another zone. The scheduler checks every 60 seconds by default (the card's interval, 30 to 3,600 seconds) and catches up on minutes it skipped between checks or during a restart, up to three hours back. A flow or a scheduler that was turned off does not catch up.

Not supported: `L`, `W` and `#` (last day, nearest weekday, "second Monday"). When both day-of-month and day-of-week are set, both must match (standard cron fires when either does).

## How AI Build makes a schedule

1. The model is told the cron format, that times are the user's local 24-hour time exactly as written, and never to convert time zones.
2. Its answer is corrected: a `schedule`, `cronExpression` or `expression` field becomes `cron`, a seconds or year field is dropped.
3. If the prompt states a time of day ("at 7", "18:30", "7:30pm", "klo 6.15") and the model's minute and hour are plain numbers, **the prompt's time is used**. Small models sometimes shift the hour ("18:30" came back as `30 17`). The model's days, months and weekdays are kept, and a stepped hour such as `*/2` is left alone.
4. If the schedule still cannot be read, it is made from the prompt.

When there is no model, the model cannot be reached, or its answer is not a usable flow, the built-in builder makes the flow. The result then shows the source `fallback_disabled`, `fallback_unreachable` or `fallback_invalid_answer` instead of the model's name. The built-in builder reads from the prompt:

- a time of day (08:00 if none is given),
- **weekdays**, **weekends** or a day name, in English or Finnish (`arkisin`, `viikonloppuisin`, `maanantai` …),
- **monthly** (the 1st), **weekly** (Monday), **hourly**, **every N minutes**.

The flow is a draft and turned off. Check every block, fill in what is empty (the device, the plug, the playbook) and then turn it on. An address, a name or an ID stays in the flow only when it is in your description. Read the order of the blocks too: a small model gets it wrong now and then.

## Triggers that watch many things

- *RMM Endpoint Alert* without a chosen endpoint, and *SSL / Cipher Alert*, start one run for each endpoint or certificate. Several at once get their turn one after another, as **Max Runs / hr** and **Cooldown** allow.
- After a start of Z9, endpoints get five minutes to report before they count as offline.

## Failed steps

- A sub-flow with a failed step fails its block in the main flow. If the failed step has a red connection, you planned for it, and the sub-flow counts as done.
- The AI step fails when no model answers. It does not guess.
- *Wait Until Service Recovers* waits until the service runs, for `timeoutSec` seconds at most (60 at first). The endpoint itself looks every 3 seconds. The block fails when the time is over or the endpoint has no service of that name. Without Remote Exec it goes by the check-ins, which name only services that failed.
- A script over SSH or in PowerShell and an Ansible playbook have 3 minutes. *Max runtime* on the block changes that, up to an hour. A block that runs out of time fails, and so does a playbook that ends with an error: the flow waits for its end.
- The smart plug block keeps a Shelly plug off for 2 to 600 seconds, and a plug in Home Assistant for up to 30. *Max runtime* on the block raises that to 600 at most. Z9 has to switch that plug on again itself: if Z9 stops meanwhile, the plug stays off.

## Language of AI answers

AI Build, the executive summary, the incident report, the diff/CVE explainer, the script help and the summaries of terminal sessions answer in:

1. the **AI Response Language** in Settings when it is set to a language;
2. on **Auto (Match UI Language)**, the language the screen is showing when you ask;
3. if the request names none, the display language saved in the settings.

This is the same rule as the Copilot chat. Flow and block names written by the model follow it too. NetBrain does not: its answers are fixed names of device types.

- On *Auto*, everybody gets answers in the language they have the page in.
- Z9 writes the rule itself from *AI Response Language* and sends it along with every question. It is not part of the text under *Role and rules for the AI*, so it stays when you change that text.
- Don't write another language into that text, because the two rules would contradict each other. Wishes such as "keep technical terms in English" are fine.

## Known limits

- Answers depend on the model. A 9b model on a small GPU gave times right once it had the clearer instructions, but sometimes returned broken JSON, which falls back to the built-in builder. Bigger models are to be tested (see [the list of open tests](../TO-TEST.md)).
- The model's wait limits are fixed (90 seconds for AI Build, the AI step and the reports); a slow model falls back to the built-in text.

## Program files

- `modules/automation/z9_flow_scheduler.py`: Starts flows by their triggers: schedules, devices, endpoints, prices and events, with a limit on the runs
- `modules/automation/z9_ai_flow_builder.py`: AI Build: writes a flow from a description, with the local AI or by keywords
