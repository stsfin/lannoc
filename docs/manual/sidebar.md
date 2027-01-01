# Sidebar and customer picker

The main menu on the left side of the page, with the customer and site you look at on top. It takes the place of the tabs in the top bar.

## Where in the UI

- On the left of every page, with the deployment profiles *SMB IT* and *Enterprise MSP*
- Your name, top right → *Language & display* → *Main menu*
- *Change menu*, at the bottom of the sidebar

## Who sees it

| Deployment profile | Main menu |
|---|---|
| *SMB IT*, *Enterprise MSP* | Sidebar on the left |
| *Home Lite*, or no profile chosen yet | Tabs in the top bar |

- After you change single modules, the menu of the profile you chose last stays.
- A server that already had the profile *Custom* before the sidebar existed keeps the top bar until you choose a profile.
- Your own choice under *Main menu* comes before the profile: *By deployment profile*, *Sidebar on the left* or *Tabs in the top bar*.
- The [mobile page](mobile-page.md) and the wallboard have no sidebar.

## What it does

- **Headings** (*Views*, *Dashboards*, *Endpoints & tickets*, *Actions*, *Reports*, *Configuration*) open and close with a click.
- **Second level**: the arrow next to *RMM*, *Tickets*, *Knowledge Base*, *Automation*, *Tools* and *Settings* shows the pages they have. The pages of the open tab are shown by themselves.
- **Narrow strip**: the button at the left end of the top bar folds the sidebar to a strip of icons, and opens it again. In a window up to 900 pixels wide it is always a strip, and the button opens it over the page.
- **Change menu**: choose which entries are shown, and move entries and headings up or down. *Map* and *Settings* always stay. *Reset to Default* brings back the usual menu.
- Tabs that are [switched off](module-switches.md) for everybody, or hidden by your [role](rmm-customers-groups-roles.md), are not in the sidebar.

## Customer and site

The button on top shows whose things you look at: the name and colour of one customer, or *All Customers*. Click it for a tree of customers and their sites. With more entries there is a search field.

- The tree shows only customers and sites that your role and your [account](accounts.md#limits-of-one-account) may see.
- Sites come from the endpoints, network probes and TrueNAS hosts of a customer. Sites of the map that belong to no customer are under *No customer*.
- Without customers, it is a list of sites.
- When you go back to the top bar, the chosen customer stays in the customer list of *RMM → Endpoints*, and the site is taken back.

What follows your choice:

| Page | One customer | One site |
|---|---|---|
| *RMM → Endpoints* | Yes | Yes |
| *Tickets* | Yes. New tickets get this customer | Shows all tickets of the customer |
| *Knowledge Base* | Yes, with the articles for all customers | Shows all articles of the customer |
| *Map* and *Devices* | Shows everything | Yes, if the map has a site with the same name |
| All other pages | Shows everything | Shows everything |

Where a page shows more than you chose, the sidebar says so below the name.

The choice only filters what you see. It is not a limit: what somebody may see is set by their [role](rmm-customers-groups-roles.md) and the [limits of their account](accounts.md#limits-of-one-account).

## Tickets

With the sidebar, *Tickets* is a page of its own, with the same tickets as [Ticket Desk](msp-hub-and-deep-control.md). Choose a queue in the sidebar or at the top of the list: all tickets, your own, those nobody works on, or those with a certain state. With the top bar, the queues are in *Ticket Desk*.

## Knowledge Base

With the sidebar, the [Knowledge Base](knowledge-base.md) is a page of its own. *Internal* has the articles for technicians, *Public* those for customers. With the top bar it is under *Audit → Ask / Wiki / Storm*.

## Where it is kept

| What | Where |
|---|---|
| Sidebar or top bar, narrow strip, order, hidden entries and closed headings | This browser only |
| The chosen customer and site | This browser tab, until you close it |
| The deployment profile | `z9_modules.json` in the data folder |

## What is not supported

- The same menu in all your browsers, or one menu made by an administrator for everybody.
- A map that shows only the sites somebody may see.
- Choosing the site of a ticket in its form. A new ticket gets the site chosen on top of the sidebar.

## Program files

- `modules/core/z9_home_view.py`: Start page: the map or the MSP dashboard
- `modules/core/z9_sites.py`: The names of all sites, for choosing one
- `modules/rmm/z9_rmm_customers.py`: Customers and their sites, and which endpoints a role limited to some customers may reach
- `modules/core/z9_modules.py`: Deployment profiles, and the switch of each module
