# Ask Z9

Ask a question about your devices and computers in plain words, find out what is wrong with a computer, or have an action prepared that you confirm with one click.

## Where in the UI

- **Ctrl+K** (or **⌘K**, or **/**): type your question and choose **Ask Z9: …** at the end of the list.
- *Audit → Ask / Wiki / Storm → Ask My Network*

## Ask for devices and computers

You can ask in English and in the language of the page. For example:

- *Windows servers under 15 % disk or waiting for a restart*
- *endpoints without BitLocker*
- *stopped services on linux*
- *offline switches or routers*

These things can be asked about computers with an agent: free disk space, memory and CPU in use, waiting updates, a waiting restart, stopped services, disk encryption, antivirus, and online or offline. Devices on the map are found by name, address, maker and kind.

Above the results stands what Z9 looked for, and each computer shows why it is in the list. Check this when a result surprises you:

- **Not used, because no endpoint has it**: Z9 didn't understand this word and left it out.
- **Not in the list, because they never reported this**: these computers may or may not match. Their agent hasn't said.

"Or" divides a question into parts, and one of them is enough. Words such as *Windows servers* count for all parts.

## What is wrong with a computer

Press **What is wrong?** next to a computer, or ask *what is wrong with SRV-01*. You see in one list:

- what the computer reports: less than 15 % free disk space, stopped services, a waiting restart, encryption or antivirus that is off, memory or CPU over 90 %, and waiting updates
- the most frequent errors in its event log in the last 7 days
- what was done to it from Z9 in the last 7 days, and by whom
- whether its disk space, services, disk encryption, antivirus or event log are unknown, because it never reported them

With [Local AI](local-ai-and-reports.md) on, **Summarise with AI** puts the list into a few sentences.

## Have an action prepared

Ask for one of these four actions and name one computer:

| Example | What it does | Needs the RMM permission |
|---|---|---|
| *restart the service Spooler on SRV-01* | Restarts the service | Script Runner |
| *isolate SRV-01* | Cuts the computer off from the network, see [Endpoint checks](endpoint-checks.md) | Script Runner |
| *maintenance for SRV-01 2 hours* | Mutes its alerts from now on for that time | Update Scheduler |
| *open a ticket for SRV-01: printer is broken* | Opens a ticket for the computer and its customer | RMM Read-Only |

Z9 shows a card with what it will do. You can change the text in it. **Nothing happens until you press the button** and confirm with your PIN or password, a passkey or single sign-on. The confirmation can't be switched off for these actions. A computer that somebody else has locked in the [War Room](war-room-alerts-and-reports.md) can't be restarted or isolated.

Anything else is not offered, such as restarting a whole computer, deleting something or running a script.

## With and without Local AI

Everything works without a model: Z9 then looks for keywords. With Local AI on, the model reads your question first and turns it into the same filters. If that finds nothing, Z9 tries the keywords.

- For a question, only the text of the question is sent to the model.
- For **Summarise with AI**, the name and system of the computer and the whole list are sent, with the texts of the errors and the names of the people who made the changes. Nothing is sent before you press the button.
- The model can only choose among the filters and the four actions above. It never starts an action, and Z9 doesn't take scripts from it. A service that the model names must also stand in your question.

## Who sees what

- Computers appear only for RMM roles that may view endpoints, and only those of the role's customers.
- Each action needs its permission. The card can appear without it, but the action is refused. Your RMM role decides, so you don't need the permission to change settings.
- Every action is in the RMM audit log, with the name of who confirmed it.

## Where data is stored

Questions and answers aren't stored.

## Not tested yet

- The questions and summaries were tested with prepared model answers, not yet with real models.

## Program files

- `modules/map/z9_ask_network.py`: Ask My Network: a keyword search over the map and the RMM endpoints, in the languages of the pages
- `modules/rmm/z9_ask_words.py`: What a question to Ask Z9 asks about endpoints: disk space, memory, waiting restarts, stopped services, encryption and so on
- `modules/rmm/z9_ask_summary.py`: The short list for "what is wrong with this computer?"
- `modules/rmm/z9_ask_actions.py`: Actions in Ask Z9: reads a request as a proposal, and carries out what a person has confirmed
- `modules/map/z9_map_query.py`: Finds devices on the map by a question in words
