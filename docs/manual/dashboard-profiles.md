# Dashboard profiles

An address of Z9 that shows only the tabs you choose, for example for the family or for a screen on the wall.

## Where in the UI

*Settings → Security & API → Shareable Dashboard Profiles*

## What it does

Every profile has an address of its own, `http://<address of Z9>/?profile=<id>`. Whoever opens it sees the chosen tabs only, starting with the one you picked. A profile can also be read-only.

Two are there from the start:

| Profile | Tabs |
|---|---|
| `family` | Map, Zigbee, Stats |
| `noc-wallboard` | Map, Rack, Services, Stats |

- You can have up to 20 profiles, with names of up to 64 characters.
- RMM, MSP and Campus stay hidden unless you choose them.

## It is not access protection

A profile hides tabs in the browser, and read-only is a setting of the browser too. Whoever removes `?profile=…` from the address sees what their account allows. To really limit somebody, use a [guest link](wallboard-and-saved-views.md) or an [account](accounts.md) with fewer rights.

## Where it is kept

`dashboard_profiles.json` in the data folder.

## Not the same as

[Custom dashboards](custom-dashboards.md) are pages you put together from cards.

## Program files

- `modules/core/z9_dashboard_profiles.py`: Shareable dashboard profiles, which tabs a view shows and whether it is read-only
