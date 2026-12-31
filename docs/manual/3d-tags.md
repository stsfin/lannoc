# 3D-printed tags with a QR code

Make tags for your 3D printer: the name of a device, a QR code that opens it in Z9, and a hole for a zip tie.

## Where in the UI

*Tools → 3D Tags*

## What it does

1. Search for a device of the map or an endpoint of RMM by name, address, room or serial number, and click it. *Add all* takes everything that matches, for example all devices of a room.
2. Change the name, the second line or the link of a tag if you want. *Add empty tag* is for anything else, for example a cable: without a link, the tag has text only.
3. Enter the size of your print bed. Z9 lays out the tags and shows each bed as it will be printed.
4. Download the bed as **3MF** or **STL**. When the tags need more than one bed, each bed has its own files.

## Printing

- **Two colours are needed.** Print the tag light and the raised code dark, or a phone cannot read it.
  - One nozzle: set a filament change at a height of 2 mm in your slicer. One change is enough for the whole bed.
  - Several filaments: open the 3MF file. All tags are one part and all raised codes and names are another, so you choose the two filaments once.
- The tag is 2 mm thick and the code is 0.8 mm higher. Layers of 0.2 mm fit both. No supports are needed.
- *Square of the code*: 1 mm suits a normal 0.4 mm nozzle. With 0.8 mm the tag is smaller but harder to print cleanly. A long link needs more squares, so a short address of your Z9 server makes a smaller tag.
- A tag is at least 40 mm wide. The hole is 7 × 3.5 mm, for zip ties up to 4.8 mm wide.

## What the code opens

The device on the map, or the endpoint in RMM, as with the [printed labels](rack-designer-and-cables.md). The link uses the address with which Z9 is open in your browser: open Z9 with the address that your phones use before you make tags.

## Who can use it

Everyone who sees the *Tools* tab. Endpoints appear in the search for those who may see RMM.

## Where settings live

The size of the print bed and of the squares stay in the browser (`localStorage`, `z9_3d_tags_v1`). The list of tags is gone when you reload the page. The files are made in the browser; nothing is sent to the server or elsewhere.

## What is not supported

- Sending the file to a printer. Open it in your slicer.
- Tags that wrap around a cable. A QR code needs a flat surface of about 3 cm.
- Moving single tags inside the 3MF file: the bed is one object.
- Not printed yet: so far only the files have been checked.
