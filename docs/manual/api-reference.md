# HTTP API reference

Generated list of every `/api/...` route served by Z9 Control Center, grouped by the Python module that owns it.

- **Total `/api/...` routes**: 1036
- **Signing in**: send the token that `POST /api/auth/unlock` or the Business Mode sign-in gives as `X-LanMap-Token`, or an API key as `X-Api-Key` or `Authorization: Bearer <key>`. Without an Admin PIN and Business Mode, every route is open.
- **Sign-in** routes that read are open to everybody unless a sign-in is required in *Settings → Security*.
- **Administrator**: the Admin PIN, an API key, or a Business Mode user with the permission for it.
- **Confirmation**: needs a fresh confirmation too, sent as `X-LanMap-StepUp-Token` (from `POST /api/v56/rmm-agent/step-up`).
- **Switch**: the module switch the route belongs to. Turned off, a module disappears from the page. Its routes only stop answering for `audit`, `devices`, `dns_zones`, `flows`, `integrations`, `iot`, `map`, `ops_radars`, `patching`, `portal`, `psa_billing`, `rack_ipam`, `remote_desktop`, `rmm`, `services_view`, `stats`.
- **Regenerate**: run `py -3 scripts/generate_api_reference.py` after adding or changing routes.

## `aruba_central_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/aruba-central/sync` | `always` | Administrator | Sync |
| `POST` | `/api/aruba-central/test` | `always` | Administrator | Test |

## `aruba_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/aruba/sync` | `always` | Administrator | Sync |
| `POST` | `/api/aruba/test` | `always` | Administrator | Test |

## `azure_client` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v31/azure` | `always` | Sign-in | Azure overview |
| `GET` | `/api/v31/azure/config` | `always` | Sign-in | Azure config get |
| `POST` | `/api/v31/azure/config` | `always` | Administrator | Azure config post |
| `POST` | `/api/v31/azure/test` | `always` | Administrator | Azure test |

## `business_mode` (16)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v34/business/config` | `always` | Sign-in; administrator for all or part of it | Config get |
| `GET` | `/api/v34/business/me` | `always` | Sign-in | Me |
| `GET` | `/api/v34/business/prefs` | `always` | Sign-in | Prefs get |
| `GET` | `/api/v34/business/sessions` | `always` | Sign-in; RMM role | Sessions get |
| `GET` | `/api/v34/business/users` | `always` | Sign-in; RMM role | Users get |
| `POST` | `/api/v34/business/config` | `always` | Administrator | Config post |
| `POST` | `/api/v34/business/groups` | `always` | Administrator | Groups post |
| `POST` | `/api/v34/business/groups/delete` | `always` | Administrator | Groups delete |
| `POST` | `/api/v34/business/login` | `always` | No sign-in, or a token of its own | Login |
| `POST` | `/api/v34/business/logout` | `always` | No sign-in, or a token of its own | Logout |
| `POST` | `/api/v34/business/migrate` | `always` | Administrator | Migrate |
| `POST` | `/api/v34/business/prefs` | `always` | Sign-in | Prefs post |
| `POST` | `/api/v34/business/sessions/revoke` | `always` | Administrator | Sessions revoke |
| `POST` | `/api/v34/business/test` | `always` | Administrator | Test |
| `POST` | `/api/v34/business/users` | `always` | Administrator | Users post |
| `POST` | `/api/v34/business/users/delete` | `always` | Administrator | Users delete |

## `cert_domain_tracker` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/domains-certs` | `always` | Sign-in | List |
| `POST` | `/api/domains-certs` | `always` | Administrator | {"add": entry} or {"remove": entry} change one entry of the list; {"items": [...]} replaces all of it. |
| `POST` | `/api/domains-certs/check` | `always` | Administrator | Check |

## `checkmk_client` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/checkmk/status` | `always` | Sign-in | Checkmk status |
| `POST` | `/api/v59/checkmk/acknowledge` | `always` | Administrator | Checkmk acknowledge |
| `POST` | `/api/v59/checkmk/config` | `always` | Administrator | Checkmk config |
| `POST` | `/api/v59/checkmk/downtime` | `always` | Administrator | Checkmk downtime |
| `POST` | `/api/v59/checkmk/test` | `always` | Administrator | Checkmk test |

## `fiber_ont_client` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v32/fiber` | `always` | Sign-in | Fiber overview |
| `GET` | `/api/v32/fiber/config` | `always` | Sign-in; administrator for all or part of it | Fiber config get |
| `POST` | `/api/v32/fiber/config` | `always` | Administrator | Fiber config post |
| `POST` | `/api/v32/fiber/test` | `always` | Administrator | Fiber test |

## `gcp_client` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v37/gcp/config` | `always` | Sign-in | Gcp config get |
| `GET` | `/api/v37/gcp/overview` | `always` | Sign-in | Gcp overview |
| `POST` | `/api/v37/gcp/config` | `always` | Administrator | Gcp config post |
| `POST` | `/api/v37/gcp/test` | `always` | Administrator | Gcp test |

## `ilo_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/ilo/sync` | `always` | Administrator | Sync |
| `POST` | `/api/ilo/test` | `always` | Administrator | Test |

## `lannoc_admin_pin_routes` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/auth/status` | `always` | No sign-in | Status |
| `GET` | `/api/v37/security/require-login` | `always` | No sign-in | Require login get |
| `POST` | `/api/auth/api-key` | `always` | Unlocked with the Admin PIN | Api key |
| `POST` | `/api/auth/lock` | `always` | No sign-in, or a token of its own | Lock |
| `POST` | `/api/auth/set-pin` | `always` | No sign-in, or a token of its own | Set pin |
| `POST` | `/api/auth/setup` | `always` | No sign-in, or a token of its own | Setup |
| `POST` | `/api/auth/unlock` | `always` | No sign-in, or a token of its own | Unlock |
| `POST` | `/api/v37/security/require-login` | `always` | Administrator | Require login post |

## `lannoc_ai_chat` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v45/ai/chat` | `always` | Administrator | Ai chat |

## `lannoc_ai_flow_builder` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/build-flow` | `always` | Administrator | Ai build flow |

## `lannoc_ai_reports` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/exec-summary` | `always` | Administrator | Ai exec summary |
| `POST` | `/api/v51/ai/explain` | `always` | Administrator | Ai explain |
| `POST` | `/api/v51/ai/incident-report` | `always` | Administrator | Ai incident report |

## `lannoc_airgap_bundle` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/airgap/export-audit` | `always` | Sign-in | Export |
| `GET` | `/api/v61/airgap/site` | `always` | Sign-in | Site |
| `GET` | `/api/v61/airgap/sites` | `always` | Sign-in | Sites |
| `POST` | `/api/v61/airgap/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v61/airgap/import-audit` | `always` | Administrator | Import |

## `lannoc_alert_correlation` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/alert-correlation/config` | `always` | Sign-in | Config get |
| `GET` | `/api/v63/alert-correlation/evaluate` | `always` | Sign-in | Evaluate |
| `POST` | `/api/v63/alert-correlation/ack` | `always` | Administrator | Ack |
| `POST` | `/api/v63/alert-correlation/config` | `always` | Administrator | Config save |
| `POST` | `/api/v63/alert-correlation/evaluate` | `always` | Administrator | Evaluate given |

## `lannoc_alert_routes` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/alerts/history` | `always` | Sign-in | History |
| `POST` | `/api/alerts/ack` | `always` | Administrator | Ack |
| `POST` | `/api/alerts/test` | `always` | Administrator | Test |

## `lannoc_alert_routing` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/alerts/routing` | `always` | Sign-in | Alert routing get |
| `POST` | `/api/v38/alerts/routing` | `always` | Administrator | Alert routing post |
| `POST` | `/api/v38/alerts/test-channel` | `always` | Administrator | Alert test channel |

## `lannoc_alert_tickets` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v56/psa/alerts/autoclose` | `psa_billing` | Administrator | Psa alerts autoclose |
| `POST` | `/api/v56/psa/alerts/dedup` | `psa_billing` | Administrator | Psa alerts dedup |

## `lannoc_android_companion` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v64/android-companion/devices` | `always` | Sign-in; administrator for all or part of it | Devices |
| `GET` | `/api/v64/android-companion/stream` | `always` | No sign-in | Stream |
| `POST` | `/api/v64/android-companion/action` | `always` | No sign-in, or a token of its own | Action |
| `POST` | `/api/v64/android-companion/pair` | `always` | No sign-in, or a token of its own | Pair |
| `POST` | `/api/v64/android-companion/pair-start` | `always` | Sign-in; confirmation | Pair start |
| `POST` | `/api/v64/android-companion/revoke` | `always` | Sign-in | Revoke |
| `POST` | `/api/v64/android-companion/test` | `always` | Sign-in | Test |

## `lannoc_annotations` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/annotations` | `always` | Sign-in | Annotations get |
| `POST` | `/api/v29/annotations` | `always` | Administrator, or `map:write` | Annotations post |

## `lannoc_ansible` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/ansible/inventory` | `always` | Sign-in | Inventory |
| `GET` | `/api/v30/ansible/jobs` | `always` | Sign-in; RMM role | Jobs |
| `GET` | `/api/v30/ansible/playbooks` | `always` | Sign-in | Playbooks get |
| `POST` | `/api/v30/ansible/adhoc` | `always` | Administrator | Adhoc |
| `POST` | `/api/v30/ansible/node-vars` | `always` | Administrator | Node vars |
| `POST` | `/api/v30/ansible/playbooks` | `always` | Administrator | Playbooks post |
| `POST` | `/api/v30/ansible/run` | `always` | Administrator | Run |

## `lannoc_ansible_bridge` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v30/ansible/bridge` | `always` | Sign-in; administrator for all or part of it | Bridge get |
| `POST` | `/api/v30/ansible/bridge/config` | `always` | Administrator; RMM role | Bridge config |
| `POST` | `/api/v30/ansible/bridge/trigger` | `always` | Administrator | Bridge trigger |

## `lannoc_app_patching` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/app-patching/policy` | `rmm` | Sign-in | Policy |
| `POST` | `/api/v62/app-patching/policy` | `rmm` | Administrator | Policy save |
| `POST` | `/api/v62/app-patching/run` | `rmm` | Administrator; confirmation | Run |

## `lannoc_app_vulnerabilities` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v86/cve/report` | `audit` | Sign-in | Cve report |
| `POST` | `/api/v86/cve/patch` | `audit` | Administrator | Cve patch |
| `POST` | `/api/v86/cve/scan` | `audit` | Administrator | Cve scan |

## `lannoc_arp_guard` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v42/arp-guard` | `always` | Sign-in | Arp guard |
| `POST` | `/api/v42/arp-guard/approve` | `always` | Administrator | Arp guard approve |

## `lannoc_ask_network` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/ask` | `map` | Sign-in | Ask |

## `lannoc_asset_register` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v40/assets` | `always` | Sign-in | Assets get |
| `GET` | `/api/v40/assets.csv` | `always` | Sign-in | Assets csv |
| `POST` | `/api/v40/assets/save` | `always` | Administrator | Assets save |

## `lannoc_asus_sync` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/asus-live` | `always` | Sign-in | Live |
| `GET` | `/api/asus-status` | `always` | Sign-in | Status |
| `GET` | `/api/asus-stream` | `always` | Sign-in | The live figures as Server-Sent Events, until the viewer leaves or the server stops. |
| `GET` | `/api/new-devices` | `always` | Sign-in | New devices |
| `POST` | `/api/asus-sync` | `always` | Administrator | Sync |
| `POST` | `/api/asus-test` | `always` | Administrator | Test |

## `lannoc_audio_alerts` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/audio/config` | `always` | Sign-in | Audio get |
| `GET` | `/api/v49/audio/events` | `always` | Sign-in | Audio events |
| `POST` | `/api/v49/audio/config` | `always` | Administrator | Audio save |

## `lannoc_backup_audit` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/backup-audit` | `always` | Sign-in | Audit |
| `POST` | `/api/v50/dr-drill` | `always` | Administrator | Drill |

## `lannoc_backup_routes` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/backups` | `always` | Sign-in | List |
| `GET` | `/api/backups/download` | `always` | Sign-in; administrator for all or part of it | Download |
| `GET` | `/api/backups/offsite-config` | `always` | Sign-in; administrator for all or part of it | Offsite config |
| `POST` | `/api/backups` | `always` | Administrator | Create |
| `POST` | `/api/backups/offsite-config` | `always` | Administrator | Offsite config save |
| `POST` | `/api/backups/offsite-sync` | `always` | Administrator | Offsite sync |
| `POST` | `/api/backups/restore` | `always` | Administrator | Restore |

## `lannoc_baseline_routes` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/baseline` | `always` | Administrator | Baseline |

