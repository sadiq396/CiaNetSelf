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
# buttonless card fallback is gone from self
assert "/tmp/cianet_panel" not in self_src
assert "build_panel_card as _bpc" not in self_src
assert "send_panel_direct" in self_src
assert "_inline_result_button_count" in self_src
assert "نتیجه‌ی اینلاین بدون دکمه بود" in self_src
# helper never answers buttonless
assert "_ensure_result_buttons" in helper_src
assert "جواب اینلاین فرستاده نشد" in helper_src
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


# ── fake telethon TL types (builder dropped the markup) ─────────
class _CbType:
    def __init__(self, data=b""):
        self.data = data


class _UrlType:
    def __init__(self, url=""):
        self.url = url


class _InlineBtn:
    def __init__(self, text="", type=None):
        self.text = text
        self.type = type


class _Row:
    def __init__(self, buttons):
        self.buttons = list(buttons)


class _Markup:
    def __init__(self, rows):
        self.rows = list(rows)


_fake_tg = _t.SimpleNamespace(
    KeyboardInlineButton=_InlineBtn,
    KeyboardInlineButtonRow=_Row,
    ReplyInlineMarkup=_Markup,
    KeyboardButtonCallback=_CbType,
    KeyboardButtonUrl=_UrlType,
)
_telethon = _t.ModuleType("telethon")
_tl = _t.ModuleType("telethon.tl")
_tl.types = _fake_tg
_telethon.tl = _tl
sys.modules.setdefault("telethon", _telethon)
sys.modules.setdefault("telethon.tl", _tl)
sys.modules.setdefault("telethon.tl.types", _fake_tg)


class _FakeUI:
    @staticmethod
    def go(label, route, **kw):
        return _InlineBtn(label, _CbType(route.encode()))

    @staticmethod
    def danger(label, route):
        return _InlineBtn(label, _CbType(route.encode()))

    @staticmethod
    def url(label, url):
        b = _InlineBtn(label, _UrlType(url))
        b.url = url
        return b

    @staticmethod
    def button_data(b):
        return getattr(getattr(b, "type", None), "data", None)

    @staticmethod
    def with_button_data(b, data):
        import copy as _c
        nb = _c.copy(b)
        nb.type = _c.copy(b.type)
        nb.type.data = data
        return nb


import copy as _copy
import re as _re

_helper_ns = {"UI": _FakeUI, "copy": _copy, "re": _re,
              "asyncio": asyncio, "os": os}
HelperBot = _extract_methods(
    helper_src, "HelperBot",
    ["_encode_owner_callback", "_decode_owner_callback", "_own_buttons",
     "_count_buttons", "_emergency_buttons", "_panel_caption_buttons",
     "_result_button_count", "_ensure_result_buttons",
     "send_panel_direct", "_panel_footer", "_caption_html"],
    _helper_ns)
HelperBot._OWNER_CB_RE = _re.compile(r"^o(\d+)\|(.*)$", _re.DOTALL)
HelperBot._panel_unlocked = staticmethod(lambda uid: True)
HelperBot._ui_lang = staticmethod(lambda uid: "fa")
HelperBot.home_text_html = staticmethod(
    lambda lang, name, uid: f"<i>{name}</i> {uid}")
HelperBot.locked_text = staticmethod(lambda lang, name, uid: "locked")
HelperBot.locked_buttons = staticmethod(lambda lang: [
    [_FakeUI.url("main", "https://t.me/x")],
    [_FakeUI.go("راهنما", "hhelp:fa")]])
HelperBot.help_index_text = staticmethod(lambda lang: "help text")
HelperBot.help_index_buttons = staticmethod(lambda lang: [
    [_FakeUI.go("بخش ۱", "hb:fa:tools")],
    [_FakeUI.go("بستن پنل", "hclose")]])


def _home_buttons(lang, page=0):
    return [[_FakeUI.go("📖 راهنما", "hhelp:fa"),
             _FakeUI.go("🧰 ابزارها", "hb:fa:tools")],
            [_FakeUI.go("🌐 کانفینگ رایگان", "hfreesub:fa")],
            HelperBot._panel_footer(lang)]


HelperBot.home_buttons = staticmethod(_home_buttons)

# panel caption/buttons: non-empty, owner-stamped on every callback
_caption, _buttons = HelperBot._panel_caption_buttons("fa", "Sadiq", 4242)
assert HelperBot._count_buttons(_buttons) >= 4
for _row in _buttons:
    for _b in _row:
        assert _b.type.data.startswith(b"o4242|"), _b.type.data

# home_buttons exploding -> emergency buttons, still stamped
HelperBot.home_buttons = staticmethod(
    lambda lang, page=0: (_ for _ in ()).throw(RuntimeError("boom")))
_caption, _buttons = HelperBot._panel_caption_buttons("fa", "Sadiq", 4242)
assert HelperBot._count_buttons(_buttons) >= 4
assert all(b.type.data.startswith(b"o4242|")
           for row in _buttons for b in row)
HelperBot.home_buttons = staticmethod(_home_buttons)


class _FakeResult:
    """Inline result as builder.photo/article return it."""

    def __init__(self, markup=None):
        self.send_message = _t.SimpleNamespace(reply_markup=markup)
        self.photo = object()


# builder dropped markup -> _ensure_result_buttons attaches it
_res = _FakeResult(markup=None)
assert HelperBot._result_button_count(_res) == 0
assert HelperBot._ensure_result_buttons(_res, _buttons) is True
assert HelperBot._result_button_count(_res) >= 4
assert all(b.type.data.startswith(b"o4242|")
           for r in _res.send_message.reply_markup.rows for b in r.buttons)

