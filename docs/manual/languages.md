# Languages and language packs

Z9 Control Center and the Z9 Companion Android app ship with **31 built-in languages**. Every language pack is kept at full key parity with English (`en`) and checked automatically in CI.

## Where in the UI

- **Web UI:** Your name (top right) → *Language & display*
- **Custom word overrides:** *Settings → Customization & Modules → Dynamic Language String Editor (Custom Translations)* (see [Language, colours, branding and device photos](language-theme-and-branding.md))
- **Android Companion:** *Settings → Language* (follows the phone language by default, or pick any of the 31 languages; on Android 13+ also shown in the phone's per-app language settings)

## Supported languages (31)

| Code | Language | Native name | Web pack | Android strings | Script notes |
|---|---|---|---|---|---|
| `en` | English | English | `lang/z9-i18n-en.js` | `values/strings.xml` | Default / base pack |
| `bg` | Bulgarian | Български | `lang/z9-i18n-bg.js` | `values-bg/strings.xml` | Cyrillic |
| `cs` | Czech | Čeština | `lang/z9-i18n-cs.js` | `values-cs/strings.xml` | |
| `da` | Danish | Dansk | `lang/z9-i18n-da.js` | `values-da/strings.xml` | |
| `de` | German | Deutsch | `lang/z9-i18n-de.js` | `values-de/strings.xml` | |
| `el` | Greek | Ελληνικά | `lang/z9-i18n-el.js` | `values-el/strings.xml` | |
| `es` | Spanish | Español | `lang/z9-i18n-es.js` | `values-es/strings.xml` | |
| `et` | Estonian | Eesti | `lang/z9-i18n-et.js` | `values-et/strings.xml` | |
| `fi` | Finnish | Suomi | `lang/z9-i18n-fi.js` | `values-fi/strings.xml` | |
| `fr` | French | Français | `lang/z9-i18n-fr.js` | `values-fr/strings.xml` | |
| `ga` | Irish | Gaeilge | `lang/z9-i18n-ga.js` | `values-ga/strings.xml` | |
| `hi` | Hindi | हिन्दी | `lang/z9-i18n-hi.js` | `values-hi/strings.xml` | Devanagari |
| `hu` | Hungarian | Magyar | `lang/z9-i18n-hu.js` | `values-hu/strings.xml` | |
| `is` | Icelandic | Íslenska | `lang/z9-i18n-is.js` | `values-is/strings.xml` | |
| `it` | Italian | Italiano | `lang/z9-i18n-it.js` | `values-it/strings.xml` | |
| `ja` | Japanese | 日本語 | `lang/z9-i18n-ja.js` | `values-ja/strings.xml` | |
| `ko` | Korean | 한국어 | `lang/z9-i18n-ko.js` | `values-ko/strings.xml` | |
| `lt` | Lithuanian | Lietuvių | `lang/z9-i18n-lt.js` | `values-lt/strings.xml` | |
| `lv` | Latvian | Latviešu | `lang/z9-i18n-lv.js` | `values-lv/strings.xml` | |
| `mt` | Maltese | Malti | `lang/z9-i18n-mt.js` | `values-mt/strings.xml` | |
| `nb` | Norwegian Bokmål | Norsk bokmål | `lang/z9-i18n-nb.js` | `values-nb/strings.xml` | |
| `nl` | Dutch | Nederlands | `lang/z9-i18n-nl.js` | `values-nl/strings.xml` | |
| `pl` | Polish | Polski | `lang/z9-i18n-pl.js` | `values-pl/strings.xml` | |
| `pt` | Portuguese | Português | `lang/z9-i18n-pt.js` | `values-pt/strings.xml` | |
| `sk` | Slovak | Slovenčina | `lang/z9-i18n-sk.js` | `values-sk/strings.xml` | |
| `sl` | Slovenian | Slovenščina | `lang/z9-i18n-sl.js` | `values-sl/strings.xml` | |
| `sq` | Albanian | Shqip | `lang/z9-i18n-sq.js` | `values-sq/strings.xml` | |
| `sr` | Serbian | Srpski | `lang/z9-i18n-sr.js` | `values-b+sr+Latn/strings.xml` | Latin script (`sr-Latn`) |
| `sv` | Swedish | Svenska | `lang/z9-i18n-sv.js` | `values-sv/strings.xml` | |
| `th` | Thai | ไทย | `lang/z9-i18n-th.js` | `values-th/strings.xml` | |
| `uk` | Ukrainian | Українська | `lang/z9-i18n-uk.js` | `values-uk/strings.xml` | Cyrillic |

## Where it is kept

- **Web UI language packs:** `lang/z9-i18n-<code>.js` (loaded on demand when a user picks that language).
- **Android Companion language packs:** `android-app/app/src/main/res/values-<code>/strings.xml` (registered in `android-app/app/src/main/res/xml/locales_config.xml` and `AppLanguage.kt`).
- **Your own text overrides:** `settings.json` (`i18nOverrides`), editable in *Dynamic Language String Editor* and portable via `.lanmap` export/import.

## What is not included yet

- **Not built in:** Chinese (`zh-CN` / `zh-TW`), Arabic, Hebrew, and other right-to-left (RTL) languages are not included yet.
- **Tray menu and restart question of the Windows agent:** English only. The question for consent and the chat during Remote Desktop do use the language of the user's computer (see [Live sessions](live-sessions.md#consent)).
