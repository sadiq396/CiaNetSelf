# -*- coding: utf-8 -*-
"""ᵛ¹ˑ³ live fixes (2026-12-13 night): games delete-before-next-roll,
fal bot/command HTML safety, weather location button, price quote
block, admin stats/list + user detail, version ᵛ¹ˑ³ everywhere."""
import asyncio
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# telethon stub (not installed in sandbox)
_tl = types.ModuleType("telethon")


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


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
             "telethon.tl.functions.auth",
             "telethon.tl.functions.contacts",
             "telethon.tl.functions.messages",
             "telethon.tl.functions.photos",
             "telethon.tl.functions.updates",
             "telethon.tl.types.account"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_version_v15_everywhere():
    import json
    brand = json.loads(_src("BRAND.json"))
    assert brand["version"] == "1.3"
    assert brand["display_version"] == "ᵛ¹ˑ³"
    for rel in ("cianet/core.py", "web_panel.py",
                "web_static/miniapp/index.html",
                "web_static/miniapp/app.js", "README.md",
                "install.sh", "UPDATE.txt"):
        text = _src(rel)
        assert "ᵛ¹ˑ³" in text, rel
        assert "ᵛ¹ˑ⁴" not in text, rel


def test_price_caption_real_blockquote_no_literal_gt():
    from cianet.core import (format_price_caption,
                             format_price_caption_html)
    rows = [("قیمت تومان", "294,490 تومان"), ("قیمت افغانی", "66.92 افغانی"),
            ("قیمت دلار", "$1.0005"), ("تغییر ۲۴ ساعته", "+0.12%"),
            ("حجم معاملات", "$42.0M")]
    cap = format_price_caption("USDT", rows)
    assert not any(ln.startswith("> ") for ln in cap.split("\n")), cap
    assert "**تتر** | USDT" in cap
    assert "66.92" in cap and "109" not in cap
    html = format_price_caption_html("USDT", rows)
    assert html.startswith("<blockquote>") and html.endswith("</blockquote>")
    assert "<b>تتر</b>" in html and "&gt;" not in html
    assert "🤖" not in html and "🕒" not in html
    helper = _src("cianet/bots/helper.py")
    self_src = _src("cianet/bots/self.py")
    assert 'parse_mode="html"' in helper
    assert "format_price_caption_html" in self_src


def test_weather_location_button_small_and_searching_state():
    app = _src("web_static/miniapp/app.js")
    css = _src("web_static/miniapp/styles.css")
    assert ".btn svg{width:18px;height:18px" in css
    assert 'id="wLoc"' in app and "btn ghost block\" type=\"button\" id=\"wLoc\"" not in app
    assert "در حال جستجوی موقعیت شما" in app
    assert "btn.disabled = true" in app
    assert "region=" in app and "country=" in app
    # top bar: label once, state pill hidden (no duplication/clipping)
    assert "#appearState{display:none}" in css
    assert "text-overflow:ellipsis" in css


def test_fal_html_safe_and_single_api():
    from cianet.hafez import fal_caption_html, fal_text_html
    fal = {"ok": True, "title": "غزل 1", "verses": [
        "مصراع *با* _نشانه_ [لینک](x)", "مصراع دوم `کد`"],
        "interpretation": "تعبیر **مهم** است. جمله دوم."}
    cap = fal_caption_html(fal)
    assert "<b>فال حافظ</b>" in cap
    assert "*با*" in cap  # escaped, cannot break the parser
    assert len(cap) <= 1100
    assert "<b>تعبیر فال:</b>" in fal_text_html(fal)
    helper = _src("cianet/bots/helper.py")
    self_src = _src("cianet/bots/self.py")
    assert "fal_text_html" in helper and "fal_text_html" in self_src  # fal text-only in bot 2026-12-14
    assert "فال حافظ فعلاً در دسترس نیست" in self_src  # never silent
    assert "event.respond(text, buttons=own" in helper  # text-only fal, photo panel deleted
    assert "_DICE_GATE_BYPASS" in self_src  # fal text edit bypasses anti-ban gate


