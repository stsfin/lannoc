# Microsoft 365 and antivirus services

Shows the users, licences and security alerts of your customers' Microsoft 365 tenants, and the open incidents of SentinelOne, Huntress and Bitdefender GravityZone. Z9 only reads: it changes nothing in these services.

## Where it is

*RMM → Policies & PSA → M365 & EDR*. The module *M365 & EDR* has to be on, under *Settings → Customization & Modules*.

## Microsoft 365

Do this once in each customer's tenant:

1. In the Microsoft Entra admin center, open *App registrations* and make a new registration. It needs no redirect address.
2. Under *API permissions*, add these **application** permissions of Microsoft Graph, and grant admin consent:

   | Permission | What Z9 reads with it |
   |---|---|
   | `User.Read.All` | number of enabled users, without guests |
   | `AuditLog.Read.All` | who can use two-factor sign-in. The tenant also needs Entra ID P1 or P2. |
   | `LicenseAssignment.Read.All` | licences, used and bought |
   | `SecurityAlert.Read.All` | open security alerts, also those of Microsoft Defender |

3. Under *Certificates & secrets*, make a client secret. Note when it expires.
4. In Z9, choose the customer, enter the tenant ID, the application ID and the secret, and press *Save M365 Tenant*. Then press *Sync Now*.

If you leave out a permission, Z9 shows the refusal of Microsoft for that part and still reads the others.

## Antivirus services

One connection for each service, for all customers together. Choose the service, enter address and key, and save.

| Service | Address | Key |
|---|---|---|
| SentinelOne | your console, such as `https://example.sentinelone.net` | an API token whose role may view threats. It expires. |
| Huntress | `https://api.huntress.io` | key and secret with a colon between them: `key:secret` |
| Bitdefender GravityZone | the *Access URL* under *My Account → Control Center API*, up to `/api` | a key with only the *Incidents* API. The licence must include incidents. |

- For Huntress and Bitdefender you can leave the address empty to use the usual one.
- SentinelOne says how sure it is of a threat, not how serious it is. Z9 shows *malicious* as high and *suspicious* as medium.

## When it reads, and alerts

- Every hour, or at once with *Sync Now*. Up to 100 open alerts of each service are shown.
- A new alert with the severity *high* or *critical* goes out over your [alert channels](war-room-alerts-and-reports.md). What is already open at the first reading does not.
- When a service does not answer, the reason is shown above the last good reading.

## Remove a connection

*Remove* deletes the settings, the key and what was read. Delete the app registration or the key at the service too.

## Permissions and storage

- Only administrators change the settings and read at once. A role that is limited to some customers sees only their tenants, and none of the antivirus services, because those cover all customers.
- The settings with the keys are in `z9_phase27_ext.json`, the readings in `cloud_security.json`, both in the data folder. The keys are not encrypted there: protect the data folder and its backups.

## Program files

- `modules/integrations/z9_m365_edr.py`: Microsoft 365 tenants and antivirus services of the customers: users, two-factor sign-in, licences and open alerts
- `modules/integrations/z9_m365_reader.py`: Reads one Microsoft 365 tenant over Microsoft Graph, signed in as an app: users, two-factor sign-in, licences and security alerts
- `modules/integrations/z9_edr_services.py`: The open incidents of the antivirus services SentinelOne, Huntress and Bitdefender GravityZone
