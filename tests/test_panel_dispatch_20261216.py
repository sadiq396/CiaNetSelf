# -*- coding: utf-8 -*-
"""Stub tests: inline panel buttons work ONLY for the panel owner.

Run: python3 tests/test_panel_ownership.py
"""
import asyncio
import pathlib
import sys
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
             "telethon.tl.functions.messages", "telethon.tl.functions.channels",
             "telethon.tl.functions.account", "telethon.tl.functions.users",
             "telethon.tl.functions.contacts", "telethon.tl.functions.photos",
             "telethon.tl.functions.stories", "telethon.tl.functions.bots",
             "telethon.tl.functions.payments", "telethon.tl.functions.help",
             "telethon.tl.functions.auth", "telethon.tl.functions.updates",
             "telethon.tl.functions.phone", "telethon.tl.functions.upload",
             "telethon.tl.functions.folders", "telethon.tl.functions.stats",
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

from cianet.bots.helper import HelperBot  # noqa

OWNER = 7606881561
OTHER = 123456789

# exact alert text requested by the user (with emoji)
assert HelperBot.PANEL_NOT_YOURS == \
    "🚫 این پنل مال تو نیست، برو برای خودت فعال بکن"


# ── dispatch simulation: EVERY main-panel button, owner + other ──
# 2026-12-16 live report: «بات کار نمیده کاملا» + dead panel buttons.
# Every home button (fa page 0/1) stamped for OWNER must produce an
# edit/respond/delete + answer for the owner, and only the lock alert
# (no action) for anyone else. nav:noop answers only, by design.
import asyncio as _asyncio


class _FakeClient:
    def __init__(self):
        self.handlers = {}

    def on(self, builder):
        def deco(fn):
            self.handlers[builder] = fn
            return fn
        return deco


class _FakeEvent:
    def __init__(self, sender_id, data):
        self.sender_id = sender_id
        self.chat_id = -1001234567890  # group: lock must hold
        self.is_private = False
        self.data = data.encode()
        self.answers, self.actions = [], []
        self.sender = types.SimpleNamespace(
            id=sender_id, first_name="تست", last_name=None,
            username="tester")

    async def answer(self, text=None, alert=False):
        self.answers.append((text, alert))

    async def edit(self, text=None, **kw):
        self.actions.append(("edit", text))

    async def respond(self, text=None, **kw):
        self.actions.append(("respond", text))

    async def delete(self):
        self.actions.append(("delete", None))

    async def get_sender(self):
        return self.sender


_bot = HelperBot()
_bot.client = _FakeClient()
_bot._register()
_cb = _bot.client.handlers["CallbackQuery"]
HelperBot._panel_unlocked = staticmethod(lambda uid: True)
HelperBot._self_enabled = staticmethod(lambda uid: True)


async def _run_dispatch():
    checked = 0
    for page in (0, 1):
        rows = HelperBot._own_buttons(
            HelperBot.home_buttons("fa", page), OWNER)
        for row in rows:
            for b in row:
                if getattr(b, "url", None):
                    continue
                data = b.data.decode()
                owner, inner = HelperBot._decode_owner_callback(data)
                assert owner == OWNER and inner, (b.text, data)
                ev = _FakeEvent(OWNER, data)
                await _cb(ev)
                assert ev.answers, (b.text, inner, "no answer")
                if inner != "nav:noop":
                    assert ev.actions, (b.text, inner, "dead button")
                ev2 = _FakeEvent(OTHER, data)
                await _cb(ev2)
                assert ev2.actions == [], (b.text, inner, ev2.actions)
                assert ev2.answers == [
                    (HelperBot.PANEL_NOT_YOURS, True)], (b.text, ev2.answers)
                checked += 1
    assert checked >= 20, checked
    print(f"PANEL DISPATCH OK: {checked} buttons owner+lock")


_asyncio.run(_run_dispatch())
print("ALL PANEL DISPATCH TESTS PASS")
