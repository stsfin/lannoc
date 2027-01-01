# Merging duplicate endpoints

*RMM → Endpoints → Merge / Link Endpoints*. For a computer that is in the list twice, for example after Windows was installed again, and for linking an endpoint to a device on the map.

## Merge

1. Pick the **endpoint to keep**. Search by name, IP, MAC, customer or ID.
2. Pick the **duplicate to retire**. Z9 lists possible duplicates at the top: the same host name, MAC address or serial number.
3. Press *Merge / Link* and confirm.

- The kept endpoint takes over the MAC addresses and tags of the other. Serial number, customer, site, notes and custom fields are taken over only where it has none.
- The retired one leaves the list, and Z9 refuses its agent from then on. So Z9 does not let you retire a record that is online while the one to keep is offline: that would cut off the computer itself.

## Link to a device on the map

Pick the endpoint to keep and a device on the map. Devices with the same IP, name or MAC come first. You can merge and link at once.

## Undo

*Earlier merges and links* shows the last 20. *Undo* takes back exactly what the merge added, brings the retired endpoint back and restores the earlier link.

## Permissions and data

- Merging and undoing need the right *Agent admin*, and access to the customers of both endpoints.
- `rmm_merges.json` in the data folder holds the merges. The audit log of RMM names who merged and who undid it.

## Program files

- `modules/rmm/z9_endpoint_merge.py`: Merging a duplicate endpoint into the one to keep, linking an endpoint to a device on the map, and undoing either
- `modules/rmm/z9_rmm_map_links.py`: Which device on the map is which endpoint: suggestions, and confirming them
