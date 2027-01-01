# Graceful Shutdown Sequences (UPS Playbooks)

## Where in the UI

- *⚡ Automation → WoL & Boot Sequences → Graceful Shutdown Sequencer (UPS Playbook)*

## What it does today

- **Create & edit sequences on the page**: Define ordered shutdown steps (SSH command or HTTP webhook) with per-step label, host, SSH user, SSH key, custom command (default `sudo shutdown -h now`), and wait time in seconds (`0`–`600`) before each step runs.
- **Edit saved sequences**: Click **Edit** on any saved sequence to load its name, UPS trigger settings, and ordered steps into the editor, change commands or wait times, reorder steps with `↑` / `↓`, add or remove steps, and save back to the same sequence without losing its last-run history or redacted webhook URL tokens.
- **Dry-Run & live execution**: Click **Dry-Run** to preview the ordered steps and commands without contacting any host. Click `⏻` (after confirmation) to execute the sequence live in the background; live progress is shown under the sequence. On Windows OpenSSH hosts without `bash`, SSH steps automatically retry via PowerShell.
- **Automatic NUT UPS trigger**: Optionally arm a sequence to run automatically once per outage when a NUT UPS server reports on-battery (`OB`) and low battery (`LB`) or charge at or below the configured percentage threshold. It re-arms only after the UPS returns to mains power.

## Where data is stored

- Saved sequences, last-run logs, and UPS check state: `v45_shutdown_seqs.json` in the data directory.
- Webhook URL query tokens/secrets are redacted when listed via the API and preserved on save if left unchanged.

## Limits & untested paths

- Automated tests verify SSH execution, Windows PowerShell fallback, webhook secret preservation, NUT UPS triggering, and editing saved sequences against synthetic/mocked hosts and UPS responses — not yet against a real NUT UPS and live hosts.

## Program files

- `modules/automation/z9_shutdown_seq.py`: Shutdown sequences: switch hosts off one after another over SSH or a webhook, by hand or when a UPS runs low
- `modules/integrations/z9_ups.py`: Reads UPSes (SNMP, apcupsd, NUT), and knows what hangs on which
