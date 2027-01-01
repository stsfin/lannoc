# Change log and change feed

Write down the changes you plan and make, and see what Z9 noticed on the network by itself.

## Where in the UI

- *Audit → Change-Request / ITIL Log*
- *Audit → Network Change Feed (30d)*

## Change log

- Type what you changed, add the name of the device, choose the state, and press **＋**. The states are *Completed*, *Planned*, *In Progress* and *Rolled Back*.
- Each entry gets a number such as `CHG-1A2B3C` and the time.
- After 🗺 are a short code and the number of devices on the map at that time. Two entries with the same code were made while the devices on the map were exactly the same.
- Changes that you make to a switch port in the [switch front panel](switch-faceplate.md) are added by themselves.
- The card shows the newest 20. [Search All](omni-search.md) finds entries too.

## Change feed

- Shows events such as devices that went offline or came back, and new devices.
- Type a word and press Enter to filter. The filter looks at the kind of event, the name of the device and the text.
- There are 10 events on a page. **Show All** puts them on one page.
- 🔄 reads the list again.

## Where it is kept

| What | File in the data folder |
|---|---|
| Change log, newest 200 | `v46_changes.json` |
| Events, newest 250 | `history.json` |

## Who can use it

Everyone who sees *Audit*. Only an administrator can add or delete entries in the change log. Events in the feed can't be deleted.

## What is not supported

- In a busy network 250 events can be less than 30 days.
- An entry can't be edited in the card. To change its state, delete it and add it again.
- There is no approval step. The short code is not a backup: to see or restore an older map, use [Topology time travel](time-travel.md).

## Program files

- `modules/map/z9_change_log.py`: The change log: planned and made changes, each with the size of the map at that time
- `modules/map/z9_change_feed.py`: The change feed: what happened on the network, from the history and the logs in one list
- `modules/map/z9_device_history.py`: What changed on each device: name, addresses, ports and place