## `lannoc_blame_meter` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/blame-meter` | `stats` | Sign-in | Blame meter |

## `lannoc_branding` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v48/branding` | `always` | Sign-in | Branding get |
| `GET` | `/api/v48/branding/logo` | `always` | Sign-in | Branding logo |
| `POST` | `/api/v48/branding` | `always` | Administrator | Branding save |
| `POST` | `/api/v48/branding/reset` | `always` | Administrator | Branding reset |

## `lannoc_break_glass` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/auth/break-glass` | `always` | No sign-in, or a token of its own | Break glass |

## `lannoc_bundle_routes` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/export-bundle` | `always` | Sign-in; RMM role | Export zip |
| `GET` | `/api/v26/bundle/export` | `always` | Sign-in; RMM role; confirmation | Export |
| `POST` | `/api/import-bundle` | `always` | Administrator; RMM role | Import zip |
| `POST` | `/api/v26/bundle/import` | `always` | Administrator; RMM role; confirmation | Import |

## `lannoc_cable_book` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/cable-book` | `always` | Sign-in | Cable list |
| `GET` | `/api/v45/cable-book/labels` | `always` | Sign-in | Cable labels |
| `POST` | `/api/v45/cable-book` | `always` | Administrator | Cable save |
| `POST` | `/api/v45/cable-book/delete` | `always` | Administrator | Cable delete |

## `lannoc_cable_labels` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/cable-qr-labels` | `map` | Sign-in | Labels |

## `lannoc_cameras` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/cameras` | `always` | Sign-in | Cameras list |
| `GET` | `/api/v46/cameras/snapshot` | `always` | Sign-in | Cameras snapshot |
| `POST` | `/api/v46/cameras` | `always` | Administrator | Cameras save |
| `POST` | `/api/v46/cameras/delete` | `always` | Administrator | Cameras delete |
| `POST` | `/api/v46/cameras/discover` | `always` | Administrator | Cameras discover |

## `lannoc_canary_ports` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/canary` | `audit` | Sign-in | Canary get |
| `POST` | `/api/v46/canary/clear` | `audit` | Administrator | Canary clear |
| `POST` | `/api/v46/canary/config` | `audit` | Administrator | Canary config |

## `lannoc_change_feed` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/changes` | `always` | Sign-in | Changes |

## `lannoc_change_log` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/changes` | `map` | Sign-in | Changes list |
| `POST` | `/api/v46/changes` | `map` | Administrator | Changes save |
| `POST` | `/api/v46/changes/delete` | `map` | Administrator | Changes delete |

## `lannoc_cis_benchmark` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/security/cis-benchmark` | `audit` | Sign-in | Cis get |
| `POST` | `/api/security/cis-benchmark/fix-safe` | `audit` | Administrator; confirmation | Cis fix safe |
| `POST` | `/api/security/cis-benchmark/scan` | `audit` | Administrator; confirmation | Cis scan |

## `lannoc_client_networks` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/workspaces` | `always` | Sign-in | Workspaces get |
| `POST` | `/api/v50/workspaces` | `always` | Administrator | Workspaces post |
| `POST` | `/api/v50/workspaces/switch` | `always` | Sign-in | Workspaces switch |

## `lannoc_cloud_accounts` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v33/cloud` | `always` | Sign-in | Cloud overview |
| `GET` | `/api/v33/cloud/config` | `always` | Sign-in | Cloud config get |
| `POST` | `/api/v33/cloud/config` | `always` | Administrator | Cloud config post |

## `lannoc_cloud_backup` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/cloud-backup/config` | `always` | Sign-in; administrator for all or part of it | Cloud backup get |
| `GET` | `/api/v52/cloud-backup/download.zip` | `always` | Sign-in; administrator for all or part of it | Cloud backup zip |
| `POST` | `/api/v52/cloud-backup/config` | `always` | Administrator | Cloud backup save |
| `POST` | `/api/v52/cloud-backup/run-gdrive` | `always` | Administrator | Cloud backup gdrive |
| `POST` | `/api/v52/cloud-backup/run-truenas` | `always` | Administrator | Cloud backup truenas |

## `lannoc_cmdb` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/cmdb/config` | `always` | Sign-in | Cmdb get |
| `GET` | `/api/v49/cmdb/options` | `always` | Sign-in | Cmdb options |
| `POST` | `/api/v49/cmdb/config` | `always` | Administrator | Cmdb save |
| `POST` | `/api/v49/cmdb/push-apply` | `always` | Administrator; confirmation | Cmdb push apply |
| `POST` | `/api/v49/cmdb/push-preview` | `always` | Administrator | Cmdb push preview |
| `POST` | `/api/v49/cmdb/sync` | `always` | Administrator | Cmdb sync |
| `POST` | `/api/v49/cmdb/test` | `always` | Administrator | Cmdb test |

## `lannoc_compliance_log` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v82/compliance-audit` | `audit` | Sign-in | Compliance audit get |
| `POST` | `/api/v82/compliance-audit/append` | `audit` | Administrator | Compliance audit append |

## `lannoc_compliance_pack` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v44/compliance-pack` | `always` | Sign-in; administrator for all or part of it | Compliance pack |

## `lannoc_comstore` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v82/comstore/install` | `rmm` | Sign-in; confirmation | Comstore install |
| `POST` | `/api/v82/comstore/policies/delete` | `rmm` | Administrator | Comstore policies delete |
| `POST` | `/api/v82/comstore/policies/enforce` | `rmm` | Administrator | Comstore policies enforce |
| `POST` | `/api/v82/comstore/policies/save` | `rmm` | Administrator | Comstore policies save |

## `lannoc_config_backup` (10)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/config-backups` | `always` | Sign-in | Noc list |
| `GET` | `/api/noc/config-schedules` | `always` | Sign-in | Schedules get |
| `GET` | `/api/v39/config-diff` | `always` | Sign-in | Panel diff |
| `GET` | `/api/v57/config-backup` | `always` | Sign-in | Msp list |
| `GET` | `/api/v57/config-backup/diff` | `always` | Sign-in | Msp diff |
| `POST` | `/api/noc/config-backups` | `always` | Administrator | Noc backup or diff |
| `POST` | `/api/noc/config-schedules` | `always` | Administrator | {action: save, schedule} / {action: delete, id} / {action: run[, id]} / {schedules: the whole list} |
| `POST` | `/api/v39/config-snapshot` | `always` | Administrator | Panel snapshot |
| `POST` | `/api/v57/config-backup/accept-baseline` | `always` | Administrator | Msp accept baseline |
| `POST` | `/api/v57/config-backup/save` | `always` | Administrator | Msp save |

## `lannoc_config_drift` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v44/config-drift` | `always` | Sign-in | Get |
| `POST` | `/api/v44/config-drift/approve` | `always` | Administrator | Approve |
| `POST` | `/api/v44/config-drift/check` | `always` | Administrator | Check |

## `lannoc_config_rules` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v82/config-compliance` | `audit` | Sign-in | Config compliance |
| `POST` | `/api/v82/config-compliance/check` | `audit` | Administrator | Config compliance check |
| `POST` | `/api/v82/config-compliance/delete` | `audit` | Administrator | Config compliance delete |
| `POST` | `/api/v82/config-compliance/run-scheduled` | `audit` | Administrator | Config compliance run scheduled |
| `POST` | `/api/v82/config-compliance/save` | `audit` | Administrator | Config compliance save |

## `lannoc_containers` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v24/containers` | `always` | Sign-in | Containers |
| `POST` | `/api/v24/containers/config` | `always` | Administrator | Containers config |

## `lannoc_crypto_audit` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/crypto-audit` | `audit` | Sign-in | Crypto audit |

## `lannoc_custom_dashboards` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/dashboards` | `always` | Sign-in | List |
| `GET` | `/api/v63/dashboards/live` | `always` | Sign-in | Live |
| `POST` | `/api/v63/dashboards/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v63/dashboards/save` | `always` | Administrator | Save |
| `POST` | `/api/v63/dashboards/share` | `always` | Administrator | Share |

## `lannoc_custom_fields` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/psa/custom-fields` | `psa_billing` | Sign-in | Psa custom fields |
| `POST` | `/api/v56/psa/custom-fields/def` | `psa_billing` | Administrator | Psa custom fields def |
| `POST` | `/api/v56/psa/custom-fields/def/delete` | `psa_billing` | Administrator | Psa custom fields def delete |
| `POST` | `/api/v56/psa/custom-fields/set` | `psa_billing` | Administrator | Psa custom fields set |

## `lannoc_custom_probes` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v56/noc/probes/delete` | `rmm` | Administrator | Probes delete |
| `POST` | `/api/v56/noc/probes/save` | `rmm` | Administrator | Probes save |
| `POST` | `/api/v81/noc-pro/probes/poll-now` | `always` | Administrator | Poll custom probes |

## `lannoc_customer_portal` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/portal/*` | `portal` | No sign-in | View |
| `GET` | `/api/v60/portals` | `portal` | Sign-in | List |
| `POST` | `/api/v60/portal/*` | `portal` | No sign-in, or a token of its own | Ticket |
| `POST` | `/api/v60/portals/delete` | `portal` | Administrator | Delete |
| `POST` | `/api/v60/portals/save` | `portal` | Administrator | Save |

## `lannoc_cve_radar` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/cve-radar` | `audit` | Sign-in | Cve radar get |

## `lannoc_dashboard_profiles` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/profiles` | `always` | Sign-in | List |
| `POST` | `/api/v29/profiles` | `always` | Administrator | Save |

## `lannoc_demo_map` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v55/demo/enterprise` | `always` | Administrator | Enterprise demo |

## `lannoc_device_history` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v26/device-history` | `always` | Sign-in | Device history |

## `lannoc_device_poll` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/vendor-configs` | `always` | Sign-in | Vendor configs get |
| `GET` | `/api/noc/vendor-live` | `always` | Sign-in | Vendor live |
| `POST` | `/api/noc/vendor-configs` | `always` | Administrator | Vendor configs post |
| `POST` | `/api/noc/vendor-poll` | `always` | Administrator | Vendor poll |

## `lannoc_device_runbook` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v42/runbooks` | `always` | Sign-in | Runbooks |
| `POST` | `/api/v25/runbook` | `always` | Administrator | Save |
| `POST` | `/api/v42/incidents/add` | `always` | Administrator | Incidents add |
| `POST` | `/api/v42/incidents/resolve` | `always` | Administrator | Incidents resolve |
| `POST` | `/api/v42/runbooks/save` | `always` | Administrator | Runbooks save |

## `lannoc_device_uptime` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/incidents` | `always` | Sign-in | Incidents get |

## `lannoc_dhcp_arp_guard` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/dhcp-arp` | `audit` | Sign-in | State |
| `POST` | `/api/v59/dhcp-arp/config` | `audit` | Administrator | Config |
| `POST` | `/api/v59/dhcp-arp/evaluate` | `audit` | Administrator | Evaluate |

## `lannoc_dhcp_dns_check` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/dhcp-dns` | `always` | Sign-in | Dhcp dns |

## `lannoc_diagnostics` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/diagnostics` | `always` | Administrator | Diagnostics |

## `lannoc_digest` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/alerts/digest` | `always` | Administrator | Digest |

## `lannoc_digest_preview` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v35/digest-preview` | `always` | Sign-in | Digest preview |

## `lannoc_discovery_inbox` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v42/inbox` | `always` | Sign-in | Inbox |
| `POST` | `/api/v42/inbox/ignore` | `always` | Administrator | Inbox ignore |

## `lannoc_disk_health` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/smart` | `always` | Sign-in; RMM role | Smart list |
| `POST` | `/api/v46/smart` | `always` | Administrator | Smart save |
| `POST` | `/api/v46/smart/delete` | `always` | Administrator | Smart delete |

## `lannoc_dns_blockers` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v28/dns-blocker` | `always` | Sign-in | Dns blocker |
| `POST` | `/api/dns-guard` | `always` | Administrator | Statistics of the DNS blocker: the one typed in the form, the saved dnsGuard, or the one of the DNS settings card. |
| `POST` | `/api/v28/dns-blocker/config` | `always` | Administrator | Dns blocker save |

## `lannoc_dns_certificates` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v87/dns/acme/delete` | `dns_zones` | Administrator | Acme delete |
| `POST` | `/api/v87/dns/acme/renew` | `dns_zones` | Administrator; confirmation | Acme renew |
| `POST` | `/api/v87/dns/acme/save` | `dns_zones` | Administrator | Acme save |

