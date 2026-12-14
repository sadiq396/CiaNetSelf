# -*- coding: utf-8 -*-
"""End-to-end callback dispatch simulation (live bug 2026-12-13 night:
«بیشتر دکمه های ربات کار نمیده باید کار کنه»).

Static route-vs-handler audit was not enough, so this test actually
dispatches every registry callback through the real helper/admin/main
dispatchers with fake Telegram events (owner/admin/other user) and
asserts every tap produces a visible result (answer/alert/edit/send)
with no exception and no silent swallow.
Run: python3 tests/test_callback_dispatch_simulation_20261213.py
"""
import asyncio
import pathlib
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = tempfile.mkdtemp(prefix="cianet-sim-")
OWNER = 111
OTHER = 222


def _install_stubs():
    if "telethon" in sys.modules:
        return
    tel = types.ModuleType("telethon")

    class _Btn:
        def __init__(self, text, data=None, url=None, style=None):
            self.text, self.data, self.url, self.style = text, data, url, style

    class _Button:
        @staticmethod
        def inline(text, data, style=None):
            return _Btn(text, data, style=style)

        @staticmethod
        def url(text, url):
            return _Btn(text, url=url)

        @staticmethod
        def text(text, **kw):
            return _Btn(text)

    class _Client:
        def __init__(self, *a, **kw):
            self.handlers = []

        def on(self, _event):
            def deco(fn):
                self.handlers.append(fn)
                return fn
            return deco

        async def send_message(self, *a, **kw):
            return types.SimpleNamespace(id=1)

        async def get_me(self):
            return types.SimpleNamespace(username="sim_bot", id=999)

    class _Ev:
        def __init__(self, *a, **kw):
            pass

    events = types.SimpleNamespace(
        CallbackQuery=_Ev, NewMessage=_Ev, InlineQuery=_Ev)
    errors = types.SimpleNamespace(
        FloodWaitError=type("FloodWaitError", (Exception,), {}),
        MessageNotModifiedError=type("MessageNotModifiedError", (Exception,), {}),
    )
    tel.Button, tel.TelegramClient = _Button, _Client
    tel.events, tel.errors = events, errors
    tel.__path__ = []
    sys.modules["telethon"] = tel
    sys.modules["telethon.events"] = events
    sys.modules["telethon.errors"] = errors
    errors.__getattr__ = lambda name: type(name, (Exception,), {})
    for sub in ("tl", "tl.functions", "tl.functions.users",
                "tl.functions.account", "tl.functions.messages",
                "tl.functions.channels", "tl.functions.contacts",
                "tl.types", "sessions"):
        mod = types.ModuleType("telethon." + sub)
        mod.__path__ = []
        mod.__getattr__ = lambda name: type(name, (), {
            "__init__": lambda self, *a, **kw: None})
        sys.modules["telethon." + sub] = mod

    core = types.ModuleType("cianet.core")

    def _dummy(*a, **kw):
        return None

    core.__getattr__ = lambda name: _dummy
    core.DB_PATH = str(pathlib.Path(TMP) / "saas.db")
    core.DATA_DIR = TMP
    core.SESSIONS_DIR = TMP
    core.ADMIN_ID = OWNER
    core.OWNER_ID = OWNER
    core.OWNER_IDS = {OWNER}
    core.ROLE_OWNER, core.ROLE_ADMIN = "OWNER", "ADMIN"
    core.ROLE_RESELLER, core.ROLE_USER = "RESELLER", "USER"
    core.NAV_BACK, core.NAV_HOME, core.NAV_NOOP = (
        "nav:back", "nav:home", "nav:noop")
    core.BUTTON_STYLE_SUPPORTED = True
    core.UI_STATES_NEED_DOT = set()
    core.UI_STATE_STYLE = {}
    core.CIANET_SUPPORT_CONTACT = "sadiq_AFG1"
    core.HELPER_HOME_FA = "پنل مدیریت CiaNet Self"
    core.HELPER_HOME_EN = "CiaNet Self panel"
    core.HELPER_ORDER = ("tabchi", "mute", "read", "profile", "games")
    core.HELPER_TOPICS_FA = {
        k: (k, f"صفحه {k}") for k in core.HELPER_ORDER}
    core.HELPER_TOPICS_EN = dict(core.HELPER_TOPICS_FA)
    core.get_role = lambda uid, owner=None: (
        "OWNER" if int(uid) == OWNER else "USER")
    core.load_config = lambda: {}
    core.bot_error_alert_text = lambda e, is_owner=False: "❌ خطا در پردازش این دکمه"
    core.SECURITY_ROUTES = ("sessions:", "tfa:", "getcode:")
    core.FEATURE_LABELS = {}
    core.FONT_CHOICES = []
    core.ACCOUNTS = {}
    core.BOT_STATUS = {}
    core.RESERVED_TAGS = set()
    sys.modules["cianet.core"] = core

    welcome = types.ModuleType("cianet.welcome")
    welcome.DEFAULT_WELCOME_FRAME = ""
    welcome.build_panel_caption = lambda n, i: f"{n} • {i}"
    welcome.build_panel_caption_html = lambda n, i, lang="fa": f"{n} • {i}"
    welcome.build_panel_card = lambda *a, **kw: None
    welcome.panel_display_name = lambda f, l=None: f or "کاربر"
    sys.modules["cianet.welcome"] = welcome

    # updater: never hit the real GitHub repo in simulation
    updater = types.ModuleType("cianet_updater")
    updater.get_version_info = lambda: {
        "repo": "https://github.com/sadiq396/CiaNetSelf.git",
        "branch": "main", "local_commit": None, "remote_commit": None,
        "update_available": False, "error": "offline in simulation",
        "pending_commits": [], "update_source_configured": True,
        "has_local_mods": False, "rolled_back": False,
        "rolled_back_at": 0, "rollback_reason": "",
        "last_check": 0, "last_update_at": 0}
    updater.apply_update = lambda *a, **kw: (
        False, "❌ به مخزن گیت‌هاب دسترسی نیست")
    updater.check_for_update = lambda: None
    sys.modules["cianet_updater"] = updater


