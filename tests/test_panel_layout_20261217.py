# -*- coding: utf-8 -*-
"""Panel layout 2026-12-17: tabchi main-only, wheel/lottery/discount/
reseller on main page 2, crypto tools-only, group-admins + tracker via
helper bot with progress, .پنل one message, free-config never deletes.

Run: python3 tests/test_panel_layout_20261217.py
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

from cianet.bots.helper import HelperBot  # noqa: E402
from cianet.bots.ui import UI  # noqa: E402

# isolate from any admin button-theme saved in the workspace DB
UI._saved_buttons = staticmethod(lambda: [])


def _flat(rows):
    return [b for row in rows for b in row]


def _routes(rows):
    out = []
    for b in _flat(rows):
        data = UI.button_data(b)
        if data:
            out.append(data.decode() if isinstance(data, bytes)
                       else str(data))
    return out


def _texts(rows):
    return [b.text or "" for b in _flat(rows)]


MAIN_PAGE2 = {"hp:wheel", "hp:lottery", "hp:discount", "hp:reseller"}

for lang in ("fa", "en"):
    page1 = HelperBot.home_buttons(lang, 0)
    page2 = HelperBot.home_buttons(lang, 1)
    r1, r2 = _routes(page1), _routes(page2)
    # 1) tabchi only on main page 1, guide route hb:<lang>:tabchi
    assert f"hb:{lang}:tabchi" in r1, (lang, r1)
    assert f"hb:{lang}:tabchi" not in r2, (lang, r2)
    assert "hp:tabchi" not in r1 + r2, (lang, r1, r2)
    # 2) wheel/lottery/discount/reseller on main page 2 only
    assert MAIN_PAGE2 <= set(r2), (lang, r2)
    assert not (MAIN_PAGE2 & set(r1)), (lang, r1)
    # 3) crypto not on main panel at all
    assert f"hb:{lang}:crypto" not in r1 + r2, (lang, r1, r2)
    assert not any("کریپتو" in t or "Crypto" in t
                   for t in _texts(page1) + _texts(page2)), lang
    # free config stays full-width on page 1
    assert f"hfreesub:{lang}" in r1, (lang, r1)
    assert f"hfreesub:{lang}" not in r2, (lang, r2)

    # tools hub (all pages): none of tabchi/wheel/lottery/discount/
    # reseller; crypto present exactly there
    tool_routes, tool_texts = [], []
    for page in range(8):
        rows = HelperBot.tools_hub_buttons(lang, page)
        tool_routes += _routes(rows)
        tool_texts += _texts(rows)
        if not any("بعدی" in t or "Next" in t for t in _texts(rows)):
            break
    for gone in ("hp:tabchi", "hp:wheel", "hp:lottery",
                 "hp:discount", "hp:reseller"):
        assert gone not in tool_routes, (lang, gone, tool_routes)
    assert f"hb:{lang}:tabchi" not in tool_routes, lang
    assert f"hb:{lang}:crypto" in tool_routes, (lang, tool_routes)
    for gone_text in ("تبچی", "چرخ شانس", "قرعه‌کشی", "کد تخفیف",
                      "نمایندگی"):
        if lang == "fa":
            assert not any(gone_text in t for t in tool_texts), \
                (gone_text, tool_texts)

# feature pages of main-panel items go back to main panel, not tools
for key in ("tabchi", "wheel", "lottery", "discount", "reseller"):
    _text, rows = HelperBot.feature_page(123, key)
    routes = _routes(rows)
    assert "hh:fa" in routes, (key, routes)
    assert "hb:fa:tools" not in routes, (key, routes)

# ── 10) free-config: edit in place, never delete the panel ──────
class _FakeEvent:
    sender_id = 42

    def __init__(self, edit_fails=False):
        self.edit_fails = edit_fails
        self.calls = []

    async def delete(self):
        self.calls.append("delete")

    async def edit(self, text, buttons=None, parse_mode=None):
        self.calls.append("edit")
        if self.edit_fails:
            raise RuntimeError("caption too long")
        return "edited"

    async def respond(self, text, buttons=None, parse_mode=None,
                      **kw):
        self.calls.append("respond")
        return "responded"


async def _free_sub_checks():
    ev = _FakeEvent()
    out = await HelperBot.send_free_sub(ev, "fa")
    assert out == "edited" and ev.calls == ["edit"], ev.calls
    ev2 = _FakeEvent(edit_fails=True)
    out2 = await HelperBot.send_free_sub(ev2, "fa")
    # fallback is a new message, still without deleting the panel
    assert out2 == "responded" and ev2.calls == ["edit", "respond"], \
        ev2.calls


asyncio.run(_free_sub_checks())

# ── 6) .پنل in helper bot: exactly one photo+caption+buttons ────
async def _panel_one_message():
    bot = HelperBot()
    from cianet.welcome import DEFAULT_WELCOME_FRAME

    async def _card(event, lang):
        return DEFAULT_WELCOME_FRAME, "نام • 42", [[_Btn("x", b"hclose")]]

    bot._build_panel_card = _card
    sent = []

    class _Ev:
        sender_id = 42

        async def respond(self, text, file=None, buttons=None, **kw):
            sent.append((text, file, buttons, kw))
            return "panel"

    out = await bot._send_panel_message(_Ev(), "fa")
    assert out == "panel" and len(sent) == 1, sent
    text, file, buttons, kw = sent[0]
    assert file == DEFAULT_WELCOME_FRAME and buttons, sent
    assert kw.get("force_document") is False, kw


asyncio.run(_panel_one_message())

# ── 4/5) delivery via helper bot (quote block), never main bot ──
class _FakeClient:
    def __init__(self):
        self.sent = []

    def is_connected(self):
        return True

    async def send_message(self, owner, text, parse_mode=None):
        self.sent.append((owner, text, parse_mode))
        return types.SimpleNamespace(id=1)


async def _helper_delivery():
    fake_bot = types.SimpleNamespace(client=_FakeClient())
    HelperBot._live_instance = fake_bot
    try:
        ok = await HelperBot.deliver_via_helper(42, text="🗑 **حذف شد**")
        assert ok is True
        owner, text, mode = fake_bot.client.sent[0]
        assert owner == 42 and "<blockquote" in text and mode == "html"
        msg = await HelperBot.send_via_helper(42, "👑 پیشرفت")
        assert msg is not None and len(fake_bot.client.sent) == 2
    finally:
        HelperBot._live_instance = None
    # no live helper -> False (caller falls back to Saved Messages,
    # never to the main bot)
    assert await HelperBot.deliver_via_helper(42, text="x") is False


asyncio.run(_helper_delivery())

# ── source wiring: admins progress + tracker destination + guard ─
helper_src = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")

gadm = self_src.split("async def _run_gadm_request")[1].split(
    "def _wait_progress")[0]
assert "send_via_helper" in gadm and "AnimatedProgress" in gadm, gadm
assert "via_helper=True" in gadm and "100" in gadm, gadm
assert "_deliver_to_bot_pv(text=text)" not in gadm, gadm

# tracker notices (edit, group delete, PV summary, deleted media)
assert self_src.count("via_helper=True") >= 5, \
    self_src.count("via_helper=True")

# self must not send a second panel inside the helper bot PV
panel_fn = self_src.split("async def _send_help_panel")[1].split(
    "async def _delete_my_in_chat")[0]
assert "HELPER_USERNAME" in panel_fn and "is_private" in panel_fn

# free-config handler never deletes
free_fn = helper_src.split("async def send_free_sub")[1].split(
    "async def send_speed_test")[0]
assert "event.delete" not in free_fn, free_fn

# registry sections follow the new layout
from cianet.button_registry import BUTTONS  # noqa: E402
sections = {b["id"]: b["section"] for b in BUTTONS}
assert sections["hb:fa:crypto"] == "helper_tools", sections
for route in ("hp:wheel", "hp:lottery", "hp:discount", "hp:reseller",
              "hb:fa:tabchi"):
    assert sections[route] == "helper_home", (route, sections[route])
assert "hp:tabchi" not in sections

print("test_panel_layout_20261217 OK")
