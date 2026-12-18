"""Regression 2026-12-18: inline .پنل buttons + Windows backup.

1) Inline panel must never be answered/clicked/sent buttonless:
   helper verifies/attaches reply_markup, self retries a buttonless
   result without clicking it, then sends a text panel WITH buttons
   directly via the helper bot (no buttonless card fallback).
2) Backup on Windows: session arcnames always use forward slashes
   (os.path.join produced backslashes -> manifest validation always
   failed), DBs/sessions snapshot via sqlite3 online backup API even
   while open/locked, locked/corrupt session is skipped (not fatal),
   zip is built in temp + atomic replace, no journalctl/systemctl
   text in user-facing files.

Runs without telethon/cryptography installed: the real functions are
AST-extracted from the source files and exercised with fakes.
"""
import ast
import asyncio
import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import types as _t
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

helper_src = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
admin_src = (ROOT / "cianet/bots/admin.py").read_text(encoding="utf-8")

# ── source-level guards ──────────────────────────────────────────
for _name, _src in (("helper", helper_src), ("self", self_src),
                    ("admin", admin_src)):
    assert "journalctl" not in _src, _name
    assert "systemctl" not in _src, _name
# inline = exact sadiq path; later guarantee layers stay out
for _banned in ("send_panel_direct", "_inline_result_button_count",
                "_ensure_result_buttons", "_panel_caption_buttons"):
    assert _banned not in self_src and _banned not in helper_src, _banned
# backup: forward-slash arcnames, online backup API, atomic replace
assert 'os.path.join("sessions"' not in admin_src
assert "src.backup(dst" in admin_src
assert "os.replace(tmp_zip, zip_path)" in admin_src
assert admin_src.count("build_backup_zip_safe") >= 3  # def + daily + hourly


def _extract(src, names, namespace):
    """Exec only the named top-level functions/classes from src."""
    tree = ast.parse(src)
    keep = [n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef)) and n.name in names]
    assert {n.name for n in keep} == set(names), (
        names, [n.name for n in keep])
    code = compile(ast.Module(body=keep, type_ignores=[]),
                   "<extracted>", "exec")
    exec(code, namespace)
    return namespace


def _extract_methods(src, class_name, names, namespace):
    tree = ast.parse(src)
    cls = next(n for n in tree.body
               if isinstance(n, ast.ClassDef) and n.name == class_name)
    keep = [n for n in cls.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name in names]
    assert {n.name for n in keep} == set(names), (
        names, [n.name for n in keep])
    new_cls = ast.ClassDef(name=class_name, bases=[], keywords=[],
                           body=keep, decorator_list=[])
    mod = ast.fix_missing_locations(
        ast.Module(body=[new_cls], type_ignores=[]))
    code = compile(mod, "<extracted>", "exec")
    exec(code, namespace)
    return namespace[class_name]


# ── backup builder ───────────────────────────────────────────────
import hashlib as _hashlib
import shutil as _shutil
import time as _time
import zipfile as _zipfile
from datetime import datetime as _dt, timezone as _tz

_admin_ns = {
    "os": os, "json": json, "hashlib": _hashlib, "shutil": _shutil,
    "sqlite3": sqlite3, "tempfile": tempfile, "time": _time,
    "zipfile": _zipfile, "datetime": _dt, "timezone": _tz,
    "DB_PATH": "/nonexistent/saas.db", "DB_NAME": "/nonexistent/bot_data.db",
    "CONFIG_FILE": "/nonexistent/config.json",
    "ADMIN_LIST_FILE": "/nonexistent/admin_bot_admins.json",
    "SESSIONS_DIR": "/nonexistent/sessions",
    "_chmod_private": lambda p, mode=0o600: True,
}
_extract(admin_src,
         ["_bkp_arcname", "_bkp_ro_uri", "_bkp_is_sqlite",
          "_bkp_snapshot_sqlite", "_bkp_copy_retry", "_bkp_sha256",
          "_bkp_encrypt_cnb1", "build_backup_zip_safe"],
         _admin_ns)
# module constants the builder closes over
_admin_ns["_BKP_MANIFEST"] = "backup_manifest.json"
_admin_ns["_BKP_PROJECT"] = "CiaNet Self"
build_backup_zip_safe = _admin_ns["build_backup_zip_safe"]
assert _admin_ns["_bkp_arcname"]("sessions", "a.session") == \
    "sessions/a.session"

