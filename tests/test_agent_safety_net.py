"""Batch 1 safety net for the Rust agent split: CLI inventory and synthetic OS telemetry report contracts."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import re
import unittest
from pathlib import Path

import z9_rmm_agent as R
from _rust_src import find_rust_file_containing
from live_server import LiveServerCase

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
OS_SAMPLES = ("windows", "macos", "linux")


def _parse_telemetry_fields() -> dict[str, str]:
    """Parse `pub struct TelemetryReport { pub name: Type, ... }` from whichever Rust file holds it."""
    src = find_rust_file_containing("pub struct TelemetryReport {", ROOT)
    body = src[src.index("pub struct TelemetryReport {"):]
    body = body[:body.index("\n}")]
    fields: dict[str, str] = {}
    for m in re.finditer(r"^\s*pub\s+([a-z0-9_]+)\s*:\s*([^,\n]+),", body, re.M):
        fields[m.group(1)] = m.group(2).strip()
    return fields


def _type_matches(rust_type: str, val: object) -> bool:
    if rust_type.startswith("Option<") and val is None:
        return True
    inner = rust_type[7:-1].strip() if rust_type.startswith("Option<") and rust_type.endswith(">") else rust_type
    if inner == "String":
        return isinstance(val, str)
    if inner in ("f32", "f64"):
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if inner in ("u32", "u64", "i32", "i64", "usize"):
        return isinstance(val, int) and not isinstance(val, bool)
    if inner == "bool":
        return isinstance(val, bool)
    if inner.startswith("Vec<"):
        return isinstance(val, list)
    return True


class AgentSafetyNetTests(LiveServerCase):
    def test_cli_inventory_covers_every_subcommand(self) -> None:
        inv_path = ROOT / "agent-rust" / "cli_inventory.txt"
        self.assertTrue(inv_path.is_file(), "agent-rust/cli_inventory.txt is missing")
        inv_lines = [ln for ln in inv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        inv_cmds = {ln.split(" | ")[0].strip() for ln in inv_lines if not ln.startswith("  ")}
        src = find_rust_file_containing("enum Commands {", ROOT)
        body = src[src.index("enum Commands {"):]
        body = body[:body.index("\n}")]
        variants = re.findall(r"^\s{4}([A-Z][A-Za-z0-9]*)\s*(?:\{|,)", body, re.M)
        self.assertTrue(variants)
        for v in variants:
            kebab = re.sub(r"(?<!^)(?=[A-Z])", "-", v).lower()
            self.assertIn(kebab, inv_cmds, f"Subcommand {kebab!r} missing from agent-rust/cli_inventory.txt")

    def test_synthetic_os_reports_match_rust_struct_and_server_accepts_them(self) -> None:
        rust_fields = _parse_telemetry_fields()
        self.assertGreaterEqual(len(rust_fields), 25)
        optional_skip = {"updates_scan_age_sec", "event_logs", "open_connections", "dns_queries", "file_hashes"}

        for os_name in OS_SAMPLES:
            path = FIXTURES / f"agent_report_{os_name}.json"
            self.assertTrue(path.is_file(), f"Missing fixture {path.name}")
            report = json.loads(path.read_text(encoding="utf-8"))

            # 1. Exact field name & JSON type parity against Rust TelemetryReport.
            for fname, rtype in rust_fields.items():
                if fname not in report:
                    self.assertIn(fname, optional_skip, f"{path.name} missing required TelemetryReport field {fname!r}")
                    continue
                self.assertTrue(
                    _type_matches(rtype, report[fname]),
                    f"{path.name}: field {fname!r} ({report[fname]!r}) does not match Rust type {rtype}",
                )
            extra = set(report) - set(rust_fields)
            self.assertEqual(extra, set(), f"{path.name} has unknown fields not in TelemetryReport: {extra}")

            # 2. Live server accepts the report over POST /api/v56/rmm-agent/telemetry.
            tok = R.create_enrollment_token(self.d, allow_remote_exec=False)["enroll_token"]
            reg = R.register_rmm_agent(
                self.d,
                {"enroll_token": tok, "hostname": report["hostname"], "os": os_name, "allow_remote_exec": False},
            )
            self.assertTrue(reg["ok"], reg)
            st, resp = self.call(
                "POST",
                "/api/v56/rmm-agent/telemetry",
                report,
                token=False,
                headers={"Authorization": f"Bearer {reg['agent_token']}"},
            )
            self.assertEqual(st, 200, (os_name, resp))
            self.assertTrue(resp.get("ok"), (os_name, resp))

            # 3. Verify server stored the key fields from the report.
            state = R._load_state(self.d)
            ag = state["agents"][reg["agent_id"]]
            self.assertEqual(ag["hostname"], report["hostname"])
            self.assertEqual(ag["os"], os_name)
            self.assertEqual(ag["arch"], report["arch"])
            self.assertEqual(ag["serial_number"], report["serial_number"])
            self.assertEqual(ag["features"], report["features"])


if __name__ == "__main__":
    unittest.main()
