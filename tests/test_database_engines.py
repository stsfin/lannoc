"""Business Mode SQL on the four database engines: what the clients make of it, without the servers themselves."""
import base64
import datetime
import json
import os
import socket
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

import _paths  # noqa: F401
import business_mode as bm
import mssql_client
from lannoc_common import KeyedError
from mysql_client import MySQLWireClient, _translate_pg_to_mysql
from mssql_client import MSSQLWireClient, _translate_pg_to_mssql
from pg_client import sql_lit
from sqlite_client import _translate_pg_to_sqlite

NOTE = "now() RETURNING id ON CONFLICT DO NOTHING; it''s TEXT, LEFT(a, 3) LIMIT 5 TRUE"
UPDATE = "UPDATE lanmap_topology_state SET data = {}, updated_at = NOW() WHERE id = 1 AND version = 3 RETURNING version;"


class DatabaseEngineTests(unittest.TestCase):
    def test_a_text_is_never_translated(self) -> None:
        lit = sql_lit(NOTE)
        for sql in (_translate_pg_to_mysql(UPDATE.format(lit))[0], _translate_pg_to_sqlite(UPDATE.format(lit)), _translate_pg_to_mssql(UPDATE.format(lit))):
            self.assertIn(lit, sql)
            self.assertNotIn("\x01", sql)
        with tempfile.TemporaryDirectory() as td:
            saved = {"businessMode": {"enabled": True, "dsn": "sqlite://" + Path(td, "a.db").as_posix()}}
            with bm.open_db_client(saved["businessMode"]["dsn"]) as db:
                bm.ensure_schema(db)
            bm.pg_save_topology(saved, {"nodes": [{"id": "a", "notes": NOTE}], "links": []})
            self.assertEqual(bm.pg_load_topology(saved)[0]["nodes"][0]["notes"], NOTE)

    def test_saving_the_map_tells_a_conflict_on_every_engine(self) -> None:
        sql, returning = _translate_pg_to_mysql(UPDATE.format("'x'"))
        self.assertEqual(returning, "version")
        self.assertNotIn("RETURNING", sql)
        self.assertIn("OUTPUT INSERTED.version WHERE id = 1 AND version = 3", _translate_pg_to_mssql(UPDATE.format("'x'")))

    def test_mysql_and_sql_server_forms(self) -> None:
        sql, returning = _translate_pg_to_mysql("CREATE TABLE IF NOT EXISTS g (p JSONB NOT NULL DEFAULT '[]'::jsonb, d TEXT NOT NULL DEFAULT 'x')")
        self.assertEqual((sql, returning), ("CREATE TABLE IF NOT EXISTS g (p LONGTEXT NOT NULL, d VARCHAR(255) NOT NULL DEFAULT 'x')", ""))
        self.assertIn("DATE_ADD(NOW(), INTERVAL 8 HOUR)", _translate_pg_to_mysql("INSERT INTO s (e) VALUES (NOW() + INTERVAL '8 hours')")[0])
        self.assertIn("DATEADD(hour, 8, SYSUTCDATETIME())", _translate_pg_to_mssql("INSERT INTO s (e) VALUES (NOW() + INTERVAL '8 hours')"))
        self.assertEqual(_translate_pg_to_mssql("INSERT INTO u (n) VALUES ('Юрий') RETURNING id;"), "INSERT INTO u (n) OUTPUT INSERTED.id VALUES (N'Юрий');")
        skip = _translate_pg_to_mssql("INSERT INTO g (n) VALUES ('a') ON CONFLICT (n) DO NOTHING;")
        self.assertTrue(skip.startswith("BEGIN TRY INSERT INTO g (n) VALUES (N'a'); END TRY") and "2627" in skip, skip)

    def _helper(self, answers: list[str]) -> tuple[object, mock.Mock]:
        """Stands in for the PowerShell that talks to SQL Server."""
        proc = mock.Mock(**{"poll.return_value": None, "stdout.readline.side_effect": answers})
        self.addCleanup(mssql_client._idle.clear)
        return mock.patch.object(mssql_client, "_start_worker", return_value=proc), proc

    def test_a_large_map_reaches_sql_server(self) -> None:
        rows = base64.b64encode(json.dumps([{"username": "Mäki"}]).encode()).decode()
        starts, proc = self._helper([f"K{rows}\n"] * 2)
        db = MSSQLWireClient("mssql://syn:syn@127.0.0.1/z9")
        with starts as start:
            for _ in range(2):
                self.assertEqual(db.query("SELECT username, '" + "ä" * 40000 + "' AS x"), [{"username": "Mäki"}])
        self.assertEqual(start.call_count, 1)  # starting it takes a second, so it stays open
        self.assertIn("ä" * 40000, base64.b64decode(proc.stdin.write.call_args.args[0]).decode())

    def test_sql_server_says_what_is_wrong(self) -> None:
        starts, proc = self._helper(["E" + base64.b64encode(b"Login failed for user 'syn'.").decode() + "\n", ""])
        db = MSSQLWireClient("mssql://syn:syn@127.0.0.1/z9")
        with starts:
            with self.assertRaisesRegex(RuntimeError, "^Login failed for user 'syn'.$"):
                db.query("SELECT 1")
            proc.kill.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "did not answer"):
                db.query("SELECT 1")
            proc.kill.assert_called_once()  # one that hangs is not used again
        self.assertEqual(mssql_client._idle, [])

    def test_sql_server_password_cannot_add_settings(self) -> None:
        db = MSSQLWireClient("mssql://syn:" + quote('a";Encrypt=False;{b}', safe="") + "@127.0.0.1/z9")
        self.assertIn('Server="127.0.0.1,1433";', db._conn_str())
        self.assertIn('Password="a"";Encrypt=False;{b}";', db._conn_str())

    def _pymssql(self, answer: object) -> tuple[object, list[tuple[str, dict]]]:
        """A stand-in for the driver that Z9 uses on Linux. Notes the settings file that FreeTDS would read at each sign-in."""
        seen: list[tuple[str, dict]] = []
        mod = types.ModuleType("pymssql")
        mod.Error = type("Error", (Exception,), {})

        def connect(**kw: object) -> object:
            seen.append((Path(os.environ["FREETDSCONF"]).read_text(encoding="utf-8"), kw))
            if isinstance(answer, tuple):
                raise mod.Error(answer)  # as the real one does
            return answer
        mod.connect = connect
        for p in (mock.patch.dict(sys.modules, {"pymssql": mod}), mock.patch.object(mssql_client.sys, "platform", "linux"), mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        return mod, seen

    def test_sql_server_on_linux_is_encrypted(self) -> None:
        cur = mock.Mock(description=[("n",), ("created_at",)], **{"fetchall.return_value": [("Mäki", datetime.datetime(2026, 12, 23, 8, 0))]})
        _, seen = self._pymssql(mock.Mock(**{"cursor.return_value": cur}))
        for more, checked in (("", False), ("?trustServerCertificate=false", True)):
            with MSSQLWireClient("mssql://syn:s%3Byn@127.0.0.1/z9" + more) as db:
                self.assertEqual(db.query("SELECT 1"), [{"n": "Mäki", "created_at": "2026-12-23T08:00:00"}])
            conf, kw = seen[-1]
            self.assertIn("encryption = require", conf)
            self.assertEqual("ca file = " in conf and "check certificate hostname = yes" in conf, checked)
            self.assertEqual(kw["password"], "s;yn")

    def test_sql_server_sign_ins_with_and_without_check_take_turns(self) -> None:
        self._pymssql(None)
        order: list[str] = []

        def other() -> None:
            with mssql_client._freetds(False):
                order.append("checked")
        with mssql_client._freetds(True):
            t = threading.Thread(target=other)
            t.start()
            t.join(0.2)
            with mssql_client._freetds(True):  # the same setting need not wait
                order.append("not checked")
            self.assertNotIn("ca file", Path(os.environ["FREETDSCONF"]).read_text(encoding="utf-8"))
        t.join(5)
        self.assertEqual(order, ["not checked", "checked"])

    def test_sql_server_on_linux_says_what_is_wrong(self) -> None:
        for answer, key, text in (((18456, b"Login failed for user 'syn'.DB-Lib error message 20018, severity 14:\nGeneral"), "", "Login failed for user 'syn'."),
                                  ((20002, b"DB-Lib error message 20002, severity 9:\nTDS server connection failed"), "v90DbCert", ""),
                                  ((18456, b"DB-Lib error message 20009, severity 9:\nUnable to connect: nobody there (127.0.0.1)\nNet-Lib error"), "", "Unable to connect: nobody there (127.0.0.1)"),
                                  ((20002, b"DB-Lib error message 20002, severity 9:\nServer connection failed (127.0.0.1)\n"), "", "Server connection failed (127.0.0.1)")):
            self._pymssql(answer)
            with self.assertRaises(Exception) as cm:
                MSSQLWireClient("mssql://syn:syn@127.0.0.1/z9" + ("?trustServerCertificate=false" if key else "")).connect()
            if key:
                self.assertEqual(cm.exception.refusal()["error_key"], key)
            else:
                self.assertEqual(str(cm.exception), text)
        with mock.patch.dict(sys.modules, {"pymssql": None}), mock.patch.object(mssql_client.shutil, "which", return_value=None), \
                self.assertRaises(KeyedError) as cm:
            MSSQLWireClient("mssql://syn:syn@127.0.0.1/z9").connect()
        self.assertEqual(cm.exception.refusal()["error_key"], "v90DbNoMssql")

    def test_docker_image_gets_the_driver(self) -> None:
        root = Path(__file__).resolve().parent.parent
        self.assertIn("COPY deploy/docker/requirements.txt", (root / "Dockerfile").read_text(encoding="utf-8"))
        self.assertIn("!deploy/docker", (root / ".dockerignore").read_text(encoding="utf-8").split())
        self.assertIn("pymssql==", (root / "deploy/docker/requirements.txt").read_text(encoding="utf-8"))

    def _mysql(self, more: str = "") -> tuple[Exception, bytes]:
        """A made-up MySQL 8 without encryption that asks for the password itself."""
        got, srv = [], socket.create_server(("127.0.0.1", 0))

        def serve() -> None:
            con, _ = srv.accept()
            with con:
                caps = 0x00080000 | 0x8000 | 0x200
                hello = (b"\x0a8.4.0\x00" + b"\x01\x00\x00\x00" + b"12345678\x00" + (caps & 0xFFFF).to_bytes(2, "little") + b"\x2d\x02\x00"
                         + (caps >> 16).to_bytes(2, "little") + b"\x15" + b"\x00" * 10 + b"123456789012\x00" + b"caching_sha2_password\x00")
                con.sendall(len(hello).to_bytes(3, "little") + b"\x00" + hello)
                got.append(con.recv(4096))
                if got[0]:
                    con.sendall(b"\x02\x00\x00\x02\x01\x04")
                    got.append(con.recv(4096))
        t = threading.Thread(target=serve)
        t.start()
        db = MySQLWireClient(f"mysql://syn:synthetic-pw@127.0.0.1:{srv.getsockname()[1]}/z9{more}", timeout=5)
        try:
            with self.assertRaises(KeyedError) as cm:
                db.connect()
        finally:
            db._sock.close()
            t.join(6)
            srv.close()
        return cm.exception, b"".join(got)

    def test_mysql_never_gets_the_password_without_encryption(self) -> None:
        err, got = self._mysql()
        self.assertEqual(err.refusal()["error_key"], "v90DbNoTls")
        self.assertNotIn(b"synthetic-pw", got)

    def test_mysql_require_does_not_go_on_without_encryption(self) -> None:
        err, got = self._mysql("?sslmode=require")
        self.assertEqual((err.refusal()["error_key"], got), ("v90DbNoTls", b""))


if __name__ == "__main__":
    unittest.main()
