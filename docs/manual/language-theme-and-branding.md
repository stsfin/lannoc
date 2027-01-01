# Language, colours, branding and device photos

Choose how Z9 looks and in which language it speaks, use the name and logo of your company, and add a photo to a device.

## Where in the UI

- The menu with your name, top right → *Language & display*
- *Settings → Appearance & Map → Currency*
- *Settings → Customization & Modules → Dynamic Language String Editor (Custom Translations)*
- *Settings → Customization & Modules → Company White-Label Branding*
- *Settings → Customization & Modules → Default Home View (LAN Map vs MSP Command Dashboard)*
- *Map* → a device → *Hardware Photo* in the side panel

## What it does

- **Localization Settings**: language ([all 41 built-in languages and packs](languages.md)), clock, date format and time zone. A change works at once. After a new language the page loads again.
  - If you sign in with your own user account, the choice belongs to your account and follows you to other browsers.
  - Without a user account, it is saved in this browser and as the default of the server.
- **Currency**: the same for everybody.
- **Display Preferences**: eight colour themes, and *Show Room Zone Boxes on Map*.
  - *Custom Color Editor* changes single colours of the theme. Start from a preset or pick each colour, and see the result at once. *Save Custom Theme* keeps it, *Reset to Default* removes it.
- **Main menu**: a [sidebar](sidebar.md) on the left or the tabs in the top bar.
- **Map GUI Overlays**: hides parts that lie over the map, such as the legend, the minimap or the zoom buttons.
- **Dynamic Language String Editor**: replaces texts of the page with your own words.
  - Choose a language, search for a word, and write the new text. ↺ brings back the original. *Overrides only* lists what you have changed.
  - *Save Overrides* makes the texts valid for everybody.
  - *Export .lanmap File* and *Import .lanmap File* carry them to another server. An import adds to the texts you have. Files from before 5.41 work too, although the texts have new names since then.
- **Company White-Label Branding**: your own title, subtitle and up to three pictures: for the top bar (up to 1 MB), for reports and posters (up to 3 MB), and for the browser tab (up to 512 KB).
  - Turn on *Enable White-Label* and press *Save*. *Reset to Default* removes everything.
  - You choose whether reports, guest Wi-Fi posters and the wallboard use it too.
- **Default Home View**: opens the map or the MSP dashboard first. The box above it shows or hides the *MSP* tab.
- **Hardware Photo**: *Upload Photo* adds one photo to a device, up to 15 MB. It is made smaller, to 1,200 pixels. Click it to see it large. Save the map afterwards.

For your own device icons, see [Editing and saving the map](map-editing.md).

## Where it is kept

| What | Where |
|---|---|
| Colour theme, own colours, room zones, hidden parts of the map, main menu | This browser only |
| Language, clock, date format and time zone | Your user account, or this browser and `uiPreferences` in `settings.json` |
| Currency, own texts and branding | `settings.json` (`currency`, `i18nOverrides`, `v48Branding`) |
| Logos | The folder `branding` in the data folder |
| Photos | The folder `images` in the data folder. A photo that nothing uses any more is deleted after 30 days |

## Who can use it

- Everyone can choose the language, the theme and what lies over the map.
- The currency, own texts, branding, the first page and photos are for an administrator, or an account with the rights for them.

## What is not supported

- The theme and your own colours don't follow you to another browser. *Export JSON* in the colour editor saves a file, but there is no button to load it.
- The text editor shows the first 40 hits of a search. A text can have up to 1,000 characters.
- One photo per device.

## Program files

- `modules/core/z9_branding.py`: White-label branding: the product name, the colours and up to four logos
- `modules/core/z9_i18n_overrides.py`: Own texts in place of those of a language file
- `modules/map/z9_image_store.py`: Pictures of devices and floor plans
