# Flows and rules from a Git repository

Reads flows and compliance rules from Git repositories, your own or somebody else's, and keeps them up to date when you ask for it.

## Where in the UI

- *Settings → Automation & Power → Git-Backed Library (Flows & Rules)*

## The repository

- `flows/*.json`: one flow per file, with `id`, `name`, `nodes` and `edges`.
- `rules/*.json`: one compliance rule per file, with `id`, `name` and `required_lines`, `forbidden_lines` or `regex_forbidden`. `device_types` says which devices it is for.
- `comstore/*.json` (or `software/*.json`): one ComStore app, component, or monitor per file, with `id`, `name`, `kind`, `os`, and `winget`/`apt`/`brew` or `script`. Built-in ComStore IDs are never overwritten.
- Up to 100 files per folder, each up to 512 KB. Links in the repository are not followed.

## What it does

- **Scheduled sync**: set an auto-sync interval in hours (`1–168`, `0` = manual only) when adding a repository to sync automatically in the background. New or changed flows are still switched off automatically until reviewed.
- **Preview** reads the repository and says which flows, rules and ComStore packages it would take over. Nothing in Z9 changes.
- **Sync Now** asks for a fresh confirmation, takes them over and writes an entry in the compliance audit log.
- **New flows are switched off.** A flow that changed in the repository is switched off too, even if you had switched it on, until you have looked at it. The card names it.
- **Your own flows and rules stay.** When one has the same ID as something in the repository, it is not replaced, and the card says so.
- What you change in a flow from a repository is replaced by the next sync.
- An access token is saved encrypted and never shown again. It goes to the server in the address, so use `https://` outside your own network.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Repositories with their encrypted tokens | `git_library_v1.json` |
| Flows | `settings.json` (`v41Flows`) |
| Rules | `config_compliance_v29.json` |
| ComStore software | `comstore_v29.json` (`custom_catalog`) |

## What is not supported

- Z9 needs `git` on its server.
- Removing a repository from the list leaves its flows, rules and ComStore packages in Z9.
