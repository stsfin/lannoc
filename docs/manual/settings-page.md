# The Settings page

All integrations and options are cards, sorted into sections.

## Where in the UI

*Settings* in the top bar.

## What it does today

- **Sections**: the page opens with one box for each section, with the number of its cards. Click a box to see the cards. **← All Settings** goes back.
- **Show All**: every card on one page.
- **Search**: type a word from a card, for example *TrueNAS* or *PIN*. The page shows the cards with that text from all sections. [**Search All**](omni-search.md) in the top bar finds the cards too.
- **Loading**: a section loads when you open it for the first time. *Show All* and the search load all of them.
  - Until then a line at the top says *Loading…*, and a card shows only its title. Fields that are not ready yet are pale and can't be used.
  - If the server can't be reached, the line says so and has a **Try again** button.

What belongs to you alone, such as your name, language, colours and two-factor sign-in, is in [the user menu](my-account.md).

## Which cards you see

- A card of a feature that is switched off is hidden. See [module switches](module-switches.md).
- In read-only mode you can look at the cards, but the fields and buttons that change something are locked.
- A few cards appear only with the rights for them. The title of such a card disappears a few seconds after the section has loaded.

## Not supported

- The cards of this page can't be moved or hidden one by one. That works on [Stats and Audit](stats-and-audit-cards.md).

## Program files

- `modules/core/z9_settings_routes.py`: Reading and saving the settings
- `modules/core/z9_external_lookups.py`: Central switches for outside lookups: each service that is asked, and whether it may be
- `modules/core/z9_currency.py`: The currency for prices
- `modules/core/z9_i18n_overrides.py`: Own texts in place of those of a language file
