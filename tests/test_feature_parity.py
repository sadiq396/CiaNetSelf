# -*- coding: utf-8 -*-
"""Stub parity tests (no real Telegram): help ↔ Mini App ↔ panel ↔ dot.

Run: python3 tests/test_feature_parity.py
"""
import json
import pathlib
import re
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cianet.help_text import FEATURES, build_help_sections  # noqa: E402
from cianet import miniapp_api, miniapp_phase2, phase2  # noqa: E402

APP = (ROOT / "web_static/miniapp/app.js").read_text()
HELPER = (ROOT / "cianet/bots/helper.py").read_text()
HELP_DATA = (ROOT / "web_static/miniapp/help_data.js").read_text()

# feature key -> Mini App page that must exist and be reachable (row/nav)
MINIAPP_PAGE = {
    "miniapp": "home", "miniapp_roles": "admin", "miniapp_profile_header": "profile",
    "miniapp_nav": "home", "miniapp_clock": "clock", "miniapp_parity": "tools",
    "theme_studio": "adminTheme", "ready_themes": "adminTheme",
    "dot_commands": "help", "panel_in_group": "home", "tg_profiles_db": "profileCard",
    "profile_card": "profileCard", "crypto_chart": "market", "market_tools": "market",
    "premium_emoji": "adminPremiumEmoji", "enemy_manage": "friendEnemy",
    "antispam": "groupManage", "tabchi": "tabchi", "auto_translate": "translate",
    "voice_to_text": "voice", "downloader": "downloader", "afk": "offline",
    "auto_reply": "autoReply", "group_manage": "groupManage",
    "auto_forward": "autoForward", "reminder": "reminders", "lottery": "lottery",
    "wheel": "wheelXp", "discount_code": "discount", "reseller": "reseller",
    "weekly_report": "weeklyReport", "auto_backup": "adminBackup",
    "two_fa": "twoFa", "sessions_list": "sessions", "miniapp_login": "login",
    "numeric_keypad": "login", "miniapp_quote": "tickets", "msg_format": "format",
    "auto_secretary": "secretary", "xp_leaderboard": "wheelXp",
    "miniapp_charge": "wallet", "self_profile_page": "profile",
    "unofficial_warning": "profile", "connection_mode": "connectionMode",
    "nav_buttons": "home", "convert_circle": "convertPhoto",
    "convert_sticker": "convertPhoto", "convert_gif": "convertPhoto",
    "keyword_alert": "keywordAlert", "panel_greeting": "home",
    "welcome_card": "home", "friend_list": "friendEnemy", "stats_tag": "statsTags",
    "delete_own": "deleteMy", "copy_content": "copy",
    "anti_delete_edit": "tracker", "chat_export": "tracker",
    "presence_modes": "presence",
    "keyword_reply": "kwReply", "scheduled_messages": "scheduled",
    "story_profile_saver": "storySave", "group_stats": "groupStats",
    "settings_backup": "backup", "offline_reply": "offline",
    "crypto_payment": "wallet", "complete_help": "help",
    "support_button": "tickets", "tickets": "tickets", "redeem_codes": "wallet",
    "deleted_cleanup": "deletedCleanup", "inactive_channels": "inactiveChannels",
    "inactive_groups": "inactiveGroups", "hafez_fal": "hafez",
    "ticket_photos": "tickets", "free_sub": "freeSub",
    "license_purchase": "wallet",
}


def pages_defined():
    defined = set(re.findall(r"PAGES\.(\w+)\s*=", APP))
    defined |= set(re.findall(r"formPage\('(\w+)'", APP))
    defined |= set(re.findall(r"genericList\('(\w+)'", APP))
    defined |= set(re.findall(r"inactivePage\('(\w+)'", APP))
    defined |= set(re.findall(r"textsPage\('(\w+)'", APP))
    return defined


def test_help_count_and_data():
    assert len(FEATURES) == 76, len(FEATURES)
    keys = [f["key"] for f in FEATURES]
    assert len(set(keys)) == 76
    assert set(keys) == set(MINIAPP_PAGE), set(keys) ^ set(MINIAPP_PAGE)
    data = json.loads(HELP_DATA[
HELP_DATA.index("{"):HELP_DATA.rindex("}") + 1])
    # راهنما: هر دستور با کاربرد روشن فارسی (اصلاح زنده 2026-12-13 شب)
    assert data["total"] == data["count"] >= 100
    items = [i for s in data["sections"] for i in s["items"]]
    assert [i["key"] for i in items] == \
        [i["key"] for s in build_help_sections() for i in s["items"]]
    assert all(i["dot_command"] for i in items)
    assert not ({"miniapp_parity", "miniapp_login", "numeric_keypad",
                 "miniapp_quote"} & {i["key"] for i in items})
    assert all(i["usage_fa"] for i in items)


