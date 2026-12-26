"""End-to-end live HTTP tests for pushing chosen devices to NetBox, Snipe-IT, and Atlassian JSM Assets.

Uses a real local HTTP mock server to exercise:
1. Preview (creates, safe updates, and remote-edit protection)
2. Admin + fresh Step-Up confirmation gate on push-apply (403 without fresh confirmation)
3. Real create & update HTTP calls (POST / PATCH / PUT)
4. Remote-edit protection: a field modified remotely is NEVER overwritten by Z9
5. Structured error reporting when the remote API returns HTTP 500
"""
from __future__ import annotations

import http.server
import json
import threading
import unittest
from typing import Any

import live_server


class _MockCmdbState:
    def __init__(self) -> None:
        self.netbox: dict[str, dict[str, Any]] = {}
        self.netbox_ifaces: list[dict[str, Any]] = []
        self.netbox_ips: list[dict[str, Any]] = []
        self.snipeit: dict[str, dict[str, Any]] = {}
        self.jsm: dict[str, dict[str, Any]] = {}
        self.next_id = 100
        self.fail_next_post = False
        self.requests: list[tuple[str, str, Any]] = []


def _start_mock_server(state: _MockCmdbState) -> tuple[http.server.HTTPServer, str]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Any:
            ln = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(ln).decode("utf-8") or "{}") if ln else {}

        def do_GET(self) -> None:
            p = self.path.split("?", 1)[0]
            state.requests.append(("GET", p, None))
            if p == "/api/dcim/devices/":
                vals = list(state.netbox.values())
                self._send(200, {"count": len(vals), "results": vals})
            elif p == "/api/dcim/sites/" and "slug=" in self.path:
                self._send(200, {"count": 0, "results": []})
            elif p == "/api/dcim/sites/":
                self._send(200, {"count": 1, "results": [{"id": 1, "name": "default"}]})
            elif p == "/api/dcim/device-types/":
                self._send(200, {"count": 2, "results": [{"id": 1, "model": "Generic"}, {"id": 22, "model": "Catalyst-2960"}]})
            elif p == "/api/dcim/device-roles/":
                self._send(200, {"count": 2, "results": [{"id": 1, "name": "default"}, {"id": 33, "name": "Access Switch"}]})
            elif p == "/api/v1/hardware":
                vals = list(state.snipeit.values())
                self._send(200, {"total": len(vals), "rows": vals})
            elif p == "/api/v1/statuslabels":
                self._send(200, {"total": 2, "rows": [{"id": 1, "name": "Ready"}, {"id": 44, "name": "Deployed"}]})
            elif p == "/api/v1/models":
                self._send(200, {"total": 2, "rows": [{"id": 1, "name": "default"}, {"id": 55, "name": "Switch-Model"}]})
            elif "/objecttype/12/attributes" in p:
                self._send(200, [  # Atlassian answers with a bare list here
                    {"id": "101", "name": "Device", "label": True},
                    {"id": "102", "name": "Serial"},
                    {"id": "103", "name": "IP Address"},
                    {"id": "104", "name": "Notes"},
                ])
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            p = self.path.split("?", 1)[0]
            body = self._read_json()
            state.requests.append(("POST", p, body))
            if state.fail_next_post:
                state.fail_next_post = False
                self._send(500, {"error": "upstream exploded"})
                return
            if p == "/api/dcim/devices/":
                state.next_id += 1
                rid = str(state.next_id)
                rec = {
                    "id": int(rid), "name": body.get("name", ""), "serial": body.get("serial", ""),
                    "comments": body.get("comments", ""),
                    "device_type": body.get("device_type"), "role": body.get("role"),
                }
                state.netbox[rid] = rec
                self._send(201, rec)
            elif p == "/api/dcim/interfaces/":
                state.next_id += 1
                iface = {"id": state.next_id, **body}
                state.netbox_ifaces.append(iface)
                self._send(201, iface)
            elif p == "/api/ipam/ip-addresses/":
                state.next_id += 1
                iprec = {"id": state.next_id, **body}
                state.netbox_ips.append(iprec)
                self._send(201, iprec)
            elif p == "/api/v1/hardware":
                state.next_id += 1
                rid = str(state.next_id)
                rec = {
                    "id": int(rid), "name": body.get("name", ""), "serial": body.get("serial", ""),
                    "notes": body.get("notes", ""),
                    "model_id": body.get("model_id"), "status_id": body.get("status_id"),
                }
                state.snipeit[rid] = rec
                self._send(200, {"status": "success", "payload": rec})
            elif "/object/aql" in p:
                vals = list(state.jsm.values())
                self._send(200, {"values": vals, "isLast": True, "total": len(vals)})
            elif "/object/create" in p:
                state.next_id += 1
                rid = str(state.next_id)
                attrs = body.get("attributes") or []
                label = next((a["objectAttributeValues"][0]["value"] for a in attrs if str(a["objectTypeAttributeId"]) == "101"), rid)
                rec = {"id": rid, "label": label, "attributes": attrs}
                state.jsm[rid] = rec
                self._send(201, rec)
            else:
                self._send(404, {"error": "not found"})

        def do_PATCH(self) -> None:
            p = self.path.split("?", 1)[0]
            body = self._read_json()
            state.requests.append(("PATCH", p, body))
            if p.startswith("/api/dcim/devices/"):
                rid = p.rstrip("/").split("/")[-1]
                state.netbox[rid].update(body)
                self._send(200, state.netbox[rid])
            elif p.startswith("/api/v1/hardware/"):
                rid = p.rstrip("/").split("/")[-1]
                state.snipeit[rid].update(body)
                self._send(200, {"status": "success", "payload": state.snipeit[rid]})
            else:
                self._send(404, {"error": "not found"})

        def do_PUT(self) -> None:
            p = self.path.split("?", 1)[0]
            body = self._read_json()
            state.requests.append(("PUT", p, body))
            if "/object/" in p:
                rid = p.rstrip("/").split("/")[-1]
                rec = state.jsm[rid]
                existing = {str(a["objectTypeAttributeId"]): a for a in rec.get("attributes") or []}
                for a in body.get("attributes") or []:
                    existing[str(a["objectTypeAttributeId"])] = a
                rec["attributes"] = list(existing.values())
                self._send(200, rec)
            else:
                self._send(404, {"error": "not found"})

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class TestCmdbAndJsmPushLive(live_server.LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        self.mock_state = _MockCmdbState()
        self.mock_srv, self.mock_url = _start_mock_server(self.mock_state)
        self.step = {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}
        self.save_map({
            "meta": {"version": 1},
            "nodes": [
                {"id": "srv-1", "label": "Core-Server", "ips": ["192.168.50.10"], "asset": {"serial": "SN-001"}, "notes": "Rack A1"},
                {"id": "sw-2", "label": "Access-Switch", "ips": ["192.168.50.20"], "asset": {"serial": "SN-002"}, "notes": "Floor 2"},
            ],
            "links": [],
        })

    def tearDown(self) -> None:
        self.mock_srv.shutdown()
        self.mock_srv.server_close()

    def test_netbox_create_update_remote_edit_protection_and_stepup_gate(self) -> None:
        # Configure NetBox pointing at mock server
        st_c, _ = self.call("POST", "/api/v49/cmdb/config", {
            "enabled": True, "provider": "netbox", "baseUrl": self.mock_url, "apiToken": "nb-tok-123", "siteSlug": "default",
        })
        self.assertEqual(st_c, 200)

        # Step-Up gate: apply without fresh confirmation returns 403
        st_no, res_no = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["srv-1"]})
        self.assertEqual(st_no, 403)
        self.assertTrue(res_no.get("step_up_required"))

        # Preview shows 1 create
        st_pv, pv = self.call("POST", "/api/v49/cmdb/push-preview", {"deviceIds": ["srv-1"]})
        self.assertEqual(st_pv, 200)
        self.assertEqual(len(pv["creates"]), 1)

        # Apply creates srv-1 in NetBox
        st_ap, ap = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["srv-1"]}, headers=self.step)
        self.assertEqual(st_ap, 200)
        self.assertEqual(len(ap["created"]), 1)
        rid = ap["created"][0]["remote_id"]
        self.assertEqual(self.mock_state.netbox[rid]["comments"], "Rack A1")

        # Now: (1) Someone edits serial DIRECTLY in NetBox, (2) Z9 edits BOTH serial and notes
        self.mock_state.netbox[rid]["serial"] = "MANUALLY-FIXED-IN-NETBOX"
        self.save_map({
            "meta": {"version": 2},
            "nodes": [
                {"id": "srv-1", "label": "Core-Server", "ips": ["192.168.50.10"], "asset": {"serial": "SN-Z9-NEW"}, "notes": "Rack A1 Updated"},
            ],
            "links": [],
        })
        st_pv2, pv2 = self.call("POST", "/api/v49/cmdb/push-preview", {"deviceIds": ["srv-1"]})
        self.assertEqual(st_pv2, 200)
        self.assertEqual(len(pv2["updates"]), 1)
        self.assertEqual(pv2["updates"][0]["fields"], {"notes": "Rack A1 Updated"})
        self.assertEqual(len(pv2["skippedRemoteEdits"]), 1)
        self.assertEqual(pv2["skippedRemoteEdits"][0]["field"], "serial")

        # Apply updates comments ONLY and NEVER overwrites the manually edited serial!
        st_ap2, ap2 = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["srv-1"]}, headers=self.step)
        self.assertEqual(st_ap2, 200)
        self.assertEqual(self.mock_state.netbox[rid]["comments"], "Rack A1 Updated")
        self.assertEqual(self.mock_state.netbox[rid]["serial"], "MANUALLY-FIXED-IN-NETBOX")

    def test_a_site_that_is_not_there_is_refused_and_not_guessed(self) -> None:
        self.call("POST", "/api/v49/cmdb/config", {"enabled": True, "provider": "netbox", "baseUrl": self.mock_url, "apiToken": "nb-tok-123", "siteSlug": "typo"})
        for path in ("push-preview", "push-apply"):
            st, res = self.call("POST", f"/api/v49/cmdb/{path}", {"deviceIds": ["srv-1"]}, headers=self.step)
            self.assertEqual((st, res.get("error_key")), (400, "cmdbErrMissing"), res)
        self.assertEqual(self.mock_state.netbox, {})

    def test_the_surest_mark_finds_the_record(self) -> None:
        from lannoc_cmdb_push import match_remote_record
        node = {"id": "n", "label": "nas.syn", "ips": ["192.0.2.5"], "asset": {"serial": "S1"}}
        rows = [{"id": "1", "name": "nas.other"}, {"id": "2", "name": "old", "serial": "S1"}, {"id": "3", "name": "nas.syn", "ip": "192.0.2.5"}]
        self.assertEqual(match_remote_record(node, {}, rows)["id"], "2")
        self.assertEqual(match_remote_record(node, {}, [rows[0], rows[2]])["id"], "3")
        self.assertIsNone(match_remote_record({"id": "n", "label": "nas"}, {}, [rows[0], rows[2]]), "two are called nas")

    def test_snipeit_create_and_upstream_error_reporting(self) -> None:
        self.call("POST", "/api/v49/cmdb/config", {
            "enabled": True, "provider": "snipeit", "baseUrl": self.mock_url, "apiToken": "sn-tok-123",
        })
        st_ap, ap = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["sw-2"]}, headers=self.step)
        self.assertEqual(st_ap, 200)
        self.assertEqual(len(ap["created"]), 1)

        # Upstream 500 error is reported cleanly, never swallowed
        self.mock_state.fail_next_post = True
        st_err, err = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["srv-1"]}, headers=self.step)
        self.assertEqual(st_err, 400)
        self.assertFalse(err["ok"])
        self.assertEqual(len(err["errors"]), 1)
        self.assertIn("upstream exploded", err["error"])

    def test_jsm_assets_create_update_and_remote_edit_protection(self) -> None:
        self.call("POST", "/api/v50/jsm-assets/config", {
            "enabled": True, "baseUrl": self.mock_url, "workspaceId": "ws-1", "schemaId": "1",
            "objectTypeId": "12", "email": "noc@example.com", "apiToken": "jsm-tok-123",
        })
        # Step-Up gate enforced
        st_no, _ = self.call("POST", "/api/v50/jsm-assets/push-apply", {"deviceIds": ["srv-1"]})
        self.assertEqual(st_no, 403)

        # Create in JSM Assets
        st_ap, ap = self.call("POST", "/api/v50/jsm-assets/push-apply", {"deviceIds": ["srv-1"]}, headers=self.step)
        self.assertEqual(st_ap, 200)
        self.assertEqual(len(ap["created"]), 1)
        rid = ap["created"][0]["remote_id"]

        # Someone edits Notes (attr 104) directly in JSM Assets; Z9 edits both Notes and Serial
        for a in self.mock_state.jsm[rid]["attributes"]:
            if str(a["objectTypeAttributeId"]) == "104":
                a["objectAttributeValues"] = [{"value": "Edited in JSM"}]
        self.save_map({
            "meta": {"version": 3},
            "nodes": [
                {"id": "srv-1", "label": "Core-Server", "ips": ["192.168.50.10"], "asset": {"serial": "SN-001-REV2"}, "notes": "Z9 Attempt"},
            ],
            "links": [],
        })
        st_ap2, ap2 = self.call("POST", "/api/v50/jsm-assets/push-apply", {"deviceIds": ["srv-1"]}, headers=self.step)
        self.assertEqual(st_ap2, 200)
        self.assertEqual(len(ap2["updated"]), 1)
        self.assertEqual(ap2["updated"][0]["fields"], ["serial"])
        self.assertEqual(len(ap2["skippedRemoteEdits"]), 1)
        self.assertEqual(ap2["skippedRemoteEdits"][0]["field"], "notes")
        # Verify JSM attribute 104 still holds "Edited in JSM"
        attr_104 = next(a["objectAttributeValues"][0]["value"] for a in self.mock_state.jsm[rid]["attributes"] if str(a["objectTypeAttributeId"]) == "104")
        self.assertEqual(attr_104, "Edited in JSM")

    def test_netbox_category_mapping_options_and_ip_assignment(self) -> None:
        self.save_map({
            "meta": {"version": 4},
            "nodes": [
                {"id": "sw-2", "label": "Access-Switch", "category": "switch", "ips": ["192.168.50.20"], "asset": {"serial": "SN-002"}},
            ],
            "links": [],
        })
        st_c, _ = self.call("POST", "/api/v49/cmdb/config", {
            "enabled": True, "provider": "netbox", "baseUrl": self.mock_url, "apiToken": "nb-tok-123", "siteSlug": "default",
            "categoryMappings": {"switch": {"device_type": 22, "role": 33}},
        })
        self.assertEqual(st_c, 200)
        st_g, cfg = self.call("GET", "/api/v49/cmdb/config")
        self.assertEqual(st_g, 200)
        self.assertEqual(cfg["categoryMappings"], {"switch": {"device_type": 22, "role": 33}})

        st_o, opts = self.call("GET", "/api/v49/cmdb/options")
        self.assertEqual(st_o, 200)
        self.assertEqual(opts["provider"], "netbox")
        self.assertTrue(any(x["id"] == 22 for x in opts["device_types"]))
        self.assertTrue(any(x["id"] == 33 for x in opts["roles"]))

        st_ap, ap = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["sw-2"]}, headers=self.step)
        self.assertEqual(st_ap, 200)
        rid = ap["created"][0]["remote_id"]
        self.assertEqual(self.mock_state.netbox[rid]["device_type"], 22)
        self.assertEqual(self.mock_state.netbox[rid]["role"], 33)
        self.assertEqual(ap["created"][0]["ip"], "192.168.50.20/32")
        self.assertEqual(len(self.mock_state.netbox_ifaces), 1)
        self.assertEqual(self.mock_state.netbox_ifaces[0]["name"], "mgmt0")
        self.assertEqual(self.mock_state.netbox_ips[0]["address"], "192.168.50.20/32")
        self.assertEqual(self.mock_state.netbox[rid]["primary_ip4"], self.mock_state.netbox_ips[0]["id"])

    def test_snipeit_category_mapping_and_options(self) -> None:
        self.save_map({
            "meta": {"version": 5},
            "nodes": [
                {"id": "sw-2", "label": "Access-Switch", "category": "switch", "ips": ["192.168.50.20"], "asset": {"serial": "SN-002"}},
            ],
            "links": [],
        })
        st_c, _ = self.call("POST", "/api/v49/cmdb/config", {
            "enabled": True, "provider": "snipeit", "baseUrl": self.mock_url, "apiToken": "sn-tok-123",
            "categoryMappings": {"switch": {"model_id": 55, "status_id": 44}},
        })
        self.assertEqual(st_c, 200)
        st_o, opts = self.call("GET", "/api/v49/cmdb/options")
        self.assertEqual(st_o, 200)
        self.assertEqual(opts["provider"], "snipeit")
        self.assertTrue(any(x["id"] == 55 for x in opts["models"]))
        self.assertTrue(any(x["id"] == 44 for x in opts["statuses"]))

        st_ap, ap = self.call("POST", "/api/v49/cmdb/push-apply", {"deviceIds": ["sw-2"]}, headers=self.step)
        self.assertEqual(st_ap, 200)
        rid = ap["created"][0]["remote_id"]
        self.assertEqual(self.mock_state.snipeit[rid]["model_id"], 55)
        self.assertEqual(self.mock_state.snipeit[rid]["status_id"], 44)


if __name__ == "__main__":
    unittest.main()
