# -*- coding: utf-8 -*-
"""خروجی چت ᵛ¹ˑ⁵ (2026-12-18): صفحه‌ی واقعی تلگرام + لینک کوتاه.

آیتم‌ها: هدر/آیکن SVG/پس‌زمینه/حباب/تاریخ/تیک، دکمه‌ی شناور
اسکرول به پایین، بازشدن رسانه (عکس/ویس/ویدیو/استیکر/گیف/فایل)
از endpoint همان لینک، پروفایل با لمس آواتار/اسم، پرش ریپلای به
پیام اصلی، ساخته‌شدن خروجی پیوی (ادغام تاریخچه‌ی زنده + خروجی
خالی هم ساخته می‌شود) و لینک کوتاه ‎/e/<code>‎ با کارکردن لینک
بلند قدیمی. انقضای ۳۰ روزه و تحویل ربات کمکی دست نخورده‌اند.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cianet.chat_export import (  # noqa: E402
    ChatArchiveStore, build_chat_html, create_export_link,
    is_short_code, resolve_export_link, resolve_export_media,
    write_export_file,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = timezone.utc
PROFILE = {
    "chat_id": 555000111, "peer_name": "آرمین رضایی",
    "peer_username": "armin", "peer_bio": "بیوی آرمین",
    "avatar_bytes": b"\xff\xd8avatar",
    "owner_name": "محمدصادق", "owner_username": "sadiq",
    "owner_id": 111000222,
}


def _ts(h=10, mi=5, d=16):
    return datetime(2026, 12, d, h, mi, tzinfo=TZ).timestamp()


def _store(tmp):
    return ChatArchiveStore(os.path.join(tmp, "saas.db"),
                            os.path.join(tmp, "archive"))


def _seed_media_chat(store, owner=111, chat=555):
    store.add_message(owner, chat, 1, text="سلام", sender_id=chat,
                      sender_name="آرمین", sender_username="armin",
                      date_ts=_ts(9, 30), peer_name="آرمین رضایی",
                      peer_username="armin", peer_bio="بیوی آرمین")
    store.add_message(owner, chat, 2, sender_id=chat, date_ts=_ts(9, 31),
                      media_type="photo", media_mime="image/jpeg",
                      media_bytes=b"\xff\xd8photo", file_name="p.jpg")
    store.add_message(owner, chat, 3, sender_id=owner, out=True,
                      date_ts=_ts(9, 32), media_type="voice",
                      media_mime="audio/ogg", media_bytes=b"OggSvoice",
                      media_duration=42)
    store.add_message(owner, chat, 4, sender_id=chat, date_ts=_ts(9, 33),
                      media_type="video", media_mime="video/mp4",
                      media_bytes=b"\x00\x00\x00\x18ftypmp4",
                      media_duration=75, file_name="v.mp4")
    store.add_message(owner, chat, 5, sender_id=chat, date_ts=_ts(9, 34),
                      media_type="gif", media_mime="video/mp4",
                      media_bytes=b"gifbytes")
    store.add_message(owner, chat, 6, sender_id=chat, date_ts=_ts(9, 35),
                      media_type="sticker", media_mime="image/webp",
                      media_bytes=b"RIFFwebp")
    store.add_message(owner, chat, 7, sender_id=owner, out=True,
                      date_ts=_ts(9, 36), media_type="document",
                      media_mime="application/pdf",
                      media_bytes=b"%PDF-fake", file_name="a.pdf")
    store.add_message(owner, chat, 8, sender_id=chat, text="جواب",
                      date_ts=_ts(9, 37), reply_to_msg_id=1)


# ── ۱) ظاهر تلگرام: هدر، آیکن SVG، حباب، تاریخ، تیک ────────────
def test_telegram_header_svg_icons_and_chrome():
    doc = build_chat_html(
        dict(PROFILE, pinned={"msg_id": 1, "text": "پیام مهم"}),
        [{"msg_id": 1, "out": False, "sender_id": 555000111,
          "sender_name": "آرمین رضایی", "sender_username": "armin",
          "text": "سلام", "date_ts": _ts(9, 30)},
         {"msg_id": 2, "out": True, "sender_id": 111000222,
          "sender_name": "محمدصادق", "sender_username": "sadiq",
          "text": "علیک", "date_ts": _ts(9, 31)}], tz=TZ)
    # هدر: برگشت، آواتار، اسم، @یوزرنیم، آیدی عددی ساده، جستجو، ⋮
    assert 'id="back-btn"' in doc and 'id="search-btn"' in doc
    assert 'id="more-btn"' in doc and 'id="more-menu"' in doc
    assert 'class="avatar"' in doc and "آرمین رضایی" in doc
    assert "@armin" in doc and "آیدی عددی: 555000111" in doc
    assert "555,000,111" not in doc
    # آیکن‌ها SVG خطی‌اند، نه ایموجی
    assert doc.count("<svg") >= 12
    assert "🔍" not in doc and "📎" not in doc and "🎙" not in doc
    # نوار پین با آیکن پین و پرش به پیام
    assert 'class="pin-bar" data-jump="1"' in doc
    assert "پیام پین‌شده" in doc and "پیام مهم" in doc
    # جستجو در پیام‌ها + منوی ⋮ کاربردی
    assert 'id="search-bar"' in doc and 'id="search-input"' in doc
    assert 'id="menu-copy-link"' in doc and "کپی لینک خروجی" in doc
    # حباب/تاریخ/ساعت/تیک SVG
    assert "bubble in" in doc and "bubble out" in doc
    assert 'class="day-sep"' in doc and "09:30" in doc
    assert 'class="ticks"' in doc and "ic-ticks" in doc
    # کامپوزر فقط‌خواندنی با آیکن‌های تلگرام
    assert "این خروجی فقط خواندنی است" in doc


# ── ۲) دکمه‌ی شناور اسکرول به پایین ─────────────────────────────
def test_scroll_down_button_and_open_at_bottom():
    doc = build_chat_html(PROFILE, [
        {"msg_id": 1, "out": False, "text": "سلام",
         "date_ts": _ts()}], tz=TZ)
    assert 'class="scroll-down" id="scroll-down"' in doc
    assert "chevron" not in doc  # آیکن SVG است، اسمش در خروجی نیست
    assert 'downBtn.classList.toggle("show", dist > 520)' in doc
    assert "toBottom(true)" in doc
    # چت مثل تلگرام از آخرین پیام باز می‌شود
    assert "toBottom(false)" in doc


# ── ۳) رسانه باز می‌شود: endpoint لینک + لایت‌باکس + پلیر ───────
def test_media_served_via_export_link_and_openable():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        _seed_media_chat(store)
        code, count = create_export_link(
            store, 111, 555, profile=dict(PROFILE, chat_id=555))
        assert code and count == 8
        doc = open(resolve_export_link(store.db_path, code),
                   encoding="utf-8").read()
        base = f"/e/{code}/media"
        # عکس/استیکر: کلیک = لایت‌باکس؛ ویدیو/گیف: پخش + بزرگ‌کردن
        assert f'data-lightbox="image" data-src="{base}/2"' in doc
        assert f'data-lightbox="image" data-src="{base}/6"' in doc
        assert f'<video class="bubble-media" controls' in doc
        assert f'src="{base}/4"' in doc and "1:15" in doc
        assert f'src="{base}/5"' in doc and "autoplay loop muted" in doc
        assert 'data-lightbox="video"' in doc
        assert "bubble-sticker-only" in doc
        # ویس: پلیر با دکمه‌ی پخش/توقف، موج، مدت
        assert "data-player" in doc and 'class="voice-play"' in doc
        assert "ic-pause" in doc and "0:42" in doc
        assert f'<audio preload="none" src="{base}/3">' in doc
        # فایل: دانلود از همان endpoint
        assert f'href="{base}/7?dl=1"' in doc
        assert 'download="a.pdf"' in doc
        # endpoint فقط رسانه‌ی همان لینک/چت/پیام را می‌دهد
        root = os.path.join(tmp, "archive")
        info = resolve_export_media(store.db_path, code, 2,
                                    media_root=root)
        assert info and info["mime"] == "image/jpeg"
        assert open(info["path"], "rb").read() == b"\xff\xd8photo"
        info = resolve_export_media(store.db_path, code, 7,
                                    media_root=root)
        assert info["mime"] == "application/pdf"
        assert info["file_name"] == "a.pdf"
        assert resolve_export_media(store.db_path, code, 999,
                                    media_root=root) is None
        assert resolve_export_media(store.db_path, "BadCode9", 2,
                                    media_root=root) is None
        # پیام متنی رسانه ندارد
        assert resolve_export_media(store.db_path, code, 1,
                                    media_root=root) is None


def test_media_path_traversal_and_mime_guard():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        _seed_media_chat(store)
        code, _ = create_export_link(store, 111, 555)
        root = os.path.join(tmp, "archive")
        # دست‌کاری DB: رفرنس/مسیر بیرون از آرشیو هرگز سرو نمی‌شود
        conn = sqlite3.connect(store.db_path)
        conn.execute(
            "UPDATE chat_archive_messages SET media_ref = ?,"
            " media_path = ? WHERE msg_id = 2",
            ("../../etc/passwd", "/etc/passwd"))
        conn.execute(
            "UPDATE chat_archive_messages SET media_mime = ?"
            " WHERE msg_id = 7", ("text/html",))
        conn.commit()
        conn.close()
        assert resolve_export_media(store.db_path, code, 2,
                                    media_root=root) is None
        # MIME اجرایی با نوع امن سرو می‌شود
        info = resolve_export_media(store.db_path, code, 7,
                                    media_root=root)
        assert info["mime"] == "application/octet-stream"


def test_media_ref_survives_server_move_and_old_placeholder():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        store.add_message(111, 555, 1, sender_id=555, date_ts=_ts(),
                          media_type="photo", media_mime="image/jpeg",
                          media_bytes=b"\xff\xd8x")
        row = store.list_messages(111, 555)[0]
        # رفرنس نسبی از این به بعد ذخیره می‌شود
        assert row["media_ref"] == os.path.join("111", "555",
                                                os.path.basename(
                                                    row["media_path"]))
        # جابه‌جایی پوشه‌ی آرشیو (سرور تازه): رسانه گم نمی‌شود
        moved = os.path.join(tmp, "moved-archive")
        shutil.move(os.path.join(tmp, "archive"), moved)
        store2 = ChatArchiveStore(store.db_path, moved)
        row2 = store2.list_messages(111, 555)[0]
        assert row2["media_path"] and os.path.isfile(row2["media_path"])
        # رسانه‌ی قدیمیِ ذخیره‌نشده: جای‌نگهدار تمیز، نه صفحه‌ی خراب
        doc = build_chat_html(PROFILE, [
            {"msg_id": 9, "out": False, "text": "", "date_ts": _ts(),
             "media_type": "video", "media_size": 5000000,
             "media_note": "رسانه دانلود/ذخیره نشد"}], tz=TZ)
        assert 'class="media-placeholder media-video"' in doc
        assert "رسانه دانلود/ذخیره نشد" in doc


# ── ۴) پروفایل با لمس آواتار/اسم ────────────────────────────────
def test_profile_sheet_from_avatar_and_name():
    doc = build_chat_html(PROFILE, [
        {"msg_id": 1, "out": False, "sender_id": 555000111,
         "sender_name": "آرمین رضایی", "sender_username": "armin",
         "text": "سلام", "date_ts": _ts()},
        {"msg_id": 2, "out": True, "sender_id": 111000222,
         "sender_name": "محمدصادق", "sender_username": "sadiq",
         "text": "علیک", "date_ts": _ts(10, 6)}], tz=TZ)
    assert 'id="profile-overlay"' in doc
    assert 'class="header-profile"' in doc
    assert 'data-profile="555000111"' in doc   # هدر + فرستنده + آواتار
    assert 'data-profile="111000222"' in doc   # فرستنده‌ی خودی
    assert 'class="msg-avatar-btn"' in doc
    # داده‌ی پروفایل: عکس، اسم، یوزرنیم، آیدی عددی، بیو
    assert '"bio": "بیوی آرمین"' in doc
    assert '"username": "armin"' in doc
    assert '"id": "555000111"' in doc
    assert "آیدی عددی — لمس برای کپی" in doc
    assert "openProfile" in doc


def test_profile_json_escaping():
    doc = build_chat_html(
        {"chat_id": 7, "peer_name": "</script><b>x</b>",
         "peer_bio": "</script>alert(1)"},
        [{"msg_id": 1, "out": False, "sender_id": 7,
          "sender_name": "</script>", "text": "hi",
          "date_ts": _ts()}], tz=TZ)
    assert "</script><b>x</b>" not in doc
    assert "alert(1)</script>" not in doc
    assert "\\u003c/script\\u003e" in doc


# ── ۵) لمس ریپلای = پرش به پیام اصلی + هایلایت ──────────────────
def test_reply_tap_jumps_and_highlights():
    doc = build_chat_html(PROFILE, [
        {"msg_id": 1, "out": False, "sender_id": 555000111,
         "sender_name": "آرمین", "text": "اصل پیام",
         "date_ts": _ts()},
        {"msg_id": 2, "out": True, "text": "جواب",
         "date_ts": _ts(10, 6), "reply_to_msg_id": 1},
        {"msg_id": 3, "out": False, "text": "ریپلای گمشده",
         "date_ts": _ts(10, 7), "reply_to_msg_id": 999}], tz=TZ)
    assert 'id="msg-1"' in doc and 'data-jump="1"' in doc
    assert 'class="reply-quote" data-jump="1"' in doc
    assert "jumpTo" in doc and "scrollIntoView" in doc
    assert ".row.flash" in doc and "@keyframes flash" in doc
    # ریپلای به پیام ذخیره‌نشده هم تمیز نشان داده می‌شود
    assert "در این خروجی ذخیره نشده" in doc


# ── ۶) خروجی پیوی ساخته می‌شود ──────────────────────────────────
def test_pv_export_builds_from_live_merge_and_empty():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        # پیوی تازه، آرشیو خالی: ادغام تاریخچه‌ی زنده (ردیف‌هایی
        # که _merge_live_history از تلتون می‌سازد) خروجی را پر می‌کند
        rows = [
            {"msg_id": 10, "text": "سلام از تاریخچه", "sender_id": 555,
             "sender_name": "آرمین", "sender_username": "armin",
             "date_ts": _ts(9, 0), "peer_name": "آرمین رضایی",
             "peer_username": "armin"},
            {"msg_id": 11, "text": "", "sender_id": 555,
             "date_ts": _ts(9, 1), "media_type": "photo",
             "media_mime": "image/jpeg", "media_bytes": b"\xff\xd8live"},
            {"msg_id": 12, "text": "جواب من", "sender_id": 111,
             "out": True, "date_ts": _ts(9, 2), "reply_to_msg_id": 10},
        ]
        assert store.add_messages_bulk(111, 555, rows) == 3
        code, count = create_export_link(store, 111, 555)
        assert code and count == 3
        doc = open(resolve_export_link(store.db_path, code),
                   encoding="utf-8").read()
        assert "سلام از تاریخچه" in doc and "جواب من" in doc
        assert f"/e/{code}/media/11" in doc
        # ردیف ناقص آرشیو با ادغام بعدی کامل می‌شود (رسانه/ریپلای)
        store.add_message(111, 777, 1, text="", sender_id=777,
                          date_ts=_ts(), media_type="voice",
                          media_mime="audio/ogg")
        assert store.list_messages(111, 777)[0]["media_path"] is None
        store.add_messages_bulk(111, 777, [
            {"msg_id": 1, "text": "", "sender_id": 777,
             "date_ts": _ts(), "media_type": "voice",
             "media_mime": "audio/ogg", "media_bytes": b"OggS",
             "media_duration": 9}])
        row = store.list_messages(111, 777)[0]
        assert row["media_path"] and row["media_duration"] == 9
        # چت بدون هیچ پیام ذخیره‌شده هم صفحه‌اش ساخته می‌شود
        code2, count2 = create_export_link(
            store, 111, 888, allow_empty=True,
            profile={"peer_name": "کاربر خالی",
                     "peer_username": "emptyuser"})
        assert code2 and count2 == 0
        doc2 = open(resolve_export_link(store.db_path, code2),
                    encoding="utf-8").read()
        assert "کاربر خالی" in doc2 and "@emptyuser" in doc2
        assert "هیچ پیامی" in doc2
        # ولی 777000 هرگز، حتی خالی
        assert create_export_link(store, 111, 777000,
                                  allow_empty=True) == (None, 0)
        assert write_export_file(store, 111, 999) == (None, 0)


def test_pv_wiring_source():
    src = open(os.path.join(ROOT, "cianet/bots/self.py"),
               encoding="utf-8").read()
    # entity از خود رویداد/پیام ریپلای + اسکن دیالوگ‌ها (access_hash)
    assert "peer_entity=peer_entity" in src
    assert "await event.get_chat()" in src
    assert "await reply.get_sender()" in src
    assert "iter_dialogs(limit=300)" in src
    assert "_resolve_export_entity" in src
    # ادغام همیشه‌ی تاریخچه‌ی زنده با سقف دانلود رسانه
    assert "_merge_live_history" in src
    assert "add_messages_bulk" in src
    assert "merge_live=False" in src      # حذف خودکار: فقط آرشیو
    assert "allow_empty=True" in src      # خروجی دستی همیشه ساخته می‌شود
    # لینک کوتاه به پیوی ربات کمکی، مثل قبل
    assert 'link = f"{base}/e/{token}"' in src
    assert "_deliver_to_bot_pv(\n                text=text, via_helper=True)" in src
    # خطای ساخت لینک گرفته می‌شود، پیشرفت گیر نمی‌کند
    assert "ساخت لینک خروجی چت" in src


# ── ۱۰) لینک کوتاه + لینک بلند قدیمی + انقضا ────────────────────
def test_short_link_old_long_link_and_expiry():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        _seed_media_chat(store)
        code, count = create_export_link(store, 111, 555)
        assert is_short_code(code) and len(code) == 8
        path = resolve_export_link(store.db_path, code)
        assert path and os.path.isfile(path)
        # کد/توکن خام در DB نیست، فقط هش
        conn = sqlite3.connect(store.db_path)
        token_hash, short_hash = conn.execute(
            "SELECT token_hash, short_hash FROM chat_export_links"
        ).fetchone()
        assert code not in (token_hash, short_hash)
        assert len(token_hash) == 64 and len(short_hash) == 64
        # لینک بلند قدیمیِ ساخته‌شده قبل از این نسخه هنوز کار می‌کند
        import hashlib
        old_token = "oldLongToken_" + "x" * 32
        conn.execute(
            "INSERT INTO chat_export_links (token_hash, owner_id,"
            " chat_id, file_path, created_at, expires_at)"
            " VALUES (?, 111, 555, ?, ?, ?)",
            (hashlib.sha256(old_token.encode()).hexdigest(), path,
             time.time(), time.time() + 3600))
        conn.commit()
        conn.close()
        assert resolve_export_link(store.db_path, old_token) == path
        # رسانه از لینک بلند قدیمی هم سرو می‌شود
        assert resolve_export_media(
            store.db_path, old_token, 2,
            media_root=os.path.join(tmp, "archive"))
        # کد اشتباه و لینک منقضی (۳۰ روز) رد می‌شوند
        assert resolve_export_link(store.db_path, "WrongCd9") is None
        conn = sqlite3.connect(store.db_path)
        conn.execute("UPDATE chat_export_links SET expires_at = ?",
                     (time.time() - 1,))
        conn.commit()
        conn.close()
        assert resolve_export_link(store.db_path, code) is None
        assert resolve_export_media(
            store.db_path, code, 2,
            media_root=os.path.join(tmp, "archive")) is None
        # حذف آرشیو لینک را می‌کشد
        code2, _ = create_export_link(store, 111, 555)
        assert resolve_export_link(store.db_path, code2)
        store.delete_archive(111, 555)
        assert resolve_export_link(store.db_path, code2) is None


def test_old_db_migration():
    # DB نسخه‌ی قبل (بدون peer_bio/media_ref/media_duration/
    # short_hash) با داده‌ی موجود، بدون از دست رفتن چیزی ارتقا
    # پیدا می‌کند و لینک کوتاه/رسانه رویش کار می‌کند.
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "saas.db")
        conn = sqlite3.connect(db)
        conn.executescript(
            "CREATE TABLE chat_archive_chats (owner_id INTEGER NOT NULL,"
            " chat_id INTEGER NOT NULL, peer_name TEXT,"
            " peer_username TEXT, first_seen_at REAL, last_seen_at REAL,"
            " deleted_at REAL, PRIMARY KEY (owner_id, chat_id));"
            "CREATE TABLE chat_archive_messages (owner_id INTEGER NOT"
            " NULL, chat_id INTEGER NOT NULL, msg_id INTEGER NOT NULL,"
            " sender_id INTEGER, sender_name TEXT, sender_username TEXT,"
            " out INTEGER NOT NULL DEFAULT 0, date_ts REAL, text TEXT,"
            " media_type TEXT, media_mime TEXT, media_path TEXT,"
            " media_size INTEGER, media_note TEXT, file_name TEXT,"
            " reply_to_msg_id INTEGER,"
            " deleted INTEGER NOT NULL DEFAULT 0,"
            " PRIMARY KEY (owner_id, chat_id, msg_id));"
            "CREATE TABLE chat_export_links (token_hash TEXT PRIMARY"
            " KEY, owner_id INTEGER NOT NULL, chat_id INTEGER NOT NULL,"
            " file_path TEXT NOT NULL, created_at REAL NOT NULL,"
            " expires_at REAL NOT NULL);")
        conn.execute(
            "INSERT INTO chat_archive_chats VALUES"
            " (111, 555, 'آرمین', 'armin', 1, 1, NULL)")
        conn.execute(
            "INSERT INTO chat_archive_messages (owner_id, chat_id,"
            " msg_id, sender_id, text, date_ts)"
            " VALUES (111, 555, 1, 555, 'پیام قدیمی', ?)", (_ts(),))
        conn.commit()
        conn.close()
        store = ChatArchiveStore(db, os.path.join(tmp, "archive"))
        store.add_message(111, 555, 2, sender_id=555, date_ts=_ts(10, 6),
                          media_type="photo", media_mime="image/jpeg",
                          media_bytes=b"\xff\xd8new", peer_bio="بیو")
        code, count = create_export_link(store, 111, 555)
        assert code and count == 2
        doc = open(resolve_export_link(db, code),
                   encoding="utf-8").read()
        assert "پیام قدیمی" in doc and "بیو" in doc
        assert resolve_export_media(
            db, code, 2, media_root=os.path.join(tmp, "archive"))


def test_panel_routes_source():
    src = open(os.path.join(ROOT, "web_panel.py"),
               encoding="utf-8").read()
    assert '@app.get("/e/{code}")' in src
    assert '@app.get("/e/{code}/media/{msg_id}")' in src
    assert '@app.get("/chat-export/{token}")' in src
    assert '@app.get("/chat-export/{token}/media/{msg_id}")' in src
    assert "resolve_export_media" in src
    assert "noindex" in src
    # هر سه فایل ویرایش‌شده کامپایل می‌شوند
    for rel in ("cianet/chat_export.py", "cianet/bots/self.py",
                "web_panel.py"):
        compile(open(os.path.join(ROOT, rel), encoding="utf-8").read(),
                rel, "exec")
