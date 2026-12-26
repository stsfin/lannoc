# Reports, Alerts, Post-Mortems & Ticket Notes in Your Language

Alerts, network digests, PDF network reports, printable executive reports, outage post-mortems, and automated helpdesk ticket resolution notes are generated in the user's or customer's language using Z9's 31 language packs.

## How the language is chosen

1. Explicit `lang` parameter on the request (e.g. `/api/v40/exec-report?lang=fi` or `lang` in a post-mortem request).
2. The customer's `lang` field when a `customerId` is linked (e.g. a Swedish customer gets Swedish reports even if the server UI is in Finnish).
3. `reports.lang` in `settings.json` (optional dedicated report language override).
4. `uiPreferences.lang` in `settings.json` (the user's configured UI language).
5. The HTTP `Accept-Language` header, falling back to English (`en`).

## What is localized

- **Alerts & network digests**: alert titles, late-delivery notices, test alerts, and `/api/alerts/digest` summaries.
- **Network reports (PDF)**: report titles, section headings, summary counters, and inventory headers/status labels.
- **Executive report (`/api/v40/exec-report`)**: `<html lang="...">`, title, KPI cards, AI summary heading/disclaimer, and recommendations table headers.
- **Post-mortems (`/api/v49/postmortem/generate`)**: default title, metadata labels, section headings, default outage summary, follow-up checklist, and HTML header cards.
- **Helpdesk ticket notes**: auto-recovery notes (*"The device is back online."*) and default resolution notes.

## Where data is stored

- Translations are read from `lang/lannoc-i18n-<lang>.js` (all 31 languages).
- User UI language: `uiPreferences.lang` in `settings.json`; optional customer language: `lang` on customer records in `v57_enterprise.json`.