## `lannoc_dns_control` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v87/dns/state` | `dns_zones` | Sign-in | State |
| `POST` | `/api/v87/dns/preview` | `dns_zones` | Administrator | Preview |
| `POST` | `/api/v87/dns/provider/delete` | `dns_zones` | Administrator | Provider delete |
| `POST` | `/api/v87/dns/provider/save` | `dns_zones` | Administrator | Provider save |
| `POST` | `/api/v87/dns/push` | `dns_zones` | Administrator; confirmation | Push |
| `POST` | `/api/v87/dns/zone/delete` | `dns_zones` | Administrator | Zone delete |
| `POST` | `/api/v87/dns/zone/import` | `dns_zones` | Administrator | Zone import |
| `POST` | `/api/v87/dns/zone/save` | `dns_zones` | Administrator | Zone save |

## `lannoc_dns_zone_export` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/export-dns` | `always` | Sign-in | Export dns |

## `lannoc_dnsbl_audit` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/dnsbl-audit` | `audit` | Sign-in | Last |
| `POST` | `/api/v59/dnsbl-audit/config` | `audit` | Administrator | Config |
| `POST` | `/api/v59/dnsbl-audit/run` | `audit` | Administrator | Run |

## `lannoc_docker` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/docker-containers` | `always` | Administrator | Device containers |

## `lannoc_docker_actions` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v37/quick-action` | `always` | Administrator, or `devices:power` | Quick action |

## `lannoc_endpoint_blocks` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v82/flow-blocks` | `flows` | Sign-in | Flow blocks get |
| `POST` | `/api/v82/flow-blocks/test` | `flows` | Sign-in | Flow blocks test |

## `lannoc_endpoint_merge` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/rmm/merges` | `always` | Sign-in | List |
| `POST` | `/api/v63/rmm/merge` | `always` | Administrator | Merge |
| `POST` | `/api/v63/rmm/unmerge` | `always` | Administrator | Unmerge |

## `lannoc_endpoint_rules` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v56/noc/rules/delete` | `rmm` | Administrator | Rules delete |
| `POST` | `/api/v56/noc/rules/evaluate` | `rmm` | Administrator | Rules evaluate |
| `POST` | `/api/v56/noc/rules/save` | `rmm` | Administrator | Rules save |

## `lannoc_executive_report` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v40/exec-report` | `always` | Sign-in | Exec report |

## `lannoc_expiry_calendar` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v24/expiry-calendar` | `always` | Sign-in | Expiry calendar |

## `lannoc_external_lookups` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/external-lookups` | `always` | Sign-in | Get |
| `POST` | `/api/external-lookups` | `always` | Administrator | Save |

## `lannoc_failover_simulation` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v44/chaos/simulate` | `always` | Administrator | Simulate |

## `lannoc_firewall_matrix` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/fw-matrix` | `audit` | Sign-in | Fw get |
| `POST` | `/api/v45/fw-matrix` | `audit` | Administrator | Fw save |
| `POST` | `/api/v45/fw-matrix/delete` | `audit` | Administrator | Fw delete |

## `lannoc_firmware_age` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/firmware-eol` | `always` | Sign-in | Firmware eol |

## `lannoc_fleet_scorecard` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v82/overview` | `rmm` | Sign-in | Overview |
| `GET` | `/api/v82/scorecard` | `rmm` | Sign-in | Scorecard |

## `lannoc_flow_approvals` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/approvals` | `always` | Sign-in | Approvals get |
| `POST` | `/api/v50/approvals/decide` | `always` | Administrator | Approvals decide |

## `lannoc_flow_engine` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v41/flows/run` | `flows` | Administrator | Flows run |

## `lannoc_flow_integrations` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/integrations/status` | `flows` | Sign-in | Status |

## `lannoc_flow_scheduler` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/scheduler/status` | `always` | Sign-in | Scheduler status |
| `POST` | `/api/v50/scheduler/config` | `always` | Administrator | Scheduler config post |
| `POST` | `/api/v50/scheduler/evaluate` | `always` | Administrator | Scheduler evaluate |

## `lannoc_flow_webhooks` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v43/flow-webhooks` | `always` | Sign-in; administrator for all or part of it | Flow webhooks get |
| `POST` | `/api/v41/flows/webhook/*` | `always` | No sign-in, or a token of its own | Starts a flow from outside: no sign-in, but the secret of that flow (header, Bearer, ?secret= or in the body). |
| `POST` | `/api/v43/flow-webhooks/delete` | `always` | Administrator | Flow webhooks delete |
| `POST` | `/api/v43/flow-webhooks/rotate` | `always` | Administrator | Flow webhooks rotate |
| `POST` | `/api/v43/flow-webhooks/toggle` | `always` | Administrator | Flow webhooks toggle |

## `lannoc_flows` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/flows` | `flows` | Sign-in; administrator for all or part of it | Flows get |
| `GET` | `/api/v41/flows/history` | `flows` | Sign-in; administrator for all or part of it | Flow history |
| `GET` | `/api/v41/flows/templates` | `flows` | Sign-in | Flow templates |
| `POST` | `/api/v41/flows` | `flows` | Administrator | Flows post |
| `POST` | `/api/v41/flows/delete` | `flows` | Administrator | Flows delete |

## `lannoc_gdrive_backup` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/cloud-backup/oauth-callback` | `always` | No sign-in | Oauth callback |
| `GET` | `/api/cloud-backup/oauth-url` | `always` | Sign-in; administrator for all or part of it | Oauth url |
| `POST` | `/api/cloud-backup` | `always` | Administrator | Upload |
| `POST` | `/api/cloud-backup/test` | `always` | Administrator | Test |

## `lannoc_git_backup` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v36/git-backup/config` | `always` | Sign-in | Git backup config get |
| `POST` | `/api/v36/git-backup/config` | `always` | Administrator | Git backup config post |
| `POST` | `/api/v36/git-backup/diff` | `always` | Administrator | Git backup diff |
| `POST` | `/api/v36/git-backup/push` | `always` | Administrator | Git backup push |
| `POST` | `/api/v36/git-backup/restore` | `always` | Administrator | Git backup restore |
| `POST` | `/api/v36/git-backup/test` | `always` | Administrator | Git backup test |

## `lannoc_git_library` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/automation/git-library` | `flows` | Sign-in | List |
| `POST` | `/api/automation/git-library/delete` | `flows` | Sign-in | Delete |
| `POST` | `/api/automation/git-library/save` | `flows` | Sign-in | Save |
| `POST` | `/api/automation/git-library/sync` | `flows` | Sign-in; confirmation | Sync |

## `lannoc_golden_templates` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/golden-templates` | `always` | Sign-in | List |
| `GET` | `/api/v63/golden-templates/drift` | `always` | Sign-in | Drift |
| `POST` | `/api/v63/golden-templates/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v63/golden-templates/remediate` | `always` | Administrator; RMM role; confirmation | Remediate |
| `POST` | `/api/v63/golden-templates/save` | `always` | Administrator | Save |

## `lannoc_guest_links` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/guest-tokens` | `always` | Sign-in | Tokens list |
| `GET` | `/api/noc/guest/check` | `always` | No sign-in | Guest check |
| `POST` | `/api/noc/guest-tokens` | `always` | Administrator | Tokens post |

## `lannoc_guest_wifi` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v47/guest-wifi` | `always` | Sign-in; administrator for all or part of it | Config |
| `GET` | `/api/v47/guest-wifi/poster` | `always` | Sign-in | Poster html |
| `GET` | `/api/v47/guest-wifi/poster.pdf` | `always` | Sign-in | Poster pdf |
| `POST` | `/api/v47/guest-wifi` | `always` | Administrator | Save |
| `POST` | `/api/v47/guest-wifi/ftp-push` | `always` | Administrator | Ftp push |
| `POST` | `/api/v47/guest-wifi/print` | `always` | Administrator | Print |
| `POST` | `/api/v47/guest-wifi/rotate` | `always` | Administrator | Rotate |

## `lannoc_ha_power` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/ha-power-sensors` | `always` | Sign-in | Ha power sensors |

## `lannoc_ha_snapshot` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/ha/db-health` | `always` | Sign-in | Health |
| `GET` | `/api/v63/ha/sync-config` | `always` | Sign-in | Sync config get |
| `GET` | `/api/v63/ha/sync-snapshot` | `always` | Sign-in; administrator for all or part of it | Export |
| `POST` | `/api/v63/ha/push-now` | `always` | Administrator | Push now |
| `POST` | `/api/v63/ha/push-receive` | `always` | No sign-in, or a token of its own | Push receive |
| `POST` | `/api/v63/ha/sync-config` | `always` | Administrator | Where the copies go. They hold the signing keys of every endpoint, so this is as sensitive as taking one. |
| `POST` | `/api/v63/ha/sync-snapshot` | `always` | Administrator | Apply |

## `lannoc_hardware_warranty` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/warranties` | `rmm` | Sign-in | List |
| `GET` | `/api/v60/warranties/config` | `rmm` | Sign-in | Config |
| `POST` | `/api/v60/warranties/config` | `rmm` | Administrator | Config save |
| `POST` | `/api/v60/warranties/delete` | `rmm` | Administrator | Delete |
| `POST` | `/api/v60/warranties/lookup` | `rmm` | Administrator | Lookup |
| `POST` | `/api/v60/warranties/save` | `rmm` | Administrator | Save |

## `lannoc_health_advisor` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v40/advisor` | `always` | Sign-in | Advisor |

## `lannoc_health_score` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v26/health-score` | `always` | Sign-in | Health score |

## `lannoc_helpdesk` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v48/ticketing/config` | `always` | Sign-in | Ticketing get |
| `GET` | `/api/v48/ticketing/tickets` | `always` | Sign-in | Ticketing tickets |
| `POST` | `/api/v48/ticketing/config` | `always` | Administrator | Ticketing save |
| `POST` | `/api/v48/ticketing/create` | `always` | Administrator | Ticketing create |
| `POST` | `/api/v48/ticketing/resolve` | `always` | Administrator | Ticketing resolve |
| `POST` | `/api/v48/ticketing/test` | `always` | Administrator | Ticketing test |

## `lannoc_history` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/history` | `always` | Sign-in | History |

## `lannoc_home_view` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/home-view` | `always` | Sign-in | Get |
| `POST` | `/api/v61/home-view` | `always` | Administrator | Save |

## `lannoc_honeypot_sensors` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/honeypot/config` | `always` | Sign-in | Config get |
| `GET` | `/api/v63/honeypot/events` | `always` | Sign-in | Events |
| `POST` | `/api/v63/honeypot/alert` | `always` | Administrator | Alert |
| `POST` | `/api/v63/honeypot/config` | `always` | Administrator | Config save |
| `POST` | `/api/v63/honeypot/sensor-report` | `always` | No sign-in, or a token of its own | Authenticated endpoint for enrolled server agents and network probes to report bound/in-use decoy ports and knocks. |

## `lannoc_i18n_overrides` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/i18n-overrides` | `always` | Sign-in | Get |
| `POST` | `/api/v56/i18n-overrides` | `always` | Administrator | Save |

## `lannoc_idle_resources` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/finops/radar` | `always` | Sign-in | Radar |
| `POST` | `/api/v63/finops/rates` | `always` | Administrator | Rates |

## `lannoc_image_store` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/images/*` | `always` | Sign-in | Get |
| `POST` | `/api/images` | `always` | Administrator | Upload |
| `POST` | `/api/images/delete` | `always` | Administrator | Delete |

## `lannoc_import_match` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/fuzzy-match` | `always` | Administrator | Ai fuzzy match |

## `lannoc_incident_log` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v28/incidents` | `always` | Sign-in | Incidents get |
| `POST` | `/api/v28/incidents` | `always` | Administrator | Incidents post |
| `POST` | `/api/v28/incidents/close-resolved` | `always` | Administrator | Incidents close resolved |
| `POST` | `/api/v28/incidents/delete` | `always` | Administrator | Incidents delete |

## `lannoc_integration_test` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/integrations/test` | `always` | Administrator | Tries the typed values; what was left out comes from the saved settings. |

## `lannoc_ipam` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/ipam/netbox.csv` | `always` | Sign-in | Ipam netbox csv |
| `GET` | `/api/v38/ipam/summary` | `always` | Sign-in | Ipam summary |
| `POST` | `/api/v38/ipam/import-csv` | `always` | Administrator, or `map:write` | Ipam import csv |

## `lannoc_iperf3` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v24/perf/iperf3` | `always` | Administrator | Iperf3 |

## `lannoc_ipv6_view` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/ipv6` | `rack_ipam` | Sign-in | Ipv6 get |
| `POST` | `/api/v46/ipv6` | `rack_ipam` | Administrator | Ipv6 save |

