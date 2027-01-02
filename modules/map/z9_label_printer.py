"""DYMO LabelWriter printers that this server prints on by itself (/api/label-printers), without DYMO Connect: over the network
(LabelWriter Wireless, 550 Turbo and 5XL, TCP port 9100) or connected to this server by USB (Linux).

The page draws the label and sends it as black and white dots, so that every language and the QR code look the same everywhere.
The commands are those of DYMO's technical references of the LabelWriter 550 and 450 series. How a job takes the printer for itself
(ESC A with 1, 2 and 0) is as in dymon (https://github.com/minlux/dymon, MIT)."""
from __future__ import annotations

import base64
import binascii
import os
import re
import secrets
import select
import socket
import struct
import threading
import time
from typing import Any

from z9_common import KeyedError

KEY = "labelPrinters"  # in settings.json: [{id, name, address, model, label}]
MAX_PRINTERS = 20
MAX_COPIES = 50
MODELS = {"550": 672, "5xl": 1248, "450": 672}  # dots of the print head, 300 in an inch
# DYMO's number of a label: millimetres across the print head, and along the roll
LABELS = {"99012": (36, 89), "99010": (28, 89), "99014": (54, 101), "11354": (57, 32), "11352": (25, 54), "11355": (19, 51),
          "99017": (12, 50), "11356": (41, 89), "S0904980": (104, 159)}
_HOST = re.compile(r"(?=.{1,253}\Z)[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?")
_DEVICE = re.compile(r"/dev/(usb/)?lp\d{1,2}|/dev/dymo[\w-]{0,30}")
ESC = b"\x1b"
WAIT = 5.0        # seconds for an answer
WAIT_SEND = 30.0  # seconds without the printer taking anything
LOCK_TRIES, LOCK_PAUSE = 20, 0.25
# What the printer says about its roll when it can't print
_OPEN = ("labelPrnErrOpen", "The cover of the printer is open, or the roll does not sit properly.")
_FAULT = ("labelPrnErrFault", "The printer reports a fault. Look at its light, and switch it off and on again.")
_ROLL = {1: _OPEN,
         2: ("labelPrnErrEmpty", "There is no roll in the printer, or it is empty."),
         3: _OPEN,
         5: ("labelPrnErrEmpty", "There is no roll in the printer, or it is empty."),
         9: ("labelPrnErrJam", "A label is stuck in the printer."),
         10: ("labelPrnErrRoll", "The printer does not take this roll. The LabelWriter 550 series only takes labels made by DYMO.")}

_busy: dict[str, threading.Lock] = {}
_busy_guard = threading.Lock()


def _refuse(key: str, english: str, **params: Any) -> KeyedError:
    return KeyedError(key, english, params or None)


def dots(mm: float) -> int:
    return round(mm / 25.4 * 300)


def split_address(address: str) -> tuple[str, int]:
    """("/dev/usb/lp0", 0) for a printer at this server, otherwise the host and the port. A KeyedError for anything else."""
    if _DEVICE.fullmatch(address):
        return address, 0
    host, _, port = address.partition(":")
    if not _HOST.fullmatch(host) or (port and not (port.isdigit() and 0 < int(port) < 65536)):
        raise _refuse("labelPrnErrAddress", "Enter the address of the printer, such as 192.168.1.60, or /dev/usb/lp0 for a printer at this server.")
    return host, int(port or 9100)


# --- the connection ---