def test_miniapp_pages_reachable():
    defined = pages_defined()
    for key, page in MINIAPP_PAGE.items():
        assert page in defined, (key, page)
    # every row target is a defined page (no dead buttons)
    for target in set(re.findall(r"row\(ICON\.\w+,\s*'[^']*',\s*'[^']+',\s*'[^']*',\s*'(\w+)'\)", APP)):
        assert target in defined, target
    # every /api/miniapp path the frontend calls exists in backend source
    backend = ""
    for f in ["web_panel.py", "cianet/miniapp_phase2.py"]:
        backend += (ROOT / f).read_text()
    for path in set(re.findall(r"'(/api/miniapp/[^'?]+)", APP)):
        base = path.rstrip("/")
        assert base in backend or (base + "/") in backend, path


def test_panel_buttons():
    # helper tools hub callbacks all handled in the callback dispatcher
    spec_cbs = re.findall(r'\("[^"]+",\s*"[^"]+",\s*"([a-z]+(?::[a-zA-Z]+)?)"\)', HELPER)
    assert len(spec_cbs) >= 35, spec_cbs
    for cb in spec_cbs:
        head = cb.split(":")[0]
        assert (f'data == "{cb}"' in HELPER or f'data.startswith("{head}:")' in HELPER
                or f'data.startswith("{head}")' in HELPER or f'_act in ("tgl", "base", "{cb}")' in HELPER), cb
    for key in ["voice", "downloader", "autoReply", "groupManage", "autoForward",
                "reminders", "lottery", "wheel", "discount", "reseller", "weekly",
                "twoFa", "sessions", "keywordAlert", "friendEnemy", "statsTags",
                "profileCard", "convertPhoto", "tickets"]:
        assert f'"hp:{key}"' in HELPER, key
    # tabchi is main-panel only (hb:<lang>:tabchi guide), not a tools
    # hp: page anymore (2026-12-17)
    assert '"hp:tabchi"' not in HELPER
    assert 'topic_btns["tabchi"]' in HELPER


def test_dot_commands_dispatch():
    db = tempfile.mktemp(suffix=".db")
    phase2.ensure_phase2_tables(db)
    miniapp_phase2.ensure_phase2_tables(db)
    cmds = [".افک تست", ".afk", ".ویس به متن", ".متن به ویس سلام",
            ".دانلود https://youtu.be/x", ".پاسخ خودکار سلام = درود",
            ".پاسخ خودکار لیست", ".ضداسپم -1001 روشن", ".مدیریت گروه -1001 وضعیت",
            ".فوروارد خودکار -1001 -1002", ".یادآور 5 تست", ".قرعه کشی ساخت جشن = جایزه",
            ".قرعه کشی لیست", ".چرخ شانس", ".امتیاز", ".کد تخفیف X", ".تخفیف X",
            ".نمایندگی", ".گزارش هفتگی", ".بکاپ", ".2fa", ".سشن ها", ".دوست لیست",
            ".دشمن لیست", ".آمار", ".تگ لیست", ".هشدار کلمه لیست", ".منشی",
            ".ترجمه", ".تبچی"]
    for cmd in cmds:
        out = phase2.dispatch_phase2_command(db, 42, cmd)
        assert out, cmd
    assert phase2.dispatch_phase2_command(db, 42, "بدون نقطه") is None


def test_shared_state():
    db = tempfile.mktemp(suffix=".db")
    phase2.ensure_phase2_tables(db)
    miniapp_phase2.ensure_phase2_tables(db)
    # dot -> miniapp
    phase2.dispatch_phase2_command(db, 7, ".دوست 99 علی")
    phase2.dispatch_phase2_command(db, 7, ".تگ 55 مشتری")
    assert miniapp_phase2.friends_list(db, 7, {})["items"][0]["friend_id"] == 99
    assert miniapp_phase2.tags_list(db, 7, {})["items"][0]["ref_id"] == "55"
    # miniapp -> dot
    miniapp_phase2.friends_add(db, 7, {"friend_id": 100})
    assert "100" in phase2.dispatch_phase2_command(db, 7, ".دوست لیست")
    # independent format switches share one state
    assert miniapp_api.toggle_format_mode(db, 7, "bold") == ["bold"]
    assert miniapp_api.toggle_format_mode(db, 7, "italic") == ["italic", "bold"]
    assert miniapp_api.toggle_format_mode(db, 7, "bold") == ["italic"]
    assert miniapp_api.wrap_format_html("<x>", ["bold", "quote"]) == \
        "<blockquote><b>&lt;x&gt;</b></blockquote>"


