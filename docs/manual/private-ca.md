# Private CA

Your own certificate authority for devices on the LAN: one root certificate that you install on your computers, and HTTPS certificates signed by it for switches, NAS boxes, printers and the like.

## Using it

**Settings → Security & API → Private CA for Your LAN**.

1. **Initialize Root CA** creates the root. There is one root; a second one is refused until the first has expired.
2. **Download root certificate** and install it as a trusted root on the computers that should accept the certificates.
3. Enter a name or an IP address, more of them if needed, and choose **Issue Cert**. The browser downloads a `.crt` (the certificate and the root) and a `.key`. Load both into the device.

Setting up, issuing and revoking need your PIN or password, a passkey or single sign-on.

## Important

- **Save the root key yourself.** The cloud backup does not include it. Choose **Backup Root Key**, enter a passphrase of at least 8 characters, and keep the file `z9-private-ca-root.enc` in a safe place. **Restore Root Key** brings the CA back on another server. Without the file a restored server has no CA, and a new root has to be installed on every computer.
- **Revoking does not stop a certificate everywhere.** *Mark as revoked* puts it on the signed revocation list, **CRL (.pem)**, also at `/api/v62/ca/crl.pem` and `/api/v62/ca/crl.der`. Only programs that you point at this list refuse it; the others accept it until it expires. A list is valid for 7 days, so they have to load it again before that. The two addresses need no sign-in, so that programs can read the list by themselves. It shows only serial numbers and dates. If a key was stolen, replace the certificate on the device, and remember that the old one stays valid until its end date.

## Details

- Keys are ECDSA P-256. The root is valid for 10 years and may only sign certificates, not further CAs.
- A certificate is valid for 397 days (30 to 825 through the API) and never longer than the root. It is not renewed by itself; the list marks the ones with less than 30 days left.
- Up to 32 names can be host names, `*.example.lan` or IP addresses. Every name goes into the certificate as a subject alternative name, which is what browsers check.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Root key | `private_ca/root.key.pem`, readable by the server's user only |
| Root certificate and the list of issued certificates (200 at most) | `v62_private_ca.json` |
| Keys of issued certificates | not kept |

Versions up to 5.25 kept a list without any certificates behind it. That list is ignored.

## Program files

- `modules/security/z9_private_ca.py`: A private certificate authority for devices on the LAN: one root certificate to install on your computers, and server certificates signed by it for switches, NAS boxes and the like
- `modules/core/z9_p256_certs.py`: Makes keys and certificates
