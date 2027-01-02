# Alerts when Z9 is closed (Web Push)

## Where in the UI

- The menu with your name, top right → *Notifications*: the alerts of your own browser, which ones you get, and a test
- *Settings → Alerts, Backups & Reports → Mobile page & browser alerts*: all signed-up browsers and paired phones

## What it does today

- **Sign a browser up**: *Enable Browser Alerts* asks the browser for permission. Everybody can do this for their own browser, and then sees alerts while a Z9 page is open. A browser over HTTPS (or on `localhost`) also gets alerts when no Z9 page is open: an administrator all of them, everybody else those about tickets. *Turn off in this browser* ends it.
- **See and remove devices**: the card in *Settings* lists the signed-up browsers, who signed them up and when, and the last error of each. ✕ removes one. Your own are also in the menu with your name.
- **Answer a waiting flow**: for administrators. When a flow reaches an approval block, the notification has *Approve* and *Decline* buttons. They work once, for one hour, without opening Z9.
- **Confirm a protected action**: for administrators. Where Z9 asks for your PIN or password again, leave the box empty and your own phone asks you. Its buttons work once, for two minutes.
  - Only a browser that you signed up yourself, with a confirmation, may do this. It has a lock in the list. If you cancel the confirmation, the browser still gets alerts and can answer flows.
  - Browsers signed up before this was added have to click *Enable Browser Alerts* again.
- **When the buttons stop working**: when the browser is removed, or the account that signed it up is no longer an administrator. Without buttons (iPhone, Firefox), tap the notification to open Z9.
- **Encryption**: the text is encrypted for that one browser. The push service of Google, Mozilla or Apple passes it on without being able to read it.

## Which alerts you get

Everybody chooses for themselves, in the menu with their name → *Notifications → Which alerts you get*. It counts for your browsers and your paired [phone](android-companion.md). The last column says who also gets an alert on the phone, and in the browser while no page of Z9 is open.

| Alert | When | Without an open page |
|---|---|---|
| Outages | A critical device, a service or the internet connection fails or comes back | Administrators |
| Unknown MACs | An unknown device is found, or one answers with the address of your router | Administrators |
| Baseline Drift | The configuration of a device has changed | Administrators |
| A webhook started a flow | Only in an open page | Nobody |
| New tickets | Somebody or something opens a [ticket](ticket-desk.md#tell-a-person) that you may see | Everybody |
| A note in a ticket names you, or a ticket of yours that waited is open again | Only for you | Everybody |
| Certificates and licenses | A certificate or a [software license](itam.md#software-licenses) runs out, or more licenses are in use than bought. Not in an open page | Administrators |
| A flow waits for approval | Not in an open page | Administrators |

- As long as you have not chosen, you get what was set on the cards in *Settings* before.
- The quiet hours of the *Alert Routing* card count here too, but not for a flow that waits.
- Shared channels, such as Slack, email, ntfy and Gotify, are set by an administrator in *Settings*.
- An administrator sees all browsers and phones and can remove them, but not what others have chosen.

## When an account is turned off or deleted

Its browsers and phones are removed. When the account is turned on again, they have to be signed up and paired again. An administrator who gets a smaller role gets only the alerts about tickets by push.

## Where data is stored

In the data directory:

- `profiles.json`: which alerts each person has chosen, with their picture.
- `webpush_vapid.json`: the key of this server. Its private part is encrypted with `.z9_secrets.key`.
- `webpush_subscriptions.json`: the signed-up browsers. Their secret is encrypted. A browser that the push service no longer knows is removed by itself.

## Limits

- An account without administrator rights can sign up 10 browsers, and only those that use the push service of Google, Mozilla, Apple or Microsoft. All common browsers do.
- A phone needs Z9 over HTTPS with a certificate that it trusts.
- On an iPhone, Z9 must first be added to the home screen.
- The server needs internet access to reach the push services.
- Anyone who has the phone in hand can use the buttons. Remove a lost phone from the list.
- Tested with the example of the standard (RFC 8291) and a synthetic push service, not yet with a real phone.

## Program files

- `modules/automation/z9_webpush.py`: Sends alerts to browsers that are closed
- `modules/automation/z9_alert_choices.py`: Which alerts reach the phone and the browsers of a person
- `modules/automation/z9_page_alerts.py`: The alerts that open pages show
