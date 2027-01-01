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

- **Alerts**: the title of the most common kinds, such as a critical device that went offline, and the note about late delivery. The title of other kinds and the detail line are often still in English.
- **Network report (PDF)**: headings, counters and column titles.
- **Executive report**: headings, cards and column titles. The recommendations in the table are in English.
- **Post-mortems**: headings, the default summary and the checklist.
- **Helpdesk tickets**: the note that a device is back, and the default note when a ticket is closed.

## Limits

- The PDF has only Western European letters. For Bulgarian, Greek, Hindi, Japanese, Korean, Thai and Ukrainian it is written in English. In other languages a few letters lose their accent.
- Names, messages from devices and text that you typed stay as they are.

## Where data is stored

- The texts are in `lang/z9-i18n-<lang>.js`, the chosen language in `uiPreferences.lang` in `settings.json`.

## Program files

- `modules/core/z9_page_text.py`: The texts of pages and reports that the server writes, in the reader's language
- `modules/core/z9_report_files.py`: The network report as a PDF or XML file, without other programs
- `modules/automation/z9_digest.py`: The network digest: the state of the map in numbers and names
- `modules/automation/z9_postmortems.py`: Post-mortems: a report about an outage that is over
- `modules/automation/z9_executive_report.py`: The executive report as a page to print, with a summary by the AI when that is set up
