"""Rules, probes, Quick Jobs, portal tickets and the TLS card, against made-up services: what they do with odd input,
with devices that do not answer and with endpoints that are away."""
import _paths  # noqa: F401
import http.server
import json
import socket
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_tickets
import lannoc_custom_probes
import lannoc_endpoint_rules
import lannoc_noc_store
import lannoc_quick_jobs
import lannoc_policies
import lannoc_msp_store
import lannoc_portal_access
import lannoc_rmm_agent
import lannoc_tls
from lannoc_common import KeyedError

# Made for this test only (z9.example.test); the passphrase is "synpass".
ENCRYPTED_KEY = """-----BEGIN ENCRYPTED PRIVATE KEY-----
MIIFNTBfBgkqhkiG9w0BBQ0wUjAxBgkqhkiG9w0BBQwwJAQQO8iinHAAA+/MKZDl
p1/tawICCAAwDAYIKoZIhvcNAgkFADAdBglghkgBZQMEASoEEMSjNOHmO5ESW8Ca
v4j20/4EggTQvqBf7TkabQ3u8TvPMdJOTK7FJXsGDrJHAz6UkCkrUiCKwO25uA3f
qoNo5FpAH91iHPtR8IQEkISm/Jt8Svz7A7ISDz6MkF23HjcpVdB11nXOJAgDOxUh
FaN4OPzknv+ZAnJX56zryKUKJU4OVQ+70KdDsl11ueM9PJOcwv09a3qLxDFdVuLO
NcnSTA77cj5DzdM347+cfikr/LUNJwefKc39jyISTi2ObabwNi7nzsJexfllC0zQ
Fkr+scBZpixr7X1H2d61HvdSP0lUprW/dDNIF1mgRlJhbREDzcPBd/V6kc9QDa80
O/4lv6TIDhdBUCRMyVjexyUH2wos/nb0Uq8zWcfosCwyjit/L12a351m3o2oZ0JR
LZX8vK4c0j2f+WPwweoGR4DcGUcD5sNj7BQ6buxCrU2CqJqY6gr46NAdoD7VEkDs
LaKGSxSasmV/yzPXOO8UNeRjy0kHFREaJxVkH2fcCXJjElguTkw46W8PJkRjDdaL
jZsRvjAsu6uURrixUYEZSm+G2MNIL8wLXNVVlTgQKZvQKdPSiNYjy6bUskpRFhsc
h4c/tTYUbYNkfuNYvwovtzuOcQ99rJ2G42VOuODEUQCQNbHCwq7v4JVBKiH5m8LH
fMQWshE1OmD6qYjivnxSGkUFnWiNw+MA26D8JH/s/hdDaMWtoE+9UsuZxN5tZfcQ
QqUwC7pXFmNvSHWFlR8C3HdT2JVQSOnxSTlotbVsR5oX1SbeIcmEGl8mGE6u1eAo
0KtHCNRi7iE0e14Otm+En4jKL7r9DlU88zDJowIJZkpSghVZmoNhy6VlqcYtS7YY
CokeveAMVmgzOxDO7MIJ9w4mV+uajU5UZzK82kA5VFtRuy8N7RyT/aT22JUMtoTU
c28bdxkDrBe4D7ra45BtrG48mCaJdvzGuep0D9yxv4pflbBMdL5s1OWz4EtWNYAT
5Aj+aX8FHv+l8tFQDjVati6zmukrZYnCd8qw35uvzAdeC8uYhuwWxtFJmj06v3Q0
FAx02Sg4p4DL/AyNr8PhK4AHspOoA4TNcoY53g5L5yywogOI1t9CIbwsSQKeaoju
kQUVRUUxdxCnUBHXPi1dFUBQx5pu2WzmNsKBXQHScenw+zdFH2soSZ9bInS7XxCA
q3Fo5Z27KZdQ7esv3Qbca5Qe8h/eb/Tx01cfSy0DB8BOitYQs5WmiWZ8cCndhMgI
mtXzuBKyJ8vHP68TTc/1PcnAo6JO/WQSIH7SlBteTFPwFLfSDuEcGBYVOW2Gdcc3
P2et/yTvdlTYPIMfx3PV63nY/sTL8ZBmoxM2kbH8RrStqblihrZIH/R/jZHZrUqP
5/9b7fIqdVn3pPN3jurJPAU9C8YbgdMOMm95c7mHnzZ/A/BLenVHDOI21e2rW00C
f6yLeAMk73vy0FRcJLOJsTGuP4FWAUNJoBcezbdgyafZbV6/pYtQ1HKMUO78QRQp
A2iboNw8kfdfNNC278+Al1zWQIBkk640Zls+8aKflwL5Df1cdaFUvUO7pcOdjas+
XIZX3AbBYwV8JxIp2++I776AaYe8MdIDbtomjRtLSVtIRmswIx8ctvxu0yUYYIvy
631dc+KNi1Vz1HFfFXwpVAAtLsV0KbBbkImYKN0XEYrY2i69WmsuK3Y=
-----END ENCRYPTED PRIVATE KEY-----
"""
CERT = """-----BEGIN CERTIFICATE-----
MIIDFTCCAf2gAwIBAgIUJiqIDAUrhf06TQK8QDxFbQayH2gwDQYJKoZIhvcNAQEL
BQAwGjEYMBYGA1UEAwwPejkuZXhhbXBsZS50ZXN0MB4XDTI2MTIyMjIzNTYzMVoX
DTI3MDEyMTIzNTYzMVowGjEYMBYGA1UEAwwPejkuZXhhbXBsZS50ZXN0MIIBIjAN
BgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAmuaMut/K0QxstvHxD6mapLUGOjWl
Z+f5x1Z+IfDZHdZ2CLDJcKSRIXrey4i4qR1bf0bsl+YrChHvm4mMkylKbvmcagve
bsvhp6SQX3F0twaCRzicg4UlLLkUYNa6K4TBZ6vgH+y9sVzh89zCoAZ/LZIlTtTC
4x10UsyV5EIvfXZErwFM9pzlWHbRjEEeBuejWn20z6sC1AG8P57Vdwz+Hg4qUtEI
0PLlUWu9QOBfWrBWy/TKey7w/MJaPdKfL8x/uIrEbauXbS/6zvS9VD5PvsY7us2T
YeDKmvHoq3V7Lo+NltK9RlVIzTFlH3wWCM9E2kfSMjbNHsMYLqAadiMkjwIDAQAB
o1MwUTAdBgNVHQ4EFgQUUiyL9iHyd6eaE51PhLCq4ws1eRcwHwYDVR0jBBgwFoAU
UiyL9iHyd6eaE51PhLCq4ws1eRcwDwYDVR0TAQH/BAUwAwEB/zANBgkqhkiG9w0B
AQsFAAOCAQEAGEQ0CBN4SF4O4OS+6/zOYq0AyLJaMW2op9CBaTexgttBtWh8KAMM
uhUei/5+Vdnm+DSia9Vyv0mOcStYysOsjSTLjwFctts91kxJOFXbgpI2OQkwavj0
WmvoEm4meKhpLDt+x/TM96lVIFm1qjEjdql6IUBkrtDJN/lRyTcK2olizPkLRvU1
dkaheoF/OXDMTOkOfwKpkhv3LhJOFUevY+B219MymG3QegzGr7eWPi/6+jy8CwZw
VrxPeVTMBASU0bADLO2rRFfps0M5zLWZQxOvJIjNyLqxq+/oTBjd4NcZJfBKBsmc
hvr86Obp4jPpdFWFvtTb4JSDx78zxBgRdA==
-----END CERTIFICATE-----
"""


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_noc_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class RuleTests(Folder):
    def setUp(self):
        super().setUp()
        self.agent = {"agent_id": "a1", "hostname": "desk-1", "os": "Windows 11", "ip": "10.1.0.5", "watched_services": ["DNS"]}
        lannoc_rmm_agent._save_state(self.d, {"agents": {"a1": self.agent}})
        self.folder = lannoc_policies.save_policy_folder(self.d, {"name": "Desks"})["folder"]["id"]
        self.other = lannoc_policies.save_policy_folder(self.d, {"name": "By hand"})["folder"]["id"]
        lannoc_endpoint_rules._RULES_CHECKED.clear()

    def rule(self, **kw):
        return lannoc_endpoint_rules.save_auto_rule(self.d, {"name": "r", "conditions": [{"field": "os", "op": "contains", "value": "windows"}], **kw})

    def assigned(self):
        return lannoc_policies._load(self.d)["agent_assignments"].get("a1") or ""

    def watched(self):
        return lannoc_rmm_agent._load_state(self.d)["agents"]["a1"]["watched_services"]

    def test_a_rule_needs_something_to_give(self):
        self.assertEqual(self.rule()["error_key"], "v89RuleNeeds")
        self.assertEqual(self.rule(target_policy_folder_id="nope")["error_key"], "v84ErrPolicyNotFound")
        self.assertTrue(self.rule(target_policy_folder_id=self.folder)["ok"])

    def test_check_in_applies_the_rule_and_hand_changes_stay(self):
        self.assertTrue(self.rule(target_policy_folder_id=self.folder, add_watched_services=["Spooler", "dns"])["ok"])
        lannoc_endpoint_rules.apply_rules_at_check_in(self.d, self.agent)
        self.assertEqual((self.assigned(), self.watched()), (self.folder, ["DNS", "Spooler"]))
        st = lannoc_rmm_agent._load_state(self.d)
        st["agents"]["a1"]["watched_services"] = ["DNS"]
        lannoc_rmm_agent._save_state(self.d, st)
        lannoc_policies.assign_agent_policy(self.d, "a1", self.other)
        lannoc_endpoint_rules._RULES_CHECKED.clear()
        lannoc_endpoint_rules.apply_rules_at_check_in(self.d, self.agent)
        self.assertEqual((self.assigned(), self.watched()), (self.other, ["DNS"]))

    def test_check_in_looks_at_the_rules_every_five_minutes(self):
        self.rule(add_watched_services=["Spooler"])
        with mock.patch.object(lannoc_endpoint_rules, "evaluate_auto_rules_for_agent") as ev:
            lannoc_endpoint_rules.apply_rules_at_check_in(self.d, self.agent)
            lannoc_endpoint_rules.apply_rules_at_check_in(self.d, self.agent)
        self.assertEqual(ev.call_count, 1)

    def test_an_ip_prefix_matches_from_the_start(self):
        cond = {"field": "ip_prefix", "op": "contains", "value": "10.1"}
        self.assertTrue(lannoc_endpoint_rules._match_condition({"ip": "10.1.0.5"}, cond))
        self.assertFalse(lannoc_endpoint_rules._match_condition({"ip": "110.1.0.5"}, cond))


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(int(self.path.strip("/") or 200))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