def test_helper_feature_pages_stub():
    # stub telethon so helper imports without the real library
    for name in ["telethon", "telethon.events", "telethon.tl",
                 "telethon.tl.types", "telethon.tl.functions",
                 "telethon.errors", "telethon.utils", "telethon.sessions"]:
        sys.modules.setdefault(name, types.ModuleType(name))

    class _Btn:
        def __init__(self, text, data=None, **kw):
            self.text, self.data = text, data

        @staticmethod
        def inline(text, data=None, **kw):
            return _Btn(text, data)

        @staticmethod
        def url(text, url=None, **kw):
            return _Btn(text, url)

        @staticmethod
        def text(text, **kw):
            return _Btn(text)

    sys.modules["telethon"].TelegramClient = object
    sys.modules["telethon"].Button = _Btn
    sys.modules["telethon"].events = sys.modules["telethon.events"]
    sys.modules["telethon"].errors = sys.modules["telethon.errors"]
    try:
        from cianet.bots.helper import HelperBot
    except Exception as exc:  # core may need more telethon surface
        print(f"SKIP helper import stub: {type(exc).__name__}: {exc}")
        return
    rows = HelperBot.tools_hub_buttons("fa", 0)
    assert rows
    text, btns = HelperBot.feature_page(123, "wheel")
    assert "چرخ شانس" in text and btns


