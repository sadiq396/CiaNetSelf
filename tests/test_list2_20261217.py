# -*- coding: utf-8 -*-
"""List 2026-12-17 round 2: progress bars (inactive scan/leave,
deleted cleanup, photo convert, chat export), numeric group/channel
ID command + Mini App + panel, wallet charge/deduct report (bot PV
queue + Mini App notifications + wallet page), chat export as secure
link instead of file, UpdateDeleteHistory Raw-name fix, group archive.

Run: python3 tests/test_list2_20261217.py
"""
import pathlib
import sqlite3
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub (not installed in sandbox) ─────────────────────
_tl = types.ModuleType("telethon")


class _Btn:
    def __init__(self, text, data=None, url=None, **kw):
        self.text, self.data, self.url = text, data, url
        self.style = kw.get("style")


class _Button:
    @staticmethod
    def inline(text, data=None, **kw):
        return _Btn(text, data=data, **kw)

    @staticmethod
    def url(text, url, **kw):
        return _Btn(text, url=url, **kw)

    @staticmethod
    def clear():
        return None


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Button
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=lambda pattern=None: ("NewMessage", pattern),
    CallbackQuery="CallbackQuery",
    InlineQuery="InlineQuery")
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.messages",
             "telethon.tl.functions.channels",
             "telethon.tl.functions.account",
             "telethon.tl.functions.users",
             "telethon.tl.functions.contacts",
             "telethon.tl.functions.photos",
             "telethon.tl.functions.stories",
             "telethon.tl.functions.bots",
             "telethon.tl.functions.payments",
             "telethon.tl.functions.help",
             "telethon.tl.functions.auth",
             "telethon.tl.functions.updates",
             "telethon.tl.functions.phone",
             "telethon.tl.functions.upload",
             "telethon.tl.functions.folders",
             "telethon.tl.functions.stats",
             "telethon.tl.functions.langpack",
             "telethon.tl.custom", "telethon.tl.patched",
             "telethon.extensions", "telethon.utils", "telethon.helpers",
             "telethon.crypto", "telethon.network", "telethon.sessions",
             "telethon.sync", "telethon.hints", "telethon.requestiter",
             "telethon.client", "telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy


fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


self_src = (ROOT / "cianet/bots/self.py").read_text()
helper_src = (ROOT / "cianet/bots/helper.py").read_text()
app_js = (ROOT / "web_static/miniapp/app.js").read_text()
panel_src = (ROOT / "web_panel.py").read_text()
core_src = (ROOT / "cianet/core.py").read_text()

# ── 1-3) progress bars ──────────────────────────────────────────
from cianet import miniapp_api as ma

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "t.db")
    req = ma.enqueue_inactive_request(db, 111, "channel", "scan", 60)
    ma.update_inactive_progress(db, req["id"], 0, progress_pct=42,
                                progress_done=120, progress_total=0)
    row = ma.list_inactive_requests(db, 111)[0]
    check("inactive scan progress stored",
          row["progress_pct"] == 42 and row["progress_done"] == 120)
    ma.update_inactive_progress(db, req["id"], 3, progress_done=3,
                                progress_total=8)
    row = ma.list_inactive_requests(db, 111)[0]
    check("inactive leave progress pct from done/total",
          row["progress_pct"] == 38 and row["progress_total"] == 8)
    ma.finish_inactive_request(db, req["id"], True, 8, 8, [], "ok")
    row = ma.list_inactive_requests(db, 111)[0]
    check("inactive finish progress 100", row["progress_pct"] == 100)

    creq = ma.enqueue_cleanup_request(db, 111, "scan")
    ma.update_cleanup_progress(db, creq["id"], 0, progress_pct=55,
                               progress_done=80)
    crow = ma.list_cleanup_requests(db, 111)[0]
    check("deleted cleanup progress stored", crow["progress_pct"] == 55)
    ma.finish_cleanup_request(db, creq["id"], False, 0, 0, [], "x")
    crow = ma.list_cleanup_requests(db, 111)[0]
    check("cleanup failure progress 0", crow["progress_pct"] == 0)

check("scan progress callback wired",
      "_scan_inactive_chats(\n                    kind, days, progress=_scan_prog)"
      in self_src or "progress=_scan_prog" in self_src)
check("leave progress real done/total",
      "_leave_prog" in self_src and "progress=_leave_prog" in self_src)
check("queue helper PV progress",
      "_helper_progress" in self_src
      and "در حال اسکن" in self_src)
check("miniapp progHtml bar", "function progHtml" in app_js
      and "prog-track" in (ROOT / "web_static/miniapp/styles.css").read_text())
check("miniapp inactive bar", "busyItem.progress_pct" in app_js)
check("helper panel inactive bar", "progress_pct" in helper_src)
check("photo convert progress",
      '_wait_progress(event, "⏳ در حال تبدیل…")' in self_src)
check("deleted command progress",
      "در حال اسکن حساب‌های حذف‌شده" in self_src
      and "_del_prog" in self_src)

