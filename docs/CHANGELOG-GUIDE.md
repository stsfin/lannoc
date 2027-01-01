# How to write the changelog

`CHANGELOG.md` is read by the people who run Z9, not by the people who write it. An entry tells them what they notice after the update. How it was built belongs in the commit.

## Before you write an entry

An entry is a promise that something works. Check it in the running program first, from end to end:

1. **Something calls it.** Search for a caller of the function outside its own tests. A function that only a test calls does nothing.
2. **The data arrives.** Search for the code that writes each field you read. A made-up value in a test does not prove that a real agent, device or page sends it.
3. **The route answers.** It is in `ROUTES`, and a test calls it over HTTP with `LiveServerCase`.
4. **The page shows it.** The button, field or card is there, and its element IDs match the code.
5. **It may only be done by the right person.** A route that changes something checks the permission. A risky one also asks for a fresh confirmation (PIN or password, passkey or single sign-on).
6. **Errors are visible.** No `except: pass`. What goes wrong is shown to the user or written to the log.
7. **The full test suite passes**, not only the tests of what you touched: see [TESTING-GUIDE.md](TESTING-GUIDE.md).

If a part is missing, leave it out of the entry and write it in `docs/ROADMAP.md`: what *exists*, and what is still *to do*. Delete a roadmap item only when all of it works. If something was never tried on a real device, say so, and add it to `docs/TO-TEST.md`.

## Where it goes

New entries go under `## [Unreleased]`, in one of these sections, in this order:

| Section | What belongs there |
| --- | --- |
| `### Security` | Protects against misuse, or closes a hole |
| `### Added & Changed` | New, or works differently than before |
| `### Fixed` | Was broken and works now |

A new feature is never under *Fixed*. Leave out a section that would be empty. Do not change the text of a version that is already released, except to correct it.

## The form

```markdown
- **Short Title**: what you can do now, or what is different. What was wrong before, if it was a fix. See [the manual](docs/manual/page.md#heading).
```

- **The title** has two to seven words that a user understands. No protocol numbers, no lists joined with `&`, no brackets.
- **The text** has one to three short sentences. A fourth only for a limit or a step the user has to take.
- **Say what changes for the user**, not what was added to the code. Begin with what they see: the card, the button, the alert.
- **For a fix**, say what went wrong and when, so that people recognise their own problem.
- **Name the menu** in italics, as it is written on the page: *Settings → Security*.
- **Link the manual page** of a new or changed feature at the end, at the right heading. If there is no page yet, write it first. A small fix needs no link.
- **One change per entry.** Two things that have nothing to do with each other are two entries.
- **Say what the user has to do**, if anything: reinstall an agent, turn a switch on, keep a key safe.

## What to leave out

- Names of functions, variables, settings keys and database columns
- Names of program files such as `.py` and `.js`, and lists of routes. The `.py` files of a feature stand in its manual page, under *Program files* ([how to write a page](manual/README.md#how-to-write-a-page))
- RFC numbers, hash and encryption names, unless the user has to choose one
- "Added `file.py`", "wired into", "now supports", "unified", "canonical", "pipeline"
- Praise: "robust", "seamless", "powerful", "fully", "strict", "pure Python"
- "across all 41 languages": every text is in all languages, that is a rule and not news
- Phase, batch and step numbers
- Real addresses, device names and network names

## Examples

**A fix**

Bad:

> - **HTTP Port Not Shared on Windows**: Set `allow_reuse_address = os.name != "nt"` on `_MapHTTPServer` (`serve_map.py`), matching the HTTPS listener (`modules/core/z9_tls.py`), so a second process on Windows can no longer silently bind the same HTTP port.

Good:

> - **Two Servers on One Port**: on Windows, a second program could take the same HTTP port without an error, and requests went to either one. The second one gets an error now, as with HTTPS.

**A new feature**

Bad:

> - **Chunked Scanning for Networks Larger Than /24**: `run_quick_scan()` (`serve_map.py`) now scans subnets larger than `/24` (up to `/20`, 4,094 hosts) in `/24`-sized 254-host chunks (`_iter_scan_chunks`), capturing ARP entries after each chunk to avoid kernel neighbor-table eviction.

Good:

> - **Scanning Larger Networks**: a scan covers networks up to /20 (4,094 addresses), one part after the other. Before, it stopped after 254.

**A feature that is only partly done**

Bad:

> - **DNS & C2 Threat-Feed Radar**: matches endpoint open connections, DNS queries and file hashes against Abuse.ch.

No agent sends connections, DNS queries or file hashes, so this never found anything.

Good, after comparing the addresses that Z9 really has:

> - **Traffic to Known Bad Addresses**: a card in *Audit* compares the addresses in your NetFlow and sFlow traffic with the public lists of abuse.ch, and alerts when a device talks to one.

And in `docs/ROADMAP.md`:

> - **Threat lists for DNS names, files and endpoints**: *exists*: the addresses in NetFlow and sFlow traffic are compared. *To do*: DNS queries, open connections and file hashes of endpoints. No agent reports them yet.

## Last check

Read the entry aloud to somebody who uses Z9 but has never seen its code. If they ask "and what does that mean for me?", write it again.
