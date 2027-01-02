"""What Z9 keeps as records in a database instead of files: in the one of Business Mode while that is on, otherwise in the built-in
SQLite database data.db in the data folder.

A feature sees a document with sections, for example {"types": [{"id", …}], "items": […], "details": {key: {…}}}. Every entry is a
record of its own in the table z9_records, so a change writes only what changed. Backups and copies hold the document as a file, and
such a file in the data folder takes the place of the records: that is how a restored backup and the files of older versions come in.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from business_mode import detect_db_engine, open_db_client
from pg_client import sql_lit
from z9_common import KeyedError, read_text_file

LOCAL_FILE = "data.db"
# Each document by the name of its file, and its sections: a list of entries with an "id", or a dict.
DOCUMENTS: dict[str, dict[str, type]] = {
    "cmdb_items.json": {"types": list, "items": list, "details": dict},
    "itam.json": {"assets": dict, "stock": list, "licenses": list, "options": dict},
    "passwords.json": {"keys": dict, "folders": list, "items": list, "history": list, "shares": list, "audit": list, "certs": list, "tokens": list, "creators": dict},
}

# The address of the database of Business Mode while it is on, or "". serve_map says it.
business_dsn: Callable[[], str] = lambda: ""

_TABLE = """
CREATE TABLE IF NOT EXISTS z9_records (
  id BIGSERIAL PRIMARY KEY,
  rec TEXT UNIQUE NOT NULL,
  kind TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL DEFAULT '',
  data JSONB NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);"""
_lock = threading.RLock()
_ready: set[str] = set()


def _local_dsn(data_dir: Path | str) -> str:
    return "sqlite:///" + (Path(data_dir) / LOCAL_FILE).resolve().as_posix()


def _dsn(data_dir: Path | str) -> str:
    return business_dsn() or _local_dsn(data_dir)


def is_external() -> bool:
    """Whether the records are on a database server, and not in a file on this one."""
    dsn = business_dsn()
    return bool(dsn) and detect_db_engine(dsn) != "sqlite"


@contextmanager
def _database(dsn: str) -> Iterator[Any]:
    local = detect_db_engine(dsn) == "sqlite"
    try:
        with open_db_client(dsn) as db:
            if dsn not in _ready or local:  # a file can be gone, or be another one after a restore
                db.query(_TABLE)
                _ready.add(dsn)
            yield db
    except KeyedError:
        raise
    except Exception as exc:  # each kind of database has its own errors
        _ready.discard(dsn)
        print(f"[data] The database does not answer: {exc}", file=sys.stderr, flush=True)
        raise KeyedError("dataErrDown", "The database does not answer, so nothing was read or saved. Try again later.") from exc


def _run(db: Any, dsn: str, statements: list[str]) -> None:
    """All of them or none."""
    if not statements:
        return
    engine = detect_db_engine(dsn)
    if engine == "mssql":  # its client can take another connection for every query
        db.query("SET XACT_ABORT ON; BEGIN TRANSACTION; " + " ".join(statements) + " COMMIT TRANSACTION;")
        return
    db.query({"sqlite": "BEGIN IMMEDIATE;", "mysql": "START TRANSACTION;"}.get(engine, "BEGIN;"))
    for s in statements:
        db.query(s)
    db.query("COMMIT;")  # closed without it, everything stays as it was


def _rec(kind: str, name: str) -> str:
    return hashlib.sha256(f"{kind}\0{name}".encode("utf-8")).hexdigest()  # some databases take "a" and "A" for the same


def _kinds(file: str) -> dict[str, str]:
    """The sections of a document and the kinds of their records."""
    return {section: f"{file.removesuffix('.json')}.{section}" for section in DOCUMENTS[file]}


def _records(file: str, doc: dict[str, Any]) -> dict[tuple[str, str], Any]:
    out: dict[tuple[str, str], Any] = {}
    for section, kind in _kinds(file).items():
        some = doc.get(section)
        if DOCUMENTS[file][section] is dict:
            out.update({(kind, str(k)): v for k, v in (some.items() if isinstance(some, dict) else ()) if isinstance(v, dict)})
        else:
            out.update({(kind, str(x["id"])): x for x in (some if isinstance(some, list) else ()) if isinstance(x, dict) and x.get("id")})
    return out


def _load(db: Any, file: str) -> dict[str, Any]:
    kinds = _kinds(file)
    doc: dict[str, Any] = {section: DOCUMENTS[file][section]() for section in kinds}
    section_of = {kind: section for section, kind in kinds.items()}
    for r in db.query(f"SELECT kind, name, data FROM z9_records WHERE kind IN ({', '.join(map(sql_lit, section_of))}) ORDER BY id;"):
        section = section_of[r["kind"]]
        if isinstance(doc[section], dict):
            doc[section][r["name"]] = r["data"]
        else:
            doc[section].append(r["data"])
    return doc


def _write(db: Any, dsn: str, old: dict[tuple[str, str], Any], new: dict[tuple[str, str], Any]) -> None:
    todo = [f"DELETE FROM z9_records WHERE rec = {sql_lit(_rec(*key))};" for key in old if key not in new]
    for key, data in new.items():
        if key not in old:
            todo.append(f"INSERT INTO z9_records (rec, kind, name, data) VALUES ({sql_lit(_rec(*key))}, {sql_lit(key[0])}, {sql_lit(key[1])}, {sql_lit(data)});")
        elif old[key] != data:
            todo.append(f"UPDATE z9_records SET data = {sql_lit(data)}, updated_at = NOW() WHERE rec = {sql_lit(_rec(*key))};")
    _run(db, dsn, todo)


def _take_file(data_dir: Path | str, file: str, db: Any, dsn: str) -> None:
    """A file in the data folder replaces the records, and is gone afterwards. A damaged one is put aside and changes nothing."""
    path = Path(data_dir) / file
    taking = path.with_name(file + ".taking")  # stopped halfway, it goes on next time
    if path.is_file():
        os.replace(path, taking)
    if not taking.is_file():
        return
    try:
        doc = json.loads(read_text_file(taking, "utf-8-sig"))
        if not isinstance(doc, dict):
            raise ValueError("no object")
    except ValueError as exc:
        os.replace(taking, path.with_name(file + ".damaged"))
        print(f"[data] {file} cannot be read and was put aside as {file}.damaged: {exc}", file=sys.stderr, flush=True)
        return
    _write(db, dsn, _records(file, _load(db, file)), _records(file, doc))
    taking.unlink()


def read(data_dir: Path | str, file: str) -> dict[str, Any]:
    """The document. Its entries are copies: a change of them stays nowhere."""
    dsn = _dsn(data_dir)
    with _lock, _database(dsn) as db:
        _take_file(data_dir, file, db, dsn)
        return _load(db, file)


def change(data_dir: Path | str, file: str, run: Callable[[dict[str, Any]], Any]) -> Any:
    """run changes the document that it gets; what differs afterwards is saved. Gives what run gives. An error in run saves nothing."""
    dsn = _dsn(data_dir)
    with _lock:
        doc = read(data_dir, file)
        old = json.loads(json.dumps(_as_pairs(_records(file, doc))))
        res = run(doc)
        with _database(dsn) as db:
            _write(db, dsn, {(k, n): v for k, n, v in old}, _records(file, doc))
    return res


def _as_pairs(records: dict[tuple[str, str], Any]) -> list[tuple[str, str, Any]]:
    return [(kind, name, data) for (kind, name), data in records.items()]


def replace(data_dir: Path | str, file: str, doc: dict[str, Any]) -> None:
    def run(cur: dict[str, Any]) -> None:
        cur.clear()
        cur.update(doc)
    change(data_dir, file, run)


def export(data_dir: Path | str) -> dict[str, dict[str, Any]]:
    """Every document that has something in it, for backups and copies."""
    docs = {file: read(data_dir, file) for file in DOCUMENTS}
    return {file: doc for file, doc in docs.items() if any(doc.values())}


def copy_records(data_dir: Path | str, src: str, dst: str) -> None:
    """Business Mode goes on, goes off or gets another database: the records go along. src and dst: an address, or "" for the
    built-in database. In the database of Business Mode an entry that is there already stays as it is; the built-in one gets
    exactly what Business Mode had."""
    src, dst, replaces = src or _local_dsn(data_dir), dst or _local_dsn(data_dir), not dst
    if src == dst:
        return
    with _lock, _database(src) as a, _database(dst) as b:
        for file in DOCUMENTS:
            _take_file(data_dir, file, a, src)
            new, old = _records(file, _load(a, file)), _records(file, _load(b, file))
            _write(b, dst, old, new if replaces else {**new, **old})
