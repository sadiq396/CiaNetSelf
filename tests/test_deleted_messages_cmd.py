# -*- coding: utf-8 -*-
"""`.پیام حذف کرده` reply command: deleted log query/format + wiring.
Run: python3 tests/test_deleted_messages_cmd.py"""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cianet import miniapp_api as api

OWNER, SENDER, OTHER, GROUP = 111, 7606881561, 222, -100123

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "saas.db")
    # group deletion + private deletion + other sender + edited row
    api.add_tracker_log(db, OWNER, "deleted", reply_to_me=True, chat_id=GROUP,
                        sender_id=SENDER, sender_name="Albert",
                        old_text="پیام گروهی حذف‌شده", media_type=None,
                        sender_username="@albert", chat_title="گروه تست",
                        chat_username="@testgroup")
    api.add_tracker_log(db, OWNER, "deleted", reply_to_me=True, chat_id=SENDER,
                        sender_id=SENDER, sender_name="Albert",
                        old_text="", media_type="photo",
                        sender_username="albert",
                        chat_title="چت خصوصی (پیوی)")
    api.add_tracker_log(db, OWNER, "deleted", reply_to_me=True, chat_id=GROUP,
                        sender_id=OTHER, sender_name="Other",
                        old_text="نباید بیاید")
    api.add_tracker_log(db, OWNER, "edited", reply_to_me=True, chat_id=GROUP,
                        sender_id=SENDER, sender_name="Albert",
                        old_text="قدیمی", new_text="جدید")

    rows = api.deleted_messages_for_sender(db, OWNER, SENDER)
    assert len(rows) == 2, rows
    assert rows[0]["media_type"] == "photo"  # newest first
    assert rows[1]["chat_title"] == "گروه تست"
    assert rows[1]["sender_username"] == "albert"  # @ stripped
    assert api.deleted_messages_for_sender(db, OWNER, 999) == []

    text = api.deleted_messages_text(rows, sender_name="Albert",
                                     sender_id=SENDER,
                                     sender_username="@albert")
    for needle in ("پیام‌های حذف‌شده کاربر", "Albert", "7606881561",
                   "یوزرنیم:** albert", "گروه تست", "testgroup",
                   "پیام گروهی حذف‌شده", "[photo حذف‌شده]",
                   "چت خصوصی (پیوی)"):
        assert needle in text, needle
    assert "@albert" not in text
    assert api.deleted_messages_text([]) == ""
    html = api.markdown_to_blockquote_html(text)
    assert html.startswith("<blockquote expandable>")

# wiring: command variants, group-safe, group deletion recorded, help
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
for needle in ("پیام حذف کرده", "_send_deleted_messages",
               "_remember_deleted", "deleted_messages_for_sender"):
    assert needle in self_src, needle
assert '"پیام حذف کرده", "پیام حذف‌شده"' in self_src  # group-safe
for rel in ("cianet/help_text.py", "web_static/miniapp/help_data.js",
            "web_static/miniapp/app.js"):
    assert "پیام حذف کرده" in (ROOT / rel).read_text(
        encoding="utf-8"), rel
print("test_deleted_messages_cmd PASS")
