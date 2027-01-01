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

- **Scheduled sync**: set the hours between two syncs (1 to 168, or 0 for only by hand) when you add the repository. New and changed flows are switched off here too, until you have looked at them.
- **Changed software waits**: a scheduled sync takes over new ComStore software, but not software that changed, because a policy would install it or run its script on every endpoint. The card names it, and *Sync Now* takes it over.
- **A repository that doesn't answer** is tried again after an hour.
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

## Program files

- `modules/automation/z9_git_library.py`: Flows and compliance rules from Git repositories
