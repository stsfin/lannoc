# HTTP API reference

Generated list of every `/api/...` route served by Z9 Control Center, grouped by the Python module that owns it.

- **Total `/api/...` routes**: 1210
- **Signing in**: send the token that the sign-in (`POST /api/v34/business/login`) gives as `X-Z9-Token`, or an API key as `X-Api-Key` or `Authorization: Bearer <key>`. The older names of the headers, `X-LanMap-Token` and so on, [work too](old-names.md).
- **Sign-in** routes that read are open to everybody unless a sign-in is required in *Settings → Security*.
- **Administrator**: an account with the permission for it, or an API key.
- **Confirmation**: needs a fresh confirmation too, sent as `X-Z9-StepUp-Token` (from `POST /api/v56/rmm-agent/step-up`).
- **Switch**: the module switch the route belongs to. Turned off, a module disappears from the page. Its routes only stop answering for `audit`, `devices`, `dns_zones`, `flows`, `integrations`, `iot`, `map`, `ops_radars`, `passwords`, `patching`, `portal`, `psa_billing`, `rack_ipam`, `remote_desktop`, `rmm`, `services_view`, `stats`.
- **Regenerate**: run `py -3 scripts/generate_api_reference.py` after adding or changing routes.

## `aruba_central_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/aruba-central/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/aruba-central/test` | `always` | `settings` | Administrator | Test |

## `aruba_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/aruba/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/aruba/test` | `always` | `settings` | Administrator | Test |

## `azure_client` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v31/azure` | `always` | `read` | Sign-in | Azure overview |
| `GET` | `/api/v31/azure/config` | `always` | `read` | Sign-in | Azure config get |
| `POST` | `/api/v31/azure/config` | `always` | `settings` | Administrator | Azure config post |
| `POST` | `/api/v31/azure/test` | `always` | `settings` | Administrator | Azure test |

## `business_mode` (17)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v34/business/config` | `always` | `read` | Sign-in; administrator for all or part of it | Config get |
| `GET` | `/api/v34/business/me` | `always` | `read` | Sign-in | Me |
| `GET` | `/api/v34/business/prefs` | `always` | `read` | Sign-in | Prefs get |
| `GET` | `/api/v34/business/sessions` | `always` | `read` | Sign-in; RMM role | Sessions get |
| `GET` | `/api/v34/business/users` | `always` | `read` | Sign-in; RMM role | Users get |
| `POST` | `/api/v34/business/config` | `always` | `admin` | Administrator | Config post |
| `POST` | `/api/v34/business/groups` | `always` | `admin` | Administrator | Groups post |
| `POST` | `/api/v34/business/groups/delete` | `always` | `admin` | Administrator | Groups delete |
| `POST` | `/api/v34/business/login` | `always` | `settings` | No sign-in, or a token of its own | Login |
| `POST` | `/api/v34/business/login/approval-status` | `always` | `settings` | No sign-in, or a token of its own | Login approval status |
| `POST` | `/api/v34/business/logout` | `always` | `settings` | No sign-in, or a token of its own | Logout |
| `POST` | `/api/v34/business/migrate` | `always` | `admin` | Administrator | Migrate |
| `POST` | `/api/v34/business/prefs` | `always` | `settings` | Sign-in | Prefs post |
| `POST` | `/api/v34/business/sessions/revoke` | `always` | `admin` | Administrator | Sessions revoke |
| `POST` | `/api/v34/business/test` | `always` | `settings` | Administrator | Test |
| `POST` | `/api/v34/business/users` | `always` | `admin` | Administrator | Users post |
| `POST` | `/api/v34/business/users/delete` | `always` | `admin` | Administrator | Users delete |

## `cert_domain_tracker` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/domains-certs` | `always` | `read` | Sign-in | List |
| `POST` | `/api/domains-certs` | `always` | `settings` | Administrator | {"add": entry} or {"remove": entry} change one entry of the list; {"items": [...]} replaces all of it. |
| `POST` | `/api/domains-certs/check` | `always` | `settings` | Administrator | Check |

## `checkmk_client` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/checkmk/status` | `always` | `read` | Sign-in | Checkmk status |
| `POST` | `/api/v59/checkmk/acknowledge` | `always` | `settings` | Administrator | Checkmk acknowledge |
| `POST` | `/api/v59/checkmk/config` | `always` | `settings` | Administrator | Checkmk config |
| `POST` | `/api/v59/checkmk/downtime` | `always` | `settings` | Administrator | Checkmk downtime |
| `POST` | `/api/v59/checkmk/test` | `always` | `settings` | Administrator | Checkmk test |

## `fiber_ont_client` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v32/fiber` | `always` | `read` | Sign-in | Fiber overview |
| `GET` | `/api/v32/fiber/config` | `always` | `read` | Sign-in; administrator for all or part of it | Fiber config get |
| `POST` | `/api/v32/fiber/config` | `always` | `settings` | Administrator | Fiber config post |
| `POST` | `/api/v32/fiber/test` | `always` | `settings` | Administrator | Fiber test |

## `gcp_client` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v37/gcp/config` | `always` | `read` | Sign-in | Gcp config get |
| `GET` | `/api/v37/gcp/overview` | `always` | `read` | Sign-in | Gcp overview |
| `POST` | `/api/v37/gcp/config` | `always` | `settings` | Administrator | Gcp config post |
| `POST` | `/api/v37/gcp/test` | `always` | `settings` | Administrator | Gcp test |

## `ilo_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/ilo/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/ilo/test` | `always` | `settings` | Administrator | Test |

## `nebula_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/nebula/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/nebula/test` | `always` | `settings` | Administrator | Test |

## `nokia_client` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v24/nokia` | `always` | `read` | Sign-in | Config |
| `GET` | `/api/v24/nokia/services` | `always` | `read` | Sign-in | Services |
| `POST` | `/api/v24/nokia/save` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/v24/nokia/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/v24/nokia/test` | `always` | `settings` | Administrator | Test |

## `rmm_client` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v30/rmm` | `always` | `read` | Sign-in; administrator for all or part of it | Rmm |
| `GET` | `/api/v30/rmm/config` | `always` | `read` | Sign-in; administrator for all or part of it; RMM role | Rmm config get |
| `POST` | `/api/v30/rmm/config` | `always` | `settings` | Administrator | Rmm config |

## `router_fw_client` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/fw/config` | `always` | `read` | Sign-in | Fw config get |
| `GET` | `/api/v38/fw/status` | `always` | `read` | Sign-in | Fw status |
| `POST` | `/api/v38/fw/config` | `always` | `settings` | Administrator | Fw config post |
| `POST` | `/api/v38/fw/test` | `always` | `settings` | Administrator | Fw test |

## `routeros_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/routeros/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/routeros/test` | `always` | `settings` | Administrator | Test |

## `sagemcom_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/sagemcom/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/sagemcom/test` | `always` | `settings` | Administrator | Test |

## `serve_map` (10)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/*` | `always` | `read` | Sign-in | Read  |
| `GET` | `/api/v52/msp/probe*` | `always` | `read` | Sign-in | Read msp probe* |
| `GET` | `/api/v52/probe*` | `always` | `read` | Sign-in | Read probe* |
| `GET` | `/api/v56/rmm-agent/*` | `always` | `read` | Sign-in | Read rmm agent |
| `POST` | `/api/*` | `always` | `settings` | Sign-in | Update / trigger  |
| `POST` | `/api/v30/ansible*` | `always` | `flows` | Sign-in | Update / trigger ansible* |
| `POST` | `/api/v34/business/groups*` | `always` | `admin` | Administrator | Update / trigger business groups* |
| `POST` | `/api/v34/business/sessions*` | `always` | `admin` | Sign-in | Update / trigger business sessions* |
| `POST` | `/api/v34/business/users*` | `always` | `admin` | Administrator | Update / trigger business users* |
| `POST` | `/api/v56/rmm-agent/*` | `always` | `rmm` | Sign-in | Update / trigger rmm agent |

## `snmp_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/snmp/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/snmp/test` | `always` | `settings` | Administrator | Test |

## `ssh_host_keys` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/ssh/known-devices` | `always` | `read` | Sign-in | Known |
| `POST` | `/api/ssh/known-devices/forget` | `always` | `settings` | Administrator | Forget |

## `swos_client` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/swos/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/swos/test` | `always` | `settings` | Administrator | Test |

## `z9_account_pin` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v34/business/login/phone` | `always` | `settings` | No sign-in, or a token of its own | The first step without a password: the phone of the account is asked. The answer is the same for a name that does not exist. |
| `POST` | `/api/v34/business/login/pin` | `always` | `settings` | No sign-in, or a token of its own | A session for the PIN: in a browser that knows the account, or after its phone has said yes. |
| `POST` | `/api/v64/android-companion/page` | `always` | `settings` | No sign-in, or a token of its own | Lets the page inside Z9 Companion ask for the PIN only: the paired phone is the other half of the sign-in. |
| `POST` | `/api/v90/account/lock` | `always` | `settings` | Sign-in | Ends the session and keeps the browser known, so that the PIN opens it again. |
| `POST` | `/api/v90/account/pin` | `always` | `settings` | Sign-in; confirmation | Set |

## `z9_admin_pin_routes` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/auth/status` | `always` | `read` | No sign-in | Status |
| `GET` | `/api/v37/security/require-login` | `always` | `read` | No sign-in | Require login get |
| `POST` | `/api/auth/api-key` | `always` | `admin` | Administrator with an account | Api key |
| `POST` | `/api/auth/lock` | `always` | `admin` | No sign-in, or a token of its own | Lock |
| `POST` | `/api/auth/setup` | `always` | `admin` | No sign-in, or a token of its own | Setup |
| `POST` | `/api/auth/setup-restore` | `always` | `admin` | No sign-in, or a token of its own | Setup restore |
| `POST` | `/api/auth/unlock` | `always` | `admin` | No sign-in, or a token of its own | Unlock |
| `POST` | `/api/v37/security/require-login` | `always` | `admin` | Administrator | Require login post |

## `z9_ai_chat` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v45/ai/chat` | `always` | `settings` | Administrator | Ai chat |

## `z9_ai_flow_builder` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v51/ai/build-flow` | `always` | `settings` | Administrator | Ai build flow |

## `z9_ai_reports` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v51/ai/exec-summary` | `always` | `settings` | Administrator | Ai exec summary |
| `POST` | `/api/v51/ai/explain` | `always` | `settings` | Administrator | Ai explain |
| `POST` | `/api/v51/ai/incident-report` | `always` | `settings` | Administrator | Ai incident report |

## `z9_airgap_bundle` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/airgap/export-audit` | `always` | `read` | Sign-in | Export |
| `GET` | `/api/v61/airgap/site` | `always` | `read` | Sign-in | Site |
| `GET` | `/api/v61/airgap/sites` | `always` | `read` | Sign-in | Sites |
| `POST` | `/api/v61/airgap/delete` | `always` | `settings` | Administrator | Delete |
| `POST` | `/api/v61/airgap/import-audit` | `always` | `settings` | Administrator | Import |

## `z9_alert_choices` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v90/account/alerts` | `always` | `read` | Sign-in | Which alerts reach your own phone and browsers. |
| `POST` | `/api/v90/account/alerts` | `always` | `settings` | Sign-in | Choose which alerts reach your own phone and browsers. |

## `z9_alert_correlation` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/alert-correlation/config` | `always` | `read` | Sign-in | Config get |
| `GET` | `/api/v63/alert-correlation/evaluate` | `always` | `read` | Sign-in | Evaluate |
| `POST` | `/api/v63/alert-correlation/ack` | `always` | `settings` | Administrator | Ack |
| `POST` | `/api/v63/alert-correlation/config` | `always` | `settings` | Administrator | Config save |
| `POST` | `/api/v63/alert-correlation/evaluate` | `always` | `settings` | Administrator | Evaluate given |

## `z9_alert_routes` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/alerts/history` | `always` | `read` | Sign-in | History |
| `POST` | `/api/alerts/ack` | `always` | `settings` | Administrator | Ack |
| `POST` | `/api/alerts/test` | `always` | `settings` | Administrator | Test |

## `z9_alert_routing` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/alerts/routing` | `always` | `read` | Sign-in | Alert routing get |
| `POST` | `/api/v38/alerts/routing` | `always` | `settings` | Administrator | Alert routing post |
| `POST` | `/api/v38/alerts/test-channel` | `always` | `settings` | Administrator | Alert test channel |

## `z9_alert_tickets` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/psa/alerts/autoclose` | `psa_billing` | `settings` | Administrator | Psa alerts autoclose |
| `POST` | `/api/v56/psa/alerts/dedup` | `psa_billing` | `settings` | Administrator | Psa alerts dedup |

## `z9_android_companion` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v64/android-companion/devices` | `always` | `read` | Sign-in; administrator for all or part of it | Devices |
| `GET` | `/api/v64/android-companion/stream` | `always` | `read` | No sign-in | Stream |
| `POST` | `/api/v64/android-companion/action` | `always` | `settings` | No sign-in, or a token of its own | Action |
| `POST` | `/api/v64/android-companion/pair` | `always` | `settings` | No sign-in, or a token of its own | Pair |
| `POST` | `/api/v64/android-companion/pair-start` | `always` | `settings` | Administrator; confirmation | Pair start |
| `POST` | `/api/v64/android-companion/revoke` | `always` | `settings` | Administrator; RMM role | Revoke |
| `POST` | `/api/v64/android-companion/test` | `always` | `settings` | Administrator | Only to the phones of who asks. |

## `z9_annotations` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/annotations` | `always` | `read` | Sign-in | Annotations get |
| `POST` | `/api/v29/annotations` | `always` | `map` | Administrator, or `map:write` | Annotations post |

## `z9_ansible` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/ansible/inventory` | `always` | `read` | Sign-in | Inventory |
| `GET` | `/api/v30/ansible/jobs` | `always` | `read` | Sign-in; RMM role | Jobs |
| `GET` | `/api/v30/ansible/playbooks` | `always` | `read` | Sign-in | Playbooks get |
| `POST` | `/api/v30/ansible/adhoc` | `always` | `flows` | Administrator | Adhoc |
| `POST` | `/api/v30/ansible/node-vars` | `always` | `flows` | Administrator | Node vars |
| `POST` | `/api/v30/ansible/playbooks` | `always` | `flows` | Administrator | Playbooks post |
| `POST` | `/api/v30/ansible/run` | `always` | `flows` | Administrator | Run |

## `z9_ansible_bridge` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v30/ansible/bridge` | `always` | `read` | Sign-in; administrator for all or part of it | Bridge get |
| `POST` | `/api/v30/ansible/bridge/config` | `always` | `flows` | Administrator; RMM role | Bridge config |
| `POST` | `/api/v30/ansible/bridge/trigger` | `always` | `flows` | Administrator | Bridge trigger |

## `z9_api_tokens` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v65/api-tokens` | `always` | `read` | Sign-in | List |
| `POST` | `/api/v65/api-tokens/create` | `always` | `admin` | Sign-in | Create |
| `POST` | `/api/v65/api-tokens/revoke` | `always` | `admin` | Sign-in | Revoke |
| `POST` | `/api/v65/api-tokens/rotate` | `always` | `admin` | Sign-in | Rotate |

## `z9_app_patching` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/app-patching/policy` | `rmm` | `read` | Sign-in | Policy |
| `POST` | `/api/v62/app-patching/policy` | `rmm` | `rmm` | Administrator | Policy save |
| `POST` | `/api/v62/app-patching/run` | `rmm` | `rmm` | Administrator; confirmation | Run |

## `z9_app_vulnerabilities` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v86/cve/report` | `audit` | `read` | Sign-in | Cve report |
| `POST` | `/api/v86/cve/feed-config` | `audit` | `settings` | Administrator | Cve feed config |
| `POST` | `/api/v86/cve/patch` | `audit` | `rmm` | Administrator | Cve patch |
| `POST` | `/api/v86/cve/scan` | `audit` | `scans` | Administrator | Cve scan |
| `POST` | `/api/v86/cve/sync` | `audit` | `settings` | Administrator | Cve sync |

## `z9_arp_guard` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v42/arp-guard` | `always` | `read` | Sign-in | Arp guard |
| `POST` | `/api/v42/arp-guard/approve` | `always` | `settings` | Administrator | Arp guard approve |

## `z9_ask_actions` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/rmm-agent/ask/act` | `rmm` | `rmm` | Administrator; confirmation | Act |

