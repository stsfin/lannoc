# HTTP API reference

Generated list of every `/api/...` route served by Z9 Control Center, grouped by the Python module that owns it.

- **Total `/api/...` routes**: 1002
- **Authentication**: when an Admin PIN or Business Mode is enabled, send `X-LanMap-Token` (session token), `X-Admin-Pin` (Admin PIN), or `Authorization: Bearer <token>`. Risky actions also require a fresh Step-Up token (`X-LanMap-StepUp-Token`).
- **Regenerate**: run `py -3 scripts/generate_api_reference.py` after adding or changing routes.

## `aruba_central_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/aruba-central/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/aruba-central/test` | `always` | Admin PIN / RBAC | Test |

## `aruba_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/aruba/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/aruba/test` | `always` | Admin PIN / RBAC | Test |

## `azure_client` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v31/azure` | `always` | Sign-in (if login gate on) | Azure overview |
| `GET` | `/api/v31/azure/config` | `always` | Sign-in (if login gate on) | Azure config get |
| `POST` | `/api/v31/azure/config` | `always` | Admin PIN / RBAC | Azure config post |
| `POST` | `/api/v31/azure/test` | `always` | Admin PIN / RBAC | Azure test |

## `business_mode` (16)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v34/business/config` | `always` | Sign-in (if login gate on) | Config get |
| `GET` | `/api/v34/business/me` | `always` | Sign-in (if login gate on) | Me |
| `GET` | `/api/v34/business/prefs` | `always` | Sign-in (if login gate on) | Prefs get |
| `GET` | `/api/v34/business/sessions` | `always` | Sign-in (if login gate on) | Sessions get |
| `GET` | `/api/v34/business/users` | `always` | Sign-in (if login gate on) | Users get |
| `POST` | `/api/v34/business/config` | `always` | Admin PIN / RBAC | Config post |
| `POST` | `/api/v34/business/groups` | `always` | Admin PIN / RBAC | Groups post |
| `POST` | `/api/v34/business/groups/delete` | `always` | Admin PIN / RBAC | Groups delete |
| `POST` | `/api/v34/business/login` | `always` | Own token / webhook | Login |
| `POST` | `/api/v34/business/logout` | `always` | Own token / webhook | Logout |
| `POST` | `/api/v34/business/migrate` | `always` | Admin PIN / RBAC | Migrate |
| `POST` | `/api/v34/business/prefs` | `always` | Sign-in / role permission | Prefs post |
| `POST` | `/api/v34/business/sessions/revoke` | `always` | Admin PIN / RBAC | Sessions revoke |
| `POST` | `/api/v34/business/test` | `always` | Admin PIN / RBAC | Test |
| `POST` | `/api/v34/business/users` | `always` | Admin PIN / RBAC | Users post |
| `POST` | `/api/v34/business/users/delete` | `always` | Admin PIN / RBAC | Users delete |

## `cert_domain_tracker` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/domains-certs` | `always` | Sign-in (if login gate on) | List |
| `POST` | `/api/domains-certs` | `always` | Admin PIN / RBAC | {"add": entry} or {"remove": entry} change one entry of the list; {"items": [...]} replaces all of it. |
| `POST` | `/api/domains-certs/check` | `always` | Admin PIN / RBAC | Check |

## `checkmk_client` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/checkmk/status` | `always` | Sign-in (if login gate on) | Checkmk status |
| `POST` | `/api/v59/checkmk/acknowledge` | `always` | Admin PIN / RBAC | Checkmk acknowledge |
| `POST` | `/api/v59/checkmk/config` | `always` | Admin PIN / RBAC | Checkmk config |
| `POST` | `/api/v59/checkmk/downtime` | `always` | Admin PIN / RBAC | Checkmk downtime |
| `POST` | `/api/v59/checkmk/test` | `always` | Admin PIN / RBAC | Checkmk test |

## `fiber_ont_client` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v32/fiber` | `always` | Sign-in (if login gate on) | Fiber overview |
| `GET` | `/api/v32/fiber/config` | `always` | Sign-in (if login gate on) | Fiber config get |
| `POST` | `/api/v32/fiber/config` | `always` | Admin PIN / RBAC | Fiber config post |
| `POST` | `/api/v32/fiber/test` | `always` | Admin PIN / RBAC | Fiber test |

## `gcp_client` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v37/gcp/config` | `always` | Sign-in (if login gate on) | Gcp config get |
| `GET` | `/api/v37/gcp/overview` | `always` | Sign-in (if login gate on) | Gcp overview |
| `POST` | `/api/v37/gcp/config` | `always` | Admin PIN / RBAC | Gcp config post |
| `POST` | `/api/v37/gcp/test` | `always` | Admin PIN / RBAC | Gcp test |

## `ilo_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/ilo/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/ilo/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_admin_pin_routes` (8)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/auth/status` | `always` | Public / own token | Status |
| `GET` | `/api/v37/security/require-login` | `always` | Public / own token | Require login get |
| `POST` | `/api/auth/api-key` | `always` | Own token / webhook | Api key |
| `POST` | `/api/auth/lock` | `always` | Own token / webhook | Lock |
| `POST` | `/api/auth/set-pin` | `always` | Own token / webhook | Set pin |
| `POST` | `/api/auth/setup` | `always` | Own token / webhook | Setup |
| `POST` | `/api/auth/unlock` | `always` | Own token / webhook | Unlock |
| `POST` | `/api/v37/security/require-login` | `always` | Admin PIN / RBAC | Require login post |

## `lannoc_ai_chat` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v45/ai/chat` | `always` | Admin PIN / RBAC | Ai chat |

## `lannoc_ai_flow_builder` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/build-flow` | `always` | Admin PIN / RBAC | Ai build flow |

## `lannoc_ai_reports` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/exec-summary` | `always` | Admin PIN / RBAC | Ai exec summary |
| `POST` | `/api/v51/ai/explain` | `always` | Admin PIN / RBAC | Ai explain |
| `POST` | `/api/v51/ai/incident-report` | `always` | Admin PIN / RBAC | Ai incident report |

## `lannoc_airgap_bundle` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/airgap/export-audit` | `always` | Sign-in (if login gate on) | Export |
| `GET` | `/api/v61/airgap/site` | `always` | Sign-in (if login gate on) | Site |
| `GET` | `/api/v61/airgap/sites` | `always` | Sign-in (if login gate on) | Sites |
| `POST` | `/api/v61/airgap/delete` | `always` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v61/airgap/import-audit` | `always` | Admin PIN / RBAC | Import |

## `lannoc_alert_correlation` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/alert-correlation/config` | `always` | Sign-in (if login gate on) | Config get |
| `GET` | `/api/v63/alert-correlation/evaluate` | `always` | Sign-in (if login gate on) | Evaluate |
| `POST` | `/api/v63/alert-correlation/ack` | `always` | Admin PIN / RBAC | Ack |
| `POST` | `/api/v63/alert-correlation/config` | `always` | Admin PIN / RBAC | Config save |
| `POST` | `/api/v63/alert-correlation/evaluate` | `always` | Admin PIN / RBAC | Evaluate given |

## `lannoc_alert_routes` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/alerts/history` | `always` | Sign-in (if login gate on) | History |
| `POST` | `/api/alerts/ack` | `always` | Admin PIN / RBAC | Ack |
| `POST` | `/api/alerts/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_alert_routing` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/alerts/routing` | `always` | Sign-in (if login gate on) | Alert routing get |
| `POST` | `/api/v38/alerts/routing` | `always` | Admin PIN / RBAC | Alert routing post |
| `POST` | `/api/v38/alerts/test-channel` | `always` | Admin PIN / RBAC | Alert test channel |

## `lannoc_alert_tickets` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v56/psa/alerts/autoclose` | `psa_billing` | Admin PIN / RBAC | Psa alerts autoclose |
| `POST` | `/api/v56/psa/alerts/dedup` | `psa_billing` | Admin PIN / RBAC | Psa alerts dedup |

## `lannoc_annotations` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/annotations` | `always` | Sign-in (if login gate on) | Annotations get |
| `POST` | `/api/v29/annotations` | `always` | Admin PIN / `map:write` | Annotations post |

## `lannoc_ansible` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/ansible/inventory` | `always` | Sign-in (if login gate on) | Inventory |
| `GET` | `/api/v30/ansible/jobs` | `always` | Sign-in (if login gate on) | Jobs |
| `GET` | `/api/v30/ansible/playbooks` | `always` | Sign-in (if login gate on) | Playbooks get |
| `POST` | `/api/v30/ansible/adhoc` | `always` | Admin PIN / RBAC | Adhoc |
| `POST` | `/api/v30/ansible/node-vars` | `always` | Admin PIN / RBAC | Node vars |
| `POST` | `/api/v30/ansible/playbooks` | `always` | Admin PIN / RBAC | Playbooks post |
| `POST` | `/api/v30/ansible/run` | `always` | Admin PIN / RBAC | Run |

## `lannoc_ansible_bridge` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v30/ansible/bridge` | `always` | Sign-in (if login gate on) | Bridge get |
| `POST` | `/api/v30/ansible/bridge/config` | `always` | Admin PIN / RBAC | Bridge config |
| `POST` | `/api/v30/ansible/bridge/trigger` | `always` | Admin PIN / RBAC | Bridge trigger |

## `lannoc_app_patching` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/app-patching/policy` | `rmm` | Sign-in (if login gate on) | Policy |
| `POST` | `/api/v62/app-patching/policy` | `rmm` | Admin PIN / RBAC | Policy save |
| `POST` | `/api/v62/app-patching/run` | `rmm` | Admin PIN / RBAC | Run |

## `lannoc_app_vulnerabilities` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v86/cve/report` | `audit` | Sign-in (if login gate on) | Cve report |
| `POST` | `/api/v86/cve/patch` | `audit` | Admin PIN / RBAC | Cve patch |
| `POST` | `/api/v86/cve/scan` | `audit` | Admin PIN / RBAC | Cve scan |

## `lannoc_arp_guard` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v42/arp-guard` | `always` | Sign-in (if login gate on) | Arp guard |
| `POST` | `/api/v42/arp-guard/approve` | `always` | Admin PIN / RBAC | Arp guard approve |

## `lannoc_ask_network` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/ask` | `map` | Sign-in (if login gate on) | Ask |

## `lannoc_asset_register` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v40/assets` | `always` | Sign-in (if login gate on) | Assets get |
| `GET` | `/api/v40/assets.csv` | `always` | Sign-in (if login gate on) | Assets csv |
| `POST` | `/api/v40/assets/save` | `always` | Admin PIN / RBAC | Assets save |

## `lannoc_asus_sync` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/asus-live` | `always` | Sign-in (if login gate on) | Live |
| `GET` | `/api/asus-status` | `always` | Sign-in (if login gate on) | Status |
| `GET` | `/api/asus-stream` | `always` | Sign-in (if login gate on) | The live figures as Server-Sent Events, until the viewer leaves or the server stops. |
| `GET` | `/api/new-devices` | `always` | Sign-in (if login gate on) | New devices |
| `POST` | `/api/asus-sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/asus-test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_audio_alerts` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/audio/config` | `always` | Sign-in (if login gate on) | Audio get |
| `GET` | `/api/v49/audio/events` | `always` | Sign-in (if login gate on) | Audio events |
| `POST` | `/api/v49/audio/config` | `always` | Admin PIN / RBAC | Audio save |

## `lannoc_backup_audit` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/backup-audit` | `always` | Sign-in (if login gate on) | Audit |
| `POST` | `/api/v50/dr-drill` | `always` | Admin PIN / RBAC | Drill |

## `lannoc_backup_routes` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/backups` | `always` | Sign-in (if login gate on) | List |
| `GET` | `/api/backups/download` | `always` | Sign-in (if login gate on) | Download |
| `GET` | `/api/backups/offsite-config` | `always` | Sign-in (if login gate on) | Offsite config |
| `POST` | `/api/backups` | `always` | Admin PIN / RBAC | Create |
| `POST` | `/api/backups/offsite-config` | `always` | Admin PIN / RBAC | Offsite config save |
| `POST` | `/api/backups/offsite-sync` | `always` | Admin PIN / RBAC | Offsite sync |
| `POST` | `/api/backups/restore` | `always` | Admin PIN / RBAC | Restore |

## `lannoc_baseline_routes` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/baseline` | `always` | Admin PIN / RBAC | Baseline |

## `lannoc_blame_meter` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/blame-meter` | `stats` | Sign-in (if login gate on) | Blame meter |

## `lannoc_branding` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v48/branding` | `always` | Sign-in (if login gate on) | Branding get |
| `GET` | `/api/v48/branding/logo` | `always` | Sign-in (if login gate on) | Branding logo |
| `POST` | `/api/v48/branding` | `always` | Admin PIN / RBAC | Branding save |
| `POST` | `/api/v48/branding/reset` | `always` | Admin PIN / RBAC | Branding reset |

## `lannoc_break_glass` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/auth/break-glass` | `always` | Own token / webhook | Break glass |

## `lannoc_bundle_routes` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/export-bundle` | `always` | Sign-in (if login gate on) | Export zip |
| `GET` | `/api/v26/bundle/export` | `always` | Sign-in (if login gate on) | Export |
| `POST` | `/api/import-bundle` | `always` | Admin PIN / RBAC | Import zip |
| `POST` | `/api/v26/bundle/import` | `always` | Admin PIN / RBAC | Import |

## `lannoc_cable_book` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/cable-book` | `rack_ipam` | Sign-in (if login gate on) | Cable list |
| `GET` | `/api/v45/cable-book/labels` | `rack_ipam` | Sign-in (if login gate on) | Cable labels |
| `POST` | `/api/v45/cable-book` | `rack_ipam` | Admin PIN / RBAC | Cable save |
| `POST` | `/api/v45/cable-book/delete` | `rack_ipam` | Admin PIN / RBAC | Cable delete |