# buttonless buttons cannot be ensured -> caller must not answer
assert HelperBot._ensure_result_buttons(_FakeResult(), []) is False
assert HelperBot._ensure_result_buttons(_FakeResult(), None) is False
# no send_message at all -> not answerable
_no_sm = _t.SimpleNamespace(send_message=None)
assert HelperBot._ensure_result_buttons(_no_sm, _buttons) is False


# send_panel_direct sends text WITH buttons via the live helper client
class _FakeHelperClient:
    def __init__(self):
        self.sent = []

    def is_connected(self):
        return True

    async def send_message(self, dest, text, **kw):
        self.sent.append((dest, text, kw))
        return object()


_fake_client = _FakeHelperClient()
HelperBot.live_client = staticmethod(lambda: _fake_client)
_ok = asyncio.run(HelperBot.send_panel_direct(-1001, 4242, name="Sadiq"))
assert _ok is True
_dest, _text, _kw = _fake_client.sent[-1]
assert _dest == -1001
assert HelperBot._count_buttons(_kw["buttons"]) >= 4

# ── self: retry buttonless without clicking, then direct panel ──
_direct_calls = []


class _StubHelperBot:
    @staticmethod
    async def send_panel_direct(dest, owner, name=None, help_only=False):
        _direct_calls.append((dest, owner, help_only))
        return dest == owner  # group send fails, PV works


_cianet = _t.ModuleType("cianet")
_bots = _t.ModuleType("cianet.bots")
_helper_mod = _t.ModuleType("cianet.bots.helper")
_helper_mod.HelperBot = _StubHelperBot
_welcome = _t.ModuleType("cianet.welcome")
_welcome.panel_display_name = lambda f, l: (f or "کاربر")
sys.modules.update({"cianet": _cianet, "cianet.bots": _bots,
                    "cianet.bots.helper": _helper_mod,
                    "cianet.welcome": _welcome})


async def _instant_sleep(_s):
    return None


_self_ns = {
    "asyncio": _t.SimpleNamespace(
        wait_for=asyncio.wait_for, sleep=_instant_sleep,
        TimeoutError=asyncio.TimeoutError),
    "HELPER_TOPICS_FA": {}, "HELPER_ORDER": (),
}
SelfBot = _extract_methods(
    self_src, "SelfBot",
    ["_inline_result_button_count", "_send_help_panel"], _self_ns)


class _InlineRes:
    def __init__(self, n_buttons):
        rows = [_Row([_InlineBtn("x", _CbType(b"a"))] * n_buttons)] \
            if n_buttons else []
        self.result = _t.SimpleNamespace(
            send_message=_t.SimpleNamespace(
                reply_markup=_Markup(rows) if rows else None))
        self.clicked = []

    async def click(self, target, hide_via=False):
        self.clicked.append(target)
        return object()


class _FakeSelfClient:
    def __init__(self, inline_results):
        self._inline = list(inline_results)
        self.messages = []

    async def inline_query(self, bot, query):
        item = self._inline.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def send_message(self, target, text, **kw):
        self.messages.append((target, text))
        return object()


def _make_self(client):
    bot = SelfBot.__new__(SelfBot)
    bot.client = client
    bot.tag = "test"
    bot.my_id = 4242
    bot.HELPER_USERNAME = "CiaNet_Self_Support_bot"

    async def _no_help_index(target):
        return False
    bot._send_help_index = _no_help_index
    return bot


def _make_event():
    ev = _t.SimpleNamespace(
        is_private=False, chat_id=-1001, sender_id=4242,
        sender=_t.SimpleNamespace(first_name="Sadiq", last_name="",
                                  username="sadiq", id=4242),
        chat=_t.SimpleNamespace(username="group"))

    async def _delete():
        return True
    ev.delete = _delete
    return ev


# 1) buttonless x3 -> never clicked; direct panel to PV + notice
_direct_calls.clear()
_buttonless = [_InlineRes(0) for _ in range(3)]
_client = _FakeSelfClient([[r] for r in _buttonless])
asyncio.run(_make_self(_client)._send_help_panel(_make_event()))
assert all(not r.clicked for r in _buttonless), "buttonless was clicked!"
assert _direct_calls == [(-1001, 4242, False), (4242, 4242, False)], \
    _direct_calls
assert _client.messages and "پیوی ربات کمکی" in _client.messages[-1][1]
# no fake buttonless panel text was sent to the group
assert all("گزینه‌های زیر" not in m[1] for m in _client.messages)

# 2) buttonless then good result -> good one clicked exactly once
_direct_calls.clear()
_bad, _good = _InlineRes(0), _InlineRes(6)
_client = _FakeSelfClient([[_bad], [_good]])
asyncio.run(_make_self(_client)._send_help_panel(_make_event()))
assert not _bad.clicked and _good.clicked == [-1001]
assert _direct_calls == []

# 3) inline always raising -> direct panel still delivered
_direct_calls.clear()
_client = _FakeSelfClient([RuntimeError("down")] * 3)
asyncio.run(_make_self(_client)._send_help_panel(_make_event()))
assert _direct_calls[-1] == (4242, 4242, False)

# button-count shapes
assert SelfBot._inline_result_button_count(_InlineRes(0)) == 0
assert SelfBot._inline_result_button_count(_InlineRes(5)) == 5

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

print("PASS inline buttons + windows backup 20261218")
