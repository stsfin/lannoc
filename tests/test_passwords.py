"""End-to-end tests for the zero-knowledge Password Manager (SQL data store, fine-grained per-user
and per-group folder rights, version history, audit log, and one-time encrypted share links)."""
from __future__ import annotations

import _paths  # noqa: F401
import sqlite3
import unittest

from live_server import LiveServerCase  # noqa: E402


def _fake_key_bundle(tag: str = "1") -> dict:
    return {
        "publicKeyJwk": {"kty": "RSA", "n": f"pub-n-{tag}", "e": "AQAB"},
        "encPrivateKey": {"ct": f"priv-ct-{tag}", "iv": f"priv-iv-{tag}", "salt": f"priv-salt-{tag}"},
        "encPersonalKey": {"ct": f"pers-ct-{tag}", "iv": f"pers-iv-{tag}", "salt": f"pers-salt-{tag}"},
        "recoveryEncPrivateKey": {"ct": f"rpriv-ct-{tag}", "iv": f"rpriv-iv-{tag}", "salt": f"rpriv-salt-{tag}"},
        "recoveryEncPersonalKey": {"ct": f"rpers-ct-{tag}", "iv": f"rpers-iv-{tag}", "salt": f"rpers-salt-{tag}"},
        "kdfIterations": 600000,
    }


