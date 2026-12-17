# -*- coding: utf-8 -*-
"""خروجی HTML چت + آرشیو ماندگار (آیتم ۷، 2026-12-17).

فقط پیام‌های ذخیره‌شده‌ی قبل از حذف خروجی می‌شوند؛ چت 777000
(کد لاگین) هرگز آرشیو نمی‌شود؛ HTML escape شده و رسانه داخل
خود فایل (base64) است. ماژول chat_export به Telethon وابسته
نیست تا این تست‌ها بدون آن هم اجرا شوند.
"""
import os
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cianet.chat_export import (  # noqa: E402
    ChatArchiveStore, build_chat_html, delete_history_chat_id,
    is_delete_archive_command, is_export_command, write_export_file,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _store(tmp, **kw):
    return ChatArchiveStore(os.path.join(tmp, "saas.db"),
                            os.path.join(tmp, "archive"), **kw)


def test_archive_roundtrip_text_photo_voice():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        assert store.add_message(
            111, 555, 1, text="سلام <script>alert(1)</script>",
            sender_id=555, sender_name="آرمین", sender_username="armin",
            date_ts=1700000000, peer_name="آرمین رضایی",
            peer_username="armin")
        assert store.add_message(
            111, 555, 2, text="", sender_id=111, sender_name="من",
            out=True, date_ts=1700000060, media_type="photo",
            media_mime="image/jpeg", media_bytes=b"\xff\xd8fakejpg")
        assert store.add_message(
            111, 555, 3, sender_id=555, sender_name="آرمین",
            date_ts=1700000120, media_type="voice",
            media_mime="audio/ogg", media_bytes=b"OggSfake")
        # مالک دیگر همان چت را نمی‌بیند
        assert store.count_messages(222, 555) == 0
        assert store.count_messages(111, 555) == 3
        path, count = write_export_file(store, 111, 555,
                                        reason="🗑 این چت حذف شد")
        assert count == 3 and path and os.path.isfile(path)
        doc = open(path, encoding="utf-8").read()
        assert 'dir="rtl"' in doc and "آرمین رضایی" in doc
        assert "@armin" in doc and "555" in doc
        # متن کاربر escape شده، اسکریپت اجرا نمی‌شود
        assert "<script>alert(1)</script>" not in doc
        assert "&lt;script&gt;" in doc
        # عکس و ویس داخل خود فایل جاسازی شده‌اند
        assert "data:image/jpeg;base64," in doc
        assert "<audio" in doc and "data:audio/ogg;base64," in doc
        # محدودیت صادقانه داخل صفحه هست
        assert "قبل از حذف" in doc


def test_service_chat_and_empty_never_archived():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        # 777000 = کد لاگین تلگرام؛ هرگز ذخیره/خروجی نمی‌شود
        assert not store.add_message(111, 777000, 1, text="code 12345",
                                     sender_id=777000)
        assert not store.add_message(111, 555, 1, text="  ",
                                     sender_id=555)
        assert store.count_messages(111, 777000) == 0
        path, count = write_export_file(store, 111, 777000)
        assert path is None and count == 0


def test_media_cap_and_prune():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp, max_messages_per_chat=3, max_media_bytes=10)
        # رسانه‌ی بزرگ‌تر از سقف: پیام می‌ماند، رسانه نه
        assert store.add_message(
            111, 555, 1, sender_id=555, date_ts=1, media_type="video",
            media_mime="video/mp4", media_bytes=b"x" * 50)
        row = store.list_messages(111, 555)[0]
        assert row["media_path"] is None and row["media_note"]
        for mid in range(2, 6):
            store.add_message(111, 555, mid, text=f"m{mid}",
                              sender_id=555, date_ts=mid)
        rows = store.list_messages(111, 555)
        assert [r["msg_id"] for r in rows] == [3, 4, 5]  # هرس قدیمی‌ها