class _Link:
    """Bytes to and from a printer, over the network or a USB device of this server. Everything has a time limit."""

    def __init__(self, address: str) -> None:
        host, port = split_address(address)
        self.sock: socket.socket | None = None
        if port:
            self.sock = socket.create_connection((host, port), WAIT)
            self.sock.setblocking(False)
            self.fd = self.sock.fileno()
        else:
            self.fd = os.open(host, os.O_RDWR | getattr(os, "O_NONBLOCK", 0))

    def send(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            if not select.select([], [self.fd], [], WAIT_SEND)[1]:
                raise TimeoutError
            part = view[:16384]
            view = view[self.sock.send(part) if self.sock else os.write(self.fd, part):]

    def read(self, size: int) -> bytes:
        got, until = b"", time.monotonic() + WAIT
        while len(got) < size:
            if not select.select([self.fd], [], [], max(0.0, until - time.monotonic()))[0]:
                raise TimeoutError
            part = self.sock.recv(size - len(got)) if self.sock else os.read(self.fd, size - len(got))
            if not part:
                raise ConnectionError
            got += part
        return got

    def close(self) -> None:
        if self.sock:
            self.sock.close()
        else:
            os.close(self.fd)


# --- LabelWriter 550 series and Wireless ---

def _status(link: _Link, lock: int) -> dict[str, Any]:
    """Asks for the state. lock: 1 takes the printer for this connection, 2 keeps it, 0 gives it back."""
    link.send(ESC + b"A" + bytes([lock]))
    raw = link.read(32)
    return {"state": raw[0], "head": raw[8], "roll": raw[10], "sku": raw[11:23].split(b"\0")[0].decode("ascii", "ignore").strip(),
            "left": struct.unpack("<H", raw[27:29])[0]}


def _check_state(st: dict[str, Any]) -> None:
    if st["roll"] in _ROLL:
        raise _refuse(*_ROLL[st["roll"]])
    if st["head"] == 1 or st["state"] in (2, 3):  # 1: too hot
        raise _refuse(*_FAULT)


def _take(link: _Link) -> dict[str, Any]:
    """The printer for this connection alone. Another computer may be printing, or it is waking up."""
    for _ in range(LOCK_TRIES):
        st = _status(link, 1)
        if st["state"] not in (4, 5):
            return st
        time.sleep(LOCK_PAUSE)
    raise _refuse("labelPrnErrBusy", "The printer is busy. Try again in a moment.")


def _print_550(link: _Link, width: int, lines: int, data: bytes, copies: int) -> None:
    _check_state(_take(link))
    try:
        link.send(ESC + b"s" + struct.pack("<I", secrets.randbelow(2 ** 31) + 1) + ESC + b"i")  # a job, as graphics: sharper codes
        for n in range(copies):
            if n:  # keeps the printer, and sees at once when the roll has come to its end
                _check_state(_status(link, 2))
            link.send(ESC + b"n" + struct.pack("<H", n + 1) + ESC + b"D" + struct.pack("<BBII", 1, 2, lines, width) + data
                      + ESC + (b"E" if n == copies - 1 else b"G"))
    finally:  # also after a fault, or the printer would wait for the rest
        link.send(ESC + b"Q")
        last = _status(link, 0)
    if last["state"] == 2 or last["roll"] in (1, 3, 9, 10):  # not an empty roll: this may have been its last label
        _check_state(last)


# --- LabelWriter 450 ---

def _check_450(link: _Link) -> None:
    link.send(ESC * 85 + ESC + b"A")  # the first ones end a label that somebody broke off
    byte = link.read(1)[0]
    if byte & 0x40:
        raise _refuse(*_ROLL[9])
    if byte & 0x20:
        raise _refuse(*_ROLL[2])
    if byte & 0x80:
        raise _refuse(*_FAULT)


def _print_450(link: _Link, width: int, lines: int, data: bytes, copies: int) -> None:
    _check_450(link)
    row = (width + 7) // 8
    body = b"".join(b"\x16" + data[i * row:(i + 1) * row] for i in range(lines))
    link.send(ESC + b"@" + ESC + b"B\0" + ESC + b"D" + bytes([row]) + ESC + b"L" + struct.pack(">H", lines + 150) + ESC + b"h" + ESC + b"e")
    for n in range(copies):
        link.send(body + ESC + (b"E" if n == copies - 1 else b"G"))


# --- what the routes do ---

def _with_printer(printer: dict[str, Any], run: Any) -> Any:
    """run(link), one at a time for each printer. What goes wrong with the connection, in words for a person."""
    with _busy_guard:
        mine = _busy.setdefault(printer["address"], threading.Lock())
    if not mine.acquire(timeout=WAIT_SEND):
        raise _refuse("labelPrnErrBusy", "The printer is busy. Try again in a moment.")
    try:
        link = _Link(printer["address"])
        try:
            return run(link)
        finally:
            link.close()
    except (OSError, ValueError) as exc:  # a timeout is an OSError
        if isinstance(exc, KeyedError):
            raise
        raise _refuse("labelPrnErrDown", f"{printer['name']} does not answer. Is it on, and is the address right?", name=printer["name"]) from exc
    finally:
        mine.release()


def print_dots(printer: dict[str, Any], width: int, lines: int, data: bytes, copies: int = 1) -> None:
    """Prints a label. width: dots across the print head, lines: along the roll; 1 is black, the first bit is the first dot."""
    if not (8 <= width <= MODELS[printer["model"]] and 8 <= lines <= dots(200) and len(data) == (width + 7) // 8 * lines and 1 <= copies <= MAX_COPIES):
        raise _refuse("labelPrnErrSize", "This label does not fit the printer. Choose another size of label.")
    _with_printer(printer, lambda link: (_print_450 if printer["model"] == "450" else _print_550)(link, width, lines, data, copies))


def check_printer(printer: dict[str, Any]) -> dict[str, Any]:
    """Whether it answers and is ready, and for the 550 series which roll is in it and how many labels are left."""
    if printer["model"] == "450":
        _with_printer(printer, _check_450)
        return {"ok": True}

    def look(link: _Link) -> dict[str, Any]:
        st = _take(link)
        _status(link, 0)
        return st
    st = _with_printer(printer, look)
    _check_state(st)
    return {"ok": True, "roll": st["sku"], "left": st["left"]}


def saved_printers(settings: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for p in settings.get(KEY) or [] if isinstance(p, dict) and p.get("model") in MODELS and p.get("label") in LABELS]


def _clean(raw: Any) -> dict[str, Any]:
    p = raw if isinstance(raw, dict) else {}
    name, address = str(p.get("name") or "").strip()[:60], str(p.get("address") or "").strip()
    if not name:
        raise _refuse("commonErrName", "Enter a name.")
    split_address(address)
    model, label = str(p.get("model") or ""), str(p.get("label") or "")
    if model not in MODELS or label not in LABELS or dots(LABELS[label][0]) > MODELS[model] + 8:  # 57 mm stand out a little
        raise _refuse("labelPrnErrSize", "This label does not fit the printer. Choose another size of label.")
    return {"id": str(p.get("id") or "") or secrets.token_hex(6), "name": name, "address": address, "model": model, "label": label}


def _shown(req: Any) -> dict[str, Any]:
    admin = req.is_admin()
    return {"ok": True, "admin": admin, "labels": [{"id": k, "across": w, "along": h} for k, (w, h) in LABELS.items()],
            "printers": [{**{k: p[k] for k in ("id", "name", "model", "label")}, "head": MODELS[p["model"]], **({"address": p["address"]} if admin else {})}
                         for p in saved_printers(req.settings())]}


def _find(req: Any, body: dict[str, Any]) -> dict[str, Any]:
    for p in saved_printers(req.settings()):
        if p["id"] == str(body.get("id") or ""):
            return p
    raise _refuse("labelPrnErrGone", "This printer is no longer in the settings.")


def route_list(req: Any) -> None:
    req.send(200, _shown(req))


def route_save(req: Any) -> None:
    one = _clean(req.body().get("printer"))

    def save(cur: dict[str, Any]) -> None:
        rows = saved_printers(cur)
        at = next((i for i, p in enumerate(rows) if p["id"] == one["id"]), len(rows))
        if at >= MAX_PRINTERS:
            raise _refuse("cmdbErrFull", f"No more than {MAX_PRINTERS} are possible.", n=MAX_PRINTERS)
        cur[KEY] = [*rows[:at], one, *rows[at + 1:]]
    req.update_settings(save)
    req.send(200, _shown(req))


def route_delete(req: Any) -> None:
    gone = str(req.body().get("id") or "")
    req.update_settings(lambda cur: cur.update({KEY: [p for p in saved_printers(cur) if p["id"] != gone]}))
    req.send(200, _shown(req))


def route_check(req: Any) -> None:
    req.send(200, check_printer(_find(req, req.body())))


def route_print(req: Any) -> None:
    body = req.body()
    printer = _find(req, body)
    try:
        data = base64.b64decode(str(body.get("data") or ""), validate=True)
    except (binascii.Error, ValueError):
        data = b""
    print_dots(printer, int(body.get("width") or 0), int(body.get("lines") or 0), data, int(body.get("copies") or 1))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/z9_router.py). Only an administrator changes the printers; who may work on tickets may print on them.
ROUTES = [
    ("GET", "/api/label-printers", route_list, None),
    ("POST", "/api/label-printers/save", route_save, None, "settings:write"),
    ("POST", "/api/label-printers/delete", route_delete, None, "settings:write"),
    ("POST", "/api/label-printers/check", route_check, None, "settings:write"),
    ("POST", "/api/label-printers/print", route_print, None, "settings:write"),
]