## `z9_ask_network` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/ask` | `map` | `read` | Sign-in; RMM role | Ask |

## `z9_ask_summary` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/ask/summary` | `rmm` | `read` | Sign-in | Summary |

## `z9_asset_register` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v40/assets` | `always` | `read` | Sign-in | Assets get |
| `GET` | `/api/v40/assets.csv` | `always` | `read` | Sign-in | Assets csv |
| `POST` | `/api/v40/assets/save` | `always` | `map` | Administrator | Assets save |

## `z9_asus_sync` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/asus-live` | `always` | `read` | Sign-in | Live |
| `GET` | `/api/asus-status` | `always` | `read` | Sign-in | Status |
| `GET` | `/api/asus-stream` | `always` | `read` | Sign-in | The live figures as Server-Sent Events, until the viewer leaves or the server stops. |
| `GET` | `/api/new-devices` | `always` | `read` | Sign-in | New devices |
| `POST` | `/api/asus-sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/asus-test` | `always` | `settings` | Administrator | Test |

## `z9_audio_alerts` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/audio/config` | `always` | `read` | Sign-in | Audio get |
| `GET` | `/api/v49/audio/events` | `always` | `read` | Sign-in | Audio events |
| `POST` | `/api/v49/audio/config` | `always` | `settings` | Administrator | Audio save |

## `z9_backup_audit` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/backup-audit` | `always` | `read` | Sign-in | Audit |
| `POST` | `/api/v50/dr-drill` | `always` | `settings` | Administrator | Drill |

## `z9_backup_routes` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/backups` | `always` | `read` | Sign-in | List |
| `GET` | `/api/backups/download` | `always` | `read` | Sign-in; administrator for all or part of it | Download |
| `GET` | `/api/backups/offsite-config` | `always` | `read` | Sign-in; administrator for all or part of it | Offsite config |
| `POST` | `/api/backups` | `always` | `settings` | Administrator | Create |
| `POST` | `/api/backups/offsite-config` | `always` | `settings` | Administrator | Offsite config save |
| `POST` | `/api/backups/offsite-sync` | `always` | `settings` | Administrator | Offsite sync |
| `POST` | `/api/backups/restore` | `always` | `admin` | Administrator | Restore |

## `z9_baseline_routes` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/baseline` | `always` | `settings` | Administrator | Baseline |

## `z9_blame_meter` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/blame-meter` | `stats` | `read` | Sign-in | Blame meter |

## `z9_branding` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v48/branding` | `always` | `read` | Sign-in | Branding get |
| `GET` | `/api/v48/branding/logo` | `always` | `read` | Sign-in | Branding logo |
| `POST` | `/api/v48/branding` | `always` | `settings` | Administrator | Branding save |
| `POST` | `/api/v48/branding/reset` | `always` | `settings` | Administrator | Branding reset |

## `z9_break_glass` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/auth/break-glass` | `always` | `admin` | No sign-in, or a token of its own | Break glass |

## `z9_bundle_routes` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/export-bundle` | `always` | `read` | Sign-in; RMM role | Export zip |
| `GET` | `/api/v26/bundle/export` | `always` | `read` | Sign-in; RMM role; confirmation | Export |
| `POST` | `/api/import-bundle` | `always` | `admin` | Administrator; RMM role | Import zip |
| `POST` | `/api/v26/bundle/import` | `always` | `admin` | Administrator; RMM role; confirmation | Import |

## `z9_cable_book` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/cable-book` | `always` | `read` | Sign-in | Cable list |
| `GET` | `/api/v45/cable-book/labels` | `always` | `read` | Sign-in | Cable labels |
| `POST` | `/api/v45/cable-book` | `always` | `map` | Administrator | Cable save |
| `POST` | `/api/v45/cable-book/delete` | `always` | `map` | Administrator | Cable delete |

## `z9_cable_labels` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/cable-qr-labels` | `map` | `read` | Sign-in | Labels |

## `z9_cameras` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/cameras` | `always` | `read` | Sign-in | Cameras list |
| `GET` | `/api/v46/cameras/snapshot` | `always` | `read` | Sign-in | Cameras snapshot |
| `POST` | `/api/v46/cameras` | `always` | `settings` | Administrator | Cameras save |
| `POST` | `/api/v46/cameras/delete` | `always` | `settings` | Administrator | Cameras delete |
| `POST` | `/api/v46/cameras/discover` | `always` | `settings` | Administrator | Cameras discover |

## `z9_canary_ports` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/canary` | `audit` | `read` | Sign-in | Canary get |
| `POST` | `/api/v46/canary/clear` | `audit` | `settings` | Administrator | Canary clear |
| `POST` | `/api/v46/canary/config` | `audit` | `settings` | Administrator | Canary config |

## `z9_change_feed` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/changes` | `always` | `read` | Sign-in | Changes |

## `z9_change_log` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/changes` | `map` | `read` | Sign-in | Changes list |
| `POST` | `/api/v46/changes` | `map` | `settings` | Administrator | Changes save |
| `POST` | `/api/v46/changes/delete` | `map` | `settings` | Administrator | Changes delete |

## `z9_cis_benchmark` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/security/cis-benchmark` | `audit` | `read` | Sign-in | Cis get |
| `POST` | `/api/security/cis-benchmark/fix-safe` | `audit` | `settings` | Administrator; confirmation | Cis fix safe |
| `POST` | `/api/security/cis-benchmark/scan` | `audit` | `scans` | Administrator; confirmation | Cis scan |

## `z9_client_networks` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/workspaces` | `always` | `read` | Sign-in | Workspaces get |
| `POST` | `/api/v50/workspaces` | `always` | `settings` | Administrator | Workspaces post |
| `POST` | `/api/v50/workspaces/switch` | `always` | `settings` | Sign-in | Workspaces switch |

## `z9_cloud_accounts` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v33/cloud` | `always` | `read` | Sign-in | Cloud overview |
| `GET` | `/api/v33/cloud/config` | `always` | `read` | Sign-in | Cloud config get |
| `POST` | `/api/v33/cloud/config` | `always` | `settings` | Administrator | Cloud config post |

## `z9_cloud_backup` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/cloud-backup/config` | `always` | `read` | Sign-in; administrator for all or part of it | Cloud backup get |
| `GET` | `/api/v52/cloud-backup/download.zip` | `always` | `read` | Sign-in; administrator for all or part of it | Cloud backup zip |
| `POST` | `/api/v52/cloud-backup/config` | `always` | `settings` | Administrator | Cloud backup save |
| `POST` | `/api/v52/cloud-backup/run-gdrive` | `always` | `settings` | Administrator | Cloud backup gdrive |
| `POST` | `/api/v52/cloud-backup/run-truenas` | `always` | `settings` | Administrator | Cloud backup truenas |

## `z9_cmdb` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/cmdb/config` | `always` | `read` | Sign-in | Cmdb get |
| `GET` | `/api/v49/cmdb/options` | `always` | `read` | Sign-in | Cmdb options |
| `POST` | `/api/v49/cmdb/config` | `always` | `settings` | Administrator | Cmdb save |
| `POST` | `/api/v49/cmdb/push-apply` | `always` | `settings` | Administrator; confirmation | Cmdb push apply |
| `POST` | `/api/v49/cmdb/push-preview` | `always` | `settings` | Administrator | Cmdb push preview |
| `POST` | `/api/v49/cmdb/sync` | `always` | `settings` | Administrator | Cmdb sync |
| `POST` | `/api/v49/cmdb/test` | `always` | `settings` | Administrator | Cmdb test |

## `z9_cmdb_edit` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/cmdb/item/delete` | `always` | `map` | Sign-in | Delete |
| `POST` | `/api/cmdb/item/details` | `always` | `map` | Sign-in | Details |
| `POST` | `/api/cmdb/item/need` | `always` | `map` | Sign-in | {key, other, rel}: the item needs the other one. rel "" takes that away, also for one that is gone. |
| `POST` | `/api/cmdb/item/save` | `always` | `map` | Sign-in | Makes an item, or changes the name, type, customer and site of one that people made. |
| `POST` | `/api/cmdb/type/delete` | `always` | `map` | Sign-in | Type delete |
| `POST` | `/api/cmdb/type/save` | `always` | `map` | Sign-in | Type save |

## `z9_cmdb_page` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/cmdb/item` | `always` | `read` | Sign-in | Item |
| `GET` | `/api/cmdb/items` | `always` | `read` | Sign-in; administrator for all or part of it | Items |
| `POST` | `/api/cmdb/item/id` | `always` | `map` | Sign-in | Set id |

## `z9_companion_device` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v64/android-companion/device` | `always` | `settings` | No sign-in, or a token of its own | Device |

## `z9_companion_scan` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v64/android-companion/scan` | `always` | `settings` | No sign-in, or a token of its own | Which devices of the phone's network scan are on the map, with their makers. |
| `POST` | `/api/v64/android-companion/scan/add` | `always` | `settings` | No sign-in, or a token of its own | Put devices that the phone's network scan found on the map. |

## `z9_companion_speedtest` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v64/android-companion/speedtest` | `always` | `settings` | No sign-in, or a token of its own | Measure the internet line of the server for a paired phone. |

## `z9_compliance_log` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v82/compliance-audit` | `audit` | `read` | Sign-in | Compliance audit get |
| `POST` | `/api/v82/compliance-audit/append` | `audit` | `settings` | Administrator | Compliance audit append |

## `z9_compliance_pack` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v44/compliance-pack` | `always` | `read` | Sign-in; administrator for all or part of it | Compliance pack |

## `z9_comstore` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v82/comstore/install` | `rmm` | `rmm` | Sign-in; confirmation | Comstore install |
| `POST` | `/api/v82/comstore/policies/delete` | `rmm` | `rmm` | Administrator | Comstore policies delete |
| `POST` | `/api/v82/comstore/policies/enforce` | `rmm` | `rmm` | Administrator | Comstore policies enforce |
| `POST` | `/api/v82/comstore/policies/save` | `rmm` | `rmm` | Administrator | Comstore policies save |

## `z9_config_backup` (12)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/config-backups` | `always` | `read` | Sign-in | Noc list |
| `GET` | `/api/noc/config-schedules` | `always` | `read` | Sign-in | Schedules get |
| `GET` | `/api/v39/config-diff` | `always` | `read` | Sign-in | Panel diff |
| `GET` | `/api/v57/config-backup` | `always` | `read` | Sign-in | Msp list |
| `GET` | `/api/v57/config-backup/diff` | `always` | `read` | Sign-in | Msp diff |
| `POST` | `/api/noc/config-backups` | `always` | `settings` | Administrator | Noc backup or diff |
| `POST` | `/api/noc/config-schedules` | `always` | `settings` | Administrator | {action: save, schedule} / {action: delete, id} / {action: run[, id]} / {schedules: the whole list} |
| `POST` | `/api/v39/config-retention` | `always` | `settings` | Administrator | Panel retention |
| `POST` | `/api/v39/config-snapshot` | `always` | `settings` | Administrator | Panel snapshot |
| `POST` | `/api/v39/config-snapshot/delete` | `always` | `settings` | Administrator | Panel snapshot delete |
| `POST` | `/api/v57/config-backup/accept-baseline` | `always` | `settings` | Administrator | Msp accept baseline |
| `POST` | `/api/v57/config-backup/save` | `always` | `settings` | Administrator | Msp save |

## `z9_config_drift` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v44/config-drift` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v44/config-drift/approve` | `always` | `settings` | Administrator | Approve |
| `POST` | `/api/v44/config-drift/check` | `always` | `settings` | Administrator | Check |

## `z9_config_rules` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v82/config-compliance` | `audit` | `read` | Sign-in | Config compliance |
| `POST` | `/api/v82/config-compliance/check` | `audit` | `rmm` | Administrator | Config compliance check |
| `POST` | `/api/v82/config-compliance/delete` | `audit` | `rmm` | Administrator | Config compliance delete |
| `POST` | `/api/v82/config-compliance/run-scheduled` | `audit` | `rmm` | Administrator | Config compliance run scheduled |
| `POST` | `/api/v82/config-compliance/save` | `audit` | `rmm` | Administrator | Config compliance save |

## `z9_containers` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v24/containers` | `always` | `read` | Sign-in | Containers |
| `POST` | `/api/v24/containers/config` | `always` | `settings` | Administrator | Containers config |

## `z9_crypto_audit` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/crypto-audit` | `audit` | `read` | Sign-in | Crypto audit |

## `z9_custom_dashboards` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/dashboards` | `always` | `read` | Sign-in | List |
| `GET` | `/api/v63/dashboards/live` | `always` | `read` | Sign-in | Live |
| `POST` | `/api/v63/dashboards/delete` | `always` | `settings` | Administrator | Delete |
| `POST` | `/api/v63/dashboards/save` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/v63/dashboards/share` | `always` | `settings` | Administrator | Share |

## `z9_custom_fields` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/psa/custom-fields` | `psa_billing` | `read` | Sign-in | Psa custom fields |
| `POST` | `/api/v56/psa/custom-fields/def` | `psa_billing` | `settings` | Administrator | Psa custom fields def |
| `POST` | `/api/v56/psa/custom-fields/def/delete` | `psa_billing` | `settings` | Administrator | Psa custom fields def delete |
| `POST` | `/api/v56/psa/custom-fields/set` | `psa_billing` | `settings` | Administrator | Psa custom fields set |

## `z9_custom_probes` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/noc/probes/delete` | `rmm` | `settings` | Administrator | Probes delete |
| `POST` | `/api/v56/noc/probes/save` | `rmm` | `settings` | Administrator | Probes save |
| `POST` | `/api/v81/noc-pro/probes/poll-now` | `always` | `settings` | Administrator | Poll custom probes |

## `z9_customer_portal` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/portal/*` | `portal` | `read` | No sign-in | View |
| `GET` | `/api/v60/portals` | `portal` | `read` | Sign-in | List |
| `POST` | `/api/v60/portal/*` | `portal` | `settings` | No sign-in, or a token of its own | Ticket |
| `POST` | `/api/v60/portals/delete` | `portal` | `settings` | Administrator | Delete |
| `POST` | `/api/v60/portals/save` | `portal` | `settings` | Administrator | Save |

## `z9_cve_radar` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/cve-radar` | `audit` | `read` | Sign-in | Cve radar get |

## `z9_dashboard_profiles` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/profiles` | `always` | `read` | Sign-in | List |
| `POST` | `/api/v29/profiles` | `always` | `settings` | Administrator | Save |

## `z9_demo_map` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v55/demo/enterprise` | `always` | `settings` | Administrator | Enterprise demo |

## `z9_device_history` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v26/device-history` | `always` | `read` | Sign-in | Device history |

## `z9_device_poll` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/vendor-configs` | `always` | `read` | Sign-in | Vendor configs get |
| `GET` | `/api/noc/vendor-live` | `always` | `read` | Sign-in | Vendor live |
| `POST` | `/api/noc/vendor-configs` | `always` | `settings` | Administrator | Vendor configs post |
| `POST` | `/api/noc/vendor-poll` | `always` | `settings` | Administrator | Vendor poll |

## `z9_device_runbook` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v42/runbooks` | `always` | `read` | Sign-in | Runbooks |
| `POST` | `/api/v25/runbook` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/v42/incidents/add` | `always` | `settings` | Administrator | Incidents add |
| `POST` | `/api/v42/incidents/resolve` | `always` | `settings` | Administrator | Incidents resolve |
| `POST` | `/api/v42/runbooks/save` | `always` | `settings` | Administrator | Runbooks save |

## `z9_device_uptime` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/incidents` | `always` | `read` | Sign-in | Incidents get |

## `z9_dhcp_arp_guard` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/dhcp-arp` | `audit` | `read` | Sign-in | State |
| `POST` | `/api/v59/dhcp-arp/config` | `audit` | `settings` | Administrator | Config |
| `POST` | `/api/v59/dhcp-arp/evaluate` | `audit` | `settings` | Administrator | Evaluate |

## `z9_dhcp_dns_check` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/dhcp-dns` | `always` | `read` | Sign-in | Dhcp dns |

## `z9_diagnostics` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/diagnostics` | `always` | `scans` | Administrator; RMM role | Diagnostics |

## `z9_digest` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/alerts/digest` | `always` | `settings` | Administrator | Digest |

## `z9_digest_preview` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v35/digest-preview` | `always` | `read` | Sign-in; RMM role | Digest preview |

