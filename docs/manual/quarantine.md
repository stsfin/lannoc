# Quarantine

A list of devices to keep an eye on. Z9 can also block them on a UniFi controller or a MikroTik router.

## Where in the UI

- *Audit → Quarantine list*
- In flows: the block *Add to quarantine list*

## What it does today

- **List only**: without *Block on router/Wi-Fi*, the device only goes on the list.
- **Preview** says which controllers and routers can block the device. It changes nothing.
- **Block**: with the box ticked, Z9 asks for a fresh confirmation and blocks the device on every UniFi controller and MikroTik router under *Settings → Hardware → Network devices* that can do it.
  - *UniFi* blocks by MAC address. An IP address is enough if the map knows the MAC address.
  - *MikroTik* gets the IPv4 address on the address list `z9-quarantine`.
- **Check**: Z9 then asks the device again. Only what it confirms is shown as *Blocked*. Otherwise the entry says *Listed only* and why.
- **Unblock** also needs a confirmation. If a router doesn't answer, the device stays on the list, so that you can try again.
- **Never blocked**: Z9's own addresses and the network devices in the settings.
- **In flows**: the block only lists the device, and goes on at *fail*, unless its box *Block on router/Wi-Fi* is ticked. A flow asks nobody for a confirmation.

## A rule on the MikroTik router

The address list alone blocks nothing. The router needs a rule that drops it, above the rules that let traffic through. Z9 looks for the rule and says so when it is missing:

```
/ip firewall filter add chain=forward src-address-list=z9-quarantine action=drop place-before=0
```

## Where data is stored

- `v50_quarantine.json` in the data directory
- Who blocked or unblocked what: the compliance audit log

## Limits

- On a MikroTik router, devices of the same network can still reach each other, because that traffic does not pass the rule.
- A device that gets a new IP address is no longer blocked on the MikroTik router.
- IPv6 addresses can't be blocked on a MikroTik router.
- Tested with a synthetic router and controller, not yet with real ones.
