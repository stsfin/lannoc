"""Tests for Blast Radius right-click outage simulation and VLAN/service/customer impact."""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestBlastRadiusImpact(unittest.TestCase):
    def test_dom_css_and_js_wiring(self):
        html = (ROOT / "network-map.html").read_text(encoding="utf-8")
        css = (ROOT / "modules" / "map" / "lannoc-map-panels.css").read_text(encoding="utf-8")
        js = (ROOT / "modules" / "map" / "lannoc-path-focus.js").read_text(encoding="utf-8")

        self.assertIn('id="focus-banner-details"', html)
        cards = (ROOT / "modules" / "map" / "lannoc-device-cards.js").read_text(encoding="utf-8")
        self.assertIn("LanMapPathFocus.openMenu(", cards)
        self.assertIn('addEventListener("contextmenu"', cards)

        self.assertIn(".map-node-ctx-menu", css)
        self.assertIn(".focus-banner-details", css)
        self.assertIn(".focus-impact-chip", css)

        for sym in (
            "function computeBlastImpact(",
            "function openNodeContextMenu(",
            "function closeNodeContextMenu(",
            "blastImpactVlans",
            "blastImpactServices",
            "blastImpactCustomers",
            "blastCtxSimulateOutage",
            "blastCtxClearOutage",
        ):
            self.assertIn(sym, js)

    def test_compute_blast_impact_runtime_when_node_available(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node is not installed on PATH in this environment (runs in Linux CI)")

        viz_path = str(ROOT / "modules" / "map" / "lannoc-path-focus.js")
        harness = r"""
const fs = require('fs');
const vm = require('vm');
const noop = () => {};
const makeEl = () => ({
  classList: { add: noop, remove: noop, toggle: noop },
  addEventListener: noop,
  removeEventListener: noop,
  setAttribute: noop,
  querySelector: () => null,
  querySelectorAll: () => [],
  getBoundingClientRect: () => ({ width: 200, height: 120 }),
  style: {},
  remove: noop,
  innerHTML: '',
  textContent: '',
});
const sandbox = {
  window: {
    innerWidth: 1280,
    innerHeight: 800,
    location: { hash: '', search: '', pathname: '/' },
    addEventListener: noop,
    removeEventListener: noop,
    LanMapCore: { t: (_k, fb) => fb, esc: (s) => String(s) },
    LanMapCustomers: {
      loaded: () => true,
      nameFor: (id) => ({ cust_acme: 'Acme Corp', cust_globex: 'Globex' }[id] || ''),
      forIps: (ips) => (Array.isArray(ips) && ips.includes('192.168.50.30') ? 'Initech (RMM)' : ''),
    },
  },
  document: {
    documentElement: { style: { setProperty: noop } },
    getElementById: (id) => (id.startsWith('focus-banner') ? makeEl() : null),
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: noop,
    createElement: () => makeEl(),
    body: { appendChild: noop, classList: { toggle: noop, contains: () => false } },
  },
  localStorage: { getItem: () => null, setItem: noop },
  requestAnimationFrame: noop,
  setTimeout: noop, clearTimeout: noop, setInterval: noop, clearInterval: noop,
  URLSearchParams,
  console,
  Set, Map, Array, Object, String, Number, Boolean, Math, JSON, Date, RegExp, Error,
};
sandbox.globalThis = sandbox.window;
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), sandbox);
const viz = sandbox.window.LanMapPathFocus;

const topo = {
  nodes: [
    { id: 'wan', label: 'ISP WAN', category: 'wan' },
    { id: 'gw', label: 'Core Router', category: 'router', vlan: '1' },
    {
      id: 'sw1', label: 'Dist Switch 1', category: 'switch', vlan: '10',
      portVlans: { '1': { mode: 'trunk', vlan: '10,20' }, '2': { mode: 'access', vlan: '30' } },
      services: ['SNMP'],
    },
    {
      id: 'srv1', label: 'App Server', category: 'server', vlan: '20',
      customerId: 'cust_acme',
      services: [{ name: 'HTTPS', port: 443 }, 'PostgreSQL'],
      ports: [22, 443],
    },
    {
      id: 'ws1', label: 'Workstation 1', category: 'pc', vlan: '30',
      ips: ['192.168.50.30'],
      ports: [3389, 22],
    },
    {
      id: 'srv_other', label: 'Unrelated Branch Server', category: 'server', vlan: '99',
      customerId: 'cust_globex',
      services: ['DNS'],
    },
  ],
  links: [
    { id: 'l1', from: 'wan', to: 'gw' },
    { id: 'l2', from: 'gw', to: 'sw1', vlan: '10' },
    { id: 'l3', from: 'sw1', to: 'srv1', srcPort: '1', vlan: '20' },
    { id: 'l4', from: 'sw1', to: 'ws1', srcPort: '2' },
    { id: 'l5', from: 'gw', to: 'srv_other', vlan: '99' },
  ],
};

sandbox.window.LanMapApp = { getData: () => topo, render: noop, renderInspector: noop, setSelected: noop };
viz.set('blast', 'sw1');
const sets = viz.sets(topo);
const impact = viz.impact(topo, sets);
console.log(JSON.stringify(impact));
"""
        proc = subprocess.run(
            [node_bin, "-e", harness, viz_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        impact = json.loads(proc.stdout.strip())
        self.assertEqual(impact["affectedCount"], 2)
        self.assertEqual(impact["linkCount"], 2)
        self.assertEqual(set(impact["downstreamIds"]), {"srv1", "ws1"})
        self.assertEqual(impact["vlans"], ["VLAN 10", "VLAN 20", "VLAN 30"])
        self.assertNotIn("VLAN 99", impact["vlans"])
        self.assertEqual(impact["customers"], ["Acme Corp", "Initech (RMM)"])
        self.assertNotIn("Globex", impact["customers"])
        self.assertIn("HTTPS (443)", impact["services"])
        self.assertIn("PostgreSQL", impact["services"])
        self.assertIn("Port 22 ×2", impact["services"])  # two devices
        self.assertIn("Port 3389", impact["services"])
        self.assertNotIn("Port 443", impact["services"])  # it is there as HTTPS
        self.assertEqual(impact["serviceCount"], 6)
        self.assertIn("SNMP", impact["services"])
        self.assertNotIn("DNS", impact["services"])


if __name__ == "__main__":
    unittest.main()
