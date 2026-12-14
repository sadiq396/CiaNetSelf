# -*- coding: utf-8 -*-
"""Broadcast formats/photo + notifications read/delete + ticket photo.

Contract (ᵛ¹ˑ³): admin broadcast {text, formats[], photo_base64} queued
for the bot and visible immediately in Mini App notifications; per-item
read state persisted; user can delete broadcast notifications; admin
history delete (selected/all) removes it for everyone + photo file;
ticket messages carry has_photo + photo_url for user and admin.

Run: python3 tests/test_broadcast_notifications_20261214.py
"""
import asyncio
import base64
import pathlib
import sqlite3
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub (entity classes record offset/length) ──────────────
class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


class _Entity:
    def __init__(self, offset=0, length=0, collapsed=None):
        self.offset, self.length, self.collapsed = offset, length, collapsed


_tl = types.ModuleType("telethon")
_tl.Button = _Dummy
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace(
    FloodWaitError=type("FloodWaitError", (Exception,), {}))
_tl.__getattr__ = lambda name: _Dummy
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.users", "telethon.custom",
             "telethon.utils", "telethon.sessions", "telethon.errors",
             "telethon.events", "telethon.tl.functions.account",
             "telethon.tl.functions.auth", "telethon.tl.functions.contacts",
             "telethon.tl.functions.messages",
             "telethon.tl.functions.photos",
             "telethon.tl.functions.updates",
             "telethon.tl.types.account"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl_types = sys.modules["telethon.tl.types"]
sys.modules["telethon.tl"].types = _tl_types
_tl.tl = sys.modules["telethon.tl"]
for _name in ("MessageEntityBlockquote", "MessageEntitySpoiler",
              "MessageEntityItalic", "MessageEntityBold",
              "MessageEntityUnderline", "MessageEntityStrike",
              "MessageEntityCode"):
    setattr(_tl_types, _name,
            type(_name, (_Entity,), {"__name__": _name}))

# ── fastapi/pydantic stub (only what web_panel touches at import) ────
_fa = types.ModuleType("fastapi")


class _HTTPException(Exception):
    def __init__(self, status_code, detail=None):
        self.status_code, self.detail = status_code, detail
        super().__init__(detail)


class _App:
    def __init__(self, *a, **kw):
        pass

    def add_middleware(self, *a, **kw):
        pass

    def mount(self, *a, **kw):
        pass

    def add_api_route(self, *a, **kw):
        pass

    def _dec(self, *a, **kw):
        def wrap(fn):
            return fn
        return wrap

    get = post = put = delete = patch = _dec
    middleware = on_event = exception_handler = _dec


_fa.FastAPI = _App
_fa.HTTPException = _HTTPException
_fa.Request = object
_fa.Response = object
_fa.Depends = lambda x=None: x
_fa.Header = lambda *a, **kw: None
_fa.status = types.SimpleNamespace(HTTP_401_UNAUTHORIZED=401)
sys.modules.setdefault("fastapi", _fa)
for _sub, _attrs in (
        ("fastapi.middleware", {}),
        ("fastapi.middleware.cors", {"CORSMiddleware": _Dummy}),
        ("fastapi.responses",
         {"JSONResponse": _Dummy,
          "FileResponse": lambda p, **kw: ("file", p, kw)}),
        ("fastapi.staticfiles", {"StaticFiles": _Dummy}),
        ("starlette", {}),
        ("starlette.responses", {"HTMLResponse": _Dummy})):
    _m = types.ModuleType(_sub)
    for _k, _v in _attrs.items():
        setattr(_m, _k, _v)
    sys.modules.setdefault(_sub, _m)
_pd = types.ModuleType("pydantic")


class _BaseModel:
    def __init__(self, **kw):
        for k in dir(type(self)):
            if not k.startswith("_") and not callable(getattr(type(self), k)):
                setattr(self, k, kw.get(k, getattr(type(self), k)))
        for k, v in kw.items():
            setattr(self, k, v)


_pd.BaseModel = _BaseModel
sys.modules.setdefault("pydantic", _pd)

