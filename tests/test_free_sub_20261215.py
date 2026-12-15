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
        icon = ROOT / "web_static/miniapp" / a["icon"].removeprefix("/miniapp/")
        assert icon.exists() and icon.stat().st_size > 1000, icon

    # متن ربات: نقل‌قول + هر دو لینک داخل <code> (ضربه = کپی)
    html_text = free_sub_html(db)
    assert html_text.startswith("<blockquote")
    assert f"<code>{SUB1}</code>" in html_text
    assert f"<code>{SUB2}</code>" in html_text
    assert "رایگان و بدون محدودیت" in html_text
    assert ".کانفینگ" in html_text
    assert "سازگار با برنامه" in html_text
    assert "دانلود Hiddify از گوگل‌پلی" in html_text
    assert "دانلود V2Box از گوگل‌پلی" in html_text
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
assert "دانلود از گوگل‌پلی" in app_js
assert "کار می‌کند در" not in app_js

web = (ROOT / "web_panel.py").read_text()
assert '@app.get("/api/miniapp/free-sub")' in web
assert '@app.post("/api/miniapp/admin/free-sub")' in web
assert "_miniapp_require_admin(ctx)" in web.split(
    "/api/miniapp/admin/free-sub", 1)[1][:400]

helper = (ROOT / "cianet/bots/helper.py").read_text()
assert "کانفینگ ساب رایگان" in helper and "hfreesub:" in helper
assert "send_free_sub" in helper

self_py = (ROOT / "cianet/bots/self.py").read_text()
assert "_handle_free_sub_cmd" in self_py and '"کانفینگ"' in self_py

help_py = (ROOT / "cianet/help_text.py").read_text()
assert '"free_sub"' in help_py and ".کانفینگ" in help_py
help_data = (ROOT / "web_static/miniapp/help_data.js").read_text()
assert "free_sub" in help_data and ".کانفینگ" in help_data

registry = (ROOT / "cianet/button_registry.py").read_text()
assert "hfreesub:fa" in registry

index = (ROOT / "web_static/miniapp/index.html").read_text()
assert "?v=81" in index

print("test_free_sub_20261215 OK")