class ProbeTests(Folder):
    def save(self, **kw):
        return lannoc_custom_probes.save_custom_probe(self.d, {"name": "p", **kw})

    def test_what_a_probe_needs(self):
        for bad in ({"kind": "tcp", "host": "10.0.0.1"}, {"kind": "tcp", "host": "10.0.0.1:70000"}, {"kind": "ping", "host": "h"}, {"kind": "http", "host": "a b"}):
            self.assertEqual(self.save(**bad)["error_key"], "v89ProbeHost", bad)
        for oid in ("", "sysUpTime", "1.3.x", "9.3.6"):
            self.assertEqual(self.save(kind="snmp_oid", host="10.0.0.1", oid=oid)["error_key"], "v89ProbeOid", oid)
        self.assertEqual(self.save(kind="snmp_oid", host="10.0.0.1", oid=".1.3.6.1.2")["probe"]["oid"], "1.3.6.1.2")
        self.assertEqual(self.save(kind="tcp", host="2001:db8::1", port=443)["probe"]["host"], "[2001:db8::1]:443")
        self.assertEqual(self.save(kind="http", host="h", warn_threshold="soon")["error_key"], "errNotANumber")

    def test_the_community_is_kept_but_never_shown(self):
        pid = self.save(kind="snmp_oid", host="10.0.0.1", oid="1.3.6.1", community="synthetic-ro")["probe"]["id"]
        self.save(id=pid, kind="snmp_oid", host="10.0.0.1", oid="1.3.6.1.2", community="")
        self.assertEqual(lannoc_noc_store._load(self.d)["custom_probes"][0]["community"], "synthetic-ro")
        self.save(id=pid, kind="snmp_oid", host="10.0.0.2", oid="1.3.6.1.2", community="")
        self.assertEqual(lannoc_noc_store._load(self.d)["custom_probes"][0]["community"], "", "it does not go to another device")
        self.assertNotIn("synthetic-ro", json.dumps(lannoc_quick_jobs.get_noc_pro_summary(self.d)))

    def test_one_odd_probe_does_not_stop_the_others(self):
        self.save(kind="snmp_oid", host="10.0.0.1", oid="1.3.6.1")
        self.save(kind="tcp", host="10.0.0.1:22")

        def broken(*a):
            raise ValueError("odd")
        seen = {p["kind"]: p["last_value"] for p in lannoc_custom_probes.poll_all_custom_probes(self.d, snmp_fn=broken, tcp_fn=lambda h: 3.0)["probes"]}
        self.assertEqual(seen, {"snmp_oid": None, "tcp": 3.0})

    def test_probes_are_read_side_by_side(self):
        for n in range(8):
            self.save(kind="tcp", host=f"10.0.0.{n + 1}:22")
        t0 = time.monotonic()
        lannoc_custom_probes.poll_all_custom_probes(self.d, tcp_fn=lambda h: time.sleep(0.3))
        self.assertLess(time.monotonic() - t0, 1.8)  # one after the other it would be 2.4

    def test_without_limits_only_a_missing_answer_counts(self):
        pid = self.save(kind="http", host="h", sustained_min=1)["probe"]["id"]
        self.assertEqual(lannoc_custom_probes.evaluate_sustained_probe(self.d, pid, 99999, now_epoch=1000.0)["probe"]["state"], "ok")
        lannoc_custom_probes.evaluate_sustained_probe(self.d, pid, None, now_epoch=1000.0)
        self.assertEqual(lannoc_custom_probes.evaluate_sustained_probe(self.d, pid, None, now_epoch=1061.0)["probe"]["state"], "critical")

    def test_a_page_that_asks_for_sign_in_is_up(self):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_port}/"
        self.assertIsNotNone(lannoc_custom_probes._probe_http_ms(base + "401"))
        self.assertIsNotNone(lannoc_custom_probes._probe_http_ms(base + "404"))
        self.assertIsNone(lannoc_custom_probes._probe_http_ms(base + "503"))
        self.assertIsNotNone(lannoc_custom_probes._probe_tcp_ms(f"127.0.0.1:{srv.server_port}"))