# ── 4-5) numeric ID ─────────────────────────────────────────────
from cianet import user_features as uf

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "t.db")
    item = uf.chat_id_enqueue(db, 222, "https://t.me/channel")
    claimed = uf.claim_next_chat_id_request(db, [222])
    check("chat id queue claim", claimed and claimed["id"] == item["id"])
    data = {"kind": "channel", "kind_fa": "کانال", "title": "تست",
            "username": "channel", "marked_id": -1001234567890,
            "raw_id": 1234567890, "members_count": 500,
            "owner": None, "link": "https://t.me/channel"}
    text = uf.format_chat_identity_fa(data)
    check("chat id format marked+raw+hidden owner",
          "`-1001234567890`" in text and "`1234567890`" in text
          and "پنهان است" in text)
    uf.finish_chat_id_request(db, item["id"], True, data, text)
    rows = uf.chat_id_list(db, 222)
    check("chat id result stored",
          rows[0]["status"] == "done"
          and rows[0]["data"]["marked_id"] == -1001234567890)

check("chat id command routing",
      "_handle_chat_id_cmd" in self_src
      and "آیدی عددی" in self_src)
check("chat id owner creator only",
      '"Creator" in ptype' in self_src
      and "ChannelParticipantsAdmins" in self_src)
check("chat id miniapp page+endpoint",
      "PAGES.chatId" in app_js and "/api/miniapp/chat-id" in panel_src
      and "chatId: 1" in app_js)
check("chat id helper panel",
      "chat_id_page" in helper_src and "hf:ci" in helper_src)
help_data = (ROOT / "web_static/miniapp/help_data.js").read_text()
check("help has chat_numeric_id 108",
      "chat_numeric_id" in help_data and '"total": 108' in help_data)

# ── 6) wallet report ────────────────────────────────────────────
from cianet.core import _queue_wallet_report, wallet_report_text

txt = wallet_report_text(50000, 150000, "شارژ دستی", 7)
check("wallet report credit text",
      "شارژ شد" in txt and "+50,000" in txt and "150,000" in txt)
txt2 = wallet_report_text(-20000, 130000, "", 8)
check("wallet report debit text",
      "کسر شد" in txt2 and "-20,000" in txt2)
with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "t.db")
    conn = sqlite3.connect(db)
    _queue_wallet_report(conn, 333, 50000, 150000, "شارژ", 7)
    conn.commit()
    row = conn.execute(
        "SELECT recipient_id, text, status FROM crypto_notifications"
    ).fetchone()
    conn.close()
    check("wallet report queued for bot PV",
          row and row[0] == 333 and row[2] == "queued"
          and "150,000" in row[1])
check("all wallet paths queue report",
      core_src.count("_queue_wallet_report") >= 7)
check("miniapp wallet notifications",
      '"kind": "wallet"' in panel_src and 'f"wallet:{t[' in panel_src)
check("miniapp wallet page report rows",
      "گزارش حساب (شارژ و کسر)" in app_js
      and "موجودی بعد از تراکنش" in app_js)

# ── 7) chat export link + Raw fix + group archive ───────────────
from cianet.chat_export import (ChatArchiveStore, create_export_link,
                                resolve_export_link)

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "t.db")
    store = ChatArchiveStore(db, str(pathlib.Path(td) / "media"))
    store.add_message(444, 555, 1, text="سلام", sender_id=555,
                      sender_name="کاربر", peer_name="کاربر",
                      peer_username="user555")
    store.add_message(444, -100999, 1, text="پیام گروه",
                      sender_id=777, sender_name="عضو",
                      peer_name="گروه تست", peer_username="gtest")
    check("group archive stored",
          store.count_messages(444, -100999) == 1)
    token, count = create_export_link(
        store, 444, 555, profile={"peer_name": "کاربر",
                                  "peer_username": "user555"})
    check("export link token+count", bool(token) and count == 1)
    path = resolve_export_link(db, token)
    check("export link resolves to html",
          bool(path) and pathlib.Path(path).is_file()
          and "آیدی عددی: 555" in pathlib.Path(path).read_text())
    check("bad token rejected", resolve_export_link(db, "x" * 40) is None)
    # token itself never stored, only its hash
    conn = sqlite3.connect(db)
    stored = conn.execute(
        "SELECT token_hash FROM chat_export_links").fetchone()[0]
    conn.close()
    check("only token hash stored", stored != token and len(stored) == 64)
    store.delete_archive(444, 555)
    check("delete archive kills link",
          resolve_export_link(db, token) is None)

check("Raw delete-history by class name, no type import",
      'type(u).__name__' in self_src
      and "from telethon.tl.types import UpdateDeleteHistory"
      not in self_src)
check("export sends link not file",
      "/e/{code}" in self_src or "short" in self_src
      and "روی لینک بزن تا پروفایل و چت قبلی بیاید" in self_src)
check("panel serves export link",
      '@app.get("/chat-export/{token}")' in panel_src
      and "noindex" in panel_src)
check("group export without reply",
      "خروجی خود همان گروه" in self_src)
check("archive groups in cache handler",
      "if chat_id != TELEGRAM_SERVICE_ID:" in self_src)

# version/cache/env untouched markers
check("miniapp cache v95",
      "?v=95" in (ROOT / "web_static/miniapp/index.html").read_text())
import hashlib
env_hash = hashlib.sha256(
    (ROOT / ".env.example").read_bytes()).hexdigest()
check("env.example untouched", env_hash.startswith("19718f5c3b0fa0ee"))

print()
if fails:
    print(f"{len(fails)} FAILURES: {fails}")
    sys.exit(1)
print("ALL PASS")
