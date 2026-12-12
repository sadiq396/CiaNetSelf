# -*- coding: utf-8 -*-
"""Admin parity partials: Mini App <-> bot, OWNER-only gates, FA/EN labels.

Run: python3 tests/test_admin_parity.py
"""
import html
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = (ROOT / "web_panel.py").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()
I18N = (ROOT / "web_static/miniapp/i18n.js").read_text()
SAAS = (ROOT / "cianet/bots/saas.py").read_text()


def test_miniapp_admin_pages_and_routes():
    for page in ("adminBots", "adminUpdate", "adminCaps", "adminBackup",
                 "adminPremiumEmoji", "weeklyReport"):
        assert f"PAGES.{page}" in APP, page
    for route in ("/api/miniapp/admin/bots", "/api/miniapp/admin/update",
                  "/api/miniapp/admin/capabilities",
                  "/api/miniapp/admin/backup/restore"):
        assert route in WEB and route in APP, route
    # dedicated-bot token must never be serialized to Mini App
    assert '"token": b' not in WEB and "'token': b" not in WEB


def test_owner_only_gates():
    assert "_miniapp_require_owner" in WEB
    for fn in ("miniapp_admin_update", "miniapp_admin_update_action",
               "miniapp_admin_capabilities",
               "miniapp_admin_capability_action",
               "miniapp_admin_backup_restore"):
        block = WEB[WEB.index(f"async def {fn}"):]
        block = block[:block.index("\n\n@", 10) if "\n\n@" in block[10:] else 2000]
        assert "_miniapp_require_owner(ctx)" in block, fn
    assert "ownerGuard()" in APP
    assert "state.me.is_owner" in APP
    assert '"is_owner": bool(ctx.get("is_owner"))' in WEB


def test_bot_premium_emoji_and_weekly_admin():
    for token in ("admin_premium_emoji", "premium_emoji_edit:",
                  "admin_weekly_report", "_admin_show_premium_emoji",
                  "_admin_show_weekly_report", "p2_premium_emoji"):
        assert token in SAAS, token
    # shared storage with Mini App phase2 handler
    p2 = (ROOT / "cianet/miniapp_phase2.py").read_text()
    assert "p2_premium_emoji" in p2


def test_long_sentence_i18n():
    keys = {re.sub(r"\u200c", "", k)
            for k in re.findall(r"'((?:[^'\\]|\\.)*)'\s*:", I18N)}
    keys |= {re.sub(r"\u200c", "", k)
             for k in re.findall(r'"((?:[^"\\]|\\.)*)"\s*:', I18N)}
    texts = set()
    for lit in re.findall(r"'((?:[^'\\]|\\.)*)'", APP):
        lit = lit.replace("\\'", "'")
        for t in re.findall(r">([^<]+)<", lit):
            texts.add(html.unescape(t).strip())
        if "<" not in lit:
            texts.add(lit.strip())
    missing = [t for t in texts
               if len(t) >= 35 and re.search(r"[\u0600-\u06ff]", t)
               and re.sub(r"\u200c", "", t) not in keys
               and "aria-label" not in t]
    assert not missing, missing
    # inactive cleanup sentence is built with noun prefix in app.js
    assert "کانال‌هایی که ۲ ماه" in I18N
    assert "گروه‌هایی که ۲ ماه" in I18N


if __name__ == "__main__":
    test_miniapp_admin_pages_and_routes()
    test_owner_only_gates()
    test_bot_premium_emoji_and_weekly_admin()
    test_long_sentence_i18n()
    print("ALL ADMIN PARITY TESTS PASS")