class QuickJobTests(Folder):
    AGENTS = {"on": {"hostname": "on", "online": True}, "off": {"hostname": "off", "online": False}}

    def job(self, script="uptime", targets=("on", "off"), agents=None, **kw):
        return lannoc_quick_jobs.create_quick_job(self.d, "job", script, "bash", list(targets), agents or self.AGENTS, **kw)

    def test_unknown_endpoints_and_too_much_are_refused(self):
        self.assertEqual(self.job(targets=["gone"])["error_key"], "v89JobNeeds")
        many = {f"a{i}": {"online": False} for i in range(201)}
        self.assertEqual(self.job(targets=many, agents=many)["error_key"], "v89JobLimit")
        self.assertEqual(self.job(script="x" * 20001)["error_key"], "v89JobLimit")
        self.assertEqual(lannoc_noc_store._load(self.d)["quick_jobs"], [])

    def test_the_whole_script_and_its_author_reach_an_endpoint_that_was_away(self):
        script = "x" * 20000
        self.job(script=script, created_by="tech", dispatch_fn=lambda *a: {"ok": False, "error": "no signing key"})
        targets = lannoc_noc_store._load(self.d)["quick_jobs"][0]["targets"]
        self.assertEqual((targets["on"]["status"], targets["on"]["error"], targets["off"]["status"]), ("failed", "no signing key", "queued_offline"))
        got = []
        self.assertEqual(lannoc_quick_jobs.flush_offline_quick_jobs(self.d, "off", lambda aid, job: got.append((aid, job["script"], job["created_by"])) or {"ok": True, "cmd_id": "c1"}), 1)
        self.assertEqual(got, [("off", script, "tech")])

    def test_one_endpoint_that_fails_does_not_lose_the_job(self):
        def send(aid, *a):
            if aid == "x":
                raise OSError("synthetic")
            return {"ok": True, "cmd_id": "c1"}
        agents = {a: {"agent_id": a, "online": True} for a in ("on", "x")}
        res = lannoc_quick_jobs.create_quick_job(self.d, "Syn", "uptime", "bash", ["on", "x"], agents, dispatch_fn=send)
        self.assertEqual({k: v["status"] for k, v in res["job"]["targets"].items()}, {"on": "running", "x": "failed"})
        self.assertEqual(lannoc_noc_store._load(self.d)["quick_jobs"][0]["targets"]["x"]["error"], "synthetic")

    def test_a_job_that_still_waits_does_not_fall_off_the_list(self):
        agents = {a: {"agent_id": a, "online": False} for a in ("off",)}
        lannoc_quick_jobs.create_quick_job(self.d, "Waits", "uptime", "bash", ["off"], agents)
        for i in range(101):
            lannoc_quick_jobs.create_quick_job(self.d, f"n{i}", "uptime", "bash", ["off"], agents, queue_offline=False)
        jobs = lannoc_noc_store._load(self.d)["quick_jobs"]
        self.assertEqual((len(jobs), jobs[-1]["name"]), (101, "Waits"))

    def test_a_cancelled_job_does_not_run_later(self):
        jid = self.job()["job"]["id"]
        self.assertEqual(lannoc_quick_jobs.quick_job_targets(self.d, jid), ["on", "off"])
        self.assertEqual(lannoc_quick_jobs.cancel_quick_job(self.d, jid)["cancelled"], 1)
        self.assertEqual(lannoc_quick_jobs.flush_offline_quick_jobs(self.d, "off", lambda *a: self.fail("ran")), 0)
        self.assertEqual(lannoc_noc_store._load(self.d)["quick_jobs"][0]["targets"]["on"]["status"], "running")