## `lannoc_cable_labels` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/cable-qr-labels` | `map` | Sign-in (if login gate on) | Labels |

## `lannoc_cameras` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/cameras` | `always` | Sign-in (if login gate on) | Cameras list |
| `GET` | `/api/v46/cameras/snapshot` | `always` | Sign-in (if login gate on) | Cameras snapshot |
| `POST` | `/api/v46/cameras` | `always` | Admin PIN / RBAC | Cameras save |
| `POST` | `/api/v46/cameras/delete` | `always` | Admin PIN / RBAC | Cameras delete |
| `POST` | `/api/v46/cameras/discover` | `always` | Admin PIN / RBAC | Cameras discover |

## `lannoc_canary_ports` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/canary` | `audit` | Sign-in (if login gate on) | Canary get |
| `POST` | `/api/v46/canary/clear` | `audit` | Admin PIN / RBAC | Canary clear |
| `POST` | `/api/v46/canary/config` | `audit` | Admin PIN / RBAC | Canary config |

## `lannoc_change_feed` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/changes` | `always` | Sign-in (if login gate on) | Changes |

## `lannoc_change_log` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/changes` | `map` | Sign-in (if login gate on) | Changes list |
| `POST` | `/api/v46/changes` | `map` | Admin PIN / RBAC | Changes save |
| `POST` | `/api/v46/changes/delete` | `map` | Admin PIN / RBAC | Changes delete |

## `lannoc_cis_benchmark` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/security/cis-benchmark` | `audit` | Sign-in (if login gate on) | Cis get |
| `POST` | `/api/security/cis-benchmark/fix-safe` | `audit` | Admin PIN / RBAC | Cis fix safe |
| `POST` | `/api/security/cis-benchmark/scan` | `audit` | Admin PIN / RBAC | Cis scan |

## `lannoc_client_networks` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/workspaces` | `always` | Sign-in (if login gate on) | Workspaces get |
| `POST` | `/api/v50/workspaces` | `always` | Admin PIN / RBAC | Workspaces post |

## `lannoc_cloud_accounts` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v33/cloud` | `always` | Sign-in (if login gate on) | Cloud overview |
| `GET` | `/api/v33/cloud/config` | `always` | Sign-in (if login gate on) | Cloud config get |
| `POST` | `/api/v33/cloud/config` | `always` | Admin PIN / RBAC | Cloud config post |

## `lannoc_cloud_backup` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/cloud-backup/config` | `always` | Sign-in (if login gate on) | Cloud backup get |
| `GET` | `/api/v52/cloud-backup/download.zip` | `always` | Sign-in (if login gate on) | Cloud backup zip |
| `POST` | `/api/v52/cloud-backup/config` | `always` | Admin PIN / RBAC | Cloud backup save |
| `POST` | `/api/v52/cloud-backup/run-gdrive` | `always` | Admin PIN / RBAC | Cloud backup gdrive |
| `POST` | `/api/v52/cloud-backup/run-truenas` | `always` | Admin PIN / RBAC | Cloud backup truenas |

## `lannoc_cmdb` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/cmdb/config` | `integrations` | Sign-in (if login gate on) | Cmdb get |
| `POST` | `/api/v49/cmdb/config` | `integrations` | Admin PIN / RBAC | Cmdb save |
| `POST` | `/api/v49/cmdb/push-apply` | `integrations` | Admin PIN / RBAC | Cmdb push apply |
| `POST` | `/api/v49/cmdb/push-preview` | `integrations` | Admin PIN / RBAC | Cmdb push preview |
| `POST` | `/api/v49/cmdb/sync` | `integrations` | Admin PIN / RBAC | Cmdb sync |
| `POST` | `/api/v49/cmdb/test` | `integrations` | Admin PIN / RBAC | Cmdb test |

## `lannoc_compliance_log` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v82/compliance-audit` | `audit` | Sign-in (if login gate on) | Compliance audit get |
| `POST` | `/api/v82/compliance-audit/append` | `audit` | Admin PIN / RBAC | Compliance audit append |

## `lannoc_compliance_pack` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v44/compliance-pack` | `always` | Sign-in (if login gate on) | Compliance pack |

## `lannoc_comstore` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v82/comstore/install` | `rmm` | Sign-in / role permission | Comstore install |
| `POST` | `/api/v82/comstore/policies/delete` | `rmm` | Admin PIN / RBAC | Comstore policies delete |
| `POST` | `/api/v82/comstore/policies/enforce` | `rmm` | Admin PIN / RBAC | Comstore policies enforce |
| `POST` | `/api/v82/comstore/policies/save` | `rmm` | Admin PIN / RBAC | Comstore policies save |

## `lannoc_config_backup` (10)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/config-backups` | `always` | Sign-in (if login gate on) | Noc list |
| `GET` | `/api/noc/config-schedules` | `always` | Sign-in (if login gate on) | Schedules get |
| `GET` | `/api/v39/config-diff` | `always` | Sign-in (if login gate on) | Panel diff |
| `GET` | `/api/v57/config-backup` | `always` | Sign-in (if login gate on) | Msp list |
| `GET` | `/api/v57/config-backup/diff` | `always` | Sign-in (if login gate on) | Msp diff |
| `POST` | `/api/noc/config-backups` | `always` | Admin PIN / RBAC | Noc backup or diff |
| `POST` | `/api/noc/config-schedules` | `always` | Admin PIN / RBAC | {action: save, schedule} / {action: delete, id} / {action: run[, id]} / {schedules: the whole list} |
| `POST` | `/api/v39/config-snapshot` | `always` | Admin PIN / RBAC | Panel snapshot |
| `POST` | `/api/v57/config-backup/accept-baseline` | `always` | Admin PIN / RBAC | Msp accept baseline |
| `POST` | `/api/v57/config-backup/save` | `always` | Admin PIN / RBAC | Msp save |

## `lannoc_config_drift` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v44/config-drift` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/v44/config-drift/approve` | `always` | Admin PIN / RBAC | Approve |
| `POST` | `/api/v44/config-drift/check` | `always` | Admin PIN / RBAC | Check |

## `lannoc_config_rules` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v82/config-compliance` | `audit` | Sign-in (if login gate on) | Config compliance |
| `POST` | `/api/v82/config-compliance/check` | `audit` | Admin PIN / RBAC | Config compliance check |
| `POST` | `/api/v82/config-compliance/delete` | `audit` | Admin PIN / RBAC | Config compliance delete |
| `POST` | `/api/v82/config-compliance/run-scheduled` | `audit` | Admin PIN / RBAC | Config compliance run scheduled |
| `POST` | `/api/v82/config-compliance/save` | `audit` | Admin PIN / RBAC | Config compliance save |

## `lannoc_containers` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v24/containers` | `always` | Sign-in (if login gate on) | Containers |
| `POST` | `/api/v24/containers/config` | `always` | Admin PIN / RBAC | Containers config |

## `lannoc_crypto_audit` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/crypto-audit` | `audit` | Sign-in (if login gate on) | Crypto audit |

## `lannoc_custom_dashboards` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/dashboards` | `always` | Sign-in (if login gate on) | List |
| `GET` | `/api/v63/dashboards/live` | `always` | Sign-in (if login gate on) | Live |
| `POST` | `/api/v63/dashboards/delete` | `always` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v63/dashboards/save` | `always` | Admin PIN / RBAC | Save |
| `POST` | `/api/v63/dashboards/share` | `always` | Admin PIN / RBAC | Share |

## `lannoc_custom_fields` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/psa/custom-fields` | `psa_billing` | Sign-in (if login gate on) | Psa custom fields |
| `POST` | `/api/v56/psa/custom-fields/def` | `psa_billing` | Admin PIN / RBAC | Psa custom fields def |
| `POST` | `/api/v56/psa/custom-fields/set` | `psa_billing` | Admin PIN / RBAC | Psa custom fields set |

## `lannoc_custom_probes` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v56/noc/probes/delete` | `rmm` | Admin PIN / RBAC | Probes delete |
| `POST` | `/api/v56/noc/probes/save` | `rmm` | Admin PIN / RBAC | Probes save |
| `POST` | `/api/v81/noc-pro/probes/poll-now` | `always` | Admin PIN / RBAC | Poll custom probes |

## `lannoc_customer_portal` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/portal/*` | `portal` | Public / own token | View |
| `GET` | `/api/v60/portals` | `portal` | Sign-in (if login gate on) | List |
| `POST` | `/api/v60/portal/*` | `portal` | Own token / webhook | Ticket |
| `POST` | `/api/v60/portals/save` | `portal` | Admin PIN / RBAC | Save |

## `lannoc_cve_radar` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/cve-radar` | `audit` | Sign-in (if login gate on) | Cve radar get |

## `lannoc_dashboard_profiles` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/profiles` | `always` | Sign-in (if login gate on) | List |
| `POST` | `/api/v29/profiles` | `always` | Admin PIN / RBAC | Save |

## `lannoc_demo_map` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v55/demo/enterprise` | `always` | Admin PIN / RBAC | Enterprise demo |

## `lannoc_device_history` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v26/device-history` | `always` | Sign-in (if login gate on) | Device history |

## `lannoc_device_poll` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/vendor-configs` | `always` | Sign-in (if login gate on) | Vendor configs get |
| `GET` | `/api/noc/vendor-live` | `always` | Sign-in (if login gate on) | Vendor live |
| `POST` | `/api/noc/vendor-configs` | `always` | Admin PIN / RBAC | Vendor configs post |
| `POST` | `/api/noc/vendor-poll` | `always` | Admin PIN / RBAC | Vendor poll |

## `lannoc_device_runbook` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v42/runbooks` | `always` | Sign-in (if login gate on) | Runbooks |
| `POST` | `/api/v25/runbook` | `always` | Admin PIN / RBAC | Save |
| `POST` | `/api/v42/incidents/add` | `always` | Admin PIN / RBAC | Incidents add |
| `POST` | `/api/v42/incidents/resolve` | `always` | Admin PIN / RBAC | Incidents resolve |
| `POST` | `/api/v42/runbooks/save` | `always` | Admin PIN / RBAC | Runbooks save |

## `lannoc_device_uptime` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/incidents` | `always` | Sign-in (if login gate on) | Incidents get |

## `lannoc_dhcp_arp_guard` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/dhcp-arp` | `audit` | Sign-in (if login gate on) | State |
| `POST` | `/api/v59/dhcp-arp/config` | `audit` | Admin PIN / RBAC | Config |
| `POST` | `/api/v59/dhcp-arp/evaluate` | `audit` | Admin PIN / RBAC | Evaluate |

## `lannoc_dhcp_dns_check` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/dhcp-dns` | `always` | Sign-in (if login gate on) | Dhcp dns |

## `lannoc_diagnostics` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/diagnostics` | `always` | Admin PIN / RBAC | Diagnostics |

## `lannoc_digest` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/alerts/digest` | `always` | Admin PIN / RBAC | Digest |

## `lannoc_digest_preview` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v35/digest-preview` | `always` | Sign-in (if login gate on) | Digest preview |

## `lannoc_discovery_inbox` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v42/inbox` | `always` | Sign-in (if login gate on) | Inbox |
| `POST` | `/api/v42/inbox/ignore` | `always` | Admin PIN / RBAC | Inbox ignore |

## `lannoc_disk_health` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/smart` | `always` | Sign-in (if login gate on) | Smart list |
| `POST` | `/api/v46/smart` | `always` | Admin PIN / RBAC | Smart save |
| `POST` | `/api/v46/smart/delete` | `always` | Admin PIN / RBAC | Smart delete |

## `lannoc_dns_blockers` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v28/dns-blocker` | `always` | Sign-in (if login gate on) | Dns blocker |
| `POST` | `/api/dns-guard` | `always` | Admin PIN / RBAC | Statistics of the DNS blocker: the one typed in the form, the saved dnsGuard, or the one of the DNS settings card. |
| `POST` | `/api/v28/dns-blocker/config` | `always` | Admin PIN / RBAC | Dns blocker save |

## `lannoc_dns_certificates` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v87/dns/acme/delete` | `dns_zones` | Admin PIN / RBAC | Acme delete |
| `POST` | `/api/v87/dns/acme/renew` | `dns_zones` | Admin PIN / RBAC | Acme renew |
| `POST` | `/api/v87/dns/acme/save` | `dns_zones` | Admin PIN / RBAC | Acme save |

## `lannoc_dns_control` (8)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v87/dns/state` | `dns_zones` | Sign-in (if login gate on) | State |
| `POST` | `/api/v87/dns/preview` | `dns_zones` | Admin PIN / RBAC | Preview |
| `POST` | `/api/v87/dns/provider/delete` | `dns_zones` | Admin PIN / RBAC | Provider delete |
| `POST` | `/api/v87/dns/provider/save` | `dns_zones` | Admin PIN / RBAC | Provider save |
| `POST` | `/api/v87/dns/push` | `dns_zones` | Admin PIN / RBAC | Push |
| `POST` | `/api/v87/dns/zone/delete` | `dns_zones` | Admin PIN / RBAC | Zone delete |
| `POST` | `/api/v87/dns/zone/import` | `dns_zones` | Admin PIN / RBAC | Zone import |
| `POST` | `/api/v87/dns/zone/save` | `dns_zones` | Admin PIN / RBAC | Zone save |

## `lannoc_dns_zone_export` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/export-dns` | `always` | Sign-in (if login gate on) | Export dns |

## `lannoc_dnsbl_audit` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/dnsbl-audit` | `audit` | Sign-in (if login gate on) | Last |
| `POST` | `/api/v59/dnsbl-audit/config` | `audit` | Admin PIN / RBAC | Config |
| `POST` | `/api/v59/dnsbl-audit/run` | `audit` | Admin PIN / RBAC | Run |

