"""کانفینگ ساب رایگان (2026-12-15): پیش‌فرض مالک، ویرایش ادمین،
هر سه سطح (مینی‌اپ/پنل ربات/دستور .کانفینگ) و راهنما."""
import pathlib
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cianet.free_sub import (DEFAULT_FREE_SUB_LINKS, free_sub_html,
                             free_sub_payload, get_free_sub_links,
                             set_free_sub_links, validate_free_sub_link)

SUB1 = "https://quorteam.vspboost.ru/get/aa669b8b-09f8-4e28-b78f-fa410d95de82"
SUB2 = ("https://raw.githubusercontent.com/hamedp-71/Sub_Checker_Creator/"
        "refs/heads/main/final.txt")
assert DEFAULT_FREE_SUB_LINKS == (SUB1, SUB2)

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "saas.db")
    # پیش‌فرض‌ها وقتی چیزی ذخیره نشده
    links = get_free_sub_links(db)
    assert [l["url"] for l in links] == [SUB1, SUB2], links
    assert [l["title"] for l in links] == ["ساب اول", "ساب دوم"]

    payload = free_sub_payload(db)
    assert payload["ok"] and len(payload["links"]) == 2
    assert "بدون محدودیت" in payload["note"]
    assert payload["compat_title"] == "سازگار با برنامه"
    compat = {a["name"]: a for a in payload["compat_apps"]}
    assert compat["Hiddify"]["package"] == "app.hiddify.com"
    assert compat["V2Box"]["package"] == "dev.hexasoftware.v2box"
    for a in compat.values():
        assert a["play_url"].startswith(
            "https://play.google.com/store/apps/details?id=")
    # دانلود پلتفرمی رسمی: اندروید/آیفون هر دو، ویندوز فقط Hiddify
    hid = {d["platform"]: d["url"] for d in compat["Hiddify"]["downloads"]}
    assert hid["android"].endswith("id=app.hiddify.com")
    assert hid["ios"] == ("https://apps.apple.com/app/"
                          "hiddify-proxy-vpn/id6596777532")
    assert hid["windows"].startswith(
        "https://github.com/hiddify/hiddify-app/releases/latest/download/")
    v2 = {d["platform"]: d["url"] for d in compat["V2Box"]["downloads"]}
    assert v2["android"].endswith("id=dev.hexasoftware.v2box")
    assert v2["ios"] == ("https://apps.apple.com/app/"
                         "v2box-v2ray-client/id6446814690")
    assert "windows" not in v2  # نسخه رسمی ویندوز ندارد
    for a in compat.values():
        icon = ROOT / "web_static/miniapp" / a["icon"].removeprefix("/miniapp/")
        assert icon.exists() and icon.stat().st_size > 1000, icon

    # متن ربات: نقل‌قول + هر دو لینک داخل <code> (ضربه = کپی)
    html_text = free_sub_html(db)
    assert html_text.startswith("<blockquote")
    assert f"<code>{SUB1}</code>" in html_text
    assert f"<code>{SUB2}</code>" in html_text
    assert "رایگان و بدون محدودیت" in html_text
    assert ".کانفینگ" in html_text
    # دانلودها فقط متن لینک‌دار با قالب دقیق (بدون دکمه شیشه‌ای):
    # اسم فانتزی هر برنامه خودش لینک دانلود رسمی همان پلتفرم است
    download_block = "\n".join([
        "📥 دانلود برنامه‌های سازگار ▾",
        "◈ ᴀɴᴅʀᴏɪᴅ (اندروید)",
        '├─ ✦ <a href="https://play.google.com/store/apps/details'
        '?id=app.hiddify.com">ʜɪᴅᴅɪꜰʏ</a>',
        '└─ ✦ <a href="https://play.google.com/store/apps/details'
        '?id=dev.hexasoftware.v2box">ᴠ2ʙᴏx</a>',
        "◈ ɪᴏꜱ (آیفون)",
        '├─ ✦ <a href="https://apps.apple.com/app/'
        'hiddify-proxy-vpn/id6596777532">ʜɪᴅᴅɪꜰʏ</a>',
        '└─ ✦ <a href="https://apps.apple.com/app/'
        'v2box-v2ray-client/id6446814690">ᴠ2ʙᴏx</a>',
        "◈ ᴡɪɴᴅᴏᴡꜱ (ویندوز)",
        '└─ ✦ <a href="https://github.com/hiddify/hiddify-app/'
        'releases/latest/download/Hiddify-Windows-Setup-x64.exe">'
        "ʜɪᴅᴅɪꜰʏ</a>",
    ])
    assert download_block in html_text, html_text
    assert "📱 <b>سازگار با برنامه</b>" not in html_text
    assert "کار می‌کند در" not in html_text
    assert "راهنما: لینک را کپی کن" not in html_text

    # ویرایش ادمین ذخیره و خوانده می‌شود (بدون تغییر سورس)
    new = set_free_sub_links(db, "https://example.com/sub1",
                             "https://example.com/sub2.txt")
    assert [l["url"] for l in new] == ["https://example.com/sub1",
                                       "https://example.com/sub2.txt"]
    assert get_free_sub_links(db)[0]["url"] == "https://example.com/sub1"
    conn = sqlite3.connect(db)
    rows = dict(conn.execute(
        "SELECT key, value FROM settings WHERE key LIKE 'free_sub%'"))
    assert rows["free_sub_link_1"] == "https://example.com/sub1"

    # لینک نامعتبر رد می‌شود
    for bad in ("", "example.com/x", "ftp://x/y", "https://x y"):
        try:
            validate_free_sub_link(bad)
            raise AssertionError(f"bad link accepted: {bad!r}")
        except ValueError:
            pass

