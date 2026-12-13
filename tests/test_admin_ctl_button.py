# -*- coding: utf-8 -*-
"""«پنل ادمین» beside روشن/تاریک: admin-only, tap opens full panel,
each admin feature its own separate tidy section/button, no duplicates,
normal user sees no trace. Run: python3 tests/test_admin_ctl_button.py"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
IDX = (ROOT / "web_static/miniapp/index.html").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()
CSS = (ROOT / "web_static/miniapp/styles.css").read_text()


def test_button_beside_appearance():
    row = IDX[IDX.index('id="ctlRow"'):IDX.index('id="appearBar"')]
    assert row.index('id="appearBtn"') < row.index('id="adminCtlSlot"'), row
    # no admin button hard-coded in HTML (normal user: no trace in DOM)
    assert "adminCtlBtn" not in IDX and "پنل ادمین" not in IDX
    assert "#ctlRow{display:flex" in CSS and "#adminCtlBtn{" in CSS


def test_admin_only_and_opens_panel():
    fn = APP[APP.index("function paintAdminCtl"):APP.index("function paintHeader")]
    assert "state.me._verified && state.me.is_admin" in fn
    assert "slot.innerHTML = ''" in fn  # cleared for normal users
    assert "sub('admin')" in fn
    assert "paintAdminCtl();" in APP  # called from paintHeader (boot/me)
    # admin exempt from activation gate: button shows active or not
    assert "!state.me.self_logged_in && !state.me.is_admin" in APP
    # no duplicate admin entry rows on home/profile
    assert "row(ICON.crown" not in APP


def test_separate_tidy_sections():
    admin = APP[APP.index("PAGES.admin ="):APP.index("PAGES.adminUsers")]
    for sec in ("کاربران و پشتیبانی", "مالی و فروش", "سلف‌ها و ربات‌ها",
                "تنظیمات و ظاهر", "امنیت و سیستم"):
        assert f'admin-sec">{sec}</h2>' in admin, sec
    pages = re.findall(r"row\(ICON\.\w+, '[^']*', '[^']+', '[^']*', '(\w+)'\)", admin)
    assert len(pages) == len(set(pages)) >= 15, pages  # each feature own button
    for p in ("adminUsers", "adminTickets", "adminPricing", "adminRedeem",
              "adminAccounts", "adminBots", "adminTheme", "adminPremiumEmoji",
              "adminBackup", "adminUpdate", "adminCaps"):
        assert p in pages, p
    assert "state.me.is_owner" in admin  # owner-only sections stay gated


if __name__ == "__main__":
    test_button_beside_appearance()
    test_admin_only_and_opens_panel()
    test_separate_tidy_sections()
    print("test_admin_ctl_button: PASS")