## `z9_discovery_inbox` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v42/inbox` | `always` | `read` | Sign-in | Inbox |
| `POST` | `/api/v42/inbox/ignore` | `always` | `map` | Administrator | Inbox ignore |

## `z9_disk_health` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/smart` | `always` | `read` | Sign-in; RMM role | Smart list |
| `POST` | `/api/v46/smart` | `always` | `settings` | Administrator | Smart save |
| `POST` | `/api/v46/smart/delete` | `always` | `settings` | Administrator | Smart delete |

## `z9_dns_blockers` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v28/dns-blocker` | `always` | `read` | Sign-in | Dns blocker |
| `POST` | `/api/dns-guard` | `always` | `settings` | Administrator | Statistics of the DNS blocker: the one typed in the form, the saved dnsGuard, or the one of the DNS settings card. |
| `POST` | `/api/v28/dns-blocker/config` | `always` | `settings` | Administrator | Dns blocker save |

## `z9_dns_certificates` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v87/dns/acme/delete` | `dns_zones` | `settings` | Administrator | Acme delete |
| `POST` | `/api/v87/dns/acme/renew` | `dns_zones` | `settings` | Administrator; confirmation | Acme renew |
| `POST` | `/api/v87/dns/acme/save` | `dns_zones` | `settings` | Administrator | Acme save |

## `z9_dns_control` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v87/dns/state` | `dns_zones` | `read` | Sign-in | State |
| `POST` | `/api/v87/dns/preview` | `dns_zones` | `settings` | Administrator | Preview |
| `POST` | `/api/v87/dns/provider/delete` | `dns_zones` | `settings` | Administrator | Provider delete |
| `POST` | `/api/v87/dns/provider/save` | `dns_zones` | `settings` | Administrator | Provider save |
| `POST` | `/api/v87/dns/push` | `dns_zones` | `settings` | Administrator; confirmation | Push |
| `POST` | `/api/v87/dns/zone/delete` | `dns_zones` | `settings` | Administrator | Zone delete |
| `POST` | `/api/v87/dns/zone/import` | `dns_zones` | `settings` | Administrator | Zone import |
| `POST` | `/api/v87/dns/zone/save` | `dns_zones` | `settings` | Administrator | Zone save |

## `z9_dns_zone_export` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/ipam/export-dns` | `always` | `read` | Sign-in | Export dns |

## `z9_dnsbl_audit` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/dnsbl-audit` | `audit` | `read` | Sign-in | Last |
| `POST` | `/api/v59/dnsbl-audit/config` | `audit` | `settings` | Administrator | Config |
| `POST` | `/api/v59/dnsbl-audit/run` | `audit` | `settings` | Administrator | Run |

## `z9_docker` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/docker-containers` | `always` | `power` | Administrator | Device containers |

## `z9_docker_actions` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v37/quick-action` | `always` | `settings` | Administrator, or `devices:power` | Quick action |

## `z9_endpoint_blocks` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v82/flow-blocks` | `flows` | `read` | Sign-in | Flow blocks get |
| `POST` | `/api/v82/flow-blocks/test` | `flows` | `flows` | Sign-in | Flow blocks test |

## `z9_endpoint_knowledge` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/rmm/endpoint-knowledge` | `rmm` | `read` | Sign-in | Endpoint knowledge |

## `z9_endpoint_merge` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/rmm/merges` | `always` | `read` | Sign-in | List |
| `POST` | `/api/v63/rmm/merge` | `always` | `rmm` | Administrator | Merge |
| `POST` | `/api/v63/rmm/unmerge` | `always` | `rmm` | Administrator | Unmerge |

## `z9_endpoint_rules` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/noc/rules/delete` | `rmm` | `settings` | Administrator | Rules delete |
| `POST` | `/api/v56/noc/rules/evaluate` | `rmm` | `settings` | Administrator | Rules evaluate |
| `POST` | `/api/v56/noc/rules/save` | `rmm` | `settings` | Administrator | Rules save |

## `z9_executive_report` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v40/exec-report` | `always` | `read` | Sign-in | Exec report |

## `z9_expiry_calendar` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v24/expiry-calendar` | `always` | `read` | Sign-in | Expiry calendar |

## `z9_external_lookups` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/external-lookups` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/external-lookups` | `always` | `settings` | Administrator | Save |

## `z9_failover_simulation` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v44/chaos/simulate` | `always` | `settings` | Administrator | Simulate |

## `z9_firewall_matrix` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/fw-matrix` | `audit` | `read` | Sign-in | Fw get |
| `POST` | `/api/v45/fw-matrix` | `audit` | `settings` | Administrator | Fw save |
| `POST` | `/api/v45/fw-matrix/delete` | `audit` | `settings` | Administrator | Fw delete |
| `POST` | `/api/v45/fw-matrix/sync` | `audit` | `settings` | Administrator | Fw sync |

## `z9_firmware_age` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/firmware-eol` | `always` | `read` | Sign-in | Firmware eol |

## `z9_fleet_scorecard` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v82/overview` | `rmm` | `read` | Sign-in | Overview |
| `GET` | `/api/v82/scorecard` | `rmm` | `read` | Sign-in | Scorecard |

## `z9_flow_approvals` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/approvals` | `always` | `read` | Sign-in | Approvals get |
| `POST` | `/api/v50/approvals/decide` | `always` | `settings` | Administrator | Approvals decide |

## `z9_flow_engine` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v41/flows/run` | `flows` | `flows` | Administrator | Flows run |

## `z9_flow_integrations` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/integrations/status` | `flows` | `read` | Sign-in | Status |

## `z9_flow_scheduler` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/scheduler/status` | `always` | `read` | Sign-in | Scheduler status |
| `POST` | `/api/v50/scheduler/config` | `always` | `settings` | Administrator | Scheduler config post |
| `POST` | `/api/v50/scheduler/evaluate` | `always` | `settings` | Administrator | Scheduler evaluate |

## `z9_flow_webhooks` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v43/flow-webhooks` | `always` | `read` | Sign-in; administrator for all or part of it | Flow webhooks get |
| `POST` | `/api/v41/flows/webhook/*` | `always` | `flows` | No sign-in, or a token of its own | Starts a flow from outside: no sign-in, but the secret of that flow (header, Bearer, ?secret= or in the body). |
| `POST` | `/api/v43/flow-webhooks/delete` | `always` | `flows` | Administrator | Flow webhooks delete |
| `POST` | `/api/v43/flow-webhooks/rotate` | `always` | `flows` | Administrator | Flow webhooks rotate |
| `POST` | `/api/v43/flow-webhooks/toggle` | `always` | `flows` | Administrator | Flow webhooks toggle |

## `z9_flows` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/flows` | `flows` | `read` | Sign-in; administrator for all or part of it | Flows get |
| `GET` | `/api/v41/flows/history` | `flows` | `read` | Sign-in; administrator for all or part of it | Flow history |
| `GET` | `/api/v41/flows/templates` | `flows` | `read` | Sign-in | Flow templates |
| `POST` | `/api/v41/flows` | `flows` | `flows` | Administrator | Flows post |
| `POST` | `/api/v41/flows/delete` | `flows` | `flows` | Administrator | Flows delete |

## `z9_gdrive_backup` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/cloud-backup/oauth-callback` | `always` | `read` | No sign-in | Oauth callback |
| `GET` | `/api/cloud-backup/oauth-url` | `always` | `read` | Sign-in; administrator for all or part of it | Oauth url |
| `POST` | `/api/cloud-backup` | `always` | `settings` | Administrator | Upload |
| `POST` | `/api/cloud-backup/test` | `always` | `settings` | Administrator | Test |

## `z9_git_backup` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v36/git-backup/config` | `always` | `read` | Sign-in | Git backup config get |
| `POST` | `/api/v36/git-backup/config` | `always` | `settings` | Administrator | Git backup config post |
| `POST` | `/api/v36/git-backup/diff` | `always` | `settings` | Administrator | Git backup diff |
| `POST` | `/api/v36/git-backup/push` | `always` | `settings` | Administrator | Git backup push |
| `POST` | `/api/v36/git-backup/restore` | `always` | `admin` | Administrator | Git backup restore |
| `POST` | `/api/v36/git-backup/test` | `always` | `settings` | Administrator | Git backup test |

## `z9_git_library` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/automation/git-library` | `flows` | `read` | Sign-in | List |
| `POST` | `/api/automation/git-library/delete` | `flows` | `flows` | Sign-in | Delete |
| `POST` | `/api/automation/git-library/save` | `flows` | `flows` | Sign-in | Save |
| `POST` | `/api/automation/git-library/sync` | `flows` | `flows` | Sign-in; confirmation | Sync |

## `z9_golden_templates` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/golden-templates` | `always` | `read` | Sign-in | List |
| `GET` | `/api/v63/golden-templates/drift` | `always` | `read` | Sign-in | Drift |
| `POST` | `/api/v63/golden-templates/delete` | `always` | `rmm` | Administrator | Delete |
| `POST` | `/api/v63/golden-templates/remediate` | `always` | `rmm` | Administrator; RMM role; confirmation | Remediate |
| `POST` | `/api/v63/golden-templates/save` | `always` | `rmm` | Administrator | Save |

## `z9_guest_links` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/guest-tokens` | `always` | `read` | Sign-in | Tokens list |
| `GET` | `/api/noc/guest/check` | `always` | `read` | No sign-in | Guest check |
| `POST` | `/api/noc/guest-tokens` | `always` | `settings` | Administrator | Tokens post |

## `z9_guest_vouchers` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/guest-vouchers` | `always` | `read` | Sign-in | Without ?console= only the consoles; with it its networks and the vouchers that can still be used, newest first. |
| `POST` | `/api/guest-vouchers/delete` | `always` | `settings` | Sign-in | Delete |
| `POST` | `/api/guest-vouchers/make` | `always` | `settings` | Sign-in | Make |

## `z9_guest_wifi` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v47/guest-wifi` | `always` | `read` | Sign-in; administrator for all or part of it | Config |
| `GET` | `/api/v47/guest-wifi/poster` | `always` | `read` | Sign-in | Poster html |
| `GET` | `/api/v47/guest-wifi/poster.pdf` | `always` | `read` | Sign-in | Poster pdf |
| `POST` | `/api/v47/guest-wifi` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/v47/guest-wifi/ftp-push` | `always` | `settings` | Administrator | Ftp push |
| `POST` | `/api/v47/guest-wifi/print` | `always` | `settings` | Administrator | Print |
| `POST` | `/api/v47/guest-wifi/rotate` | `always` | `settings` | Administrator | Rotate |

## `z9_ha_power` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/ha-power-sensors` | `always` | `read` | Sign-in | Ha power sensors |

## `z9_ha_snapshot` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/ha/db-health` | `always` | `read` | Sign-in | Health |
| `GET` | `/api/v63/ha/sync-config` | `always` | `read` | Sign-in | Sync config get |
| `GET` | `/api/v63/ha/sync-snapshot` | `always` | `read` | Sign-in; administrator for all or part of it | Export |
| `POST` | `/api/v63/ha/push-now` | `always` | `settings` | Administrator | Push now |
| `POST` | `/api/v63/ha/push-receive` | `always` | `settings` | No sign-in, or a token of its own | Push receive |
| `POST` | `/api/v63/ha/sync-config` | `always` | `settings` | Administrator | Where the copies go. They hold the signing keys of every endpoint, so this is as sensitive as taking one. |
| `POST` | `/api/v63/ha/sync-snapshot` | `always` | `settings` | Administrator | Apply |

## `z9_hardware_warranty` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/warranties` | `rmm` | `read` | Sign-in | List |
| `GET` | `/api/v60/warranties/config` | `rmm` | `read` | Sign-in | Config |
| `POST` | `/api/v60/warranties/config` | `rmm` | `rmm` | Administrator | Config save |
| `POST` | `/api/v60/warranties/delete` | `rmm` | `rmm` | Administrator | Delete |
| `POST` | `/api/v60/warranties/lookup` | `rmm` | `rmm` | Administrator | Lookup |
| `POST` | `/api/v60/warranties/save` | `rmm` | `rmm` | Administrator | Save |

## `z9_health_advisor` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v40/advisor` | `always` | `read` | Sign-in | Advisor |

## `z9_health_score` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v26/health-score` | `always` | `read` | Sign-in | Health score |

## `z9_helpdesk` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v48/ticketing/config` | `always` | `read` | Sign-in | Ticketing get |
| `GET` | `/api/v48/ticketing/tickets` | `always` | `read` | Sign-in | Ticketing tickets |
| `POST` | `/api/v48/ticketing/config` | `always` | `settings` | Administrator | Ticketing save |
| `POST` | `/api/v48/ticketing/create` | `always` | `settings` | Administrator | Ticketing create |
| `POST` | `/api/v48/ticketing/resolve` | `always` | `settings` | Administrator | Ticketing resolve |
| `POST` | `/api/v48/ticketing/test` | `always` | `settings` | Administrator | Ticketing test |

## `z9_history` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/history` | `always` | `read` | Sign-in | History |

## `z9_home_view` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/home-view` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v61/home-view` | `always` | `settings` | Administrator | Save |

## `z9_honeypot_sensors` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/honeypot/config` | `always` | `read` | Sign-in | Config get |
| `GET` | `/api/v63/honeypot/events` | `always` | `read` | Sign-in | Events |
| `POST` | `/api/v63/honeypot/alert` | `always` | `settings` | Administrator | Alert |
| `POST` | `/api/v63/honeypot/config` | `always` | `settings` | Administrator | Config save |
| `POST` | `/api/v63/honeypot/sensor-report` | `always` | `settings` | No sign-in, or a token of its own | Authenticated endpoint for enrolled server agents and network probes to report bound/in-use decoy ports and knocks. |

## `z9_i18n_overrides` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/i18n-overrides` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v56/i18n-overrides` | `always` | `settings` | Administrator | Save |

## `z9_idle_resources` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/finops/radar` | `always` | `read` | Sign-in | Radar |
| `POST` | `/api/v63/finops/rates` | `always` | `settings` | Administrator | Rates |

## `z9_image_store` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/images/*` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/images` | `always` | `map` | Administrator | Upload |
| `POST` | `/api/images/delete` | `always` | `map` | Administrator | Delete |

## `z9_import_match` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v51/ai/fuzzy-match` | `always` | `settings` | Administrator | Ai fuzzy match |

## `z9_incident_links` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v28/incidents/link` | `always` | `settings` | Administrator | {id, items: [keys] to add, ticket: number to add, removeItem: key, removeTicket: number} |
| `POST` | `/api/v28/incidents/ticket` | `always` | `settings` | Administrator | {id, title}: a ticket for the incident, with its notes, and its devices and items. title: as the page shows it, in the language of whoever a |

## `z9_incident_log` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v28/incidents` | `always` | `read` | Sign-in | Incidents get |
| `POST` | `/api/v28/incidents` | `always` | `settings` | Administrator | Incidents post |
| `POST` | `/api/v28/incidents/close-resolved` | `always` | `settings` | Administrator | Incidents close resolved |
| `POST` | `/api/v28/incidents/delete` | `always` | `settings` | Administrator | Incidents delete |

## `z9_integration_test` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/integrations/test` | `always` | `settings` | Administrator | Tries the typed values; what was left out comes from the saved settings. |

## `z9_ipam` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/ipam/netbox.csv` | `always` | `read` | Sign-in | Ipam netbox csv |
| `GET` | `/api/v38/ipam/summary` | `always` | `read` | Sign-in | Ipam summary |
| `POST` | `/api/v38/ipam/import-csv` | `always` | `map` | Administrator, or `map:write` | Ipam import csv |

## `z9_iperf3` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v24/perf/iperf3` | `always` | `scans` | Administrator | Iperf3 |

## `z9_ipv6_view` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/ipv6` | `rack_ipam` | `read` | Sign-in | Ipv6 get |
| `POST` | `/api/v46/ipv6` | `rack_ipam` | `settings` | Administrator | Ipv6 save |

## `z9_isp_evidence` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/isp-sla` | `stats` | `read` | Sign-in | Isp sla get |
| `GET` | `/api/v52/isp-sla/report.csv` | `stats` | `read` | Sign-in | Isp sla csv |
| `GET` | `/api/v52/isp-sla/report.html` | `stats` | `read` | Sign-in | Isp sla html |
| `POST` | `/api/v52/isp-sla` | `stats` | `settings` | Administrator | Isp sla save |
| `POST` | `/api/v52/isp-sla/probe` | `stats` | `scans` | Administrator | Isp sla probe |