## `lannoc_isp_evidence` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/isp-sla` | `stats` | Sign-in | Isp sla get |
| `GET` | `/api/v52/isp-sla/report.csv` | `stats` | Sign-in | Isp sla csv |
| `GET` | `/api/v52/isp-sla/report.html` | `stats` | Sign-in | Isp sla html |
| `POST` | `/api/v52/isp-sla` | `stats` | Administrator | Isp sla save |
| `POST` | `/api/v52/isp-sla/probe` | `stats` | Administrator | Isp sla probe |

## `lannoc_isp_uptime` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v25/isp-sla` | `always` | Sign-in | Isp sla get |
| `POST` | `/api/v25/isp-sla/config` | `always` | Administrator | Isp sla config |

## `lannoc_itglue` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v48/itglue/config` | `always` | Sign-in | Itglue get |
| `GET` | `/api/v48/itglue/links` | `always` | Sign-in | Itglue links |
| `POST` | `/api/v48/itglue/config` | `always` | Administrator | Itglue save |
| `POST` | `/api/v48/itglue/sync` | `always` | Administrator | Itglue sync |
| `POST` | `/api/v48/itglue/test` | `always` | Administrator | Itglue test |

## `lannoc_jsm_assets` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/jsm-assets/config` | `always` | Sign-in; administrator for all or part of it | Config get |
| `POST` | `/api/v50/jsm-assets/config` | `always` | Administrator | Config post |
| `POST` | `/api/v50/jsm-assets/push-apply` | `always` | Administrator; confirmation | Push apply |
| `POST` | `/api/v50/jsm-assets/push-preview` | `always` | Administrator | Push preview |
| `POST` | `/api/v50/jsm-assets/sync` | `always` | Administrator | Compare |
| `POST` | `/api/v50/jsm-assets/test` | `always` | Administrator | Test |

## `lannoc_laps` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v86/laps/state` | `rmm` | Sign-in | Laps state |
| `POST` | `/api/v86/laps/policy` | `rmm` | Administrator | Laps policy |
| `POST` | `/api/v86/laps/reveal` | `rmm` | Administrator; confirmation | Laps reveal |
| `POST` | `/api/v86/laps/rotate` | `rmm` | Administrator; confirmation | Laps rotate |

## `lannoc_latency` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/latency` | `stats` | Sign-in | Get |

## `lannoc_linked_sites` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/federation/sites` | `always` | Sign-in | Fed list |
| `GET` | `/api/v46/federation/sso-trust` | `always` | Sign-in | Fed sso get |
| `GET` | `/api/v46/federation/wallboard` | `always` | Sign-in | Fed wallboard |
| `POST` | `/api/v46/federation/delete` | `always` | Administrator | Fed delete |
| `POST` | `/api/v46/federation/poll` | `always` | Administrator | Fed poll |
| `POST` | `/api/v46/federation/sites` | `always` | Administrator | Fed save |
| `POST` | `/api/v46/federation/sso-jump` | `always` | Sign-in | Fed sso jump |
| `POST` | `/api/v46/federation/sso-trust` | `always` | Sign-in; confirmation | Fed sso save |

## `lannoc_live_presence` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v35/events` | `always` | Sign-in | Events stream |
| `GET` | `/api/v35/presence` | `always` | Sign-in; administrator for all or part of it | Presence |

## `lannoc_lldp` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/lldp/discover` | `always` | Administrator | Discover |

## `lannoc_local_ai` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/ai/config` | `always` | Sign-in | Ai config get |
| `GET` | `/api/v51/ai/options` | `always` | Sign-in | Ai options get |
| `POST` | `/api/v45/ai/config` | `always` | Administrator | Ai config save |
| `POST` | `/api/v45/ai/models` | `always` | Administrator | Ai models |
| `POST` | `/api/v51/ai/options` | `always` | Administrator | Ai options post |

## `lannoc_m365_edr` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/integrations/summary` | `integrations` | Sign-in | Integrations summary |
| `POST` | `/api/v56/integrations/edr/save` | `integrations` | Administrator | Edr save |
| `POST` | `/api/v56/integrations/m365/save` | `integrations` | Administrator | M365 save |

## `lannoc_mac_lookup` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/mac-lookup` | `always` | Sign-in | Lookup |
| `POST` | `/api/mac-cache/clear` | `always` | Administrator | Cache clear |
| `POST` | `/api/mac-enrich` | `always` | Administrator | Enrich |

## `lannoc_maintenance` (9)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/maintenance` | `always` | Sign-in | Maint get |
| `GET` | `/api/v40/maintenance` | `always` | Sign-in | Maintenance get |
| `GET` | `/api/v56/maintenance-windows` | `always` | Sign-in | List |
| `GET` | `/api/v56/maintenance-windows/active` | `always` | Sign-in | Active |
| `POST` | `/api/noc/maintenance` | `always` | Administrator | Maint save |
| `POST` | `/api/v40/maintenance` | `always` | Administrator | Maintenance post |
| `POST` | `/api/v40/maintenance/delete` | `always` | Administrator | Maintenance delete |
| `POST` | `/api/v56/maintenance-windows/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v56/maintenance-windows/save` | `always` | Administrator | Save |

## `lannoc_map_query` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/map-query` | `always` | Administrator | Ai map query |

## `lannoc_map_routes` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/topology` | `always` | Sign-in | Map |
| `GET` | `/api/topology/version` | `always` | Sign-in | Lightweight version check so open pages can follow server-side map updates without Business Mode DB. |
| `POST` | `/api/quick-scan` | `always` | Administrator | Quick scan |
| `POST` | `/api/save-topology` | `always` | Administrator | Save |

## `lannoc_mdm_connectors` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/mdm/devices` | `rmm` | Sign-in | Devices |
| `POST` | `/api/v60/mdm/config` | `rmm` | Administrator | Config save |
| `POST` | `/api/v60/mdm/sync` | `rmm` | Administrator | Sync |

## `lannoc_mesh_overlay` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/mesh/overlay` | `always` | Sign-in | Overlay |
| `POST` | `/api/v63/mesh/peer/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v63/mesh/peer/save` | `always` | Administrator | Save |

## `lannoc_metrics_probes` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/node-metrics` | `always` | Administrator | Node metrics |

## `lannoc_mobile_devices` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/map/mobile-devices` | `always` | Sign-in | Mobile devices get |
| `POST` | `/api/map/mobile-devices` | `always` | Administrator | Mobile devices post |

## `lannoc_mobile_push` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/mobile-push/config` | `always` | Sign-in; administrator for all or part of it | Config |
| `POST` | `/api/v60/mobile-push/config` | `always` | Administrator | Config save |
| `POST` | `/api/v60/mobile-push/test` | `always` | Administrator | Test |

## `lannoc_modules` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/modules` | `always` | Sign-in | Modules get |
| `POST` | `/api/v56/modules/save` | `always` | Administrator | Modules save |

## `lannoc_moved_device` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/settings/device-address` | `always` | Sign-in; administrator for all or part of it | Get |
| `POST` | `/api/settings/device-address` | `always` | Sign-in | Change |

## `lannoc_msp_billing` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/msp-billing/export.csv` | `psa_billing` | Sign-in | Csv |
| `GET` | `/api/v61/msp-billing/rates` | `psa_billing` | Sign-in | Rates |
| `GET` | `/api/v61/msp-billing/summary` | `psa_billing` | Sign-in | Summary |
| `POST` | `/api/v61/msp-billing/rates` | `psa_billing` | Administrator | Rates save |

## `lannoc_msp_contracts` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/msp/expanded` | `always` | Sign-in | Expanded |
| `POST` | `/api/v63/msp/contract` | `always` | Administrator | Contract |

## `lannoc_msp_dashboard` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/msp-dashboard` | `rmm` | Sign-in | Dashboard |

## `lannoc_multi_wan` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v55/multi-wan` | `always` | Sign-in | Multi wan get |
| `POST` | `/api/v55/multi-wan/config` | `always` | Administrator | Multi wan config |
| `POST` | `/api/v55/multi-wan/probe` | `always` | Administrator | Multi wan probe |

## `lannoc_neighbour_links` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v39/lldp/discover` | `always` | Sign-in | Lldp discover |
| `POST` | `/api/v39/lldp/apply` | `always` | Administrator, or `map:write` | Lldp apply |

## `lannoc_net_intel` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v44/net-intel` | `always` | Sign-in | Net intel |

## `lannoc_netbrain` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/netbrain/analyze` | `always` | Sign-in | Netbrain analyze |
| `GET` | `/api/v52/netbrain/config` | `always` | Sign-in | Netbrain config get |
| `POST` | `/api/v52/netbrain/apply` | `always` | Administrator | Netbrain apply |
| `POST` | `/api/v52/netbrain/config` | `always` | Administrator | Netbrain config post |

## `lannoc_netflow` (9)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v25/top-talkers` | `stats` | Sign-in | Top talkers |
| `GET` | `/api/v52/netflow/matrix` | `stats` | Sign-in | Matrix |
| `GET` | `/api/v59/netflow/top-talkers` | `stats` | Sign-in | Top talkers |
| `POST` | `/api/v25/netflow/config` | `stats` | Administrator | Config |
| `POST` | `/api/v52/netflow/ingest` | `stats` | Administrator | Ingest |
| `POST` | `/api/v52/netflow/start` | `stats` | Administrator | Start |
| `POST` | `/api/v52/netflow/stop` | `stats` | Administrator | Stop |
| `POST` | `/api/v59/netflow/control` | `stats` | Administrator | Control |
| `POST` | `/api/v59/netflow/ingest` | `stats` | Administrator | Ingest |

## `lannoc_network_devices` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/network-devices` | `always` | Sign-in | List |
| `POST` | `/api/network-devices/delete` | `always` | Administrator | Delete |
| `POST` | `/api/network-devices/save` | `always` | Administrator | Save |
| `POST` | `/api/network-devices/sync` | `always` | Administrator | Sync |
| `POST` | `/api/network-devices/test` | `always` | Administrator | Test |

## `lannoc_offsite_restore` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/backups/offsite-restore` | `always` | Administrator; confirmation | Restore |

## `lannoc_omni_search` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/omni-search` | `always` | Sign-in | Search |

## `lannoc_onboarding_routes` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/onboarding/status` | `always` | No sign-in; administrator for all or part of it | Status |
| `POST` | `/api/onboarding/complete` | `always` | Administrator | Checks everything first: the wizard counts as done only once the new map is there, or it would not come back. |
| `POST` | `/api/onboarding/reset` | `always` | Administrator; confirmation | Reset |

## `lannoc_packet_capture` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/pcap/list` | `rmm` | Sign-in | List |
| `POST` | `/api/v62/pcap/inspect` | `rmm` | Sign-in | Inspect a .pcap or .pcapng capture (base64 payload) for HTTP, DNS, and TLS handshakes. |
| `POST` | `/api/v62/pcap/start` | `rmm` | Administrator; confirmation | Start |

## `lannoc_packet_storm` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/packet-storm/events` | `audit` | Sign-in | Events |
| `POST` | `/api/v60/packet-storm/approve` | `audit` | Administrator | Approve |
| `POST` | `/api/v60/packet-storm/evaluate` | `audit` | Administrator | Evaluate |

## `lannoc_page_alerts` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v43/push/config` | `always` | Sign-in | Push config get |
| `POST` | `/api/v43/push/config` | `always` | Administrator | Push config post |
| `POST` | `/api/v43/push/test` | `always` | Administrator | Push test |

## `lannoc_patch_approval` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v82/patch-enterprise/auto-install` | `patching` | Administrator; confirmation | Patch auto install |
| `POST` | `/api/v82/patch-enterprise/evaluate-now` | `patching` | Administrator; confirmation | Patch evaluate now |
| `POST` | `/api/v82/patch-policies/delete` | `patching` | Administrator | Patch policies delete |
| `POST` | `/api/v82/patch-policies/evaluate` | `patching` | Sign-in | Patch policies evaluate |
| `POST` | `/api/v82/patch-policies/reorder` | `patching` | Administrator | Patch policies reorder |
| `POST` | `/api/v82/patch-policies/save` | `patching` | Administrator | Patch policies save |

## `lannoc_patch_rings` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/patch-rings` | `patching` | Sign-in | Patch rings list |
| `POST` | `/api/v56/rmm-agent/patch-rings/delete` | `patching` | Administrator | Patch rings delete |
| `POST` | `/api/v56/rmm-agent/patch-rings/evaluate` | `patching` | Administrator | Patch rings evaluate |
| `POST` | `/api/v56/rmm-agent/patch-rings/halt` | `patching` | Administrator | Patch rings halt |
| `POST` | `/api/v56/rmm-agent/patch-rings/promote` | `patching` | Administrator | Patch rings promote |
| `POST` | `/api/v56/rmm-agent/patch-rings/save` | `patching` | Administrator | Patch rings save |

