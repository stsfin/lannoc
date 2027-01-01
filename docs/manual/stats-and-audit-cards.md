# Arranging the Stats and Audit pages

Both pages consist of cards. You choose which cards you see, in which order, and in how many columns.

## Where in the UI

- *Stats* and *Audit*: the buttons at the top of the page, and ◀ ▶ on each card
- The menu with your name, top right → *Language & display → Customize Stats & Audit Cards*

## What it does today

- **Loading**: the cards load when you open the page for the first time. Until then a line at the top says *Loading…*. If the server can't be reached, it says so and has a **Try again** button.
- **Several Z9 tabs**: a browser opens at most six connections to a server, for all its tabs together. A tab that you don't see therefore stops its live figures, and goes on when you return to it.
- **Order**: drag a card by its title, or move it one place with ◀ and ▶.
  - The order is kept on the server, so it is the same in every browser.
  - A card that is not in your order yet, for example one that is new after an update, comes last.
  - **Reset Order** on *Stats* brings back the standard order. *Audit* has no such button.
- **Hide cards**: **Cards** opens a list of the page's cards. Clear the box of a card to hide it. **Show All** brings back all cards in the list.
- **Columns**: automatic, or 2 to 4 on *Stats* and 1 to 3 on *Audit*. **Reset** on *Audit* sets the columns back to automatic and shows its hidden cards again. It doesn't change the order.
- **Kinds of cards**: the buttons above the cards on *Stats* show only *Health & Power*, *Network & Diagnostics*, *Cloud & Infra* or *Ops & Automation*. A kind without cards has no button.

## Where data is stored

- Order: `uiPreferences.statsOrder` and `uiPreferences.auditOrder` on the server, with a copy in the browser.
- Hidden cards, the kind of cards and the columns of *Audit*: in this browser only. Another browser shows all cards.

## Not supported

- Hiding a card doesn't switch its feature off. Use [module switches](module-switches.md) for that.
- Cards can't be moved between *Stats* and *Audit*.

## Program files

- `modules/core/z9_ui_visibility.py`: Which tabs of the top bar are hidden
