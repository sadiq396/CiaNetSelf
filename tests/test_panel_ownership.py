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

# encode/decode/check: owner allowed, other blocked, legacy blocked
enc = HelperBot._encode_owner_callback("hclose", OWNER)
assert enc == f"o{OWNER}|hclose"
assert HelperBot._check_panel_owner(enc, OWNER) == (True, "hclose")
assert HelperBot._check_panel_owner(enc, OTHER) == (False, "hclose")
assert HelperBot._check_panel_owner("hclose", OWNER) == (False, "hclose")
assert HelperBot._check_panel_owner("", OWNER)[0] is False
assert HelperBot._check_panel_owner(enc, None)[0] is False
# re-stamping replaces owner instead of nesting
assert HelperBot._encode_owner_callback(enc, OTHER) == f"o{OTHER}|hclose"


def _flat(rows):
    return [b for row in rows for b in row]


# every callback button on every panel surface carries the owner;
# URL buttons stay untouched
for rows in (HelperBot.home_buttons("fa"),
             HelperBot.home_buttons("en", 1),
             HelperBot.tools_hub_buttons("fa", 0),
             HelperBot.tools_hub_buttons("fa", 4),
             HelperBot.help_index_buttons("fa"),
             HelperBot.locked_buttons("fa"),
             HelperBot.back_buttons("fa"),
             [HelperBot._panel_footer("fa")]):
    stamped = HelperBot._own_buttons(rows, OWNER)
    for b in _flat(stamped):
        if b.url:
            assert b.data is None, (b.text, b.data)
        else:
            data = b.data.decode()
            owner, inner = HelperBot._decode_owner_callback(data)
            assert owner == OWNER and inner, (b.text, data)
            assert len(b.data) <= 64, (b.text, data)
# close button specifically (last footer button)
close = HelperBot._own_buttons([HelperBot._panel_footer("fa")], OWNER)[0][-1]
assert close.data.decode() == f"o{OWNER}|hclose"

# ── handler-level stub: other user blocked, owner allowed ────────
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
        self.data = data.encode()
        self.answers = []
        self.edits = []
        self.sender = types.SimpleNamespace(
            id=sender_id, first_name="تست", last_name=None,
            username="tester")

    async def answer(self, text=None, alert=False):
        self.answers.append((text, alert))

    async def edit(self, text=None, **kw):
        self.edits.append((text, kw))

    async def respond(self, text=None, **kw):
        self.edits.append((text, kw))

    async def get_sender(self):
        return self.sender


bot = HelperBot()
bot.client = _FakeClient()
bot._register()
cb = bot.client.handlers["CallbackQuery"]
HelperBot._panel_unlocked = staticmethod(lambda uid: True)


async def _run():
    # other user taps close/tools/language/help -> alert, no action
    for route in ("hclose", "hb:fa:tools", "hl:en", "hhelp:fa",
                  "htoolspage:fa:1", "hf:sf:tgl:enabled"):
        ev = _FakeEvent(OTHER, HelperBot._encode_owner_callback(route, OWNER))
        await cb(ev)
        assert ev.edits == [], (route, ev.edits)
        assert ev.answers == [(HelperBot.PANEL_NOT_YOURS, True)], \
            (route, ev.answers)
    # legacy unowned callback -> blocked too (old panels unusable)
    ev = _FakeEvent(OTHER, "hclose")
    await cb(ev)
    assert ev.edits == [] and ev.answers[0][1] is True
    # owner taps close -> works
    ev = _FakeEvent(OWNER, HelperBot._encode_owner_callback("hclose", OWNER))
    await cb(ev)
    assert len(ev.edits) == 1 and "بسته شد" in ev.edits[0][0], ev.edits
    # owner opens tools -> works, and every button on the new page
    # is re-stamped with the same owner
    ev = _FakeEvent(OWNER, HelperBot._encode_owner_callback("hb:fa:tools", OWNER))
    await cb(ev)
    assert len(ev.edits) == 1, ev.edits
    btns = _flat(ev.edits[0][1]["buttons"])
    assert btns and all(
        HelperBot._decode_owner_callback(b.data.decode())[0] == OWNER
        for b in btns if not b.url), [b.data for b in btns]
    # owner pages through tools (page 5 like the screenshot) -> works
    ev = _FakeEvent(OWNER, HelperBot._encode_owner_callback("htoolspage:fa:4", OWNER))
    await cb(ev)
    assert len(ev.edits) == 1, ev.edits


asyncio.run(_run())
print("ALL PANEL OWNERSHIP STUB TESTS PASS")