## `lannoc_path_trace` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/trace-path` | `always` | Sign-in | Trace path |
| `POST` | `/api/v42/path-trace` | `always` | Administrator | Path trace |

## `lannoc_ping` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/ping` | `always` | No sign-in | Ping |

## `lannoc_ping_matrix` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/ping-matrix` | `always` | Sign-in | Live |
| `GET` | `/api/v46/ping-matrix` | `stats` | Sign-in | Targets get |
| `POST` | `/api/v24/perf/mesh-ping` | `always` | Administrator | Mesh |
| `POST` | `/api/v46/ping-matrix` | `stats` | Administrator | Targets post |
| `POST` | `/api/v46/ping-matrix/delete` | `stats` | Administrator | Targets delete |
| `POST` | `/api/v46/ping-matrix/run` | `stats` | Administrator | Targets run |

## `lannoc_plugins` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v53/plugins` | `always` | Sign-in; administrator for all or part of it | Plugins list |
| `POST` | `/api/v53/plugins/reload` | `always` | Administrator | Plugins reload |
| `POST` | `/api/v53/plugins/run` | `always` | Administrator | Plugins run |
| `POST` | `/api/v53/plugins/scaffold` | `always` | Administrator | Plugins scaffold |
| `POST` | `/api/v53/plugins/toggle` | `always` | Administrator | Plugins toggle |

## `lannoc_poe_planner` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v46/poe-planner` | `rack_ipam` | Sign-in | Poe get |
| `POST` | `/api/v46/poe-planner` | `rack_ipam` | Administrator | Poe save |

## `lannoc_policies` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/policies` | `rmm` | Sign-in | Policies list |
| `POST` | `/api/v56/policies/assign` | `rmm` | Administrator | Policies assign |
| `POST` | `/api/v56/policies/delete` | `rmm` | Administrator | Policies delete |
| `POST` | `/api/v56/policies/save` | `rmm` | Administrator | Policies save |

## `lannoc_port_baseline` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/port-baseline` | `always` | Sign-in | Port baseline get |
| `POST` | `/api/v29/port-baseline` | `always` | Administrator | Port baseline post |

## `lannoc_port_exposure` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/port-exposure/config` | `audit` | Sign-in | Config get |
| `POST` | `/api/v60/port-exposure/config` | `audit` | Administrator | Config post |
| `POST` | `/api/v60/port-exposure/run` | `audit` | Administrator | Run |

## `lannoc_port_matrix` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v39/port-matrix` | `always` | Sign-in | Port matrix |

## `lannoc_port_scanner` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/deep-ports` | `always` | Sign-in | Status |
| `POST` | `/api/noc/deep-ports` | `always` | Administrator | Post |

## `lannoc_port_vlan_audit` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/vlan-audit` | `audit` | Sign-in | Audit |

## `lannoc_portal_access` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/portal/tokens` | `portal` | Sign-in | Portal tokens |
| `GET` | `/api/v56/portal/view` | `portal` | No sign-in | Portal view |
| `POST` | `/api/v56/portal/tickets/create` | `portal` | No sign-in, or a token of its own | Portal tickets |
| `POST` | `/api/v56/portal/tickets/reply` | `portal` | No sign-in, or a token of its own | Portal tickets |
| `POST` | `/api/v56/portal/tokens/create` | `portal` | Administrator | Portal tokens create |
| `POST` | `/api/v56/portal/tokens/revoke` | `portal` | Administrator | Portal tokens revoke |

## `lannoc_postmortems` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/postmortem/list` | `audit` | Sign-in | Postmortem list |
| `POST` | `/api/v49/postmortem/generate` | `audit` | Administrator | Postmortem generate |

## `lannoc_power_actions` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/power-action` | `always` | Administrator, or `devices:power` | Power action |
| `POST` | `/api/v33/power-cycle` | `always` | Administrator, or `devices:power` | Power cycle |
| `POST` | `/api/wol` | `always` | Administrator, or `devices:power` | Wol |

## `lannoc_power_cost` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/power-cost` | `always` | Sign-in | Power cost get |
| `GET` | `/api/v41/power/cost` | `always` | Sign-in | Power cost get |
| `POST` | `/api/v41/power-cost/rate` | `always` | Administrator | Power cost post |
| `POST` | `/api/v41/power/cost` | `always` | Administrator | Power cost post |

## `lannoc_power_outage` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v40/power-sim` | `always` | Sign-in | Power sim |

## `lannoc_power_schedule` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v61/green-energy/schedules` | `always` | Sign-in | List |
| `POST` | `/api/v61/green-energy/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v61/green-energy/run` | `always` | Administrator; confirmation | Run |
| `POST` | `/api/v61/green-energy/save` | `always` | Administrator; confirmation | Save |

## `lannoc_presence` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/presence` | `iot` | Sign-in | Presence get |
| `POST` | `/api/v49/presence/members` | `iot` | Administrator | Presence members |
| `POST` | `/api/v49/presence/pause` | `iot` | Administrator | Presence pause |

## `lannoc_private_ca` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/ca/crl.der` | `always` | Sign-in | Crl der |
| `GET` | `/api/v62/ca/crl.pem` | `always` | Sign-in | Crl pem |
| `GET` | `/api/v62/ca/status` | `always` | Sign-in | Status |
| `POST` | `/api/v62/ca/export-key` | `always` | Administrator | Export key |
| `POST` | `/api/v62/ca/import-key` | `always` | Administrator | Import key |
| `POST` | `/api/v62/ca/init` | `always` | Administrator | Init |
| `POST` | `/api/v62/ca/issue` | `always` | Administrator | Issue |
| `POST` | `/api/v62/ca/revoke` | `always` | Administrator | Revoke |

## `lannoc_probe_hub` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/probe/list` | `always` | Sign-in | Probe list |
| `GET` | `/api/v52/probe/script` | `always` | No sign-in | Probe script |
| `POST` | `/api/v52/probe/enroll-token` | `always` | Administrator | Probe enroll token |
| `POST` | `/api/v52/probe/import` | `always` | Administrator | Probe import |
| `POST` | `/api/v52/probe/register` | `always` | No sign-in, or a token of its own | A new probe: no sign-in, but a one-time enrollment token; answers with the probe's own token. |
| `POST` | `/api/v52/probe/report` | `always` | No sign-in, or a token of its own | What a probe has found, with the probe's own token. |
| `POST` | `/api/v52/probe/revoke` | `always` | Administrator | Probe revoke |
| `POST` | `/api/v52/probe/update` | `always` | Administrator | Probe update |

## `lannoc_proxmox` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v37/proxmox/config` | `always` | Sign-in; administrator for all or part of it; RMM role | Proxmox config get |
| `POST` | `/api/noc/proxmox` | `always` | Administrator | Post |
| `POST` | `/api/v37/proxmox/config` | `always` | Administrator | Proxmox config post |

## `lannoc_proxy_routes` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/proxy-routes` | `services_view` | Sign-in | Proxy list |
| `POST` | `/api/v45/proxy-routes` | `services_view` | Administrator | Proxy save |
| `POST` | `/api/v45/proxy-routes/delete` | `services_view` | Administrator | Proxy delete |
| `POST` | `/api/v45/proxy-routes/import` | `services_view` | Administrator | Proxy import |
| `POST` | `/api/v45/proxy-routes/probe` | `services_view` | Administrator | Proxy probe |

## `lannoc_prusa` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/prusa/files` | `always` | Sign-in | Prusa files |
| `GET` | `/api/v50/prusa/status` | `always` | Sign-in | Prusa status |
| `GET` | `/api/v50/prusa/storage` | `always` | Sign-in | Prusa storage |
| `POST` | `/api/v50/prusa/job-action` | `always` | Administrator | Prusa job action |
| `POST` | `/api/v50/prusa/start-print` | `always` | Administrator | Prusa start print |
| `POST` | `/api/v50/prusa/upload` | `always` | Administrator | Prusa upload |

## `lannoc_psa_billing` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/psa/summary` | `psa_billing` | Sign-in | Psa summary |
| `POST` | `/api/v56/psa/contracts/save` | `psa_billing` | Administrator | Psa contracts save |
| `POST` | `/api/v56/psa/invoices/generate` | `psa_billing` | Administrator | Psa invoices generate |
| `POST` | `/api/v56/psa/invoices/sent` | `psa_billing` | Sign-in | Psa invoices sent |
| `POST` | `/api/v56/psa/time` | `psa_billing` | Administrator | Psa time |

## `lannoc_public_api` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/docs` | `always` | Sign-in | Docs |
| `GET` | `/api/v1/devices` | `always` | Sign-in | Devices |
| `GET` | `/api/v1/devices/*` | `always` | Sign-in | Device |
| `GET` | `/api/v1/summary` | `always` | Sign-in | Summary |
| `POST` | `/api/v1/devices/*` | `always` | Sign-in | Wake |
| `POST` | `/api/v1/scan` | `always` | Administrator | Scan |
| `POST` | `/api/v1/webhook/event` | `always` | Administrator | Event |

## `lannoc_public_ip` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v33/public-ip` | `always` | Sign-in | Public ip |

## `lannoc_quarantine_list` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/quarantine` | `always` | Sign-in; administrator for all or part of it | Quarantine get |
| `POST` | `/api/v50/quarantine` | `always` | Administrator; confirmation | Quarantine post |
| `POST` | `/api/v50/quarantine/preview` | `always` | Sign-in | Quarantine preview |

## `lannoc_quick_actions` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v43/quick-actions` | `always` | Sign-in | Quick actions |

## `lannoc_quick_jobs` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/noc/pro-summary` | `rmm` | Sign-in | Pro summary |
| `POST` | `/api/v56/noc/quick-jobs/cancel` | `rmm` | Administrator | Quick jobs cancel |
| `POST` | `/api/v56/noc/quick-jobs/create` | `rmm` | Administrator; confirmation | Quick jobs create |

## `lannoc_rack_env_power` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/rack-env` | `rack_ipam` | Sign-in | Rack env get |
| `POST` | `/api/v52/rack-env` | `rack_ipam` | Administrator | Rack env save |
| `POST` | `/api/v52/rack-env/delete` | `rack_ipam` | Administrator | Rack env delete |
| `POST` | `/api/v52/rack-env/poll` | `rack_ipam` | Administrator | Rack env poll |

## `lannoc_rack_power` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/rack/thermal-power` | `always` | Sign-in | Power |

## `lannoc_racks` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v24/racks` | `always` | Sign-in | Racks get |
| `POST` | `/api/v24/racks` | `always` | Administrator | Racks post |

## `lannoc_remote_console` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/scripts` | `always` | Sign-in; administrator for all or part of it | Scripts get |
| `POST` | `/api/v41/console/run` | `always` | Administrator | Console run |
| `POST` | `/api/v41/scripts` | `always` | Administrator | Scripts post |
| `POST` | `/api/v41/scripts/delete` | `always` | Administrator | Scripts delete |

## `lannoc_remote_edge` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v53/remote-edge` | `always` | Sign-in | Remote edge get |
| `POST` | `/api/v53/remote-edge` | `always` | Administrator | Remote edge save |
| `POST` | `/api/v53/remote-edge/delete` | `always` | Administrator | Remote edge delete |

## `lannoc_replacement_forecast` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/tco-forecast` | `always` | Sign-in | Tco forecast |

## `lannoc_replay_clip` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v55/replay-clip` | `always` | Sign-in | Replay clip |

## `lannoc_report_mail_routes` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/reports/download` | `always` | Sign-in | Download |
| `GET` | `/api/reports/oauth-callback` | `always` | No sign-in | Oauth callback |
| `GET` | `/api/reports/oauth-url` | `always` | Sign-in; administrator for all or part of it | Oauth url |
| `GET` | `/api/reports/settings` | `always` | Sign-in; administrator for all or part of it | Settings |
| `POST` | `/api/reports/send` | `always` | Administrator | Send |
| `POST` | `/api/reports/settings` | `always` | Administrator | Settings save |

## `lannoc_risers` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v43/risers` | `always` | Sign-in | Risers get |
| `POST` | `/api/v43/risers` | `always` | Administrator | Risers post |
| `POST` | `/api/v43/risers/delete` | `always` | Administrator | Risers delete |

