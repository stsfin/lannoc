# Compliance and audit pack

One ZIP file with the state of the network, for an audit or to hand over to a customer.

## Where in the UI

- *Tools → NOC Utilities → Compliance & MSP Audit Pack*
- The map tools and the [report library](war-room-alerts-and-reports.md)

The download starts at once.

## What is in it

The file is called `Z9-Compliance-Pack-<date>.zip`.

| File | Contents |
|---|---|
| `compliance-summary.html` | A page to print: grade, backups by the 3-2-1 rule, ARP findings, drift, and six checks named after ISO 27001 and NIS2, each *PASS* or *REVIEW* |
| `assets.csv` | The [asset register](asset-register.md) |
| `topology.json` | The whole map |
| `ssl-watchtower.json` | Watched certificates |
| `backup-audit.json` | State of the backups |
| `incidents-and-runbooks.json` | Incidents and runbooks |
| `config-drift.json` | Changes in the configuration of devices |

## Who can use it

An administrator, or a program with an API key. The pack holds the addresses and names of the whole network: send it only to people who may know them.

## What is not supported

- It is no certification. The checks look at what Z9 knows, and an auditor decides what counts.
- The summary page is in English, whatever the language of Z9.
- It always covers the whole map, not one customer or site.

## Program files

- `modules/security/z9_compliance_pack.py`: The compliance pack: one ZIP with the evidence for ISO 27001 and NIS2
- `modules/security/z9_compliance_log.py`: The audit log: a changed or removed line shows