def test_admin_stats_list_and_detail():
    saas = _src("cianet/bots/saas.py")
    assert "_admin_edit_or_respond" in saas
    assert "fa_digits(_fcount" not in saas  # English-digit counts
    assert 'f"> {UI.GREEN}' not in saas  # no literal quote markers
    app = _src("web_static/miniapp/app.js")
    for label in ("نام", "یوزرنیم", "آیدی عددی", "بیو", "شماره لاگین",
                  "تاریخ لاگین سلف", "اشتراک", "موجودی کیف پول",
                  "وضعیت سلف"):
        assert label in app, label
    assert "ندارد" in app
    panel = _src("web_panel.py")
    assert "_admin_backfill_profile" in panel
    assert "user_msg_start:" in saas and "user_relogin:" in saas
    assert "user_force_off:" in saas and "شماره لاگین" in saas
    admin_src = _src("cianet/bots/admin.py")
    assert "کد ورود فقط دست خود کاربر است" in admin_src
    assert "GetFullUserRequest" in panel


def test_games_delete_before_next_roll_and_stop_on_failure():
    self_src = _src("cianet/bots/self.py")
    assert 'parse_mode="html"' in helper
    assert "format_price_caption_html" in self_src


def test_weather_location_button_small_and_searching_state():
    app = _src("web_static/miniapp/app.js")
    css = _src("web_static/miniapp/styles.css")
    assert ".btn svg{width:18px;height:18px" in css
    assert 'id="wLoc"' in app and "btn ghost block\" type=\"button\" id=\"wLoc\"" not in app
    assert "در حال جستجوی موقعیت شما" in app
    assert "btn.disabled = true" in app
    assert "region=" in app and "country=" in app
    # top bar: label once, state pill hidden (no duplication/clipping)
    assert "#appearState{display:none}" in css
    assert "text-overflow:ellipsis" in css


def test_fal_html_safe_and_single_api():
    from cianet.hafez import fal_caption_html, fal_text_html
    fal = {"ok": True, "title": "غزل 1", "verses": [
        "مصراع *با* _نشانه_ [لینک](x)", "مصراع دوم `کد`"],
        "interpretation": "تعبیر **مهم** است. جمله دوم."}
    cap = fal_caption_html(fal)
    assert "<b>فال حافظ</b>" in cap
    assert "*با*" in cap  # escaped, cannot break the parser
    assert len(cap) <= 1100
    assert "<b>تعبیر فال:</b>" in fal_text_html(fal)
    helper = _src("cianet/bots/helper.py")
    self_src = _src("cianet/bots/self.py")
    assert "fal_text_html" in helper and "fal_text_html" in self_src  # fal text-only in bot 2026-12-14
    assert "فال حافظ فعلاً در دسترس نیست" in self_src  # never silent
    assert "event.respond(text, buttons=own" in helper  # text-only fal, photo panel deleted
    assert "_DICE_GATE_BYPASS" in self_src  # fal text edit bypasses anti-ban gate


def test_admin_stats_list_and_detail():
    saas = _src("cianet/bots/saas.py")
    assert "_admin_edit_or_respond" in saas
    assert "fa_digits(_fcount" not in saas  # English-digit counts
    assert 'f"> {UI.GREEN}' not in saas  # no literal quote markers
    app = _src("web_static/miniapp/app.js")
    for label in ("نام", "یوزرنیم", "آیدی عددی", "بیو", "شماره لاگین",
                  "تاریخ لاگین سلف", "اشتراک", "موجودی کیف پول",
                  "وضعیت سلف"):
        assert label in app, label
    assert "ندارد" in app
    panel = _src("web_panel.py")
    assert "_admin_backfill_profile" in panel
    assert "user_msg_start:" in saas and "user_relogin:" in saas
    assert "user_force_off:" in saas and "شماره لاگین" in saas
    admin_src = _src("cianet/bots/admin.py")
    assert "کد ورود فقط دست خود کاربر است" in admin_src
    assert "GetFullUserRequest" in panel