# سیم‌کشی هر سه سطح + راهنما
app_js = (ROOT / "web_static/miniapp/app.js").read_text()
assert "کانفینگ ساب رایگان" in app_js and "PAGES.freeSub" in app_js
assert "/api/miniapp/free-sub" in app_js
assert "PAGES.adminFreeSub" in app_js
assert "/api/miniapp/admin/free-sub" in app_js
assert "data-copy" in app_js and "کپی لینک" in app_js
assert "سازگار با برنامه" in app_js and "compat_apps" in app_js
# ورودی برجسته در خانه مینی‌اپ، و دیگر داخل ابزارها نیست
home_js = app_js.split("PAGES.home = function")[1].split("PAGES.self =")[0]
assert "free-sub-home-entry" in home_js
assert 'data-go="freeSub"' in home_js and "کانفینگ رایگان" in home_js
tools_js = app_js.split("PAGES.tools = function")[1].split("PAGES.hafez =")[0]
assert "freeSub" not in tools_js and "کانفینگ" not in tools_js
# بخش جدا برای هر پلتفرم با کارت لوگوی رسمی (ویندوز فقط Hiddify از داده)
assert "free-sub-platform" in app_js and "data-platform" in app_js
assert "PLAT_ICON" in app_js
for _plat in ("android", "ios", "windows"):
    assert f"id: '{_plat}'" in app_js
assert 'class="free-sub-plat"' not in app_js
styles = (ROOT / "web_static/miniapp/styles.css").read_text()
assert ".free-sub-home-entry" in styles
assert ".free-sub-platform-head" in styles
assert "data-share" not in app_js.split("PAGES.freeSub")[1].split("genericList")[0]
assert ">باز کردن</a>" not in app_js.split("PAGES.freeSub")[1].split("genericList")[0]
assert "کار می‌کند در" not in app_js

web = (ROOT / "web_panel.py").read_text()
assert '@app.get("/api/miniapp/free-sub")' in web
assert '@app.post("/api/miniapp/admin/free-sub")' in web
assert "_miniapp_require_admin(ctx)" in web.split(
    "/api/miniapp/admin/free-sub", 1)[1][:400]

helper = (ROOT / "cianet/bots/helper.py").read_text()
assert "کانفینگ رایگان" in helper and "hfreesub:" in helper
assert "باز کردن ساب" not in helper
assert "send_free_sub" in helper
# داخل زیرمنوی ابزارها نیست؛ در پنل اصلی است
tools_py = helper.split("def tools_hub_buttons")[1].split(
    "_FEATURE_PAGES")[0]
assert "hfreesub" not in tools_py and "کانفینگ" not in tools_py
# صفحه کانفینگ: هیچ دکمه دانلود شیشه‌ای (UI.url) ندارد، فقط
# بازگشت به پنل اصلی + بستن پنل
send_py = helper.split("async def send_free_sub")[1].split(
    "async def send_speed_test")[0]
assert "UI.url" not in send_py and "FREE_SUB_COMPAT_APPS" not in send_py
assert "پنل اصلی" in send_py and "بستن پنل" in send_py

# چیدمان واقعی پنل اصلی (telethon در سندباکس نیست؛ استاب سبک)
import types as _types
_tl = _types.ModuleType("telethon")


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
_tl.events = _types.SimpleNamespace(
    NewMessage=lambda pattern=None: ("NewMessage", pattern),
    CallbackQuery="CallbackQuery", InlineQuery="InlineQuery")
_tl.errors = _types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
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
             "telethon.tl.functions.help",
             "telethon.tl.functions.auth",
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
    _m = _types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy

from cianet.bots.helper import HelperBot  # noqa: E402

_rows = [[b.text for b in r] for r in HelperBot.home_buttons("fa")]
# ردیف‌ها (ترتیب دکمه‌ها): ابزارها|راهنما، تبچی|فال حافظ،
# تیک|سکوت، بازی‌ها|پروفایل، بعد کانفینگ رایگان تمام‌عرض
_expected = [["راهنما", "ابزارها"], ["فال حافظ", "تبچی"],
             ["سکوت", "تیک"], ["پروفایل", "بازی‌ها"],
             ["کانفینگ رایگان"]]
for _row, _want in zip(_rows, _expected):
    assert len(_row) == len(_want), _rows
    for _text, _label in zip(_row, _want):
        assert _label in _text, _rows
_free_btn = HelperBot.home_buttons("fa")[4][0]
assert (_free_btn.data or b"").decode() == "hfreesub:fa"
# هیچ صفحه‌ای از ابزارها دکمه کانفینگ ندارد
for _page in range(8):
    assert not any(
        "کانفینگ" in b.text
        for r in HelperBot.tools_hub_buttons("fa", _page) for b in r)

self_py = (ROOT / "cianet/bots/self.py").read_text()
assert "_handle_free_sub_cmd" in self_py and '"کانفینگ"' in self_py

help_py = (ROOT / "cianet/help_text.py").read_text()
assert '"free_sub"' in help_py and ".کانفینگ" in help_py
help_data = (ROOT / "web_static/miniapp/help_data.js").read_text()
assert "free_sub" in help_data and ".کانفینگ" in help_data

registry = (ROOT / "cianet/button_registry.py").read_text()
assert "hfreesub:fa" in registry and "'section': 'helper_home'" in \
    registry.split("hfreesub:fa")[1][:80]

index = (ROOT / "web_static/miniapp/index.html").read_text()
assert "?v=83" in index

print("test_free_sub_20261215 OK")