## `lannoc_rmm_admin_routes` (53)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/audit` | `rmm` | Sign-in; RMM role | A role limited to some customers sees what happened on their endpoints, not the changes to roles and settings. |
| `GET` | `/api/v56/rmm-agent/commands/history` | `rmm` | Sign-in | What was run on an endpoint, with its output: only for a role that may see that endpoint. |
| `GET` | `/api/v56/rmm-agent/compliance.csv` | `rmm` | Sign-in | Compliance csv |
| `GET` | `/api/v56/rmm-agent/customers` | `rmm` | Sign-in | Customers |
| `GET` | `/api/v56/rmm-agent/db-stats` | `rmm` | Sign-in; RMM role | Db stats |
| `GET` | `/api/v56/rmm-agent/fleet/containers` | `rmm` | Sign-in | Fleet containers |
| `GET` | `/api/v56/rmm-agent/groups` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/log-alerts` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/maintenance-windows` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/onboarding` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/rolling-runs` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/schedules` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/scripts` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/signing-key` | `rmm` | Sign-in | Signing key |
| `GET` | `/api/v56/rmm-agent/topology-links` | `rmm` | Sign-in | Topology links |
| `GET` | `/api/v56/rmm-agent/update-policy` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/user-groups` | `rmm` | Sign-in; RMM role | Route |
| `GET` | `/api/v56/rmm-agent/virtual-display-block` | `remote_desktop` | Sign-in | Virtual display block |
| `GET` | `/api/v56/rmm-agent/warranty-digest` | `rmm` | Sign-in | Warranty digest |
| `POST` | `/api/v56/rmm-agent/alerts/clear` | `rmm` | Administrator | Alerts clear |
| `POST` | `/api/v56/rmm-agent/capabilities` | `rmm` | Administrator; confirmation | Capabilities |
| `POST` | `/api/v56/rmm-agent/commands/cancel` | `rmm` | Administrator; RMM role | Commands cancel |
| `POST` | `/api/v56/rmm-agent/commands/clear` | `rmm` | Administrator; RMM role | Commands clear |
| `POST` | `/api/v56/rmm-agent/customers/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/customers/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/disk-config` | `rmm` | Administrator | Disk config |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/list` | `rmm` | Administrator | Enroll tokens list |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/revoke` | `rmm` | Administrator | Enroll tokens revoke |
| `POST` | `/api/v56/rmm-agent/groups/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/groups/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/scan` | `rmm` | Administrator; RMM role | Log alerts scan |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/onboarding/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/onboarding/save` | `rmm` | Administrator | Onboarding save |
| `POST` | `/api/v56/rmm-agent/revoke` | `rmm` | Administrator | Revoke |
| `POST` | `/api/v56/rmm-agent/rolling-runs/abort` | `rmm` | Administrator; RMM role | Rolling runs abort |
| `POST` | `/api/v56/rmm-agent/schedules/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/schedules/run-now` | `rmm` | Administrator | Schedules run now |
| `POST` | `/api/v56/rmm-agent/schedules/save` | `rmm` | Administrator | Schedules save |
| `POST` | `/api/v56/rmm-agent/scripts/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/scripts/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/topology-links/confirm` | `rmm` | Administrator | Topology links confirm |
| `POST` | `/api/v56/rmm-agent/update-check-github` | `rmm` | Administrator | Update check github |
| `POST` | `/api/v56/rmm-agent/update-policy` | `rmm` | Administrator | Update policy save |
| `POST` | `/api/v56/rmm-agent/updates/block` | `patching` | Administrator | Updates block |
| `POST` | `/api/v56/rmm-agent/updates/install` | `patching` | Administrator | Updates install |
| `POST` | `/api/v56/rmm-agent/updates/scan` | `patching` | Administrator | Updates scan |
| `POST` | `/api/v56/rmm-agent/user-groups/delete` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/save` | `rmm` | Administrator | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/signin-map` | `rmm` | Administrator; RMM role | User groups signin map |

## `lannoc_rmm_ai_script` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v63/rmm/ai-script` | `always` | Administrator | Ai script |

## `lannoc_rmm_app_catalog` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/software-catalog` | `rmm` | Sign-in | Catalog |
| `POST` | `/api/v59/software/deploy` | `rmm` | Administrator; confirmation | Deploy |
| `POST` | `/api/v59/software/remove` | `rmm` | Administrator | Remove |
| `POST` | `/api/v59/software/save` | `rmm` | Administrator | Save |

## `lannoc_rmm_checkin_routes` (9)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v56/rmm-agent/command-chunk` | `rmm` | No sign-in, or a token of its own | Command chunk |
| `POST` | `/api/v56/rmm-agent/command-result` | `rmm` | No sign-in, or a token of its own | Command result |
| `POST` | `/api/v56/rmm-agent/containers/callback` | `rmm` | No sign-in, or a token of its own | Containers callback |
| `POST` | `/api/v56/rmm-agent/logs/callback` | `rmm` | No sign-in, or a token of its own | Logs callback |
| `POST` | `/api/v56/rmm-agent/registry/callback` | `rmm` | No sign-in, or a token of its own | Registry callback |
| `POST` | `/api/v56/rmm-agent/script-callback` | `rmm` | No sign-in, or a token of its own | Script callback |
| `POST` | `/api/v56/rmm-agent/support-request` | `rmm` | No sign-in, or a token of its own | Support request |
| `POST` | `/api/v56/rmm-agent/telemetry` | `rmm` | No sign-in, or a token of its own | Telemetry |
| `POST` | `/api/v56/rmm-agent/wake` | `rmm` | No sign-in, or a token of its own | Wake |

## `lannoc_rmm_config_editor` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/config-snapshots` | `rmm` | Sign-in; RMM role | Snapshots |
| `POST` | `/api/v59/config/read` | `rmm` | Administrator; confirmation | Read |
| `POST` | `/api/v59/config/rollback` | `rmm` | Administrator; confirmation | Rollback |
| `POST` | `/api/v59/config/write` | `rmm` | Administrator; confirmation | Write |

## `lannoc_rmm_dispatch_routes` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/events` | `rmm` | Sign-in; RMM role | Events |
| `GET` | `/api/v56/rmm-agent/upcoming` | `rmm` | Sign-in; RMM role | Upcoming |
| `POST` | `/api/v56/rmm-agent/bulk-action` | `rmm` | Administrator; RMM role; confirmation | Bulk action |
| `POST` | `/api/v56/rmm-agent/dispatch` | `rmm` | Administrator; RMM role; confirmation | Dispatch |
| `POST` | `/api/v56/rmm-agent/dispatch-target` | `rmm` | Administrator; RMM role; confirmation | Dispatch target |
| `POST` | `/api/v56/rmm-agent/reboot` | `rmm` | Administrator; RMM role; confirmation | Reboot |

## `lannoc_rmm_enroll_routes` (9)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/companion-install.ps1` | `rmm` | No sign-in | Companion ps1 |
| `GET` | `/api/v56/rmm-agent/companion-install.sh` | `rmm` | No sign-in | Companion sh |
| `GET` | `/api/v56/rmm-agent/install-mac.sh` | `rmm` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install-py.sh` | `rmm` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install.ps1` | `rmm` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/install.sh` | `rmm` | No sign-in | Installer |
| `GET` | `/api/v56/rmm-agent/python-agent.py` | `rmm` | No sign-in | Python agent |
| `POST` | `/api/v56/rmm-agent/enroll-token` | `rmm` | Administrator | Enroll token |
| `POST` | `/api/v56/rmm-agent/register` | `rmm` | No sign-in, or a token of its own | Register |

## `lannoc_rmm_filevault` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/macos/posture` | `rmm` | Sign-in | Posture |
| `POST` | `/api/v59/macos/filevault/escrow` | `rmm` | Administrator | Escrow |
| `POST` | `/api/v59/macos/filevault/reveal` | `rmm` | Administrator; confirmation | Reveal |

## `lannoc_rmm_ops_routes` (34)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/list` | `rmm` | Sign-in; RMM role | List |
| `GET` | `/api/v56/rmm-agent/ops/admin-drift` | `rmm` | Sign-in; RMM role | Admin drift |
| `GET` | `/api/v56/rmm-agent/ops/logs` | `rmm` | Sign-in; RMM role | Log snapshot |
| `GET` | `/api/v56/rmm-agent/ops/processes` | `rmm` | Sign-in; RMM role | Processes |
| `GET` | `/api/v56/rmm-agent/ops/registry` | `rmm` | Sign-in; RMM role | Registry snapshot |
| `GET` | `/api/v56/rmm-agent/ops/security-ops` | `rmm` | Sign-in; RMM role | Security ops |
| `GET` | `/api/v56/rmm-agent/session-log` | `rmm` | Sign-in; RMM role | Session log |
| `GET` | `/api/v56/rmm-agent/session-log/entry` | `rmm` | Sign-in; RMM role | Session log entry |
| `POST` | `/api/v56/rmm-agent/apps/auto-update` | `patching` | Administrator | App auto update |
| `POST` | `/api/v56/rmm-agent/apps/uninstall` | `rmm` | Administrator; confirmation | App uninstall |
| `POST` | `/api/v56/rmm-agent/force-update` | `rmm` | Administrator; RMM role | Force update |
| `POST` | `/api/v56/rmm-agent/location` | `rmm` | Administrator | Location |
| `POST` | `/api/v56/rmm-agent/ops/account-action` | `rmm` | Administrator; confirmation | Account action |
| `POST` | `/api/v56/rmm-agent/ops/action` | `rmm` | Administrator; RMM role | Process action |
| `POST` | `/api/v56/rmm-agent/ops/canary-deploy` | `rmm` | Administrator | Canary deploy |
| `POST` | `/api/v56/rmm-agent/ops/containers` | `rmm` | Administrator | Containers |
| `POST` | `/api/v56/rmm-agent/ops/escrow-key` | `rmm` | Administrator; confirmation | Escrow key |
| `POST` | `/api/v56/rmm-agent/ops/fim-accept` | `rmm` | Administrator; RMM role | Fim accept |
| `POST` | `/api/v56/rmm-agent/ops/fim-paths` | `rmm` | Administrator; RMM role | Fim paths |
| `POST` | `/api/v56/rmm-agent/ops/fim-scan` | `rmm` | Administrator; RMM role | Fim scan |
| `POST` | `/api/v56/rmm-agent/ops/identify` | `rmm` | Administrator; RMM role | Identify |
| `POST` | `/api/v56/rmm-agent/ops/inventory` | `rmm` | Administrator | Inventory |
| `POST` | `/api/v56/rmm-agent/ops/isolate` | `rmm` | Administrator; confirmation | Isolate |
| `POST` | `/api/v56/rmm-agent/ops/logs` | `rmm` | Administrator | Log tail |
| `POST` | `/api/v56/rmm-agent/ops/logs/explain` | `rmm` | Administrator | Log explain |
| `POST` | `/api/v56/rmm-agent/ops/processes` | `rmm` | Administrator; RMM role | Collect processes |
| `POST` | `/api/v56/rmm-agent/ops/registry` | `rmm` | Administrator; confirmation | Registry |
| `POST` | `/api/v56/rmm-agent/ops/report-now` | `rmm` | Administrator | Report now |
| `POST` | `/api/v56/rmm-agent/ops/safe-mode` | `rmm` | Administrator; RMM role; confirmation | Safe mode |
| `POST` | `/api/v56/rmm-agent/ops/services` | `rmm` | Administrator; RMM role | Service op |
| `POST` | `/api/v56/rmm-agent/ops/wol` | `rmm` | Administrator | Wol |
| `POST` | `/api/v56/rmm-agent/services/callback` | `rmm` | No sign-in, or a token of its own | Services callback |
| `POST` | `/api/v56/rmm-agent/services/watchlist` | `rmm` | Administrator; RMM role | Service watchlist |
| `POST` | `/api/v56/rmm-agent/session-log/summarize` | `rmm` | Administrator; RMM role | Session summarize |

## `lannoc_rmm_probe_mode` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/probe-discoveries` | `rmm` | Sign-in | Discoveries |
| `GET` | `/api/v59/probe-guide` | `rmm` | Sign-in | Guide |
| `POST` | `/api/v59/agent-probe/ingest` | `rmm` | Administrator | Ingest |
| `POST` | `/api/v59/agent-probe/toggle` | `rmm` | Administrator | Toggle |

## `lannoc_rmm_remote_files` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v59/files/download` | `rmm` | Administrator; confirmation | Download |
| `POST` | `/api/v59/files/list` | `rmm` | Administrator; confirmation | List |
| `POST` | `/api/v59/files/upload` | `rmm` | Administrator; confirmation | Upload |