## `lannoc_docker` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/docker-containers` | `always` | Admin PIN / RBAC | Device containers |

## `lannoc_docker_actions` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v37/quick-action` | `always` | Admin PIN / `devices:power` | Quick action |

## `lannoc_endpoint_blocks` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v82/flow-blocks` | `flows` | Sign-in (if login gate on) | Flow blocks get |
| `POST` | `/api/v82/flow-blocks/test` | `flows` | Sign-in / role permission | Flow blocks test |

## `lannoc_endpoint_merge` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/rmm/merges` | `always` | Sign-in (if login gate on) | List |
| `POST` | `/api/v63/rmm/merge` | `always` | Admin PIN / RBAC | Merge |
| `POST` | `/api/v63/rmm/unmerge` | `always` | Admin PIN / RBAC | Unmerge |

## `lannoc_endpoint_rules` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v56/noc/rules/delete` | `rmm` | Admin PIN / RBAC | Rules delete |
| `POST` | `/api/v56/noc/rules/evaluate` | `rmm` | Admin PIN / RBAC | Rules evaluate |
| `POST` | `/api/v56/noc/rules/save` | `rmm` | Admin PIN / RBAC | Rules save |

## `lannoc_executive_report` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v40/exec-report` | `always` | Sign-in (if login gate on) | Exec report |

## `lannoc_expiry_calendar` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v24/expiry-calendar` | `always` | Sign-in (if login gate on) | Expiry calendar |

## `lannoc_external_lookups` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/external-lookups` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/external-lookups` | `always` | Admin PIN / RBAC | Save |

## `lannoc_failover_simulation` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v44/chaos/simulate` | `always` | Admin PIN / RBAC | Simulate |

## `lannoc_firewall_matrix` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/fw-matrix` | `audit` | Sign-in (if login gate on) | Fw get |
| `POST` | `/api/v45/fw-matrix` | `audit` | Admin PIN / RBAC | Fw save |
| `POST` | `/api/v45/fw-matrix/delete` | `audit` | Admin PIN / RBAC | Fw delete |

## `lannoc_firmware_age` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/firmware-eol` | `always` | Sign-in (if login gate on) | Firmware eol |

## `lannoc_fleet_scorecard` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v82/overview` | `rmm` | Sign-in (if login gate on) | Overview |
| `GET` | `/api/v82/scorecard` | `rmm` | Sign-in (if login gate on) | Scorecard |

## `lannoc_flow_approvals` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/approvals` | `always` | Sign-in (if login gate on) | Approvals get |
| `POST` | `/api/v50/approvals/decide` | `always` | Admin PIN / RBAC | Approvals decide |

## `lannoc_flow_engine` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v41/flows/run` | `always` | Admin PIN / RBAC | Flows run |

## `lannoc_flow_integrations` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/integrations/status` | `flows` | Sign-in (if login gate on) | Status |

## `lannoc_flow_scheduler` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/scheduler/status` | `always` | Sign-in (if login gate on) | Scheduler status |
| `POST` | `/api/v50/scheduler/config` | `always` | Admin PIN / RBAC | Scheduler config post |
| `POST` | `/api/v50/scheduler/evaluate` | `always` | Admin PIN / RBAC | Scheduler evaluate |

## `lannoc_flow_webhooks` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v43/flow-webhooks` | `always` | Sign-in (if login gate on) | Flow webhooks get |
| `POST` | `/api/v41/flows/webhook/*` | `always` | Own token / webhook | Starts a flow from outside: no sign-in, but the secret of that flow (header, Bearer, ?secret= or in the body). |
| `POST` | `/api/v43/flow-webhooks/delete` | `always` | Admin PIN / RBAC | Flow webhooks delete |
| `POST` | `/api/v43/flow-webhooks/rotate` | `always` | Admin PIN / RBAC | Flow webhooks rotate |
| `POST` | `/api/v43/flow-webhooks/toggle` | `always` | Admin PIN / RBAC | Flow webhooks toggle |

## `lannoc_flows` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/flows` | `always` | Sign-in (if login gate on) | Flows get |
| `GET` | `/api/v41/flows/history` | `always` | Sign-in (if login gate on) | Flow history |
| `GET` | `/api/v41/flows/templates` | `always` | Sign-in (if login gate on) | Flow templates |
| `POST` | `/api/v41/flows` | `always` | Admin PIN / RBAC | Flows post |
| `POST` | `/api/v41/flows/delete` | `always` | Admin PIN / RBAC | Flows delete |

## `lannoc_gdrive_backup` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/cloud-backup/oauth-callback` | `always` | Public / own token | Oauth callback |
| `GET` | `/api/cloud-backup/oauth-url` | `always` | Sign-in (if login gate on) | Oauth url |
| `POST` | `/api/cloud-backup` | `always` | Admin PIN / RBAC | Upload |
| `POST` | `/api/cloud-backup/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_git_backup` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v36/git-backup/config` | `always` | Sign-in (if login gate on) | Git backup config get |
| `POST` | `/api/v36/git-backup/config` | `always` | Admin PIN / RBAC | Git backup config post |
| `POST` | `/api/v36/git-backup/diff` | `always` | Admin PIN / RBAC | Git backup diff |
| `POST` | `/api/v36/git-backup/push` | `always` | Admin PIN / RBAC | Git backup push |
| `POST` | `/api/v36/git-backup/restore` | `always` | Admin PIN / RBAC | Git backup restore |
| `POST` | `/api/v36/git-backup/test` | `always` | Admin PIN / RBAC | Git backup test |

## `lannoc_golden_templates` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/golden-templates` | `always` | Sign-in (if login gate on) | List |
| `GET` | `/api/v63/golden-templates/drift` | `always` | Sign-in (if login gate on) | Drift |
| `POST` | `/api/v63/golden-templates/delete` | `always` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v63/golden-templates/remediate` | `always` | Admin PIN / RBAC | Remediate |
| `POST` | `/api/v63/golden-templates/save` | `always` | Admin PIN / RBAC | Save |

## `lannoc_guest_links` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/guest-tokens` | `always` | Sign-in (if login gate on) | Tokens list |
| `GET` | `/api/noc/guest/check` | `always` | Public / own token | Guest check |
| `POST` | `/api/noc/guest-tokens` | `always` | Admin PIN / RBAC | Tokens post |

## `lannoc_guest_wifi` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v47/guest-wifi` | `always` | Sign-in (if login gate on) | Config |
| `GET` | `/api/v47/guest-wifi/poster` | `always` | Sign-in (if login gate on) | Poster html |
| `GET` | `/api/v47/guest-wifi/poster.pdf` | `always` | Sign-in (if login gate on) | Poster pdf |
| `POST` | `/api/v47/guest-wifi` | `always` | Admin PIN / RBAC | Save |
| `POST` | `/api/v47/guest-wifi/ftp-push` | `always` | Admin PIN / RBAC | Ftp push |
| `POST` | `/api/v47/guest-wifi/print` | `always` | Admin PIN / RBAC | Print |
| `POST` | `/api/v47/guest-wifi/rotate` | `always` | Admin PIN / RBAC | Rotate |

## `lannoc_ha_power` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/ha-power-sensors` | `always` | Sign-in (if login gate on) | Ha power sensors |

## `lannoc_ha_snapshot` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/ha/db-health` | `always` | Sign-in (if login gate on) | Health |
| `GET` | `/api/v63/ha/sync-config` | `always` | Sign-in (if login gate on) | Sync config get |
| `GET` | `/api/v63/ha/sync-snapshot` | `always` | Sign-in (if login gate on) | Export |
| `POST` | `/api/v63/ha/push-now` | `always` | Admin PIN / RBAC | Push now |
| `POST` | `/api/v63/ha/push-receive` | `always` | Own token / webhook | Push receive |
| `POST` | `/api/v63/ha/sync-config` | `always` | Admin PIN / RBAC | Where the copies go. They hold the signing keys of every endpoint, so this is as sensitive as taking one. |
| `POST` | `/api/v63/ha/sync-snapshot` | `always` | Admin PIN / RBAC | Apply |

## `lannoc_hardware_warranty` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/warranties` | `rmm` | Sign-in (if login gate on) | List |
| `GET` | `/api/v60/warranties/config` | `rmm` | Sign-in (if login gate on) | Config |
| `POST` | `/api/v60/warranties/config` | `rmm` | Admin PIN / RBAC | Config save |
| `POST` | `/api/v60/warranties/delete` | `rmm` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v60/warranties/lookup` | `rmm` | Admin PIN / RBAC | Lookup |
| `POST` | `/api/v60/warranties/save` | `rmm` | Admin PIN / RBAC | Save |

## `lannoc_health_advisor` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v40/advisor` | `always` | Sign-in (if login gate on) | Advisor |

## `lannoc_health_score` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v26/health-score` | `always` | Sign-in (if login gate on) | Health score |

## `lannoc_helpdesk` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v48/ticketing/config` | `psa_billing` | Sign-in (if login gate on) | Ticketing get |
| `GET` | `/api/v48/ticketing/tickets` | `psa_billing` | Sign-in (if login gate on) | Ticketing tickets |
| `POST` | `/api/v48/ticketing/config` | `psa_billing` | Admin PIN / RBAC | Ticketing save |
| `POST` | `/api/v48/ticketing/create` | `psa_billing` | Admin PIN / RBAC | Ticketing create |
| `POST` | `/api/v48/ticketing/resolve` | `psa_billing` | Admin PIN / RBAC | Ticketing resolve |
| `POST` | `/api/v48/ticketing/test` | `psa_billing` | Admin PIN / RBAC | Ticketing test |

## `lannoc_history` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/history` | `always` | Sign-in (if login gate on) | History |

## `lannoc_home_view` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/home-view` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/v61/home-view` | `always` | Admin PIN / RBAC | Save |

## `lannoc_honeypot_sensors` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/honeypot/config` | `always` | Sign-in (if login gate on) | Config get |
| `GET` | `/api/v63/honeypot/events` | `always` | Sign-in (if login gate on) | Events |
| `POST` | `/api/v63/honeypot/alert` | `always` | Admin PIN / RBAC | Alert |
| `POST` | `/api/v63/honeypot/config` | `always` | Admin PIN / RBAC | Config save |

## `lannoc_i18n_overrides` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/i18n-overrides` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/v56/i18n-overrides` | `always` | Admin PIN / RBAC | Save |

## `lannoc_idle_resources` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/finops/radar` | `always` | Sign-in (if login gate on) | Radar |
| `POST` | `/api/v63/finops/rates` | `always` | Admin PIN / RBAC | Rates |

## `lannoc_image_store` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/images/*` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/images` | `always` | Admin PIN / RBAC | Upload |
| `POST` | `/api/images/delete` | `always` | Admin PIN / RBAC | Delete |

## `lannoc_import_match` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/fuzzy-match` | `always` | Admin PIN / RBAC | Ai fuzzy match |

## `lannoc_incident_log` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v28/incidents` | `always` | Sign-in (if login gate on) | Incidents get |
| `POST` | `/api/v28/incidents` | `always` | Admin PIN / RBAC | Incidents post |
| `POST` | `/api/v28/incidents/close-resolved` | `always` | Admin PIN / RBAC | Incidents close resolved |
| `POST` | `/api/v28/incidents/delete` | `always` | Admin PIN / RBAC | Incidents delete |

## `lannoc_integration_test` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/integrations/test` | `always` | Admin PIN / RBAC | Tries the typed values; what was left out comes from the saved settings. |

## `lannoc_ipam` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/ipam/netbox.csv` | `always` | Sign-in (if login gate on) | Ipam netbox csv |
| `GET` | `/api/v38/ipam/summary` | `always` | Sign-in (if login gate on) | Ipam summary |
| `POST` | `/api/v38/ipam/import-csv` | `always` | Admin PIN / `map:write` | Ipam import csv |

## `lannoc_iperf3` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v24/perf/iperf3` | `always` | Admin PIN / RBAC | Iperf3 |

## `lannoc_ipv6_view` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/ipv6` | `rack_ipam` | Sign-in (if login gate on) | Ipv6 get |
| `POST` | `/api/v46/ipv6` | `rack_ipam` | Admin PIN / RBAC | Ipv6 save |

## `lannoc_isp_evidence` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/isp-sla` | `stats` | Sign-in (if login gate on) | Isp sla get |
| `GET` | `/api/v52/isp-sla/report.csv` | `stats` | Sign-in (if login gate on) | Isp sla csv |
| `GET` | `/api/v52/isp-sla/report.html` | `stats` | Sign-in (if login gate on) | Isp sla html |
| `POST` | `/api/v52/isp-sla` | `stats` | Admin PIN / RBAC | Isp sla save |
| `POST` | `/api/v52/isp-sla/probe` | `stats` | Admin PIN / RBAC | Isp sla probe |

## `lannoc_isp_uptime` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v25/isp-sla` | `always` | Sign-in (if login gate on) | Isp sla get |
| `POST` | `/api/v25/isp-sla/config` | `always` | Admin PIN / RBAC | Isp sla config |

## `lannoc_itglue` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v48/itglue/config` | `psa_billing` | Sign-in (if login gate on) | Itglue get |
| `GET` | `/api/v48/itglue/links` | `psa_billing` | Sign-in (if login gate on) | Itglue links |
| `POST` | `/api/v48/itglue/config` | `psa_billing` | Admin PIN / RBAC | Itglue save |
| `POST` | `/api/v48/itglue/sync` | `psa_billing` | Admin PIN / RBAC | Itglue sync |
| `POST` | `/api/v48/itglue/test` | `psa_billing` | Admin PIN / RBAC | Itglue test |

