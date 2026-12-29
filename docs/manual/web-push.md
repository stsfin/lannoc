# Alerts when Z9 is closed (Web Push)

## Where in the UI

- The menu with your name, top right → *Notifications*: the alerts of your own browser
- *Settings → Alerts, Backups & Reports → Mobile page & browser alerts*: which alerts there are, and all signed-up browsers

## What it does today

- **Sign a browser up**: *Enable Browser Alerts* asks the browser for permission. Everybody can do this for their own browser, and then sees alerts while a Z9 page is open. For an administrator, a browser over HTTPS (or on `localhost`) also gets alerts when no Z9 page is open. *Turn off in this browser* ends it.
- **See and remove devices**: the card in *Settings* lists the signed-up browsers, who signed them up and when, and the last error of each. ✕ removes one.
- **Which alerts**: the same ones that go to ntfy or Gotify. The three boxes on the card are only for alerts of an open page.
- **Answer a waiting flow**: when a flow reaches an approval block, the notification has *Approve* and *Decline* buttons. They work once, for one hour, without opening Z9.
- **Confirm a protected action**: where Z9 asks for your PIN or password again, leave the box empty and your own phone asks you. Its buttons work once, for two minutes.
  - Only a browser that you signed up yourself, with a confirmation, may do this. It has a 🔐 in the list. If you cancel the confirmation, the browser still gets alerts and can answer flows.
  - Browsers signed up before this was added have to click *Enable Browser Alerts* again.
- **When the buttons stop working**: when the browser is removed, or the account that signed it up is deleted, switched off or no longer an administrator. Without buttons (iPhone, Firefox), tap the notification to open Z9.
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
- Tested with the example of the standard (RFC 8291) and a synthetic push service, not yet with a real phone.