class PasswordManagerTests(LiveServerCase):
    def _create_user_and_login(self, username: str, password: str, group_name: str = "Operators") -> tuple[str, int]:
        st, ug = self.call("GET", "/api/v34/business/users")
        self.assertEqual(st, 200, ug)
        grp = next((g for g in ug["groups"] if g["name"] == group_name), None)
        if not grp:
            st, cg = self.call("POST", "/api/v34/business/groups", {"name": group_name, "permissions": ["map:read"]})
            self.assertEqual(st, 200, cg)
            st, ug = self.call("GET", "/api/v34/business/users")
            grp = next(g for g in ug["groups"] if g["name"] == group_name)
        gid = grp["id"]
        st, cu = self.call("POST", "/api/v34/business/users", {"username": username, "password": password, "groupIds": [gid]})
        self.assertEqual(st, 200, cu)
        self.sm._auth_throttle._state.clear()
        st, login = self.call("POST", "/api/v34/business/login", {"username": username, "password": password}, token=False)
        self.assertEqual(st, 200, login)
        return login["token"], gid

    def test_vault_setup_recovery_personal_isolation_and_sql_storage(self):
        # Unauthenticated requests refused
        st, _ = self.call("GET", "/api/passwords/status", token=False)
        self.assertEqual(st, 401)

        # Admin initializes vault (may already be initialized by an earlier test in this class)
        st, status = self.call("GET", "/api/passwords/status")
        self.assertEqual(st, 200)
        self.assertIn("initialized", status)

        st, setup = self.call("POST", "/api/passwords/setup", _fake_key_bundle("admin"))
        self.assertEqual(st, 200, setup)
        personal_id = setup["personalFolderId"]
        self.assertTrue(personal_id.startswith("pwf_p_"))

        # Verify stored directly in SQLite data.db (z9_records), NOT as a loose passwords.json file
        self.assertFalse((self.d / "passwords.json").exists())
        self.assertTrue((self.d / "data.db").is_file())
        with sqlite3.connect(self.d / "data.db") as con:
            cnt = con.execute("SELECT COUNT(*) FROM z9_records WHERE kind LIKE 'passwords.%'").fetchone()[0]
            self.assertGreaterEqual(cnt, 2)

        # Recovery replaces master-wrapped keys while preserving publicKeyJwk
        st, rec = self.call("POST", "/api/passwords/recover", _fake_key_bundle("admin-recovered"))
        self.assertEqual(st, 200, rec)
        st, after = self.call("GET", "/api/passwords/status")
        self.assertEqual(after["publicKeyJwk"]["n"], "pub-n-admin")
        self.assertEqual(after["encPrivateKey"]["ct"], "priv-ct-admin-recovered")

        # Save an encrypted item in admin's personal folder, then update it -> history recorded
        st, created = self.call("POST", "/api/passwords/items/save", {
            "folderId": personal_id, "kind": "login", "ciphertext": "ZW5jLXYx", "iv": "aXYx",
        })
        self.assertEqual(st, 200, created)
        iid = created["item"]["id"]

        st, updated = self.call("POST", "/api/passwords/items/save", {
            "id": iid, "folderId": personal_id, "kind": "login", "ciphertext": "ZW5jLXYy", "iv": "aXYy",
        })
        self.assertEqual(st, 200, updated)
        self.assertEqual(updated["item"]["version"], 2)

        st, hist = self.call("GET", f"/api/passwords/items/history?itemId={iid}")
        self.assertEqual(st, 200, hist)
        self.assertEqual(len(hist["history"]), 1)
        self.assertEqual(hist["history"][0]["ciphertext"], "ZW5jLXYx")

        # Second user cannot see or read admin's personal folder
        alice_tok, _ = self._create_user_and_login("alice_pw", "Alice-Pass-2027!", "Viewers")
        st, _ = self.call("POST", "/api/passwords/setup", _fake_key_bundle("alice"), headers={"X-Z9-Token": alice_tok}, token=False)
        self.assertEqual(st, 200)
        st, af = self.call("GET", "/api/passwords/folders", headers={"X-Z9-Token": alice_tok}, token=False)
        self.assertEqual(st, 200)
        self.assertFalse(any(f["id"] == personal_id for f in af["folders"]))
        st, _ = self.call("GET", f"/api/passwords/items?folderId={personal_id}", headers={"X-Z9-Token": alice_tok}, token=False)
        self.assertEqual(st, 403)

    def test_fine_grained_per_user_and_per_group_shared_folder_rights(self):
        # Ensure admin has vault
        self.call("POST", "/api/passwords/setup", _fake_key_bundle("admin"))
        bob_tok, net_gid = self._create_user_and_login("bob_net", "Bob-Net-2027!", "NetOps")
        carol_tok, _ = self._create_user_and_login("carol_use", "Carol-Use-2027!", "Helpdesk")
        self.call("POST", "/api/passwords/setup", _fake_key_bundle("bob"), headers={"X-Z9-Token": bob_tok}, token=False)
        self.call("POST", "/api/passwords/setup", _fake_key_bundle("carol"), headers={"X-Z9-Token": carol_tok}, token=False)

        # Admin creates a shared folder
        st, cf = self.call("POST", "/api/passwords/folders/save", {"name": "Core Routers", "ownerWrappedKey": "wk-admin-v1"})
        self.assertEqual(st, 200, cf)
        fid = cf["folder"]["id"]

        # Admin adds an encrypted entry
        st, it = self.call("POST", "/api/passwords/items/save", {
            "folderId": fid, "kind": "login", "ciphertext": "Y29yZS1ydHItdjE=", "iv": "aXYx",
        })
        self.assertEqual(st, 200, it)
        iid = it["item"]["id"]

        # Grant NetOps group "read" rights (bob gets read via group), and carol direct "use" only!
        st, gr = self.call("POST", "/api/passwords/folders/grants", {
            "folderId": fid,
            "users": {
                "admin": {"rights": ["share"], "wrappedKey": "wk-admin-v1"},
                "carol_use": {"rights": ["use"], "wrappedKey": "wk-carol-v1"},
            },
            "groups": {
                str(net_gid): {"rights": ["read"], "memberKeys": {"bob_net": "wk-bob-v1"}},
            },
        })
        self.assertEqual(st, 200, gr)

        # Bob (via group grant: read) can read items and history, receives wrappedKey, but CANNOT write or share
        st, bf = self.call("GET", "/api/passwords/folders", headers={"X-Z9-Token": bob_tok}, token=False)
        shared_b = next(f for f in bf["folders"] if f["id"] == fid)
        self.assertEqual(shared_b["myRights"], ["use", "read"])
        self.assertEqual(shared_b["wrappedKey"], "wk-bob-v1")
        st, _ = self.call("GET", f"/api/passwords/items/history?itemId={iid}", headers={"X-Z9-Token": bob_tok}, token=False)
        self.assertEqual(st, 200)
        st, _ = self.call("POST", "/api/passwords/items/save", {"folderId": fid, "ciphertext": "eA==", "iv": "aQ=="}, headers={"X-Z9-Token": bob_tok}, token=False)
        self.assertEqual(st, 403)

        # Carol (direct grant: use only) can log "copy", but CANNOT log "open" (reveal) or view history or write
        st, cf_c = self.call("GET", "/api/passwords/folders", headers={"X-Z9-Token": carol_tok}, token=False)
        shared_c = next(f for f in cf_c["folders"] if f["id"] == fid)
        self.assertEqual(shared_c["myRights"], ["use"])
        st, _ = self.call("POST", "/api/passwords/items/access", {"id": iid, "action": "copy"}, headers={"X-Z9-Token": carol_tok}, token=False)
        self.assertEqual(st, 200)
        st, _ = self.call("POST", "/api/passwords/items/access", {"id": iid, "action": "open"}, headers={"X-Z9-Token": carol_tok}, token=False)
        self.assertEqual(st, 403)
        st, _ = self.call("GET", f"/api/passwords/items/history?itemId={iid}", headers={"X-Z9-Token": carol_tok}, token=False)
        self.assertEqual(st, 403)

        # Rotate folder key & remove carol -> keyVersion increments and carol loses access
        st, rot = self.call("POST", "/api/passwords/folders/grants", {
            "folderId": fid,
            "users": {"admin": {"rights": ["share"], "wrappedKey": "wk-admin-v2"}},
            "groups": {str(net_gid): {"rights": ["write"], "memberKeys": {"bob_net": "wk-bob-v2"}}},
            "rotateKey": True,
            "reencryptedItems": [{"id": iid, "ciphertext": "Y29yZS1ydHItdjI=", "iv": "aXYy"}],
        })
        self.assertEqual(st, 200, rot)
        self.assertEqual(rot["keyVersion"], 2)
        st, _ = self.call("GET", f"/api/passwords/items?folderId={fid}", headers={"X-Z9-Token": carol_tok}, token=False)
        self.assertEqual(st, 403)

        # Audit log records copy, grant, and rotate events
        st, aud = self.call("GET", "/api/passwords/audit")
        self.assertEqual(st, 200, aud)
        actions = {e["action"] for e in aud["entries"]}
        self.assertTrue({"folder_create", "folder_grant", "folder_rotate", "item_copy"} <= actions)

    def test_one_time_encrypted_share_link_lifecycle(self):
        # Create a 1-view encrypted share link
        st, created = self.call("POST", "/api/passwords/shares/create", {
            "ciphertext": "c2VjcmV0LW9uZS10aW1l",
            "iv": "b25lLXRpbWUtaXY=",
            "expiresInSec": 3600,
            "maxViews": 1,
            "note": "Onboarding Wi-Fi",
        })
        self.assertEqual(st, 200, created)
        sid = created["share"]["id"]

        # Public recipient checks meta without sign-in -> available, 1 view left
        st, meta = self.call("GET", f"/api/passwords/share/meta?id={sid}", token=False)
        self.assertEqual(st, 200, meta)
        self.assertTrue(meta["available"])
        self.assertEqual(meta["remainingViews"], 1)

        # Public recipient claims once without sign-in -> gets ciphertext, remainingViews = 0
        st, claimed = self.call("POST", "/api/passwords/share/claim", {"id": sid}, token=False)
        self.assertEqual(st, 200, claimed)
        self.assertEqual(claimed["ciphertext"], "c2VjcmV0LW9uZS10aW1l")
        self.assertEqual(claimed["remainingViews"], 0)

        # Second claim is refused (404) and ciphertext is wiped
        st, _ = self.call("POST", "/api/passwords/share/claim", {"id": sid}, token=False)
        self.assertEqual(st, 404)
        st, meta2 = self.call("GET", f"/api/passwords/share/meta?id={sid}", token=False)
        self.assertFalse(meta2["available"])

    def test_cmdb_secrets_rotation_tls_certificates_and_expiry_calendar(self):
        self.call("POST", "/api/passwords/setup", _fake_key_bundle("admin"))
        st, cf = self.call("POST", "/api/passwords/folders/save", {"name": "Edge Infra", "ownerWrappedKey": "wk-admin-m2"})
        self.assertEqual(st, 200, cf)
        fid = cf["folder"]["id"]

        # Save a secret linked to a CMDB item with a rotation date
        st, sec = self.call("POST", "/api/passwords/items/save", {
            "folderId": fid,
            "kind": "api_key",
            "cmdbItemId": "dev:gw-edge-1",
            "rotateAt": "2027-01-15",
            "ciphertext": "YXBpLWtleS12MQ==",
            "iv": "aXYx",
        })
        self.assertEqual(st, 200, sec)

        # Querying by cmdbItemId returns only matching items
        st, by_cmdb = self.call("GET", "/api/passwords/items?cmdbItemId=dev:gw-edge-1")
        self.assertEqual(st, 200, by_cmdb)
        self.assertEqual(len(by_cmdb["items"]), 1)
        self.assertEqual(by_cmdb["items"][0]["rotateAt"], "2027-01-15")

        # Save an SSL/TLS certificate with an encrypted private key linked to the same CMDB item
        st, cert = self.call("POST", "/api/passwords/certs/save", {
            "folderId": fid,
            "cmdbItemId": "dev:gw-edge-1",
            "name": "gw-edge.example.test",
            "commonName": "gw-edge.example.test",
            "issuer": "Let's Encrypt",
            "notAfter": "2027-01-20",
            "certPem": "-----BEGIN CERTIFICATE-----\nSYNTHETIC\n-----END CERTIFICATE-----",
            "encPrivateKey": {"ciphertext": "ZW5jLXByaXYta2V5", "iv": "Y2VydC1pdg=="},
        })
        self.assertEqual(st, 200, cert)
        cid = cert["cert"]["id"]
        self.assertTrue(cert["cert"]["hasPrivateKey"])

        # Add a topology node with a network-scanned TLS cert -> surfaced in discovered[]
        self.save_map({
            "nodes": [{"id": "gw-edge-1", "label": "Edge-GW", "ip": "192.0.2.55",
                       "services": [{"name": "HTTPS", "port": 443, "certDaysLeft": 12}]}],
            "links": [],
        })
        st, certs = self.call("GET", "/api/passwords/certs?cmdbItemId=dev:gw-edge-1&match=192.0.2.55")
        self.assertEqual(st, 200, certs)
        self.assertEqual(len(certs["certs"]), 1)
        self.assertEqual(len(certs["discovered"]), 1)
        self.assertEqual(certs["discovered"][0]["source"], "discovered")

        # Log private key access -> recorded in audit
        st, _ = self.call("POST", "/api/passwords/certs/access", {"id": cid, "action": "open"})
        self.assertEqual(st, 200)
        st, aud = self.call("GET", "/api/passwords/audit")
        self.assertIn("cert_key_open", {e["action"] for e in aud["entries"]})

        # Expiry calendar includes both the vault TLS cert and the secret rotation date
        st, cal = self.call("GET", "/api/v24/expiry-calendar")
        self.assertEqual(st, 200, cal)
        kinds = {e["kind"] for e in cal["events"]}
        self.assertIn("ssl", kinds)
        self.assertIn("secret_rotation", kinds)
        self.assertTrue(any(e["target"] == "gw-edge.example.test" for e in cal["events"]))

        # Delete certificate cleanly
        st, _ = self.call("POST", "/api/passwords/certs/delete", {"id": cid})
        self.assertEqual(st, 200)
        st, certs2 = self.call("GET", "/api/passwords/certs?cmdbItemId=dev:gw-edge-1")
        self.assertEqual(len(certs2["certs"]), 0)

    def test_passwords_only_account_isolation_and_read_only_enforcement(self):
        self.call("POST", "/api/passwords/setup", _fake_key_bundle("admin"))
        pw_tok, pw_gid = self._create_user_and_login("dave_pwonly", "Dave-PwOnly-2027!", "Passwords only")

        # Password-only account cannot view topology or non-password Z9 endpoints
        st, _ = self.call("GET", "/api/topology", headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 403)

        # Password-only account sees passwordsOnly=True and can set up their vault keys
        st, st_res = self.call("GET", "/api/passwords/status", headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 200, st_res)
        self.assertTrue(st_res["passwordsOnly"])
        st, _ = self.call("POST", "/api/passwords/setup", _fake_key_bundle("dave"), headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 200)

        # Admin shares a folder with the "Passwords only" group (even if granted "write", server caps to read/use!)
        st, cf = self.call("POST", "/api/passwords/folders/save", {"name": "Shared Ops", "ownerWrappedKey": "wk-adm-ops"})
        self.assertEqual(st, 200, cf)
        fid = cf["folder"]["id"]
        st, _ = self.call("POST", "/api/passwords/folders/grants", {
            "folderId": fid,
            "users": {"admin": {"rights": ["share"], "wrappedKey": "wk-adm-ops"}},
            "groups": {str(pw_gid): {"rights": ["write"], "memberKeys": {"dave_pwonly": "wk-dave-ops"}}},
        })
        self.assertEqual(st, 200)

        # Dave sees the folder capped to ["use", "read"] and CANNOT create folders, save items, or create script tokens
        st, df = self.call("GET", "/api/passwords/folders", headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 200, df)
        shared_d = next(f for f in df["folders"] if f["id"] == fid)
        self.assertEqual(shared_d["myRights"], ["use", "read"])
        st, _ = self.call("POST", "/api/passwords/folders/save", {"name": "Nope", "ownerWrappedKey": "x"}, headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 403)
        st, _ = self.call("POST", "/api/passwords/items/save", {"folderId": fid, "ciphertext": "eA==", "iv": "aQ=="}, headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 403)
        st, _ = self.call("POST", "/api/passwords/tokens/create", {"name": "Bad", "folderIds": [fid], "wrappedFolderKeys": {fid: {"ct": "a", "iv": "b"}}}, headers={"X-Z9-Token": pw_tok}, token=False)
        self.assertEqual(st, 403)

    def test_scoped_script_token_and_cli_helper(self):
        import base64
        import json
        import sys
        from pathlib import Path
        scripts_dir = str(Path(__file__).resolve().parent.parent / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import z9_pass_cli

        self.call("POST", "/api/passwords/setup", _fake_key_bundle("admin"))
        st, f1 = self.call("POST", "/api/passwords/folders/save", {"name": "CI Secrets", "ownerWrappedKey": "wk-ci"})
        self.assertEqual(st, 200, f1)
        fid1 = f1["folder"]["id"]
        st, f2 = self.call("POST", "/api/passwords/folders/save", {"name": "Private Finance", "ownerWrappedKey": "wk-fin"})
        self.assertEqual(st, 200, f2)
        fid2 = f2["folder"]["id"]

        plain_payload = json.dumps({"title": "Prod DB", "username": "svc_db", "password": "synthetic-db-password-2027"}).encode("utf-8")
        st, _ = self.call("POST", "/api/passwords/items/save", {
            "folderId": fid1, "kind": "login", "ciphertext": base64.b64encode(plain_payload).decode("ascii"), "iv": "aXYx",
        })
        self.assertEqual(st, 200)
        st, _ = self.call("POST", "/api/passwords/items/save", {
            "folderId": fid2, "kind": "login", "ciphertext": "c2VjcmV0", "iv": "aXYy",
        })
        self.assertEqual(st, 200)

        # Create a script token scoped ONLY to fid1
        st, tok_res = self.call("POST", "/api/passwords/tokens/create", {
            "name": "Nightly Backup",
            "folderIds": [fid1],
            "wrappedFolderKeys": {fid1: {"ct": base64.b64encode(b"0" * 32).decode("ascii"), "iv": "aXYx"}},
            "expiresInDays": 30,
        })
        self.assertEqual(st, 200, tok_res)
        raw_tok = tok_res["token"]
        tid = tok_res["record"]["id"]
        self.assertTrue(raw_tok.startswith("z9p_"))

        # Invalid token -> 401
        st, _ = self.call("GET", "/api/passwords/script/items", headers={"Authorization": "Bearer z9p_invalid"}, token=False)
        self.assertEqual(st, 401)

        # Valid token reads ONLY fid1; requesting fid2 -> 403
        st, got = self.call("GET", "/api/passwords/script/items", headers={"Authorization": f"Bearer {raw_tok}"}, token=False)
        self.assertEqual(st, 200, got)
        self.assertEqual([f["id"] for f in got["folders"]], [fid1])
        self.assertEqual(len(got["items"]), 1)
        st, _ = self.call("GET", f"/api/passwords/script/items?folderId={fid2}", headers={"Authorization": f"Bearer {raw_tok}"}, token=False)
        self.assertEqual(st, 403)

        # Exercise z9_pass_cli.fetch_and_decrypt against the live server with a synthetic passthrough decryptor
        vkey = "z9pk_" + base64.urlsafe_b64encode(b"1" * 32).decode("ascii").rstrip("=")
        entries = z9_pass_cli.fetch_and_decrypt(
            self.base, raw_tok, vkey,
            decrypt_fn=lambda key, ct, iv, aad=b"": base64.b64decode(ct),
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["title"], "Prod DB")
        self.assertEqual(entries[0]["password"], "synthetic-db-password-2027")

        # Revoke token -> subsequent read returns 401
        st, _ = self.call("POST", "/api/passwords/tokens/revoke", {"id": tid})
        self.assertEqual(st, 200)
        st, _ = self.call("GET", "/api/passwords/script/items", headers={"Authorization": f"Bearer {raw_tok}"}, token=False)
        self.assertEqual(st, 401)


if __name__ == "__main__":
    unittest.main()