## `lannoc_jsm_assets` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/jsm-assets/config` | `always` | Sign-in (if login gate on) | Config get |
| `POST` | `/api/v50/jsm-assets/config` | `always` | Admin PIN / RBAC | Config post |
| `POST` | `/api/v50/jsm-assets/push-apply` | `always` | Admin PIN / RBAC | Push apply |
| `POST` | `/api/v50/jsm-assets/push-preview` | `always` | Admin PIN / RBAC | Push preview |
| `POST` | `/api/v50/jsm-assets/sync` | `always` | Admin PIN / RBAC | Compare |
| `POST` | `/api/v50/jsm-assets/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_laps` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v86/laps/state` | `rmm` | Sign-in (if login gate on) | Laps state |
| `POST` | `/api/v86/laps/policy` | `rmm` | Admin PIN / RBAC | Laps policy |
| `POST` | `/api/v86/laps/reveal` | `rmm` | Admin PIN / RBAC | Laps reveal |
| `POST` | `/api/v86/laps/rotate` | `rmm` | Admin PIN / RBAC | Laps rotate |

## `lannoc_latency` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/latency` | `stats` | Sign-in (if login gate on) | Get |

## `lannoc_linked_sites` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/federation/sites` | `always` | Sign-in (if login gate on) | Fed list |
| `GET` | `/api/v46/federation/wallboard` | `always` | Sign-in (if login gate on) | Fed wallboard |
| `POST` | `/api/v46/federation/delete` | `always` | Admin PIN / RBAC | Fed delete |
| `POST` | `/api/v46/federation/poll` | `always` | Admin PIN / RBAC | Fed poll |
| `POST` | `/api/v46/federation/sites` | `always` | Admin PIN / RBAC | Fed save |

## `lannoc_live_presence` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v35/events` | `always` | Sign-in (if login gate on) | Events stream |
| `GET` | `/api/v35/presence` | `always` | Sign-in (if login gate on) | Presence |

## `lannoc_lldp` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/lldp/discover` | `always` | Admin PIN / RBAC | Discover |

## `lannoc_local_ai` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/ai/config` | `always` | Sign-in (if login gate on) | Ai config get |
| `GET` | `/api/v51/ai/options` | `always` | Sign-in (if login gate on) | Ai options get |
| `POST` | `/api/v45/ai/config` | `always` | Admin PIN / RBAC | Ai config save |
| `POST` | `/api/v45/ai/models` | `always` | Admin PIN / RBAC | Ai models |
| `POST` | `/api/v51/ai/options` | `always` | Admin PIN / RBAC | Ai options post |

## `lannoc_m365_edr` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/integrations/summary` | `integrations` | Sign-in (if login gate on) | Integrations summary |
| `POST` | `/api/v56/integrations/edr/save` | `integrations` | Admin PIN / RBAC | Edr save |
| `POST` | `/api/v56/integrations/m365/save` | `integrations` | Admin PIN / RBAC | M365 save |

## `lannoc_mac_lookup` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/mac-lookup` | `always` | Sign-in (if login gate on) | Lookup |
| `POST` | `/api/mac-cache/clear` | `always` | Admin PIN / RBAC | Cache clear |
| `POST` | `/api/mac-enrich` | `always` | Admin PIN / RBAC | Enrich |

## `lannoc_maintenance` (9)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/maintenance` | `always` | Sign-in (if login gate on) | Maint get |
| `GET` | `/api/v40/maintenance` | `always` | Sign-in (if login gate on) | Maintenance get |
| `GET` | `/api/v56/maintenance-windows` | `ops_radars` | Sign-in (if login gate on) | List |
| `GET` | `/api/v56/maintenance-windows/active` | `ops_radars` | Sign-in (if login gate on) | Active |
| `POST` | `/api/noc/maintenance` | `always` | Admin PIN / RBAC | Maint save |
| `POST` | `/api/v40/maintenance` | `always` | Admin PIN / RBAC | Maintenance post |
| `POST` | `/api/v40/maintenance/delete` | `always` | Admin PIN / RBAC | Maintenance delete |
| `POST` | `/api/v56/maintenance-windows/delete` | `ops_radars` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v56/maintenance-windows/save` | `ops_radars` | Admin PIN / RBAC | Save |

## `lannoc_map_query` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v51/ai/map-query` | `always` | Admin PIN / RBAC | Ai map query |

## `lannoc_map_routes` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/topology` | `always` | Sign-in (if login gate on) | Map |
| `GET` | `/api/topology/version` | `always` | Sign-in (if login gate on) | Lightweight version check so open pages can follow server-side map updates without Business Mode DB. |
| `POST` | `/api/quick-scan` | `always` | Admin PIN / RBAC | Quick scan |
| `POST` | `/api/save-topology` | `always` | Admin PIN / RBAC | Save |

## `lannoc_mdm_connectors` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/mdm/devices` | `rmm` | Sign-in (if login gate on) | Devices |
| `POST` | `/api/v60/mdm/config` | `rmm` | Admin PIN / RBAC | Config save |
| `POST` | `/api/v60/mdm/sync` | `rmm` | Admin PIN / RBAC | Sync |

## `lannoc_mesh_overlay` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/mesh/overlay` | `always` | Sign-in (if login gate on) | Overlay |
| `POST` | `/api/v63/mesh/peer/delete` | `always` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v63/mesh/peer/save` | `always` | Admin PIN / RBAC | Save |

## `lannoc_metrics_probes` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/node-metrics` | `always` | Admin PIN / RBAC | Node metrics |

## `lannoc_mobile_devices` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/map/mobile-devices` | `always` | Sign-in (if login gate on) | Mobile devices get |
| `POST` | `/api/map/mobile-devices` | `always` | Admin PIN / RBAC | Mobile devices post |

## `lannoc_mobile_push` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/mobile-push/config` | `always` | Sign-in (if login gate on) | Config |
| `POST` | `/api/v60/mobile-push/config` | `always` | Admin PIN / RBAC | Config save |
| `POST` | `/api/v60/mobile-push/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_modules` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/modules` | `always` | Sign-in (if login gate on) | Modules get |
| `POST` | `/api/v56/modules/save` | `always` | Admin PIN / RBAC | Modules save |

## `lannoc_moved_device` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/settings/device-address` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/settings/device-address` | `always` | Sign-in / role permission | Change |

## `lannoc_msp_billing` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/msp-billing/export.csv` | `psa_billing` | Sign-in (if login gate on) | Csv |
| `GET` | `/api/v61/msp-billing/rates` | `psa_billing` | Sign-in (if login gate on) | Rates |
| `GET` | `/api/v61/msp-billing/summary` | `psa_billing` | Sign-in (if login gate on) | Summary |
| `POST` | `/api/v61/msp-billing/rates` | `psa_billing` | Admin PIN / RBAC | Rates save |

## `lannoc_msp_contracts` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/msp/expanded` | `always` | Sign-in (if login gate on) | Expanded |
| `POST` | `/api/v63/msp/contract` | `always` | Admin PIN / RBAC | Contract |

## `lannoc_msp_dashboard` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/msp-dashboard` | `rmm` | Sign-in (if login gate on) | Dashboard |

## `lannoc_multi_wan` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v55/multi-wan` | `always` | Sign-in (if login gate on) | Multi wan get |
| `POST` | `/api/v55/multi-wan/config` | `always` | Admin PIN / RBAC | Multi wan config |
| `POST` | `/api/v55/multi-wan/probe` | `always` | Admin PIN / RBAC | Multi wan probe |

## `lannoc_neighbour_links` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v39/lldp/discover` | `always` | Sign-in (if login gate on) | Lldp discover |
| `POST` | `/api/v39/lldp/apply` | `always` | Admin PIN / `map:write` | Lldp apply |

## `lannoc_net_intel` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v44/net-intel` | `always` | Sign-in (if login gate on) | Net intel |

## `lannoc_netbrain` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/netbrain/analyze` | `always` | Sign-in (if login gate on) | Netbrain analyze |
| `GET` | `/api/v52/netbrain/config` | `always` | Sign-in (if login gate on) | Netbrain config get |
| `POST` | `/api/v52/netbrain/apply` | `always` | Admin PIN / RBAC | Netbrain apply |
| `POST` | `/api/v52/netbrain/config` | `always` | Admin PIN / RBAC | Netbrain config post |

## `lannoc_netflow` (9)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v25/top-talkers` | `stats` | Sign-in (if login gate on) | Top talkers |
| `GET` | `/api/v52/netflow/matrix` | `stats` | Sign-in (if login gate on) | Matrix |
| `GET` | `/api/v59/netflow/top-talkers` | `rmm` | Sign-in (if login gate on) | Top talkers |
| `POST` | `/api/v25/netflow/config` | `stats` | Admin PIN / RBAC | Config |
| `POST` | `/api/v52/netflow/ingest` | `stats` | Admin PIN / RBAC | Ingest |
| `POST` | `/api/v52/netflow/start` | `stats` | Admin PIN / RBAC | Start |
| `POST` | `/api/v52/netflow/stop` | `stats` | Admin PIN / RBAC | Stop |
| `POST` | `/api/v59/netflow/control` | `rmm` | Admin PIN / RBAC | Control |
| `POST` | `/api/v59/netflow/ingest` | `rmm` | Admin PIN / RBAC | Ingest |

## `lannoc_network_devices` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/network-devices` | `always` | Sign-in (if login gate on) | List |
| `POST` | `/api/network-devices/delete` | `always` | Admin PIN / RBAC | Delete |
| `POST` | `/api/network-devices/save` | `always` | Admin PIN / RBAC | Save |
| `POST` | `/api/network-devices/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/network-devices/test` | `always` | Admin PIN / RBAC | Test |

## `lannoc_offsite_restore` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/backups/offsite-restore` | `always` | Admin PIN / RBAC | Restore |

## `lannoc_omni_search` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/omni-search` | `always` | Sign-in (if login gate on) | Search |

## `lannoc_onboarding_routes` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/onboarding/status` | `always` | Public / own token | Status |
| `POST` | `/api/onboarding/complete` | `always` | Admin PIN / RBAC | Checks everything first: the wizard counts as done only once the new map is there, or it would not come back. |
| `POST` | `/api/onboarding/reset` | `always` | Admin PIN / RBAC | Reset |

## `lannoc_packet_capture` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/pcap/list` | `rmm` | Sign-in (if login gate on) | List |
| `POST` | `/api/v62/pcap/start` | `rmm` | Admin PIN / RBAC | Start |

## `lannoc_packet_storm` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/packet-storm/events` | `audit` | Sign-in (if login gate on) | Events |
| `POST` | `/api/v60/packet-storm/approve` | `audit` | Admin PIN / RBAC | Approve |
| `POST` | `/api/v60/packet-storm/evaluate` | `audit` | Admin PIN / RBAC | Evaluate |

## `lannoc_page_alerts` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v43/push/config` | `always` | Sign-in (if login gate on) | Push config get |
| `POST` | `/api/v43/push/config` | `always` | Admin PIN / RBAC | Push config post |
| `POST` | `/api/v43/push/test` | `always` | Admin PIN / RBAC | Push test |

## `lannoc_patch_approval` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v82/patch-enterprise/auto-install` | `patching` | Admin PIN / RBAC | Patch auto install |
| `POST` | `/api/v82/patch-enterprise/evaluate-now` | `patching` | Admin PIN / RBAC | Patch evaluate now |
| `POST` | `/api/v82/patch-policies/delete` | `patching` | Admin PIN / RBAC | Patch policies delete |
| `POST` | `/api/v82/patch-policies/evaluate` | `patching` | Sign-in / role permission | Patch policies evaluate |
| `POST` | `/api/v82/patch-policies/reorder` | `patching` | Admin PIN / RBAC | Patch policies reorder |
| `POST` | `/api/v82/patch-policies/save` | `patching` | Admin PIN / RBAC | Patch policies save |

## `lannoc_patch_rings` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/patch-rings` | `patching` | Sign-in (if login gate on) | Patch rings list |
| `POST` | `/api/v56/rmm-agent/patch-rings/delete` | `patching` | Admin PIN / RBAC | Patch rings delete |
| `POST` | `/api/v56/rmm-agent/patch-rings/evaluate` | `patching` | Admin PIN / RBAC | Patch rings evaluate |
| `POST` | `/api/v56/rmm-agent/patch-rings/halt` | `patching` | Admin PIN / RBAC | Patch rings halt |
| `POST` | `/api/v56/rmm-agent/patch-rings/promote` | `patching` | Admin PIN / RBAC | Patch rings promote |
| `POST` | `/api/v56/rmm-agent/patch-rings/save` | `patching` | Admin PIN / RBAC | Patch rings save |

## `lannoc_path_trace` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/trace-path` | `always` | Sign-in (if login gate on) | Trace path |
| `POST` | `/api/v42/path-trace` | `always` | Admin PIN / RBAC | Path trace |

## `lannoc_ping` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/ping` | `always` | Public / own token | Ping |

## `lannoc_ping_matrix` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/ping-matrix` | `always` | Sign-in (if login gate on) | Live |
| `GET` | `/api/v46/ping-matrix` | `stats` | Sign-in (if login gate on) | Targets get |
| `POST` | `/api/v24/perf/mesh-ping` | `always` | Admin PIN / RBAC | Mesh |
| `POST` | `/api/v46/ping-matrix` | `stats` | Admin PIN / RBAC | Targets post |
| `POST` | `/api/v46/ping-matrix/delete` | `stats` | Admin PIN / RBAC | Targets delete |
| `POST` | `/api/v46/ping-matrix/run` | `stats` | Admin PIN / RBAC | Targets run |