## `lannoc_rmm_session_routes` (29)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/fs/status` | `rmm` | Sign-in | Fs status |
| `GET` | `/api/v56/rmm-agent/pty/poll` | `rmm` | Sign-in | Pty poll |
| `GET` | `/api/v56/rmm-agent/pty/ws` | `rmm` | Sign-in | Pty ws |
| `GET` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | No sign-in | Rd agent chat |
| `GET` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | Sign-in | Rd chat |
| `GET` | `/api/v56/rmm-agent/rd/poll` | `remote_desktop` | Sign-in | Rd poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | No sign-in | Rd rtc agent poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | Sign-in | Rd rtc poll |
| `GET` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | Sign-in | Rd webrtc config |
| `GET` | `/api/v56/rmm-agent/rd/ws` | `remote_desktop` | Sign-in | Rd ws |
| `POST` | `/api/v56/rmm-agent/fs/agent-sync` | `rmm` | No sign-in, or a token of its own | Handler |
| `POST` | `/api/v56/rmm-agent/fs/request` | `rmm` | Administrator | Fs request |
| `POST` | `/api/v56/rmm-agent/fs/start` | `rmm` | Administrator; confirmation | Fs start |
| `POST` | `/api/v56/rmm-agent/fs/stop` | `rmm` | Administrator | Fs stop |
| `POST` | `/api/v56/rmm-agent/pty/agent-sync` | `rmm` | No sign-in, or a token of its own | Handler |
| `POST` | `/api/v56/rmm-agent/pty/input` | `rmm` | Administrator | Pty input |
| `POST` | `/api/v56/rmm-agent/pty/install-python` | `rmm` | Administrator; confirmation | Pty install python |
| `POST` | `/api/v56/rmm-agent/pty/start` | `rmm` | Administrator; confirmation | Pty start |
| `POST` | `/api/v56/rmm-agent/pty/stop` | `rmm` | Administrator | Pty stop |
| `POST` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | No sign-in, or a token of its own | Rd agent chat send |
| `POST` | `/api/v56/rmm-agent/rd/agent-sync` | `remote_desktop` | No sign-in, or a token of its own | Handler |
| `POST` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | Administrator | Rd chat send |
| `POST` | `/api/v56/rmm-agent/rd/consent` | `remote_desktop` | Administrator | Rd consent |
| `POST` | `/api/v56/rmm-agent/rd/input` | `remote_desktop` | Administrator | Rd input |
| `POST` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | No sign-in, or a token of its own | Rd rtc agent signal |
| `POST` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | Administrator | Rd rtc signal |
| `POST` | `/api/v56/rmm-agent/rd/start` | `remote_desktop` | Administrator; confirmation | Rd start |
| `POST` | `/api/v56/rmm-agent/rd/stop` | `remote_desktop` | Administrator | Rd stop |
| `POST` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | Administrator | Rd webrtc config save |

## `lannoc_rmm_step_up_routes` (9)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/my-roles` | `always` | Sign-in | My roles |
| `GET` | `/api/v56/rmm-agent/step-up/methods` | `always` | Sign-in | Methods |
| `GET` | `/api/v56/rmm-agent/step-up/push-result` | `always` | Sign-in | Push result |
| `GET` | `/api/v56/rmm-agent/step-up/sso-result` | `always` | Sign-in | Sso result |
| `POST` | `/api/v56/rmm-agent/step-up` | `always` | Administrator | Step up |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-start` | `always` | Administrator | Passkey start |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-verify` | `always` | Administrator | Passkey verify |
| `POST` | `/api/v56/rmm-agent/step-up/push-start` | `always` | Administrator | Push start |
| `POST` | `/api/v56/rmm-agent/step-up/sso-start` | `always` | Administrator | Sso start |

## `lannoc_rmm_usb_guard` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/usb/policy` | `rmm` | Sign-in | Policy |
| `POST` | `/api/v59/agent/role` | `rmm` | Administrator | Role |
| `POST` | `/api/v59/usb/event` | `rmm` | Administrator | Event |
| `POST` | `/api/v59/usb/policy` | `rmm` | Administrator; confirmation | Apply |

## `lannoc_rogue_mac` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/rogue` | `audit` | Sign-in | Get |
| `POST` | `/api/noc/rogue` | `audit` | Administrator | Post |

## `lannoc_routing_tunnels` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v39/routing-tunnels` | `always` | Sign-in | Routing tunnels |

## `lannoc_runbook_wiki` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/wiki` | `rmm` | Sign-in | List |
| `POST` | `/api/v60/wiki/delete` | `rmm` | Administrator | Delete |
| `POST` | `/api/v60/wiki/reveal` | `rmm` | Administrator; confirmation | Reveal |
| `POST` | `/api/v60/wiki/save` | `rmm` | Administrator | Save |

## `lannoc_saved_views` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/saved-views` | `always` | Sign-in | Views get |
| `POST` | `/api/noc/saved-views` | `always` | Administrator | Views save |

## `lannoc_scheduled_reports` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v57/reports/schedules` | `always` | Sign-in; administrator for all or part of it | Report schedules list |
| `POST` | `/api/v57/reports/generate` | `always` | Administrator | Reports generate |
| `POST` | `/api/v57/reports/schedules/delete` | `always` | Administrator | Report schedules delete |
| `POST` | `/api/v57/reports/schedules/run` | `always` | Administrator | Report schedules run |
| `POST` | `/api/v57/reports/schedules/save` | `always` | Administrator | Report schedules save |

## `lannoc_secret_refs` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v43/secrets/config` | `always` | Sign-in; administrator for all or part of it | Secrets config get |
| `POST` | `/api/v43/secrets/config` | `always` | Administrator | Secrets config post |
| `POST` | `/api/v43/secrets/test` | `always` | Administrator | Secrets test |

## `lannoc_self_healing` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v40/self-heal` | `always` | Sign-in | Self heal get |
| `POST` | `/api/v40/self-heal` | `always` | Administrator | Self heal post |
| `POST` | `/api/v40/self-heal/delete` | `always` | Administrator | Self heal delete |
| `POST` | `/api/v40/self-heal/run` | `always` | Administrator | Self heal run |

## `lannoc_self_update` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v25/update-check` | `always` | Sign-in | Whats new |
| `GET` | `/api/v39/update/check` | `always` | Sign-in | Check |
| `GET` | `/api/v39/update/config` | `always` | Sign-in; administrator for all or part of it | Config |
| `POST` | `/api/v39/update/apply` | `always` | Administrator | Apply |
| `POST` | `/api/v39/update/config` | `always` | Administrator | Config save |

## `lannoc_services` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/service-check` | `always` | Administrator | Service check |

## `lannoc_session_replays` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/replays` | `always` | Sign-in | List |
| `GET` | `/api/v63/replays/*` | `always` | Sign-in | Get |
| `POST` | `/api/v63/replays/record` | `always` | Administrator | Record |

## `lannoc_settings_routes` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/settings` | `always` | Sign-in; administrator for all or part of it | Get |
| `POST` | `/api/settings` | `always` | Administrator | Save |

## `lannoc_shutdown_seq` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/shutdown-seqs` | `always` | Sign-in | List |
| `POST` | `/api/v45/shutdown-seqs` | `always` | Administrator | Save |
| `POST` | `/api/v45/shutdown-seqs/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v45/shutdown-seqs/run` | `always` | Administrator | Run |

## `lannoc_site_agents` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/agent/download` | `always` | Sign-in | Agent download |
| `GET` | `/api/v38/agents` | `always` | Sign-in | Agents list |
| `POST` | `/api/v38/agent/report` | `always` | No sign-in, or a token of its own; RMM role | The hosts a remote site agent has found (API key, the Admin PIN session, or a user who may change the map). |

## `lannoc_sites` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v76/sites` | `always` | Sign-in | Sites |

## `lannoc_smart_home_routes` (21)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/dirigera/status` | `iot` | Sign-in | Dirigera status |
| `GET` | `/api/ha/status` | `iot` | Sign-in | Ha status |
| `GET` | `/api/hue/status` | `iot` | Sign-in | Hue status |
| `POST` | `/api/dirigera/clear-nodes` | `iot` | Administrator | Dirigera clear nodes |
| `POST` | `/api/dirigera/pair/complete` | `iot` | Administrator | Dirigera pair complete |
| `POST` | `/api/dirigera/pair/start` | `iot` | Administrator | Dirigera pair start |
| `POST` | `/api/dirigera/sync` | `iot` | Administrator | Dirigera sync |
| `POST` | `/api/dirigera/test` | `iot` | Administrator | Dirigera test |
| `POST` | `/api/ha/clear-nodes` | `iot` | Administrator | Ha clear nodes |
| `POST` | `/api/ha/mdns-discover` | `iot` | Administrator | Ha mdns |
| `POST` | `/api/ha/publish-sensors` | `iot` | Administrator | Ha publish sensors |
| `POST` | `/api/ha/sync` | `iot` | Administrator | Ha sync |
| `POST` | `/api/ha/test` | `iot` | Administrator | Ha test |
| `POST` | `/api/homey/clear-nodes` | `iot` | Administrator | Homey clear nodes |
| `POST` | `/api/homey/sync` | `iot` | Administrator | Homey sync |
| `POST` | `/api/homey/test` | `iot` | Administrator | Homey test |
| `POST` | `/api/hue/clear-nodes` | `iot` | Administrator | Hue clear nodes |
| `POST` | `/api/hue/discover` | `iot` | Administrator | Hue discover |
| `POST` | `/api/hue/pair` | `iot` | Administrator | Hue pair |
| `POST` | `/api/hue/sync` | `iot` | Administrator | Hue sync |
| `POST` | `/api/hue/test` | `iot` | Administrator | Hue test |

## `lannoc_smart_plug_meters` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/smart-plugs/meter-config` | `always` | Sign-in; administrator for all or part of it | Meter config get |
| `GET` | `/api/v62/smart-plugs/meters` | `always` | Sign-in; administrator for all or part of it | Meters list |
| `POST` | `/api/v62/smart-plugs/meter-config` | `always` | Sign-in | Meter config save |
| `POST` | `/api/v62/smart-plugs/meter-read` | `always` | Sign-in | Meter read |

## `lannoc_snmp_bandwidth` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/noc/snmp-bandwidth` | `stats` | Administrator | Post |

## `lannoc_snmp_trap_receiver` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v59/traps` | `audit` | Sign-in | Status |
| `POST` | `/api/v59/traps/control` | `audit` | Administrator | Control |
| `POST` | `/api/v59/traps/test` | `audit` | Administrator | Test |

## `lannoc_split_dns` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/v40/dns-studio` | `always` | Administrator | Dns studio |

## `lannoc_spot_price` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/spot-price` | `iot` | Sign-in | Spot price |
| `GET` | `/api/v49/spot-price/config` | `iot` | Sign-in | Spot config get |
| `POST` | `/api/v49/spot-price/config` | `iot` | Administrator | Spot config save |

## `lannoc_ssdp_discovery` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/discover-services` | `always` | Administrator | Discover |

## `lannoc_ssh_keys` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/ssh-keys` | `always` | Sign-in | Ssh keys get |
| `POST` | `/api/v41/ssh-keys/delete` | `always` | Administrator | Ssh keys delete |
| `POST` | `/api/v41/ssh-keys/generate` | `always` | Administrator | Ssh keys generate |
| `POST` | `/api/v41/ssh-keys/import` | `always` | Administrator | Ssh keys import |

## `lannoc_sso` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v35/oidc/callback` | `always` | No sign-in | Oidc callback |
| `GET` | `/api/v35/oidc/config` | `always` | No sign-in; administrator for all or part of it | Oidc config get |
| `GET` | `/api/v35/oidc/login` | `always` | No sign-in | Oidc login |
| `POST` | `/api/v35/oidc/config` | `always` | Administrator | Oidc config post |

## `lannoc_stale_addresses` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/stale` | `always` | Sign-in | Stale |

## `lannoc_standby_servers` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v57/ha/config` | `always` | Sign-in | Ha config get |
| `POST` | `/api/v57/ha/config` | `always` | Administrator | Ha config save |
| `POST` | `/api/v57/ha/probe` | `always` | Administrator | Ha probe |

## `lannoc_status_history` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/uptime` | `always` | Sign-in | The last 30 days of the devices in ?nodes=id,id (Live Stats). |

## `lannoc_status_page` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v39/status-page/config` | `always` | Sign-in; administrator for all or part of it | Status config get |
| `POST` | `/api/v39/status-page/config` | `always` | Administrator | Status config post |

## `lannoc_status_pages` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v57/status-pages` | `services_view` | Sign-in | Status pages list |
| `GET` | `/api/v57/status-pages/*` | `always` | No sign-in | No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password). |
| `POST` | `/api/v57/status-pages/delete` | `services_view` | Administrator | Status pages delete |
| `POST` | `/api/v57/status-pages/save` | `services_view` | Administrator | Status pages save |

## `lannoc_stepup_policy` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v60/stepup/challenge` | `always` | Sign-in | Challenge |
| `GET` | `/api/v60/stepup/policy` | `always` | Sign-in | Policy |
| `POST` | `/api/v60/stepup/passkeys/delete` | `always` | Administrator | Delete |
| `POST` | `/api/v60/stepup/passkeys/register` | `always` | Administrator | Register |
| `POST` | `/api/v60/stepup/policy` | `always` | Administrator | Policy save |

