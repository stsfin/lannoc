# Knowledge Base

Instructions and solutions for your technicians and your customers. It was called *Runbook Wiki* before, and its pages are now articles here.

## Where it is in the UI

- **Articles**: *Knowledge Base* in the [sidebar](sidebar.md#knowledge-base), with *Internal* and *Public* below it. Without the sidebar: *Audit → Ask / Wiki / Storm → Knowledge Base*.
- **In tickets**: open any ticket under *Tickets* — use **Insert KB article** below the answer box to put the text of an article into your reply, or **Link KB article** in the right sidebar to record the article that solved the ticket.
- **Customer Portal**: open `/portal/<slug>` (or `/api/v56/portal/view`) — customers see a **Knowledge Base** card with the public articles for them.

## What it does

- **The list** shows the titles. Click one to open the article, with its pictures and the buttons to change it. *New article* opens the form. What you write there stays when you look at another page of Z9, until you save, cancel or reload.
- **The editor** shows the text as readers will see it. Its buttons make headings, bold and italic text, lists, commands or code, links and pictures. Press *Heading* or *Commands or code* once more to get plain text back. Formatting that you copy from a web page or a document comes along, without its colors and fonts.
- **Paste as Markdown**: the last button of the editor opens a window for Markdown. Paste it there or choose a `.md` file, and press *Insert*. It goes into the text where the cursor is, with its formatting:
  | In Markdown | In the article |
  |---|---|
  | `# Title`, `## Part` | Headings |
  | `- item`, `1. step`, also indented ones | Lists, and lists inside them |
  | `- [ ] item`, `- [x] item` | Items with an empty or a ticked box |
  | `**bold**`, `*italic*`, `~~struck~~` | Bold, italic and struck text |
  | `` `command` ``, or lines between two lines of ` ``` ` | Text with letters of equal width, as it was typed |
  | `[name](https://…)` | A link. Plain web addresses become links too |
  | Rows with `\|` between the cells | A table |
  | `> text`, `---` | A quote, and a line across the page |
- **Older articles** in Markdown show their formatting, and open in the editor with it.
- **Categories & tags**: group articles by category (the form suggests those you have), add up to 12 tags, and search the title, text, category and tags.
- **One customer**: with a customer chosen on top of the sidebar, the list has the articles of that customer and those for all customers.
- **Two repositories**: every article is in one of them. The buttons above the list switch between them and show how many articles each has.
  - **Internal**: only technicians read these articles. New ones and older runbooks start here.
  - **Public**: customers read these articles in the customer portal, after signing in there. Nothing is open to strangers on the internet.
- **Moving an article**: press *Move to Public* or *Move to Internal* on it, or change the repository when you edit it. Before *Move to Public*, Z9 tells you which customers can then read it. Moving it back takes it out of the portal at once.
- **Draft**: tick it while you are still writing. A draft stays with the technicians, in the public repository too.
- **Customer scoping**: assign an article to one customer or leave it on **All customers**. In the portal, a customer sees only public articles for them or for all customers, never those of another customer.
- **Pictures**: put them into the text with the picture button of the editor, or paste a screenshot. *Add picture* on a saved article puts one below the text instead. An article can have 8 pictures, PNG, JPEG, WebP or GIF, up to 2 MB each. Customers see them in the portal with public articles.
- **With Local AI**, a ticket finds the articles that fit it, and a solved ticket can become an article ([manual](tickets-by-email.md#ai-help)). It is saved as internal. Customers see it only after you move it to *Public*.
- **Encrypted passwords stay internal**: the optional password/secret field is encrypted at rest (`runbook-secret-v1`) and requires Step-Up confirmation to reveal in Z9. Passwords are never included in customer portal pages, portal API responses, or one-click ticket reply inserts.
- **Ticket links**: link a ticket to the article that solved it (`Solved by article` in the ticket sidebar), or insert an article into the ticket reply box (which also links the article if none is linked yet). Only public articles that are no drafts can be inserted, because the text can go to the customer. In both lists are the articles for all customers and those of the ticket's customer.

## Where the data is stored

- Articles and metadata: `runbook_wiki.json` in the Z9 data folder.
- Pictures: `wiki_images/` in the Z9 data folder (deleted automatically when the picture or its article is removed).
- Ticket-to-article links: stored on each ticket in `v57_enterprise.json`.
- The offsite backup contains the articles and their pictures, together with the other pictures up to 16 MB.

## Limitations & what is not supported

- An answer in a ticket can have 2,000 characters, so a longer article has to be shortened there. Its pictures are not inserted.
- Pictures don't come along with Markdown. One with a web address becomes a link to it, and the others have to be added in the editor. HTML in Markdown is shown as it was typed.
- The editor has no button for a table. Paste one as Markdown.
- Changing an article's secret still requires Step-Up to reveal; secrets cannot be shared with customers.

## Program files

- `modules/rmm/z9_runbook_wiki.py`: Articles, pictures, passwords and who may read them
- `modules/rmm/z9_article_format.py`: Formatted text and Markdown
- `modules/rmm/z9_ticket_ai_wiki.py`: Finding articles for a ticket, and drafts by the AI
- `modules/rmm/z9_customer_portal.py`: Public articles in the customer portal