## `lannoc_plugins` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v53/plugins` | `always` | Sign-in (if login gate on) | Plugins list |
| `POST` | `/api/v53/plugins/reload` | `always` | Admin PIN / RBAC | Plugins reload |
| `POST` | `/api/v53/plugins/run` | `always` | Admin PIN / RBAC | Plugins run |
| `POST` | `/api/v53/plugins/scaffold` | `always` | Admin PIN / RBAC | Plugins scaffold |
| `POST` | `/api/v53/plugins/toggle` | `always` | Admin PIN / RBAC | Plugins toggle |

## `lannoc_poe_planner` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v46/poe-planner` | `rack_ipam` | Sign-in (if login gate on) | Poe get |
| `POST` | `/api/v46/poe-planner` | `rack_ipam` | Admin PIN / RBAC | Poe save |

## `lannoc_policies` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/policies` | `rmm` | Sign-in (if login gate on) | Policies list |
| `POST` | `/api/v56/policies/assign` | `rmm` | Admin PIN / RBAC | Policies assign |
| `POST` | `/api/v56/policies/delete` | `rmm` | Admin PIN / RBAC | Policies delete |
| `POST` | `/api/v56/policies/save` | `rmm` | Admin PIN / RBAC | Policies save |

## `lannoc_port_baseline` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/port-baseline` | `always` | Sign-in (if login gate on) | Port baseline get |
| `POST` | `/api/v29/port-baseline` | `always` | Admin PIN / RBAC | Port baseline post |

## `lannoc_port_exposure` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/port-exposure/config` | `audit` | Sign-in (if login gate on) | Config get |
| `POST` | `/api/v60/port-exposure/config` | `audit` | Admin PIN / RBAC | Config post |
| `POST` | `/api/v60/port-exposure/run` | `audit` | Admin PIN / RBAC | Run |

## `lannoc_port_matrix` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v39/port-matrix` | `always` | Sign-in (if login gate on) | Port matrix |

## `lannoc_port_scanner` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/deep-ports` | `always` | Sign-in (if login gate on) | Status |
| `POST` | `/api/noc/deep-ports` | `always` | Admin PIN / RBAC | Post |

## `lannoc_port_vlan_audit` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/vlan-audit` | `audit` | Sign-in (if login gate on) | Audit |

## `lannoc_portal_access` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/portal/tokens` | `portal` | Sign-in (if login gate on) | Portal tokens |
| `GET` | `/api/v56/portal/view` | `portal` | Public / own token | Portal view |
| `POST` | `/api/v56/portal/tickets/create` | `portal` | Own token / webhook | Portal tickets |
| `POST` | `/api/v56/portal/tickets/reply` | `portal` | Own token / webhook | Portal tickets |
| `POST` | `/api/v56/portal/tokens/create` | `portal` | Admin PIN / RBAC | Portal tokens create |
| `POST` | `/api/v56/portal/tokens/revoke` | `portal` | Admin PIN / RBAC | Portal tokens revoke |

## `lannoc_postmortems` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/postmortem/list` | `ops_radars` | Sign-in (if login gate on) | Postmortem list |
| `POST` | `/api/v49/postmortem/generate` | `ops_radars` | Admin PIN / RBAC | Postmortem generate |

## `lannoc_power_actions` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/power-action` | `always` | Admin PIN / `devices:power` | Power action |
| `POST` | `/api/v33/power-cycle` | `always` | Admin PIN / `devices:power` | Power cycle |
| `POST` | `/api/wol` | `always` | Admin PIN / `devices:power` | Wol |

## `lannoc_power_cost` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/power-cost` | `always` | Sign-in (if login gate on) | Power cost get |
| `GET` | `/api/v41/power/cost` | `always` | Sign-in (if login gate on) | Power cost get |
| `POST` | `/api/v41/power-cost/rate` | `always` | Admin PIN / RBAC | Power cost post |
| `POST` | `/api/v41/power/cost` | `always` | Admin PIN / RBAC | Power cost post |

## `lannoc_power_outage` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v40/power-sim` | `always` | Sign-in (if login gate on) | Power sim |

## `lannoc_power_schedule` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v61/green-energy/schedules` | `flows` | Sign-in (if login gate on) | List |
| `POST` | `/api/v61/green-energy/delete` | `flows` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v61/green-energy/run` | `flows` | Admin PIN / RBAC | Run |
| `POST` | `/api/v61/green-energy/save` | `flows` | Admin PIN / RBAC | Save |

## `lannoc_presence` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/presence` | `iot` | Sign-in (if login gate on) | Presence get |
| `POST` | `/api/v49/presence/members` | `iot` | Admin PIN / RBAC | Presence members |
| `POST` | `/api/v49/presence/pause` | `iot` | Admin PIN / RBAC | Presence pause |

## `lannoc_private_ca` (8)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/ca/crl.der` | `always` | Sign-in (if login gate on) | Crl der |
| `GET` | `/api/v62/ca/crl.pem` | `always` | Sign-in (if login gate on) | Crl pem |
| `GET` | `/api/v62/ca/status` | `always` | Sign-in (if login gate on) | Status |
| `POST` | `/api/v62/ca/export-key` | `always` | Admin PIN / RBAC | Export key |
| `POST` | `/api/v62/ca/import-key` | `always` | Admin PIN / RBAC | Import key |
| `POST` | `/api/v62/ca/init` | `always` | Admin PIN / RBAC | Init |
| `POST` | `/api/v62/ca/issue` | `always` | Admin PIN / RBAC | Issue |
| `POST` | `/api/v62/ca/revoke` | `always` | Admin PIN / RBAC | Revoke |

## `lannoc_probe_hub` (8)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/probe/list` | `always` | Sign-in (if login gate on) | Probe list |
| `GET` | `/api/v52/probe/script` | `always` | Public / own token | Probe script |
| `POST` | `/api/v52/probe/enroll-token` | `always` | Admin PIN / RBAC | Probe enroll token |
| `POST` | `/api/v52/probe/import` | `always` | Admin PIN / RBAC | Probe import |
| `POST` | `/api/v52/probe/register` | `always` | Own token / webhook | A new probe: no sign-in, but a one-time enrollment token; answers with the probe's own token. |
| `POST` | `/api/v52/probe/report` | `always` | Own token / webhook | What a probe has found, with the probe's own token. |
| `POST` | `/api/v52/probe/revoke` | `always` | Admin PIN / RBAC | Probe revoke |
| `POST` | `/api/v52/probe/update` | `always` | Admin PIN / RBAC | Probe update |

## `lannoc_proxmox` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v37/proxmox/config` | `always` | Sign-in (if login gate on) | Proxmox config get |
| `POST` | `/api/noc/proxmox` | `integrations` | Admin PIN / RBAC | Post |
| `POST` | `/api/v37/proxmox/config` | `always` | Admin PIN / RBAC | Proxmox config post |

## `lannoc_proxy_routes` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/proxy-routes` | `services_view` | Sign-in (if login gate on) | Proxy list |
| `POST` | `/api/v45/proxy-routes` | `services_view` | Admin PIN / RBAC | Proxy save |
| `POST` | `/api/v45/proxy-routes/delete` | `services_view` | Admin PIN / RBAC | Proxy delete |
| `POST` | `/api/v45/proxy-routes/import` | `services_view` | Admin PIN / RBAC | Proxy import |
| `POST` | `/api/v45/proxy-routes/probe` | `services_view` | Admin PIN / RBAC | Proxy probe |

## `lannoc_prusa` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/prusa/files` | `always` | Sign-in (if login gate on) | Prusa files |
| `GET` | `/api/v50/prusa/status` | `always` | Sign-in (if login gate on) | Prusa status |
| `GET` | `/api/v50/prusa/storage` | `always` | Sign-in (if login gate on) | Prusa storage |
| `POST` | `/api/v50/prusa/job-action` | `always` | Admin PIN / RBAC | Prusa job action |
| `POST` | `/api/v50/prusa/start-print` | `always` | Admin PIN / RBAC | Prusa start print |
| `POST` | `/api/v50/prusa/upload` | `always` | Admin PIN / RBAC | Prusa upload |

## `lannoc_psa_billing` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/psa/summary` | `psa_billing` | Sign-in (if login gate on) | Psa summary |
| `POST` | `/api/v56/psa/contracts/save` | `psa_billing` | Admin PIN / RBAC | Psa contracts save |
| `POST` | `/api/v56/psa/invoices/generate` | `psa_billing` | Admin PIN / RBAC | Psa invoices generate |
| `POST` | `/api/v56/psa/invoices/sent` | `psa_billing` | Sign-in / role permission | Psa invoices sent |
| `POST` | `/api/v56/psa/time` | `psa_billing` | Admin PIN / RBAC | Psa time |

## `lannoc_public_api` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/docs` | `always` | Sign-in (if login gate on) | Docs |
| `GET` | `/api/v1/devices` | `always` | Sign-in (if login gate on) | Devices |
| `GET` | `/api/v1/devices/*` | `always` | Sign-in (if login gate on) | Device |
| `GET` | `/api/v1/summary` | `always` | Sign-in (if login gate on) | Summary |
| `POST` | `/api/v1/devices/*` | `always` | Sign-in / role permission | Wake |
| `POST` | `/api/v1/scan` | `always` | Admin PIN / RBAC | Scan |
| `POST` | `/api/v1/webhook/event` | `always` | Admin PIN / RBAC | Event |

## `lannoc_public_ip` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v33/public-ip` | `always` | Sign-in (if login gate on) | Public ip |

## `lannoc_quarantine_list` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/quarantine` | `always` | Sign-in (if login gate on) | Quarantine get |
| `POST` | `/api/v50/quarantine` | `always` | Admin PIN / RBAC | Quarantine post |

## `lannoc_quick_actions` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v43/quick-actions` | `always` | Sign-in (if login gate on) | Quick actions |

## `lannoc_quick_jobs` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/noc/pro-summary` | `rmm` | Sign-in (if login gate on) | Pro summary |
| `POST` | `/api/v56/noc/quick-jobs/cancel` | `rmm` | Admin PIN / RBAC | Quick jobs cancel |
| `POST` | `/api/v56/noc/quick-jobs/create` | `rmm` | Admin PIN / RBAC | Quick jobs create |

## `lannoc_rack_env_power` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/rack-env` | `rack_ipam` | Sign-in (if login gate on) | Rack env get |
| `POST` | `/api/v52/rack-env` | `rack_ipam` | Admin PIN / RBAC | Rack env save |
| `POST` | `/api/v52/rack-env/delete` | `rack_ipam` | Admin PIN / RBAC | Rack env delete |
| `POST` | `/api/v52/rack-env/poll` | `rack_ipam` | Admin PIN / RBAC | Rack env poll |

## `lannoc_rack_power` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/rack/thermal-power` | `always` | Sign-in (if login gate on) | Power |

## `lannoc_racks` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v24/racks` | `always` | Sign-in (if login gate on) | Racks get |
| `POST` | `/api/v24/racks` | `always` | Admin PIN / RBAC | Racks post |

## `lannoc_remote_console` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/scripts` | `always` | Sign-in (if login gate on) | Scripts get |
| `POST` | `/api/v41/console/run` | `always` | Admin PIN / RBAC | Console run |
| `POST` | `/api/v41/scripts` | `always` | Admin PIN / RBAC | Scripts post |
| `POST` | `/api/v41/scripts/delete` | `always` | Admin PIN / RBAC | Scripts delete |

## `lannoc_remote_edge` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v53/remote-edge` | `always` | Sign-in (if login gate on) | Remote edge get |
| `POST` | `/api/v53/remote-edge` | `always` | Admin PIN / RBAC | Remote edge save |
| `POST` | `/api/v53/remote-edge/delete` | `always` | Admin PIN / RBAC | Remote edge delete |

## `lannoc_replacement_forecast` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/tco-forecast` | `always` | Sign-in (if login gate on) | Tco forecast |

## `lannoc_replay_clip` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v55/replay-clip` | `always` | Sign-in (if login gate on) | Replay clip |

## `lannoc_report_mail_routes` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/reports/download` | `always` | Sign-in (if login gate on) | Download |
| `GET` | `/api/reports/oauth-callback` | `always` | Public / own token | Oauth callback |
| `GET` | `/api/reports/oauth-url` | `always` | Sign-in (if login gate on) | Oauth url |
| `GET` | `/api/reports/settings` | `always` | Sign-in (if login gate on) | Settings |
| `POST` | `/api/reports/send` | `always` | Admin PIN / RBAC | Send |
| `POST` | `/api/reports/settings` | `always` | Admin PIN / RBAC | Settings save |

## `lannoc_risers` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v43/risers` | `always` | Sign-in (if login gate on) | Risers get |
| `POST` | `/api/v43/risers` | `always` | Admin PIN / RBAC | Risers post |
| `POST` | `/api/v43/risers/delete` | `always` | Admin PIN / RBAC | Risers delete |

