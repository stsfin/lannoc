# Ticket desk

Z9 has a ticket desk of its own. Tickets come in by phone, e-mail, customer portal, alert or tray icon, and your team works on them in one place. A list shows all tickets in short. Each ticket has a page of its own, and only there can somebody write in it.

For e-mails that become tickets, answers to customers and the AI tools, see [Tickets by email, and AI help in tickets](tickets-by-email.md). For Zendesk, Jira, Zoho and Zammad, see [Helpdesk](helpdesk-and-msp-tools.md).

## Where in the UI

- *Tickets* in the [sidebar](sidebar.md#tickets). Without the sidebar: *Audit → Ask / Wiki / Storm → Ticket Desk*.
- *Search All* finds tickets too, and opens the one you choose.

## The list

| Column | What it shows |
|---|---|
| *#* | The number of the ticket, with a symbol for how it came in |
| *Title* | With a mark if you have written a text there and not sent it yet, and a red clock if the ticket is overdue |
| *Customer* | And the site, if the ticket has one |
| *Status*, *Priority*, *Assigned to* | |
| *Last contact* | When the customer last wrote, or was last written to. Notes that only your team sees don't count |
| *Created* | |

- *Overview* shows [your own numbers](#overview).
- **Queues** above the list: all tickets, your own, those nobody works on, or those with a certain state. Each shows its number of tickets. With the sidebar they are also below *Tickets* there.
- **Search** finds a number, title, customer, site, person, e-mail address or computer.
- **How it came in** shows only the tickets from the phone, for example. *Tags* is there once a ticket has one.
- Click a column to sort by it. A page has 25 tickets.
- *Knowledge Base* opens the [articles](knowledge-base.md) of your team.
- A customer chosen in the sidebar or in RMM limits the list to that customer.

### Several tickets at once

Tick them, or all on the page with the box at the top. Then choose who gets them, give them a tag, or press *Close with a reason*.

### Reasons for closing

*Solved*, *The customer did not reply*, *Duplicate*, *Spam* and *Not for us*. The reason stays in the ticket, and goes away when the ticket is opened again. If Z9 tells customers about completed tickets, it sends nothing for spam and duplicates.

## One ticket

Click its title. In the middle is the conversation, oldest first:

- **Blue edge**: the customer wrote it.
- **Green edge**: your team sent it to the customer, with the address.
- **Yellow edge**: a note that only your team sees.

Below it is the field for a note or an answer. *Add note* keeps the text in Z9. *Reply by email* sends it to the customer. The button is there when the ticket has an e-mail address and the [mail account](tickets-by-email.md#the-mail-account) is set up. Both can have [formatting and attached files](tickets-by-email.md#answering).

**Text that isn't sent yet** stays with its ticket while you look at another one. The list marks that ticket. Z9 asks before it throws the text away with *Discard text*, and your browser asks before it closes the page. The text is only in this browser tab, so it is gone after you reload the page.

On the right are the facts: status, priority, person, customer, site, e-mail address, endpoint, and how the ticket came in. What you change there is saved at once. *Assign to me* takes the ticket. Below them are the [tags](#tags), the [checklist](#checklists), the [items of the CMDB](#items-of-the-cmdb), [linked tickets](#merge-split-and-link) and, with Local AI, the [AI tools](tickets-by-email.md#ai-help). The button with the name of the computer opens its page in RMM. If you choose another customer, the site is emptied.

## Items of the CMDB

Under *Configuration items* stands what the ticket is about: a device, a cable, an application, a service or anything else in the [CMDB](cmdb.md).

- *Attach item* opens a list to search in. Items of another customer are not offered. Click an item on the ticket to open its page, or the cross to take it off. A ticket can have up to 30.
- Only people with the [permission](cmdb.md#permissions) `cmdb:read` see the items and attach some.
- The page of the item shows the ticket, and has a button *New ticket* that starts one with the item in it.
- If the ticket is merged into another one, its items go along.
- *Incidents* below shows the [incidents](incident-log.md#devices-items-and-tickets) that the ticket is linked to.

## The link to a ticket

Press the button with the chain on top of a ticket to copy its address, such as `https://z9.example.com/tickets/TKT-2C680A`, and send it to a colleague. It begins with the address that you opened Z9 with, so the colleague must be able to reach that one: a link copied on the server itself with `localhost` works only there.

Whoever opens the link signs in first, if they aren't signed in, and then sees the ticket. An account that may not see the ticket gets a message instead. The link itself gives nobody access.

## Overview

*Overview*, the first button above the list, shows your own numbers beside the average, for the last 7, 30 or 90 days. It shows only tickets that you may see, and follows the customer chosen at the top of the sidebar.

| Number | What is counted |
|---|---|
| Time until the first answer | For tickets by e-mail, from the customer portal and from the tray icon: from the new ticket to the first answer by e-mail. A ticket without an address counts up to the first note of a technician. It counts for whoever answered |
| My tickets, In Progress | Your tickets that are open now |
| Over their time limit | Your open tickets whose time limit has passed |
| Completed | Your tickets that were resolved or closed in this time and still are |
| Opened again | Your tickets that were opened again in this time after they were resolved or closed |

- The average is that of everybody who has a ticket. For the first answer, it is the average of all answers.
- *How it came in* counts the new tickets of this time.
- Spam and duplicates count nowhere.
- *What happened last* lists the last 15 things in all tickets: new tickets, answers, notes and changed states. Click one to open its ticket.
- Z9 has kept the changes of states only since this version. So *Completed* and *Opened again* start at 0 after the update.

For numbers about the whole team or one customer, as a page or by e-mail, see the [ticket report](war-room-alerts-and-reports.md#the-ticket-report).

## Wait until a date

Choose the status *Waiting*. Two fields appear below it:

- **Waits until**: the date and time. Without a date, the ticket waits until somebody changes it.
- **Then**: *Open it again* or *Close it*. A ticket that closes by itself gets the reason *The customer did not reply*. If Z9 tells customers about completed tickets, this customer gets that e-mail too.

If the customer writes while the ticket waits, by e-mail or in the portal, it opens at once. If somebody else of the customer writes, it stays as it is, but it opens on its date and never closes. Whoever has the ticket is told when it opens on its date. The list shows the date below the status.

Z9 looks once a minute. If the server was off on the date, it does this when it starts again.

## Tags

Tags are words of your own, such as *printer* or *second floor*. Type one under *Tags* at the side of a ticket and press Enter. Z9 suggests the tags that other tickets have. Click the cross on a tag to remove it.

- Choose a tag above the list to see only its tickets. The search finds tags too.
- To give a tag to several tickets, tick them in the list and type it in the bar that appears.
- *Printer* and *printer* are the same tag. Z9 writes it the way it was first written.
- A ticket can have 20 tags. In a merge, those of the duplicate go along.

## Tell a person

Write `@` in a note and choose a person from the names below the field, or type the username. When you press *Add note*, that person is told, with the title of the ticket and the start of the note. A click on the message opens the ticket.

- It works only in notes, not in answers that go to the customer.
- Somebody whose account may not see the ticket isn't told. Z9 says so after you add the note.

Z9 also tells people about **new tickets**: everybody who may see the ticket, except the person who entered it.

Where it arrives: in the browser while a page of Z9 is open, if the person has turned on [browser alerts](my-account.md). It also arrives on the [paired phone](android-companion.md) and, [over HTTPS](web-push.md), in the browser while Z9 is closed. In the quiet hours of the *Alert Routing* card, only open pages show it. Everybody can turn off both kinds under *My account → Notifications → Which alerts you get*.

## Checklists

A checklist keeps the steps of a ticket together, such as for a new employee, a new server or a monthly visit. It is at the side of the ticket.

- Type an item and press Enter. Tick it off when it is done: Z9 keeps who did it and when.
- *Add a ticket as an item* (the button with the ticket): the item is done when that ticket is resolved or closed. If that ticket is merged into another one, the other one counts.
- The pencil shows the buttons to rename, move and remove items.
- The list of tickets shows how far each one is, such as 3/7.
- When you close or resolve a ticket with open items, Z9 asks first. You can close it anyway. A helpdesk, a flow or the API can close one without being asked.

**Templates**: press *Checklist templates* above the list of tickets, enter a name and the items, one per line, and save. Then choose the template in a ticket under *Add from a template*, or on the page for a new ticket. You can also build the list in a ticket first, press the pencil and then *Save as template*.

- Tick how tickets come in, such as *They called*, and every new ticket of that kind gets the template by itself.
- In a flow, enter the name of the template in the block *Create Ticket* or *Open Remediation Ticket*. Blocks from before this feature don't have the field: add the block again.
- A ticket gets a copy of the items. Later changes to the template don't change tickets that have them already.
- A list can have 100 items, and there can be 100 templates. Templates are for all customers, so accounts that are limited to some customers can use them but not change them.

## Merge, split and link

**Merge** a duplicate: open it, press *Merge* and choose the other ticket.

- The messages are copied into the other ticket, each with the number it came from, and the duplicate is closed. The items of its checklist go along.
- Later e-mails to the duplicate go to the other ticket, and so do answers from the customer portal and the tray icon. This also holds for somebody who only wrote to the duplicate.
- Tickets of two customers can't be merged. If the other ticket has no customer, it gets that of the duplicate.
- A merge can't be undone. If you open the duplicate again, its e-mails stay with it from then on, but the copied messages stay where they are.

**Split** a message off when it is about a second problem: press the button with the forked arrow on that message and enter a title. The new ticket has the text, the customer and the e-mail address. The message also stays in the old ticket, and the two are linked.

**Link** tickets that belong together under *Linked tickets*: as related, or one above the other, for example an outage above the tickets of all who report it. A link stands in both tickets. It changes nothing else: closing one doesn't close the other.

## A new ticket

Press *New ticket*.

1. Choose **how it came in**:
   - *They called*, *We called* or *In person*
   - *We write an e-mail*: the ticket starts with an e-mail from you. Z9 sends the title and the description to the customer. If that fails, the ticket is kept and the text waits in its field for another try.
2. Choose the **customer** and the **site**. You need them later for billing. If you choose the endpoint first, Z9 fills in its customer and site.
3. Enter a title and a description, and choose the priority and who gets the ticket.
4. Attach the [items of the CMDB](#items-of-the-cmdb) that it is about, if you know them.
5. Tick *Don't send notifications to the customer* if Z9 should send them nothing by itself. Which e-mails that are is set under [Tickets by email](tickets-by-email.md#turning-e-mails-into-tickets). You can change it later at the side of the ticket.

Beside the form are the open tickets of the customer. Look there first, so that nobody opens the same ticket twice.

What you typed stays when you go back to the list, until you create the ticket or press *Discard text*.

## Tickets that open by themselves

| From | What happens |
|---|---|
| *Email* | See [Tickets by email](tickets-by-email.md) |
| *Customer Portal* | The customer writes it there. They see their own answers, but not the notes of your team |
| *Tray icon* | Somebody chose *Request Remote Support* in the icon of the [agent](managing-endpoints.md). The ticket has the computer, its customer and its site. If the same person asks again while the ticket is open, the text is added to it |
| *Alerts* | From a rule for [syslog messages](snmp-traps.md) |
| *Automation Flows* | From a block in a flow |
| *Helpdesk* | From a helpdesk that is connected |

Alerts of endpoints are not in this list. They have their own tickets under *RMM → PSA & Billing*, which close when the alert is over.

## Where it is kept

Tickets are in `v57_enterprise.json` in the data folder. Z9 keeps the newest 500; finished ones go first.

## Permissions

- Viewers see tickets and change nothing. Operators, technicians and administrators work with them.
- An account that is limited to some customers or sites sees only their tickets. When such an account changes several at once and one of them isn't theirs, nothing is changed.

## Limits

- Notes and answers can have up to 2,000 characters, and the description 4,000.
- Files come in by e-mail or are attached by your team. The customer portal and the tray icon can't send any.
- A connected helpdesk hears that a duplicate was closed, but not into which ticket it was merged.

## Program files

- `modules/rmm/z9_tickets.py`: Tickets and the two-way link to a helpdesk system (PSA)
- `modules/rmm/z9_ticket_checklist.py`: Checklists of tickets and the templates they come from
- `modules/rmm/z9_ticket_links.py`: What tickets have to do with each other: a duplicate goes into another ticket, one message starts a ticket of its own, and links between tickets
- `modules/rmm/z9_ticket_cmdb.py`: The items of the CMDB that a ticket is about
- `modules/rmm/z9_ticket_pending.py`: Tickets that wait until a date
- `modules/rmm/z9_ticket_tags.py`: Tags of tickets: words of your own to find tickets that belong together
- `modules/rmm/z9_ticket_people.py`: Who is told about a ticket: everybody about a new one, whoever a note names with @username, and whoever has one that comes back
- `modules/rmm/z9_ticket_history.py`: When the state of a ticket changed, and who did it
- `modules/rmm/z9_ticket_dashboard.py`: The numbers of the ticket desk: my own beside the average of everybody who has tickets, how the tickets came in, and what happened last
- `modules/rmm/z9_alert_tickets.py`: One ticket per repeated alert, with the time it has to be answered in
