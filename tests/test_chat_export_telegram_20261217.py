# -*- coding: utf-8 -*-
"""ظاهر تلگرامی صفحه‌ی خروجی چت (2026-12-17).

هدر با عکس/اسم/@یوزرنیم/آیدی عددی، حباب خودی/طرف مقابل،
اسم+@یوزرنیم+آیدی عددی فرستنده بالای هر گروه پیام، تاریخ و
جای‌نگهدار رسانه. API عمومی chat_export دست نخورده است.
"""
import os
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cianet.chat_export import (  # noqa: E402
    ChatArchiveStore, build_chat_html, write_export_file,
)

TZ = timezone.utc
PROFILE = {
    "chat_id": 555000111, "peer_name": "آرمین رضایی",
    "peer_username": "armin", "avatar_bytes": b"\xff\xd8avatar",
    "owner_name": "محمدصادق", "owner_username": "sadiq",
    "owner_id": 111000222,
}


def _ts(y, mo, d, h=10, mi=5):
    return datetime(y, mo, d, h, mi, tzinfo=TZ).timestamp()


def _msgs():
    return [
        {"msg_id": 1, "out": False, "sender_id": 555000111,
         "sender_name": "آرمین رضایی", "sender_username": "armin",
         "text": "سلام https://example.com/x @armin",
         "date_ts": _ts(2026, 12, 16, 9, 30)},
        {"msg_id": 2, "out": False, "sender_id": 555000111,
         "sender_name": "آرمین رضایی", "sender_username": "armin",
         "text": "پیام دوم پشت‌سرهم", "date_ts": _ts(2026, 12, 16, 9, 31)},
        {"msg_id": 3, "out": True, "sender_id": 111000222,
         "sender_name": "محمدصادق", "sender_username": "sadiq",
         "text": "جواب من", "date_ts": _ts(2026, 12, 16, 9, 32),
         "reply_to_msg_id": 1},
        {"msg_id": 4, "out": False, "sender_id": 555000111,
         "sender_name": "آرمین رضایی", "sender_username": "armin",
         "text": "روز بعد", "date_ts": _ts(2026, 12, 17, 8, 0)},
    ]


def test_header_photo_name_username_numeric_id():
    doc = build_chat_html(PROFILE, _msgs(), tz=TZ)
    assert 'class="header"' in doc
    assert 'class="avatar"' in doc and "data:image/jpeg;base64," in doc
    assert "آرمین رضایی" in doc
    assert "@armin" in doc
    # آیدی عددی ساده، بدون ویرگول/جداکننده
    assert "555000111" in doc and "555,000,111" not in doc
    assert "آیدی عددی" in doc


def test_header_fallback_avatar_and_no_username():
    doc = build_chat_html({"chat_id": 42, "peer_name": "بی یوزرنیم"},
                          _msgs()[:1], tz=TZ)
    assert "avatar-fallback" in doc and "بدون یوزرنیم" in doc
    assert ">42<" in doc or "42" in doc


def test_sender_name_username_id_above_each_group():
    doc = build_chat_html(PROFILE, _msgs(), tz=TZ)
    # گروه ورودی روز اول + گروه خروجی + گروه ورودی روز بعد = ۳ سربرگ
    assert doc.count('class="sender"') == 3
    assert "@armin" in doc and "555000111" in doc
    # پیام خودی هم اسم+@یوزرنیم+آیدی عددی خودش را دارد
    assert "محمدصادق" in doc and "@sadiq" in doc and "111000222" in doc
    # سربرگ فرستنده قبل از متن اولین پیام گروه است
    assert doc.index('class="sender"') < doc.index("سلام")


def test_sender_identity_falls_back_to_peer_and_owner():
    msgs = [
        {"msg_id": 1, "out": False, "text": "بدون مشخصات",
         "date_ts": _ts(2026, 12, 16)},
        {"msg_id": 2, "out": True, "text": "خودی بدون مشخصات",
         "date_ts": _ts(2026, 12, 16, 10, 6)},
    ]
    doc = build_chat_html(PROFILE, msgs, tz=TZ)
    assert doc.count('class="sender"') == 2
    assert "@armin" in doc and "555000111" in doc   # از پروفایل طرف مقابل
    assert "@sadiq" in doc and "111000222" in doc   # از پروفایل مالک


def test_own_other_bubbles_ticks_and_grouping():
    doc = build_chat_html(PROFILE, _msgs(), tz=TZ)
    assert 'class="row row-in row-group-first"' in doc
    assert 'class="row row-out row-group-first"' in doc
    assert "bubble in" in doc and "bubble out" in doc
    assert "has-tail" in doc and "group-first" in doc
    # تیک خوانده‌شده فقط روی پیام خودی
    assert doc.count('class="ticks"') == 1
    # آواتار کوچک کنار گروه ورودی
    assert 'class="msg-avatar"' in doc


