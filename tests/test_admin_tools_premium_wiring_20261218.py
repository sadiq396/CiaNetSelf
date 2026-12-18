# -*- coding: utf-8 -*-
"""آیتم ۵ + سیم‌کشی ۳-۴ سمت ربات (2026-12-18):

- آیکن ایموجی پرمیوم از UI.btn/UI.url و مونتاژ markup (paint/
  visible_rows) روی دکمه واقعی می‌نشیند، با کش کوتاه و fail-soft؛
  پنل کمکی هم از همین UI دکمه می‌سازد.
- ویرایشگر پرمیوم ربات: همه دکمه‌های رجیستری با اسم فارسی،
  صفحه‌بندی، بخش کلیدهای قدیمی، ویزارد آیدی عددی/«حذف» روی همان
  جدول مشترک مینی‌اپ.
- «ابزارهای بیشتر» -> «مدیریت کامل اکانت‌ها» هم‌تراز مینی‌اپ:
  فهرست همه اکانت‌ها، قابلیت‌ها، فعال/توقف، هاب کامل، تعیین مالک؛
  همه کالبک‌ها گارد OWNER/ADMIN دارند و backend مشترک صدا زده می‌شود.
"""
import asyncio
import os
import pathlib
import re
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub با style/icon (در سندباکس نصب نیست) ─────────────
class _Style:
    def __init__(self, bg_primary=None, bg_danger=None, bg_success=None,
                 icon=None):
        self.bg_primary = bg_primary
        self.bg_danger = bg_danger
        self.bg_success = bg_success
        self.icon = icon


class _Btn:
    def __init__(self, text, data=None, url=None, style=None, icon=None):
        self.text, self.url = text, url
        self.type = types.SimpleNamespace(data=data, url=url)
        self.style = style if isinstance(style, _Style) else _Style(
            bg_primary=style == "primary", bg_danger=style == "danger",
            bg_success=style == "success", icon=icon)


class _Button:
    @staticmethod
    def inline(text, data=None, style=None, icon=None):
        return _Btn(text, data=data, style=style, icon=icon)

    @staticmethod
    def url(text, url, style=None, icon=None):
        return _Btn(text, url=url, style=style, icon=icon)

    @staticmethod
    def clear():
        return None


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


