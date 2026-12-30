# Accessibility Statement

**Z9 Control Center** aims to be usable by as many people as possible across desktop browsers, the Windows desktop app, and the Android Companion app.

## What Is Supported Today

- **Themes & contrast**: Several dark and light themes in the web UI, and dark, light or the setting of the phone in the Android app.
- **41 languages including right-to-left (RTL)** in the web UI and the Android app. The layout is mirrored for Arabic (`ar`) and Urdu (`ur`).
- **Keyboard & zoom**: Buttons and forms can be reached with the Tab key, `Esc` closes menus and windows, and there are [shortcuts](README.md#keyboard-shortcuts), such as `Ctrl + K` for the command palette. The browser's zoom works.
- **Status beyond color**: Most states, such as offline devices and alert severities, also have a word or an icon.

## Known Limitations

Z9 Control Center is an independent open-source project and has not undergone a formal WCAG 2.1 AA third-party audit. Some areas are known to need improvement:

- The interactive network map and rack diagrams rely heavily on pointer interaction and have limited screen-reader and keyboard-only parity.
- Some dense tables, modals, and live-updating dashboards may still have missing ARIA labels, and the Tab key can leave an open window for the page behind it.
- On the map, a device that is online is marked only by a green dot.
- Nobody has tested Z9 systematically with a screen reader yet.

## Reporting an Accessibility Barrier

If you run into an accessibility issue in the web UI, Windows app, or Android Companion app, please let us know so we can fix it:

- **GitHub Issues:** [Open a bug report](https://github.com/stsfin/lannoc/issues/new?template=bug_report.yml) and mention the screen, browser/OS, and assistive technology (if any) you were using.
- **Email:** `info@z9.fi`
- **Discord:** [Z9 Control Center Discord](https://discord.gg/Cs68Wfebny)
