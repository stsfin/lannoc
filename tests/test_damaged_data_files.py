"""A data file that cannot be read is never replaced by an empty one: a damaged one is kept under another name, and while a file
cannot be opened nothing is saved over it."""
from __future__ import annotations

import contextlib
import importlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from live_server import LiveServerCase

import lannoc_common as common
import lannoc_guest_wifi_settings as settings
import lannoc_modules as modules_cfg
import lannoc_rmm_agent as rmm
import lannoc_rogue_mac as rogue

DAMAGED = b'{"agents": {"a1": {"hostname": "syn-pc'  # cut off in the middle, as after a power cut

# Every store with functions of its own: module, file, load, save.
STORES = [
    ("lannoc_rmm_agent", "rmm_agents.json", "_load_state", "_save_state"),
    ("lannoc_enterprise_store", "", "_load_state", "_save_state"),
    ("lannoc_dns_control", "", "_load_state", "_save_state"),
    ("lannoc_maintenance", "", "_load", "_save"),
    ("lannoc_patch_rings", "", "_load", "_save"),
    ("lannoc_policies", "", "_load", "_save"),
    ("lannoc_psa_ext", "", "_load", "_save"),
    ("lannoc_reg_portal", "", "_load", "_save"),
    ("lannoc_security_ops", "", "_load", "_save"),
    ("lannoc_tls_radar", "", "_load", "_save"),
    ("lannoc_wan_speedtest", "", "_load", "_save"),
    ("lannoc_rmm_fleet", "", "_load_fleet", "_save_fleet"),
    ("nokia_sros_mib", "", "load_state", "_save_state"),
]
# The same for modules that name the file at every call.
HELPERS = [
    ("lannoc_firewall_matrix", "_read_json", "_write_json"),
    ("lannoc_canary_ports", "_read_json", "_write_json"),
    ("lannoc_linked_sites", "_read_json", "_write_json"),
    ("lannoc_cameras", "_read_json", "_write_json"),
    ("lannoc_disk_health", "_read_json", "_write_json"),
    ("lannoc_ipv6_view", "_read_json", "_write_json"),
    ("lannoc_change_log", "_read_json", "_write_json"),
    ("lannoc_poe_planner", "_read_json", "_write_json"),
    ("lannoc_proxy_routes", "_read_json", "_write_json"),
    ("lannoc_watchdogs", "_read_json", "_write_json"),
    ("lannoc_cable_book", "_read_json", "_write_json"),
    ("lannoc_postmortems", "_read_json", "_write_json"),
    ("lannoc_comstore_scale", "_load_json", "_save_json"),
    ("lannoc_enterprise_ops", "_load_json", "_save_json"),
    ("lannoc_cve_laps", "_load_json", "_save_json"),
    ("lannoc_common", "read_json", "write_json"),
]


def store_file(mod, name: str, d: Path) -> Path:
    if name:
        return d / name
    for fn in ("_state_path", "_store_path", "_fleet_path", "state_path"):
        if hasattr(mod, fn):
            return Path(getattr(mod, fn)(d))
    raise AssertionError(mod)


@contextlib.contextmanager
def cannot_open(path: Path):
    """The file is there, but reading it fails: a broken disk, or another program that holds it."""
    real_text, real_bytes = Path.read_text, Path.read_bytes

    def fail(real):
        def read(self, *a, **k):
            if self.name == path.name:
                raise OSError(5, "Input/output error")
            return real(self, *a, **k)
        return read
    with mock.patch.object(Path, "read_text", fail(real_text)), mock.patch.object(Path, "read_bytes", fail(real_bytes)):
        yield


def kept_copies(path: Path) -> list[bytes]:
    return [p.read_bytes() for p in path.parent.iterdir() if p.name.startswith(path.name + ".damaged-")]


