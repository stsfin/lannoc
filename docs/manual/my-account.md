# The user menu and My account

Your own things in one place: your name and picture, how you sign in, your language and colours, and the alerts of your browser.

## Where in the UI

The button with your picture and first name, in the right corner of the top row. Without a sign-in it says *Sign In*.

## What it does

- **Profile**: your name and your picture. Others see both next to what you do: in tickets, the War Room, the lists of accounts and sessions, and the audit lists.
  - *Set profile picture* takes a PNG, JPEG or WebP file. The browser cuts out the middle and makes it small. Without a picture you see your initials.
  - *E-mail signature for tickets*: your text below the e-mails that you send to customers from a ticket. If your company has one signature for everybody, you enter only your phone number here. See [Tickets by email](tickets-by-email.md#signature).
- **Sign-in & security**
  - *Change password*: needs the current one. You stay signed in here and have to sign in again everywhere else.
  - *Your PIN*: opens a locked page and confirms risky actions, in the browsers that know you. See [Accounts](accounts.md#your-pin).
  - *Two-Factor Authentication*: codes from an authenticator app. See [Business Mode](business-mode.md#two-factor-sign-in-2fa).
  - *Phone with Z9 Companion*: approve a sign-in with a tap. See [Android Companion app](android-companion.md).
  - *Passkeys and security keys*: for administrators, to confirm protected actions. See [Step-Up confirmation](step-up-confirmation.md).
  - *Sign out everywhere else*: ends your sign-ins in all other browsers.
- **Language & display**: language, clock, date, time zone, colours, which cards *Stats* and *Audit* show, and what lies over the map. See [Language, colours, branding and device photos](language-theme-and-branding.md).
- **Notifications**: alerts in this browser, and which alerts reach your browsers and your phone. See [Alerts when Z9 is closed](web-push.md).
- **My passwords**: passwords that only you can open, with a master password of their own. An administrator can turn this off for everybody. See [Password manager](password-manager.md).
- **Read-only mode**: look around without changing anything by accident. The menu then shows an eye next to your name. Choose it again to go back.
- **Lock**: there when you have a PIN. The page closes, and your PIN opens it again.
- **Settings**, **Help** and **Sign Out**. After *Sign Out* this browser does not know you any more.

## What stayed in Settings

What counts for everybody: the currency, who has to sign in, single sign-on, accounts and groups, which alerts are sent, the read-only default, the API key, and the list of all passkeys.

## Who can use it

- With an [account](accounts.md), everything belongs to you, also without administrator rights.
- An [emergency code](break-glass.md) belongs to nobody, so it has no name, picture or PIN.
- With single sign-on, your name, password and second step come from that service. You can change the picture and set a PIN.
- Without a sign-in, only *Language & display* is there.

## Where it is kept

| What | Where |
|---|---|
| Pictures, signatures, and the alerts you chose | `profiles.json` in the data folder. The offsite backup contains it |
| Name and password of an account | `accounts.db` in the data folder, or the database of Business Mode |
| Colours, hidden cards and hidden parts of the map | This browser only |

## Limits

- Everybody who is signed in can see the names and pictures of the others.
- An administrator can't set or remove the picture of somebody else. Deleting an account deletes its picture.

## Program files

- `modules/core/z9_my_account.py`: The user menu: who is signed in, their own name, picture and password, and the names and pictures of everybody for the pages that show who did something
- `modules/core/z9_account_pin.py`: The PIN of an account: a quick way to open a locked page and to confirm risky actions, never a password for everywhere
- `modules/core/z9_totp.py`: Two-factor codes of an app
- `modules/automation/z9_alert_choices.py`: Which alerts reach the phone and the browsers of a person
- `modules/rmm/z9_ticket_signature.py`: The signature below e-mails to customers: one for the whole company, or else each person's own
