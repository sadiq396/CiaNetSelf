# -*- coding: utf-8 -*-
"""Stub tests: non-activated user must not get the full panel.

Run: python3 tests/test_activation_gate.py
"""
import pathlib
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
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.messages", "telethon.tl.functions.channels",
             "telethon.tl.functions.account", "telethon.tl.functions.users",
             "telethon.tl.functions.contacts", "telethon.tl.functions.photos",
             "telethon.tl.functions.stories", "telethon.tl.functions.bots",
             "telethon.tl.functions.payments", "telethon.tl.functions.help",
             "telethon.tl.functions.auth", "telethon.tl.functions.updates",
             "telethon.tl.functions.phone", "telethon.tl.functions.upload",
             "telethon.tl.functions.folders", "telethon.tl.functions.stats",
             "telethon.tl.functions.langpack", "telethon.tl.functions.bots",
             "telethon.tl.custom", "telethon.tl.patched",
             "telethon.extensions", "telethon.utils", "telethon.helpers",
             "telethon.crypto", "telethon.network", "telethon.sessions",
             "telethon.sync", "telethon.hints", "telethon.requestiter",
             "telethon.client", "telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy

import os
os.environ.pop("HELPER_BOT_USERNAME", None)
os.environ.pop("MAIN_BOT_USERNAME", None)
from cianet.bots import helper as _h  # noqa
from cianet.bots import saas as _s  # noqa

# helper locked -> main bot login, no panel
btns=[b for row in _h.HelperBot.locked_buttons("fa") for b in row]
assert any("رفتن به ربات اصلی و لاگین" in b.text and b.url=="https://t.me/CiaNet_Self_bot?start=activate" for b in btns), [(b.text,b.url) for b in btns]
assert "@CiaNet_Self_bot" in _h.HelperBot.locked_text("fa")
assert "ابزارها" not in " ".join(b.text for b in btns)

# main menu helper button -> helper bot
hb=_s.SaaSBot._helper_panel_button()
assert hb.url=="https://t.me/CiaNet_Self_Support_bot?start=panel", hb.url

saas_src=(ROOT/"cianet/bots/saas.py").read_text()
admin_src=(ROOT/"cianet/bots/admin.py").read_text()
# active branch before login branch, login only in elif
assert saas_src.index("if has_account:") < saas_src.index('self._menu_btn("📱 لاگین کردن سلف"')
assert "سلفت فعال و لاگین شده است" in saas_src  # old-button callback guard
assert "رفتن به ربات کمکی / پنل سلف" in admin_src
assert "CiaNet_Self_Support_bot" in admin_src
# login success no longer dumps main menu for plain user
assert "برای مدیریت سلفت، کلمه‌ی «پنل» رو بفرست" not in admin_src
# login success clearly tells .پنل / .راهنما + key dot commands, helper button kept
for _src in (admin_src, saas_src):
    assert "برای باز شدن صفحه پنل، دستور `.پنل` رو بفرست" in _src
    assert "برای راهنما، دستور `.راهنما` رو بفرست" in _src
    assert "`.تایم`" in _src and "`.مشخصات`" in _src
assert admin_src.index("با موفقیت لاگین شد") < admin_src.index("`.پنل`") < admin_src.index("buttons=_helper_btn", admin_src.index("با موفقیت لاگین شد"))
print("ALL BOT FLOW STUB TESTS PASS")
