# -*- coding: utf-8 -*-
"""Parity/gate audit 2026-12-12: Mini App must contain every bot-panel
+ admin-panel feature, self-off locks normal users (admin panel stays
for admin only), and toggles share one state across surfaces.

Run: python3 tests/test_parity_gate_audit_20261212.py
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP = (ROOT / "web_static/miniapp/app.js").read_text()
WEB = (ROOT / "web_panel.py").read_text()
SELF_BOT = (ROOT / "cianet/bots/self.py").read_text()
P2 = (ROOT / "cianet/miniapp_phase2.py").read_text()


def test_self_off_locks_panel_features():
    # Frontend: panel-locked pages redirect inactive normal users.
    for page in ("lottery", "wheelXp", "reseller", "weeklyReport",
                 "games", "userBroadcast", "selfStatus", "tabchi"):
        assert re.search(rf"\b{page}: 1\b", APP), page
    assert "!state.me.self_logged_in && !state.me.is_admin" in APP
    # Backend: same set 403s for inactive normal users; admin exempt
    # (admin panel + self control stay reachable for admin only).
    for prefix in ("/api/miniapp/tabchi", "/api/miniapp/p2/giveaway",
                   "/api/miniapp/p2/wheel", "/api/miniapp/p2/reseller",
                   "/api/miniapp/p2/weekly-report", "/api/miniapp/p2/xp",
                   "/api/miniapp/p2/leaderboard"):
        assert f'"{prefix}"' in WEB, prefix
    assert "if not is_admin and _miniapp_path_needs_activation(" in WEB
    # License activation stays open while locked (bot menu shows it in
    # the locked state, like redeem).
    assert '"/api/miniapp/license/activate"' in WEB
    assert '"/api/miniapp/license' not in WEB.split(
        "_MINIAPP_SELF_CONTROL_PREFIXES = (")[1].split(")")[0]
    # Premium-emoji map is admin-only on read too, not just write.
    assert 'premium_emoji_get, admin=True' in P2


def test_miniapp_parity_pages_and_endpoints():
    for page in ("games", "userBroadcast", "selfStatus", "adminRoles",
                 "adminReporter"):
        assert f"PAGES.{page} =" in APP, page
    # Owner-only admin rows live inside the is_owner section block.
    owner_block = APP[APP.index("(state.me.is_owner ?"):]
    owner_block = owner_block[:owner_block.index(": '');")]
    for page in ("adminRoles", "adminReporter", "adminBackup",
                 "adminUpdate", "adminCaps"):
        assert f"'{page}'" in owner_block, page
    for path in ("/api/miniapp/license/activate", "/api/miniapp/tabchi",
                 "/api/miniapp/orders", "/api/miniapp/profile",
                 "/api/miniapp/admin/roles", "/api/miniapp/admin/reporter",
                 "/api/miniapp/admin/licenses/action",
                 "/api/miniapp/admin/accounts/"):
        assert path in APP and path.rstrip("/") in WEB, path
    # New admin endpoints enforce admin/owner like the bot panel.
    for fn, guard in (("miniapp_admin_account_action",
                       "_miniapp_require_admin(ctx)"),
                      ("miniapp_admin_roles", "_miniapp_require_owner(ctx)"),
                      ("miniapp_admin_role_action",
                       "_miniapp_require_owner(ctx)"),
                      ("miniapp_admin_reporter",
                       "_miniapp_require_owner(ctx)"),
                      ("miniapp_admin_reporter_set",
                       "_miniapp_require_owner(ctx)"),
                      ("miniapp_admin_license_action",
                       "_miniapp_require_admin(ctx)")):
        block = WEB[WEB.index(f"async def {fn}"):][:500]
        assert guard in block, fn


def test_shared_toggle_state():
    # Tabchi: Mini App writes the dot-command keys; selfbot syncs ON
    # live too (previously only OFF synced).
    assert '"tabchi_running"' in WEB and '"tabchi_interval"' in WEB
    assert 'st.get("tabchi_running") is True' in SELF_BOT
    assert "await self._start_tabchi()" in SELF_BOT
    # Admin account toggles write bot_states + mirror presence/tracker
    # into the shared per-user tables.
    block = WEB[WEB.index("async def miniapp_admin_account_action"):]
    block = block[:block.index("\n@app.")]
    for token in ("m.set_state(tag, feature, value)",
                  "api.set_presence_mode", "api.set_tracker_enabled",
                  "m.FEATURE_LABELS"):
        assert token in block, token
    # Group discount: admin settings POST writes the bot's setting key.
    assert "group_discount_percent" in APP
    assert "m.GROUP_DISCOUNT_SETTING_KEY" in WEB
    # License activation uses the bot's core transaction.
    assert "_main().activate_license(" in WEB
    # Reporter owner settings write the bot's setting rows.
    for token in ("REPORTER_ENABLED_SETTING", "REPORTER_MULTI_SETTING",
                  "REPORTER_CAP_SETTING", "REPORTER_DUP_SETTING"):
        assert token in WEB, token


if __name__ == "__main__":
    test_self_off_locks_panel_features()
    test_miniapp_parity_pages_and_endpoints()
    test_shared_toggle_state()
    print("ALL PARITY/GATE AUDIT 2026-12-12 TESTS PASS")
