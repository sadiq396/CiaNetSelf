"""ضدحذف/ضدویرایش فقط ریپلای به خود کاربر (2026-12-15).

گروه/بازی بدون ریپلای → هیچ لاگ/اعلانی؛ ریپلای به کاربر ویرایش/حذف
→ لاگ + پیوی ربات + داخل همان گروه؛ ویرایش خود کاربر → هیچ.
"""
import asyncio
import os
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _bot():
    from cianet.bots.self import SelfBot
    bot = SelfBot.__new__(SelfBot)
    bot.tag = "test"
    bot.my_id = 999
    bot._msg_cache = {}
    bot._msg_chat_index = {}
    bot._chat_order = {}
    bot.logs, bot.pv, bot.group = [], [], []
    bot._sync_tracker_setting = lambda: True
    bot._is_silenced = lambda *a, **k: False
    bot._is_bot_chat = lambda *a, **k: asyncio.sleep(0, result=False)
    bot._tracker_log = lambda *a, **k: bot.logs.append((a, k))
    bot._remember_deleted = lambda *a, **k: None

    async def _pv(text=None, **k):
        bot.pv.append(text)
    bot._deliver_to_bot_pv = _pv

    async def _grp(chat_id, text):
        bot.group.append((chat_id, text))
    bot._tracker_group_notify = _grp
    return bot


def _cache(bot, chat, mid, text, reply_to_me=False, out=False, bot_sender=False):
    bot._msg_cache[(chat, mid)] = {
        "text": text, "sender_id": 555, "sender_name": "Armin",
        "sender_username": "armin", "out": out,
        "sender_is_bot": bot_sender, "reply_to_me": reply_to_me,
        "reply_to_msg_id": 1 if reply_to_me else None,
        "media_type": None, "chat_title": "گروه تست", "chat_username": ""}
    bot._msg_chat_index.setdefault(mid, set()).add(chat)


def _edit_ev(chat, mid, new, sender=555):
    return SimpleNamespace(
        chat_id=chat, id=mid, sender_id=sender, raw_text=new,
        is_private=False, is_group=True, is_channel=False,
        sender=SimpleNamespace(first_name="Armin", last_name=None,
                               username="armin", bot=False),
        chat=SimpleNamespace(title="گروه تست", username=None),
        message=SimpleNamespace(reply_to_msg_id=None), date=None)


def test_group_edit_no_reply_nothing():
    bot = _bot(); _cache(bot, -100, 10, "سنگ کاغذ قیچی")
    asyncio.run(bot._on_edited(_edit_ev(-100, 10, "مساوی شد")))
    assert bot.logs == [] and bot.pv == [] and bot.group == []


def test_reply_edit_notifies_everywhere():
    bot = _bot(); _cache(bot, -100, 10, "متن قبلی", reply_to_me=True)
    asyncio.run(bot._on_edited(_edit_ev(-100, 10, "متن جدید")))
    assert len(bot.logs) == 1 and bot.logs[0][1].get("reply_to_me") is True
    assert len(bot.pv) == 1 and "متن قبلی" in bot.pv[0]
    assert len(bot.group) == 1 and "ویرایش شد" in bot.group[0][1]


def test_own_edit_nothing():
    bot = _bot(); _cache(bot, -100, 10, "x", reply_to_me=True)
    asyncio.run(bot._on_edited(_edit_ev(-100, 10, "y", sender=999)))
    assert bot.logs == [] and bot.pv == [] and bot.group == []


def test_group_delete_no_reply_nothing():
    bot = _bot(); _cache(bot, -100, 10, "تبلیغ اسپم")
    ev = SimpleNamespace(chat_id=-100, deleted_ids=[10])
    asyncio.run(bot._on_deleted(ev))
    assert bot.logs == [] and bot.pv == [] and bot.group == []


def test_reply_delete_notifies_everywhere():
    bot = _bot(); _cache(bot, -100, 10, "پیام مهم", reply_to_me=True)
    ev = SimpleNamespace(chat_id=-100, deleted_ids=[10])
    asyncio.run(bot._on_deleted(ev))
    assert len(bot.logs) == 1 and len(bot.pv) == 1
    assert len(bot.group) == 1 and "حذف شد" in bot.group[0][1]
    assert "پیام مهم" in bot.group[0][1]


def test_log_api_reply_only_and_old_junk_cleared():
    from cianet import miniapp_api as ma
    fd, db = tempfile.mkstemp(suffix=".db"); os.close(fd)
    try:
        # جدول قدیمی بدون reply_to_me + ردیف اسپم گروهی
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE tracker_log (id INTEGER PRIMARY KEY,"
                     " user_id INTEGER, kind TEXT, chat_id INTEGER,"
                     " sender_id INTEGER, sender_name TEXT, old_text TEXT,"
                     " new_text TEXT, media_type TEXT, created_at TEXT,"
                     " sender_username TEXT, chat_title TEXT,"
                     " chat_username TEXT)")
        conn.execute("INSERT INTO tracker_log VALUES (1,7,'deleted',-1,5,"
                     "'x','spam','','',NULL,'','','')")
        conn.commit(); conn.close()
        assert ma.list_tracker_log(db, 7) == []  # junk پاک شد
        assert ma.add_tracker_log(db, 7, "edited", old_text="a",
                                  new_text="b") is None  # بدون ریپلای
        assert ma.add_tracker_log(db, 7, "edited", old_text="",
                                  new_text="", reply_to_me=True) is None
        ma.add_tracker_log(db, 7, "edited", old_text="قبلی",
                           new_text="جدید", reply_to_me=True)
        rows = ma.list_tracker_log(db, 7)
        assert len(rows) == 1 and rows[0]["kind_fa"] == "ویرایش شد"
    finally:
        os.unlink(db)


def test_speed_math_and_longpress_wiring():
    # Mbps: 12.5MB in 1s = 100 Mbps; warm-up excluded in app.js
    assert 12_500_000 * 8 / 1 / 1e6 == 100
    src = open(os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "web_static/miniapp/app.js"),
        encoding="utf-8").read()
    for needle in ("speed.cloudflare.com/__down", "speed.cloudflare.com/__up",
                   "speed.cloudflare.com/meta", "WARM_MS", "STREAMS = 4",
                   "wireLongPressSelect", "sel-trash", "ICON.trash",
                   "برای انتخاب و حذف، روی اعلان نگه دار"):
        assert needle in src, needle
    assert "notif-del" not in src.split("PAGES.notifications")[1].split(
        "function paintBell")[0]