class PortalTests(Folder):
    def test_a_ticket_reaches_the_desk_and_the_customer_sees_no_internal_notes(self):
        t = lannoc_portal_access.portal_create_ticket(self.d, "cust-a", "Synthetic", "Printer", "It is off")["ticket"]
        desk = lannoc_tickets.list_tickets(self.d)["tickets"]
        self.assertEqual([(x["id"], x["title"], x["customer_id"], x["source"]) for x in desk], [(t["id"], "Printer", "cust-a", "customer_portal")])
        lannoc_tickets.update_ticket(self.d, {"id": t["id"], "note": "internal: bill them", "status": "resolved"}, actor="tech")
        self.assertFalse(lannoc_portal_access.portal_reply_ticket(self.d, "cust-b", t["id"], "Other", "hi")["ok"])
        t = lannoc_portal_access.portal_reply_ticket(self.d, "cust-a", t["id"], "Synthetic", "Still off")["ticket"]
        self.assertEqual(([m["text"] for m in t["messages"]], t["status"]), (["It is off", "Still off"], "open"))

    def test_old_tickets_move_once(self):
        st = lannoc_msp_store._load(self.d)
        st["portal_tickets"] = [{"id": "PTK-1", "customer_id": "cust-a", "subject": "Old", "messages": [{"author": "S", "text": "one"}, {"author": "S", "text": "two"}]}]
        lannoc_msp_store._save(self.d, st)
        self.assertEqual((lannoc_portal_access.move_old_portal_tickets(self.d), lannoc_portal_access.move_old_portal_tickets(self.d)), (1, 0))
        desk = lannoc_tickets.list_tickets(self.d)["tickets"]
        self.assertEqual([(x["title"], x["description"], [n["text"] for n in x["notes"]]) for x in desk], [("Old", "one", ["two"])])

    def test_a_revoked_token_stops_working(self):
        tok = lannoc_portal_access.create_portal_token(self.d, "cust-a", "Synthetic")["token"]
        listed = lannoc_portal_access.list_portal_tokens(self.d)
        self.assertEqual([r["customer_id"] for r in listed], ["cust-a"])
        self.assertNotIn("token_hash", listed[0])
        self.assertTrue(lannoc_portal_access.authenticate_portal_token(self.d, tok))
        lannoc_portal_access.revoke_portal_token(self.d, listed[0]["id"])
        self.assertEqual((lannoc_portal_access.list_portal_tokens(self.d), bool(lannoc_portal_access.authenticate_portal_token(self.d, tok))), ([], False))