## `lannoc_rmm_admin_routes` (53)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/audit` | `rmm` | Sign-in (if login gate on) | A role limited to some customers sees what happened on their endpoints, not the changes to roles and settings. |
| `GET` | `/api/v56/rmm-agent/commands/history` | `rmm` | Sign-in (if login gate on) | What was run on an endpoint, with its output: only for a role that may see that endpoint. |
| `GET` | `/api/v56/rmm-agent/compliance.csv` | `rmm` | Sign-in (if login gate on) | Compliance csv |
| `GET` | `/api/v56/rmm-agent/customers` | `rmm` | Sign-in (if login gate on) | Customers |
| `GET` | `/api/v56/rmm-agent/db-stats` | `rmm` | Sign-in (if login gate on) | Db stats |
| `GET` | `/api/v56/rmm-agent/fleet/containers` | `rmm` | Sign-in (if login gate on) | Fleet containers |
| `GET` | `/api/v56/rmm-agent/groups` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/log-alerts` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/maintenance-windows` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/onboarding` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/rolling-runs` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/schedules` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/scripts` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/signing-key` | `rmm` | Sign-in (if login gate on) | Signing key |
| `GET` | `/api/v56/rmm-agent/topology-links` | `rmm` | Sign-in (if login gate on) | Topology links |
| `GET` | `/api/v56/rmm-agent/update-policy` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/user-groups` | `rmm` | Sign-in (if login gate on) | Route |
| `GET` | `/api/v56/rmm-agent/virtual-display-block` | `remote_desktop` | Sign-in (if login gate on) | Virtual display block |
| `GET` | `/api/v56/rmm-agent/warranty-digest` | `rmm` | Sign-in (if login gate on) | Warranty digest |
| `POST` | `/api/v56/rmm-agent/alerts/clear` | `rmm` | Admin PIN / RBAC | Alerts clear |
| `POST` | `/api/v56/rmm-agent/capabilities` | `rmm` | Admin PIN / RBAC | Capabilities |
| `POST` | `/api/v56/rmm-agent/commands/cancel` | `rmm` | Admin PIN / RBAC | Commands cancel |
| `POST` | `/api/v56/rmm-agent/commands/clear` | `rmm` | Admin PIN / RBAC | Commands clear |
| `POST` | `/api/v56/rmm-agent/customers/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/customers/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/disk-config` | `rmm` | Admin PIN / RBAC | Disk config |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/list` | `rmm` | Admin PIN / RBAC | Enroll tokens list |
| `POST` | `/api/v56/rmm-agent/enroll-tokens/revoke` | `rmm` | Admin PIN / RBAC | Enroll tokens revoke |
| `POST` | `/api/v56/rmm-agent/groups/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/groups/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/log-alerts/scan` | `rmm` | Admin PIN / RBAC | Log alerts scan |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/maintenance-windows/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/onboarding/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/onboarding/save` | `rmm` | Admin PIN / RBAC | Onboarding save |
| `POST` | `/api/v56/rmm-agent/revoke` | `rmm` | Admin PIN / RBAC | Revoke |
| `POST` | `/api/v56/rmm-agent/rolling-runs/abort` | `rmm` | Admin PIN / RBAC | Rolling runs abort |
| `POST` | `/api/v56/rmm-agent/schedules/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/schedules/run-now` | `rmm` | Admin PIN / RBAC | Schedules run now |
| `POST` | `/api/v56/rmm-agent/schedules/save` | `rmm` | Admin PIN / RBAC | Schedules save |
| `POST` | `/api/v56/rmm-agent/scripts/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/scripts/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/topology-links/confirm` | `rmm` | Admin PIN / RBAC | Topology links confirm |
| `POST` | `/api/v56/rmm-agent/update-check-github` | `rmm` | Admin PIN / RBAC | Update check github |
| `POST` | `/api/v56/rmm-agent/update-policy` | `rmm` | Admin PIN / RBAC | Update policy save |
| `POST` | `/api/v56/rmm-agent/updates/block` | `patching` | Admin PIN / RBAC | Updates block |
| `POST` | `/api/v56/rmm-agent/updates/install` | `patching` | Admin PIN / RBAC | Updates install |
| `POST` | `/api/v56/rmm-agent/updates/scan` | `patching` | Admin PIN / RBAC | Updates scan |
| `POST` | `/api/v56/rmm-agent/user-groups/delete` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/save` | `rmm` | Admin PIN / RBAC | <lambda> |
| `POST` | `/api/v56/rmm-agent/user-groups/signin-map` | `rmm` | Admin PIN / RBAC | User groups signin map |

## `lannoc_rmm_ai_script` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v63/rmm/ai-script` | `always` | Admin PIN / RBAC | Ai script |

## `lannoc_rmm_app_catalog` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/software-catalog` | `rmm` | Sign-in (if login gate on) | Catalog |
| `POST` | `/api/v59/software/deploy` | `rmm` | Admin PIN / RBAC | Deploy |
| `POST` | `/api/v59/software/remove` | `rmm` | Sign-in / role permission | Remove |
| `POST` | `/api/v59/software/save` | `rmm` | Admin PIN / RBAC | Save |

## `lannoc_rmm_checkin_routes` (9)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v56/rmm-agent/command-chunk` | `rmm` | Own token / webhook | Command chunk |
| `POST` | `/api/v56/rmm-agent/command-result` | `rmm` | Own token / webhook | Command result |
| `POST` | `/api/v56/rmm-agent/containers/callback` | `rmm` | Own token / webhook | Containers callback |
| `POST` | `/api/v56/rmm-agent/logs/callback` | `rmm` | Own token / webhook | Logs callback |
| `POST` | `/api/v56/rmm-agent/registry/callback` | `rmm` | Own token / webhook | Registry callback |
| `POST` | `/api/v56/rmm-agent/script-callback` | `rmm` | Own token / webhook | Script callback |
| `POST` | `/api/v56/rmm-agent/support-request` | `rmm` | Own token / webhook | Support request |
| `POST` | `/api/v56/rmm-agent/telemetry` | `rmm` | Own token / webhook | Telemetry |
| `POST` | `/api/v56/rmm-agent/wake` | `rmm` | Own token / webhook | Wake |

## `lannoc_rmm_config_editor` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/config-snapshots` | `rmm` | Sign-in (if login gate on) | Snapshots |
| `POST` | `/api/v59/config/read` | `rmm` | Admin PIN / RBAC | Read |
| `POST` | `/api/v59/config/rollback` | `rmm` | Admin PIN / RBAC | Rollback |
| `POST` | `/api/v59/config/write` | `rmm` | Admin PIN / RBAC | Write |

## `lannoc_rmm_dispatch_routes` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/events` | `rmm` | Sign-in (if login gate on) | Events |
| `GET` | `/api/v56/rmm-agent/upcoming` | `rmm` | Sign-in (if login gate on) | Upcoming |
| `POST` | `/api/v56/rmm-agent/bulk-action` | `rmm` | Admin PIN / RBAC | Bulk action |
| `POST` | `/api/v56/rmm-agent/dispatch` | `rmm` | Admin PIN / RBAC | Dispatch |
| `POST` | `/api/v56/rmm-agent/dispatch-target` | `rmm` | Admin PIN / RBAC | Dispatch target |
| `POST` | `/api/v56/rmm-agent/reboot` | `rmm` | Admin PIN / RBAC | Reboot |

## `lannoc_rmm_enroll_routes` (9)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/companion-install.ps1` | `rmm` | Public / own token | Companion ps1 |
| `GET` | `/api/v56/rmm-agent/companion-install.sh` | `rmm` | Public / own token | Companion sh |
| `GET` | `/api/v56/rmm-agent/install-mac.sh` | `rmm` | Public / own token | Installer |
| `GET` | `/api/v56/rmm-agent/install-py.sh` | `rmm` | Public / own token | Installer |
| `GET` | `/api/v56/rmm-agent/install.ps1` | `rmm` | Public / own token | Installer |
| `GET` | `/api/v56/rmm-agent/install.sh` | `rmm` | Public / own token | Installer |
| `GET` | `/api/v56/rmm-agent/python-agent.py` | `rmm` | Public / own token | Python agent |
| `POST` | `/api/v56/rmm-agent/enroll-token` | `rmm` | Admin PIN / RBAC | Enroll token |
| `POST` | `/api/v56/rmm-agent/register` | `rmm` | Own token / webhook | Register |

## `lannoc_rmm_filevault` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/macos/posture` | `rmm` | Sign-in (if login gate on) | Posture |
| `POST` | `/api/v59/macos/filevault/escrow` | `rmm` | Admin PIN / RBAC | Escrow |
| `POST` | `/api/v59/macos/filevault/reveal` | `rmm` | Admin PIN / RBAC | Reveal |

## `lannoc_rmm_ops_routes` (34)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/list` | `rmm` | Sign-in (if login gate on) | List |
| `GET` | `/api/v56/rmm-agent/ops/admin-drift` | `rmm` | Sign-in (if login gate on) | Admin drift |
| `GET` | `/api/v56/rmm-agent/ops/logs` | `rmm` | Sign-in (if login gate on) | Log snapshot |
| `GET` | `/api/v56/rmm-agent/ops/processes` | `rmm` | Sign-in (if login gate on) | Processes |
| `GET` | `/api/v56/rmm-agent/ops/registry` | `rmm` | Sign-in (if login gate on) | Registry snapshot |
| `GET` | `/api/v56/rmm-agent/ops/security-ops` | `rmm` | Sign-in (if login gate on) | Security ops |
| `GET` | `/api/v56/rmm-agent/session-log` | `rmm` | Sign-in (if login gate on) | Session log |
| `GET` | `/api/v56/rmm-agent/session-log/entry` | `rmm` | Sign-in (if login gate on) | Session log entry |
| `POST` | `/api/v56/rmm-agent/apps/auto-update` | `patching` | Admin PIN / RBAC | App auto update |
| `POST` | `/api/v56/rmm-agent/apps/uninstall` | `rmm` | Admin PIN / RBAC | App uninstall |
| `POST` | `/api/v56/rmm-agent/force-update` | `rmm` | Admin PIN / RBAC | Force update |
| `POST` | `/api/v56/rmm-agent/location` | `rmm` | Admin PIN / RBAC | Location |
| `POST` | `/api/v56/rmm-agent/ops/account-action` | `rmm` | Admin PIN / RBAC | Account action |
| `POST` | `/api/v56/rmm-agent/ops/action` | `rmm` | Admin PIN / RBAC | Process action |
| `POST` | `/api/v56/rmm-agent/ops/canary-deploy` | `rmm` | Admin PIN / RBAC | Canary deploy |
| `POST` | `/api/v56/rmm-agent/ops/containers` | `rmm` | Admin PIN / RBAC | Containers |
| `POST` | `/api/v56/rmm-agent/ops/escrow-key` | `rmm` | Admin PIN / RBAC | Escrow key |
| `POST` | `/api/v56/rmm-agent/ops/fim-accept` | `rmm` | Admin PIN / RBAC | Fim accept |
| `POST` | `/api/v56/rmm-agent/ops/fim-paths` | `rmm` | Admin PIN / RBAC | Fim paths |
| `POST` | `/api/v56/rmm-agent/ops/fim-scan` | `rmm` | Admin PIN / RBAC | Fim scan |
| `POST` | `/api/v56/rmm-agent/ops/identify` | `rmm` | Admin PIN / RBAC | Identify |
| `POST` | `/api/v56/rmm-agent/ops/inventory` | `rmm` | Admin PIN / RBAC | Inventory |
| `POST` | `/api/v56/rmm-agent/ops/isolate` | `rmm` | Admin PIN / RBAC | Isolate |
| `POST` | `/api/v56/rmm-agent/ops/logs` | `rmm` | Admin PIN / RBAC | Log tail |
| `POST` | `/api/v56/rmm-agent/ops/logs/explain` | `rmm` | Admin PIN / RBAC | Log explain |
| `POST` | `/api/v56/rmm-agent/ops/processes` | `rmm` | Admin PIN / RBAC | Collect processes |
| `POST` | `/api/v56/rmm-agent/ops/registry` | `rmm` | Admin PIN / RBAC | Registry |
| `POST` | `/api/v56/rmm-agent/ops/report-now` | `rmm` | Admin PIN / RBAC | Report now |
| `POST` | `/api/v56/rmm-agent/ops/safe-mode` | `rmm` | Admin PIN / RBAC | Safe mode |
| `POST` | `/api/v56/rmm-agent/ops/services` | `rmm` | Admin PIN / RBAC | Service op |
| `POST` | `/api/v56/rmm-agent/ops/wol` | `rmm` | Admin PIN / RBAC | Wol |
| `POST` | `/api/v56/rmm-agent/services/callback` | `rmm` | Own token / webhook | Services callback |
| `POST` | `/api/v56/rmm-agent/services/watchlist` | `rmm` | Admin PIN / RBAC | Service watchlist |
| `POST` | `/api/v56/rmm-agent/session-log/summarize` | `rmm` | Admin PIN / RBAC | Session summarize |

## `lannoc_rmm_probe_mode` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/probe-discoveries` | `rmm` | Sign-in (if login gate on) | Discoveries |
| `GET` | `/api/v59/probe-guide` | `rmm` | Sign-in (if login gate on) | Guide |
| `POST` | `/api/v59/agent-probe/ingest` | `rmm` | Admin PIN / RBAC | Ingest |
| `POST` | `/api/v59/agent-probe/toggle` | `rmm` | Admin PIN / RBAC | Toggle |

## `lannoc_rmm_remote_files` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v59/files/download` | `rmm` | Admin PIN / RBAC | Download |
| `POST` | `/api/v59/files/list` | `rmm` | Admin PIN / RBAC | List |
| `POST` | `/api/v59/files/upload` | `rmm` | Admin PIN / RBAC | Upload |