## `z9_isp_uptime` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v25/isp-sla` | `always` | `read` | Sign-in | Isp sla get |
| `POST` | `/api/v25/isp-sla/config` | `always` | `settings` | Administrator | Isp sla config |

## `z9_itam_assets` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/itam/assets` | `always` | `read` | Sign-in; administrator for all or part of it | Assets |
| `POST` | `/api/itam/dispose` | `always` | `map` | Sign-in | Dispose |
| `POST` | `/api/itam/hand-out` | `always` | `map` | Sign-in | Hand out |
| `POST` | `/api/itam/options` | `always` | `settings` | Sign-in | Options |
| `POST` | `/api/itam/purchase` | `always` | `map` | Sign-in | Purchase |
| `POST` | `/api/itam/return` | `always` | `map` | Sign-in | Return |

## `z9_itam_licenses` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/itam/licenses` | `always` | `read` | Sign-in | List |
| `POST` | `/api/itam/licenses/delete` | `always` | `map` | Sign-in | Delete |
| `POST` | `/api/itam/licenses/holder` | `always` | `map` | Sign-in | {id, person} or {id, key}: gives one to a person or to an item of the CMDB. {id, off}: takes it back. |
| `POST` | `/api/itam/licenses/save` | `always` | `map` | Sign-in | Save |

## `z9_itam_stock` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/itam/stock` | `always` | `read` | Sign-in | Stock |
| `POST` | `/api/itam/stock/book` | `always` | `map` | Sign-in | {id, change, who}: pieces put in (more than 0) or taken out (less than 0), and for whom or from where. |
| `POST` | `/api/itam/stock/delete` | `always` | `map` | Sign-in | Delete |
| `POST` | `/api/itam/stock/save` | `always` | `map` | Sign-in | Save |

## `z9_itglue` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v48/itglue/config` | `always` | `read` | Sign-in | Itglue get |
| `GET` | `/api/v48/itglue/links` | `always` | `read` | Sign-in | Itglue links |
| `POST` | `/api/v48/itglue/config` | `always` | `settings` | Administrator | Itglue save |
| `POST` | `/api/v48/itglue/sync` | `always` | `settings` | Administrator | Itglue sync |
| `POST` | `/api/v48/itglue/test` | `always` | `settings` | Administrator | Itglue test |

## `z9_jsm_assets` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/jsm-assets/config` | `always` | `read` | Sign-in; administrator for all or part of it | Config get |
| `POST` | `/api/v50/jsm-assets/config` | `always` | `settings` | Administrator | Config post |
| `POST` | `/api/v50/jsm-assets/push-apply` | `always` | `settings` | Administrator; confirmation | Push apply |
| `POST` | `/api/v50/jsm-assets/push-preview` | `always` | `settings` | Administrator | Push preview |
| `POST` | `/api/v50/jsm-assets/sync` | `always` | `settings` | Administrator | Compare |
| `POST` | `/api/v50/jsm-assets/test` | `always` | `settings` | Administrator | Test |

## `z9_label_printer` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/label-printers` | `always` | `read` | Sign-in | List |
| `POST` | `/api/label-printers/check` | `always` | `settings` | Sign-in | Check |
| `POST` | `/api/label-printers/delete` | `always` | `settings` | Sign-in | Delete |
| `POST` | `/api/label-printers/print` | `always` | `settings` | Sign-in | Print |
| `POST` | `/api/label-printers/save` | `always` | `settings` | Sign-in | Save |

## `z9_laps` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v86/laps/state` | `rmm` | `read` | Sign-in | Laps state |
| `POST` | `/api/v86/laps/policy` | `rmm` | `rmm` | Administrator | Laps policy |
| `POST` | `/api/v86/laps/reveal` | `rmm` | `rmm` | Administrator; confirmation | Laps reveal |
| `POST` | `/api/v86/laps/rotate` | `rmm` | `rmm` | Administrator; confirmation | Laps rotate |

## `z9_latency` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/latency` | `stats` | `read` | Sign-in | Get |

## `z9_linked_sites` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/federation/sites` | `always` | `read` | Sign-in | Fed list |
| `GET` | `/api/v46/federation/sso-trust` | `always` | `read` | Sign-in | Fed sso get |
| `GET` | `/api/v46/federation/wallboard` | `always` | `read` | Sign-in | Fed wallboard |
| `POST` | `/api/v46/federation/delete` | `always` | `settings` | Administrator | Fed delete |
| `POST` | `/api/v46/federation/poll` | `always` | `settings` | Administrator | Fed poll |
| `POST` | `/api/v46/federation/sites` | `always` | `settings` | Administrator | Fed save |
| `POST` | `/api/v46/federation/sso-jump` | `always` | `admin` | Sign-in | Fed sso jump |
| `POST` | `/api/v46/federation/sso-trust` | `always` | `admin` | Sign-in; confirmation | Fed sso save |

## `z9_live_presence` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v35/events` | `always` | `read` | Sign-in | Events stream |
| `GET` | `/api/v35/presence` | `always` | `read` | Sign-in; administrator for all or part of it | Presence |

## `z9_lldp` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/lldp/discover` | `always` | `scans` | Administrator | Discover |

## `z9_local_ai` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/ai/config` | `always` | `read` | Sign-in | Ai config get |
| `GET` | `/api/v51/ai/options` | `always` | `read` | Sign-in | Ai options get |
| `POST` | `/api/v45/ai/config` | `always` | `settings` | Administrator | Ai config save |
| `POST` | `/api/v45/ai/models` | `always` | `settings` | Administrator | Ai models |
| `POST` | `/api/v51/ai/options` | `always` | `settings` | Administrator | Ai options post |

## `z9_m365_edr` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/integrations/summary` | `integrations` | `read` | Sign-in | Integrations summary |
| `POST` | `/api/v56/integrations/edr/save` | `integrations` | `settings` | Administrator | Edr save |
| `POST` | `/api/v56/integrations/m365/save` | `integrations` | `settings` | Administrator | M365 save |
| `POST` | `/api/v56/integrations/read` | `integrations` | `settings` | Administrator | Read |

## `z9_mac_lookup` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mac-lookup` | `always` | `read` | Sign-in | Lookup |
| `POST` | `/api/mac-cache/clear` | `always` | `settings` | Administrator | Cache clear |
| `POST` | `/api/mac-enrich` | `always` | `settings` | Administrator | Enrich |

## `z9_mail_account` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mail/settings` | `always` | `read` | Sign-in | Settings |
| `GET` | `/api/reports/oauth-callback` | `always` | `read` | No sign-in | Oauth callback |
| `GET` | `/api/reports/oauth-url` | `always` | `read` | Sign-in | Oauth url |
| `POST` | `/api/mail/settings` | `always` | `settings` | Administrator | Settings save |
| `POST` | `/api/mail/test` | `always` | `settings` | Administrator | Test |

## `z9_maintenance` (9)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/maintenance` | `always` | `read` | Sign-in | Maint get |
| `GET` | `/api/v40/maintenance` | `always` | `read` | Sign-in | Maintenance get |
| `GET` | `/api/v56/maintenance-windows` | `always` | `read` | Sign-in | List |
| `GET` | `/api/v56/maintenance-windows/active` | `always` | `read` | Sign-in | Active |
| `POST` | `/api/noc/maintenance` | `always` | `settings` | Administrator | Maint save |
| `POST` | `/api/v40/maintenance` | `always` | `settings` | Administrator | Maintenance post |
| `POST` | `/api/v40/maintenance/delete` | `always` | `settings` | Administrator | Maintenance delete |
| `POST` | `/api/v56/maintenance-windows/delete` | `always` | `rmm` | Administrator | Delete |
| `POST` | `/api/v56/maintenance-windows/save` | `always` | `rmm` | Administrator | Save |

## `z9_map_query` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v51/ai/map-query` | `always` | `settings` | Administrator | Ai map query |

## `z9_map_routes` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/topology` | `always` | `read` | Sign-in | Map |
| `GET` | `/api/topology/version` | `always` | `read` | Sign-in | Lightweight version check so open pages can follow server-side map updates without Business Mode DB. |
| `POST` | `/api/quick-scan` | `always` | `scans` | Administrator | Quick scan |
| `POST` | `/api/save-topology` | `always` | `map` | Administrator | Save |

## `z9_mcp_server` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mcp` | `always` | `read` | Sign-in | No stream |
| `GET` | `/api/mcp/config` | `always` | `read` | Sign-in; administrator for all or part of it; RMM role | Config get |
| `POST` | `/api/mcp` | `always` | `read` | Sign-in | Mcp |
| `POST` | `/api/mcp/config` | `always` | `settings` | Administrator | Config post |

## `z9_mdm_connectors` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/mdm/devices` | `rmm` | `read` | Sign-in | Devices |
| `POST` | `/api/v60/mdm/assign` | `rmm` | `rmm` | Administrator | Assign |
| `POST` | `/api/v60/mdm/config` | `rmm` | `settings` | Administrator | Config save |
| `POST` | `/api/v60/mdm/sync` | `rmm` | `settings` | Administrator | Sync |

## `z9_mesh_overlay` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/mesh/overlay` | `always` | `read` | Sign-in | Overlay |
| `POST` | `/api/v63/mesh/peer/delete` | `always` | `settings` | Administrator | Delete |
| `POST` | `/api/v63/mesh/peer/save` | `always` | `settings` | Administrator | Save |

## `z9_metrics_probes` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/node-metrics` | `always` | `scans` | Administrator | Node metrics |

## `z9_mobile_devices` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/map/mobile-devices` | `always` | `read` | Sign-in | Mobile devices get |
| `POST` | `/api/map/mobile-devices` | `always` | `settings` | Administrator | Mobile devices post |

## `z9_mobile_push` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/mobile-push/config` | `always` | `read` | Sign-in; administrator for all or part of it | Config |
| `POST` | `/api/v60/mobile-push/config` | `always` | `settings` | Administrator | Config save |
| `POST` | `/api/v60/mobile-push/test` | `always` | `settings` | Administrator | Test |

## `z9_modules` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/modules` | `always` | `read` | Sign-in | Modules get |
| `POST` | `/api/v56/modules/save` | `always` | `settings` | Administrator | Modules save |

## `z9_moved_device` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/settings/device-address` | `always` | `read` | Sign-in; administrator for all or part of it | Get |
| `POST` | `/api/settings/device-address` | `always` | `settings` | Sign-in | Change |

## `z9_msp_billing` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/msp-billing/export.csv` | `psa_billing` | `read` | Sign-in | Csv |
| `GET` | `/api/v61/msp-billing/rates` | `psa_billing` | `read` | Sign-in | Rates |
| `GET` | `/api/v61/msp-billing/summary` | `psa_billing` | `read` | Sign-in | Summary |
| `POST` | `/api/v61/msp-billing/rates` | `psa_billing` | `settings` | Administrator | Rates save |

## `z9_msp_contracts` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/msp/expanded` | `always` | `read` | Sign-in | Expanded |
| `POST` | `/api/v63/msp/contract` | `always` | `settings` | Administrator | Contract |

## `z9_msp_dashboard` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/msp-dashboard` | `rmm` | `read` | Sign-in | Dashboard |

## `z9_multi_wan` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v55/multi-wan` | `always` | `read` | Sign-in | Multi wan get |
| `POST` | `/api/v55/multi-wan/config` | `always` | `settings` | Administrator | Multi wan config |
| `POST` | `/api/v55/multi-wan/probe` | `always` | `scans` | Administrator | Multi wan probe |

## `z9_my_account` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v90/account` | `always` | `read` | Sign-in; administrator for all or part of it | Account |
| `GET` | `/api/v90/people` | `always` | `read` | Sign-in | People |
| `POST` | `/api/v90/account/password` | `always` | `settings` | Sign-in | Password |
| `POST` | `/api/v90/account/profile` | `always` | `settings` | Sign-in | Profile |
| `POST` | `/api/v90/account/sign-out-others` | `always` | `settings` | Sign-in | Sign out others |

## `z9_neighbour_links` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v39/lldp/discover` | `always` | `read` | Sign-in | Lldp discover |
| `POST` | `/api/v39/lldp/apply` | `always` | `map` | Administrator, or `map:write` | Lldp apply |

## `z9_net_intel` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v44/net-intel` | `always` | `read` | Sign-in | Net intel |

## `z9_netbrain` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/netbrain/analyze` | `always` | `read` | Sign-in | Netbrain analyze |
| `GET` | `/api/v52/netbrain/config` | `always` | `read` | Sign-in | Netbrain config get |
| `POST` | `/api/v52/netbrain/apply` | `always` | `settings` | Administrator | Netbrain apply |
| `POST` | `/api/v52/netbrain/config` | `always` | `settings` | Administrator | Netbrain config post |

## `z9_netflow` (9)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v25/top-talkers` | `stats` | `read` | Sign-in | Top talkers |
| `GET` | `/api/v52/netflow/matrix` | `stats` | `read` | Sign-in | Matrix |
| `GET` | `/api/v59/netflow/top-talkers` | `stats` | `read` | Sign-in | Top talkers |
| `POST` | `/api/v25/netflow/config` | `stats` | `settings` | Administrator | Config |
| `POST` | `/api/v52/netflow/ingest` | `stats` | `settings` | Administrator | Ingest |
| `POST` | `/api/v52/netflow/start` | `stats` | `settings` | Administrator | Start |
| `POST` | `/api/v52/netflow/stop` | `stats` | `settings` | Administrator | Stop |
| `POST` | `/api/v59/netflow/control` | `stats` | `settings` | Administrator | Control |
| `POST` | `/api/v59/netflow/ingest` | `stats` | `settings` | Administrator | Ingest |

## `z9_network_devices` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/network-devices` | `always` | `read` | Sign-in | List |
| `POST` | `/api/network-devices/delete` | `always` | `settings` | Administrator | Delete |
| `POST` | `/api/network-devices/save` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/network-devices/sync` | `always` | `settings` | Administrator | Sync |
| `POST` | `/api/network-devices/test` | `always` | `settings` | Administrator | Test |

## `z9_offsite_restore` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/backups/offsite-restore` | `always` | `admin` | Administrator; confirmation | Restore |

## `z9_omni_search` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/omni-search` | `always` | `read` | Sign-in | Search |

## `z9_onboarding_routes` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/onboarding/status` | `always` | `read` | No sign-in; administrator for all or part of it | Status |
| `POST` | `/api/onboarding/complete` | `always` | `settings` | Administrator | Checks everything first: the wizard counts as done only once the new map is there, or it would not come back. |
| `POST` | `/api/onboarding/reset` | `always` | `settings` | Administrator; confirmation | Reset |

## `z9_packet_capture` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/pcap/list` | `rmm` | `read` | Sign-in | List |
| `POST` | `/api/v62/pcap/inspect` | `rmm` | `settings` | Sign-in | HTTP, DNS and TLS handshakes in a .pcap or .pcapng file: one that was sent (base64), or the file of a capture on an |
| `POST` | `/api/v62/pcap/start` | `rmm` | `settings` | Administrator; confirmation | Start |

## `z9_packet_storm` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/packet-storm/events` | `audit` | `read` | Sign-in | Events |
| `POST` | `/api/v60/packet-storm/approve` | `audit` | `settings` | Administrator | Approve |
| `POST` | `/api/v60/packet-storm/evaluate` | `audit` | `settings` | Administrator | Evaluate |

## `z9_page_alerts` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v43/push/config` | `always` | `read` | Sign-in | Inbox |
| `POST` | `/api/v43/push/test` | `always` | `settings` | Administrator | A test alert in the open pages of who asks, and of nobody else. |

