# Auto-assignment rules, probes and Quick Jobs

*RMM → Ops & Radars → Rules, Probes & Quick Jobs*, and the same tab under *RMM → Policies & PSA*.

## Auto-assignment rules

A rule gives endpoints a policy folder, services to watch, or both.

- It compares the operating system, host name, installed software, services or the start of the IP address with your text. Upper and lower case do not matter.
- Rules run when an endpoint checks in, at most every 5 minutes, and at once for all with *Run Rules Now*.
- When several rules match, the last one names the policy folder. The services of all of them are added.
- What somebody chose by hand stays: a folder given to the endpoint is not replaced, and a service taken off its watch list does not come back.
- Deleting a rule leaves the folder and services it gave.

## Probes

The Z9 server reads each probe once a minute.

| Kind | Address | Value |
|---|---|---|
| SNMP OID | host or IP, OID in numbers, community (`public` when empty) | the number the OID holds, over SNMP v2c |
| TCP port | `host:port` | time to connect, in ms |
| HTTP(S) URL | the full address | time to answer, in ms |

- *Warning at* and *Critical at* are limits above or below the value. Leave both empty to be told only when there is no answer.
- A probe has to stay past its limit for the *sustained* minutes (5 unless you change it) before a ticket opens. Until then it shows *pending breach*. The ticket closes when the probe is OK again, or when you delete it.
- No answer counts as critical. So does an OID that holds no number, with a text of its own.
- For a web page every answer below 500 counts as up, a sign-in page too. The certificate is not checked.

## Quick Jobs

One script on up to 200 endpoints.

- Pick endpoints (several with Ctrl), PowerShell or Bash, and write the script. Z9 asks for a fresh confirmation.
- Online endpoints run it at once. Offline ones run it when they check in again. *Cancel* takes the job away from those that still wait.
- The list shows the result of each endpoint, with its exit code. It holds the last 30 jobs.
- A script is stopped after 1 minute. For longer ones use *Scripts* on the endpoint, or a [scheduled run](rmm-customers-groups-roles.md).

## Permissions and data

- Quick Jobs need the right *Scripting*. A role that is limited to some customers sees only jobs for their endpoints, and cannot change rules or probes, because those work for everybody.
- The SNMP community is a password: the page never shows it again after saving.

## Program files

- `modules/rmm/z9_endpoint_rules.py`: Rules that give endpoints a policy folder and services to watch, when they check in
- `modules/rmm/z9_custom_probes.py`: Probes of your own: an SNMP value, or the answer time of a port or web page, read every minute
- `modules/rmm/z9_quick_jobs.py`: Quick Jobs: one script on several endpoints
