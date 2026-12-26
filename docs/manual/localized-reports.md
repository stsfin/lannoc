# Reports, Alerts and Ticket Notes in Your Language

Z9 writes alerts, reports, post-mortems and its notes on helpdesk tickets in the language of the page.

## How the language is chosen

The first one that is set counts:

1. `lang` in the request, for example `/api/v40/exec-report?lang=fi`.
2. The customer's `lang`, when the report is for one customer. There is no field for it on the page yet.
3. `reports.lang` in `settings.json`. There is no field for it on the page yet.
4. The language last chosen on the page. Everybody who uses the same server shares this one.
5. The language of the browser, for reports opened on the page. Otherwise English.

## What is translated

- **Alerts**: the title, the kind of alert and the note about late delivery. The detail line is often still in English.
- **Network report (PDF)**: headings, counters and column titles.
- **Executive report**: headings, cards and tables.
- **Post-mortems**: headings, the default summary and the checklist.
- **Helpdesk tickets**: the note that a device is back, and the default note when a ticket is closed.

## Limits

- The PDF has only Western European letters. For Bulgarian, Greek, Hindi, Japanese, Korean, Thai and Ukrainian it is written in English. In other languages a few letters lose their accent.
- Names, messages from devices and text that you typed stay as they are.

## Where data is stored

- The texts are in `lang/lannoc-i18n-<lang>.js`, the chosen language in `uiPreferences.lang` in `settings.json`.