## `z9_passwords` (33)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/passwords/audit` | `passwords` | `read` | Sign-in | Audit |
| `GET` | `/api/passwords/certs` | `passwords` | `read` | Sign-in | Certs |
| `GET` | `/api/passwords/creators` | `passwords` | `read` | Sign-in | Creators |
| `GET` | `/api/passwords/directory` | `passwords` | `read` | Sign-in | Directory |
| `GET` | `/api/passwords/folders` | `passwords` | `read` | Sign-in | Folders |
| `GET` | `/api/passwords/folders/contents` | `passwords` | `read` | Sign-in | Folder contents |
| `GET` | `/api/passwords/items` | `passwords` | `read` | Sign-in | Items |
| `GET` | `/api/passwords/items/history` | `passwords` | `read` | Sign-in | Item history |
| `GET` | `/api/passwords/script/items` | `passwords` | `read` | No sign-in | Script items |
| `GET` | `/api/passwords/share/meta` | `passwords` | `read` | No sign-in | Link look |
| `GET` | `/api/passwords/shares` | `passwords` | `read` | Sign-in | Links |
| `GET` | `/api/passwords/status` | `passwords` | `read` | Sign-in | Status |
| `GET` | `/api/passwords/tokens` | `passwords` | `read` | Sign-in | Tokens |
| `POST` | `/api/passwords/certs/access` | `passwords` | `settings` | Sign-in | Cert access |
| `POST` | `/api/passwords/certs/delete` | `passwords` | `settings` | Sign-in | Cert delete |
| `POST` | `/api/passwords/certs/save` | `passwords` | `settings` | Sign-in | Cert save |
| `POST` | `/api/passwords/creators` | `passwords` | `settings` | Sign-in | Creators save |
| `POST` | `/api/passwords/folders/access` | `passwords` | `settings` | Sign-in | Folder access |
| `POST` | `/api/passwords/folders/delete` | `passwords` | `settings` | Sign-in | Folder delete |
| `POST` | `/api/passwords/folders/keys` | `passwords` | `settings` | Sign-in | Folder keys |
| `POST` | `/api/passwords/folders/save` | `passwords` | `settings` | Sign-in | Folder save |
| `POST` | `/api/passwords/items/access` | `passwords` | `settings` | Sign-in | Item access |
| `POST` | `/api/passwords/items/delete` | `passwords` | `settings` | Sign-in | Item delete |
| `POST` | `/api/passwords/items/import` | `passwords` | `settings` | Sign-in | Item import |
| `POST` | `/api/passwords/items/save` | `passwords` | `settings` | Sign-in | Item save |
| `POST` | `/api/passwords/master` | `passwords` | `settings` | Sign-in | New master |
| `POST` | `/api/passwords/reset` | `passwords` | `settings` | Sign-in | Reset |
| `POST` | `/api/passwords/setup` | `passwords` | `settings` | Sign-in | Setup |
| `POST` | `/api/passwords/share/claim` | `passwords` | `settings` | No sign-in, or a token of its own | Link open |
| `POST` | `/api/passwords/shares/create` | `passwords` | `settings` | Sign-in | Link create |
| `POST` | `/api/passwords/shares/revoke` | `passwords` | `settings` | Sign-in | Link revoke |
| `POST` | `/api/passwords/tokens/create` | `passwords` | `settings` | Sign-in | Token create |
| `POST` | `/api/passwords/tokens/revoke` | `passwords` | `settings` | Sign-in | Token revoke |

## `z9_patch_approval` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v82/patch-enterprise/auto-install` | `patching` | `rmm` | Administrator; confirmation | Patch auto install |
| `POST` | `/api/v82/patch-enterprise/evaluate-now` | `patching` | `rmm` | Administrator; confirmation | Patch evaluate now |
| `POST` | `/api/v82/patch-policies/delete` | `patching` | `rmm` | Administrator | Patch policies delete |
| `POST` | `/api/v82/patch-policies/evaluate` | `patching` | `rmm` | Sign-in | Patch policies evaluate |
| `POST` | `/api/v82/patch-policies/reorder` | `patching` | `rmm` | Administrator | Patch policies reorder |
| `POST` | `/api/v82/patch-policies/save` | `patching` | `rmm` | Administrator | Patch policies save |

## `z9_patch_rings` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/patch-rings` | `patching` | `read` | Sign-in | Patch rings list |
| `POST` | `/api/v56/rmm-agent/patch-rings/delete` | `patching` | `rmm` | Administrator | Patch rings delete |
| `POST` | `/api/v56/rmm-agent/patch-rings/evaluate` | `patching` | `rmm` | Administrator | Patch rings evaluate |
| `POST` | `/api/v56/rmm-agent/patch-rings/halt` | `patching` | `rmm` | Administrator | Patch rings halt |
| `POST` | `/api/v56/rmm-agent/patch-rings/promote` | `patching` | `rmm` | Administrator; confirmation | Patch rings promote |
| `POST` | `/api/v56/rmm-agent/patch-rings/save` | `patching` | `rmm` | Administrator; confirmation | Patch rings save |

## `z9_path_trace` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/trace-path` | `always` | `read` | Sign-in | Trace path |
| `POST` | `/api/v42/path-trace` | `always` | `scans` | Administrator | Path trace |

## `z9_ping` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/ping` | `always` | `read` | No sign-in | Ping |

## `z9_ping_matrix` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/ping-matrix` | `always` | `read` | Sign-in | Live |
| `GET` | `/api/v46/ping-matrix` | `stats` | `read` | Sign-in | Targets get |
| `POST` | `/api/v24/perf/mesh-ping` | `always` | `scans` | Administrator | Mesh |
| `POST` | `/api/v46/ping-matrix` | `stats` | `settings` | Administrator | Targets post |
| `POST` | `/api/v46/ping-matrix/delete` | `stats` | `settings` | Administrator | Targets delete |
| `POST` | `/api/v46/ping-matrix/run` | `stats` | `scans` | Administrator | Targets run |

## `z9_plugins` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v53/plugins` | `always` | `read` | Sign-in; administrator for all or part of it | Plugins list |
| `POST` | `/api/v53/plugins/reload` | `always` | `admin` | Administrator | Plugins reload |
| `POST` | `/api/v53/plugins/run` | `always` | `admin` | Administrator | Plugins run |
| `POST` | `/api/v53/plugins/scaffold` | `always` | `admin` | Administrator | Plugins scaffold |
| `POST` | `/api/v53/plugins/toggle` | `always` | `admin` | Administrator | Plugins toggle |

## `z9_poe_planner` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v46/poe-planner` | `rack_ipam` | `read` | Sign-in | Poe get |
| `POST` | `/api/v46/poe-planner` | `rack_ipam` | `settings` | Administrator | Poe save |

## `z9_policies` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/policies` | `rmm` | `read` | Sign-in | Policies list |
| `POST` | `/api/v56/policies/assign` | `rmm` | `rmm` | Administrator | Policies assign |
| `POST` | `/api/v56/policies/delete` | `rmm` | `rmm` | Administrator | Policies delete |
| `POST` | `/api/v56/policies/save` | `rmm` | `rmm` | Administrator | Policies save |

## `z9_port_baseline` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/port-baseline` | `always` | `read` | Sign-in | Port baseline get |
| `POST` | `/api/v29/port-baseline` | `always` | `settings` | Administrator | Port baseline post |

## `z9_port_exposure` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/port-exposure/config` | `audit` | `read` | Sign-in | Config get |
| `POST` | `/api/v60/port-exposure/config` | `audit` | `settings` | Administrator | Config post |
| `POST` | `/api/v60/port-exposure/run` | `audit` | `settings` | Administrator | Run |

## `z9_port_matrix` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v39/port-matrix` | `always` | `read` | Sign-in | Port matrix |

## `z9_port_scanner` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/deep-ports` | `always` | `read` | Sign-in | Status |
| `POST` | `/api/noc/deep-ports` | `always` | `scans` | Administrator | Post |

## `z9_port_vlan_audit` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/vlan-audit` | `audit` | `read` | Sign-in | Audit |

## `z9_portal_access` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/portal/tokens` | `portal` | `read` | Sign-in | Portal tokens |
| `GET` | `/api/v56/portal/view` | `portal` | `read` | No sign-in | Portal view |
| `POST` | `/api/v56/portal/tickets/create` | `portal` | `settings` | No sign-in, or a token of its own | Portal tickets |
| `POST` | `/api/v56/portal/tickets/reply` | `portal` | `settings` | No sign-in, or a token of its own | Portal tickets |
| `POST` | `/api/v56/portal/tokens/create` | `portal` | `settings` | Administrator | Portal tokens create |
| `POST` | `/api/v56/portal/tokens/revoke` | `portal` | `settings` | Administrator | Portal tokens revoke |

## `z9_postmortems` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/postmortem/list` | `audit` | `read` | Sign-in | Postmortem list |
| `POST` | `/api/v49/postmortem/delete` | `audit` | `settings` | Administrator | Postmortem delete |
| `POST` | `/api/v49/postmortem/generate` | `audit` | `settings` | Administrator | Postmortem generate |

## `z9_power_actions` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/power-action` | `always` | `power` | Administrator, or `devices:power` | Power action |
| `POST` | `/api/v33/power-cycle` | `always` | `power` | Administrator, or `devices:power` | Power cycle |
| `POST` | `/api/wol` | `always` | `power` | Administrator, or `devices:power` | Wol |

## `z9_power_cost` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/power-cost` | `always` | `read` | Sign-in | Power cost get |
| `GET` | `/api/v41/power/cost` | `always` | `read` | Sign-in | Power cost get |
| `POST` | `/api/v41/power-cost/rate` | `always` | `settings` | Administrator | Power cost post |
| `POST` | `/api/v41/power/cost` | `always` | `settings` | Administrator | Power cost post |

## `z9_power_outage` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v40/power-sim` | `always` | `read` | Sign-in | Power sim |

## `z9_power_schedule` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v61/green-energy/schedules` | `always` | `read` | Sign-in | List |
| `POST` | `/api/v61/green-energy/delete` | `always` | `flows` | Administrator | Delete |
| `POST` | `/api/v61/green-energy/run` | `always` | `flows` | Administrator; confirmation | Run |
| `POST` | `/api/v61/green-energy/save` | `always` | `flows` | Administrator; confirmation | Save |

## `z9_presence` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/presence` | `iot` | `read` | Sign-in | Presence get |
| `POST` | `/api/v49/presence/members` | `iot` | `settings` | Administrator | Presence members |
| `POST` | `/api/v49/presence/pause` | `iot` | `settings` | Administrator | Presence pause |

## `z9_private_ca` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/ca/crl.der` | `always` | `read` | No sign-in | Crl der |
| `GET` | `/api/v62/ca/crl.pem` | `always` | `read` | No sign-in | Crl pem |
| `GET` | `/api/v62/ca/status` | `always` | `read` | Sign-in | Status |
| `POST` | `/api/v62/ca/export-key` | `always` | `admin` | Administrator | Export key |
| `POST` | `/api/v62/ca/import-key` | `always` | `admin` | Administrator | Import key |
| `POST` | `/api/v62/ca/init` | `always` | `admin` | Administrator | Init |
| `POST` | `/api/v62/ca/issue` | `always` | `admin` | Administrator | Issue |
| `POST` | `/api/v62/ca/revoke` | `always` | `admin` | Administrator | Revoke |

## `z9_probe_hub` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/probe/list` | `always` | `read` | Sign-in | Probe list |
| `GET` | `/api/v52/probe/script` | `always` | `read` | No sign-in | Probe script |
| `POST` | `/api/v52/probe/enroll-token` | `always` | `settings` | Administrator | Probe enroll token |
| `POST` | `/api/v52/probe/import` | `always` | `settings` | Administrator | Probe import |
| `POST` | `/api/v52/probe/register` | `always` | `settings` | No sign-in, or a token of its own | A new probe: no sign-in, but a one-time enrollment token; answers with the probe's own token. |
| `POST` | `/api/v52/probe/report` | `always` | `settings` | No sign-in, or a token of its own | What a probe has found, with the probe's own token. |
| `POST` | `/api/v52/probe/revoke` | `always` | `settings` | Administrator | Probe revoke |
| `POST` | `/api/v52/probe/update` | `always` | `settings` | Administrator | Probe update |

## `z9_proxmox` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v37/proxmox/config` | `always` | `read` | Sign-in; administrator for all or part of it; RMM role | Proxmox config get |
| `POST` | `/api/noc/proxmox` | `always` | `power` | Administrator | Post |
| `POST` | `/api/v37/proxmox/config` | `always` | `settings` | Administrator | Proxmox config post |

## `z9_proxmox_hosts` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/proxmox-hosts` | `rmm` | `read` | Sign-in | List |
| `GET` | `/api/proxmox-hosts/detail` | `rmm` | `read` | Sign-in | Detail |
| `POST` | `/api/proxmox-hosts/delete` | `rmm` | `rmm` | Sign-in | Delete |
| `POST` | `/api/proxmox-hosts/save` | `rmm` | `rmm` | Sign-in | Save |
| `POST` | `/api/proxmox-hosts/save-node` | `rmm` | `rmm` | Sign-in | Save node |

## `z9_proxy_routes` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/proxy-routes` | `services_view` | `read` | Sign-in | Proxy list |
| `POST` | `/api/v45/proxy-routes` | `services_view` | `settings` | Administrator | Proxy save |
| `POST` | `/api/v45/proxy-routes/delete` | `services_view` | `settings` | Administrator | Proxy delete |
| `POST` | `/api/v45/proxy-routes/import` | `services_view` | `settings` | Administrator | Proxy import |
| `POST` | `/api/v45/proxy-routes/probe` | `services_view` | `scans` | Administrator | Proxy probe |

## `z9_prusa` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/prusa/files` | `always` | `read` | Sign-in | Prusa files |
| `GET` | `/api/v50/prusa/status` | `always` | `read` | Sign-in | Prusa status |
| `GET` | `/api/v50/prusa/storage` | `always` | `read` | Sign-in | Prusa storage |
| `POST` | `/api/v50/prusa/job-action` | `always` | `settings` | Administrator | Prusa job action |
| `POST` | `/api/v50/prusa/start-print` | `always` | `settings` | Administrator | Prusa start print |
| `POST` | `/api/v50/prusa/upload` | `always` | `settings` | Administrator | Prusa upload |

## `z9_psa_billing` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/psa/summary` | `psa_billing` | `read` | Sign-in | Psa summary |
| `POST` | `/api/v56/psa/contracts/save` | `psa_billing` | `settings` | Administrator | Psa contracts save |
| `POST` | `/api/v56/psa/invoices/generate` | `psa_billing` | `settings` | Administrator | Psa invoices generate |
| `POST` | `/api/v56/psa/invoices/sent` | `psa_billing` | `settings` | Sign-in | Psa invoices sent |
| `POST` | `/api/v56/psa/time` | `psa_billing` | `settings` | Administrator | Psa time |

## `z9_public_api` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/docs` | `always` | `read` | Sign-in | Docs |
| `GET` | `/api/v1/devices` | `always` | `read` | Sign-in | Devices |
| `GET` | `/api/v1/devices/*` | `always` | `read` | Sign-in | Device |
| `GET` | `/api/v1/summary` | `always` | `read` | Sign-in | Summary |
| `POST` | `/api/v1/devices/*` | `always` | `power` | Sign-in | Wake |
| `POST` | `/api/v1/scan` | `always` | `scans` | Administrator | Scan |
| `POST` | `/api/v1/webhook/event` | `always` | `settings` | Administrator | Event |

## `z9_public_ip` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v33/public-ip` | `always` | `read` | Sign-in | Public ip |

## `z9_quarantine_list` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/quarantine` | `always` | `read` | Sign-in; administrator for all or part of it | Quarantine get |
| `POST` | `/api/v50/quarantine` | `always` | `settings` | Administrator; confirmation | Quarantine post |
| `POST` | `/api/v50/quarantine/preview` | `always` | `settings` | Sign-in | Quarantine preview |

## `z9_quick_actions` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v43/quick-actions` | `always` | `read` | Sign-in | Quick actions |

## `z9_quick_jobs` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/noc/pro-summary` | `rmm` | `read` | Sign-in | Pro summary |
| `POST` | `/api/v56/noc/quick-jobs/cancel` | `rmm` | `settings` | Administrator | Quick jobs cancel |
| `POST` | `/api/v56/noc/quick-jobs/create` | `rmm` | `settings` | Administrator; confirmation | Quick jobs create |

## `z9_rack_env_power` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/rack-env` | `rack_ipam` | `read` | Sign-in | Rack env get |
| `POST` | `/api/v52/rack-env` | `rack_ipam` | `settings` | Administrator | Rack env save |
| `POST` | `/api/v52/rack-env/delete` | `rack_ipam` | `settings` | Administrator | Rack env delete |
| `POST` | `/api/v52/rack-env/poll` | `rack_ipam` | `settings` | Administrator | Rack env poll |

## `z9_rack_power` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/rack/thermal-power` | `always` | `read` | Sign-in | Power |

## `z9_racks` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v24/racks` | `always` | `read` | Sign-in | Racks get |
| `POST` | `/api/v24/racks` | `always` | `map` | Administrator | Racks post |