import web_panel as wp  # noqa: E402
from cianet import crypto_payments as cp  # noqa: E402
from cianet.broadcast_format import (  # noqa: E402
    entity_specs, normalize_formats, parse_formats, telethon_entities,
    utf16_length)

JPG_B64 = base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 64).decode()
ADMIN = {"user_id": 111, "is_admin": True, "user": {"id": 111}}
USER = {"user_id": 222, "is_admin": False, "user": {"id": 222}}
_CTX = {"current": dict(ADMIN)}


class _Req:
    def __init__(self, body=None):
        self._body = body
        self.headers = {}

    async def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


def _setup():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cianet-bc-"))
    wp.DATA_DIR = tmp
    wp.SAAS_DB = tmp / "saas.db"
    wp._miniapp_auth = lambda request: dict(_CTX["current"])
    wp._main_mod = types.SimpleNamespace(
        _conn=lambda: (_ for _ in ()).throw(RuntimeError("no tickets")),
        get_active_subscription=lambda uid: None)
    _CTX["current"] = dict(ADMIN)
    return tmp


def _run(coro):
    return asyncio.run(coro)


def _broadcast(text="سلام همگانی", formats=None, photo=""):
    req = wp.MiniappBroadcastRequest(
        text=text, formats=formats or [], photo_base64=photo,
        photo_name="p.jpg")
    return _run(wp.miniapp_admin_broadcast(req, _Req()))


def _notifs(as_user=True):
    _CTX["current"] = dict(USER if as_user else ADMIN)
    return _run(wp.miniapp_notifications(_Req()))


# ── format entities ───────────────────────────────────────────────────
def test_entity_specs_utf16_emoji():
    assert utf16_length("سلام 😀") == 7  # 4 + space + surrogate pair
    specs = entity_specs("سلام 😀", ["bold", "quote", "bold"])
    assert specs == [
        {"format": "quote", "offset": 0, "length": 7},
        {"format": "bold", "offset": 0, "length": 7}]
    assert entity_specs("", ["bold"]) == []
    ents = telethon_entities("سلام 😀", ["quote", "spoiler", "monospace"])
    assert [type(e).__name__ for e in ents] == [
        "MessageEntityBlockquote", "MessageEntitySpoiler",
        "MessageEntityCode"]
    assert all(e.offset == 0 and e.length == 7 for e in ents)
    assert ents[0].collapsed is False  # quote expanded, not collapsed
    try:
        normalize_formats(["rainbow"])
        raise AssertionError("unknown format accepted")
    except ValueError:
        pass
    assert parse_formats('["italic","bold"]') == ["italic", "bold"]
    assert parse_formats("bold,quote") == ["quote", "bold"]
    assert parse_formats(None) == [] and parse_formats("junk") == []


# ── queue / list / delete at DB layer + old-DB migration ─────────────
def test_queue_list_delete_and_migration():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cianet-bc-db-"))
    db = str(tmp / "old.db")
    with sqlite3.connect(db) as conn:  # pre-ᵛ¹ˑ³ schema, no new columns
        conn.execute(
            "CREATE TABLE crypto_notifications (id INTEGER PRIMARY KEY "
            "AUTOINCREMENT, invoice_id INTEGER, recipient_role TEXT, "
            "recipient_id INTEGER, text TEXT, status TEXT DEFAULT 'queued', "
            "created_at TEXT, sent_at TEXT)")
        conn.commit()
    item = cp.queue_broadcast(
        db, "متن 😀", actor_id=1, is_admin=True,
        formats=["spoiler", "bold"],
        photo_path="broadcast_photos/a.jpg", photo_mime="image/jpeg")
    assert item["formats"] == ["spoiler", "bold"] or \
        set(item["formats"]) == {"spoiler", "bold"}
    assert item["has_photo"] is True
    assert item["photo_url"] == f"/api/miniapp/broadcasts/{item['id']}/photo"
    assert item["status"] == "queued" and item["created_at"]
    # photo-only + already-sent (bot announce record)
    sent = cp.queue_broadcast(db, "", actor_id=1, is_admin=True,
                              photo_path="broadcast_photos/b.jpg",
                              status="sent")
    assert sent["status"] == "sent" and sent["sent_at"]
    # caption limit with photo / empty without photo / bad format
    for kw in ({"text": "x" * 1025, "photo_path": "broadcast_photos/c.jpg"},
               {"text": "  "}, {"text": "ok", "formats": ["nope"]}):
        try:
            cp.queue_broadcast(db, kw.pop("text"), is_admin=True, **kw)
            raise AssertionError("invalid broadcast accepted")
        except cp.CryptoError:
            pass
    try:
        cp.queue_broadcast(db, "x", is_admin=False)
        raise AssertionError("non-admin broadcast accepted")
    except PermissionError:
        pass
    listed = cp.list_broadcasts(db)
    assert [b["id"] for b in listed] == [sent["id"], item["id"]]
    assert listed[1]["formats"] and listed[1]["has_photo"]
    # backward-compatible positional call (redeem announcement)
    legacy = cp.queue_broadcast(db, "کد هدیه", 1, True)
    assert legacy["formats"] == [] and legacy["has_photo"] is False
    assert legacy["photo_url"] is None
    res = cp.delete_broadcasts(db, ids=[item["id"]], is_admin=True)
    assert res["deleted"] == 1
    assert res["photo_paths"] == ["broadcast_photos/a.jpg"]
    assert cp.get_broadcast(db, item["id"]) is None
    res = cp.delete_broadcasts(db, all=True, is_admin=True)
    assert res["deleted"] == 2 and cp.list_broadcasts(db) == []


