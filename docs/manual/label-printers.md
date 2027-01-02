# Label printers

The Z9 server prints labels on a DYMO LabelWriter by itself. So you can print from any browser, also on Linux, a phone or a tablet, and nothing has to be installed on that computer.

## Where it is in the UI

- *Settings → Hardware → Label printers*: add, check and change printers.
- *Tools → QR & Cable Print Studio*: *Print label*, as soon as there is a printer.
- *Tools → Daily Guest Wi-Fi & QR → Guest vouchers*: prints a voucher for a guest ([manual](guest-wifi.md#guest-vouchers)).

## Which printers

| Printer | How it is connected |
|---|---|
| LabelWriter Wireless, 550 Turbo, 5XL | over the network, TCP port 9100 |
| LabelWriter 550 | by USB, at a Z9 server on Linux |
| LabelWriter 450 | by USB, at a Z9 server on Linux |

For a printer at another computer with Windows or macOS there is a second way, through the app *DYMO Connect*: see [DYMO label printer](rack-designer-and-cables.md#what-it-does).

## What it does

- **Add a printer**: give it a name, choose the model, and enter its address. Over the network that is its IP address, such as `192.168.1.60`. Port 9100 is used unless you write another one behind it, such as `192.168.1.60:9101`. Give the printer a fixed address in your router.
- **A printer at the server**: enter its device file, mostly `/dev/usb/lp0`. Z9 must be allowed to use it: add the user that runs Z9 to the group `lp`. In Docker, hand the device to the container: `--device /dev/usb/lp0`.
- **Labels in the printer**: choose the size of the roll. The number is the one that DYMO prints on the box. The picture in the print studio shows how the label will look.
- **Check**: asks the printer whether it is ready. The printers of the 550 series also tell which roll is in them and how many labels are left.
- **Print test label**: prints one label with the name of the printer and a QR code that opens Z9.
- **When it can't print**: Z9 says what the printer reports: the cover is open, there is no roll, a label is stuck, or the roll is not accepted. Nothing is printed then.
- **Several people at once**: a label waits until the one before it is done.

## Where the data is kept

- The printers are in `settings.json`, under `labelPrinters`. Labels are not kept.
- Each browser remembers which printer it used last (`localStorage`, `z9_label_printer`).

## Permissions

- Adding, changing and checking printers requires an administrator (an account with the right `settings:write`).
- Printing is open to administrators and to every account whose RMM role may do more than look, as with tickets. Z9 prints only on the printers in the settings.

## Limits and what is not supported

- **Not tried with a real printer yet**: the printing follows DYMO's technical manuals and was tested with synthetic printers. On a real one, the text may sit a little too high or too low.
- **Not encrypted**: a LabelWriter takes labels over the network without a password and without encryption. Anybody in the same network can print on it, and could read along what is printed.
- **Only labels made by DYMO** fit the 550 series, because the printer reads a chip in the roll.
- **Twin Turbo**: Z9 does not choose between the two rolls.
- **USB on Windows and macOS**: not possible from the server. Use DYMO Connect.
- Printers of other makers are not supported.

## Program files

- `modules/map/z9_label_printer.py`: Prints on DYMO printers over the network and by USB, and keeps the list of printers