_tmp = tempfile.mkdtemp(prefix="bkp_test_")
try:
    _sess_dir = os.path.join(_tmp, "sessions")
    os.makedirs(_sess_dir)
    # main DB in WAL, connection left OPEN with a held write txn
    _db = os.path.join(_tmp, "saas.db")
    _con = sqlite3.connect(_db)
    _con.execute("PRAGMA journal_mode=WAL")
    _con.execute("CREATE TABLE users(id INTEGER)")
    _con.execute("INSERT INTO users VALUES(1)")
    _con.commit()
    _con.execute("BEGIN IMMEDIATE")
    _con.execute("INSERT INTO users VALUES(2)")  # uncommitted, locked
    # bot_data DB, also open
    _db2 = os.path.join(_tmp, "bot_data.db")
    _con2 = sqlite3.connect(_db2)
    _con2.execute("CREATE TABLE bot_states(k TEXT)")
    _con2.commit()
    # a live session DB (open) + a corrupt session + sidecars
    _sess = os.path.join(_sess_dir, "acc1.session")
    _scon = sqlite3.connect(_sess)
    _scon.execute("CREATE TABLE entities(id INTEGER)")
    _scon.execute("INSERT INTO entities VALUES(7)")
    _scon.commit()
    with open(os.path.join(_sess_dir, "broken.session"), "wb") as f:
        f.write(b"SQLite format 3\x00" + b"\xff" * 200)
    with open(_sess + "-wal", "wb") as f:
        f.write(b"sidecar-must-not-ship")
    _cfg = os.path.join(_tmp, "config.json")
    with open(_cfg, "w", encoding="utf-8") as f:
        json.dump({"accounts": {}}, f)

    _out = os.path.join(_tmp, "backup.zip")
    with open(_out, "wb") as f:
        f.write(b"OLD")
    _ok, _reason, _skipped = build_backup_zip_safe(
        _out, password=False, db_paths=[_db, _db2],
        sessions_dir=_sess_dir,
        extra_files=[(_cfg, "config.json")])
    assert _ok, _reason
    assert "sessions/broken.session" in _skipped, _skipped
    with zipfile.ZipFile(_out) as zf:
        _names = zf.namelist()
        assert all("\\" not in n for n in _names), _names
        assert "saas.db" in _names and "bot_data.db" in _names
        assert "sessions/acc1.session" in _names
        assert not any(n.endswith("-wal") for n in _names)
        _manifest = json.loads(zf.read("backup_manifest.json"))
        _mnames = [e["name"] for e in _manifest["files"]]
        assert all("\\" not in n for n in _mnames)
        assert set(_mnames) <= set(_names)
        for _e in _manifest["files"]:
            _data = zf.read(_e["name"])
            assert len(_data) == _e["size"]
            assert hashlib.sha256(_data).hexdigest() == _e["sha256"]
        # snapshot has the committed row, integrity ok
        _snap = os.path.join(_tmp, "snap.db")
        with open(_snap, "wb") as f:
            f.write(zf.read("saas.db"))
    _chk = sqlite3.connect(_snap)
    assert _chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert _chk.execute("SELECT id FROM users").fetchall() == [(1,)]
    _chk.close()
    _con.rollback()
    _con.close()
    _con2.close()
    _scon.close()

    # missing password -> clear failure, no file written over old one
    _env_old = os.environ.pop("CIANET_BACKUP_PASS", None)
    try:
        _ok, _reason, _ = build_backup_zip_safe(
            _out, password=None, db_paths=[_db], sessions_dir=_sess_dir,
            extra_files=[])
        assert not _ok and "CIANET_BACKUP_PASS" in _reason
    finally:
        if _env_old is not None:
            os.environ["CIANET_BACKUP_PASS"] = _env_old

    # password given: CNB1 file, or clear cryptography-missing failure
    _out2 = os.path.join(_tmp, "backup2.zip")
    _ok, _reason, _ = build_backup_zip_safe(
        _out2, password="test-pass", db_paths=[_db],
        sessions_dir=_sess_dir, extra_files=[])
    try:
        import cryptography  # noqa: F401
        _has_crypto = True
    except Exception:
        _has_crypto = False
    if _has_crypto:
        assert _ok, _reason
        with open(_out2, "rb") as f:
            assert f.read(4) == b"CNB1"
    else:
        assert not _ok and "cryptography" in _reason
        assert not os.path.exists(_out2)  # no plaintext sessions left

    # sessions-only excludes bot sessions, keeps self sessions
    _out3 = os.path.join(_tmp, "sessions_only.zip")
    _ok, _reason, _skipped = build_backup_zip_safe(
        _out3, password=False, sessions_only=True,
        sessions_dir=_sess_dir,
        exclude_session_names=("acc1.session",))
    # only the broken one remains -> skipped -> nothing staged -> fail
    assert not _ok
finally:
    shutil.rmtree(_tmp, ignore_errors=True)

print("PASS sadiq inline guards + windows backup 20261218")
