# The endpoint list, updates and scripts

*RMM → Endpoints* lists every computer with an agent, and the [network probes](network-probes.md). An endpoint is **online** when it has reported in the last 3 minutes.

## The list

- Search by name, address, system or site, and filter by online, offline, updates and alerts. Click a column header to sort.
- In front of each name are an icon for the type of device and a dot for its status. Point at the icon to read the type: server, server (VM), desktop, desktop (VM), laptop, single-board computer, network probe, TrueNAS or Proxmox.
- *Columns* chooses what is shown, also whether the icon and the dot are there. The choice is kept in this browser.
- *Device type* is *Server (VM)* or *Desktop (VM)* for a virtual machine, such as a desktop of RDS or AVD. Real hardware is *Server (HW)*, *Desktop*, *Laptop* or *SBC* (single-board computer, such as a Raspberry Pi). Network probes are *Probe*. Whether an endpoint is a server or a workstation is its role, which you can change on its page.
- Click a row to open the endpoint. The arrows in its page go to the next one of the filtered list.
- *Notes* are on the tab *Overview*, under *Details*: up to 4,000 characters, for example where the computer stands or who to call. Writing them needs the permission for managing agents; everyone who sees the endpoint can read them, so leave out passwords. The search of the list and *Search All* find them. Network probes and TrueNAS hosts have theirs on their own page.
- The page is drawn again when new data comes in. What you have typed, opened or scrolled to stays.

## Several endpoints at once

Tick endpoints in the list. The bar says how many are chosen, and how many of them the filter hides. At most 500 at a time.

| Action | What it does |
|---|---|
| Install Updates | installs everything that is not blocked |
| Run Script | PowerShell goes only to Windows, Bash only to Linux and macOS |
| Force Agent Update | tells the agents to update themselves |
| Assign Customer / Site | changes only what you choose |
| Restart | restarts the computers |

Installing updates, updating the agent and restarting ask first. Afterwards the page says how many endpoints were skipped, for example because remote execution is off.

### Rolling (one at a time)

For updates, scripts and restarts. The next endpoint starts when the one before has finished without an error.

- The run stops at the first failure. The endpoints after it are left alone.
- After a restart, Z9 waits up to 15 minutes until the endpoint is back.
- An endpoint that does not fetch its command within 5 minutes stops the run. Leave out computers that are switched off.
- *Abort* ends the run. A command that has already started is not stopped.

## Updates of one endpoint

The tab *Patching* shows what the endpoint found when it last searched.

- *Scan Updates* searches again. *Install Selected* and *Install All Unblocked* install, and search again when they are done. The page shows whether the command is waiting or running, also when you come back later.
- *Block* keeps one update off this endpoint, also in *Install All Unblocked* and in schedules.
- An installation may take up to an hour.
- Without a package manager that Z9 knows, updates are not available for that endpoint.

## Scripts on one endpoint

The tab *Scripts* sends a script that you wrote, or one from the library. It needs remote execution and the permission *Script Runner*.

- Every command is signed for that endpoint, and the endpoint refuses one that is older than 60 seconds or comes a second time.
- *Runtime variables* such as `SERVICE=nginx` are set before the script starts.
- With a local AI model set up, *Draft Script* and *Explain Script* help. A draft is only put into the text field. Read it before you send it.
- Results are in the tab *Activity*, under the command history.

Services, watched files and the other tabs are in [Checks and actions on one endpoint](endpoint-checks.md).

## Suggested links to the map

When an endpoint looks like a device on the map, a banner above the list offers to link the two. The device's box on the map then shows what the agent reports.

## Tickets & KB on an endpoint

The tab *Tickets & KB* on the page of an endpoint shows:

- **Linked tickets**: those of this endpoint, and tickets of the same customer with its IP address. *New ticket* starts one with the endpoint and its customer filled in.
- **Linked KB articles**: articles about this endpoint, articles that solved one of its tickets, and those linked on its page in the [CMDB](cmdb.md).
- **Similar tickets and suggested articles**: they have a word in common with a stopped service or alert, the model or system, or a program on this endpoint. The label says which. Solved tickets come first when they fit equally well.

You see only tickets and articles of customers that your account may see.

## Not possible

- The list is not divided into pages.
- A script cannot be stopped from the page once it runs. It ends by its own time limit.

## Program files

- `modules/rmm/z9_rmm_endpoint_list.py`: The list of endpoints for the console, without their keys, and the same list as a CSV file
- `modules/rmm/z9_rmm_checkin.py`: The check-in of an endpoint: stores what the agent reports, and answers with its commands, updates and settings
- `modules/rmm/z9_rmm_updates.py`: Updates of the operating system and its packages on an endpoint: looking for them, installing them and leaving out the blocked ones
- `modules/rmm/z9_rmm_command_queue.py`: Signed commands to the agents: sending, waking the agent, cancelling, the history, the results and the live output
- `modules/rmm/z9_rmm_script_library.py`: The library of scripts: the built-in ones, the saved ones, and scripts that run by themselves on an alert
- `modules/rmm/z9_rmm_bulk_actions.py`: One action on many endpoints: updates, a script, a restart, a new agent, or another customer and site
- `modules/rmm/z9_rmm_endpoint_settings.py`: Settings of one endpoint: remote control on or off, its customer and place, notes, and which disks count
- `modules/rmm/z9_custom_fields.py`: Custom fields of endpoints and customers, and their values in scripts
- `modules/rmm/z9_rmm_agent_removal.py`: Removing an endpoint: revoke it, delete it, or have the agent uninstall itself first
- `modules/rmm/z9_endpoint_knowledge.py`: Tickets and articles of an endpoint, and similar ones
