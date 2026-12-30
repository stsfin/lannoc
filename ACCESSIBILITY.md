# Accessibility Statement

**Z9 Control Center** aims to be usable by as many people as possible across desktop browsers, the Windows desktop app, and the Android Companion app.

## What Is Supported Today

- **Themes & contrast**: Built-in Dark and Light themes (plus System theme on Android) designed for readable text and clear status indicators.
- **41 languages including right-to-left (RTL)**: Full UI localization across 41 language packs, including automatic RTL layout support for Arabic (`ar`) and Urdu (`ur`).
- **Keyboard shortcuts & zoom**: The web UI works with browser zoom and standard keyboard navigation across dialogs, tables, and forms.
- **Status indicators beyond color**: Online/offline states, alert severities, and scan badges include text labels or icons alongside color coding.

## Known Limitations

Z9 Control Center is an independent open-source project and has not undergone a formal WCAG 2.1 AA third-party audit. Some areas are known to need improvement:

- The interactive canvas/SVG network topology map and rack diagrams rely heavily on pointer interaction and have limited screen-reader and keyboard-only parity.
- Some dense tables, modals, and live-updating dashboards may still have missing ARIA labels or focus-management gaps.

## Reporting an Accessibility Barrier

If you run into an accessibility issue in the web UI, Windows app, or Android Companion app, please let us know so we can fix it:

- **GitHub Issues:** [Open a bug report](https://github.com/stsfin/lannoc/issues/new?template=bug_report.yml) and mention the screen, browser/OS, and assistive technology (if any) you were using.
- **Email:** `info@z9.fi`
- **Discord:** [Z9 Control Center Discord](https://discord.gg/Cs68Wfebny)
