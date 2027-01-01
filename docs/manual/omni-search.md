# Omni-search

One search box for devices, RMM endpoints, MDM devices, tickets and change requests, warranties, the Knowledge Base, automation flows, alerts (incidents), customers and settings.

## Opening it

The **Search All** button in the toolbar, or **Ctrl+Shift+F**. Click a result to jump to it.

## Settings cards

Settings cards are searched in the page itself, by everything written on them: title, labels, hints and options.

- The sections of Settings load when they are needed. Until then the search finds a card by its title. Your first search loads the rest, and more results may appear a moment later.
- A card with **every** word you typed comes first; cards whose title has the words rank above cards that only mention them.
- With **three or more words**, a card that misses one of them still shows, lower down. So "dns zone module" finds the DNS Zones card although the word "module" is not on it.
- A card can carry extra search words for things it is about but does not say (for example, the DNS Zones card answers to module, domain, records, acme, certificate, lego). In code: `data-search-words` on the card's element.
- A card that is switched off by its module switch is not on the page, so it is not found. Searching its name finds **Settings → Deployment Profile & Modular Features**, where the switch is.

## Everything else

Devices, endpoints, tickets and the rest are searched on the server: `GET /api/v61/omni-search?q=…&limit=…`.

Devices are found by name, address, maker, model, notes and kind. The kind is the English word the map stores, such as `switch`, `ap` or `router`.

What a click opens:

| Result | Opens |
|---|---|
| Device | the map, with the device selected |
| Endpoint, warranty | the endpoint's page in RMM, when there is one |
| MDM device | its card in Settings |
| Ticket | its page in the [ticket desk](ticket-desk.md). A ticket of an outside helpdesk opens the helpdesk's card in Settings |
| Change request, incident | its card on the Audit tab |
| Article | the Knowledge Base, at that article |
| Flow | the flow builder with that flow |
| Customer | RMM, showing only that customer |

A role that is limited to some customers finds only their endpoints, tickets, warranties and customers, plus the articles for all customers.

## Program files

- `modules/core/z9_omni_search.py`: Search All: one search over devices, endpoints, tickets, runbooks, warranties, flows, incidents, customers and cards
