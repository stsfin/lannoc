# Customers, groups, schedules, log alerts and roles

The tabs of the RMM page beside *Endpoints*. They save to `rmm_agents.json` in the data folder.

## Customers and sites

*RMM → Customers & Onboarding* keeps the customers and their sites. An endpoint gets its customer when it is enrolled, on its own page, or with *Assign Customer / Site*.

To see the endpoints and tickets of one customer or site, choose it on top of the [sidebar](sidebar.md#customer-and-site), or with the customer filter of the endpoint list when the tabs are in the top bar.

Deleting a customer does not delete endpoints. They lose the customer, and the onboarding rules for it are switched off.

## Onboarding: what runs on new endpoints

A rule runs a script, installs apps or installs updates **once** after an endpoint is enrolled. Customer, site, role and system decide which endpoints it applies to.

- A new rule does not touch endpoints that were enrolled before it.
- The endpoint needs remote execution. If that is switched on later, Z9 tries again, at most every 10 minutes.
- PowerShell rules are left out on Linux and macOS, and Bash rules on Windows.

## Asset groups

*RMM → Asset Groups & Scheduled Runs*. A group holds endpoints you tick, endpoints that match its filters, or both.

- Filters are customer, site, role and system. All of them have to match, and new endpoints that match join by themselves.
- A group can have its own list of watched files (up to 20). An endpoint with a list of its own uses that one.
- Deleting a group switches off the schedules that use it.

## Schedules

A schedule runs a script, a flow or updates on endpoints or a group, from every 15 minutes to once a week.

- *First run at* sets the time of day, in your own time zone. Later runs keep it, also when summer time begins or ends.
- Runs that were missed while Z9 was off are not made up for.
- A script may take 10 minutes, an installation of updates an hour.
- Updates can leave out drivers, service packs, single KBs or packages, restart if needed, wake computers first, and put them to sleep afterwards.
- With *Rolling*, one endpoint runs at a time. See [The endpoint list](managing-endpoints.md#rolling-one-at-a-time).

## Log alerts

*RMM → Log & Event Alerts*. A rule raises an alert when a text or an event number appears in a log.

| Source | How it is checked |
|---|---|
| Windows event log | with each report of the endpoint |
| Linux syslog | with each report of the endpoint |
| A file of your own | by a scan, as often as the pause of the rule, at least 5 minutes apart |

- The same event counts once for each rule. *Pause between alerts* is the shortest time between two alerts of one endpoint.
- Files need an endpoint that is online and has remote execution. A scan reads what is new since the last one. The first scan, and *Run Scan*, read the last 400 lines.
- The text is a regular expression. Expressions that could take for ever, such as `(a+)+`, are refused.

## Roles

*RMM → User Groups (RBAC)*. A role decides what someone may do in RMM, which customers they see, and which tabs of Z9 are shown.

| Built-in role | Sign-in group | May |
|---|---|---|
| Admins | Administrators | everything |
| Tech | Network Engineers | see, Remote Desktop with consent, scripts, scheduled scripts, Ansible, updates |
| Support | Operators | see, Remote Desktop with consent |
| Viewer | Viewers | see |

- *Sign-in groups* are the groups of the [accounts](accounts.md#what-an-account-may-do), or the ones single sign-on gives. Each user can use the roles that name one of their groups. Someone without such a role has no access to RMM.
- Someone with several roles chooses one at the top of the page. After signing in with an [emergency code](break-glass.md), you can choose any role there.
- No customer ticked means all customers.
- To limit a single person, also to sites or to only looking, see [Limits of one account](accounts.md#limits-of-one-account).
- The role alone decides what an account may do with endpoints. A role that may do more than see can also open and change tickets; deleting one needs the right `settings:write` in the sign-in group. That right is also needed for customers, roles, the relay server of Remote Desktop, quick jobs, installing app updates, LAPS, software policies, USB rules, files and configuration files of endpoints, and MDM.
- Someone who may change settings and roles can also give their own role more permissions. Give *Settings & roles* only to administrators.

## Program files

- `modules/rmm/z9_rmm_customers.py`: Customers and their sites, and which endpoints a role limited to some customers may reach
- `modules/rmm/z9_rmm_asset_groups.py`: Groups of endpoints: who is in one, by hand or by a filter, and sending a script to an endpoint or a group
- `modules/rmm/z9_rmm_schedules.py`: Scripts, flows and updates by a schedule, and what is coming up for an endpoint
- `modules/rmm/z9_rmm_log_alerts.py`: Rules that raise an alert when a text appears in the event log, syslog or a log file of an endpoint
- `modules/rmm/z9_rmm_event_log.py`: The event logs the Windows agents send, one file per endpoint in rmm_event_logs/
- `modules/rmm/z9_rmm_roles.py`: Who may do what in RMM: the roles with their permissions, the customers each role sees, and the refusals
- `modules/rmm/z9_rmm_onboarding.py`: Rules for new endpoints: a script, updates or apps that run once after an endpoint is enrolled