## `z9_rd_recording` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/rd/recording-config` | `remote_desktop` | `read` | Sign-in | Config |
| `GET` | `/api/v56/rmm-agent/session-log/recording` | `rmm` | `read` | Sign-in | About a minute of a recorded Remote Desktop session. |
| `POST` | `/api/v56/rmm-agent/rd/recording-config` | `remote_desktop` | `rmm` | Administrator | Whether Remote Desktop sessions are recorded, for how many days and in how much space. |

## `z9_remote_console` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/scripts` | `always` | `read` | Sign-in; administrator for all or part of it | Scripts get |
| `POST` | `/api/v41/console/run` | `always` | `settings` | Administrator | Console run |
| `POST` | `/api/v41/scripts` | `always` | `settings` | Administrator | Scripts post |
| `POST` | `/api/v41/scripts/delete` | `always` | `settings` | Administrator | Scripts delete |

## `z9_remote_edge` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v53/remote-edge` | `always` | `read` | Sign-in | Remote edge get |
| `POST` | `/api/v53/remote-edge` | `always` | `settings` | Administrator | Remote edge save |
| `POST` | `/api/v53/remote-edge/delete` | `always` | `settings` | Administrator | Remote edge delete |

## `z9_replacement_forecast` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/tco-forecast` | `always` | `read` | Sign-in | Tco forecast |

## `z9_replay_clip` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v55/replay-clip` | `always` | `read` | Sign-in | Replay clip |

## `z9_report_mail_routes` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/reports/download` | `always` | `read` | Sign-in | Download |
| `GET` | `/api/reports/settings` | `always` | `read` | Sign-in | Settings |
| `POST` | `/api/reports/send` | `always` | `settings` | Administrator | Send |
| `POST` | `/api/reports/settings` | `always` | `settings` | Administrator | Settings save |

## `z9_risers` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v43/risers` | `always` | `read` | Sign-in | Risers get |
| `POST` | `/api/v43/risers` | `always` | `map` | Administrator | Risers post |
| `POST` | `/api/v43/risers/delete` | `always` | `map` | Administrator | Risers delete |

## `z9_rmm_admin_routes` (55)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/audit` | `rmm` | `read` | Sign-in; RMM role | A role limited to some customers sees what happened on their endpoints, not the changes to roles and settings. |
| `GET` | `/api/v56/rmm-agent/commands/history` | `rmm` | `read` | Sign-in | What was run on an endpoint, with its output: only for a role that may see that endpoint. |
| `GET` | `/api/v56/rmm-agent/compliance.csv` | `rmm` | `read` | Sign-in | Compliance csv |
| `GET` | `/api/v56/rmm-agent/customers` | `rmm` | `read` | Sign-in | Customers |
| `GET` | `/api/v56/rmm-agent/db-stats` | `rmm` | `read` | Sign-in; RMM role | Db stats |
| `GET` | `/api/v56/rmm-agent/fleet/containers` | `rmm` | `read` | Sign-in | Fleet containers |
| `GET` | `/api/v56/rmm-agent/groups` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/log-alerts` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/maintenance-windows` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/onboarding` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/rolling-runs` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/schedules` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/scripts` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/signing-key` | `rmm` | `read` | Sign-in | Signing key |
| `GET` | `/api/v56/rmm-agent/topology-links` | `rmm` | `read` | Sign-in | Topology links |
| `GET` | `/api/v56/rmm-agent/update-policy` | `rmm` | `read` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/user-groups` | `rmm` | `read` | Sign-in; RMM role | The roles. An account with limits gets them with what its limits leave, so the page shows what it may do. |
| `GET` | `/api/v56/rmm-agent/virtual-display-block` | `remote_desktop` | `read` | Sign-in | Virtual display block |
| `GET` | `/api/v56/rmm-agent/warranty-digest` | `rmm` | `read` | Sign-in | Warranty digest |
| `POST` | `/api/v56/rmm-agent/alerts/clear` | `rmm` | `rmm` | Administrator | Alerts clear |
| `POST` | `/api/v56/rmm-agent/backup-state` | `rmm` | `rmm` | Administrator | Backup state |
| `POST` | `/api/v56/rmm-agent/capabilities` | `rmm` | `rmm` | Administrator; confirmation | Capabilities |
| `POST` | `/api/v56/rmm-agent/commands/cancel` | `rmm` | `rmm` | Administrator; RMM role | Commands cancel |
| `POST` | `/api/v56/rmm-agent/commands/clear` | `rmm` | `rmm` | Administrator; RMM role | Commands clear |
| `POST` | `/api/v56/rmm-agent/customers/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/customers/save` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/disk-config` | `rmm` | `rmm` | Administrator | Disk config |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/list` | `rmm` | `rmm` | Administrator | Enroll tokens list |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/revoke` | `rmm` | `rmm` | Administrator | Enroll tokens revoke |
| `POST` | `/api/v56/rmm-agent/groups/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/groups/save` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/save` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/scan` | `rmm` | `rmm` | Administrator; RMM role | Log alerts scan |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/save` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/notes` | `rmm` | `rmm` | Administrator | Notes |
| `POST` | `/api/v56/rmm-agent/onboarding/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/onboarding/save` | `rmm` | `rmm` | Administrator | Onboarding save |
| `POST` | `/api/v56/rmm-agent/revoke` | `rmm` | `rmm` | Administrator | Revoke |
| `POST` | `/api/v56/rmm-agent/rolling-runs/abort` | `rmm` | `rmm` | Administrator; RMM role | Rolling runs abort |
| `POST` | `/api/v56/rmm-agent/schedules/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/schedules/run-now` | `rmm` | `rmm` | Administrator | Schedules run now |
| `POST` | `/api/v56/rmm-agent/schedules/save` | `rmm` | `rmm` | Administrator | Schedules save |
| `POST` | `/api/v56/rmm-agent/scripts/delete` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/scripts/save` | `rmm` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/topology-links/confirm` | `rmm` | `rmm` | Administrator | Topology links confirm |
| `POST` | `/api/v56/rmm-agent/update-check-github` | `rmm` | `rmm` | Administrator | Update check github |
| `POST` | `/api/v56/rmm-agent/update-policy` | `rmm` | `rmm` | Administrator | Update policy save |
| `POST` | `/api/v56/rmm-agent/updates/block` | `patching` | `rmm` | Administrator | Updates block |
| `POST` | `/api/v56/rmm-agent/updates/install` | `patching` | `rmm` | Administrator | Updates install |
| `POST` | `/api/v56/rmm-agent/updates/scan` | `patching` | `rmm` | Administrator | Updates scan |
| `POST` | `/api/v56/rmm-agent/user-groups/delete` | `rmm` | `admin` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/save` | `rmm` | `admin` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/signin-map` | `rmm` | `admin` | Administrator; RMM role | User groups signin map |

## `z9_rmm_ai_script` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v63/rmm/ai-script` | `always` | `rmm` | Administrator | Ai script |

## `z9_rmm_app_catalog` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/software-catalog` | `rmm` | `read` | Sign-in | Catalog |
| `POST` | `/api/v59/software/deploy` | `rmm` | `rmm` | Administrator; confirmation | Deploy |
| `POST` | `/api/v59/software/remove` | `rmm` | `rmm` | Administrator | Remove |
| `POST` | `/api/v59/software/save` | `rmm` | `rmm` | Administrator | Save |

## `z9_rmm_checkin_routes` (10)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/rmm-agent/command-chunk` | `rmm` | `rmm` | No sign-in, or a token of its own | Command chunk |
| `POST` | `/api/v56/rmm-agent/command-result` | `rmm` | `rmm` | No sign-in, or a token of its own | Command result |
| `POST` | `/api/v56/rmm-agent/containers/callback` | `rmm` | `rmm` | No sign-in, or a token of its own | Containers callback |
| `POST` | `/api/v56/rmm-agent/logs/callback` | `rmm` | `rmm` | No sign-in, or a token of its own | Logs callback |
| `POST` | `/api/v56/rmm-agent/registry/callback` | `rmm` | `rmm` | No sign-in, or a token of its own | Registry callback |
| `POST` | `/api/v56/rmm-agent/script-callback` | `rmm` | `rmm` | No sign-in, or a token of its own | Script callback |
| `POST` | `/api/v56/rmm-agent/support-request` | `rmm` | `rmm` | No sign-in, or a token of its own | Support request |
| `POST` | `/api/v56/rmm-agent/telemetry` | `rmm` | `rmm` | No sign-in, or a token of its own | Telemetry |
| `POST` | `/api/v56/rmm-agent/usb-devices` | `rmm` | `rmm` | No sign-in, or a token of its own | Usb devices |
| `POST` | `/api/v56/rmm-agent/wake` | `rmm` | `rmm` | No sign-in, or a token of its own | Wake |

## `z9_rmm_config_editor` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/config-snapshots` | `rmm` | `read` | Sign-in; RMM role | Snapshots |
| `POST` | `/api/v59/config/read` | `rmm` | `settings` | Administrator; confirmation | Read |
| `POST` | `/api/v59/config/rollback` | `rmm` | `settings` | Administrator; confirmation | Rollback |
| `POST` | `/api/v59/config/write` | `rmm` | `settings` | Administrator; confirmation | Write |

## `z9_rmm_dispatch_routes` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/events` | `rmm` | `read` | Sign-in; RMM role | Events |
| `GET` | `/api/v56/rmm-agent/upcoming` | `rmm` | `read` | Sign-in; RMM role | Upcoming |
| `POST` | `/api/v56/rmm-agent/bulk-action` | `rmm` | `rmm` | Administrator; RMM role; confirmation | Bulk action |
| `POST` | `/api/v56/rmm-agent/dispatch` | `rmm` | `rmm` | Administrator; RMM role; confirmation | Dispatch |
| `POST` | `/api/v56/rmm-agent/dispatch-target` | `rmm` | `rmm` | Administrator; RMM role; confirmation | Dispatch target |
| `POST` | `/api/v56/rmm-agent/reboot` | `rmm` | `rmm` | Administrator; RMM role; confirmation | Reboot |

## `z9_rmm_enroll_routes` (10)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/companion-install.ps1` | `rmm` | `read` | No sign-in | Companion ps1 |
| `GET` | `/api/v56/rmm-agent/companion-install.sh` | `rmm` | `read` | No sign-in | Companion sh |
| `GET` | `/api/v56/rmm-agent/companion-secret` | `rmm` | `read` | Sign-in; administrator for all or part of it; RMM role | Companion secret |
| `GET` | `/api/v56/rmm-agent/install-mac.sh` | `rmm` | `read` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install-py.sh` | `rmm` | `read` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install.ps1` | `rmm` | `read` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install.sh` | `rmm` | `read` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/python-agent.py` | `rmm` | `read` | No sign-in | Python agent |
| `POST` | `/api/v56/rmm-agent/enroll-token` | `rmm` | `rmm` | Administrator | Enroll token |
| `POST` | `/api/v56/rmm-agent/register` | `rmm` | `rmm` | No sign-in, or a token of its own | Register |

## `z9_rmm_filevault` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/macos/posture` | `rmm` | `read` | Sign-in | Posture |
| `POST` | `/api/v59/macos/filevault/enable` | `rmm` | `rmm` | Administrator; confirmation | Enable |
| `POST` | `/api/v59/macos/filevault/escrow` | `rmm` | `rmm` | Administrator | Escrow |
| `POST` | `/api/v59/macos/filevault/reveal` | `rmm` | `rmm` | Administrator; confirmation | Reveal |

## `z9_rmm_ops_routes` (34)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/list` | `rmm` | `read` | Sign-in; RMM role | List |
| `GET` | `/api/v56/rmm-agent/ops/admin-drift` | `rmm` | `read` | Sign-in; RMM role | Admin drift |
| `GET` | `/api/v56/rmm-agent/ops/logs` | `rmm` | `read` | Sign-in; RMM role | Log snapshot |
| `GET` | `/api/v56/rmm-agent/ops/processes` | `rmm` | `read` | Sign-in; RMM role | Processes |
| `GET` | `/api/v56/rmm-agent/ops/registry` | `rmm` | `read` | Sign-in; RMM role | Registry snapshot |
| `GET` | `/api/v56/rmm-agent/ops/security-ops` | `rmm` | `read` | Sign-in; RMM role | Security ops |
| `GET` | `/api/v56/rmm-agent/session-log` | `rmm` | `read` | Sign-in; RMM role | Session log |
| `GET` | `/api/v56/rmm-agent/session-log/entry` | `rmm` | `read` | Sign-in; RMM role | Session log entry |
| `POST` | `/api/v56/rmm-agent/apps/auto-update` | `patching` | `rmm` | Administrator | App auto update |
| `POST` | `/api/v56/rmm-agent/apps/uninstall` | `rmm` | `rmm` | Administrator; confirmation | App uninstall |
| `POST` | `/api/v56/rmm-agent/force-update` | `rmm` | `rmm` | Administrator; RMM role | Force update |
| `POST` | `/api/v56/rmm-agent/location` | `rmm` | `rmm` | Administrator | Location |
| `POST` | `/api/v56/rmm-agent/ops/account-action` | `rmm` | `rmm` | Administrator; confirmation | Account action |
| `POST` | `/api/v56/rmm-agent/ops/action` | `rmm` | `rmm` | Administrator; RMM role | Process action |
| `POST` | `/api/v56/rmm-agent/ops/canary-deploy` | `rmm` | `rmm` | Administrator | Canary deploy |
| `POST` | `/api/v56/rmm-agent/ops/containers` | `rmm` | `rmm` | Administrator | Containers |
| `POST` | `/api/v56/rmm-agent/ops/escrow-key` | `rmm` | `rmm` | Administrator; confirmation | Escrow key |
| `POST` | `/api/v56/rmm-agent/ops/fim-accept` | `rmm` | `rmm` | Administrator; RMM role | Fim accept |
| `POST` | `/api/v56/rmm-agent/ops/fim-paths` | `rmm` | `rmm` | Administrator; RMM role | Fim paths |
| `POST` | `/api/v56/rmm-agent/ops/fim-scan` | `rmm` | `rmm` | Administrator; RMM role | Fim scan |
| `POST` | `/api/v56/rmm-agent/ops/identify` | `rmm` | `rmm` | Administrator; RMM role | Identify |
| `POST` | `/api/v56/rmm-agent/ops/inventory` | `rmm` | `rmm` | Administrator | Inventory |
| `POST` | `/api/v56/rmm-agent/ops/isolate` | `rmm` | `rmm` | Administrator; confirmation | Isolate |
| `POST` | `/api/v56/rmm-agent/ops/logs` | `rmm` | `rmm` | Administrator | Log tail |
| `POST` | `/api/v56/rmm-agent/ops/logs/explain` | `rmm` | `rmm` | Administrator | Log explain |
| `POST` | `/api/v56/rmm-agent/ops/processes` | `rmm` | `rmm` | Administrator; RMM role | Collect processes |
| `POST` | `/api/v56/rmm-agent/ops/registry` | `rmm` | `rmm` | Administrator; confirmation | Registry |
| `POST` | `/api/v56/rmm-agent/ops/report-now` | `rmm` | `rmm` | Administrator | Report now |
| `POST` | `/api/v56/rmm-agent/ops/safe-mode` | `rmm` | `rmm` | Administrator; RMM role; confirmation | Safe mode |
| `POST` | `/api/v56/rmm-agent/ops/services` | `rmm` | `rmm` | Administrator; RMM role | Service op |
| `POST` | `/api/v56/rmm-agent/ops/wol` | `rmm` | `rmm` | Administrator | Wol |
| `POST` | `/api/v56/rmm-agent/services/callback` | `rmm` | `rmm` | No sign-in, or a token of its own | Services callback |
| `POST` | `/api/v56/rmm-agent/services/watchlist` | `rmm` | `rmm` | Administrator; RMM role | Service watchlist |
| `POST` | `/api/v56/rmm-agent/session-log/summarize` | `rmm` | `rmm` | Administrator; RMM role | Session summarize |

## `z9_rmm_probe_mode` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/probe-discoveries` | `rmm` | `read` | Sign-in | State |
| `POST` | `/api/v59/agent-probe/ingest` | `always` | `rmm` | No sign-in, or a token of its own | What a server has found, with the token of its agent. |
| `POST` | `/api/v59/agent-probe/toggle` | `rmm` | `rmm` | Administrator | Toggle |

