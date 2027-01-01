# Connecting other AIs (MCP)

Lets an AI program such as Claude Code ask Z9 by itself about devices, alerts, tickets and endpoints. It can only read. MCP, the *Model Context Protocol*, is the way AI programs talk to other software.

## Where it is in the UI

- *Settings → Local AI & Copilot → Connection for other AIs (MCP)*: the switch, the address, and the command for Claude Code. It is off at first.
- *Settings → Security & API → API Tokens & Scoped Access*: the token that the AI signs in with.

## Set it up

1. Turn on *Let other AIs connect*.
2. Make an [API token](api-tokens.md) for this AI. **Read-only** is enough. Give each AI its own, so that you can revoke one without the others.
3. Give the AI program the address and the token. For Claude Code, the card shows the whole command; put your token in place of `z9t_…`:

   ```
   claude mcp add --transport http z9 https://your-z9/api/mcp --header "Authorization: Bearer z9t_…"
   ```

   In other programs, choose a server of the type *HTTP* (or *Streamable HTTP*), enter the address, and add the header `Authorization` with the value `Bearer z9t_…`.

Then ask, for example: *Which servers are waiting for updates?* or *What is ticket TKT-1A2B3C about?*

## What an AI can ask

| Tool | What it gives |
| --- | --- |
| `network_summary` | How many devices there are and are online, and the internet connection |
| `list_devices`, `get_device` | Devices of the map, and one of them |
| `list_alerts` | Alerts that Z9 has sent |
| `list_outages` | Outages of devices and of the internet connection |
| `list_tickets`, `get_ticket` | Tickets of the ticket desk, and one of them with its notes |
| `list_endpoints`, `get_endpoint` | Computers and servers with the agent, and one of them with its disks, updates and events |
| `list_hosts` | [TrueNAS hosts](truenas-rmm.md) and [Proxmox nodes](proxmox-hosts.md) |

A list has at most 200 rows, and long texts are cut. The AI can search and ask for less or more.

## What it may see

- The AI sees what its token may see. The role, the customers, the addresses and the expiry date of the token hold here as everywhere else.
- A token that is limited to some customers gives only their tickets, endpoints and hosts. The tools for the map, alerts and outages are missing then, because the map isn't divided by customer.
- If a module is turned off in Z9, its tools answer nothing.
- Passwords, tokens and keys are taken out of every answer.
- Every question is in the audit log as `mcp_question`, with the name of the token.

> [!WARNING]
> What an AI reads is sent to the company that runs it, for example names of customers and the text of tickets. Only an AI that runs on your own computer keeps it there.

Tickets, notes and device names were written by other people. Z9 tells the AI to treat them as data, but an AI can still be misled by such a text. That is one reason why it can only read here. Look at what else the same AI may do on your computer.

## Limits and hardware testing

- **The web versions of Claude, ChatGPT and Gemini** usually ask for a sign-in over OAuth, and for an address with HTTPS that they can reach from the internet. Z9 doesn't offer that sign-in yet. It is on the [roadmap](../ROADMAP.md), on hold for now. Programs that can send a header of their own work.
- There is nothing to change, start or answer over MCP.
- Z9 answers the protocol versions 2026-07-28, 2025-11-25, 2025-06-18 and 2025-03-26.
- Tested with synthetic data and requests written after the specification, not yet with a real AI program. That is in [the list of open tests](../TO-TEST.md).

## Program files

- `modules/integrations/z9_mcp_server.py`: MCP server: lets another AI ask Z9 for devices, alerts, tickets and endpoints
- `modules/security/z9_api_tokens.py`: Scoped multi-API token management: hashed storage, area/customer scopes, expiry, IP allowlists, rate limits, and audit
