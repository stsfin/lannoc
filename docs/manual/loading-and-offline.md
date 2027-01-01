# How pages load, and what works offline

Z9 loads the map first and everything else when you open it. What you have opened before also opens without the server.

## Where in the UI

Automatic on every page.

## What it does

- **At the start** the browser loads what the map, the sign-in and the alerts need. Compressed that is about 660 KB in English, and only on the first visit. After that the browser keeps the files until they change.
- **When you open something** for the first time, such as *Stats*, *Rack*, a section of *Settings*, the wallboard or a remote window, its files are loaded then. *Loading…* shows for a moment.
- **If loading fails**, the page or a message says so. Press **Try again**, or click the button again.
- **After an update** a page that was still open can ask you to reload it. Save your changes first.
- **Without the server**
  - The page opens with the last map this browser has seen.
  - What you opened before opens again. Anything else says that it could not be loaded and that you should check the connection.
  - Live data, scans, saving and everything that changes a device need the server.

## Where it is kept

In the storage of this browser. Clearing the data of the site in the browser removes it, and also the changes of the map that you have not saved.

## Who can use it

Everyone. With *Require Login Screen* on, signing out removes the copy of the map, see [Editing and saving the map](map-editing.md#signing-out).

## What is not supported

- Opening Z9 without the server needs HTTPS or `localhost`. Browsers keep pages for offline use only then. Over plain HTTP you can go on in a page that is already open.
- There is no button that loads everything for offline use. Open once what you want to have.
- Changes made without the server stay in this browser until you press *Save* with the server back.

## Program files

- `modules/core/z9_static_files.py`: Scripts, styles and icons of the page: compressed, and kept by the browser until they change
