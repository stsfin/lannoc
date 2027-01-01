# Sounds and voice alerts

An open Z9 page can play a chime or read the alert aloud when something important fails or comes back.

## Where in the UI

*Settings → Alerts, Backups & Reports → NOC Audio / Voice Alerts & Wallboard Chimes*

## What it does

It is off at first. When it is on, every open page asks the server for new alerts every 20 seconds. These make a sound:

- an internet connection or router that goes offline or comes back
- a device [marked as critical](device-panel.md) that goes offline or comes back
- a service check that fails
- the audio block of a [flow](flow-builder.md)

There are three chimes: critical, recovery and alert.

| Setting | At first |
|---|---|
| Chimes | on |
| Voice | off |
| Volume | 60 % |
| Quiet hours | 22:00 to 07:00 |
| *Wallboard TV only* | off. When it is on, only a page in [wallboard mode](wallboard-and-saved-views.md) makes a sound |

- **Voice** is the speech of your browser, in the language of the page. It reads up to 3 alerts at a time.
- **Test Chime** and **Test Voice** play at once, also in quiet hours.

## Where it is kept

`v49Audio` in `settings.json`. The settings are the same for everybody.

## What is not supported

- No sound without an open page. To be told elsewhere, use [alerts on your phone](web-push.md) or a [notification channel](war-room-alerts-and-reports.md).
- Browsers may keep a page silent until somebody has clicked on it once. On a wallboard, click the page after it has loaded.
- The choice of voices depends on the browser and the system. Some have none for your language.

## Program files

- `modules/core/z9_audio_alerts.py`: Alerts by sound and voice: the settings, and the events that the page reads out
