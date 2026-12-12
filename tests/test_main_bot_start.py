# -*- coding: utf-8 -*-
"""Stub tests for main-bot /start (no real Telegram/network).

Run: python3 tests/test_main_bot_start.py
"""
import asyncio
import pathlib
import re
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class _Dummy:
    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs

    def __call__(self, *args, **kwargs):
        return _Dummy(*args, **kwargs)


class _Button:
    @staticmethod
    def inline(text, data=None, **kw):
        return ("inline", text, data)

    @staticmethod
    def url(text, url=None, **kw):
        return ("url", text, url)

    @staticmethod
    def text(text, **kw):
        return ("text", text)

    @staticmethod
    def request_phone(text, **kw):
        return ("phone", text)

    @staticmethod
    def clear():
        return ("clear",)


class _EventBuilder:
    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs
        self.pattern = kwargs.get("pattern")


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = type(name, (_Dummy,), {})
        setattr(self, name, value)
        return value


def _install_telethon_stub():
    names = [
        "telethon", "telethon.events", "telethon.errors", "telethon.tl",
        "telethon.tl.types", "telethon.tl.types.account",
        "telethon.tl.functions", "telethon.tl.functions.account",
        "telethon.tl.functions.auth", "telethon.tl.functions.contacts",
        "telethon.tl.functions.messages", "telethon.tl.functions.photos",
        "telethon.tl.functions.updates", "telethon.tl.functions.users",
        "telethon.tl.functions.channels", "telethon.sessions",
        "telethon.utils",
    ]
    for name in names:
        sys.modules.setdefault(name, _Module(name))
    tg = sys.modules["telethon"]
    tg.TelegramClient = _Dummy
    tg.Button = _Button
    tg.events = sys.modules["telethon.events"]
    tg.errors = sys.modules["telethon.errors"]
    sys.modules["telethon.events"].NewMessage = _EventBuilder
    sys.modules["telethon.events"].CallbackQuery = _EventBuilder
    sys.modules["telethon.events"].MessageEdited = _EventBuilder
    sys.modules["telethon.events"].MessageDeleted = _EventBuilder
    sys.modules["telethon.events"].InlineQuery = _EventBuilder
    # A few names are used in isinstance/except clauses at import/runtime.
    for name in ["FloodWaitError", "SessionPasswordNeededError",
                 "PhoneCodeInvalidError", "PhoneCodeExpiredError",
                 "PasswordHashInvalidError", "MessageNotModifiedError"]:
        setattr(sys.modules["telethon.errors"], name,
                type(name, (Exception,), {}))


_install_telethon_stub()
from cianet.bots import saas  # noqa: E402
from cianet.core import parse_referral_arg  # noqa: E402


class FakeClient:
    def __init__(self):
        self.handlers = []

    def on(self, builder):
        def deco(fn):
            self.handlers.append((builder, fn))
            return fn
        return deco

    async def download_profile_photo(self, uid):
        return None


class FakeEvent:
    def __init__(self, text="/Start", uid=42, fail_file=False):
        self.raw_text = text
        self.sender_id = uid
        self.chat_id = uid
        self.is_private = True
        self.sender = types.SimpleNamespace(username="realuser",
                                            first_name="Real")
        self.message = types.SimpleNamespace(delete=self._delete)
        self.responses = []
        self.fail_file = fail_file

    async def _delete(self):
        return None

    async def respond(self, text, **kwargs):
        if self.fail_file and kwargs.get("file"):
            raise RuntimeError("card send failed")
        self.responses.append((text, kwargs))
        return types.SimpleNamespace(id=len(self.responses))


