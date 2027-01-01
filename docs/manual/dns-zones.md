# DNS zones and Let's Encrypt certificates

The card *Domain & DNS Zones* in *Settings → Security & API* keeps DNS records at your DNS provider and gets certificates from Let's Encrypt without opening a port. Two other programs do the work:

- [DNSControl](https://docs.dnscontrol.org/) (`dnscontrol`) for the records
- [lego](https://go-acme.github.io/lego/) (`lego`) for the certificates

They do not come with Z9. Put them on the server's `PATH`, or in the folder `bin` inside the data folder. The card shows whether they were found. lego 4 and lego 5 both work.

## Records

1. Add your provider under *DNS Providers*.
2. Under *DNS Zones*, enter the domain and choose *Import Zone*. Without `dnscontrol` you can paste a zone file into the field below first.
3. Change the records, look at *Preview Diff*, then *Push Changes*. The push asks for a confirmation.

- Records at the provider that are not in the list are left alone, unless you turn on *Full sync*.
- An import replaces the list that is saved for this domain in Z9. It changes nothing at the provider.
- At Cloudflare, a TTL of 1 means *automatic*, and records keep their proxy setting when they are imported.

## Certificates

1. Under *ACME DNS-01 Certs*, enter the names, an e-mail address and the provider, and accept the Let's Encrypt Subscriber Agreement.
2. Try it with *Staging CA (test mode)* first. Browsers do not trust these certificates.
3. Save it again without the test mode, and choose *Issue / Renew Now*. The real certificate replaces the test one.

- There is one certificate for each first name in the list. Saving the same first name again changes that one.
- Z9 checks twice a day and renews 30 days before the end, for certificates that were issued here. The end is read from the certificate itself.
- If an automatic renewal fails, Z9 sends an alert with the error and how many days remain on the certificate, and another one once renewal works again. An error after a press on the button is shown on the page only.
- Saving, importing or deleting a DNS provider, zone or certificate entry, pushing changes, and issuing or renewing a certificate are recorded in the hash-chained audit log (`compliance_audit_chain.jsonl`) without credentials.
- The files are in `acme/certificates` in the data folder. Z9 does not install them in other programs.

## Providers that need a word

| Provider | What to enter |
|---|---|
| Hetzner | *Hetzner Cloud DNS* for zones in the Hetzner Console. The old one is for the former DNS Console. For the certificates, use lego 5. |
| BIND / RFC 2136 | The name server must allow zone transfers (AXFR) and updates with this TSIG key. Without an algorithm, `hmac-sha256` is used. |
| Google Cloud DNS | The whole JSON file of the service account, or only its private key. |
| Custom | The JSON holds the names that DNSControl expects. For certificates, add the variables of lego to it too, for example `"GANDIV5_PERSONAL_ACCESS_TOKEN": "…"`. |

## Updating from lego 4 to 5

lego 5 keeps its files in another way. Make a copy of the folder `acme` first, then run this on the server and answer its question:

```bash
lego migrate --path <data folder>/acme
```

## What is not supported

- *TLS Certificate Expiry Radar* only watches names without a `*`.
- Registrars: Z9 changes records, not the name servers of a domain.

## Program files

- `modules/security/z9_dns_control.py`: DNS zones at the provider, with the program `dnscontrol`: import, preview and push
- `modules/security/z9_dns_zone_text.py`: Reads DNS records from text: a zone file (BIND) or what `dnscontrol get-zones --format=js` prints
- `modules/security/z9_dns_certificates.py`: Let's Encrypt certificates over DNS, with the program `lego`
