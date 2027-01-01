"""The MCP server (/api/mcp) with synthetic devices, tickets and endpoints: both handshakes, the rights of a token, and the audit log."""
from __future__ import annotations

import _paths  # noqa: F401
import json

from live_server import LiveServerCase

META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


class McpServerTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_store as store
        self.save_map({"meta": {"version": "1"}, "nodes": [
            {"id": "n1", "label": "Synthetic NAS", "ip": "192.0.2.20", "ips": ["192.0.2.20"], "online": True, "room": "Rack", "snmpCommunity": "syn-hidden-1"},
            {"id": "n2", "label": "Synthetic Printer", "ip": "192.0.2.21", "ips": ["192.0.2.21"], "online": False}], "links": []})
        with store._STATE_LOCK:
            st = store._load_state(self.d)
            st["agents"] = {
                "ag_a": {"agent_id": "ag_a", "hostname": "syn-pc-a", "customer_id": "cust_a", "customer_name": "Synthetic A", "os": "windows", "last_seen": "", "token_hash": "syn-hidden-2",
                         "telemetry": {"cpu_pct": 12, "services": [{"name": "Spooler", "status": "stopped"}], "critical_events": [],
                                       "available_updates": [{"id": "KB1", "severity": "security"}, {"id": "KB2"}]}},
                "ag_b": {"agent_id": "ag_b", "hostname": "syn-pc-b", "customer_id": "cust_b", "customer_name": "Synthetic B", "os": "linux", "telemetry": {}},
            }
            store._save_state(self.d, st)
        for cid in ("a", "b") if not self.call("GET", "/api/v57/tickets")[1]["tickets"] else ():
            self.assertEqual(self.call("POST", "/api/v57/tickets/create", {"title": f"Synthetic ticket {cid}", "customer_id": f"cust_{cid}", "description": "x" * 50})[0], 200)
        self.assertEqual(self.call("POST", "/api/mcp/config", {"enabled": True})[0], 200)

    def make(self, **more: object) -> tuple[str, str]:
        st, res = self.call("POST", "/api/v65/api-tokens/create", {"name": "Synthetic AI", "read_only": True, **more})
        self.assertEqual(st, 200, res)
        return res["token"], res["record"]["id"]

    def rpc(self, tok: str, method: str, params: dict | None = None, headers: dict | None = None, **more: object) -> tuple[int, dict]:
        body = {"jsonrpc": "2.0", "id": 7, "method": method, **({"params": params} if params is not None else {}), **more}
        st, raw, _ = self.raw("POST", "/api/mcp", body, token=False, headers={"Authorization": f"Bearer {tok}", **(headers or {})})
        return st, json.loads(raw.decode("utf-8") or "{}")

    def tool(self, tok: str, name: str, **args: object) -> tuple[bool, object]:
        st, res = self.rpc(tok, "tools/call", {"name": name, "arguments": args})
        self.assertEqual(st, 200, res)
        text = res["result"]["content"][0]["text"]
        return not res["result"]["isError"], json.loads(text) if not res["result"]["isError"] else text

    def test_an_older_ai_connects_and_reads(self) -> None:
        tok, _ = self.make()
        for version, back in (("2025-03-26", "2025-03-26"), ("2025-11-25", "2025-11-25"), ("1999-01-01", "2025-11-25")):
            st, res = self.rpc(tok, "initialize", {"protocolVersion": version, "capabilities": {}, "clientInfo": {"name": "syn"}})
            self.assertEqual((st, res["result"]["protocolVersion"]), (200, back))
        self.assertEqual(self.raw("POST", "/api/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"}, token=False, headers={"Authorization": f"Bearer {tok}"})[:2], (202, b""))
        self.assertEqual(self.rpc(tok, "ping")[1]["result"], {})
        tools = self.rpc(tok, "tools/list")[1]["result"]["tools"]
        self.assertTrue(all(t["annotations"]["readOnlyHint"] and t["inputSchema"]["type"] == "object" for t in tools))
        for name in (t["name"] for t in tools):
            args = {"get_device": {"device": "n1"}, "get_ticket": {"ticket": "Synthetic ticket a"}, "get_endpoint": {"endpoint": "syn-pc-a"}}.get(name, {})
            ok, res = self.tool(tok, name, **args)
            self.assertTrue(ok, f"{name}: {res}")
            self.assertNotIn("syn-hidden", json.dumps(res), name)

    def test_what_the_answers_say(self) -> None:
        tok, _ = self.make()
        self.assertEqual(self.tool(tok, "network_summary")[1]["offline"], 1)
        self.assertEqual([d["id"] for d in self.tool(tok, "list_devices", status="offline")[1]["devices"]], ["n2"])
        res = self.tool(tok, "list_devices", search="synthetic", limit=1)[1]
        self.assertEqual((res["total"], res["shown"], len(res["devices"])), (2, 1, 1))
        self.assertEqual(self.tool(tok, "get_device", device="synthetic nas")[1]["room"], "Rack")
        sick = self.tool(tok, "list_endpoints", status="needs_attention")[1]["endpoints"]
        self.assertEqual([(e["hostname"], e["stopped_services"], e["updates_waiting"], e["security_updates_waiting"]) for e in sick], [("syn-pc-a", ["Spooler"], 2, 1)])
        self.assertEqual(self.tool(tok, "list_tickets")[1]["total"], 2)
        self.assertEqual(self.tool(tok, "list_tickets", status="closed")[1]["total"], 0)
        for name, args in (("get_device", {"device": "nothing"}), ("get_device", {}), ("list_devices", {"limit": "many"})):
            self.assertFalse(self.tool(tok, name, **args)[0], name)

    def test_the_newest_revision(self) -> None:
        tok, _ = self.make()
        head = lambda m, **more: {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": m, **more}  # noqa: E731
        st, res = self.rpc(tok, "server/discover", {"_meta": META}, head("server/discover"))
        self.assertEqual((st, res["result"]["resultType"], res["result"]["supportedVersions"][0]), (200, "complete", "2026-07-28"))
        st, res = self.rpc(tok, "tools/list", {"_meta": META}, head("tools/list"))
        self.assertEqual((st, res["result"]["cacheScope"]), (200, "private"))
        st, res = self.rpc(tok, "tools/call", {"_meta": META, "name": "network_summary", "arguments": {}}, head("tools/call", **{"Mcp-Name": "network_summary"}))
        self.assertEqual((st, res["result"]["isError"]), (200, False))
        for method, meta, headers, status, code in (
                ("tools/list", META, {}, 400, -32020),
                ("tools/list", META, head("tools/call"), 400, -32020),
                ("tools/list", {**META, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}, {}, 400, -32022),
                ("tools/list", {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}, head("tools/list"), 400, -32602),
                ("tools/list", {}, head("tools/list"), 400, -32602),
                ("ping", META, head("ping"), 404, -32601)):
            st, res = self.rpc(tok, method, {"_meta": meta}, headers)
            self.assertEqual((st, res["error"]["code"]), (status, code), (method, headers))

    def test_messages_that_make_no_sense(self) -> None:
        tok, _ = self.make()
        hdr = {"Authorization": f"Bearer {tok}"}
        for body, status, code in ((b"{", 400, -32700), (b"[]", 400, -32600), (b'"x"', 400, -32600), ({"id": 1, "method": "ping"}, 400, -32600),
                                   ({"jsonrpc": "2.0", "id": True, "method": "ping"}, 400, -32600), ({"jsonrpc": "2.0", "id": 1, "method": ["x"]}, 400, -32600)):
            st, raw, _ = self.raw("POST", "/api/mcp", body, token=False, headers=hdr)
            self.assertEqual((st, json.loads(raw)["error"]["code"]), (status, code), body)
        self.assertEqual(self.rpc(tok, "tools/call", {"name": "delete_everything"})[1]["error"]["code"], -32602)
        self.assertEqual(self.rpc(tok, "tools/call", {"name": "list_devices", "arguments": [1]})[1]["error"]["code"], -32602)
        self.assertEqual(self.rpc(tok, "resources/list")[1]["error"]["code"], -32601)
        st, raw, _ = self.raw("POST", "/api/mcp", [{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"}], token=False, headers=hdr)
        self.assertEqual((st, json.loads(raw)), (200, [{"jsonrpc": "2.0", "id": 1, "result": {}}]))
        st, _, got = self.raw("GET", "/api/mcp", token=False, headers=hdr)
        self.assertEqual((st, got["Allow"]), (405, "POST"))

    def test_who_may_ask(self) -> None:
        ask = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        self.assertEqual(self.raw("POST", "/api/mcp", ask, token=False)[0], 401)
        self.assertEqual(self.raw("POST", "/api/mcp", ask)[0], 401, "a person's session is not a token")
        tok, tid = self.make()
        self.assertEqual(self.rpc(tok, "ping", headers={"Origin": "https://other.invalid"})[0], 403)
        self.assertEqual(self.raw("POST", "/api/mcp/config", {"enabled": False}, token=False, headers={"Authorization": f"Bearer {tok}"})[0], 403)
        self.assertEqual(self.raw("GET", "/api/mcp/config", token=False, headers={"Authorization": f"Bearer {tok}"})[0], 403)
        self.call("POST", "/api/mcp/config", {"enabled": False})
        self.assertEqual(self.rpc(tok, "ping")[0], 403, "turned off")
        self.call("POST", "/api/mcp/config", {"enabled": True})
        self.assertEqual(self.rpc(tok, "ping")[0], 200)
        self.call("POST", "/api/v65/api-tokens/revoke", {"id": tid})
        self.assertEqual(self.rpc(tok, "ping")[0], 401)

    def test_a_token_for_one_customer(self) -> None:
        tok, _ = self.make(customer_ids=["cust_a"])
        names = {t["name"] for t in self.rpc(tok, "tools/list")[1]["result"]["tools"]}
        self.assertEqual(names, {"list_tickets", "get_ticket", "list_endpoints", "get_endpoint", "list_hosts"})
        self.assertFalse(self.tool(tok, "list_devices")[0])
        self.assertEqual([e["hostname"] for e in self.tool(tok, "list_endpoints")[1]["endpoints"]], ["syn-pc-a"])
        self.assertEqual([x["title"] for x in self.tool(tok, "list_tickets")[1]["tickets"]], ["Synthetic ticket a"])
        self.assertFalse(self.tool(tok, "get_endpoint", endpoint="ag_b")[0])
        self.assertFalse(self.tool(tok, "get_ticket", ticket="Synthetic ticket b")[0])

    def test_proxmox_nodes_are_among_the_hosts(self) -> None:
        from synthetic_proxmox import SECRET, TOKEN, SyntheticProxmox
        tok, _ = self.make(customer_ids=["cust_a"])
        with SyntheticProxmox():
            for host, cust in (("cluster.syn.invalid", "cust_a"), ("single.syn.invalid", "cust_b")):
                self.assertEqual(self.call("POST", "/api/proxmox-hosts/save", {"host": host, "tokenId": TOKEN, "tokenSecret": SECRET, "customerId": cust})[0], 200)
            hosts = self.tool(tok, "list_hosts", search="proxmox")[1]["hosts"]
        (self.d / "proxmox_hosts.json").unlink()
        self.assertEqual([(h["name"], h["online"]) for h in hosts], [("syn-pve1", True), ("syn-pve2", True), ("syn-pve3", False)])

    def test_a_module_that_is_off_stays_closed(self) -> None:
        tok, _ = self.make()
        self.addCleanup(self.call, "POST", "/api/v56/modules/save", {"modules": {"rmm": True}})
        self.call("POST", "/api/v56/modules/save", {"modules": {"rmm": False}})
        ok, said = self.tool(tok, "list_endpoints")
        self.assertFalse(ok)
        self.assertIn("turned off", said)

    def test_every_question_is_in_the_audit_log(self) -> None:
        from z9_rmm_store import read_rmm_audit
        tok, tid = self.make()
        self.tool(tok, "list_devices", search="printer")
        self.tool(tok, "get_ticket", ticket="no such")
        rows = [r for r in read_rmm_audit(self.d, limit=200) if r.get("action") == "mcp_question" and r.get("token_id") == tid]
        self.assertEqual(sorted(r["detail"] for r in rows), ['get_ticket {"ticket": "no such"}', 'list_devices {"search": "printer"}'])
        self.assertEqual({r["actor"] for r in rows}, {"API Token: Synthetic AI"})