def make_bot(*, role="USER", has_account=False, gate=True, menu_error=False):
    bot = object.__new__(saas.SaaSBot)
    bot.client = FakeClient()
    bot.wizards = {}
    bot._gate_blocked = set()

    async def _noop(*args, **kwargs):
        return None

    async def _false(*args, **kwargs):
        return False

    async def _gate(*args, **kwargs):
        return gate

    bot._clear_admin_panel_wizard = _noop
    bot._enforce_block = _false
    bot._channel_gate = _gate
    bot._send_channel_gate_message = lambda event: event.respond("GATE")
    bot._try_delete_gate_message = _noop
    bot._role = lambda uid: role
    bot._user_has_logged_in_account = lambda uid: has_account

    def _menu(chat, role_):
        if menu_error:
            raise RuntimeError("menu exploded")
        assert chat == 42  # sender id, not a group chat id
        return "MENU", [[("inline", "panel", b"panel")]]

    bot._build_main_menu = _menu
    return bot


def patch_db():
    saas.get_user = lambda uid: {"user_id": uid}
    saas.upsert_user = lambda *args: None
    saas.grant_trial_if_eligible = lambda uid: None


async def run_case(bot, event):
    bot._register_handlers()
    start = bot.client.handlers[0][1]
    await start(event)
    return event.responses


async def main():
    patch_db()

    # Pattern: every case, optional @bot/deep-link; no /startfoo.
    pat = re.compile(saas.START_COMMAND_PATTERN)
    for text in ["/start", "/Start", "/START", "/sTaRt@CiaNet_Self_bot",
                 "/Start ref_12345"]:
        assert pat.match(text), text
    for text in ["/startfoo", "start", "/start-foo", "x/start"]:
        assert not pat.match(text), text
    assert parse_referral_arg("/Start@CiaNet_Self_bot ref_12345") == 12345

    # Registration actually uses the case-insensitive pattern.
    bot = make_bot()
    bot._register_handlers()
    assert bot.client.handlers[0][0].pattern == saas.START_COMMAND_PATTERN

    # Inactive user: activation button is first, panel menu still responds.
    ev = FakeEvent("/Start")
    responses = await run_case(make_bot(has_account=False), ev)
    assert len(responses) == 1 and responses[0][0] == "MENU", responses
    first = responses[0][1]["buttons"][0][0]
    assert "ارسال شماره" in first[1] and first[2] == b"start_send_phone", first

    # Activated user and owner: panel without the activation button.
    for bot in [make_bot(has_account=True), make_bot(role=saas.ROLE_OWNER)]:
        ev = FakeEvent("/START")
        responses = await run_case(bot, ev)
        assert len(responses) == 1 and responses[0][0] == "MENU", responses
        assert b"start_send_phone" not in repr(responses).encode(), responses

    # Channel gate still responds (not silence, not panel bypass).
    ev = FakeEvent("/start")
    responses = await run_case(make_bot(gate=False), ev)
    assert responses and responses[0][0] == "GATE", responses

    # Menu/gate/DB exceptions get a visible fallback instead of silence.
    ev = FakeEvent("/Start")
    responses = await run_case(make_bot(menu_error=True), ev)
    assert len(responses) == 1 and "خطای موقت" in responses[0][0], responses

    # Welcome-card send failure falls back to the same text menu.
    welcome = types.ModuleType("cianet.welcome")
    card = ROOT / "tests" / ".tmp-welcome-card.png"
    card.write_bytes(b"png")
    welcome.build_welcome_card = lambda *args: str(card)
    sys.modules["cianet.welcome"] = welcome
    try:
        ev = FakeEvent("/start", fail_file=True)
        responses = await run_case(make_bot(has_account=True), ev)
        assert len(responses) == 1 and responses[0][0] == "MENU", responses
        assert "file" not in responses[0][1], responses
    finally:
        card.unlink(missing_ok=True)

    # Helper + standalone AdminBot use the same case-insensitive pattern.
    for rel in ["cianet/bots/helper.py", "cianet/bots/admin.py"]:
        src = (ROOT / rel).read_text()
        assert r'(?i)^/start(?:@[A-Za-z0-9_]+)?(?:\s+.*)?$' in src, rel

    print("ALL MAIN-BOT /START STUB TESTS PASS")


if __name__ == "__main__":
    asyncio.run(main())