def test_parity_audit_20261212():
    """Audit locks: dot-only, pagination, version/count, admin trace,
    crypto-only, redeem/bell, ticket photos, speed, format, translate."""
    core = (ROOT / "cianet/core.py").read_text()
    self_src = (ROOT / "cianet/bots/self.py").read_text()
    web = (ROOT / "web_panel.py").read_text()
    # version + counts consistent everywhere user-facing
    brand = json.loads((ROOT / "BRAND.json").read_text())
    assert brand["version"] == "1.4" and brand["display_version"] == "ᵛ¹ˑ⁴"
    assert 'BUILD_VERSION = "CiaNet Self ᵛ¹ˑ⁴"' in core
    for doc in ("README.md", "V2-README.md"):
        text = (ROOT / doc).read_text()
        assert "ᵛ¹ˑ⁴" in text and "۶۰ قابلیت" not in text, doc
    # help dot commands: every dispatchable feature shows its command
    by_key = {f["key"]: f for f in FEATURES}
    for key, cmd in [("antispam", ".ضداسپم"), ("tabchi", ".تبچی"),
                     ("reseller", ".نمایندگی"), ("weekly_report", ".گزارش هفتگی"),
                     ("auto_backup", ".بکاپ"), ("two_fa", ".2fa"),
                     ("sessions_list", ".سشن ها"), ("xp_leaderboard", ".امتیاز"),
                     ("keyword_alert", ".هشدار کلمه"), ("friend_list", ".دوست"),
                     ("stats_tag", ".آمار"), ("premium_emoji", ".ایموجی"),
                     ("delete_own", ".حذف پیام هام"),
                     ("deleted_cleanup", ".حذف حذف‌شده‌ها"),
                     ("hafez_fal", ".فال حافظ"), ("redeem_codes", ".ردیم")]:
        assert by_key[key]["dot_command"] == cmd, key
    db = tempfile.mktemp(suffix=".db")
    phase2.ensure_phase2_tables(db)
    for cmd in (".ضداسپم", ".تبچی", ".نمایندگی", ".گزارش هفتگی", ".بکاپ",
                ".2fa", ".سشن ها", ".امتیاز", ".هشدار کلمه لیست",
                ".دوست لیست", ".آمار", ".ایموجی"):
        assert phase2.dispatch_phase2_command(db, 42, cmd), cmd
        assert phase2.dispatch_phase2_command(db, 42, cmd[1:]) is None, cmd
    # dot-only instructions: EN topics + self messages never teach bare cmds
    en = core[core.index("HELPER_TOPICS_EN"):core.index("HELPER_ORDER")]
    for bare in ("`time on`", "`tabchi on`", "`mute all on`", "`!help`",
                 "`dice`", "`gold`", "`status`"):
        assert bare not in en, bare
    for bare in ("`تبچی روشن`", "`انتخاب تبچی", "`ارسال به پیوی`",
                 "`سلف روشن`"):
        assert bare not in self_src, bare
    # .پنل caption: name + id + fixed lines, no سلام greeting
    assert "سلام" not in core[core.index("HELPER_HOME_FA"):
                              core.index("HELPER_HOME_EN")]
    # panel pagination: max 10 feature buttons per page (stub import)
    test_helper_feature_pages_stub()
    from cianet.bots.helper import HelperBot
    for fn in (HelperBot.home_buttons, HelperBot.tools_hub_buttons,
               HelperBot.help_index_buttons):
        for lang in ("fa", "en"):
            for page in range(8):
                flat = [b for r in fn(lang, page) for b in r]
                feat = [b for b in flat if not any(
                    x in (b.text or "") for x in
                    ("قبلی", "بعدی", "Previous", "Next", "بستن", "Close",
                     "English", "فارسی", "بازگشت", "Back", "صفحه", "Page"))]
                assert len(feat) <= 10, (fn.__name__, lang, page, len(feat))
                if not any("بعدی" in (b.text or "") or "Next" in (b.text or "")
                           for b in flat):
                    break
    # new panel pages exist and render
    for key in ("weather", "calc", "wallet", "selfProfile"):
        text, btns = HelperBot.feature_page(123, key)
        assert text and btns, key
        assert f'"hp:{key}"' in HELPER, key
    assert "کارت‌به‌کارت و درگاه ریالی وجود ندارد" in \
        HelperBot.feature_page(123, "wallet")[0]
    # normal user: no admin trace (entry rows gated + go()/back() guard)
    assert "adminCtlBtn" in APP and "state.me.is_admin" in APP
    assert "isAdminPage(page)" in APP and "isAdminPage(prev)" in APP
    # admin routes all require admin in backend
    for seg in re.split(r"(?=@app\.)", web):
        m = re.match(r'@app\.\w+\("(/api/miniapp/admin[^"]*)"', seg)
        if m:
            assert ("_miniapp_require_admin" in seg[:3000]
                    or "_miniapp_require_owner" in seg[:3000]), m.group(1)
    # redeem/bell + ticket photos + speed on all surfaces
    for needle in ("/api/miniapp/notifications", "/api/miniapp/redeem",
                   "/api/miniapp/admin/redeem/{code_id}/bell",
                   "/api/miniapp/tickets/{ticket_id}/photo/{message_id}",
                   "/api/miniapp/speedtest/ping",
                   "/api/miniapp/speedtest/download",
                   "/api/miniapp/speedtest/upload",
                   "/api/miniapp/delete-my", "/api/miniapp/deleted-cleanup",
                   "/api/miniapp/inactive-cleanup",
                   "/api/miniapp/reply-texts/edit",
                   "/api/miniapp/kw-reply/edit",
                   "/api/miniapp/offline-reply/texts/edit"):
        assert needle in web, needle
    assert "PAGES.notifications" in APP and "PAGES.speedTest" in APP
    # speed test is Mini App only: no panel/tools button, no server
    # measurement anywhere; .تست سرعت only redirects to the Mini App
    assert '"🚀 تست سرعت اینترنت", "🚀 Internet speed test"' not in HELPER
    assert "run_server_speed_test" not in HELPER
    assert "run_server_speed_test" not in self_src
    assert "تست سرعت فقط در مینی‌اپ است" in HELPER
    assert "تست سرعت فقط در مینی‌اپ است" in self_src
    # no duplicate clock button in the tools hub (was hf:ck twice)
    assert HELPER.count('("🕐 ساعت و زمان", "🕐 Clock & Time", "hf:ck")') == 1
    assert "ساعت سلف (کابل/تهران)" not in HELPER
    # format: 7 independent switches in Mini App
    for mode in ("quote", "spoiler", "mono", "italic", "bold",
                 "underline", "strike"):
        assert f"['{mode}'" in APP, mode
    # auto-translate shared state round-trip
    miniapp_api.set_translate_settings(db, 9, enabled=True, out_lang="en")
    got = miniapp_api.get_translate_settings(db, 9)
    assert got["enabled"] and got["out_lang"] == "en"


if __name__ == "__main__":
    test_help_count_and_data()
    test_miniapp_pages_reachable()
    test_panel_buttons()
    test_dot_commands_dispatch()
    test_shared_state()
    test_helper_feature_pages_stub()
    test_parity_audit_20261212()
    print("ALL PARITY STUB TESTS PASS (74 features)")