if "telethon" not in sys.modules:
    _tl = types.ModuleType("telethon")
    _tl.Button = _Button
    _tl.TelegramClient = _Dummy
    _tl.events = types.SimpleNamespace(
        NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
    _tl.errors = types.SimpleNamespace()
    sys.modules["telethon"] = _tl
    for _sub in ("telethon.tl", "telethon.tl.types",
                 "telethon.tl.functions", "telethon.tl.functions.messages",
                 "telethon.tl.functions.channels",
                 "telethon.tl.functions.account",
                 "telethon.tl.functions.users",
                 "telethon.tl.functions.contacts",
                 "telethon.tl.functions.photos",
                 "telethon.tl.functions.stories",
                 "telethon.tl.functions.bots",
                 "telethon.tl.functions.payments",
                 "telethon.tl.functions.help", "telethon.tl.functions.auth",
                 "telethon.tl.functions.updates",
                 "telethon.tl.functions.phone",
                 "telethon.tl.functions.upload",
                 "telethon.tl.functions.folders",
                 "telethon.tl.functions.stats",
                 "telethon.tl.functions.langpack",
                 "telethon.tl.custom", "telethon.tl.patched",
                 "telethon.extensions", "telethon.utils",
                 "telethon.helpers", "telethon.crypto",
                 "telethon.network", "telethon.sessions",
                 "telethon.sync", "telethon.hints",
                 "telethon.requestiter", "telethon.client",
                 "telethon.tl.alltlobjects"):
        _m = types.ModuleType(_sub)
        _m.__getattr__ = lambda name, _D=_Dummy: _D
        sys.modules.setdefault(_sub, _m)
    _tl.__getattr__ = lambda name: _Dummy
# apply_premium_icons کلاس style واقعی را از telethon.tl.types می‌خواند
sys.modules["telethon.tl.types"].KeyboardButtonStyle = _Style

os.environ.pop("HELPER_BOT_USERNAME", None)
os.environ.pop("MAIN_BOT_USERNAME", None)

from cianet import miniapp_api as ma          # noqa: E402
from cianet import premium_emoji as pe        # noqa: E402
from cianet.bots import saas as saas_mod      # noqa: E402
from cianet.bots import ui as ui_mod          # noqa: E402
from cianet.bots.ui import UI                 # noqa: E402

CID = "5368324170671202286"
CID2 = "123456789012345678"
FA = re.compile(r"[\u0600-\u06FF]")


def run(coro):
    return asyncio.run(coro)


class FakeEvent:
    def __init__(self, sender_id=111):
        self.sender_id = sender_id
        self.chat_id = sender_id
        self.edits = []
        self.responds = []
        self.answers = []

    async def edit(self, text, buttons=None, **kw):
        self.edits.append((text, buttons))

    async def respond(self, text, buttons=None, **kw):
        self.responds.append((text, buttons))

    async def answer(self, text=None, alert=False, **kw):
        self.answers.append((text, alert))


def flat(buttons):
    return [b for row in (buttons or []) for b in (row or [])]


def routes(buttons):
    out = []
    for b in flat(buttons):
        data = UI.button_data(b)
        out.append(data.decode() if isinstance(data, bytes) else data)
    return out


class UiPremiumWiringTest(unittest.TestCase):
    def setUp(self):
        self._btn = ui_mod.Button
        self._supported = ui_mod.BUTTON_STYLE_SUPPORTED
        ui_mod.Button = _Button
        ui_mod.BUTTON_STYLE_SUPPORTED = True
        UI._premium_cache = {"at": 9e18, "icons": {
            "user_wallet": int(CID), "url:support": int(CID2),
            "hb:fa:tools": int(CID2)}}
        UI._theme_cache = {"at": 9e18, "buttons": []}

    def tearDown(self):
        ui_mod.Button = self._btn
        ui_mod.BUTTON_STYLE_SUPPORTED = self._supported
        UI.invalidate_premium_cache()
        UI._theme_cache = {"at": 0.0, "buttons": []}

    def test_btn_gets_premium_icon_and_strips_duplicate_emoji(self):
        btn = UI.btn("💰 کیف پول", "user_wallet", style="success")
        self.assertEqual(btn.style.icon, int(CID))
        self.assertTrue(btn.style.bg_success)
        self.assertEqual(btn.text, "کیف پول")
        other = UI.go("📖 راهنما", "user_help")
        self.assertIsNone(other.style.icon)

    def test_helper_route_and_url_button_get_icon(self):
        # پنل کمکی .پنل از همین UI.go/UI.url دکمه می‌سازد
        btn = UI.go("🧰 ابزارها", "hb:fa:tools")
        self.assertEqual(btn.style.icon, int(CID2))
        url_btn = UI.url("☎️ پشتیبانی", "https://t.me/someone")
        self.assertEqual(url_btn.style.icon, int(CID2))

    def test_markup_assembly_applies_icons_to_foreign_buttons(self):
        raw = _Button.inline("💰 کیف پول", b"user_wallet")
        rows = UI.visible_rows([[raw]])
        self.assertEqual(rows[0][0].style.icon, int(CID))
        raw2 = _Button.inline("🟢 آنلاین", b"hb:fa:tools")
        painted = UI.paint([[raw2]])
        self.assertEqual(painted[0][0].style.icon, int(CID2))
        self.assertEqual(painted[0][0].text, "🟢 آنلاین")  # نقطه وضعیت ماند

    def test_cache_short_ttl_no_per_button_db_hits(self):
        calls = []
        orig = pe.button_premium_icons
        pe.button_premium_icons = lambda db: calls.append(db) or {
            "user_wallet": int(CID)}
        try:
            UI.invalidate_premium_cache()
            for _ in range(5):
                UI.btn("کیف پول", "user_wallet")
            self.assertEqual(len(calls), 1)  # یک خواندن برای همه دکمه‌ها
        finally:
            pe.button_premium_icons = orig

    def test_fail_soft_when_db_broken(self):
        orig = pe.button_premium_icons

        def boom(db):
            raise RuntimeError("db down")

        pe.button_premium_icons = boom
        try:
            UI.invalidate_premium_cache()
            btn = UI.btn("💰 کیف پول", "user_wallet")
            self.assertEqual(btn.text, "💰 کیف پول")
            self.assertIsNone(btn.style.icon)
        finally:
            pe.button_premium_icons = orig


class FakeSB:
    """backend مشترک ساختگی: همان توابعی که مینی‌اپ صدا می‌زند."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.states = {}
        self.saved = 0
        self.set_calls = []
        self.ACCOUNTS = {}

    def load_config(self):
        return self.cfg

    def save_config(self, cfg):
        self.cfg = cfg
        self.saved += 1
        return True

    def get_all_state(self, tag):
        return dict(self.states.get(tag, {}))

    def set_state(self, tag, key, value):
        self.set_calls.append((tag, key, value))
        self.states.setdefault(tag, {})[key] = value


def make_bot(cfg=None):
    bot = object.__new__(saas_mod.SaaSBot)
    bot.sb = FakeSB(cfg if cfg is not None else {})
    bot.wizards = {}
    bot.nav = ui_mod.NavStack()
    bot._panel_lock = asyncio.Lock()
    bot.admin_panel = types.SimpleNamespace(
        wizards={},
        _show_account_detail=None)
    bot._sync_admin_panel_scope = lambda uid: None
    bot._clear_admin_panel_wizard = _noop_async
    bot._start_own_wizard = (
        lambda uid, state, data: bot.wizards.__setitem__(
            uid, {"state": state, "data": data}))
    bot._role = lambda uid: saas_mod.ROLE_OWNER
    bot._nav_heal = _nav_heal(bot)
    return bot


async def _noop_async(*a, **kw):
    return None


def _nav_heal(bot):
    async def heal(event, note):
        await event.answer(note, alert=True)
    return heal


CFG = {
    "acc_one": {"owner_user_id": 555, "tg_user_id": 555,
                "phone": "+93700123456", "disabled": False},
    "acc_two": {"owner_user_id": None, "tg_user_id": None,
                "phone": "+93700999999", "disabled": True},
}


class PremiumEditorBotTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        self._db = saas_mod.DB_PATH
        self._log = saas_mod.log_action
        saas_mod.DB_PATH = self.db
        saas_mod.log_action = lambda *a, **kw: None
        UI.invalidate_premium_cache()
        UI._theme_cache = {"at": 9e18, "buttons": []}
        self.bot = make_bot()

    def tearDown(self):
        saas_mod.DB_PATH = self._db
        saas_mod.log_action = self._log
        UI.invalidate_premium_cache()
        UI._theme_cache = {"at": 0.0, "buttons": []}

    def test_editor_lists_all_buttons_persian_paginated(self):
        ev = FakeEvent()
        run(self.bot._admin_show_premium_emoji(ev, saas_mod.ROLE_ADMIN, 0))
        text, buttons = ev.edits[-1]
        edit_routes = [r for r in routes(buttons)
                       if r and r.startswith("premium_emoji_edit:")]
        self.assertEqual(len(edit_routes), 10)
        self.assertIn("premium_emoji_page:1", routes(buttons))
        self.assertIn("premium_emoji_legacy", routes(buttons))
        # هیچ کلید انگلیسی دکمه‌ای در متن/برچسب‌ها نیست
        for r in edit_routes:
            self.assertNotIn(r.split(":", 1)[1], text)
        for b in flat(buttons):
            self.assertRegex(b.text, FA, b.text)
        # صفحه آخر: مجموع همه ۳۹۶ دکمه در صفحه‌ها
        from cianet.button_registry import BUTTONS
        pages = (len(BUTTONS) + 9) // 10
        seen = set()
        for page in range(pages):
            ev2 = FakeEvent()
            run(self.bot._admin_show_premium_emoji(
                ev2, saas_mod.ROLE_OWNER, page))
            seen.update(r.split(":", 1)[1]
                        for r in routes(ev2.edits[-1][1])
                        if r and r.startswith("premium_emoji_edit:"))
        self.assertEqual(seen, {b["id"] for b in BUTTONS})

    def test_editor_guarded(self):
        ev = FakeEvent()
        run(self.bot._admin_show_premium_emoji(ev, saas_mod.ROLE_USER, 0))
        self.assertEqual(ev.edits, [])
        self.assertTrue(ev.answers and ev.answers[-1][1])

    def test_legacy_section_persian_labels(self):
        ev = FakeEvent()
        run(self.bot._admin_show_premium_legacy(ev, saas_mod.ROLE_OWNER, 0))
        text, buttons = ev.edits[-1]
        self.assertIn("مینی‌اپ", text)
        self.assertNotIn("theme_studio", text)
        self.assertIn("premium_emoji_legacy:1", routes(buttons))

    def test_wizard_numeric_save_and_delete_shared_table(self):
        ev = FakeEvent()
        run(self.bot._admin_start_premium_emoji_edit(
            ev, saas_mod.ROLE_OWNER, "user_wallet"))
        self.assertIn("کیف پول", ev.edits[-1][0])
        self.assertNotIn("user_wallet", ev.edits[-1][0])
        data = self.bot.wizards[ev.sender_id]["data"]
        run(self.bot._handle_premium_emoji_wizard(ev, data, CID))
        self.assertEqual(pe.get_button_premium_emoji(self.db, "user_wallet"),
                         int(CID))  # همان جدول مشترک مینی‌اپ
        self.assertIn("کیف پول", ev.responds[-1][0])
        self.assertNotIn(ev.sender_id, self.bot.wizards)
        # حذف
        self.bot.wizards[ev.sender_id] = {"state": "premium_emoji_edit",
                                          "data": {"key": "user_wallet"}}
        run(self.bot._handle_premium_emoji_wizard(
            ev, {"key": "user_wallet"}, "حذف"))
        self.assertIsNone(pe.get_button_premium_emoji(self.db,
                                                      "user_wallet"))

    def test_wizard_invalid_id_keeps_wizard_and_legacy_key(self):
        ev = FakeEvent()
        self.bot.wizards[ev.sender_id] = {"state": "premium_emoji_edit",
                                          "data": {"key": "user_wallet"}}
        run(self.bot._handle_premium_emoji_wizard(
            ev, {"key": "user_wallet"}, "abc"))
        self.assertIn(ev.sender_id, self.bot.wizards)  # ویزارد زنده ماند
        self.assertIsNone(pe.get_button_premium_emoji(self.db,
                                                      "user_wallet"))
        run(self.bot._handle_premium_emoji_wizard(
            ev, {"key": "theme_studio"}, CID2))
        self.assertEqual(
            pe.get_premium_mapping(self.db)["theme_studio"]
            ["custom_emoji_id"], CID2)
        self.assertIn("استودیو تم و دکمه‌ها", ev.responds[-1][0])

    def test_wizard_role_guard(self):
        self.bot._role = lambda uid: saas_mod.ROLE_USER
        ev = FakeEvent()
        self.bot.wizards[ev.sender_id] = {"state": "premium_emoji_edit",
                                          "data": {"key": "user_wallet"}}
        run(self.bot._handle_premium_emoji_wizard(
            ev, {"key": "user_wallet"}, CID))
        self.assertIsNone(pe.get_button_premium_emoji(self.db,
                                                      "user_wallet"))


class AdminAccountsBotTest(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        self._db = saas_mod.DB_PATH
        self._log = saas_mod.log_action
        saas_mod.DB_PATH = self.db
        self.logs = []
        saas_mod.log_action = lambda *a, **kw: self.logs.append(a)
        UI.invalidate_premium_cache()
        UI._premium_cache = {"at": 9e18, "icons": {}}
        UI._theme_cache = {"at": 9e18, "buttons": []}
        import copy
        self.bot = make_bot(copy.deepcopy(CFG))
        entry = types.SimpleNamespace(bot=types.SimpleNamespace(
            my_id=555, online_enabled=False, tracker_enabled=False))
        self.bot.sb.ACCOUNTS = {"acc_one": entry}
        self.entry = entry

    def tearDown(self):
        saas_mod.DB_PATH = self._db
        saas_mod.log_action = self._log
        UI.invalidate_premium_cache()
        UI._theme_cache = {"at": 0.0, "buttons": []}

    def test_admin_tools_contains_account_management(self):
        ev = FakeEvent()
        run(self.bot._show_admin_tools(ev, saas_mod.ROLE_ADMIN))
        text, buttons = ev.edits[-1]
        self.assertIn("admin_all_accounts", routes(buttons))
        self.assertTrue(any("مدیریت کامل اکانت‌ها" in b.text
                            for b in flat(buttons)))
        ev2 = FakeEvent()
        run(self.bot._show_admin_tools(ev2, saas_mod.ROLE_USER))
        self.assertEqual(ev2.edits, [])

    def test_list_all_accounts_with_owner_phone_status_orphan(self):
        ev = FakeEvent()
        run(self.bot._admin_show_all_accounts(ev, saas_mod.ROLE_OWNER, 0))
        text, buttons = ev.edits[-1]
        self.assertIn("acc_one", text)
        self.assertIn("555", text)
        self.assertIn("+93700…", text)          # شماره مثل مینی‌اپ ماسک
        self.assertNotIn("+93700123456", text)
        self.assertIn("آماده", text)            # ready
        self.assertIn("غیرفعال", text)          # disabled
        self.assertIn("بدون مالک", text)        # orphan pill
        self.assertIn("admin_all_acc:acc_one", routes(buttons))
        self.assertIn("admin_all_acc:acc_two", routes(buttons))

    def test_detail_feature_toggles_and_actions(self):
        ev = FakeEvent()
        run(self.bot._admin_show_all_account(
            ev, saas_mod.ROLE_ADMIN, "acc_two"))
        text, buttons = ev.edits[-1]
        rs = routes(buttons)
        for key, _label in saas_mod.FEATURE_LABELS:
            self.assertIn(f"toggle:allacc:acc_two:{key}", rs)
        self.assertIn("enable:allacc:acc_two", rs)       # disabled است
        self.assertIn("admin_all_acc_full:acc_two", rs)
        self.assertIn("orphan_own:acc_two", rs)          # تعیین مالک
        ev2 = FakeEvent()
        run(self.bot._admin_show_all_account(
            ev2, saas_mod.ROLE_ADMIN, "acc_one"))
        rs2 = routes(ev2.edits[-1][1])
        self.assertIn("disable:allacc:acc_one", rs2)
        self.assertNotIn("orphan_own:acc_one", rs2)

    def test_feature_toggle_calls_shared_backend_and_mirrors(self):
        presence, tracker = [], []
        orig_p, orig_t = ma.set_presence_mode, ma.set_tracker_enabled
        ma.set_presence_mode = lambda db, uid, mode: presence.append(
            (uid, mode))
        ma.set_tracker_enabled = lambda db, uid, val: tracker.append(
            (uid, val))
        try:
            ev = FakeEvent()
            run(self.bot._admin_all_account_action_cb(
                ev, saas_mod.ROLE_OWNER,
                "toggle:allacc:acc_one:online_enabled"))
            run(self.bot._admin_all_account_action_cb(
                ev, saas_mod.ROLE_OWNER,
                "toggle:allacc:acc_one:tracker_enabled"))
        finally:
            ma.set_presence_mode, ma.set_tracker_enabled = orig_p, orig_t
        self.assertIn(("acc_one", "online_enabled", True),
                      self.bot.sb.set_calls)
        self.assertIn(("acc_one", "presence_mode", "online"),
                      self.bot.sb.set_calls)
        self.assertEqual(presence, [(555, "online")])
        self.assertEqual(tracker, [(555, True)])
        self.assertTrue(self.entry.bot.online_enabled)  # سلف زنده هم
        self.assertTrue(self.logs)

    def test_enable_disable_calls_shared_backend(self):
        ev = FakeEvent()
        run(self.bot._admin_all_account_action_cb(
            ev, saas_mod.ROLE_ADMIN, "disable:allacc:acc_one"))
        self.assertTrue(self.bot.sb.cfg["acc_one"]["disabled"])
        self.assertIn(("acc_one", "enabled", False),
                      self.bot.sb.set_calls)
        run(self.bot._admin_all_account_action_cb(
            ev, saas_mod.ROLE_ADMIN, "enable:allacc:acc_one"))
        self.assertFalse(self.bot.sb.cfg["acc_one"]["disabled"])
        self.assertGreaterEqual(self.bot.sb.saved, 2)

    def test_full_hub_reuses_account_detail(self):
        opened = []

        async def detail(event, tag):
            opened.append(tag)

        self.bot.admin_panel._show_account_detail = detail
        ev = FakeEvent()
        run(self.bot._admin_open_all_account_full(
            ev, saas_mod.ROLE_OWNER, "acc_one"))
        self.assertEqual(opened, ["acc_one"])

    def test_every_callback_guarded_for_user(self):
        ev = FakeEvent()
        for coro in (
                self.bot._admin_show_all_accounts(
                    ev, saas_mod.ROLE_USER, 0),
                self.bot._admin_show_all_account(
                    ev, saas_mod.ROLE_USER, "acc_one"),
                self.bot._admin_all_account_action_cb(
                    ev, saas_mod.ROLE_USER,
                    "toggle:allacc:acc_one:enabled"),
                self.bot._admin_all_account_action_cb(
                    ev, saas_mod.ROLE_USER, "disable:allacc:acc_one"),
                self.bot._admin_open_all_account_full(
                    ev, saas_mod.ROLE_USER, "acc_one")):
            run(coro)
        self.assertEqual(ev.edits, [])
        self.assertEqual(self.bot.sb.set_calls, [])
        self.assertFalse(self.bot.sb.cfg["acc_one"]["disabled"])
        self.assertTrue(all(a[1] for a in ev.answers))

    def test_dispatch_branches_guarded_in_source(self):
        src = (ROOT / "cianet/bots/saas.py").read_text()
        for route in ("admin_all_accounts", "admin_all_acc:",
                      "admin_all_acc_full:", "toggle:allacc:",
                      "premium_emoji_page:", "premium_emoji_legacy"):
            idx = src.index(f'"{route}"',
                            src.index('data == "admin_tools"'))
            window = src[idx:idx + 400]
            self.assertIn("ROLE_OWNER, ROLE_ADMIN", window, route)


class RequirementsTest(unittest.TestCase):
    def test_telethon_pin_supports_button_icon(self):
        req = (ROOT / "requirements.txt").read_text()
        m = re.search(r"^telethon>=(\d+)\.(\d+)", req, re.M)
        self.assertIsNotNone(m)
        self.assertGreaterEqual((int(m.group(1)), int(m.group(2))), (1, 45))


if __name__ == "__main__":
    unittest.main()
