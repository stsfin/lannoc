# Private CA

Your own certificate authority for devices on the LAN: one root certificate that you install on your computers, and HTTPS certificates signed by it for switches, NAS boxes, printers and the like.

## Using it

**Settings → Security → Private CA for Your LAN**.

1. **Initialize Root CA** creates the root. There is one root; a second one is refused until the first has expired.
2. **Download root certificate** and install it as a trusted root on the computers that should accept the certificates.
3. Enter a name or an IP address, more of them if needed, and choose **Issue Cert**. The browser downloads a `.crt` (the certificate and the root) and a `.key`. Load both into the device.

Setting up, issuing and revoking need your PIN or password, a passkey or single sign-on.

## Important

- **Copy the root key yourself.** The cloud backup does not include it. Copy `private_ca/root.key.pem` from the data folder to a safe place. Without it a restored server has no CA, and a new root has to be installed on every computer.
- **Revoking does not stop a certificate.** *Mark as revoked* only marks it in the list; devices accept it until it expires. If a key was stolen, replace the certificate on the device, and remember that the old one stays valid until its end date.

A revocation list and a backup of the root key are on the [roadmap](../ROADMAP.md).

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