def test_games_delete_before_next_roll_and_stop_on_failure():
    # Fake Telethon so cianet.bots.self imports without the package.
    for name in ("telethon", "telethon.tl", "telethon.tl.functions",
                 "telethon.tl.functions.users", "telethon.tl.types",
                 "telethon.errors", "telethon.events",
                 "telethon.sessions", "telethon.utils",
                 "telethon.extensions", "telethon.extensions.html"):
        sys.modules.setdefault(name, types.ModuleType(name))
    tl = sys.modules["telethon"]
    tl.TelegramClient = object
    tl.errors = sys.modules["telethon.errors"]
    tl.events = sys.modules["telethon.events"]
    for attr in ("FloodWaitError", "SessionPasswordNeededError",
                 "PhoneCodeInvalidError", "PhoneCodeExpiredError",
                 "PhoneNumberInvalidError", "UserAlreadyParticipantError",
                 "ChatAdminRequiredError", "MessageNotModifiedError",
                 "MessageIdInvalidError", "PeerIdInvalidError",
                 "UsernameInvalidError", "UsernameNotOccupiedError",
                 "AuthKeyUnregisteredError", "UserDeactivatedBanError"):
        setattr(tl.errors, attr, type(attr, (Exception,), {}))
    types_mod = sys.modules["telethon.tl.types"]
    for attr in ("InputMediaDice", "MessageEntityBlockquote",
                 "DocumentAttributeFilename"):
        setattr(types_mod, attr, type(attr, (), {
            "__init__": lambda self, **kw: None}))
    sys.modules["telethon.tl.functions.users"].GetFullUserRequest = object
    self_src = _src("cianet/bots/self.py")
    # ordering guarantee in source: delete awaited before next loop roll
    assert "if not await self._delete_dice_attempt(chat_id, msg):" in self_src
    assert "بازی متوقف شد" in self_src
    assert "pts_count" in self_src and "revoke=False" in self_src
    assert "_is_bot_chat" in self_src and "get_messages" in self_src
    assert "_max_attempts = 300 if max_val >= 64 else 80" in self_src


def test_reply_copy_media_types_and_help():
    import asyncio as _a
    import os as _os
    import tempfile as _tf
    from cianet.bots.self import SelfBot
    help_src = _src("cianet/help_text.py")
    assert "کپی پیام با ریپلای" in help_src and "ریپلای روی فیلم" in help_src
    delivered = []

    class FakeMsg:
        def __init__(self, kind):
            self.kind = kind
            self.text = "کپشن" if kind != "text" else "متن پیام"
            self.media = object() if kind != "text" else None
            self.voice = object() if kind == "voice" else None
            self.file = types.SimpleNamespace(size=100)

        async def download_media(self, file=None, progress_callback=None):
            if progress_callback: progress_callback(50, 100)
            path = file + ".bin"
            with open(path, "wb") as fh:
                fh.write(b"x")
            return path

    class FakeEvent:
        def __init__(self, msg):
            self._msg = msg
            self.deleted = False

        async def get_reply_message(self):
            return self._msg

        async def delete(self):
            self.deleted = True

    bot = object.__new__(SelfBot)
    bot.COPY_MAX_BYTES = 10 ** 9
    bot.COPY_TIMEOUT = 30

    async def fake_deliver(text=None, file=None, caption=None,
                           voice_note=False, progress_callback=None):
        if progress_callback: progress_callback(100, 100)
        delivered.append((text, bool(file), caption, voice_note))
        return "پیوی ربات"

    bot._deliver_to_bot_pv = fake_deliver
    for kind in ("photo", "video", "voice", "sticker", "file", "text"):
        ev = FakeEvent(FakeMsg(kind))
        _a.run(bot._handle_reply_copy(ev))
        assert ev.deleted, kind
    assert len(delivered) == 6, delivered
    assert delivered[2][3] is True  # voice stays voice note
    assert delivered[5][0] == "متن پیام"
    # no reply -> clear error delivered, command deleted
    ev = FakeEvent(None)
    _a.run(bot._handle_reply_copy(ev))
    assert ev.deleted and "ریپلای بزن" in delivered[-1][0]


if __name__ == "__main__":
    for _name, _fn in sorted(dict(globals()).items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("test_v15_live_fixes: PASS")
