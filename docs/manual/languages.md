# Languages and language packs

Z9 Control Center and the Z9 Companion Android app ship with **41 built-in languages**. Every language pack is kept at full key parity with English (`en`) and checked automatically in CI.

## Where in the UI

- **Web UI:** Your name (top right) → *Language & display*
- **Custom word overrides:** *Settings → Customization & Modules → Dynamic Language String Editor (Custom Translations)* (see [Language, colours, branding and device photos](language-theme-and-branding.md))
- **Android Companion:** *Settings → Language* (follows the phone language by default, or pick any of the 41 languages; on Android 13+ also shown in the phone's per-app language settings)

## Supported languages (41)

| Code | Language | Native name | Web pack | Android strings | Script notes |
|---|---|---|---|---|---|
| `en` | English | English | `lang/z9-i18n-en.js` | `values/strings.xml` | Default / base pack |
| `ar` | Arabic | العربية | `lang/z9-i18n-ar.js` | `values-ar/strings.xml` | Right to left |
| `bg` | Bulgarian | Български | `lang/z9-i18n-bg.js` | `values-bg/strings.xml` | Cyrillic |
| `cs` | Czech | Čeština | `lang/z9-i18n-cs.js` | `values-cs/strings.xml` | |
| `da` | Danish | Dansk | `lang/z9-i18n-da.js` | `values-da/strings.xml` | |
| `de` | German | Deutsch | `lang/z9-i18n-de.js` | `values-de/strings.xml` | |
| `el` | Greek | Ελληνικά | `lang/z9-i18n-el.js` | `values-el/strings.xml` | |
| `es` | Spanish | Español | `lang/z9-i18n-es.js` | `values-es/strings.xml` | |
| `et` | Estonian | Eesti | `lang/z9-i18n-et.js` | `values-et/strings.xml` | |
| `fi` | Finnish | Suomi | `lang/z9-i18n-fi.js` | `values-fi/strings.xml` | |
| `fil` | Filipino | Filipino | `lang/z9-i18n-fil.js` | `values-b+fil/strings.xml` | Many technical words stay in English, as usual there |
| `fr` | French | Français | `lang/z9-i18n-fr.js` | `values-fr/strings.xml` | |
| `ga` | Irish | Gaeilge | `lang/z9-i18n-ga.js` | `values-ga/strings.xml` | |
| `hi` | Hindi | हिन्दी | `lang/z9-i18n-hi.js` | `values-hi/strings.xml` | Devanagari |
| `hr` | Croatian | Hrvatski | `lang/z9-i18n-hr.js` | `values-hr/strings.xml` | |
| `hu` | Hungarian | Magyar | `lang/z9-i18n-hu.js` | `values-hu/strings.xml` | |
| `id` | Indonesian | Bahasa Indonesia | `lang/z9-i18n-id.js` | `values-in/strings.xml` | Android calls it `in` |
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
| `pt` | Portuguese (Portugal) | Português (Portugal) | `lang/z9-i18n-pt.js` | `values-pt/strings.xml` | |
| `pt-br` | Portuguese (Brazil) | Português (Brasil) | `lang/z9-i18n-pt-br.js` | `values-pt-rBR/strings.xml` | |
| `ro` | Romanian | Română | `lang/z9-i18n-ro.js` | `values-ro/strings.xml` | |
| `sk` | Slovak | Slovenčina | `lang/z9-i18n-sk.js` | `values-sk/strings.xml` | |
| `sl` | Slovenian | Slovenščina | `lang/z9-i18n-sl.js` | `values-sl/strings.xml` | |
| `sq` | Albanian | Shqip | `lang/z9-i18n-sq.js` | `values-sq/strings.xml` | |
| `sr` | Serbian | Srpski | `lang/z9-i18n-sr.js` | `values-b+sr+Latn/strings.xml` | Latin script (`sr-Latn`) |
| `sv` | Swedish | Svenska | `lang/z9-i18n-sv.js` | `values-sv/strings.xml` | |
| `th` | Thai | ไทย | `lang/z9-i18n-th.js` | `values-th/strings.xml` | |
| `tr` | Turkish | Türkçe | `lang/z9-i18n-tr.js` | `values-tr/strings.xml` | |
| `uk` | Ukrainian | Українська | `lang/z9-i18n-uk.js` | `values-uk/strings.xml` | Cyrillic |
| `ur` | Urdu | اردو | `lang/z9-i18n-ur.js` | `values-ur/strings.xml` | Right to left |
| `zh-cn` | Chinese, simplified | 简体中文 | `lang/z9-i18n-zh-cn.js` | `values-zh-rCN/strings.xml` | |
| `zh-tw` | Chinese, traditional | 繁體中文 | `lang/z9-i18n-zh-tw.js` | `values-zh-rTW/strings.xml` | |

These are translations by AI that no native speaker has read as a whole. If a text is wrong, change it for your server under *Dynamic Language String Editor*, and please [report it](https://github.com/stsfin/lannoc/issues).

## Right to left

In Arabic and Urdu the whole page is mirrored: menus on the right, back arrows the other way. Maps, charts, terminals, code, addresses and serial numbers stay left to right. The app does the same.

## The language of a visitor

Status pages, customer portals and the first setup follow the browser. `pt-BR`, or Portuguese from Brazil, gets the Brazilian texts and any other Portuguese the European ones. Chinese from Taiwan, Hong Kong and Macau gets the traditional signs, any other Chinese the simplified ones.

## Where it is kept

- **Web UI language packs:** `lang/z9-i18n-<code>.js` (loaded on demand when a user picks that language).
- **Android Companion language packs:** `android-app/app/src/main/res/values-<code>/strings.xml` (registered in `android-app/app/src/main/res/xml/locales_config.xml` and `AppLanguage.kt`).
- **Your own text overrides:** `settings.json` (`i18nOverrides`), editable in *Dynamic Language String Editor* and portable via `.lanmap` export/import.

## What is not included yet

- **PDFs and printouts for PostScript printers** know only Latin letters. In a language with others, the texts of a Guest Wi-Fi card made that way are in English. The page to print from the browser has them all.
- **Tray menu and restart question of the Windows agent:** English only. The question for consent and the chat during Remote Desktop do use the language of the user's computer (see [Live sessions](live-sessions.md#consent)).

## Program files

- `modules/core/z9_i18n_overrides.py`: Own texts in place of those of a language file
- `modules/core/z9_page_text.py`: The texts of pages and reports that the server writes, in the reader's language