## `z9_rmm_remote_files` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v59/files/download` | `rmm` | `rmm` | Administrator; confirmation | Download |
| `POST` | `/api/v59/files/list` | `rmm` | `rmm` | Administrator; confirmation | List |
| `POST` | `/api/v59/files/upload` | `rmm` | `rmm` | Administrator; confirmation | Upload |

## `z9_rmm_session_routes` (34)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/fs/status` | `rmm` | `read` | Sign-in | Fs status |
| `GET` | `/api/v56/rmm-agent/pty/poll` | `rmm` | `read` | Sign-in | Pty poll |
| `GET` | `/api/v56/rmm-agent/pty/ws` | `rmm` | `read` | Sign-in | Pty ws |
| `GET` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | `read` | No sign-in | Rd agent chat |
| `GET` | `/api/v56/rmm-agent/rd/agent-ui` | `remote_desktop` | `read` | No sign-in | The texts for the user, in the language of their computer. |
| `GET` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | `read` | Sign-in | Rd chat |
| `GET` | `/api/v56/rmm-agent/rd/poll` | `remote_desktop` | `read` | Sign-in | Rd poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | `read` | No sign-in | Rd rtc agent poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | `read` | Sign-in | Rd rtc poll |
| `GET` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | `read` | Sign-in | Rd webrtc config |
| `GET` | `/api/v56/rmm-agent/rd/ws` | `remote_desktop` | `read` | Sign-in | Rd ws |
| `POST` | `/api/v56/rmm-agent/fs/agent-sync` | `rmm` | `rmm` | No sign-in, or a token of its own | Handler |
| `POST` | `/api/v56/rmm-agent/fs/request` | `rmm` | `rmm` | Administrator | Fs request |
| `POST` | `/api/v56/rmm-agent/fs/start` | `rmm` | `rmm` | Administrator; confirmation | Fs start |
| `POST` | `/api/v56/rmm-agent/fs/stop` | `rmm` | `rmm` | Administrator | Fs stop |
| `POST` | `/api/v56/rmm-agent/pty/agent-sync` | `rmm` | `rmm` | No sign-in, or a token of its own | Handler |
| `POST` | `/api/v56/rmm-agent/pty/guest` | `rmm` | `rmm` | Administrator | Whoever started the session lets a guest use it, takes that back, or sends them out. |
| `POST` | `/api/v56/rmm-agent/pty/input` | `rmm` | `rmm` | Administrator | Pty input |
| `POST` | `/api/v56/rmm-agent/pty/install-python` | `rmm` | `rmm` | Administrator; confirmation | Pty install python |
| `POST` | `/api/v56/rmm-agent/pty/join` | `rmm` | `rmm` | Administrator; confirmation | Another technician joins a running session, to watch it. |
| `POST` | `/api/v56/rmm-agent/pty/start` | `rmm` | `rmm` | Administrator; confirmation | Pty start |
| `POST` | `/api/v56/rmm-agent/pty/stop` | `rmm` | `rmm` | Administrator | Ends the session, or takes a guest out of it. |
| `POST` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | `rmm` | No sign-in, or a token of its own | Rd agent chat send |
| `POST` | `/api/v56/rmm-agent/rd/agent-sync` | `remote_desktop` | `rmm` | No sign-in, or a token of its own | Rd agent sync |
| `POST` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | `rmm` | Administrator | Rd chat send |
| `POST` | `/api/v56/rmm-agent/rd/consent` | `remote_desktop` | `rmm` | Administrator | Rd consent |
| `POST` | `/api/v56/rmm-agent/rd/guest` | `remote_desktop` | `rmm` | Administrator | Whoever started the session lets a guest use it, takes that back, or sends them out. |
| `POST` | `/api/v56/rmm-agent/rd/input` | `remote_desktop` | `rmm` | Administrator | Rd input |
| `POST` | `/api/v56/rmm-agent/rd/join` | `remote_desktop` | `rmm` | Administrator; confirmation | Another technician joins a running session, to watch it. |
| `POST` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | `rmm` | No sign-in, or a token of its own | Rd rtc agent signal |
| `POST` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | `rmm` | Administrator | Rd rtc signal |
| `POST` | `/api/v56/rmm-agent/rd/start` | `remote_desktop` | `rmm` | Administrator; confirmation | Rd start |
| `POST` | `/api/v56/rmm-agent/rd/stop` | `remote_desktop` | `rmm` | Administrator | Ends the session, or takes a guest out of it. |
| `POST` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | `rmm` | Administrator | Rd webrtc config save |

## `z9_rmm_step_up_routes` (9)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/my-roles` | `always` | `read` | Sign-in | My roles |
| `GET` | `/api/v56/rmm-agent/step-up/methods` | `always` | `read` | Sign-in | Methods |
| `GET` | `/api/v56/rmm-agent/step-up/push-result` | `always` | `read` | Sign-in | Push result |
| `GET` | `/api/v56/rmm-agent/step-up/sso-result` | `always` | `read` | Sign-in | Sso result |
| `POST` | `/api/v56/rmm-agent/step-up` | `always` | `rmm` | Administrator | Step up |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-start` | `always` | `rmm` | Administrator | Passkey start |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-verify` | `always` | `rmm` | Administrator | Passkey verify |
| `POST` | `/api/v56/rmm-agent/step-up/push-start` | `always` | `rmm` | Administrator | Push start |
| `POST` | `/api/v56/rmm-agent/step-up/sso-start` | `always` | `rmm` | Administrator | Sso start |

## `z9_rmm_usb_guard` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/usb/policy` | `rmm` | `read` | Sign-in | Policy |
| `POST` | `/api/v59/agent/role` | `rmm` | `rmm` | Administrator | Role |
| `POST` | `/api/v59/usb/event` | `rmm` | `rmm` | Administrator | Event |
| `POST` | `/api/v59/usb/log` | `rmm` | `rmm` | Administrator | Log |
| `POST` | `/api/v59/usb/policy` | `rmm` | `rmm` | Administrator; confirmation | Apply |

## `z9_rogue_mac` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/rogue` | `audit` | `read` | Sign-in | Get |
| `POST` | `/api/noc/rogue` | `audit` | `settings` | Administrator | Post |

## `z9_routing_tunnels` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v39/routing-tunnels` | `always` | `read` | Sign-in | Routing tunnels |

## `z9_runbook_wiki` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/wiki` | `rmm` | `read` | Sign-in | List |
| `GET` | `/api/v60/wiki/image/*` | `rmm` | `read` | Sign-in | Image get |
| `POST` | `/api/v60/wiki/delete` | `rmm` | `settings` | Administrator | Delete |
| `POST` | `/api/v60/wiki/image/delete` | `rmm` | `settings` | Administrator | Image delete |
| `POST` | `/api/v60/wiki/image/upload` | `rmm` | `settings` | Administrator | Image upload |
| `POST` | `/api/v60/wiki/markdown` | `rmm` | `settings` | Administrator | Markdown that somebody pastes into the editor of an article, as HTML. |
| `POST` | `/api/v60/wiki/reveal` | `rmm` | `settings` | Administrator; confirmation | Reveal |
| `POST` | `/api/v60/wiki/save` | `rmm` | `settings` | Administrator | Save |

## `z9_saved_views` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/saved-views` | `always` | `read` | Sign-in | Views get |
| `POST` | `/api/noc/saved-views` | `always` | `map` | Administrator | Views save |

## `z9_scheduled_reports` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/reports/schedules` | `always` | `read` | Sign-in; administrator for all or part of it | Report schedules list |
| `POST` | `/api/v57/reports/generate` | `always` | `settings` | Sign-in | Reports generate |
| `POST` | `/api/v57/reports/schedules/delete` | `always` | `settings` | Administrator | Report schedules delete |
| `POST` | `/api/v57/reports/schedules/run` | `always` | `settings` | Administrator | Report schedules run |
| `POST` | `/api/v57/reports/schedules/save` | `always` | `settings` | Administrator | Report schedules save |

## `z9_secret_refs` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v43/secrets/config` | `always` | `read` | Sign-in; administrator for all or part of it | Secrets config get |
| `POST` | `/api/v43/secrets/config` | `always` | `admin` | Administrator | Secrets config post |
| `POST` | `/api/v43/secrets/test` | `always` | `admin` | Administrator | Secrets test |

## `z9_self_healing` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v40/self-heal` | `always` | `read` | Sign-in | Self heal get |
| `POST` | `/api/v40/self-heal` | `always` | `settings` | Administrator | Self heal post |
| `POST` | `/api/v40/self-heal/delete` | `always` | `settings` | Administrator | Self heal delete |
| `POST` | `/api/v40/self-heal/run` | `always` | `settings` | Administrator | Self heal run |

## `z9_self_update` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v25/update-check` | `always` | `read` | Sign-in | Whats new |
| `GET` | `/api/v39/update/check` | `always` | `read` | Sign-in | Check |
| `GET` | `/api/v39/update/config` | `always` | `read` | Sign-in; administrator for all or part of it | Config |
| `POST` | `/api/v39/update/apply` | `always` | `admin` | Administrator | Apply |
| `POST` | `/api/v39/update/config` | `always` | `settings` | Administrator | Config save |

## `z9_services` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/service-check` | `always` | `scans` | Administrator | Service check |

## `z9_session_replays` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/replays` | `always` | `read` | Sign-in | List |
| `GET` | `/api/v63/replays/*` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v63/replays/record` | `always` | `settings` | Administrator | Record |

## `z9_settings_routes` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/settings` | `always` | `read` | Sign-in; administrator for all or part of it | Get |
| `POST` | `/api/settings` | `always` | `settings` | Administrator | Save |

## `z9_shutdown_seq` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/shutdown-seqs` | `always` | `read` | Sign-in | List |
| `POST` | `/api/v45/shutdown-seqs` | `always` | `power` | Administrator | Save |
| `POST` | `/api/v45/shutdown-seqs/delete` | `always` | `power` | Administrator | Delete |
| `POST` | `/api/v45/shutdown-seqs/run` | `always` | `power` | Administrator | Run |

## `z9_site_agents` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v38/agent/download` | `always` | `read` | Sign-in | Agent download |
| `GET` | `/api/v38/agents` | `always` | `read` | Sign-in | Agents list |
| `POST` | `/api/v38/agent/report` | `always` | `settings` | No sign-in, or a token of its own; RMM role | The hosts a remote site agent has found (API key, an emergency session, or a user who may change the map). |

## `z9_sites` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v76/sites` | `always` | `read` | Sign-in | Sites |

## `z9_smart_home_routes` (21)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/dirigera/status` | `iot` | `read` | Sign-in | Dirigera status |
| `GET` | `/api/ha/status` | `iot` | `read` | Sign-in | Ha status |
| `GET` | `/api/hue/status` | `iot` | `read` | Sign-in | Hue status |
| `POST` | `/api/dirigera/clear-nodes` | `iot` | `settings` | Administrator | Dirigera clear nodes |
| `POST` | `/api/dirigera/pair/complete` | `iot` | `settings` | Administrator | Dirigera pair complete |
| `POST` | `/api/dirigera/pair/start` | `iot` | `settings` | Administrator | Dirigera pair start |
| `POST` | `/api/dirigera/sync` | `iot` | `settings` | Administrator | Dirigera sync |
| `POST` | `/api/dirigera/test` | `iot` | `settings` | Administrator | Dirigera test |
| `POST` | `/api/ha/clear-nodes` | `iot` | `settings` | Administrator | Ha clear nodes |
| `POST` | `/api/ha/mdns-discover` | `iot` | `settings` | Administrator | Ha mdns |
| `POST` | `/api/ha/publish-sensors` | `iot` | `settings` | Administrator | Ha publish sensors |
| `POST` | `/api/ha/sync` | `iot` | `settings` | Administrator | Ha sync |
| `POST` | `/api/ha/test` | `iot` | `settings` | Administrator | Ha test |
| `POST` | `/api/homey/clear-nodes` | `iot` | `settings` | Administrator | Homey clear nodes |
| `POST` | `/api/homey/sync` | `iot` | `settings` | Administrator | Homey sync |
| `POST` | `/api/homey/test` | `iot` | `settings` | Administrator | Homey test |
| `POST` | `/api/hue/clear-nodes` | `iot` | `settings` | Administrator | Hue clear nodes |
| `POST` | `/api/hue/discover` | `iot` | `settings` | Administrator | Hue discover |
| `POST` | `/api/hue/pair` | `iot` | `settings` | Administrator | Hue pair |
| `POST` | `/api/hue/sync` | `iot` | `settings` | Administrator | Hue sync |
| `POST` | `/api/hue/test` | `iot` | `settings` | Administrator | Hue test |

## `z9_smart_plug_meters` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/smart-plugs/meter-config` | `always` | `read` | Sign-in; administrator for all or part of it | Meter config get |
| `GET` | `/api/v62/smart-plugs/meters` | `always` | `read` | Sign-in; administrator for all or part of it | Meters list |
| `POST` | `/api/v62/smart-plugs/meter-config` | `always` | `settings` | Sign-in | Meter config save |
| `POST` | `/api/v62/smart-plugs/meter-read` | `always` | `settings` | Sign-in | Meter read |

## `z9_snmp_bandwidth` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/noc/snmp-bandwidth` | `stats` | `settings` | Administrator | Post |

## `z9_snmp_trap_receiver` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v59/traps` | `audit` | `read` | Sign-in | Status |
| `POST` | `/api/v59/traps/control` | `audit` | `settings` | Administrator | Control |
| `POST` | `/api/v59/traps/test` | `audit` | `settings` | Administrator | Test |

## `z9_sos` (9)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/sos/program` | `remote_desktop` | `read` | No sign-in | The support program for one request, with its key inside. |
| `GET` | `/api/v56/rmm-agent/sos/config` | `remote_desktop` | `read` | Sign-in | Config |
| `POST` | `/api/sos/start` | `remote_desktop` | `settings` | No sign-in, or a token of its own | The user asks for help: a PIN, and the key of the program. |
| `POST` | `/api/sos/status` | `remote_desktop` | `settings` | No sign-in, or a token of its own | How far the request of this page is. |
| `POST` | `/api/sos/stop` | `remote_desktop` | `settings` | No sign-in, or a token of its own | The user ends the session from the page. |
| `POST` | `/api/sos/wait` | `remote_desktop` | `settings` | No sign-in, or a token of its own | The support program waits here for the technician. |
| `POST` | `/api/v56/rmm-agent/sos/config` | `remote_desktop` | `rmm` | Administrator | Turns support with a PIN on or off. |
| `POST` | `/api/v56/rmm-agent/sos/look` | `remote_desktop` | `rmm` | Administrator | Whether the program is running on the computer with this PIN, and what system it has. |
| `POST` | `/api/v56/rmm-agent/sos/start` | `remote_desktop` | `rmm` | Administrator; confirmation | Starts Remote Desktop on the computer that waits with this PIN. |

## `z9_split_dns` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v40/dns-studio` | `always` | `settings` | Administrator | Dns studio |

## `z9_spot_price` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/spot-price` | `iot` | `read` | Sign-in | Spot price |
| `GET` | `/api/v49/spot-price/config` | `iot` | `read` | Sign-in | Spot config get |
| `POST` | `/api/v49/spot-price/config` | `iot` | `settings` | Administrator | Spot config save |

## `z9_ssdp_discovery` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/discover-services` | `always` | `scans` | Administrator | Discover |

## `z9_ssh_keys` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/ssh-keys` | `always` | `read` | Sign-in | Ssh keys get |
| `POST` | `/api/v41/ssh-keys/delete` | `always` | `settings` | Administrator | Ssh keys delete |
| `POST` | `/api/v41/ssh-keys/generate` | `always` | `settings` | Administrator | Ssh keys generate |
| `POST` | `/api/v41/ssh-keys/import` | `always` | `settings` | Administrator | Ssh keys import |

## `z9_sso` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v35/oidc/callback` | `always` | `read` | No sign-in | Oidc callback |
| `GET` | `/api/v35/oidc/config` | `always` | `read` | No sign-in; administrator for all or part of it | Oidc config get |
| `GET` | `/api/v35/oidc/login` | `always` | `read` | No sign-in | Oidc login |
| `POST` | `/api/v35/oidc/config` | `always` | `admin` | Administrator | Oidc config post |

## `z9_stale_addresses` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/ipam/stale` | `always` | `read` | Sign-in | Stale |

