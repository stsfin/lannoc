"""Undo on the map: what the server changed in the meantime stays, and steps never cross client networks."""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const noop = () => {};
const listeners = {};
let data = null;
const app = {
  getData: () => data, setData: (d) => { data = d; }, isReadOnly: () => false, getSelected: () => null, setSelected: noop,
  saveData: noop, render: noop, renderInspector: noop, getActiveTab: () => 'map', flashBanner: noop,
};
const buttons = {};
const button = (id) => buttons[id] = buttons[id] || { addEventListener: (_e, fn) => { buttons[id].click = fn; } };
const window = {
  LanMapApp: app, LanMapCore: { t: (_k, fb) => fb }, LanMapFloorplan: { sync: noop }, LanMapMultiSelect: { draw: noop },
  addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
};
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), { window, document: { getElementById: button, querySelector: () => null } });
const say = (type, detail) => listeners[type].forEach((fn) => fn({ detail }));
const copy = (x) => JSON.parse(JSON.stringify(x));
const node = (id, x) => ({ id, x, y: 0 });
const out = {};

data = { nodes: [node('a', 1), node('b', 2), node('c', 3)], links: [{ id: 'l', from: 'b', to: 'c' }], meta: { version: 4, workspaceId: 'one' } };
say('lanmap:ready');
window.LanMapUndo.push('Move');
data.nodes[0].x = 100;

// the server adds a device, removes one with its connection, and moves another
const before = data;
data = copy(before);
data.nodes = data.nodes.filter((n) => n.id !== 'c').concat(node('new', 9));
data.nodes[1].x = 20;
data.links = [];
data.meta.version = 5;
say('lanmap:map-loaded', { before });
buttons['btn-undo'].click();
out.undone = data.nodes.map((n) => [n.id, n.x]);
out.links = data.links.length;
out.version = data.meta.version;
buttons['btn-redo'].click();
out.redone = data.nodes.map((n) => [n.id, n.x]);

// another client network is opened
window.LanMapUndo.push('Move');
const other = data;
data = { nodes: [node('z', 7)], links: [], meta: { version: 1, workspaceId: 'two' } };
say('lanmap:map-loaded', { before: other });
out.disabled = [buttons['btn-undo'].disabled, buttons['btn-redo'].disabled];
buttons['btn-undo'].click();
out.other = data.nodes.map((n) => n.id);
console.log(JSON.stringify(out));
"""


class MapUndoTests(unittest.TestCase):
    def test_undo_keeps_what_the_server_changed(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node is not installed here (it runs in CI)")
        proc = subprocess.run([node_bin, "-e", HARNESS, str(ROOT / "modules" / "map" / "lannoc-undo.js")],
                              capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["undone"], [["a", 1], ["b", 20], ["new", 9]])
        self.assertEqual(out["links"], 0)
        self.assertEqual(out["version"], 5)
        self.assertEqual(out["redone"], [["a", 100], ["b", 20], ["new", 9]])
        self.assertEqual(out["disabled"], [True, True])
        self.assertEqual(out["other"], ["z"])


if __name__ == "__main__":
    unittest.main()