## `lannoc_subnet_planner` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/calc` | `always` | Sign-in | Calc |
| `POST` | `/api/v40/cidr/plan` | `always` | Sign-in | Cidr plan |

## `lannoc_switch_port_notes` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v52/switch/capabilities` | `always` | Sign-in | Switch capabilities |
| `GET` | `/api/v52/switch/port-actions` | `always` | Sign-in | Switch actions list |
| `POST` | `/api/v52/switch/port-action` | `always` | Administrator; confirmation | Switch action exec |

## `lannoc_syslog_rules` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v50/syslog-rules` | `always` | Sign-in | Get |
| `POST` | `/api/v50/syslog-rules` | `always` | Administrator | Post |

## `lannoc_syslog_traps` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/syslog` | `always` | Sign-in | Syslog get |
| `POST` | `/api/noc/syslog` | `always` | Administrator | Syslog post |

## `lannoc_threat_radar` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/security/threat-radar` | `audit` | Sign-in | State |
| `POST` | `/api/security/threat-radar/refresh` | `audit` | Administrator | Refresh |
| `POST` | `/api/security/threat-radar/scan` | `audit` | Administrator | Scan |

## `lannoc_tickets` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v57/tickets` | `always` | Sign-in | Tickets list |
| `POST` | `/api/v57/tickets/create` | `always` | Administrator | Tickets create |
| `POST` | `/api/v57/tickets/delete` | `always` | Administrator | Tickets delete |
| `POST` | `/api/v57/tickets/psa-config` | `always` | Administrator | Tickets psa config |
| `POST` | `/api/v57/tickets/update` | `always` | Administrator | Tickets update |
| `POST` | `/api/v57/tickets/webhook-inbound` | `always` | No sign-in, or a token of its own | Tickets from a helpdesk system: no sign-in, but the inbound secret of the PSA settings. |

## `lannoc_time_travel` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v42/timetravel` | `audit` | Sign-in | Timetravel |
| `GET` | `/api/v60/timemachine/diff` | `audit` | Sign-in | Diff |
| `GET` | `/api/v60/timemachine/snapshots` | `audit` | Sign-in | Snapshots |
| `POST` | `/api/v60/timemachine/snapshot` | `audit` | Administrator | Snapshot |

## `lannoc_tls` (7)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/tls/status` | `always` | Sign-in; administrator for all or part of it | Status |
| `POST` | `/api/tls/clear` | `always` | Administrator | Clear |
| `POST` | `/api/tls/config` | `always` | Administrator | Config |
| `POST` | `/api/tls/import` | `always` | Administrator | Import |
| `POST` | `/api/tls/letsencrypt/issue` | `always` | Administrator | Letsencrypt issue |
| `POST` | `/api/tls/preflight` | `always` | Administrator | Preflight |
| `POST` | `/api/tls/self-signed` | `always` | Administrator | Self signed |

## `lannoc_tls_radar` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v56/tls-radar` | `ops_radars` | Sign-in | List |
| `POST` | `/api/v56/tls-radar/scan` | `ops_radars` | Administrator | Scan |
| `POST` | `/api/v56/tls-radar/targets/add` | `ops_radars` | Administrator | Add |
| `POST` | `/api/v56/tls-radar/targets/delete` | `ops_radars` | Administrator | Delete |

## `lannoc_totp` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v37/totp/status` | `always` | Sign-in | Totp status |
| `POST` | `/api/v37/totp/disable` | `always` | Sign-in | Totp disable |
| `POST` | `/api/v37/totp/enable` | `always` | Sign-in | Totp enable |
| `POST` | `/api/v37/totp/setup` | `always` | Sign-in | Totp setup |

## `lannoc_truenas_pools` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v29/truenas-pools` | `always` | Sign-in | Truenas pools |

## `lannoc_ui_visibility` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v57/ui-visibility` | `always` | Sign-in | Ui vis get |
| `POST` | `/api/v57/ui-visibility` | `always` | Administrator | Ui vis save |

## `lannoc_ups` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/noc/ups-mappings` | `always` | Sign-in | Mappings get |
| `POST` | `/api/noc/ups-mappings` | `always` | Administrator | Mappings save |
| `POST` | `/api/noc/ups-probe` | `always` | Administrator | Probe |
| `POST` | `/api/ups-status` | `always` | Administrator | Nut status |

## `lannoc_uptime_kuma` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v39/uptime-kuma` | `always` | Sign-in | Uptime kuma |

## `lannoc_vendor_clients` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/noc/vendor-probe` | `always` | Administrator | Vendor probe |

## `lannoc_vlan_audit` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v25/vlan-audit` | `always` | Sign-in | Vlan audit |

## `lannoc_vpn_mesh` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v35/vpn-mesh/config` | `always` | Sign-in | Vpn mesh config get |
| `POST` | `/api/v25/vpn/config` | `always` | Administrator | Vpn overlay save |
| `POST` | `/api/v35/vpn-mesh/config` | `always` | Administrator | Vpn mesh config post |

## `lannoc_vpn_peers` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v25/vpn` | `always` | Sign-in | Overlay |
| `GET` | `/api/v35/vpn-mesh` | `always` | Sign-in | Mesh |
| `GET` | `/api/vpn-inventory` | `always` | Sign-in | The VPN peers of this server matched to map devices, and the site-to-site tunnels drawn on the map. |
| `POST` | `/api/vpn-peers` | `always` | Sign-in | Local peers |

## `lannoc_wake_on_lan` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v41/boot-seq` | `always` | Sign-in | Boot seq get |
| `POST` | `/api/v41/boot-seq` | `always` | Administrator | Boot seq post |
| `POST` | `/api/v41/boot-seq/delete` | `always` | Administrator | Boot seq delete |
| `POST` | `/api/v41/boot-seq/run` | `always` | Administrator | Boot seq run |
| `POST` | `/api/v41/wol/send` | `always` | Administrator | Wol send |

## `lannoc_wake_schedules` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v24/wol-automation` | `always` | Sign-in | Wol get |
| `POST` | `/api/v24/wol-automation` | `always` | Administrator | Wol post |
| `POST` | `/api/v24/wol-automation/wake-group` | `always` | Administrator | Wake group |

## `lannoc_wan_latency` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/wan-latency` | `always` | Sign-in | Status |

## `lannoc_wan_speedtest` (11)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v42/speedtest` | `always` | Sign-in | Get |
| `GET` | `/api/v56/wan-speedtest` | `always` | Sign-in | Wan status |
| `GET` | `/api/v62/bufferbloat/history` | `always` | Sign-in | Bufferbloat history |
| `POST` | `/api/isp-speedtest` | `always` | Administrator | Isp speedtest |
| `POST` | `/api/speedtest-tracker/sync` | `always` | Administrator | Tracker sync |
| `POST` | `/api/speedtest-tracker/test` | `always` | Administrator | Tracker test |
| `POST` | `/api/v42/speedtest/run` | `always` | Administrator | Run |
| `POST` | `/api/v56/wan-speedtest/clear` | `always` | Administrator | Wan clear |
| `POST` | `/api/v56/wan-speedtest/config` | `always` | Administrator | Wan config |
| `POST` | `/api/v56/wan-speedtest/run` | `always` | Administrator | Wan run |
| `POST` | `/api/v62/bufferbloat/record` | `always` | Administrator | Bufferbloat record |

## `lannoc_wan_trace` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/wan-trace/last` | `always` | Sign-in | Last |
| `POST` | `/api/v62/wan-trace/run` | `always` | Administrator | Run |

## `lannoc_warroom` (8)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v53/warroom` | `audit` | Sign-in | Warroom get |
| `GET` | `/api/v53/warroom/plug-links` | `always` | Sign-in | Warroom plug links get |
| `POST` | `/api/v53/warroom/incident` | `audit` | Administrator | Warroom incident |
| `POST` | `/api/v53/warroom/lock` | `audit` | Administrator | Warroom lock |
| `POST` | `/api/v53/warroom/note` | `audit` | Administrator | Warroom note |
| `POST` | `/api/v53/warroom/note/delete` | `audit` | Administrator | Warroom note delete |
| `POST` | `/api/v53/warroom/plug-links` | `always` | Administrator | Warroom plug links post |
| `POST` | `/api/v53/warroom/unlock` | `audit` | Administrator | Warroom unlock |

## `lannoc_warroom_report` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v63/warroom/postmortem` | `always` | Sign-in | Postmortem |

## `lannoc_watchdogs` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v45/watchdogs` | `services_view` | Sign-in | Watchdogs list |
| `POST` | `/api/v45/watchdogs` | `services_view` | Administrator | Watchdogs save |
| `POST` | `/api/v45/watchdogs/delete` | `services_view` | Administrator | Watchdogs delete |
| `POST` | `/api/v45/watchdogs/run` | `services_view` | Administrator | Watchdogs run |

## `lannoc_webpush` (6)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v62/webpush/subscriptions` | `always` | Sign-in; administrator for all or part of it | List |
| `GET` | `/api/v62/webpush/vapid-key` | `always` | Sign-in | Vapid key |
| `POST` | `/api/v62/webpush/action` | `always` | No sign-in, or a token of its own | Yes or no from the button of a phone notification. It carries no sign-in: the token in the notification stands for one. |
| `POST` | `/api/v62/webpush/subscribe` | `always` | Sign-in; confirmation | Subscribe |
| `POST` | `/api/v62/webpush/test` | `always` | Sign-in | Test |
| `POST` | `/api/v62/webpush/unsubscribe` | `always` | Sign-in | Unsubscribe |

## `lannoc_wifi_radar` (1)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v49/wifi-radar` | `map` | Sign-in | Wifi radar |

## `nebula_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/nebula/sync` | `always` | Administrator | Sync |
| `POST` | `/api/nebula/test` | `always` | Administrator | Test |

## `nokia_client` (5)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v24/nokia` | `always` | Sign-in | Config |
| `GET` | `/api/v24/nokia/services` | `always` | Sign-in | Services |
| `POST` | `/api/v24/nokia/save` | `always` | Administrator | Save |
| `POST` | `/api/v24/nokia/sync` | `always` | Administrator | Sync |
| `POST` | `/api/v24/nokia/test` | `always` | Administrator | Test |

## `rmm_client` (3)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v30/rmm` | `always` | Sign-in; administrator for all or part of it | Rmm |
| `GET` | `/api/v30/rmm/config` | `always` | Sign-in; administrator for all or part of it; RMM role | Rmm config get |
| `POST` | `/api/v30/rmm/config` | `always` | Administrator | Rmm config |

## `router_fw_client` (4)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/v38/fw/config` | `always` | Sign-in | Fw config get |
| `GET` | `/api/v38/fw/status` | `always` | Sign-in | Fw status |
| `POST` | `/api/v38/fw/config` | `always` | Administrator | Fw config post |
| `POST` | `/api/v38/fw/test` | `always` | Administrator | Fw test |

## `routeros_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/routeros/sync` | `always` | Administrator | Sync |
| `POST` | `/api/routeros/test` | `always` | Administrator | Test |

## `sagemcom_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/sagemcom/sync` | `always` | Administrator | Sync |
| `POST` | `/api/sagemcom/test` | `always` | Administrator | Test |

## `serve_map` (10)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/*` | `always` | Sign-in | Read  |
| `GET` | `/api/v52/msp/probe*` | `always` | Sign-in | Read msp probe* |
| `GET` | `/api/v52/probe*` | `always` | Sign-in | Read probe* |
| `GET` | `/api/v56/rmm-agent/*` | `always` | Sign-in | Read rmm agent |
| `POST` | `/api/*` | `always` | Sign-in | Update / trigger  |
| `POST` | `/api/v30/ansible*` | `always` | Sign-in | Update / trigger ansible* |
| `POST` | `/api/v34/business/groups*` | `always` | Administrator | Update / trigger business groups* |
| `POST` | `/api/v34/business/sessions*` | `always` | Sign-in | Update / trigger business sessions* |
| `POST` | `/api/v34/business/users*` | `always` | Administrator | Update / trigger business users* |
| `POST` | `/api/v56/rmm-agent/*` | `always` | Sign-in | Update / trigger rmm agent |

## `snmp_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/snmp/sync` | `always` | Administrator | Sync |
| `POST` | `/api/snmp/test` | `always` | Administrator | Test |

## `ssh_host_keys` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `GET` | `/api/ssh/known-devices` | `always` | Sign-in | Known |
| `POST` | `/api/ssh/known-devices/forget` | `always` | Administrator | Forget |

## `swos_client` (2)

| Method | Path | Switch | Who | What it does |
|---|---|---|---|---|
| `POST` | `/api/swos/sync` | `always` | Administrator | Sync |
| `POST` | `/api/swos/test` | `always` | Administrator | Test |