def test_dates_day_separator_and_time():
    doc = build_chat_html(PROFILE, _msgs(), tz=TZ)
    assert doc.count('class="day-sep"') == 2
    assert 'data-date="2026-12-16"' in doc
    assert 'data-date="2026-12-17"' in doc
    assert "16 دسامبر 2026" in doc and "17 دسامبر 2026" in doc
    assert "09:30" in doc and "08:00" in doc


def test_media_placeholders_all_types():
    types = [("photo", "عکس"), ("video", "ویدیو"), ("gif", "گیف"),
             ("voice", "ویس"), ("audio", "فایل صوتی"),
             ("video_note", "ویدیوی دایره‌ای"), ("sticker", "استیکر"),
             ("document", "فایل"), ("contact", "مخاطب"),
             ("location", "موقعیت"), ("poll", "نظرسنجی"),
             ("webpage", "لینک")]
    msgs = [{"msg_id": i + 1, "out": i % 2 == 0,
             "sender_id": 555000111, "sender_name": "آرمین",
             "sender_username": "armin", "text": "",
             "date_ts": _ts(2026, 12, 16, 10, i),
             "media_type": t, "media_size": 2048,
             "file_name": f"f{i}.bin" if t == "document" else None,
             "media_note": "رسانه دانلود/ذخیره نشد"}
            for i, (t, _label) in enumerate(types)]
    doc = build_chat_html(PROFILE, msgs, tz=TZ)
    assert doc.count('class="media-placeholder ') == len(types)
    for t, label in types:
        assert f"media-{t}" in doc and label in doc
    assert "f7.bin" in doc and "2.0 KB" in doc
    assert "رسانه دانلود/ذخیره نشد" in doc


def test_embedded_media_still_embedded():
    msgs = [
        {"msg_id": 1, "out": False, "sender_name": "آرمین", "text": "",
         "date_ts": _ts(2026, 12, 16), "media_type": "photo",
         "media_mime": "image/jpeg", "media_bytes": b"\xff\xd8jpg"},
        {"msg_id": 2, "out": True, "sender_name": "من", "text": "",
         "date_ts": _ts(2026, 12, 16, 10, 6), "media_type": "voice",
         "media_mime": "audio/ogg", "media_bytes": b"OggSfake"},
        {"msg_id": 3, "out": False, "sender_name": "آرمین", "text": "",
         "date_ts": _ts(2026, 12, 16, 10, 7), "media_type": "document",
         "media_mime": "application/pdf", "media_bytes": b"%PDF",
         "media_size": 4, "file_name": "a.pdf"},
    ]
    doc = build_chat_html(PROFILE, msgs, tz=TZ)
    assert 'class="bubble-media"' in doc
    assert "data:image/jpeg;base64," in doc
    assert "<audio" in doc and "voice-wave" in doc
    assert 'download="a.pdf"' in doc


def test_escaping_and_linkify():
    msgs = [{"msg_id": 1, "out": False,
             "sender_name": "<b>بد</b>", "sender_username": "x",
             "sender_id": 7,
             "text": "<script>alert(1)</script> https://example.com/a",
             "date_ts": _ts(2026, 12, 16)}]
    doc = build_chat_html(
        {"chat_id": 7, "peer_name": "<i>اسم</i>"}, msgs, tz=TZ)
    assert "<script>alert(1)</script>" not in doc
    assert "&lt;script&gt;" in doc and "&lt;b&gt;بد&lt;/b&gt;" in doc
    assert 'href="https://example.com/a"' in doc


def test_write_export_file_passes_owner_profile():
    with tempfile.TemporaryDirectory() as tmp:
        store = ChatArchiveStore(os.path.join(tmp, "saas.db"),
                                 os.path.join(tmp, "archive"))
        assert store.add_message(
            111000222, 555000111, 1, text="سلام", sender_id=555000111,
            sender_name="آرمین رضایی", sender_username="armin",
            date_ts=_ts(2026, 12, 16), peer_name="آرمین رضایی",
            peer_username="armin")
        assert store.add_message(
            111000222, 555000111, 2, text="جواب", out=True,
            date_ts=_ts(2026, 12, 16, 10, 6))
        path, count = write_export_file(
            store, 111000222, 555000111, tz=TZ,
            profile={"owner_name": "محمدصادق",
                     "owner_username": "sadiq",
                     "owner_id": 111000222,
                     "avatar_bytes": b"\xff\xd8avatar"})
        assert count == 2 and path and os.path.isfile(path)
        doc = open(path, encoding="utf-8").read()
        assert "@armin" in doc and "@sadiq" in doc
        assert "555000111" in doc and "111000222" in doc
        assert "data:image/jpeg;base64," in doc
