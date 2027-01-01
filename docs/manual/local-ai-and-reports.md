# Local AI, Copilot & AI Reports

Connect a local Ollama or OpenAI-compatible model (such as Open WebUI, vLLM, or llama.cpp) for advisory chat, natural-language map filtering, executive narratives, incident write-ups, post-mortems, and config/CVE explanations. (For AI Build in Automation Flows, see [Flow schedules and AI Build](flow-schedules-and-ai-build.md).)

## Where it is in the UI

- *Settings → Local AI & Copilot* — **Local AI / Ollama Z9 Copilot** (provider, base URL, model, API key, role and rules, how the AI writes to customers, seconds to wait, and response language), **Deeper Local AI Features**, with the switches for reports, flows, Web Terminal sessions and tickets, and **Edge NPU sidecar** for [NetBrain](health-advisor-and-outages.md#netbrain).
- *Settings → Local AI & Copilot* — **Connection for other AIs (MCP)**: lets AI programs outside Z9 read from it. See [Connecting other AIs](mcp-server.md).
- **Z9 Copilot Chat**: *Map → Map tools → Local AI / Ollama Z9 Copilot*, *Tools → NOC Utilities → Local AI / Ollama Z9 Copilot*, or *Open Copilot* on the AI settings card.
- **Natural-Language Map Filter**: *Tools → NOC Utilities → Natural-Language Map Filter*.
- **Ask Z9**: Ctrl+K, see [Ask Z9](ask-z9.md).
- **AI Executive NOC Narrative**: *Stats → AI Executive NOC Narrative*.
- **AI Incident Write-Up, Explainer & Post-Mortems**: *Audit → AI Incident Write-Up & Report Author*, *Audit → AI Config-Drift & CVE Explainer*, and *Audit → Automated Incident Post-Mortem Generator*.

## What it does

- **Local AI Client**:
  - Supports `ollama` (`/api/chat`, `/api/tags`, with `/ollama/api/...` fallback for Open WebUI) and `openai` (`/v1/chat/completions`, `/v1/models`, with `/api/v1/...` fallback).
  - Supports `${ENV:VAR}` secret references for the API key; masks saved keys on read, and asks for the key again if the base URL changes to another host.
  - Disables slow thinking mode (`think: false` / `reasoning_effort: "none"`) with automatic retry if the server rejects those fields, and auto-scales timeouts by model size tag (`<=4b` 60 s, `>=12b` 150 s, `>=30b` 240 s; default 90–180 s). The Copilot chat waits up to 180 s. *Seconds to wait for an answer* in the settings replaces all of these, from 10 to 600 s. Two features keep a shorter limit of their own: [Ask Z9](ask-z9.md) at most 45 s, and [NetBrain](health-advisor-and-outages.md#netbrain) 12 s.
  - *Role and rules for the AI* goes along with the chat, flows, reports, script help, NetBrain and the summaries of tickets, up to 4,000 characters. *Back to the standard text* puts Z9's own text into the field. It counts once you click *Save*.
  - *How the AI writes to customers* is for the [writing help in tickets](tickets-by-email.md#ai-help), up to 2,000 characters: the name of your company, a formal or informal tone, and words to use or avoid. A standard list of rules is there at first: tone, plain words, no invented facts, no blame, and no passwords or internal remarks. Add the name of your company to it. A button brings the standard text back.
  - Answers in the configured *AI Response Language* (`auto` follows the active UI language across all 41 languages).
  - Optional *Write an AI summary when a Web Terminal session ends* sends the ended terminal transcript to the model (typed passwords are masked, command output is not).
- **Z9 Copilot Chat**:
  - Advisory chat modal with 3 quick-prompt chips (*Offline & Alerts*, *Open Ports Audit*, *Recent Events*) and an 8-message sliding context window.
  - When *Attach live topology, open ports & recent events context* is on, injects live device counts, up to 20 offline devices, up to 25 devices with open ports, the last 12 events from `history.json`, proxy route counts, and watchdog counts.
- **Natural-Language Map Filter**:
  - Works **without AI** via deterministic keyword and filter matching (online/offline in English and Finnish, `vlan <N>`, IPv4 addresses, device types, labels, vendors, rooms, sites, notes, MACs). If Local AI is enabled and devices match, adds a 1-sentence summary (it waits up to 12 s for smaller models, and up to 150 or 240 s for large ones) and highlights matching nodes on the map.
- **AI Reports, Explainer & Post-Mortems**:
  - **Executive Summary** (`Stats`): generates a 3-section narrative from live device counts, up to 8 offline names, and estimated rack watts; falls back to plain counts with up to 20 offline names if AI is off or unreachable.
  - **Incident Report** (`Audit`): combines 30-day SLA impact, up to 10 direct neighbors, and up to 12 device events from the last 24 hours into a Markdown/printable HTML report (with *Push to Ticket*). Falls back to a structured template if AI is off.
  - **Config-Drift & CVE Explainer** (`Audit`): explains up to 4,000 characters of pasted diff or CVE text. Requires a reachable Local AI (no offline fallback).
  - **Automated Post-Mortem Generator** (`Audit`): builds and saves up to 30 Markdown/HTML post-mortems with 1-hop neighbors, last 10 device events, 30-day SLA impact, and an optional 3-bullet Local AI root-cause section. Individual entries can be deleted with confirmation, and a notice appears when the 30-entry limit is reached.
- **Tickets**: a summary of each ticket, help with writing, and better titles. See [Tickets by email, and AI help in tickets](tickets-by-email.md#ai-help).

## Where the data is kept

- `v45_ai_copilot.json` in the data folder — Local AI provider, URL, model, API key, system prompt, response language, and options.
- `v49_postmortems.json` in the data folder — up to 30 saved post-mortems.
- `settings.json` — `v51AiOpts` (switches for executive reports, flow triage and the tools in tickets).
- Copilot chat history is kept in browser memory only and clears on page reload. Executive summaries and v51 incident reports are not saved to disk.

## Permissions

- Reading AI settings and listing post-mortems requires sign-in.
- Saving AI settings, listing models, chatting with Copilot, running the map filter, generating reports/explanations, and generating post-mortems require an administrator (an account with the right `settings:write`). No step-up confirmation is required.
- Post-mortem routes are gated by the `audit` module switch.

## Limits and what is not supported

- **Read-only / advisory**: Copilot cannot run commands, change settings, or modify the map.
- **1-hop post-mortem neighbors**: The post-mortem generator lists direct 1-hop neighbors (up to 12), not multi-hop downstream trees.
- **CVE/Diff Explainer needs live AI**: Returns an error if Local AI is disabled or unreachable.
- **Larger GPU models**: Prompt and language quality on larger Ollama/OpenAI-compatible models still needs additional real-hardware testing.

## Program files

- `modules/core/z9_local_ai.py`: The local AI model: one way to ask it, for the chat, the flows, the reports, the script help and NetBrain
- `modules/core/z9_ai_chat.py`: The chat with the local AI, with what it is told about the network
- `modules/automation/z9_ai_reports.py`: Texts from the local AI: the executive summary, the incident report, the triage step of a flow, and explanations of a change or a CVE
- `modules/rmm/z9_rmm_ai_script.py`: The AI script assistant: drafts a script from a description, or explains one
- `modules/automation/z9_executive_report.py`: The executive report as a page to print, with a summary by the AI when that is set up
- `modules/rmm/z9_ticket_ai.py`: The local AI in the ticket desk: a summary of a ticket, help with writing a reply, and a better title