class FakeEvent:
    def __init__(self, data, sender_id=OWNER, private=True):
        self.data = data.encode() if isinstance(data, str) else data
        self.sender_id = sender_id
        self.chat_id = sender_id if private else -100123
        self.is_private = private
        self.query = object()
        self.raw_text = ""
        self.visible = []

    async def answer(self, text=None, alert=False, **kw):
        self.visible.append(("answer", text, alert))

    async def edit(self, text=None, **kw):
        self.visible.append(("edit", text, kw.get("buttons")))
        return types.SimpleNamespace(id=1)

    async def respond(self, text=None, **kw):
        self.visible.append(("respond", text, kw.get("buttons")))
        return types.SimpleNamespace(id=1)

    async def get_sender(self):
        return types.SimpleNamespace(
            id=self.sender_id, first_name="محمدصادق",
            last_name="", username="sim")


def _routes(section):
    from cianet.button_registry import BUTTONS
    out = []
    for b in BUTTONS:
        if b["section"] != section or b["id"].startswith("url:"):
            continue
        out.append(b["id"].replace("*", "1"))
    return out


async def _dispatch_all(handler, routes, sender, prefix=""):
    dead, crashed = [], []
    for route in routes:
        ev = FakeEvent(prefix + route, sender_id=sender)
        try:
            await asyncio.wait_for(handler(ev), timeout=10)
        except Exception as e:  # dispatcher must never leak
            crashed.append((route, type(e).__name__, str(e)[:80]))
            continue
        if not ev.visible:
            dead.append(route)
    return dead, crashed