# ── Mini App endpoints: broadcast → notifications → seen/delete ──────
def test_broadcast_notifications_seen_delete_flow():
    tmp = _setup()
    out = _broadcast(formats=["quote", "bold"], photo=JPG_B64)
    b = out["broadcast"]
    assert b["has_photo"] and b["formats"] == ["quote", "bold"]
    photo_file = tmp / b["photo_path"]
    assert photo_file.is_file()
    # visible immediately (still queued), unread counts it
    n = _notifs()
    items = [i for i in n["items"] if i["kind"] == "broadcast"]
    assert len(items) == 1
    it = items[0]
    assert it["key"] == f"broadcast:{b['id']}" and it["title"] == "پیام همگانی"
    assert it["formats"] == ["quote", "bold"] and it["has_photo"]
    assert it["photo_url"] == b["photo_url"] and it["read"] is False
    assert n["unread"] == 1
    assert all("read" in i for i in n["items"])
    # photo endpoint serves it for a normal signed-in user
    _CTX["current"] = dict(USER)
    served = _run(wp.miniapp_broadcast_photo(b["id"], _Req()))
    assert served[0] == "file" and pathlib.Path(served[1]).is_file()
    # seen specific key -> read persisted across reopen, unread 0
    res = _run(wp.miniapp_notifications_seen(
        _Req({"keys": [it["key"]]})))
    assert res["ok"] and res["marked"] == 1
    n = _notifs()
    assert n["unread"] == 0
    assert [i for i in n["items"]
            if i["kind"] == "broadcast"][0]["read"] is True
    # a new broadcast is unread again; seen with empty body marks all
    _CTX["current"] = dict(ADMIN)
    b2 = _broadcast(text="دومی")["broadcast"]
    n = _notifs()
    assert n["unread"] == 1
    assert n["items"][0]["id"] == b2["id"]  # newest first
    _run(wp.miniapp_notifications_seen(_Req()))  # no body = all current
    assert _notifs()["unread"] == 0
    # user deletes one broadcast notification (only for themselves)
    req = wp.MiniappNotificationDeleteRequest(
        key=f"broadcast:{b2['id']}", keys=[], all=False)
    _CTX["current"] = dict(USER)
    assert _run(wp.miniapp_notifications_delete(req, _Req()))["deleted"] == 1
    keys = [i["key"] for i in _notifs()["items"]]
    assert f"broadcast:{b2['id']}" not in keys
    assert f"broadcast:{b['id']}" in keys
    # admin history: list + delete selected removes for users + file
    _CTX["current"] = dict(ADMIN)
    hist = _run(wp.miniapp_admin_broadcasts(_Req()))["broadcasts"]
    assert {h["id"] for h in hist} == {b["id"], b2["id"]}
    assert all(set(("id", "text", "formats", "has_photo", "photo_url",
                    "status", "created_at", "sent_at")) <= set(h)
               for h in hist)
    req = wp.MiniappBroadcastDeleteRequest(ids=[b["id"]], all=False)
    assert _run(wp.miniapp_admin_broadcasts_delete(req, _Req())) == \
        {"ok": True, "deleted": 1}
    assert not photo_file.exists()
    assert [i for i in _notifs()["items"]
            if i["kind"] == "broadcast"] == []
    # delete-all
    _CTX["current"] = dict(ADMIN)
    _broadcast(text="سومی")
    req = wp.MiniappBroadcastDeleteRequest(ids=[], all=True)
    assert _run(wp.miniapp_admin_broadcasts_delete(req, _Req()))["deleted"] == 2
    assert _run(wp.miniapp_admin_broadcasts(_Req()))["broadcasts"] == []


