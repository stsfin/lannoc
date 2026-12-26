# Alerts when Z9 is closed (Web Push)

## Where in the UI

*Settings → Alerts, Backups & Reports → Mobile page & browser alerts*

## What it does today

- **Sign a browser up**: *Enable Browser Alerts* asks the browser for permission. If the page is open over HTTPS (or on `localhost`), the browser also gets alerts when no Z9 page is open. Only an administrator can sign a browser up, on a computer or a phone.
- **See and remove devices**: the card lists the signed-up browsers, who signed them up and when, and the last error of each. ✕ removes one.
- **Which alerts**: the same ones that go to ntfy or Gotify. The three boxes on the card are only for alerts of an open page.
- **Answer a waiting flow or step-up confirmation**: when a flow reaches an approval block, or when an operator requests phone approval for a step-up confirmation (leaving the PIN box empty when a phone is subscribed, or when PIN is disabled), the notification has *Approve* and *Decline* buttons. The answer counts without opening Z9. Flow buttons work for one hour and step-up buttons for two minutes, each single-use. They stop working when the browser is removed, or when the account that signed it up is deleted, switched off or no longer an administrator. Without buttons (iPhone, Firefox), tap the notification to open Z9.
- **Encryption**: the text is encrypted for that one browser. The push service of Google, Mozilla or Apple passes it on without being able to read it.

## Where data is stored

In the data directory:

- `webpush_vapid.json`: the key of this server. Its private part is encrypted with `.z9_secrets.key`.
- `webpush_subscriptions.json`: the signed-up browsers. Their secret is encrypted. A browser that the push service no longer knows is removed by itself.

## Limits

- A phone needs Z9 over HTTPS with a certificate that it trusts.
- On an iPhone, Z9 must first be added to the home screen.
- The server needs internet access to reach the push services.
- Anyone who has the phone in hand can use the buttons. Remove a lost phone from the list.
- Tested with the example of the standard (RFC 8291) and a made-up push service, not yet with a real phone.
