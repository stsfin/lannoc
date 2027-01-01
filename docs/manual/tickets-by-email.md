# Tickets by email, and AI help in tickets

Customers write to your support address, and their e-mails become tickets in Z9. You answer from the ticket. If [Local AI](local-ai-and-reports.md) is connected, it can also sum up a ticket, help you write, suggest a better title, and work with the Runbook Wiki.

This page is about the e-mails and the AI tools. The list of tickets, the page of each ticket and new tickets are in [Ticket desk](ticket-desk.md). For Zendesk, Jira, Zoho and Zammad, see [Helpdesk](helpdesk-and-msp-tools.md).

## Where in the UI

- **Mail account and tickets by email**: *Settings → Email*
- **Tickets**: *Tickets* in the [sidebar](sidebar.md#tickets), or *Audit → Ask / Wiki / Storm → Ticket Desk*
- **Which AI tools there are**: *Settings → Local AI & Copilot → Deeper Local AI Features*

## The mail account

Z9 has one mail account. It sends reports, the e-mails of flows, and the replies to tickets.

| Kind | What you need |
|---|---|
| SMTP | Server, port, user name and password |
| Gmail | The client ID and client secret of an OAuth app in the Google Cloud Console, then *Connect OAuth2 Account* |
| Microsoft 365 | The client ID and client secret of an app in Entra, then *Connect OAuth2 Account* |

Enter your address under *Send a test to* and press *Send test*. It uses what you have saved.

If you connected Gmail or Microsoft 365 before tickets by email were switched on, Z9 may only send with it. Switch tickets on, save, and press *Connect OAuth2 Account* again. Only then does Z9 ask for the right to read.

While the consent screen of your Google app is in the state *Testing*, Google ends the sign-in after 7 days. Publish the app, or connect again each week.

## Turning e-mails into tickets

1. Set up the mail account and send a test.
2. Tick *Turn new e-mails into tickets*. With SMTP, also enter the IMAP server, its user name and its password.
3. Press *Save*, then *Check now*. E-mails that were in the mailbox before that are left alone.

From then on Z9 looks into the inbox every minute. Use a mailbox of its own for this, such as the one of your support address: every new e-mail there opens a ticket.

- **A new e-mail** opens a ticket with the subject as title. Nobody is assigned yet.
- **A reply** becomes a note on its ticket. Z9 finds the ticket by its number in the subject (`TKT-…`), or by the e-mail that was answered. The quoted text below the reply is left out.
- **A reply of the customer to a ticket that was waiting, resolved or closed** opens it again.
- **The customer** is found by the contact address of your customers in RMM, or by its domain. Domains such as gmail.com don't count.
- **The mailbox** is only read. Nothing in it is changed, marked as read or deleted.
- **Attachments** are not copied to Z9. The ticket lists their names, and the files stay in the mailbox.

| Setting | What it does |
|---|---|
| *Who may open tickets* | Everybody, or only customers whose address or domain is saved |
| *Notify these addresses of new tickets* | Technicians get an e-mail about each new ticket. If they reply to it, the reply becomes a note and does not go to the customer |
| *Send the customer the ticket number* | A short confirmation for each new ticket |
| *Also when a technician enters the ticket* | For tickets with *They called*, *We called* or *In person*, if they have an e-mail address |
| *Tell the customer when the ticket is completed* | A short e-mail when the ticket is set to *Resolved* or *Closed*. Not when it is closed as spam or as a duplicate |

### Texts of the e-mails to customers

On the card *Texts of the E-mails to Customers* you can change what Z9 writes by itself: when an e-mail opens a ticket, when a technician enters one, and when a ticket is completed.

- Put the cursor where you want the number, the title or the customer's name, and press its button. Z9 fills them in. If it knows no name, it leaves it out: *Hello {name},* becomes *Hello,*.
- *Preview* shows the e-mail with a sample ticket.
- *Text of Z9* brings the original text back. Press *Save* afterwards.
- As long as you don't change a text, each customer gets it in their own language. Your own text goes to everybody as you wrote it.

For a single ticket, tick *Don't send notifications to the customer* when you enter it, or later at its side. Z9 then sends neither the number nor the e-mail at the end. Answers that you send yourself still go out.

### What is left out

Replies of absent people, e-mails that could not be delivered, and newsletters never open a ticket. One sender can open up to 10 tickets in an hour, so two programs that answer each other can't go on forever. The card shows the last six e-mails that were left out, with the reason.

Somebody who is not part of a ticket can't add to it by guessing its number. Their e-mail opens a ticket of its own. Z9 goes by the sender's address, and an address can be forged. So don't act on an e-mail alone when it asks for a password or for access.

## Answering

Open the ticket, write in the field below the conversation and press *Reply by email*. The text goes to whoever opened the ticket, and stays there as a note marked *sent to …*. *Add note* only keeps the text in Z9.

The button is there when the ticket has an e-mail address and the mail account is set up. For a ticket that came in another way, enter the address on the right. If the e-mail could not be sent, your text stays in the field.

**Your signature**: write it once in the menu with your name → *Profile → E-mail signature for tickets*, for example with your name and phone number. Z9 puts it below every e-mail that you send from a ticket, and shows it below the field. The note in the ticket stays without it. E-mails that Z9 sends by itself, such as the confirmation with the ticket number, have no signature.

## AI help

These tools appear when Local AI is switched on. Each has its own switch under *Settings → Local AI & Copilot → Deeper Local AI Features*.

- **AI Summary**, on the right of the ticket: what the customer wants and a summary of the conversation. If there are any, also open questions, upcoming events, and how the customer feels. It is made when you ask for it, and kept until the ticket changes.
- **Writing help** for the text you are writing: expand a draft, fix spelling and grammar, make it easy to understand, or shorten it to about half. One button brings your own text back.
  - *How the AI writes to customers*: under *Settings → Local AI & Copilot*, an administrator can say what the company is called, whether the tone is formal, and which words to use or avoid. A standard list of rules is there from the start. All writing tools follow it, your own too. Only *Fix spelling and grammar* does not, because it keeps your wording.
  - *Your own writing tools*: under *Settings → Local AI & Copilot*, an administrator can add up to 10 instructions with a name, such as "Translate it into English". They are in the same menu. One is there as an example, *Full e-mail from my notes*: type bullet points or a short summary, and the AI writes the whole e-mail. Change or delete it as you like. Each works on the text in the field, or on the part that is marked.
- **Runbook Wiki: pages that fit**: looks for up to 5 pages of the [Runbook Wiki](msp-hub-and-deep-control.md) about the same problem. Click one to read it. Only pages for everybody and those of the ticket's customer are taken. With more than 30 pages, the AI chooses among the 30 that share the most words with the ticket.
- **Runbook Wiki: draft a page**: there on a resolved or closed ticket. The AI writes the problem, its cause and the steps from the ticket. You change the text, choose whether the page is only for this customer, and save it. Nothing is in the Runbook Wiki before that. Afterwards the page is under *Runbook Wiki*, above the list of tickets. Look for names and passwords that should not be in it. An account that is limited to some customers can save pages only for those.
- **A better title**: suggests a short, clear title in place of one such as "Help!!". It is used only when you save it.

The AI sends nothing and changes nothing on its own. It can be wrong, above all with a small model, so read what it wrote before you send it.

The text of the ticket goes to the AI server that you have set up. For *pages that fit*, so do the titles, tags and first lines of wiki pages, but never their encrypted field. With a server in your own network, it stays there. With a service on the internet, it leaves your network.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Mail account with password or sign-in | `settings.json` (`mail`) |
| Settings of tickets by email, with the IMAP password | `settings.json` (`ticketMail`) |
| How far the mailbox has been read, and what was left out | `ticket_mail.json` |
| Tickets | `v57_enterprise.json` |
| Summaries | `ticket_ai.json` |
| Your own writing tools | `settings.json` (`ticketWriting`) |
| Your own texts of the e-mails to customers | `settings.json` (`ticketMailTexts`) |

## Permissions

- Only an administrator sees and changes the mail account, tickets by email, and the instructions of your own writing tools.
- Whoever may work on a ticket may also answer it and use the AI tools on it. Technicians who see only some customers can do so only for those.

## Limits

- One mail account and one mailbox.
- Answers go out as plain text, without formatting or pictures.
- The Runbook Wiki belongs to RMM. If RMM is turned off in the settings, its two tools don't work.
- Notes are text only, up to 2,000 characters.
- Not tried yet with a real Gmail or Microsoft 365 mailbox, only against synthetic servers.
