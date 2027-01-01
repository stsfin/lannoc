# Tickets by email, and AI help in tickets

Customers write to your support address, and their e-mails become tickets in Z9. You answer from the ticket. If [Local AI](local-ai-and-reports.md) is connected, it can also sum up a ticket, help you write, suggest a better title, and work with the Knowledge Base.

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
- **The look of the e-mail** is kept: bold text, lists, links, tables and the pictures inside it. Scripts are removed. Pictures on the internet stay out until you press *Load pictures from the internet*, because the sender can then see that the message was opened.
- **Attached files** are saved with the ticket. They stand below the message, and a click downloads them. Z9 doesn't check files for viruses, so open only what you expect. It keeps up to 20 files of an e-mail. If all ticket files together reach 5 GB, new ones stay in the mailbox and the ticket lists only their names.
- **E-mails over 40 MB** are cut off there, so their last files can be missing.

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

- **Formatting**: the buttons above the field make text bold or italic, and add lists, links and pictures. You can also paste a picture or drop it on the field. The customer gets the e-mail with the same formatting, and as plain text beside it for programs that show no formatting.
- **Files**: press *Attach files*, or drop them on the field. One message can have 20 files with 15 MB in all. They go out with the answer or stay with the note, and everybody who sees the ticket can download them. With Microsoft 365, files and pictures can have 3 MB in all.

The button is there when the ticket has an e-mail address and the mail account is set up. For a ticket that came in another way, enter the address on the right. If the e-mail could not be sent, your text stays in the field.

### Signature

Z9 puts a signature below every e-mail that you send from a ticket, and shows it below the field. The note in the ticket stays without it.

- **One for the company**: an administrator writes it under *Settings → Email → Signature of the Company*, with a logo, colors and links. The buttons *Name of the technician* and *Phone number* mark where Z9 fills in what each person has in their profile. A line without a value is left out. The logo goes inside the e-mail, so it shows without loading anything. Its pictures can have 300 KB in all. *Preview* shows the result. This signature also stands below e-mails that Z9 sends by itself, such as the confirmation with the ticket number.
- **Your own**: if the company has none, write yours in the menu with your name → *Profile → E-mail signature for tickets*. E-mails that Z9 sends by itself then have no signature.

## AI help

These tools appear when Local AI is switched on. Each has its own switch under *Settings → Local AI & Copilot → Deeper Local AI Features*.

- **AI Summary**, on the right of the ticket: what the customer wants and a summary of the conversation. If there are any, also open questions, upcoming events, and how the customer feels. It is made when you ask for it, and kept until the ticket changes.
- **Writing help** for the text you are writing: expand a draft, fix spelling and grammar, make it easy to understand, or shorten it to about half. One button brings your own text back.
  - *How the AI writes to customers*: under *Settings → Local AI & Copilot*, an administrator can say what the company is called, whether the tone is formal, and which words to use or avoid. A standard list of rules is there from the start. All writing tools follow it, your own too. Only *Fix spelling and grammar* does not, because it keeps your wording.
  - *Your own writing tools*: under *Settings → Local AI & Copilot*, an administrator can add up to 10 instructions with a name, such as "Translate it into English". They are in the same menu. One is there as an example, *Full e-mail from my notes*: type bullet points or a short summary, and the AI writes the whole e-mail. Change or delete it as you like. Each works on the text in the field, or on the part that is marked.
- **Knowledge Base: pages that fit**: looks for up to 5 pages of the [Knowledge Base](knowledge-base.md) about the same problem. Click one to read it. Only pages for everybody and those of the ticket's customer are taken. With more than 30 pages, the AI chooses among the 30 that share the most words with the ticket.
- **Knowledge Base: draft a page**: there on a resolved or closed ticket. The AI writes the problem, its cause and the steps from the ticket. You change the text, choose whether the page is only for this customer, and save it. Nothing is in the Knowledge Base before that. Afterwards the page is under *Knowledge Base*, above the list of tickets. Look for names and passwords that should not be in it. An account that is limited to some customers can save pages only for those.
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
| Pictures in the text of tickets | `ticket_pictures` |
| Attached files | `ticket_files`. The offsite backup does **not** contain them |
| Signature of the company | `ticket_signature.json` |
| Summaries | `ticket_ai.json` |
| Your own writing tools | `settings.json` (`ticketWriting`) |
| Your own texts of the e-mails to customers | `settings.json` (`ticketMailTexts`) |

Pictures and files are deleted with the last ticket that has them.

## Permissions

- Only an administrator sees and changes the mail account, tickets by email, the signature of the company, and the instructions of your own writing tools.
- Whoever may work on a ticket may also answer it and use the AI tools on it. Technicians who see only some customers can do so only for those.

## Limits

- One mail account and one mailbox.
- The Knowledge Base belongs to RMM. If RMM is turned off in the settings, its two tools don't work.
- An answer or note can have up to 2,000 characters.
- Not tried yet with a real Gmail or Microsoft 365 mailbox, only against synthetic servers.

## Program files

- `modules/rmm/z9_ticket_mail.py`: Tickets by e-mail: a new e-mail opens a ticket, an answer becomes a note on it, and the technician's reply goes back to the sender
- `modules/rmm/z9_ticket_mail_html.py`: An e-mail about a ticket as HTML, beside its plain text
- `modules/rmm/z9_ticket_mail_texts.py`: The texts of the e-mails that Z9 sends to customers by itself: the ones of Z9, or your own
- `modules/rmm/z9_ticket_signature.py`: The signature below e-mails to customers: one for the whole company, or else each person's own
- `modules/rmm/z9_ticket_files.py`: Files of tickets: what customers attach to their e-mails, and what technicians attach to answers and notes
- `modules/rmm/z9_ticket_pictures.py`: The pictures in the texts of tickets, as files in the folder ticket_pictures
- `modules/rmm/z9_ticket_format.py`: Text with formatting in tickets: what may stand in it, and the same text without formatting
- `modules/rmm/z9_ticket_ai.py`: The local AI in the ticket desk: a summary of a ticket, help with writing a reply, and a better title
- `modules/rmm/z9_ticket_ai_own.py`: Writing tools with the team's own instructions, in the writing menu of a ticket after those that Z9 brings
- `modules/rmm/z9_ticket_ai_wiki.py`: The local AI between the ticket desk and the knowledge base: which pages fit a ticket, and a new page written from a solved one
- `modules/core/z9_mail_account.py`: The e-mail account of the server and its API routes
- `modules/core/z9_mail_reader.py`: Reads new e-mails of a mailbox over IMAP, the Gmail API or Microsoft Graph, and takes a message apart
- `modules/core/z9_mail_sender.py`: Sends e-mail with attachments through an SMTP server, Gmail or Microsoft 365, and signs the mailbox in (OAuth2)