## `z9_standby_servers` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/ha/config` | `always` | `read` | Sign-in | Ha config get |
| `POST` | `/api/v57/ha/config` | `always` | `settings` | Administrator | Ha config save |
| `POST` | `/api/v57/ha/probe` | `always` | `settings` | Administrator | Ha probe |

## `z9_status_history` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/uptime` | `always` | `read` | Sign-in | The last 30 days of the devices in ?nodes=id,id (Live Stats). |

## `z9_status_page` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v39/status-page/config` | `always` | `read` | Sign-in; administrator for all or part of it | Status config get |
| `POST` | `/api/v39/status-page/config` | `always` | `settings` | Administrator | Status config post |

## `z9_status_pages` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/status-pages` | `services_view` | `read` | Sign-in | Status pages list |
| `GET` | `/api/v57/status-pages/*` | `services_view` | `read` | No sign-in | No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password). |
| `POST` | `/api/v57/status-pages/delete` | `services_view` | `settings` | Administrator | Status pages delete |
| `POST` | `/api/v57/status-pages/save` | `services_view` | `settings` | Administrator | Status pages save |

## `z9_stepup_policy` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v60/stepup/challenge` | `always` | `read` | Sign-in | Challenge |
| `GET` | `/api/v60/stepup/policy` | `always` | `read` | Sign-in | Policy |
| `POST` | `/api/v60/stepup/passkeys/delete` | `always` | `admin` | Administrator | Delete |
| `POST` | `/api/v60/stepup/passkeys/register` | `always` | `admin` | Administrator | Register |
| `POST` | `/api/v60/stepup/policy` | `always` | `admin` | Administrator | Policy save |

## `z9_store_app` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/store-app` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/store-app` | `always` | `settings` | Administrator | Save |
| `POST` | `/api/store-app/move-export` | `always` | `settings` | Administrator; confirmation | The file that takes this Z9 to another server, see z9_server_move.py. |

## `z9_storm_watch` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v60/packet-storm/port` | `audit` | `settings` | Administrator; confirmation | Port |
| `POST` | `/api/v60/packet-storm/watch` | `audit` | `settings` | Administrator | Config |

## `z9_subnet_planner` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/ipam/calc` | `always` | `read` | Sign-in | Calc |
| `POST` | `/api/v40/cidr/plan` | `always` | `settings` | Sign-in | Cidr plan |

## `z9_switch_port_notes` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v52/switch/capabilities` | `always` | `read` | Sign-in | Switch capabilities |
| `GET` | `/api/v52/switch/port-actions` | `always` | `read` | Sign-in | Switch actions list |
| `POST` | `/api/v52/switch/port-action` | `always` | `power` | Administrator; confirmation | Switch action exec |

## `z9_syslog_rules` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v50/syslog-rules` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v50/syslog-rules` | `always` | `settings` | Administrator | Post |

## `z9_syslog_traps` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/syslog` | `always` | `read` | Sign-in | Syslog get |
| `POST` | `/api/noc/syslog` | `always` | `settings` | Administrator | Syslog post |

## `z9_threat_radar` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/security/threat-radar` | `audit` | `read` | Sign-in | State |
| `POST` | `/api/security/threat-radar/refresh` | `audit` | `settings` | Administrator | Refresh |
| `POST` | `/api/security/threat-radar/scan` | `audit` | `scans` | Administrator | Scan |

## `z9_ticket_ai` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/ai-summary` | `always` | `settings` | Administrator | Summary |
| `POST` | `/api/v57/tickets/ai-title` | `always` | `settings` | Administrator | Title |
| `POST` | `/api/v57/tickets/ai-write` | `always` | `settings` | Administrator | Write |

## `z9_ticket_ai_own` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v51/ai/ticket-writing` | `always` | `read` | Sign-in | Get |
| `POST` | `/api/v51/ai/ticket-writing` | `always` | `settings` | Administrator | Save |

## `z9_ticket_ai_wiki` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/ai-draft` | `rmm` | `settings` | Administrator | <lambda> |
| `POST` | `/api/v57/tickets/ai-wiki` | `rmm` | `settings` | Administrator | <lambda> |

## `z9_ticket_checklist` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/checklist` | `always` | `settings` | Administrator | Checklist |
| `POST` | `/api/v57/tickets/checklist-template` | `always` | `settings` | Administrator | Template |

## `z9_ticket_cmdb` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/items` | `always` | `settings` | Administrator | {id, add: [keys], remove: [keys]} |

## `z9_ticket_dashboard` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/tickets/dashboard` | `always` | `read` | Sign-in | Dashboard |

## `z9_ticket_files` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/tickets/file` | `always` | `read` | Sign-in | File |

## `z9_ticket_links` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/link` | `always` | `settings` | Administrator | Link |
| `POST` | `/api/v57/tickets/merge` | `always` | `settings` | Administrator | Merge |
| `POST` | `/api/v57/tickets/split` | `always` | `settings` | Administrator | Split |

## `z9_ticket_mail` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mail/tickets` | `always` | `read` | Sign-in | Settings |
| `POST` | `/api/mail/tickets` | `always` | `settings` | Administrator | Settings save |
| `POST` | `/api/mail/tickets/check` | `always` | `settings` | Administrator | Check |
| `POST` | `/api/v57/tickets/reply` | `always` | `settings` | Administrator | Reply |

## `z9_ticket_mail_texts` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mail/tickets/texts` | `always` | `read` | Sign-in | Texts |
| `POST` | `/api/mail/tickets/texts` | `always` | `settings` | Administrator | Texts save |

## `z9_ticket_pending` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/pending` | `always` | `settings` | Administrator | Pending |

## `z9_ticket_pictures` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/tickets/picture` | `always` | `read` | Sign-in | Picture |

## `z9_ticket_signature` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/mail/tickets/signature` | `always` | `read` | Sign-in | Company |
| `GET` | `/api/v57/tickets/signature` | `always` | `read` | Sign-in | What goes below the e-mails of whoever asks. |
| `POST` | `/api/mail/tickets/preview` | `always` | `settings` | Administrator | An e-mail as the customer sees it. html: a signature that is not saved yet. auto: an e-mail that Z9 writes by itself. |
| `POST` | `/api/mail/tickets/signature` | `always` | `settings` | Administrator | Company save |

## `z9_ticket_tags` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v57/tickets/tags` | `always` | `settings` | Administrator | Tags |

## `z9_tickets` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/tickets` | `always` | `read` | Sign-in | Tickets list |
| `POST` | `/api/v57/tickets/bulk` | `always` | `settings` | Administrator | Assigns or closes several tickets at once. |
| `POST` | `/api/v57/tickets/create` | `always` | `settings` | Administrator | Tickets create |
| `POST` | `/api/v57/tickets/delete` | `always` | `settings` | Administrator | Tickets delete |
| `POST` | `/api/v57/tickets/psa-config` | `always` | `settings` | Administrator | Tickets psa config |
| `POST` | `/api/v57/tickets/update` | `always` | `settings` | Administrator | Tickets update |
| `POST` | `/api/v57/tickets/webhook-inbound` | `always` | `settings` | No sign-in, or a token of its own | Tickets from a helpdesk system: no sign-in, but the inbound secret of the PSA settings. |

## `z9_time_travel` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v42/timetravel` | `audit` | `read` | Sign-in | Timetravel |
| `GET` | `/api/v60/timemachine/diff` | `audit` | `read` | Sign-in | Diff |
| `GET` | `/api/v60/timemachine/snapshots` | `audit` | `read` | Sign-in | Snapshots |
| `POST` | `/api/v60/timemachine/snapshot` | `audit` | `settings` | Administrator | Snapshot |

## `z9_tls` (7)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/tls/status` | `always` | `read` | Sign-in; administrator for all or part of it | Status |
| `POST` | `/api/tls/clear` | `always` | `settings` | Administrator | Clear |
| `POST` | `/api/tls/config` | `always` | `settings` | Administrator | Config |
| `POST` | `/api/tls/import` | `always` | `settings` | Administrator | Import |
| `POST` | `/api/tls/letsencrypt/issue` | `always` | `settings` | Administrator | Letsencrypt issue |
| `POST` | `/api/tls/preflight` | `always` | `settings` | Administrator | Preflight |
| `POST` | `/api/tls/self-signed` | `always` | `settings` | Administrator | Self signed |

## `z9_tls_radar` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v56/tls-radar` | `ops_radars` | `read` | Sign-in | List |
| `POST` | `/api/v56/tls-radar/scan` | `ops_radars` | `scans` | Administrator | Scan |
| `POST` | `/api/v56/tls-radar/targets/add` | `ops_radars` | `settings` | Administrator | Add |
| `POST` | `/api/v56/tls-radar/targets/delete` | `ops_radars` | `settings` | Administrator | Delete |

## `z9_totp` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v37/totp/status` | `always` | `read` | Sign-in | Totp status |
| `POST` | `/api/v37/totp/disable` | `always` | `admin` | Sign-in | Totp disable |
| `POST` | `/api/v37/totp/enable` | `always` | `admin` | Sign-in | Totp enable |
| `POST` | `/api/v37/totp/setup` | `always` | `admin` | Sign-in | Totp setup |

## `z9_truenas_pools` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v29/truenas-pools` | `always` | `read` | Sign-in | Truenas pools |

## `z9_truenas_rmm` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v65/truenas-hosts` | `rmm` | `read` | Sign-in | List |
| `GET` | `/api/v65/truenas-hosts/detail` | `rmm` | `read` | Sign-in | Detail |
| `POST` | `/api/v65/truenas-hosts/delete` | `rmm` | `rmm` | Sign-in; RMM role | Delete |
| `POST` | `/api/v65/truenas-hosts/save` | `rmm` | `rmm` | Sign-in; RMM role | Save |

## `z9_ui_visibility` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v57/ui-visibility` | `always` | `read` | Sign-in | Ui vis get |
| `POST` | `/api/v57/ui-visibility` | `always` | `settings` | Administrator | Ui vis save |

## `z9_update_cache` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/v56/rmm-agent/update-cache` | `rmm` | `rmm` | Administrator | Save |

## `z9_ups` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/noc/ups-mappings` | `always` | `read` | Sign-in | Mappings get |
| `POST` | `/api/noc/ups-mappings` | `always` | `settings` | Administrator | Mappings save |
| `POST` | `/api/noc/ups-probe` | `always` | `scans` | Administrator | Probe |
| `POST` | `/api/ups-status` | `always` | `settings` | Administrator | Nut status |

## `z9_uptime_kuma` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v39/uptime-kuma` | `always` | `read` | Sign-in | Uptime kuma |

## `z9_vendor_clients` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `POST` | `/api/noc/vendor-probe` | `always` | `scans` | Administrator | Vendor probe |

## `z9_vlan_audit` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v25/vlan-audit` | `always` | `read` | Sign-in | Vlan audit |

## `z9_vpn_mesh` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v35/vpn-mesh/config` | `always` | `read` | Sign-in | Vpn mesh config get |
| `POST` | `/api/v25/vpn/config` | `always` | `settings` | Administrator | Vpn overlay save |
| `POST` | `/api/v35/vpn-mesh/config` | `always` | `settings` | Administrator | Vpn mesh config post |

## `z9_vpn_peers` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v25/vpn` | `always` | `read` | Sign-in | Overlay |
| `GET` | `/api/v35/vpn-mesh` | `always` | `read` | Sign-in | Mesh |
| `GET` | `/api/vpn-inventory` | `always` | `read` | Sign-in | The VPN peers of this server matched to map devices, and the site-to-site tunnels drawn on the map. |
| `POST` | `/api/vpn-peers` | `always` | `settings` | Sign-in | Local peers |

## `z9_wake_on_lan` (5)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v41/boot-seq` | `always` | `read` | Sign-in | Boot seq get |
| `POST` | `/api/v41/boot-seq` | `always` | `power` | Administrator | Boot seq post |
| `POST` | `/api/v41/boot-seq/delete` | `always` | `power` | Administrator | Boot seq delete |
| `POST` | `/api/v41/boot-seq/run` | `always` | `power` | Administrator | Boot seq run |
| `POST` | `/api/v41/wol/send` | `always` | `power` | Administrator | Wol send |

## `z9_wake_schedules` (3)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v24/wol-automation` | `always` | `read` | Sign-in | Wol get |
| `POST` | `/api/v24/wol-automation` | `always` | `power` | Administrator | Wol post |
| `POST` | `/api/v24/wol-automation/wake-group` | `always` | `power` | Administrator | Wake group |

## `z9_wan_latency` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/wan-latency` | `always` | `read` | Sign-in | Status |

## `z9_wan_speedtest` (11)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v42/speedtest` | `always` | `read` | Sign-in | Get |
| `GET` | `/api/v56/wan-speedtest` | `always` | `read` | Sign-in | Wan status |
| `GET` | `/api/v62/bufferbloat/history` | `always` | `read` | Sign-in | Bufferbloat history |
| `POST` | `/api/isp-speedtest` | `always` | `scans` | Administrator | Isp speedtest |
| `POST` | `/api/speedtest-tracker/sync` | `always` | `settings` | Administrator | Tracker sync |
| `POST` | `/api/speedtest-tracker/test` | `always` | `settings` | Administrator | Tracker test |
| `POST` | `/api/v42/speedtest/run` | `always` | `scans` | Administrator | Run |
| `POST` | `/api/v56/wan-speedtest/clear` | `always` | `settings` | Administrator | Wan clear |
| `POST` | `/api/v56/wan-speedtest/config` | `always` | `settings` | Administrator | Wan config |
| `POST` | `/api/v56/wan-speedtest/run` | `always` | `scans` | Administrator | Wan run |
| `POST` | `/api/v62/bufferbloat/record` | `always` | `settings` | Administrator | Bufferbloat record |

## `z9_wan_trace` (2)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/wan-trace/last` | `always` | `read` | Sign-in | Last |
| `POST` | `/api/v62/wan-trace/run` | `always` | `scans` | Administrator | Run |

## `z9_warroom` (8)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v53/warroom` | `audit` | `read` | Sign-in | Warroom get |
| `GET` | `/api/v53/warroom/plug-links` | `always` | `read` | Sign-in | Warroom plug links get |
| `POST` | `/api/v53/warroom/incident` | `audit` | `settings` | Administrator | Warroom incident |
| `POST` | `/api/v53/warroom/lock` | `audit` | `settings` | Administrator | Warroom lock |
| `POST` | `/api/v53/warroom/note` | `audit` | `settings` | Administrator | Warroom note |
| `POST` | `/api/v53/warroom/note/delete` | `audit` | `settings` | Administrator | Warroom note delete |
| `POST` | `/api/v53/warroom/plug-links` | `always` | `settings` | Administrator | Warroom plug links post |
| `POST` | `/api/v53/warroom/unlock` | `audit` | `settings` | Administrator | Warroom unlock |

## `z9_warroom_report` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v63/warroom/postmortem` | `always` | `read` | Sign-in | Postmortem |

## `z9_watchdogs` (4)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v45/watchdogs` | `services_view` | `read` | Sign-in | Watchdogs list |
| `POST` | `/api/v45/watchdogs` | `services_view` | `settings` | Administrator | Watchdogs save |
| `POST` | `/api/v45/watchdogs/delete` | `services_view` | `settings` | Administrator | Watchdogs delete |
| `POST` | `/api/v45/watchdogs/run` | `services_view` | `settings` | Administrator | Watchdogs run |

## `z9_webpush` (6)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v62/webpush/subscriptions` | `always` | `read` | Sign-in; administrator for all or part of it | All signed-up browsers for an administrator, and the own ones for everybody else. |
| `GET` | `/api/v62/webpush/vapid-key` | `always` | `read` | Sign-in | Vapid key |
| `POST` | `/api/v62/webpush/action` | `always` | `settings` | No sign-in, or a token of its own | Yes or no from the button of a phone notification. It carries no sign-in: the token in the notification stands for one. |
| `POST` | `/api/v62/webpush/subscribe` | `always` | `settings` | Administrator; confirmation | Subscribe |
| `POST` | `/api/v62/webpush/test` | `always` | `settings` | Sign-in | Only to the browsers of who asks. |
| `POST` | `/api/v62/webpush/unsubscribe` | `always` | `settings` | Administrator; RMM role | Unsubscribe |

## `z9_wifi_radar` (1)

| Method | Path | Switch | Token scope | Who | What it does |
|---|---|---|---|---|---|
| `GET` | `/api/v49/wifi-radar` | `map` | `read` | Sign-in | Wifi radar |
