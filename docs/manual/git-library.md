# Git-backed library of flows and rules

Subscribe to one or more public or private Git repositories containing reusable automation flows, configuration compliance rules, and custom ComStore definitions, preview what is inside, and import them into Z9 after a Step-Up confirmation.

## Where in the UI

- *Settings → Automation & Power → Git-Backed Library (Flows & Rules)*

## Repository layout

Place JSON files in any of these folders inside your Git repository:

- `flows/*.json` — automation flows (`id`, `name`, `nodes`, `edges`). Newly imported flows always start **disabled** so a remote repository cannot activate live automation without your review.
- `rules/*.json` — configuration compliance rules (`id`, `name`, `required_lines`, `forbidden_lines`, `device_types`).
- `comstore/*.json` — custom ComStore software/component items (`id`, `name`, `kind`, `os`, package/script fields).

## What it does

- **Private repositories**: optional access tokens are encrypted at rest with `.z9_secrets.key`, redacted on read, and passed to `git clone` via `http.extraHeader` (never written into `.git/config` or logs).
- **Preview & Sync**: **Preview** clones shallowly and reports the commit hash and counts without changing Z9. **Sync Now** requires a fresh Step-Up confirmation, imports/updates items idempotently, and records the sync in the compliance audit chain.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Repository subscriptions, encrypted tokens, and imported ComStore items | `git_library_v1.json` |
| Imported automation flows | `settings.json` (`v41Flows`) |
| Imported compliance rules | `config_compliance_v29.json` |
| Sync audit events | `compliance_audit_chain.jsonl` |

## What is not supported

- Requires the `git` binary on the Z9 server `PATH`.
- Sync runs on demand (no automatic background polling timer yet).
