# Knowledge Base

A shared library of instructions and solutions for technicians and customers, built on the Runbook Wiki.

## Where it is in the UI

- **Articles**: *RMM → Enterprise Ops → Knowledge Base* (or *Audit → Ask / Wiki / Storm → Knowledge Base*).
- **In tickets**: open any ticket under *Tickets* — use **Insert KB article** below the answer box to put the text of an article into your reply, or **Link KB article** in the right sidebar to record the article that solved the ticket.
- **Customer Portal**: open `/portal/<slug>` (or `/api/v56/portal/view`) — customers see a **Knowledge Base** card with the articles marked for them.

## What it does

- **Categories & tags**: group articles by category (with autocomplete from existing categories), add up to 12 tags, and filter by search text, category, or visibility.
- **Visibility levels**:
  - **Draft**: work in progress, visible only to technicians inside Z9.
  - **Technicians only**: internal instructions, visible to technicians inside Z9 (default for new and older runbooks).
  - **Customers (Portal)**: published to the customer portal.
- **Customer scoping**: assign an article to one customer or leave it on **All customers**. In a customer portal (`/portal/<slug>` or `/api/v56/portal/view`), a customer sees only **Customers (Portal)** articles that belong to them or to **All customers** — never another customer's articles, drafts, or technician-only articles.
- **Pictures**: attach up to 8 PNG, JPEG, WebP, or GIF pictures (up to 2 MB each) to any saved article. Attached pictures render as thumbnails inside Z9 and inside the customer portal for customer-visible articles.
- **Encrypted passwords stay internal**: the optional password/secret field is encrypted at rest (`runbook-secret-v1`) and requires Step-Up confirmation to reveal in Z9. Passwords are never included in customer portal pages, portal API responses, or one-click ticket reply inserts.
- **Ticket links**: link a ticket to the article that solved it (`Solved by article` in the ticket sidebar), or insert an article into the ticket reply box (which also links the article if none is linked yet). Only articles with **Customers (Portal)** can be inserted, because the text can go to the customer. In both lists are the articles for all customers and those of the ticket's customer.

## Where the data is stored

- Articles and metadata: `runbook_wiki.json` in the Z9 data folder.
- Attached pictures: `wiki_images/` in the Z9 data folder (deleted automatically when the picture or its article is removed).
- Ticket-to-article links: stored on each ticket in `v57_enterprise.json`.
- The offsite backup contains the articles and their pictures, together with the other pictures up to 16 MB.

## Limitations & what is not supported

- An answer in a ticket can have 2,000 characters, so a longer article has to be shortened there. Its pictures are not inserted.
- Article bodies are rendered as plain/preformatted text in Z9 and the customer portal (no rich WYSIWYG formatting or inline Markdown image embedding yet).
- Pictures are attached after an article is saved once.
- Changing an article's secret still requires Step-Up to reveal; secrets cannot be shared with customers.