## `lannoc_rmm_session_routes` (29)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/fs/status` | `rmm` | Sign-in (if login gate on) | Fs status |
| `GET` | `/api/v56/rmm-agent/pty/poll` | `rmm` | Sign-in (if login gate on) | Pty poll |
| `GET` | `/api/v56/rmm-agent/pty/ws` | `rmm` | Sign-in (if login gate on) | Pty ws |
| `GET` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | Public / own token | Rd agent chat |
| `GET` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | Sign-in (if login gate on) | Rd chat |
| `GET` | `/api/v56/rmm-agent/rd/poll` | `remote_desktop` | Sign-in (if login gate on) | Rd poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | Public / own token | Rd rtc agent poll |
| `GET` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | Sign-in (if login gate on) | Rd rtc poll |
| `GET` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | Sign-in (if login gate on) | Rd webrtc config |
| `GET` | `/api/v56/rmm-agent/rd/ws` | `remote_desktop` | Sign-in (if login gate on) | Rd ws |
| `POST` | `/api/v56/rmm-agent/fs/agent-sync` | `rmm` | Own token / webhook | Handler |
| `POST` | `/api/v56/rmm-agent/fs/request` | `rmm` | Admin PIN / RBAC | Fs request |
| `POST` | `/api/v56/rmm-agent/fs/start` | `rmm` | Admin PIN / RBAC | Fs start |
| `POST` | `/api/v56/rmm-agent/fs/stop` | `rmm` | Admin PIN / RBAC | Fs stop |
| `POST` | `/api/v56/rmm-agent/pty/agent-sync` | `rmm` | Own token / webhook | Handler |
| `POST` | `/api/v56/rmm-agent/pty/input` | `rmm` | Admin PIN / RBAC | Pty input |
| `POST` | `/api/v56/rmm-agent/pty/install-python` | `rmm` | Admin PIN / RBAC | Pty install python |
| `POST` | `/api/v56/rmm-agent/pty/start` | `rmm` | Admin PIN / RBAC | Pty start |
| `POST` | `/api/v56/rmm-agent/pty/stop` | `rmm` | Admin PIN / RBAC | Pty stop |
| `POST` | `/api/v56/rmm-agent/rd/agent-chat` | `remote_desktop` | Own token / webhook | Rd agent chat send |
| `POST` | `/api/v56/rmm-agent/rd/agent-sync` | `remote_desktop` | Own token / webhook | Handler |
| `POST` | `/api/v56/rmm-agent/rd/chat` | `remote_desktop` | Admin PIN / RBAC | Rd chat send |
| `POST` | `/api/v56/rmm-agent/rd/consent` | `remote_desktop` | Admin PIN / RBAC | Rd consent |
| `POST` | `/api/v56/rmm-agent/rd/input` | `remote_desktop` | Admin PIN / RBAC | Rd input |
| `POST` | `/api/v56/rmm-agent/rd/rtc/agent-signal` | `remote_desktop` | Own token / webhook | Rd rtc agent signal |
| `POST` | `/api/v56/rmm-agent/rd/rtc/signal` | `remote_desktop` | Admin PIN / RBAC | Rd rtc signal |
| `POST` | `/api/v56/rmm-agent/rd/start` | `remote_desktop` | Admin PIN / RBAC | Rd start |
| `POST` | `/api/v56/rmm-agent/rd/stop` | `remote_desktop` | Admin PIN / RBAC | Rd stop |
| `POST` | `/api/v56/rmm-agent/rd/webrtc-config` | `remote_desktop` | Admin PIN / RBAC | Rd webrtc config save |

## `lannoc_rmm_step_up_routes` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/rmm-agent/my-roles` | `rmm` | Sign-in (if login gate on) | My roles |
| `GET` | `/api/v56/rmm-agent/step-up/methods` | `rmm` | Sign-in (if login gate on) | Methods |
| `GET` | `/api/v56/rmm-agent/step-up/sso-result` | `rmm` | Sign-in (if login gate on) | Sso result |
| `POST` | `/api/v56/rmm-agent/step-up` | `rmm` | Admin PIN / RBAC | Step up |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-start` | `rmm` | Admin PIN / RBAC | Passkey start |
| `POST` | `/api/v56/rmm-agent/step-up/passkey-verify` | `rmm` | Admin PIN / RBAC | Passkey verify |
| `POST` | `/api/v56/rmm-agent/step-up/sso-start` | `rmm` | Admin PIN / RBAC | Sso start |

## `lannoc_rmm_usb_guard` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/usb/policy` | `rmm` | Sign-in (if login gate on) | Policy |
| `POST` | `/api/v59/agent/role` | `rmm` | Admin PIN / RBAC | Role |
| `POST` | `/api/v59/usb/event` | `rmm` | Admin PIN / RBAC | Event |
| `POST` | `/api/v59/usb/policy` | `rmm` | Admin PIN / RBAC | Apply |

## `lannoc_rogue_mac` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/rogue` | `audit` | Sign-in (if login gate on) | Get |
| `POST` | `/api/noc/rogue` | `audit` | Admin PIN / RBAC | Post |

## `lannoc_routing_tunnels` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v39/routing-tunnels` | `always` | Sign-in (if login gate on) | Routing tunnels |

## `lannoc_runbook_wiki` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/wiki` | `rmm` | Sign-in (if login gate on) | List |
| `POST` | `/api/v60/wiki/delete` | `rmm` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v60/wiki/reveal` | `rmm` | Admin PIN / RBAC | Reveal |
| `POST` | `/api/v60/wiki/save` | `rmm` | Admin PIN / RBAC | Save |

## `lannoc_saved_views` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/saved-views` | `always` | Sign-in (if login gate on) | Views get |
| `POST` | `/api/noc/saved-views` | `always` | Admin PIN / RBAC | Views save |

## `lannoc_scheduled_reports` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v57/reports/schedules` | `always` | Sign-in (if login gate on) | Report schedules list |
| `POST` | `/api/v57/reports/generate` | `always` | Admin PIN / RBAC | Reports generate |
| `POST` | `/api/v57/reports/schedules/delete` | `always` | Admin PIN / RBAC | Report schedules delete |
| `POST` | `/api/v57/reports/schedules/run` | `always` | Admin PIN / RBAC | Report schedules run |
| `POST` | `/api/v57/reports/schedules/save` | `always` | Admin PIN / RBAC | Report schedules save |

## `lannoc_secret_refs` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v43/secrets/config` | `always` | Sign-in (if login gate on) | Secrets config get |
| `POST` | `/api/v43/secrets/config` | `always` | Admin PIN / RBAC | Secrets config post |
| `POST` | `/api/v43/secrets/test` | `always` | Admin PIN / RBAC | Secrets test |

## `lannoc_self_healing` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v40/self-heal` | `always` | Sign-in (if login gate on) | Self heal get |
| `POST` | `/api/v40/self-heal` | `always` | Admin PIN / RBAC | Self heal post |
| `POST` | `/api/v40/self-heal/delete` | `always` | Admin PIN / RBAC | Self heal delete |
| `POST` | `/api/v40/self-heal/run` | `always` | Admin PIN / RBAC | Self heal run |

## `lannoc_self_update` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v25/update-check` | `always` | Sign-in (if login gate on) | Whats new |
| `GET` | `/api/v39/update/check` | `always` | Sign-in (if login gate on) | Check |
| `GET` | `/api/v39/update/config` | `always` | Sign-in (if login gate on) | Config |
| `POST` | `/api/v39/update/apply` | `always` | Admin PIN / RBAC | Apply |
| `POST` | `/api/v39/update/config` | `always` | Admin PIN / RBAC | Config save |

## `lannoc_services` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/service-check` | `always` | Admin PIN / RBAC | Service check |

## `lannoc_session_replays` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/replays` | `always` | Sign-in (if login gate on) | List |
| `GET` | `/api/v63/replays/*` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/v63/replays/record` | `always` | Admin PIN / RBAC | Record |

## `lannoc_settings_routes` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/settings` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/settings` | `always` | Admin PIN / RBAC | Save |

## `lannoc_shutdown_seq` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/shutdown-seqs` | `flows` | Sign-in (if login gate on) | List |
| `POST` | `/api/v45/shutdown-seqs` | `flows` | Admin PIN / RBAC | Save |
| `POST` | `/api/v45/shutdown-seqs/delete` | `flows` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v45/shutdown-seqs/run` | `flows` | Admin PIN / RBAC | Run |

## `lannoc_site_agents` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/agent/download` | `always` | Sign-in (if login gate on) | Agent download |
| `GET` | `/api/v38/agents` | `always` | Sign-in (if login gate on) | Agents list |
| `POST` | `/api/v38/agent/report` | `always` | Own token / webhook | The hosts a remote site agent has found (API key, the Admin PIN session, or a user who may change the map). |

## `lannoc_sites` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v76/sites` | `always` | Sign-in (if login gate on) | Sites |

## `lannoc_smart_home_routes` (21)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/dirigera/status` | `iot` | Sign-in (if login gate on) | Dirigera status |
| `GET` | `/api/ha/status` | `iot` | Sign-in (if login gate on) | Ha status |
| `GET` | `/api/hue/status` | `iot` | Sign-in (if login gate on) | Hue status |
| `POST` | `/api/dirigera/clear-nodes` | `iot` | Admin PIN / RBAC | Dirigera clear nodes |
| `POST` | `/api/dirigera/pair/complete` | `iot` | Admin PIN / RBAC | Dirigera pair complete |
| `POST` | `/api/dirigera/pair/start` | `iot` | Admin PIN / RBAC | Dirigera pair start |
| `POST` | `/api/dirigera/sync` | `iot` | Admin PIN / RBAC | Dirigera sync |
| `POST` | `/api/dirigera/test` | `iot` | Admin PIN / RBAC | Dirigera test |
| `POST` | `/api/ha/clear-nodes` | `iot` | Admin PIN / RBAC | Ha clear nodes |
| `POST` | `/api/ha/mdns-discover` | `iot` | Admin PIN / RBAC | Ha mdns |
| `POST` | `/api/ha/publish-sensors` | `iot` | Admin PIN / RBAC | Ha publish sensors |
| `POST` | `/api/ha/sync` | `iot` | Admin PIN / RBAC | Ha sync |
| `POST` | `/api/ha/test` | `iot` | Admin PIN / RBAC | Ha test |
| `POST` | `/api/homey/clear-nodes` | `iot` | Admin PIN / RBAC | Homey clear nodes |
| `POST` | `/api/homey/sync` | `iot` | Admin PIN / RBAC | Homey sync |
| `POST` | `/api/homey/test` | `iot` | Admin PIN / RBAC | Homey test |
| `POST` | `/api/hue/clear-nodes` | `iot` | Admin PIN / RBAC | Hue clear nodes |
| `POST` | `/api/hue/discover` | `iot` | Admin PIN / RBAC | Hue discover |
| `POST` | `/api/hue/pair` | `iot` | Admin PIN / RBAC | Hue pair |
| `POST` | `/api/hue/sync` | `iot` | Admin PIN / RBAC | Hue sync |
| `POST` | `/api/hue/test` | `iot` | Admin PIN / RBAC | Hue test |

## `lannoc_snmp_bandwidth` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/noc/snmp-bandwidth` | `stats` | Admin PIN / RBAC | Post |

## `lannoc_snmp_trap_receiver` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v59/traps` | `audit` | Sign-in (if login gate on) | Status |
| `POST` | `/api/v59/traps/control` | `audit` | Admin PIN / RBAC | Control |
| `POST` | `/api/v59/traps/test` | `audit` | Admin PIN / RBAC | Test |

## `lannoc_split_dns` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/v40/dns-studio` | `always` | Admin PIN / RBAC | Dns studio |

## `lannoc_spot_price` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/spot-price` | `iot` | Sign-in (if login gate on) | Spot price |
| `GET` | `/api/v49/spot-price/config` | `iot` | Sign-in (if login gate on) | Spot config get |
| `POST` | `/api/v49/spot-price/config` | `iot` | Admin PIN / RBAC | Spot config save |

## `lannoc_ssdp_discovery` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/discover-services` | `always` | Admin PIN / RBAC | Discover |

## `lannoc_ssh_keys` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/ssh-keys` | `always` | Sign-in (if login gate on) | Ssh keys get |
| `POST` | `/api/v41/ssh-keys/delete` | `always` | Admin PIN / RBAC | Ssh keys delete |
| `POST` | `/api/v41/ssh-keys/generate` | `always` | Admin PIN / RBAC | Ssh keys generate |
| `POST` | `/api/v41/ssh-keys/import` | `always` | Admin PIN / RBAC | Ssh keys import |

## `lannoc_sso` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v35/oidc/callback` | `always` | Public / own token | Oidc callback |
| `GET` | `/api/v35/oidc/config` | `always` | Public / own token | Oidc config get |
| `GET` | `/api/v35/oidc/login` | `always` | Public / own token | Oidc login |
| `POST` | `/api/v35/oidc/config` | `always` | Admin PIN / RBAC | Oidc config post |

## `lannoc_stale_addresses` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/stale` | `always` | Sign-in (if login gate on) | Stale |

## `lannoc_standby_servers` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v57/ha/config` | `always` | Sign-in (if login gate on) | Ha config get |
| `POST` | `/api/v57/ha/config` | `always` | Admin PIN / RBAC | Ha config save |
| `POST` | `/api/v57/ha/probe` | `always` | Admin PIN / RBAC | Ha probe |

## `lannoc_status_page` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v39/status-page/config` | `always` | Sign-in (if login gate on) | Status config get |
| `POST` | `/api/v39/status-page/config` | `always` | Admin PIN / RBAC | Status config post |

## `lannoc_status_pages` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v57/status-pages` | `services_view` | Sign-in (if login gate on) | Status pages list |
| `GET` | `/api/v57/status-pages/*` | `always` | Public / own token | No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password). |
| `POST` | `/api/v57/status-pages/delete` | `services_view` | Admin PIN / RBAC | Status pages delete |
| `POST` | `/api/v57/status-pages/save` | `services_view` | Admin PIN / RBAC | Status pages save |

## `lannoc_stepup_policy` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v60/stepup/challenge` | `rmm` | Sign-in (if login gate on) | Challenge |
| `GET` | `/api/v60/stepup/policy` | `rmm` | Sign-in (if login gate on) | Policy |
| `POST` | `/api/v60/stepup/passkeys/delete` | `rmm` | Admin PIN / RBAC | Delete |
| `POST` | `/api/v60/stepup/passkeys/register` | `rmm` | Admin PIN / RBAC | Register |
| `POST` | `/api/v60/stepup/policy` | `rmm` | Admin PIN / RBAC | Policy save |