class TlsTests(Folder):
    def setUp(self):
        super().setUp()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.tls = self.manager()
        self.tls.save_config({**self.tls.load_config(), "https_port": self.port})

    def manager(self):
        m = lannoc_tls.TlsServerManager(self.d, http.server.BaseHTTPRequestHandler, "127.0.0.1", 18080)
        self.addCleanup(m.stop_https)
        return m

    def within(self, seconds, fn):
        """Fails instead of waiting for ever, as the import used to do."""
        out = []
        th = threading.Thread(target=lambda: out.append(fn()), daemon=True)
        th.start()
        th.join(seconds)
        self.assertTrue(out, "still waiting")
        return out[0]

    def test_a_key_with_a_passphrase(self):
        self.assertFalse(self.within(8, lambda: self.tls.import_custom_certificate(CERT, ENCRYPTED_KEY))["ok"])
        self.assertFalse(self.within(8, lambda: self.tls.import_custom_certificate(CERT, ENCRYPTED_KEY, passphrase="wrong"))["ok"])
        for cert, key, chain, why in ((ENCRYPTED_KEY, ENCRYPTED_KEY, "", "tlsNoCert"), (CERT, CERT, "", "tlsNoKey"),
                                      (CERT, ENCRYPTED_KEY, "x", "tlsNoChain"), (CERT, ENCRYPTED_KEY, "", "tlsPairBad")):
            self.assertEqual(self.tls.import_custom_certificate(cert, key, chain)["error_key"], why)
        res = self.within(8, lambda: self.tls.import_custom_certificate(CERT, ENCRYPTED_KEY, passphrase="synpass"))
        self.assertEqual((res["ok"], res.get("listener_error") or ""), (True, ""))
        self.assertNotIn("synpass", json.dumps(res, default=str))
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw, ctx.wrap_socket(raw) as s:
            self.assertEqual(s.getpeercert(True), ssl.PEM_cert_to_DER_cert(CERT))
        self.tls.stop_https()  # and again after a restart
        again = self.manager()
        self.assertFalse(self.within(8, again.reload_https).get("listener_error"))
        again.clear_certificate()
        self.assertFalse(any(p.exists() for p in (again.key_path, again.cert_path, again.passphrase_path)))

    def test_a_bad_port_or_name_is_refused_and_nothing_is_saved(self):
        for port in (0.5, "x", 70000, -1, 18080):
            with self.assertRaises(KeyedError) as c:
                self.tls.update_config({"https_port": port})
            self.assertEqual(c.exception.key, "v89TlsPort", port)
        with self.assertRaises(KeyedError) as c:
            self.tls.update_config({"domain": "https://noc.example.com/x"})
        self.assertEqual((c.exception.key, self.tls.load_config()["https_port"]), ("v89TlsName", self.port))

    def test_a_port_in_use_is_reported(self):
        with http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Page):
            res = self.tls.create_self_signed(["z9.example.test"])
        self.assertIn(str(self.port), res["listener_error"])
        self.assertFalse(self.tls.reload_https()["listener_error"])

    def test_the_checks_have_a_text_key(self):
        with mock.patch.object(lannoc_tls.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("203.0.113.7", 80))]):
            res = lannoc_tls.run_tls_preflight("noc.example.com", 8443, 8765)
        checks = {c["id"]: c for c in res["checks"]}
        self.assertEqual((checks["dns"]["detail_key"], checks["dns"]["detail_params"]["ips"]), ("v89ChkDnsOk", "203.0.113.7"))
        res = lannoc_tls.run_tls_preflight("nas.local", 8765, 8765)
        self.assertEqual((res["ok"], [c["detail_key"] for c in res["checks"] if not c["ok"]]), (False, ["v89ChkDomain", "v89TlsPort"]))


if __name__ == "__main__":
    unittest.main()