def test_owner_media_budget_evicts_oldest_media_only():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp, max_owner_media_bytes=15)
        for mid in (1, 2):
            store.add_message(
                111, 555, mid, sender_id=555, date_ts=mid,
                media_type="photo", media_mime="image/jpeg",
                media_bytes=b"y" * 10)
        rows = store.list_messages(111, 555)
        assert rows[0]["media_path"] is None       # رسانه‌ی قدیمی پاک شد
        assert rows[1]["media_path"]               # تازه‌تر ماند
        assert len(rows) == 2                      # خود پیام‌ها ماندند


def test_mark_deleted_and_delete_archive():
    with tempfile.TemporaryDirectory() as tmp:
        store = _store(tmp)
        store.add_message(111, 555, 1, text="حذفم کن", sender_id=555,
                          date_ts=1, peer_name="آرمین")
        store.add_message(111, 555, 2, text="میمونم", sender_id=555,
                          date_ts=2)
        assert store.mark_deleted(111, 555, [1]) == 1
        doc = build_chat_html({"chat_id": 555, "peer_name": "آرمین"},
                              store.list_messages(111, 555))
        assert "حذف شده" in doc and "حذفم کن" in doc
        assert store.delete_archive(111, 555) == 2
        assert store.count_messages(111, 555) == 0
        assert store.get_chat(111, 555) is None


def test_delete_history_trigger_detection():
    class UpdateDeleteHistory:
        def __init__(self, peer):
            self.peer = peer
    # پیوی: PeerUser → همان chat_id مثبت
    upd = UpdateDeleteHistory(SimpleNamespace(user_id=555))
    assert delete_history_chat_id(upd) == 555
    # کانال/گروه علامت‌دار تلتون
    upd = UpdateDeleteHistory(SimpleNamespace(channel_id=1234567890))
    assert delete_history_chat_id(upd) == -1001234567890
    # آپدیت‌های دیگر تریگر نیستند
    assert delete_history_chat_id(SimpleNamespace(peer=None)) is None
    assert delete_history_chat_id(None) is None


def test_export_commands():
    assert is_export_command("خروجی چت")
    assert is_export_command("خروجی‌چت")
    assert is_export_command("export chat")
    assert not is_export_command("خروجی چت لطفا")
    assert is_delete_archive_command("حذف آرشیو چت")


def test_html_avatar_reply_and_document():
    msgs = [
        {"msg_id": 1, "out": False, "sender_name": "آرمین",
         "text": "اصل پیام", "date_ts": 1700000000},
        {"msg_id": 2, "out": True, "sender_name": "من",
         "text": "جواب", "date_ts": 1700000060, "reply_to_msg_id": 1},
        {"msg_id": 3, "out": False, "sender_name": "آرمین", "text": "",
         "date_ts": 1700000120, "media_type": "document",
         "media_mime": "application/pdf", "media_bytes": b"%PDF-fake",
         "media_size": 9, "file_name": "a<b>.pdf"},
    ]
    doc = build_chat_html(
        {"chat_id": 555, "peer_name": "آرمین", "peer_username": "armin",
         "avatar_bytes": b"\xff\xd8avatar"}, msgs)
    assert "data:image/jpeg;base64," in doc      # عکس پروفایل
    assert "اصل پیام" in doc and "reply-quote" in doc
    assert 'download="a&lt;b&gt;.pdf"' in doc    # اسم فایل escape شده
    assert "data:application/pdf;base64," in doc


def test_self_wiring_source():
    src = open(os.path.join(ROOT, "cianet/bots/self.py"),
               encoding="utf-8").read()
    # هندلر حذف تاریخچه + آرشیو در کش ردیاب + دستور + تحویل پیوی ربات
    assert "UpdateDeleteHistory" in src
    assert "_on_delete_history" in src
    assert "_archive_message" in src
    assert "_handle_chat_export_cmd" in src
    assert "is_export_command" in src
    # خروجی از مسیر موجود تحویل به پیوی ربات می‌رود
    # تحویل فعلی لینک امن است (نه فایل): create_export_link + متن لینک
    assert "create_export_link" in src
    assert "_deliver_to_bot_pv(\n                text=text, via_helper=True)" in src
    # کمک راهنما ثبت شده
    help_src = open(os.path.join(ROOT, "cianet/help_text.py"),
                    encoding="utf-8").read()
    assert '"chat_export"' in help_src and ".خروجی چت" in help_src