## `lannoc_subnet_planner` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/ipam/calc` | `always` | Sign-in (if login gate on) | Calc |
| `POST` | `/api/v40/cidr/plan` | `always` | Sign-in / role permission | Cidr plan |

## `lannoc_switch_port_notes` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v52/switch/capabilities` | `ops_radars` | Sign-in (if login gate on) | Switch capabilities |
| `GET` | `/api/v52/switch/port-actions` | `ops_radars` | Sign-in (if login gate on) | Switch actions list |
| `POST` | `/api/v52/switch/port-action` | `ops_radars` | Admin PIN / RBAC | Switch action exec |

## `lannoc_syslog_rules` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v50/syslog-rules` | `always` | Sign-in (if login gate on) | Get |
| `POST` | `/api/v50/syslog-rules` | `always` | Admin PIN / RBAC | Post |

## `lannoc_syslog_traps` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/syslog` | `always` | Sign-in (if login gate on) | Syslog get |
| `POST` | `/api/noc/syslog` | `always` | Admin PIN / RBAC | Syslog post |

## `lannoc_threat_radar` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/security/threat-radar` | `audit` | Sign-in (if login gate on) | State |
| `POST` | `/api/security/threat-radar/refresh` | `audit` | Admin PIN / RBAC | Refresh |
| `POST` | `/api/security/threat-radar/scan` | `audit` | Admin PIN / RBAC | Scan |

## `lannoc_tickets` (6)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v57/tickets` | `psa_billing` | Sign-in (if login gate on) | Tickets list |
| `POST` | `/api/v57/tickets/create` | `psa_billing` | Admin PIN / RBAC | Tickets create |
| `POST` | `/api/v57/tickets/delete` | `psa_billing` | Admin PIN / RBAC | Tickets delete |
| `POST` | `/api/v57/tickets/psa-config` | `psa_billing` | Admin PIN / RBAC | Tickets psa config |
| `POST` | `/api/v57/tickets/update` | `psa_billing` | Admin PIN / RBAC | Tickets update |
| `POST` | `/api/v57/tickets/webhook-inbound` | `always` | Own token / webhook | Tickets from a helpdesk system: no sign-in, but the inbound secret of the PSA settings. |

## `lannoc_time_travel` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v42/timetravel` | `ops_radars` | Sign-in (if login gate on) | Timetravel |
| `GET` | `/api/v60/timemachine/diff` | `ops_radars` | Sign-in (if login gate on) | Diff |
| `GET` | `/api/v60/timemachine/snapshots` | `ops_radars` | Sign-in (if login gate on) | Snapshots |
| `POST` | `/api/v60/timemachine/snapshot` | `ops_radars` | Admin PIN / RBAC | Snapshot |

## `lannoc_tls` (7)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/tls/status` | `always` | Sign-in (if login gate on) | Status |
| `POST` | `/api/tls/clear` | `always` | Admin PIN / RBAC | Clear |
| `POST` | `/api/tls/config` | `always` | Admin PIN / RBAC | Config |
| `POST` | `/api/tls/import` | `always` | Admin PIN / RBAC | Import |
| `POST` | `/api/tls/letsencrypt/issue` | `always` | Admin PIN / RBAC | Letsencrypt issue |
| `POST` | `/api/tls/preflight` | `always` | Admin PIN / RBAC | Preflight |
| `POST` | `/api/tls/self-signed` | `always` | Admin PIN / RBAC | Self signed |

## `lannoc_tls_radar` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v56/tls-radar` | `ops_radars` | Sign-in (if login gate on) | List |
| `POST` | `/api/v56/tls-radar/scan` | `ops_radars` | Admin PIN / RBAC | Scan |
| `POST` | `/api/v56/tls-radar/targets/add` | `ops_radars` | Admin PIN / RBAC | Add |
| `POST` | `/api/v56/tls-radar/targets/delete` | `ops_radars` | Admin PIN / RBAC | Delete |

## `lannoc_totp` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v37/totp/status` | `always` | Sign-in (if login gate on) | Totp status |
| `POST` | `/api/v37/totp/disable` | `always` | Sign-in / role permission | Totp disable |
| `POST` | `/api/v37/totp/enable` | `always` | Sign-in / role permission | Totp enable |
| `POST` | `/api/v37/totp/setup` | `always` | Sign-in / role permission | Totp setup |

## `lannoc_truenas_pools` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v29/truenas-pools` | `always` | Sign-in (if login gate on) | Truenas pools |

## `lannoc_ui_visibility` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v57/ui-visibility` | `always` | Sign-in (if login gate on) | Ui vis get |
| `POST` | `/api/v57/ui-visibility` | `always` | Admin PIN / RBAC | Ui vis save |

## `lannoc_ups` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/noc/ups-mappings` | `always` | Sign-in (if login gate on) | Mappings get |
| `POST` | `/api/noc/ups-mappings` | `always` | Admin PIN / RBAC | Mappings save |
| `POST` | `/api/noc/ups-probe` | `always` | Admin PIN / RBAC | Probe |
| `POST` | `/api/ups-status` | `always` | Admin PIN / RBAC | Nut status |

## `lannoc_uptime_kuma` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v39/uptime-kuma` | `always` | Sign-in (if login gate on) | Uptime kuma |

## `lannoc_vendor_clients` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/noc/vendor-probe` | `always` | Admin PIN / RBAC | Vendor probe |

## `lannoc_vlan_audit` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v25/vlan-audit` | `always` | Sign-in (if login gate on) | Vlan audit |

## `lannoc_vpn_mesh` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v35/vpn-mesh/config` | `always` | Sign-in (if login gate on) | Vpn mesh config get |
| `POST` | `/api/v25/vpn/config` | `always` | Admin PIN / RBAC | Vpn overlay save |
| `POST` | `/api/v35/vpn-mesh/config` | `always` | Admin PIN / RBAC | Vpn mesh config post |

## `lannoc_vpn_peers` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v25/vpn` | `always` | Sign-in (if login gate on) | Overlay |
| `GET` | `/api/v35/vpn-mesh` | `always` | Sign-in (if login gate on) | Mesh |
| `GET` | `/api/vpn-inventory` | `always` | Sign-in (if login gate on) | The VPN peers of this server matched to map devices, and the site-to-site tunnels drawn on the map. |
| `POST` | `/api/vpn-peers` | `always` | Sign-in / role permission | Local peers |

## `lannoc_wake_on_lan` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v41/boot-seq` | `always` | Sign-in (if login gate on) | Boot seq get |
| `POST` | `/api/v41/boot-seq` | `always` | Admin PIN / RBAC | Boot seq post |
| `POST` | `/api/v41/boot-seq/delete` | `always` | Admin PIN / RBAC | Boot seq delete |
| `POST` | `/api/v41/boot-seq/run` | `always` | Admin PIN / RBAC | Boot seq run |
| `POST` | `/api/v41/wol/send` | `always` | Admin PIN / RBAC | Wol send |

## `lannoc_wake_schedules` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v24/wol-automation` | `always` | Sign-in (if login gate on) | Wol get |
| `POST` | `/api/v24/wol-automation` | `always` | Admin PIN / RBAC | Wol post |
| `POST` | `/api/v24/wol-automation/wake-group` | `always` | Admin PIN / RBAC | Wake group |

## `lannoc_wan_latency` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/wan-latency` | `always` | Sign-in (if login gate on) | Status |

## `lannoc_wan_speedtest` (11)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v42/speedtest` | `always` | Sign-in (if login gate on) | Get |
| `GET` | `/api/v56/wan-speedtest` | `always` | Sign-in (if login gate on) | Wan status |
| `GET` | `/api/v62/bufferbloat/history` | `always` | Sign-in (if login gate on) | Bufferbloat history |
| `POST` | `/api/isp-speedtest` | `always` | Admin PIN / RBAC | Isp speedtest |
| `POST` | `/api/speedtest-tracker/sync` | `always` | Admin PIN / RBAC | Tracker sync |
| `POST` | `/api/speedtest-tracker/test` | `always` | Admin PIN / RBAC | Tracker test |
| `POST` | `/api/v42/speedtest/run` | `always` | Admin PIN / RBAC | Run |
| `POST` | `/api/v56/wan-speedtest/clear` | `always` | Admin PIN / RBAC | Wan clear |
| `POST` | `/api/v56/wan-speedtest/config` | `always` | Admin PIN / RBAC | Wan config |
| `POST` | `/api/v56/wan-speedtest/run` | `always` | Admin PIN / RBAC | Wan run |
| `POST` | `/api/v62/bufferbloat/record` | `always` | Admin PIN / RBAC | Bufferbloat record |

## `lannoc_wan_trace` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v62/wan-trace/last` | `always` | Sign-in (if login gate on) | Last |
| `POST` | `/api/v62/wan-trace/run` | `always` | Admin PIN / RBAC | Run |

## `lannoc_warroom` (8)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v53/warroom` | `psa_billing` | Sign-in (if login gate on) | Warroom get |
| `GET` | `/api/v53/warroom/plug-links` | `psa_billing` | Sign-in (if login gate on) | Warroom plug links get |
| `POST` | `/api/v53/warroom/incident` | `psa_billing` | Admin PIN / RBAC | Warroom incident |
| `POST` | `/api/v53/warroom/lock` | `psa_billing` | Admin PIN / RBAC | Warroom lock |
| `POST` | `/api/v53/warroom/note` | `psa_billing` | Admin PIN / RBAC | Warroom note |
| `POST` | `/api/v53/warroom/note/delete` | `psa_billing` | Admin PIN / RBAC | Warroom note delete |
| `POST` | `/api/v53/warroom/plug-links` | `psa_billing` | Admin PIN / RBAC | Warroom plug links post |
| `POST` | `/api/v53/warroom/unlock` | `psa_billing` | Admin PIN / RBAC | Warroom unlock |

## `lannoc_warroom_report` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v63/warroom/postmortem` | `always` | Sign-in (if login gate on) | Postmortem |

## `lannoc_watchdogs` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v45/watchdogs` | `services_view` | Sign-in (if login gate on) | Watchdogs list |
| `POST` | `/api/v45/watchdogs` | `services_view` | Admin PIN / RBAC | Watchdogs save |
| `POST` | `/api/v45/watchdogs/delete` | `services_view` | Admin PIN / RBAC | Watchdogs delete |
| `POST` | `/api/v45/watchdogs/run` | `services_view` | Admin PIN / RBAC | Watchdogs run |

## `lannoc_wifi_radar` (1)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v49/wifi-radar` | `map` | Sign-in (if login gate on) | Wifi radar |

## `nebula_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/nebula/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/nebula/test` | `always` | Admin PIN / RBAC | Test |

## `nokia_client` (5)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v24/nokia` | `always` | Sign-in (if login gate on) | Config |
| `GET` | `/api/v24/nokia/services` | `always` | Sign-in (if login gate on) | Services |
| `POST` | `/api/v24/nokia/save` | `always` | Admin PIN / RBAC | Save |
| `POST` | `/api/v24/nokia/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/v24/nokia/test` | `always` | Admin PIN / RBAC | Test |

## `rmm_client` (3)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v30/rmm` | `always` | Sign-in (if login gate on) | Rmm |
| `GET` | `/api/v30/rmm/config` | `always` | Sign-in (if login gate on) | Rmm config get |
| `POST` | `/api/v30/rmm/config` | `always` | Admin PIN / RBAC | Rmm config |

## `router_fw_client` (4)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/v38/fw/config` | `always` | Sign-in (if login gate on) | Fw config get |
| `GET` | `/api/v38/fw/status` | `always` | Sign-in (if login gate on) | Fw status |
| `POST` | `/api/v38/fw/config` | `always` | Admin PIN / RBAC | Fw config post |
| `POST` | `/api/v38/fw/test` | `always` | Admin PIN / RBAC | Fw test |

## `routeros_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/routeros/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/routeros/test` | `always` | Admin PIN / RBAC | Test |

## `sagemcom_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/sagemcom/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/sagemcom/test` | `always` | Admin PIN / RBAC | Test |

## `serve_map` (10)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/*` | `always` | Sign-in (if login gate on) | Read  |
| `GET` | `/api/v52/msp/probe*` | `always` | Sign-in (if login gate on) | Read msp probe* |
| `GET` | `/api/v52/probe*` | `always` | Sign-in (if login gate on) | Read probe* |
| `GET` | `/api/v56/rmm-agent/*` | `always` | Sign-in (if login gate on) | Read rmm agent |
| `POST` | `/api/*` | `always` | Sign-in / role permission | Update / trigger  |
| `POST` | `/api/v30/ansible*` | `always` | Sign-in / role permission | Update / trigger ansible* |
| `POST` | `/api/v34/business/groups*` | `always` | Admin PIN / RBAC | Update / trigger business groups* |
| `POST` | `/api/v34/business/sessions*` | `always` | Sign-in / role permission | Update / trigger business sessions* |
| `POST` | `/api/v34/business/users*` | `always` | Admin PIN / RBAC | Update / trigger business users* |
| `POST` | `/api/v56/rmm-agent/*` | `always` | Sign-in / role permission | Update / trigger rmm agent |

## `snmp_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/snmp/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/snmp/test` | `always` | Admin PIN / RBAC | Test |

## `ssh_host_keys` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `GET` | `/api/ssh/known-devices` | `always` | Sign-in (if login gate on) | Known |
| `POST` | `/api/ssh/known-devices/forget` | `always` | Admin PIN / RBAC | Forget |

## `swos_client` (2)

| Method | Path | Module | Auth | Description |
|---|---|---|---|---|
| `POST` | `/api/swos/sync` | `always` | Admin PIN / RBAC | Sync |
| `POST` | `/api/swos/test` | `always` | Admin PIN / RBAC | Test |
