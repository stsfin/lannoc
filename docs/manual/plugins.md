# Plugins

Your own Python files that run inside Z9: they can show a card on *Stats*, add a block to the flow builder, or do something when you press *Run*.

## Where in the UI

- *Settings → Automation & Power → Z9 Control Center Plugin SDK*

## How it works

- **Adding one**: put a `.py` file, or a folder with a `plugin.py` in it, into the `plugins` folder of the data directory and press *Hot-Reload*. Files that start with `_` or `.` are left out.
- **Create Sample Plugin** writes `sample_ping_health.py` as a starting point. A file that is already there is not changed.
- **What a plugin can offer**, all optional:

  | Function | When it runs |
  |---|---|
  | `PLUGIN_META` (a dictionary) | Name, version, author and description for the list |
  | `get_stats_card(ctx)` | When the list of plugins is read, for the card on *Stats* |
  | `poll(ctx)` | When you press *Run*, or when a flow runs the plugin without naming a block. Not by itself |
  | `get_flow_blocks()` and `run_flow_block(block_id, params, ctx)` | When a flow runs the plugin block |

- `ctx` holds the data directory, the map and the time.
- **A plugin with an error** is listed with the error and does not stop the others.
- *Disable* keeps the file but does not load it.

## Using modules of Z9

A plugin may import the modules of Z9 itself, for example `from z9_common import read_json`. After v5.38 their names changed from `lannoc_…` to `z9_…`. A plugin that uses an old name still works. Use the new name in new plugins.

These modules can change with every version. Only the functions in the table above are meant for plugins.

## Good to know

- **A plugin can do everything the server can**: read passwords, change files, reach the network. Only use code that you have read. Whoever can write to the `plugins` folder controls the server.
- Only administrators can reload, run or disable plugins, and only they see error messages.
- `get_stats_card()` should answer quickly: the page waits for it.
- The switch *Hide sample* on the card counts for this browser only.

## Where data is stored

- `plugins/` in the data directory: the files.
- `v53_plugins_state.json`: which ones are switched off.

## Program files

- `modules/core/z9_plugins.py`: Loads the Python files of the plugins folder into the server
