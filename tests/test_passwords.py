"""The server side of the password manager: vaults, rights in folders, keys, entries, certificates, links, script tokens and the log. What the browser
encrypts is synthetic base64 here; the server can't tell the difference."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from live_server import LiveServerCase
from test_cert_info import make_cert

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import z9_pass_cli  # noqa: E402

P = "/api/passwords/"


def b(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def vault(tag: str) -> dict:
    parts = ("encPrivateKey", "encPersonalKey", "recoveryEncPrivateKey", "recoveryEncPersonalKey")
    return {"publicKeyJwk": {"kty": "RSA", "n": f"n-{tag}", "e": "AQAB"}, "kdfIterations": 600000, **{p: {k: b(f"{p}-{k}-{tag}") for k in ("ct", "iv", "salt")} for p in parts}}


class PasswordTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_data_store as ds
        ds.replace(self.d, "passwords.json", {"keys": {}, "folders": [], "items": [], "history": [], "shares": [], "audit": [], "certs": [], "tokens": [], "creators": {}})
        self.boss = self.person("syn-boss", "settings:write", "map:read")

    def groups(self) -> dict:
        return {g["name"]: g["id"] for g in self.call("GET", "/api/v34/business/users")[1]["groups"]}

    def person(self, name: str, *perms: str, limits: dict | None = None, group: str = "", with_vault: bool = True) -> str:
        """An account made anew in a group with these permissions, signed in and with a vault. Gives its token."""
        for u in self.call("GET", "/api/v34/business/users")[1]["users"]:
            if u["username"] == name:
                self.call("POST", "/api/v34/business/users/delete", {"id": u["id"], "withFolders": True})
        if not group:
            group = "syn " + " ".join(perms)
            self.call("POST", "/api/v34/business/groups", {"name": group, "permissions": list(perms)})
        st, got = self.call("POST", "/api/v34/business/users", {"username": name, "password": "Synthetic-pass-1", "groupIds": [self.groups()[group]], "limits": limits or {}})
        self.assertEqual(st, 200, got)
        self.sm._auth_throttle._state.clear()
        tok = self.call("POST", "/api/v34/business/login", {"username": name, "password": "Synthetic-pass-1"}, token=False)[1]["token"]
        if with_vault:
            self.ok(tok, "setup", vault(name))
        return tok

    def ask(self, tok: str, path: str, body: dict | None = None):
        return self.call("GET" if body is None else "POST", P + path, body, token=False, headers={"X-Z9-Token": tok})

    def ok(self, tok: str, path: str, body: dict | None = None) -> dict:
        st, got = self.ask(tok, path, body)
        self.assertEqual(st, 200, (path, got))
        return got

    def no(self, want: int, tok: str, path: str, body: dict | None = None) -> str:
        st, got = self.ask(tok, path, body)
        self.assertEqual(st, want, (path, got))
        return got.get("error_key", "")

    def folder(self, tok: str, name: str = "Routers") -> str:
        return self.ok(tok, "folders/save", {"name": name, "wrappedKey": b("key-1")})["folder"]["id"]

    def entry(self, tok: str, fid: str, text: str = "one", **more) -> dict:
        return self.ok(tok, "items/save", {"folderId": fid, "keyVersion": 1, "ciphertext": b(text), "iv": b("iv"), **more})["item"]

    def share(self, tok: str, fid: str, users: dict, groups: dict | None = None, **more) -> tuple:
        return self.ask(tok, "folders/access", {"folderId": fid, "keyVersion": 1, "users": {"syn-boss": "share", **users}, "groups": groups or {}, "keys": {u: b(f"key-1-{u}") for u in users}, **more})

    def row(self, tok: str, fid: str) -> dict | None:
        return next((f for f in self.ok(tok, "folders")["folders"] if f["id"] == fid), None)

    # ── Vaults ──
    def test_vault_is_made_once_and_only_its_master_password_changes(self) -> None:
        st = self.ok(self.boss, "status")
        self.assertEqual((st["initialized"], st["keepsTeam"], st["mayShare"]), (True, True, True))
        self.assertEqual(self.no(409, self.boss, "setup", vault("other")), "pwErrHaveVault")
        item = self.entry(self.boss, st["personalFolderId"])
        self.ok(self.boss, "master", vault("new"))
        after = self.ok(self.boss, "status")
        self.assertEqual(after["publicKeyJwk"]["n"], "n-syn-boss")
        self.assertEqual(after["encPrivateKey"]["ct"], b("encPrivateKey-ct-new"))
        self.assertEqual([i["id"] for i in self.ok(self.boss, "items")["items"]], [item["id"]])
        self.assertFalse((self.d / "passwords.json").exists())

    def test_what_is_no_encrypted_key_is_refused(self) -> None:
        tok = self.person("syn-ann", "map:read", with_vault=False)
        for bad in ({"kdfIterations": 1000}, {"encPrivateKey": {"ct": "in clear!", "iv": "x", "salt": "y"}}, {"publicKeyJwk": {"kty": "RSA", "n": "n", "e": "e", "d": "private"}}):
            self.assertEqual(self.no(400, tok, "setup", {**vault("a"), **bad}), "pwErrInvalidKey")
        self.assertEqual(self.no(400, self.boss, "items/save", {"folderId": self.ok(self.boss, "status")["personalFolderId"], "keyVersion": 1, "ciphertext": "a password", "iv": b("iv")}), "pwErrInvalidItem")

    def test_starting_over_deletes_what_nobody_else_can_open(self) -> None:
        tok, mine = self.person("syn-ann", "map:read"), self.ok(self.boss, "status")["personalFolderId"]
        alone, team = self.folder(self.boss, "Alone"), self.folder(self.boss, "Team")
        self.entry(self.boss, mine), self.entry(self.boss, alone), self.entry(self.boss, team)
        self.assertEqual(self.share(self.boss, team, {"syn-ann": "share"})[0], 200)
        self.ok(self.boss, "reset", {})
        self.assertFalse(self.ok(self.boss, "status")["initialized"])
        self.assertEqual([f["id"] for f in self.ok(self.boss, "folders")["folders"]], [team])
        self.ok(self.boss, "setup", vault("again"))
        self.assertEqual(list(self.row(tok, team)["missing"]), ["syn-boss"])
        self.ok(tok, "folders/keys", {"folderId": team, "keyVersion": 1, "keys": {"syn-boss": b("key-again")}})
        self.assertEqual(self.row(self.boss, team)["wrappedKey"], b("key-again"))

    def test_sessions_that_are_nobodys_have_no_vault(self) -> None:
        self.assertEqual(self.call("GET", P + "status", token=False)[0], 401)
        self.use_emergency_session()
        st, got = self.call("GET", P + "status")
        self.assertEqual((st, got["error_key"]), (403, "pwErrAccount"))
        self.assertFalse(self.call("GET", "/api/v57/ui-visibility")[1]["rights"]["passwords"])

    # ── Rights ──
    def test_rights_of_a_folder(self) -> None:
        ann, ben, fid = self.person("syn-ann", "map:read"), self.person("syn-ben", "audit:read", "map:read"), self.folder(self.boss)
        item = self.entry(self.boss, fid)
        self.assertIsNone(self.row(ann, fid))
        self.assertEqual(self.no(404, ann, f"items?folderId={fid}"), "pwErrFolderNotFound")
        self.assertEqual(self.share(self.boss, fid, {"syn-ann": "use"}, {str(self.groups()["syn audit:read map:read"]): "read"})[0], 200)
        self.assertEqual((self.row(ann, fid)["myRights"], self.row(ann, fid)["wrappedKey"]), (["use"], b("key-1-syn-ann")))
        self.assertNotIn("grants", self.row(ann, fid))
        self.ok(ann, "items/access", {"id": item["id"], "action": "copy"})
        self.no(403, ann, "items/access", {"id": item["id"], "action": "open"})
        self.no(403, ann, f"items/history?itemId={item['id']}")
        for path, body in (("items/save", {"folderId": fid, "keyVersion": 1, "ciphertext": b("x"), "iv": b("x")}), ("items/delete", {"id": item["id"]}), ("folders/delete", {"folderId": fid}),
                           ("folders/save", {"id": fid, "name": "x"}), ("certs/save", {"folderId": fid, "keyVersion": 1, "certPem": self.pem()})):
            self.no(403, ann, path, body)
        # Ben came by the group: no key yet, until somebody who manages the folder gives it.
        self.assertEqual((self.row(ben, fid)["myRights"], self.row(ben, fid)["wrappedKey"]), (["use", "read"], ""))
        self.assertEqual(self.row(self.boss, fid)["missing"]["syn-ben"]["n"], "n-syn-ben")
        self.no(403, ben, "folders/keys", {"folderId": fid, "keyVersion": 1, "keys": {"syn-ben": b("mine")}})
        self.ok(self.boss, "folders/keys", {"folderId": fid, "keyVersion": 1, "keys": {"syn-ben": b("for-ben"), "syn-nobody": b("x")}})
        self.assertEqual((self.row(ben, fid)["wrappedKey"], self.row(self.boss, fid)["holders"]), (b("for-ben"), ["syn-ann", "syn-ben", "syn-boss"]))

    def test_who_made_a_folder_can_lose_it_and_somebody_always_manages_it(self) -> None:
        ann, fid = self.person("syn-ann", "map:read"), self.folder(self.boss)
        body = {"folderId": fid, "keyVersion": 1, "groups": {}, "keys": {"syn-ann": b("k")}}
        self.assertEqual(self.no(400, self.boss, "folders/access", {**body, "users": {"syn-ann": "write"}}), "pwErrLastShareAdmin")
        self.ok(self.boss, "folders/access", {**body, "users": {"syn-ann": "share"}})
        self.assertIsNone(self.row(self.boss, fid))
        self.assertEqual(self.row(ann, fid)["holders"], ["syn-ann"])

    def test_only_administrators_make_team_folders(self) -> None:
        ann = self.person("syn-ann", "map:read", "audit:read")
        self.assertEqual([self.ok(t, "status")["mayCreate"] for t in (self.boss, ann)], [True, False])
        self.assertEqual(self.no(403, ann, "folders/save", {"name": "Mine", "wrappedKey": b("k")}), "pwErrFolderAdmin")
        self.assertEqual(self.no(403, ann, "directory"), "pwErrNoShareRight")
        fid = self.folder(self.boss)
        self.share(self.boss, fid, {"syn-ann": "share"})
        self.ok(ann, "directory")
        self.ok(ann, "folders/save", {"id": fid, "name": "Switches"})  # who manages a folder may still rename and share it

    def test_administrators_choose_who_else_makes_team_folders(self) -> None:
        lead, olli = self.person("syn-lead", "map:read"), self.person("syn-only", group="Passwords only")
        self.person("syn-ro", "map:read", limits={"readOnly": True})
        self.no(403, lead, "creators", {"users": ["syn-lead"]})
        self.no(403, lead, "creators")
        self.ok(self.boss, "creators", {"users": ["syn-lead", "syn-only", "syn-ro", "syn-nobody"]})
        rows = {u["key"]: (u["may"], u["always"], u["never"]) for u in self.ok(self.boss, "creators")["users"]}
        self.assertEqual([rows[k] for k in ("syn-boss", "syn-lead", "syn-only", "syn-ro")], [(True, True, False), (True, False, False), (True, False, False), (False, False, True)])
        for tok in (lead, olli):  # also somebody who otherwise only uses passwords
            self.assertTrue(self.row(tok, self.folder(tok))["myRights"][-1] == "share")
        self.assertEqual(self.call("GET", "/api/v34/business/users", token=False, headers={"X-Z9-Token": lead})[0], 403)  # no other right comes with it
        self.ok(self.boss, "creators", {"users": []})
        self.assertEqual(self.no(403, lead, "folders/save", {"name": "More", "wrappedKey": b("k")}), "pwErrFolderAdmin")
        self.ok(self.boss, "creators", {"users": ["syn-lead"]})
        self.assertFalse(self.ok(self.person("syn-lead", "map:read"), "status")["mayCreate"])  # a new account with the old name

    def test_account_for_passwords_only(self) -> None:
        tok, fid = self.person("syn-only", group="Passwords only"), self.folder(self.boss)
        self.assertEqual(self.share(self.boss, fid, {"syn-only": "share"})[0], 200)
        self.assertEqual(self.row(tok, fid)["myRights"], ["use", "read"])
        item = self.entry(self.boss, fid)
        for path, body in (("items/save", {"folderId": fid, "keyVersion": 1, "ciphertext": b("x"), "iv": b("x")}), ("items/delete", {"id": item["id"]}), ("folders/save", {"name": "Mine", "wrappedKey": b("x")}),
                           ("folders/delete", {"folderId": fid}), ("folders/access", {"folderId": fid, "keyVersion": 1, "users": {"syn-only": "share"}, "groups": {}}), ("directory", None),
                           ("certs/save", {"folderId": fid, "keyVersion": 1, "certPem": self.pem()}), ("shares/create", {"ciphertext": b("x"), "iv": b("x")}), ("tokens/create", {"name": "x", "folders": {fid: {}}})):
            self.assertEqual(self.no(403, tok, path, body), "pwErrPasswordsOnly", path)
        mine = self.ok(tok, "status")["personalFolderId"]
        self.entry(tok, mine)  # the own passwords are the person's own
        for path in ("/api/topology", "/api/v57/tickets", "/api/v41/flows"):
            self.assertEqual(self.call("GET", path, token=False, headers={"X-Z9-Token": tok})[0], 403, path)
        self.assertEqual(self.raw("GET", "/topology-data.js", token=False, headers={"X-Z9-Token": tok})[1].strip(), b"window.TOPOLOGY_DATA = null;")
        rights = self.call("GET", "/api/v57/ui-visibility", token=False, headers={"X-Z9-Token": tok})[1]["rights"]
        self.assertEqual((rights["only"], rights["passwords"], rights["cmdb"]), (True, True, ""))

    def test_read_only_and_limited_accounts(self) -> None:
        ro, fid = self.person("syn-ro", "map:read", limits={"readOnly": True}), self.folder(self.boss)
        self.share(self.boss, fid, {"syn-ro": "write"})
        self.entry(ro, self.ok(ro, "status")["personalFolderId"])
        self.no(403, ro, "items/save", {"folderId": fid, "keyVersion": 1, "ciphertext": b("x"), "iv": b("x")})
        lim = self.person("syn-lim", "map:read", limits={"customers": [{"id": "syn-a", "sites": []}]})
        self.assertEqual(self.no(403, lim, "directory"), "pwErrLimited")
        self.assertEqual(self.no(403, lim, "folders/save", {"name": "x", "wrappedKey": b("x")}), "pwErrLimited")

    def test_a_new_account_with_an_old_name_gets_nothing(self) -> None:
        self.person("syn-ann", "map:read")
        fid = self.folder(self.boss)
        self.share(self.boss, fid, {"syn-ann": "read"})
        ann = self.person("syn-ann", "map:read", with_vault=False)
        self.assertFalse(self.ok(ann, "status")["initialized"])
        self.assertEqual(self.ok(ann, "folders")["folders"], [])

    def test_deleting_the_only_manager_asks_first(self) -> None:
        ann = self.person("syn-ann", "settings:write", "map:read")
        fid = self.folder(ann, "Firewalls")
        self.entry(ann, fid)
        uid = next(u["id"] for u in self.call("GET", "/api/v34/business/users")[1]["users"] if u["username"] == "syn-ann")
        st, got = self.call("POST", "/api/v34/business/users/delete", {"id": uid})
        self.assertEqual((st, got["error_key"], got["error_params"]["folders"]), (400, "pwErrOnlyManager", "Firewalls"))
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": uid, "withFolders": True})[0], 200)

    # ── Entries and keys ──
    def test_versions_and_changes_at_the_same_time(self) -> None:
        fid = self.folder(self.boss)
        item = self.entry(self.boss, fid, "one", kind="api_key", rotateAt="2027-06-01", cmdbItemId="dev:a")
        body = {"id": item["id"], "folderId": fid, "keyVersion": 1, "ciphertext": b("two"), "iv": b("iv")}
        self.ok(self.boss, "items/save", {**body, "version": 1, "kind": "api_key"})
        self.assertEqual(self.no(409, self.boss, "items/save", {**body, "version": 1}), "pwErrChanged")
        now = self.ok(self.boss, "items?cmdbItemId=dev:a")["items"][0]
        self.assertEqual((now["version"], now["rotateAt"], now["ciphertext"]), (2, "2027-06-01", b("two")))
        for n in range(2, 25):
            self.ok(self.boss, "items/save", {**body, "version": n, "ciphertext": b(f"v{n + 1}")})
        old = self.ok(self.boss, f"items/history?itemId={item['id']}")["history"]
        self.assertEqual((len(old), old[0]["version"], old[-1]["version"]), (20, 24, 5))

    def test_moving_an_entry(self) -> None:
        a, c = self.folder(self.boss, "A"), self.folder(self.boss, "C")
        item = self.entry(self.boss, a)
        self.ok(self.boss, "items/save", {"id": item["id"], "version": 1, "folderId": a, "keyVersion": 1, "ciphertext": b("two"), "iv": b("iv")})
        moved = self.ok(self.boss, "items/save", {"id": item["id"], "version": 2, "folderId": c, "keyVersion": 1, "ciphertext": b("for C"), "iv": b("iv")})["item"]
        self.assertEqual((moved["id"], moved["folderId"]), (item["id"], c))
        self.assertEqual(self.ok(self.boss, f"items/history?itemId={item['id']}")["history"], [])

    def test_import_is_all_or_nothing(self) -> None:
        fid, good = self.folder(self.boss), {"kind": "login", "ciphertext": b("x"), "iv": b("iv")}
        self.no(400, self.boss, "items/import", {"folderId": fid, "keyVersion": 1, "items": [good, {"ciphertext": "in clear!", "iv": "x"}]})
        self.assertEqual(self.ok(self.boss, "items")["items"], [])
        self.assertEqual(self.ok(self.boss, "items/import", {"folderId": fid, "keyVersion": 1, "items": [good] * 3})["saved"], 3)

    def test_a_new_key_takes_everything_along_or_nothing(self) -> None:
        self.person("syn-ann", "map:read")
        fid = self.folder(self.boss)
        item = self.entry(self.boss, fid)
        self.ok(self.boss, "items/save", {"id": item["id"], "version": 1, "folderId": fid, "keyVersion": 1, "ciphertext": b("two"), "iv": b("iv")})
        cert = self.ok(self.boss, "certs/save", {"folderId": fid, "keyVersion": 1, "certPem": self.pem(), "encPrivateKey": {"ciphertext": b("pk"), "iv": b("iv")}})["cert"]
        self.share(self.boss, fid, {"syn-ann": "read"})
        tok = self.ok(self.boss, "tokens/create", {"name": "Nightly", "folders": {fid: {"keyVersion": 1, "ct": b("fk"), "iv": b("iv")}}})["token"]
        have = self.ok(self.boss, f"folders/contents?folderId={fid}")
        self.assertEqual([len(have[k]) for k in ("items", "history", "certs")], [1, 1, 1])
        new = {k: [{"id": x["id"], "version": x.get("version"), "ciphertext": b("new " + x["id"]), "iv": b("iv2")} for x in have[k]] for k in ("items", "history", "certs")}
        body = {"folderId": fid, "keyVersion": 1, "users": {"syn-boss": "share"}, "groups": {}, "keys": {"syn-boss": b("key-2")}}
        for lost in ("items", "history", "certs"):
            self.assertEqual(self.no(409, self.boss, "folders/access", {**body, "newKey": {**new, lost: []}}), "pwErrChanged")
        self.assertEqual(self.row(self.boss, fid)["keyVersion"], 1)
        self.assertEqual(self.ok(self.boss, "folders/access", {**body, "newKey": new})["keyVersion"], 2)
        self.assertEqual(self.row(self.boss, fid)["holders"], ["syn-boss"])
        self.assertEqual(self.ok(self.boss, "certs")["certs"][0]["encPrivateKey"]["ciphertext"], b("new " + cert["id"]))
        self.assertEqual(self.no(409, self.boss, "items/save", {"folderId": fid, "keyVersion": 1, "ciphertext": b("old key"), "iv": b("iv")}), "pwErrChanged")
        self.assertEqual(self.call("GET", P + "script/items", token=False, headers={"Authorization": f"Bearer {tok}"})[0], 401)

    def test_deleting_a_folder_takes_all_of_it(self) -> None:
        fid = self.folder(self.boss)
        self.entry(self.boss, fid)
        self.ok(self.boss, "certs/save", {"folderId": fid, "keyVersion": 1, "certPem": self.pem()})
        self.ok(self.boss, "tokens/create", {"name": "Nightly", "folders": {fid: {"keyVersion": 1, "ct": b("fk"), "iv": b("iv")}}})
        self.ok(self.boss, "folders/delete", {"folderId": fid})
        self.assertEqual((self.ok(self.boss, "items")["items"], self.ok(self.boss, "certs")["certs"]), ([], []))
        self.assertFalse(self.ok(self.boss, "tokens")["tokens"][0]["active"])

    def test_the_log_keeps_the_newest_and_shows_no_personal_folder(self) -> None:
        import z9_passwords_store as store
        ann, fid = self.person("syn-ann", "map:read"), self.folder(self.boss)
        self.entry(ann, self.ok(ann, "status")["personalFolderId"])
        with mock.patch.object(store, "MAX_LOG", 5):
            for n in range(7):
                self.entry(self.boss, fid, f"n{n}")
        rows = self.ok(self.boss, "audit")["entries"]
        newest = self.ok(self.boss, "items")["items"][-1]["id"]
        self.assertEqual((len(rows), rows[0]["itemId"]), (5, newest))
        self.assertEqual(self.ok(ann, "audit")["entries"], [])
        self.entry(ann, self.ok(ann, "status")["personalFolderId"])
        self.assertNotIn("syn-ann", {e["actor"] for e in self.ok(self.boss, "audit")["entries"]})
        self.assertEqual(self.ok(ann, "audit")["entries"][0]["folderKind"], "personal")

    def test_data_of_the_first_version_is_read(self) -> None:
        import z9_data_store as ds
        fid = self.folder(self.boss)

        def old(doc: dict) -> None:
            f = next(x for x in doc["folders"] if x["id"] == fid)
            f.pop("keys")
            f["grants"] = {"users": {"syn-boss": {"username": "syn-boss", "rights": ["use", "read", "write", "share"], "wrappedKey": b("old")}}, "groups": {"99": {"rights": ["read"], "memberKeys": {"syn-x": b("x")}}}}
        ds.change(self.d, "passwords.json", old)
        self.assertEqual(self.row(self.boss, fid)["wrappedKey"], b("old"))

    # ── Certificates ──
    def pem(self, days: int = 20) -> str:
        return make_cert(days)[0]

    def test_certificates(self) -> None:
        a, c = self.folder(self.boss, "A"), self.folder(self.boss, "C")
        body = {"folderId": a, "keyVersion": 1, "certPem": self.pem() + self.pem(40), "cmdbItemId": "dev:gw-1"}
        self.assertEqual(self.no(400, self.boss, "certs/save", {**body, "certPem": "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----"}), "pwErrCertHasKey")
        self.assertEqual(self.no(400, self.boss, "certs/save", {**body, "certPem": "no certificate"}), "pwErrCertPem")
        cert = self.ok(self.boss, "certs/save", {**body, "encPrivateKey": {"ciphertext": b("pk"), "iv": b("iv")}})["cert"]
        self.assertTrue(cert["commonName"] and cert["name"] and cert["notAfter"])
        self.assertEqual(cert["certPem"].count("BEGIN CERTIFICATE"), 2)
        kept = self.ok(self.boss, "certs/save", {**body, "id": cert["id"], "version": 1, "name": "Gateway"})["cert"]
        self.assertEqual((kept["name"], kept["encPrivateKey"]["ciphertext"]), ("Gateway", b("pk")))
        # In another folder the private key must come again, with the key of that one.
        self.assertEqual(self.no(409, self.boss, "certs/save", {**body, "id": cert["id"], "version": 2, "folderId": c}), "pwErrChanged")
        self.ok(self.boss, "certs/save", {**body, "id": cert["id"], "version": 2, "folderId": c, "encPrivateKey": {"ciphertext": b("pk-c"), "iv": b("iv")}})
        self.ok(self.boss, "certs/access", {"id": cert["id"], "action": "copy"})
        self.assertIn("cert_copy", {e["action"] for e in self.ok(self.boss, "audit")["entries"]})

    def test_certificates_seen_on_devices(self) -> None:
        self.save_map({"nodes": [{"id": "gw", "label": "Syn-GW", "ip": "10.0.0.1", "services": [{"name": "HTTPS", "port": 443, "certDaysLeft": 12}]},
                                 {"id": "sw", "label": "Syn-SW", "ip": "10.0.0.10", "services": [{"name": "HTTPS", "port": 443, "certDaysLeft": 30}]}], "links": []})
        self.assertEqual([c["name"] for c in self.ok(self.boss, "certs?cmdbItemId=dev:gw&match=10.0.0.1")["seen"]], ["Syn-GW:443"])
        self.assertEqual(len(self.ok(self.boss, "certs")["seen"]), 2)
        for tok in (self.person("syn-only", group="Passwords only"), self.person("syn-lim", "map:read", limits={"customers": [{"id": "syn-a", "sites": []}]})):
            self.assertEqual(self.ok(tok, "certs?match=10.0.0.1")["seen"], [])

    def test_expiry_calendar(self) -> None:
        ann, fid = self.person("syn-ann", "map:read", "audit:read"), self.folder(self.boss, "Edge")
        self.entry(self.boss, fid, rotateAt="2027-01-15")
        self.ok(self.boss, "certs/save", {"folderId": fid, "keyVersion": 1, "certPem": self.pem(), "name": "syn-gw.example.test"})

        def seen(tok: str) -> set:
            return {(e["kind"], e["target"]) for e in self.call("GET", "/api/v24/expiry-calendar", token=False, headers={"X-Z9-Token": tok})[1]["events"]}
        mine = {("password", "Edge"), ("ssl", "syn-gw.example.test")}
        self.assertLessEqual(mine, seen(self.boss))
        self.assertFalse(mine & seen(ann))
        self.switch(False)
        self.assertFalse(mine & seen(self.boss))

    # ── Links, tokens, the switch ──
    def test_one_time_link(self) -> None:
        link = self.ok(self.boss, "shares/create", {"ciphertext": b("secret"), "iv": b("iv"), "maxViews": 1, "note": "Wi-Fi"})["share"]["id"]
        look = lambda: self.call("GET", f"{P}share/meta?id={link}", token=False)[1]  # noqa: E731
        self.assertEqual((look()["available"], look()["remainingViews"], look()["note"]), (True, 1, "Wi-Fi"))
        st, got = self.call("POST", P + "share/claim", {"id": link}, token=False)
        self.assertEqual((st, got["ciphertext"], got["remainingViews"]), (200, b("secret"), 0))
        self.assertEqual(self.call("POST", P + "share/claim", {"id": link}, token=False)[0], 404)
        self.assertEqual(look(), {"ok": True, "available": False})
        other = self.ok(self.boss, "shares/create", {"ciphertext": b("s"), "iv": b("iv")})["share"]["id"]
        self.assertEqual(self.no(404, self.person("syn-ann", "map:read"), "shares/revoke", {"id": other}), "pwErrShareGone")
        self.ok(self.boss, "shares/revoke", {"id": other})
        self.assertEqual(self.call("POST", P + "share/claim", {"id": other}, token=False)[0], 404)

    def test_the_page_of_a_link_is_there_for_everybody(self) -> None:
        import urllib.request
        with urllib.request.urlopen(self.base + "/secret-share.html?id=x") as r:
            page = r.read().decode("utf-8")
        for script in ("z9-i18n.js", "z9-passwords-crypto.js", "z9-secret-share.js"):
            self.assertIn(script, page)
        with urllib.request.urlopen(self.base + "/modules/security/z9-secret-share.js") as r:
            self.assertEqual(r.status, 200)
        self.assertIn("secret-share.html", (ROOT / "Dockerfile").read_text(encoding="utf-8"))

    def test_script_token_and_command_line(self) -> None:
        ann, fid = self.person("syn-ann", "map:read"), self.folder(self.boss, "CI")
        self.share(self.boss, fid, {"syn-ann": "share"})
        other = self.folder(self.boss, "Finance")
        for folder, title, pw in ((fid, "Prod DB", "syn-1"), (fid, "Twice", "syn-2"), (fid, "twice", "syn-3"), (other, "Payroll", "syn-4")):
            self.entry(self.boss, folder, json.dumps({"title": title, "username": "svc", "password": pw}))
        made = self.ok(ann, "tokens/create", {"name": "Nightly", "expiresInDays": 30, "folders": {fid: {"keyVersion": 1, "ct": b("k" * 32), "iv": b("iv")}}})
        vkey = "z9pk_" + base64.urlsafe_b64encode(b"1" * 32).decode().rstrip("=")

        def run(*args: str, key: str = vkey) -> tuple:
            out, err = io.StringIO(), io.StringIO()
            env = {"Z9_VAULT_TOKEN": made["token"], "Z9_VAULT_KEY": key}
            plain = lambda _k, ct, _iv, _aad=b"": base64.b64decode(ct)  # noqa: E731
            with mock.patch.dict(os.environ, env), mock.patch.object(z9_pass_cli.fetch_and_decrypt, "__kwdefaults__", {**z9_pass_cli.fetch_and_decrypt.__kwdefaults__, "decrypt_fn": plain}), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = z9_pass_cli.main(["--url", self.base, *args])
            return code, out.getvalue().strip(), err.getvalue()
        self.assertEqual(run("--title", "prod db", "--field", "password")[:2], (0, "syn-1"))
        self.assertEqual(len(run("--list")[1].splitlines()), 3)
        for args, code in ((("--title", "Twice", "--field", "password"), 1), (("--title", "Payroll"), 1), (("--title", "Prod DB", "--field", "nothing"), 1), (("--field", "password"), 2)):
            got = run(*args)
            self.assertEqual((got[0], got[1]), (code, ""), args)
            self.assertTrue(got[2])
        self.assertEqual(run("--list", key="wrong")[0], 1)
        auth = {"Authorization": f"Bearer {made['token']}"}
        self.assertEqual(self.call("GET", f"{P}script/items?folderId={other}", token=False, headers=auth)[0], 403)
        self.assertEqual(sum(e["action"] == "token_read" for e in self.ok(self.boss, "audit")["entries"]), 1)
        # Ann no longer manages the folder: her token opens nothing any more.
        self.assertEqual(self.share(self.boss, fid, {"syn-ann": "read"})[0], 200)
        self.assertEqual(self.call("GET", P + "script/items", token=False, headers=auth)[0], 401)
        self.assertIn("token", run("--list")[2])

    def switch(self, on: bool) -> None:
        self.assertEqual(self.call("POST", "/api/v56/modules/save", {"modules": {"passwords": on}})[0], 200)
        self.addCleanup(self.call, "POST", "/api/v56/modules/save", {"profile": "enterprise_msp"})

    def test_switched_off(self) -> None:
        fid = self.folder(self.boss)
        self.entry(self.boss, fid)
        link = self.ok(self.boss, "shares/create", {"ciphertext": b("s"), "iv": b("iv")})["share"]["id"]
        self.switch(False)
        self.assertEqual(self.no(403, self.boss, "items"), "moduleDisabled")
        self.assertEqual(self.call("POST", P + "share/claim", {"id": link}, token=False)[1]["error_key"], "moduleDisabled")
        self.assertFalse(self.call("GET", "/api/v57/ui-visibility", token=False, headers={"X-Z9-Token": self.boss})[1]["rights"]["passwords"])
        self.switch(True)
        self.assertEqual(len(self.ok(self.boss, "items")["items"]), 1)


if __name__ == "__main__":
    unittest.main()
