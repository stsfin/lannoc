"""Labels that the server prints on a DYMO LabelWriter by itself, against synthetic printers that read the commands like the real ones."""
import _paths  # noqa: F401

import base64
import os
import socket
import struct
import threading
import unittest
from unittest import mock

import z9_label_printer as lp
from live_server import LiveServerCase
from z9_common import KeyedError


class Printer550(threading.Thread):
    """Speaks the language of DYMO's technical reference for the LabelWriter 550. A command that it does not know ends the test."""

    def __init__(self, roll=8, states=(0,), state_after=0):
        super().__init__(daemon=True)
        self.roll, self.states, self.state_after = roll, list(states), state_after
        self.labels, self.ends, self.locks, self.jobs, self.fault = [], [], [], 0, ""
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.address = "127.0.0.1:%d" % self.srv.getsockname()[1]
        self.start()

    def run(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            with conn:
                self.stream = conn.makefile("rb")
                try:
                    while self.command(conn):
                        pass
                except (AssertionError, struct.error, IndexError) as exc:
                    self.fault = repr(exc)
                except OSError:
                    pass
                self.stream.close()

    def command(self, conn):
        esc = self.stream.read(1)
        if not esc:
            return False
        assert esc == b"\x1b", esc
        cmd = self.stream.read(1)
        if cmd == b"A":
            self.locks.append(self.stream.read(1)[0])
            out = bytearray(32)
            out[0] = self.state_after if self.ends and self.locks[-1] == 0 else self.states.pop(0) if len(self.states) > 1 else self.states[0]
            out[10] = self.roll
            out[11:16] = b"99012"
            out[27:29] = struct.pack("<H", 260)
            conn.sendall(out)
        elif cmd == b"s":
            assert struct.unpack("<I", self.stream.read(4))[0] > 0
            self.jobs += 1
        elif cmd == b"n":
            self.number = struct.unpack("<H", self.stream.read(2))[0]
        elif cmd == b"D":
            bpp, align, lines, height = struct.unpack("<BBII", self.stream.read(10))
            assert (bpp, align) == (1, 2)
            self.labels.append((self.number, height, lines, self.stream.read((height + 7) // 8 * lines)))
        elif cmd in (b"E", b"G"):
            self.ends.append(cmd)
        else:
            assert cmd in (b"i", b"Q"), cmd
        return True

    def close(self):
        self.srv.close()


class Printer450:
    """Stands in for the connection: a LabelWriter 450 has only USB."""
    def __init__(self, answer=0b11):
        self.got, self.answer = b"", answer

    def send(self, data):
        self.got += data

    def read(self, size):
        return bytes([self.answer])

    def close(self):
        pass


def picture(width, lines):
    return os.urandom((width + 7) // 8 * lines)


class TestPrinting(unittest.TestCase):
    def printer(self, model="550", **how):
        p = Printer550(**how)
        self.addCleanup(p.close)
        self.addCleanup(lambda: self.assertEqual(p.fault, ""))
        return p, {"id": "a", "name": "Synthetic", "address": p.address, "model": model, "label": "99012"}

    def refused(self, run, *args):
        with self.assertRaises(KeyedError) as got:
            run(*args)
        return got.exception.key

    def test_every_dot_arrives(self):
        p, saved = self.printer()
        data = picture(425, 1051)
        lp.print_dots(saved, 425, 1051, data, 3)
        self.assertEqual([(n, h, w) for n, h, w, _ in p.labels], [(1, 425, 1051), (2, 425, 1051), (3, 425, 1051)])
        self.assertEqual({d for *_, d in p.labels}, {data})
        self.assertEqual((p.jobs, p.ends, p.locks), (1, [b"G", b"G", b"E"], [1, 2, 2, 0]))

    def test_it_waits_for_another_computer(self):
        p, saved = self.printer(states=(5, 4, 5, 0))
        with mock.patch.object(lp, "LOCK_PAUSE", 0.01):
            lp.print_dots(saved, 80, 80, picture(80, 80))
            self.assertEqual((len(p.labels), p.locks), (1, [1, 1, 1, 1, 0]))
            p.states = [5]
            self.assertEqual(self.refused(lp.check_printer, saved), "labelPrnErrBusy")

    def test_a_printer_that_can_not_print_gets_no_label(self):
        for roll, key in ((1, "labelPrnErrOpen"), (2, "labelPrnErrEmpty"), (3, "labelPrnErrOpen"), (5, "labelPrnErrEmpty"), (9, "labelPrnErrJam"), (10, "labelPrnErrRoll")):
            p, saved = self.printer(roll=roll)
            self.assertEqual(self.refused(lp.print_dots, saved, 80, 80, picture(80, 80)), key)
            self.assertEqual(p.labels, [])

    def test_a_fault_while_printing_is_told(self):
        _, saved = self.printer(state_after=2)
        self.assertEqual(self.refused(lp.print_dots, saved, 80, 80, picture(80, 80)), "labelPrnErrFault")

    def test_nobody_answers(self):
        with socket.create_server(("127.0.0.1", 0)) as quiet:  # takes the connection, but says nothing
            saved = {"id": "a", "name": "Synthetic", "address": "127.0.0.1:%d" % quiet.getsockname()[1], "model": "550", "label": "99012"}
            with mock.patch.object(lp, "WAIT", 0.2):
                self.assertEqual(self.refused(lp.check_printer, saved), "labelPrnErrDown")
        with mock.patch.object(lp, "WAIT", 1.0):
            self.assertEqual(self.refused(lp.check_printer, saved), "labelPrnErrDown")

    def test_a_picture_of_the_wrong_size(self):
        saved = {"id": "a", "name": "Synthetic", "address": "127.0.0.1:1", "model": "550", "label": "99012"}
        for args in ((673, 80, picture(673, 80)), (80, 80, b"short"), (80, 99999, b""), (80, 80, picture(80, 80), 51), (0, 0, b"")):
            self.assertEqual(self.refused(lp.print_dots, saved, *args), "labelPrnErrSize")

    def test_the_450(self):
        saved = {"id": "a", "name": "Synthetic", "address": "/dev/usb/lp0", "model": "450", "label": "99012"}
        data, link = picture(20, 9), Printer450()
        with mock.patch.object(lp, "_Link", lambda address: link):
            lp.print_dots(saved, 20, 9, data, 2)
        self.assertTrue(link.got.startswith(b"\x1b" * 86 + b"A"))
        rows = b"".join(b"\x16" + data[i * 3:i * 3 + 3] for i in range(9))
        self.assertTrue(link.got.endswith(rows + b"\x1bG" + rows + b"\x1bE"))
        self.assertIn(b"\x1bD\x03\x1bL\x00\x9f", link.got)
        for answer, key in ((0b100000, "labelPrnErrEmpty"), (0b1000000, "labelPrnErrJam"), (0b10000000, "labelPrnErrFault")):
            with mock.patch.object(lp, "_Link", lambda address, a=answer: Printer450(a)):
                self.assertEqual(self.refused(lp.check_printer, saved), key)

    def test_addresses(self):
        self.assertEqual(lp.split_address("printer.example.test"), ("printer.example.test", 9100))
        self.assertEqual(lp.split_address("192.0.2.7:9101"), ("192.0.2.7", 9101))
        self.assertEqual(lp.split_address("/dev/usb/lp0"), ("/dev/usb/lp0", 0))
        for bad in ("", "/etc/passwd", "/dev/sda", "/dev/usb/../sda", "/dev/usb/lp0\n", "http://x", "a b", "x:0", "x:99999", "-x"):
            self.assertEqual(self.refused(lp.split_address, bad), "labelPrnErrAddress", bad)

    def test_every_label_fits_a_printer(self):
        for label, (across, _) in lp.LABELS.items():
            self.assertLessEqual(lp.dots(across), lp.MODELS["5xl"], label)


class TestRoutes(LiveServerCase):
    def test_save_check_print_and_delete(self):
        p = Printer550()
        self.addCleanup(p.close)
        one = {"name": "Front desk", "address": p.address, "model": "550", "label": "99010"}
        st, r = self.call("POST", "/api/label-printers/save", {"printer": one})
        self.assertEqual(st, 200, r)
        pid = r["printers"][0]["id"]
        self.assertEqual((r["printers"][0]["address"], r["printers"][0]["head"]), (p.address, 672))
        st, r = self.call("POST", "/api/label-printers/check", {"id": pid})
        self.assertEqual((st, r["roll"], r["left"]), (200, "99012", 260))
        data = picture(331, 1051)
        st, r = self.call("POST", "/api/label-printers/print", {"id": pid, "width": 331, "lines": 1051, "data": base64.b64encode(data).decode()})
        self.assertEqual((st, p.labels), (200, [(1, 331, 1051, data)]), r)
        st, r = self.call("POST", "/api/label-printers/print", {"id": "gone", "width": 80, "lines": 80, "data": ""})
        self.assertEqual((st, r["error_key"]), (400, "labelPrnErrGone"))
        st, r = self.call("POST", "/api/label-printers/save", {"printer": {**one, "id": pid, "name": "Shop"}})
        self.assertEqual([x["name"] for x in r["printers"]], ["Shop"])
        for bad, key in (({"name": ""}, "commonErrName"), ({"address": "/etc/passwd"}, "labelPrnErrAddress"), ({"label": "S0904980"}, "labelPrnErrSize")):
            st, r = self.call("POST", "/api/label-printers/save", {"printer": {**one, **bad}})
            self.assertEqual((st, r["error_key"]), (400, key))
        self.assertEqual(self.call("POST", "/api/label-printers/delete", {"id": pid})[1]["printers"], [])
        self.assertEqual(p.fault, "")

    def test_only_who_is_signed_in(self):
        for path in ("save", "delete", "check", "print"):
            self.assertIn(self.call("POST", f"/api/label-printers/{path}", {}, token=False)[0], (401, 403), path)


if __name__ == "__main__":
    unittest.main()