def test_helper_dispatch_simulation():
    _install_stubs()
    from cianet.bots.helper import HelperBot
    bot = HelperBot()
    from telethon import TelegramClient
    bot.client = TelegramClient()
    bot._register()
    handler = bot.client.handlers[-2]  # CallbackQuery (before InlineQuery)
    HelperBot._panel_unlocked = staticmethod(lambda uid: True)
    routes = _routes("helper_home") + _routes("helper_tools") + _routes("nav")
    routes += ["hb:fa:tools", "htoolspage:fa:1", "hpage:fa:0",
               "unknown_route_xyz"]
    for sender, prefix in ((OWNER, f"o{OWNER}|"), (OTHER, f"o{OWNER}|")):
        dead, crashed = asyncio.run(
            _dispatch_all(handler, routes, sender, prefix))
        assert not crashed, crashed[:10]
        assert not dead, f"silent helper buttons for {sender}: {dead[:20]}"
    # locked user: clear alert, never silence
    HelperBot._panel_unlocked = staticmethod(lambda uid: False)
    dead, crashed = asyncio.run(
        _dispatch_all(handler, routes, OTHER, f"o{OTHER}|"))
    assert not crashed and not dead, (crashed[:5], dead[:20])


def test_admin_dispatch_simulation():
    _install_stubs()
    from cianet.bots.admin import AdminBot
    from cianet.bots.ui import NavStack
    from telethon import TelegramClient
    bot = AdminBot.__new__(AdminBot)
    bot.client = TelegramClient()
    bot.standalone = True
    bot.wizards = {}
    bot.nav = NavStack()
    bot.owner_filter = None
    bot.sb = types.SimpleNamespace(load_config=lambda: {}, ACCOUNTS={})
    bot.admin_ids = {OWNER}
    bot._is_admin = lambda uid: int(uid) == OWNER

    async def handler(ev):
        handled = await bot.handle_callback(ev)
        if not handled:
            await ev.answer("این دکمه قدیمی شده است؛ /start را بزن.",
                            alert=True)

    routes = _routes("admin_accounts") + _routes("nav") + ["list", "add"]
    for sender in (OWNER, OTHER):
        dead, crashed = asyncio.run(_dispatch_all(handler, routes, sender))
        assert not crashed, crashed[:10]
        assert not dead, f"silent admin buttons for {sender}: {dead[:20]}"


def test_main_dispatch_simulation():
    _install_stubs()
    from cianet.bots.saas import SaaSBot
    from cianet.bots.ui import NavStack
    from telethon import TelegramClient
    bot = SaaSBot.__new__(SaaSBot)
    bot.client = TelegramClient()
    bot.wizards = {}
    bot.nav = NavStack()
    bot._announce_pending, bot._announce_text, bot._announce_ts = set(), {}, {}
    bot._panel_lock = asyncio.Lock()
    bot._role = lambda uid: "OWNER" if int(uid) == OWNER else "USER"

    async def _false(*a, **kw):
        return False

    async def _true(*a, **kw):
        return True

    bot._enforce_block = _false
    bot._channel_gate = _true
    bot._clear_admin_panel_wizard = _false
    bot._user_has_logged_in_account = lambda uid: True
    bot.admin_panel = types.SimpleNamespace(
        wizards={}, handle_callback=_false)
    bot._sync_admin_panel_scope = lambda uid: None
    bot.sb = types.SimpleNamespace(load_config=lambda: {})
    bot._register_handlers()
    handler = bot.client.handlers[-1]
    routes = (_routes("main_menu") + _routes("admin_main")
              + _routes("reseller") + _routes("main_pages")
              + _routes("nav") + ["unknown_route_xyz"])
    for sender in (OWNER, OTHER):
        dead, crashed = asyncio.run(_dispatch_all(handler, routes, sender))
        assert not crashed, crashed[:10]
        assert not dead, f"silent main buttons for {sender}: {dead[:20]}"


if __name__ == "__main__":
    test_helper_dispatch_simulation()
    print("helper dispatch: PASS")
    test_admin_dispatch_simulation()
    print("admin dispatch: PASS")
    test_main_dispatch_simulation()
    print("main dispatch: PASS")
    print("test_callback_dispatch_simulation_20261213: PASS")
