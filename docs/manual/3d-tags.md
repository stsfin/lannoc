# 3D-printed tags and cable sleeves

Make labels for your 3D printer, in two shapes:

- **Tag with a QR code**: the name of a device or cable, a QR code that opens it in Z9, and a hole for a zip tie.
- **Sleeve that clips onto the cable**: a short open tube with the text around it. It takes little room, so well over 200 fit on a bed of 220 × 220 mm.

## Where in the UI

*Tools → 3D Tags*

## What it does

1. Choose the shape.
2. Search for what you want to label:
   - *Find an asset* finds devices of the map and endpoints of RMM by name, address, room or serial number.
   - *Find a cable* finds the cables of the map and of the [cable book](rack-designer-and-cables.md) by cable ID, device, port, wall jack or room.

   Click an entry, or *Add all* for everything that matches.
3. Change the texts or the link if you want. *Add empty tag* is for anything else. A tag without a link has text only.
4. Click the cogwheel once and enter your printer: size of the print bed, nozzle, square of the code, and whether it has several filaments. The size and the nozzle are shown next to the cogwheel. Z9 lays out everything and shows each bed.
5. Look at the [model](#the-model-in-3d) from all sides.
6. Download the bed as **3MF** or **STL**. When one bed is not enough, each has its own files.

## The model in 3D

The large picture above the print bed is drawn from the same shape as the file, so you see problems before you print.

- **Turn it**: drag with the mouse, or click the model and use the arrow keys. The angle stays the same while you edit, so you can change the text or its depth and compare.
- **Several tags**: click another one on the print bed to see it in the large picture. The one you are looking at has a blue frame on the bed.
- **What it shows**: the opening and the wall of a sleeve, and raised or engraved text. With *Several filaments* ticked, the text of a sleeve is dark, as in the second filament.
- **Sleeves of one colour**: raised text is a little darker than the sleeve, only so that you can read it on the screen. It is printed in the same colour.
- **White specks**: engraved sleeves can show a few tiny ones. They probably come from the way the picture is drawn. Look for gaps there when you open the file in your slicer.

## Nozzle and letters

| Nozzle | Smallest letters |
|---|---|
| 0.2 mm | 3 mm |
| 0.4 mm | 4 mm |
| 0.6 mm | 6 mm |

The title is larger where it fits. All letters are bold, so that their lines are wider than the nozzle.

## Tags

- **Two colours are needed.** Print the tag light and the raised code dark, or a phone cannot read it.
  - One nozzle: set a filament change at a height of 2 mm in your slicer. One change is enough for the whole bed.
  - Several filaments: see below.
- The tag is 2 mm thick and the code is 0.8 mm higher. Layers of 0.2 mm fit both. No supports are needed.
- *Square of the code*: 1 mm suits a 0.4 mm nozzle. With 0.8 mm the tag is smaller but harder to print cleanly. A long link needs more squares, so a short address of your Z9 server makes a smaller tag.
- A tag is at least 40 mm wide. The hole is 7 × 3.5 mm, for zip ties up to 4.8 mm wide.

## Sleeves

- *Cable diameter*: the outside of your cable. Measure it: Cat6 is often 6 mm, a thin patch cable 3 to 4 mm. The sleeve is 0.2 mm wider inside, and its wall is 1.5 mm.
- *Text*: raised or engraved. *Depth of the text*: 0.2 to 0.8 mm.
- The length follows the text, from 15 to 80 mm. With longer text Z9 asks you to shorten it. Thin cables have room for fewer lines.
- Print them standing, as they are in the file, without supports. If they tip over, add a brim in your slicer.
- One colour is enough. There is no room for a QR code.

## Several filaments

For printers that change the filament by themselves, such as Prusa MMU, XL and INDX or Bambu AMS: click the cogwheel, tick *Several filaments* and download the **3MF**. The text and the code then use the second filament and everything else the first. Engraved letters are filled with the second one, so the sleeve is smooth.

- Choose the printer in your slicer first and set up two filaments, then open the file.
- PrusaSlicer shows two parts, *Plate* and *Code*. OrcaSlicer and Bambu Studio show the text as painted with filament 2.
- Standing sleeves need a filament change in almost every layer that has text. That takes time and filament, except on printers with several nozzles. A full bed needs hardly more changes than one sleeve.
- STL has no filaments: all of it is one part.

## What the code opens

The device on the map, the endpoint in RMM, or the cable, as with the [printed labels](rack-designer-and-cables.md). The link uses the address with which Z9 is open in your browser: open Z9 with the address that your phones use before you make tags.

## Who can use it

Everyone who sees the *Tools* tab. Endpoints appear in the search for those who may see RMM.

## Where settings live

Shape, sizes, nozzle and filaments are saved in the browser as soon as you change them (`localStorage`, `z9_3d_tags_v1`). Another browser or computer starts with 220 × 220 mm and a 0.4 mm nozzle. The list of tags is gone when you reload the page. The files are made in the browser; nothing is sent to the server or elsewhere.

## What is not supported

- Sending the file to a printer. Open it in your slicer.
- A QR code on a sleeve. It needs a flat surface of about 3 cm.
- Moving single tags inside the 3MF file: the bed is one object.
- Not printed yet, and not opened in a slicer: so far only the files have been checked.

The idea of the sleeve comes from the [cable label](https://www.printables.com/model/1429696-cable-label) by Ulrich Bär (CC0).