def test_broadcast_validation_and_admin_only():
    _setup()
    _CTX["current"] = dict(USER)
    for call in (lambda: _broadcast(),
                 lambda: _run(wp.miniapp_admin_broadcasts(_Req())),
                 lambda: _run(wp.miniapp_admin_broadcasts_delete(
                     wp.MiniappBroadcastDeleteRequest(ids=[1], all=False),
                     _Req()))):
        try:
            call()
            raise AssertionError("non-admin allowed")
        except _HTTPException as e:
            assert e.status_code == 403
    _CTX["current"] = dict(ADMIN)
    # photo-only allowed; empty text without photo is not
    assert _broadcast(text="", photo=JPG_B64)["broadcast"]["has_photo"]
    for kw in ({"text": ""}, {"text": "x" * 1025, "photo": JPG_B64},
               {"text": "ok", "formats": ["rainbow"]},
               {"text": "ok", "photo": base64.b64encode(b"notimg").decode()}):
        try:
            _broadcast(**kw)
            raise AssertionError(f"invalid accepted: {kw}")
        except _HTTPException as e:
            assert e.status_code == 400
    # traversal photo_path in DB is never served
    evil = cp.queue_broadcast(str(wp.SAAS_DB), "x", is_admin=True,
                              photo_path="../secret.jpg")
    _CTX["current"] = dict(USER)
    try:
        _run(wp.miniapp_broadcast_photo(evil["id"], _Req()))
        raise AssertionError("traversal served")
    except _HTTPException as e:
        assert e.status_code == 404