class DamagedDataFiles(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_every_store_keeps_a_damaged_file(self) -> None:
        for name, file, load, save in STORES:
            with self.subTest(name):
                mod = importlib.import_module(name)
                path = store_file(mod, file, self.d)
                path.write_bytes(DAMAGED)
                getattr(mod, save)(self.d, getattr(mod, load)(self.d))
                self.assertEqual(kept_copies(path), [DAMAGED])
                json.loads(path.read_text(encoding="utf-8"))  # and Z9 goes on with a good one

    def test_no_store_saves_over_a_file_it_could_not_open(self) -> None:
        for name, file, load, save in STORES:
            with self.subTest(name):
                mod = importlib.import_module(name)
                path = store_file(mod, file, self.d)
                getattr(mod, save)(self.d, getattr(mod, load)(self.d))
                before = path.read_bytes()
                path.write_bytes(before + b"\n")
                with cannot_open(path), self.assertRaises(common.KeyedError) as refused:
                    getattr(mod, save)(self.d, getattr(mod, load)(self.d))
                self.assertEqual(refused.exception.refusal()["error_key"], "fileErrUnreadable")
                self.assertEqual(path.read_bytes(), before + b"\n")
                getattr(mod, save)(self.d, getattr(mod, load)(self.d))  # it works again by itself

    def test_the_file_helpers_do_the_same(self) -> None:
        for name, load, save in HELPERS:
            with self.subTest(name):
                mod = importlib.import_module(name)
                read, write = getattr(mod, load), getattr(mod, save)
                path = self.d / f"{name}.json"
                path.write_bytes(DAMAGED)
                self.assertEqual(read(path, {}), {})
                read(path, {})  # read twice, kept once
                write(path, {"new": 1})
                self.assertEqual((kept_copies(path), read(path, {})), ([DAMAGED], {"new": 1}))
                with cannot_open(path):
                    read(path, {})
                    with self.assertRaises(common.KeyedError):
                        write(path, {})
                self.assertEqual(read(path, {}), {"new": 1})
                write(path, {"new": 2})
                self.assertEqual(read(path, {}), {"new": 2})

    def test_a_missing_file_starts_empty_and_a_byte_order_mark_does_no_harm(self) -> None:
        path = self.d / "x.json"
        self.assertEqual(common.read_json(path, {"a": 1}), {"a": 1})
        path.write_bytes(b"\xef\xbb\xbf" + b'{"a": 2}')  # saved by Notepad
        self.assertEqual((common.read_json(path, {}), kept_copies(path)), ({"a": 2}, []))

    def test_a_copy_that_cannot_be_kept_stops_the_save(self) -> None:
        path = self.d / "x.json"
        path.write_bytes(DAMAGED)
        with mock.patch.object(common.tempfile, "mkstemp", side_effect=OSError(28, "No space left on device")):
            common.read_json(path, {})
        with self.assertRaises(common.KeyedError):
            common.write_json(path, {})
        self.assertEqual(path.read_bytes(), DAMAGED)

    def test_the_endpoints_survive_a_file_that_cannot_be_opened(self) -> None:
        st = rmm._load_state(self.d)
        st["agents"]["a1"] = {"agent_id": "a1", "hostname": "syn-pc", "token_hash": rmm._sha256_hex("secret-token")}
        rmm._save_state(self.d, st)
        path = self.d / "rmm_agents.json"
        good = path.read_bytes()
        with cannot_open(path):
            for call in (lambda: rmm.authenticate_rmm_agent(self.d, "Bearer secret-token"), lambda: rmm.list_rmm_agents(self.d)):
                with self.assertRaises(common.KeyedError):  # not "revoked", and not "no endpoints"
                    call()
        self.assertEqual(path.read_bytes(), good)
        self.assertEqual(rmm.authenticate_rmm_agent(self.d, "Bearer secret-token")["agent_id"], "a1")
        self.assertIn("a1", rmm._load_state_ro(self.d)["agents"])  # and the failed read was not remembered

    def test_known_devices_stay_known(self) -> None:
        nodes = [{"mac": "02:00:00:00:00:01", "ip": "192.0.2.1", "label": "syn-1"}]
        rogue.evaluate_rogue_devices(self.d, nodes)
        nodes.append({"mac": "02:00:00:00:00:02", "ip": "192.0.2.2", "label": "syn-2"})
        rogue.evaluate_rogue_devices(self.d, nodes)
        path = self.d / "rogue_macs.json"
        good = path.read_bytes()
        with cannot_open(path), self.assertRaises(common.KeyedError):
            rogue.evaluate_rogue_devices(self.d, nodes)
        self.assertEqual(path.read_bytes(), good)
        self.assertFalse(json.loads(good)["known"]["02:00:00:00:00:02"]["acked"])

    def test_after_a_damaged_list_no_device_is_approved_by_itself(self) -> None:
        (self.d / "rogue_macs.json").write_bytes(DAMAGED)
        res = rogue.evaluate_rogue_devices(self.d, [{"mac": "02:00:00:00:00:02", "ip": "192.0.2.2", "label": "syn-2"}])
        self.assertEqual([f["mac"] for f in res["newFindings"]], ["02:00:00:00:00:02"])

    def test_the_guest_password_stays(self) -> None:
        settings.save_guest_wifi_config(self.d, {"ssid": "syn-guest", "password": "syn-guest-pass"})
        path = self.d / "v47_guest_wifi.json"
        good = path.read_bytes()
        with cannot_open(path), self.assertRaises(common.KeyedError):
            settings.get_guest_wifi_config(self.d)
        self.assertEqual(path.read_bytes(), good)
        self.assertEqual(settings.get_guest_wifi_config(self.d)["config"]["password"], "syn-guest-pass")

    def test_configurations_read_in_other_ways(self) -> None:
        import lannoc_client_networks as auto
        import lannoc_backup_offsite as offsite
        import lannoc_config_backup as cfg_backup
        import lannoc_device_history as health
        import lannoc_tls as tls
        for path, change in (
            (offsite._cfg_path(self.d), lambda: offsite.save_offsite_config(self.d, {"keep_count": 5})),
            (modules_cfg._store_path(self.d), lambda: modules_cfg.save_modules_config(self.d, {"profile": "homelab", "modules": {}})),
            (auto._workspaces_index_path(self.d), lambda: auto.save_workspace({}, self.d, {"name": "syn"})),
            (health._dev_hist_path(self.d), lambda: health.record_topology_changes(
                self.d, {"nodes": [{"id": "n1", "ip": "192.0.2.1"}]}, {"nodes": [{"id": "n1", "ip": "192.0.2.2"}]})),
        ):
            with self.subTest(path.name):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(DAMAGED)
                with cannot_open(path), contextlib.suppress(common.KeyedError):
                    change()
                self.assertEqual(path.read_bytes(), DAMAGED)
                change()
                self.assertEqual(kept_copies(path), [DAMAGED])
        manager = tls.TlsServerManager(self.d, None)
        manager.save_config({"domain": "syn.example"})
        manager.config_path.write_bytes(DAMAGED)
        manager.save_config(manager.load_config())
        self.assertEqual(kept_copies(manager.config_path), [DAMAGED])
        meta = self.d / "dev"
        meta.mkdir()
        cfg_backup._meta_path(meta).write_bytes(DAMAGED)
        self.assertEqual(cfg_backup._read_meta(meta), {})
        self.assertEqual(kept_copies(cfg_backup._meta_path(meta)), [DAMAGED])

    def test_a_damaged_key_is_not_replaced(self) -> None:
        import lannoc_cve_laps as laps
        import lannoc_acme
        import lannoc_tls as tls
        path = self.d / "laps_master.key"
        key = laps._laps_master_key(self.d)
        good = path.read_bytes()
        path.write_bytes(good[:30])
        with self.assertRaises(common.KeyedError) as refused:
            laps._laps_master_key(self.d)
        self.assertEqual((refused.exception.refusal()["error_key"], path.read_bytes()), ("fileErrDamaged", good[:30]))
        path.write_bytes(good)
        self.assertEqual(laps._laps_master_key(self.d), key)
        path = self.d / "account.key"
        path.write_bytes(DAMAGED)
        lannoc_acme.AcmeV2Client("https://acme.invalid/directory", path, lannoc_acme.AcmeChallengeStore())
        self.assertEqual(kept_copies(path), [DAMAGED])

    def test_the_event_history_is_not_replaced(self) -> None:
        from lannoc_history import HistoryStore
        path = self.d / "history.json"
        HistoryStore(path).add_event("online", "n1", "syn-1", "first", "2026-01-01T00:00:00Z")
        good = path.read_bytes()
        with cannot_open(path):
            store = HistoryStore(path)
            store.add_event("online", "n1", "syn-1", "second", "2026-01-01T00:01:00Z")
        self.assertEqual(path.read_bytes(), good)
        store.add_event("online", "n1", "syn-1", "third", "2026-01-01T00:02:00Z")
        self.assertEqual([e["detail"] for e in json.loads(path.read_text(encoding="utf-8"))["events"]][-1], "first")
        path.write_bytes(DAMAGED)
        HistoryStore(path).add_event("online", "n1", "syn-1", "new", "2026-01-01T00:03:00Z")
        self.assertEqual(kept_copies(path), [DAMAGED])


class DamagedFilesAreTold(LiveServerCase):
    def test_the_backup_check_and_an_alert_name_the_file(self) -> None:
        (self.d / "rogue_macs.json").write_bytes(DAMAGED)
        with mock.patch.object(self.sm._alerts, "notify") as notify:
            self.call("GET", "/api/noc/rogue")
        self.assertEqual([c.args[0] for c in notify.call_args_list], ["data_file_damaged"])
        rows = self.call("GET", "/api/v41/backup-audit")[1]["checks"]
        row = next(r for r in rows if r["name"] == "rogue_macs.json")
        self.assertEqual((row["status"], row["detailKey"]), ("missing", "v41BaKept"))
        self.assertTrue((self.d / row["detailParams"]["file"]).is_file())

    def test_a_refused_save_says_why(self) -> None:
        self.call("POST", "/api/v47/guest-wifi", {"ssid": "syn", "password": "syn-guest-pass"})
        with cannot_open(self.d / "v47_guest_wifi.json"):
            status, body = self.call("POST", "/api/v47/guest-wifi", {"ssid": "other"})
        self.assertEqual((status, body.get("error_key")), (400, "fileErrUnreadable"))

    def test_a_damaged_map_is_kept(self) -> None:
        path = self.sm.TOPOLOGY_PATH
        path.write_bytes(DAMAGED)
        self.sm.save_topology({"meta": {}, "nodes": [], "links": []})
        self.assertEqual(kept_copies(path), [DAMAGED])

    def test_a_kept_copy_is_not_served(self) -> None:
        name = "rmm_agents.json.damaged-20260101-000000"
        (self.d / name).write_bytes(DAMAGED)
        self.assertNotIn(b"syn-pc", self.raw("GET", "/" + name)[-1])


if __name__ == "__main__":
    unittest.main()