# ── ticket photo serializer + create/reply photo-only ────────────────
def test_ticket_photo_serializer_and_flow():
    tmp = _setup()
    store = {"tickets": {}, "msgs": [], "next_t": 1, "next_m": 1}

    def create_ticket(uid):
        tid = store["next_t"]; store["next_t"] += 1
        store["tickets"][tid] = {"id": tid, "user_id": uid,
                                 "status": "open", "unit": ""}
        return tid

    def add_msg(tid, role, sender, text="", photo_path=None,
                photo_name=None, photo_mime=None, reply_to_message_id=None):
        mid = store["next_m"]; store["next_m"] += 1
        store["msgs"].append({
            "id": mid, "ticket_id": tid, "sender_role": role,
            "sender_id": sender, "text": text, "photo_path": photo_path,
            "photo_name": photo_name, "photo_mime": photo_mime,
            "reply_to_message_id": reply_to_message_id,
            "created_at": "2026-12-14 10:00:00"})
        return mid

    wp._core_mod = types.SimpleNamespace(
        create_ticket=create_ticket, add_ticket_message=add_msg,
        get_ticket=lambda tid: store["tickets"].get(tid),
        list_ticket_messages=lambda tid: [dict(m) for m in store["msgs"]
                                          if m["ticket_id"] == tid])
    wp._ticket_identity = lambda uid: {
        "user_id": uid, "name": "کاربر تست", "username": "tester",
        "photo_url": ""}
    wp._admin_notify_ids = lambda: [111]
    # user creates ticket with photo only (no message text)
    _CTX["current"] = dict(USER)
    req = wp.MiniappTicketCreateRequest(
        subject="مشکل", message="", photo_base64=JPG_B64,
        photo_name="shot.jpg")
    out = _run(wp.miniapp_tickets_create(req, _Req()))
    tid = out["id"]
    assert store["msgs"][0]["photo_path"].startswith("ticket_photos/")
    # admin detail sees photo_url; user detail too
    for ctx in (ADMIN, USER):
        _CTX["current"] = dict(ctx)
        detail = _run(wp.miniapp_ticket_detail(tid, _Req()))
        m0 = detail["messages"][0]
        assert m0["has_photo"] is True
        assert m0["photo_url"] == \
            f"/api/miniapp/tickets/{tid}/photo/{m0['id']}"
        assert "photo_path" not in m0
    # admin replies with photo + text; queued bot DM carries the photo
    _CTX["current"] = dict(ADMIN)
    req = wp.MiniappTicketReplyRequest(
        text="این را ببین", photo_base64=JPG_B64, photo_name="a.jpg")
    out = _run(wp.miniapp_ticket_reply(tid, req, _Req()))
    assert out["notified_user_id"] == USER["user_id"]
    with sqlite3.connect(str(wp.SAAS_DB)) as conn:
        rows = conn.execute(
            "SELECT recipient_role, recipient_id, photo_path FROM "
            "crypto_notifications ORDER BY id").fetchall()
    assert rows[-1][0] == "user" and rows[-1][1] == USER["user_id"]
    assert rows[-1][2].startswith("ticket_photos/")
    assert rows[0][0] == "admin" and rows[0][2]  # user photo -> admins
    detail = _run(wp.miniapp_ticket_detail(tid, _Req()))
    assert detail["messages"][1]["has_photo"] is True
    assert detail["messages"][1]["photo_url"].endswith(
        f"/photo/{detail['messages'][1]['id']}")
    # photo endpoint: owner/admin only
    mid = detail["messages"][1]["id"]
    served = _run(wp.miniapp_ticket_photo(tid, mid, _Req()))
    assert served[0] == "file" and pathlib.Path(served[1]).is_file()
    _CTX["current"] = {"user_id": 999, "is_admin": False, "user": {"id": 999}}
    try:
        _run(wp.miniapp_ticket_photo(tid, mid, _Req()))
        raise AssertionError("stranger saw ticket photo")
    except _HTTPException as e:
        assert e.status_code == 403
    assert (tmp / store["msgs"][0]["photo_path"]).is_file()


# ── bot wiring (source-level; live Telethon not available here) ──────
def test_bot_broadcast_and_ticket_wiring():
    saas = (ROOT / "cianet/bots/saas.py").read_text(encoding="utf-8")
    # drain: formats -> entities, photo -> send_file with caption
    assert "parse_formats(n.get(\"formats\"))" in saas
    assert "_send_broadcast_to" in saas
    assert "formatting_entities" in saas and "parse_mode" in saas
    assert "send_file" in saas and "caption=text or None" in saas
    # announce preview toggles + photo capture + record as sent
    for fmt in ("quote", "spoiler", "italic", "bold", "underline",
                "strikethrough", "monospace"):
        assert fmt in (ROOT / "cianet/broadcast_format.py").read_text()
    assert "announce_fmt:" in saas and "_announce_toggle_format" in saas
    assert "_save_broadcast_photo_event" in saas
    assert '"broadcast_photos"' in saas
    assert 'crypto.queue_broadcast' in saas and '"sent"' in saas
    # admin photo reply by replying to ticket notification
    seg = saas[saas.index("async def _handle_admin_ticket_reply"):]
    seg = seg[:seg.index("async def _owner_show_tickets")]
    assert "has_photo" in seg and "_save_ticket_photo_event" in seg
    assert "send_file" in seg
    # endpoints exist with contract paths
    web = (ROOT / "web_panel.py").read_text(encoding="utf-8")
    for path in ('"/api/miniapp/admin/broadcast"',
                 '"/api/miniapp/admin/broadcasts"',
                 '"/api/miniapp/admin/broadcasts/delete"',
                 '"/api/miniapp/broadcasts/{broadcast_id}/photo"',
                 '"/api/miniapp/notifications/seen"',
                 "miniapp_notification_read"):
        assert path in web, path


if __name__ == "__main__":
    for _name, _fn in sorted(dict(globals()).items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("test_broadcast_notifications_20261214: PASS")
