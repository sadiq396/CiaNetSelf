# -*- coding: utf-8 -*-
"""Admin gate + shared toggle/activation state across Mini App,
bot panel and dot commands.

Regression coverage for:
1. «پنل ادمین» for ADMIN_ID whether the self is active or not,
   only for admin, backend 403 for normal users; the activation
   gate must never hide the admin panel.
2. Feature toggles write/read the SAME DB keys on all three
   surfaces (backup ``enabled`` not ``auto``, self on/off from
   bot_states ``enabled`` not the live registry, group anti-spam
   loadable in the Mini App, presence off = normal everywhere).
3. Activation in bot or Mini App activates both; an inactive user
   is prompted to activate in both.

Run: python3 tests/test_admin_shared_state.py
"""
import ast
import os
import pathlib
import re
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

WEB = (ROOT / "web_panel.py").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()
HELPER = (ROOT / "cianet/bots/helper.py").read_text()
SAAS = (ROOT / "cianet/bots/saas.py").read_text()
ADMIN_BOT = (ROOT / "cianet/bots/admin.py").read_text()
SELF_BOT = (ROOT / "cianet/bots/self.py").read_text()
CORE = (ROOT / "cianet/core.py").read_text()

ADMIN_ID = 6891242026
NORMAL_ID = 424242


def _load_fn(source, name, namespace):
    tree = ast.parse(source)
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), name, "exec"),
         namespace)
    return namespace[name]


# ── 1) Admin gate ───────────────────────────────────────────────────

def test_admin_ids_merge_env_file_even_with_owner_ids():
    with tempfile.TemporaryDirectory() as td:
        proj = pathlib.Path(td)
        (proj / ".env").write_text(f"ADMIN_ID={ADMIN_ID}\n")
        fn = _load_fn(WEB, "_miniapp_admin_ids",
                      {"Path": pathlib.Path, "_PROJECT_DIR": proj})
        fake = types.SimpleNamespace(ADMIN_ID=0, OWNER_ID=0,
                                     OWNER_IDS={111})
        old = {k: os.environ.get(k) for k in ("ADMIN_ID", "OWNER_IDS")}
        try:
            os.environ.pop("ADMIN_ID", None)
            os.environ["OWNER_IDS"] = "222"
            ids = fn(fake)
            # .env ADMIN_ID must not be hidden by a non-empty OWNER_IDS
            assert ADMIN_ID in ids and 111 in ids and 222 in ids, ids
            assert NORMAL_ID not in ids
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def test_get_role_reads_live_env_admin():
    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a):
            return types.SimpleNamespace(fetchone=lambda: None)

    ns = {"os": os, "OWNER_IDS": set(), "ROLE_OWNER": "OWNER",
          "ROLE_USER": "USER", "_conn": lambda: _Conn(),
          "_owner_id_warning_shown": True}
    fn = _load_fn(CORE, "get_role", ns)
    old = os.environ.get("ADMIN_ID")
    try:
        os.environ["ADMIN_ID"] = str(ADMIN_ID)
        # module captured OWNER_ID=0 at import; live env still wins
        assert fn(ADMIN_ID, 0) == "OWNER"
        assert fn(NORMAL_ID, 0) == "USER"
    finally:
        if old is None:
            os.environ.pop("ADMIN_ID", None)
        else:
            os.environ["ADMIN_ID"] = old


def test_admin_panel_not_hidden_by_activation_gate():
    # Frontend: admin is exempt from the activation redirect, so an
    # inactive admin lands on home (with the admin row), not login.
    assert "!state.me.self_logged_in && !state.me.is_admin" in APP
    assert "go(needsActivation() ? 'login' : 'home')" in APP
    # Home: activation prompt for every inactive user (admin too),
    # and the admin row right after it, gated only by is_admin.
    home = APP[APP.index("PAGES.home"):APP.index("PAGES.self =")]
    assert "if (!me.self_logged_in) {" in home
    assert "if (!me.self_logged_in && !me.is_admin)" not in home
    assert "adminCtlBtn" in APP and "paintAdminCtl" in APP
    # Profile: activation row when inactive + admin row for admin.
    profile = APP[APP.index("PAGES.profile"):APP.index("function adminGuard")]
    assert "(!me.self_logged_in" in profile and "data-activate" in profile
    assert "row(ICON.crown" not in profile  # no duplicate admin entry
    # Normal users: no unconditional admin row, nav guard intact.
    for m in re.finditer(r"row\(ICON\.crown[^\n]*'admin'\)", APP):
        assert "is_admin" in APP[max(0, m.start() - 200):m.start()]
    assert "if (isAdminPage(page) && !(state.me && state.me.is_admin)) page = 'home';" in APP
    # Backend: activation gate exempts admin; admin routes 403.
    assert "if not is_admin and _miniapp_path_needs_activation(" in WEB
    assert 'raise HTTPException(403, "فقط ادمین")' in WEB
    routes = re.findall(
        r'@app\.(?:get|post|put|patch|delete)\("(/api/miniapp/admin[^"]*)"\)'
        r'\s*\n(?:async )?def (\w+)', WEB)
    assert len(routes) >= 40, routes
    for path, fn_name in routes:
        block = WEB[WEB.index(f"def {fn_name}"):][:2500].split("\n@app.")[0]
        assert ("_miniapp_require_admin(ctx)" in block
                or "_miniapp_require_owner(ctx)" in block), (path, fn_name)
    # Admin-only non-/admin routes are guarded too.
    for fn_name in ("miniapp_theme_set", "miniapp_bot_theme_set"):
        block = WEB[WEB.index(f"async def {fn_name}"):][:600]
        assert "_miniapp_require_admin(ctx)" in block, fn_name
    # Phase-2 admin routes go through the same 403 guard.
    assert 'if _route.get("admin"):\n                    _miniapp_require_admin(ctx)' in WEB


# ── 2) Shared toggle state ──────────────────────────────────────────

def test_shared_toggle_keys_functional():
    from cianet import miniapp_api as api
    from cianet import miniapp_phase2 as mp2
    from cianet import phase2 as p2
    from cianet import user_features as uf

    uid = NORMAL_ID
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "saas.db")

        # Format: independent switches, one table for all surfaces.
        assert api.toggle_format_mode(db, uid, "bold") == ["bold"]
        assert api.get_format_modes(db, uid) == ["bold"]
        assert api.toggle_format_mode(db, uid, "بولد") == []

        # Translate / presence / tracker / connection.
        api.set_translate_settings(db, uid, enabled=True, out_lang="en")
        assert api.get_translate_settings(db, uid)["enabled"] is True
        assert api.set_presence_mode(db, uid, "online") == "online"
        assert api.get_presence_mode(db, uid) == "online"
        assert api.set_presence_mode(db, uid, "normal") == "normal"
        api.set_tracker_enabled(db, uid, True)
        assert api.get_tracker_enabled(db, uid) is True
        api.set_connection_mode(db, uid, "official")
        assert api.get_connection_mode(db, uid) == "official"

        # Keyword reply / offline / settings backup.
        uf.kw_set_enabled(db, uid, False)
        assert uf.kw_get_settings(db, uid)["enabled"] is False
        uf.offline_set_settings(db, uid, enabled=True)
        assert uf.offline_get_settings(db, uid)["enabled"] is True
        uf.backup_set_settings(db, uid, enabled=False)
        assert uf.backup_get_settings(db, uid)["enabled"] is False
        uf.backup_set_settings(db, uid, enabled=True)
        assert uf.backup_get_settings(db, uid)["enabled"] is True

        # AFK + secretary (phase2 tables shared with dot/panel).
        p2.set_afk(db, uid, message="busy")
        assert mp2.afk_get(db, uid, {})["afk"]["enabled"] is True
        mp2.afk_set(db, uid, {"enabled": False, "message": ""})
        assert p2.get_afk(db, uid) is None
        mp2.secretary_set(db, uid, {"enabled": True,
                                    "welcome_message": "hi",
                                    "away_message": "away",
                                    "work_start": "09:00",
                                    "work_end": "18:00"})
        assert p2.get_secretary_settings(db, uid)["enabled"] is True
        assert mp2.secretary_get(db, uid, {})["secretary"]["enabled"] is True

        # Group anti-spam: dot command writes phase2, Mini App reads
        # it; Mini App writes, dot/phase2 reads it back.
        chat = -1001234567890
        p2.set_group_settings(db, chat, anti_spam=True)
        got = mp2.group_settings_get(db, uid, {"chat_id": str(chat)})
        assert got["settings"]["anti_spam"] is True, got
        mp2.group_settings_set(db, uid, {
            "chat_id": str(chat), "anti_spam": False, "anti_link": True,
            "welcome_text": "welcome", "warn_limit": 5,
            "mute_minutes": 30})
        assert p2.get_group_settings(db, chat)["anti_spam"] is False
        got = mp2.group_settings_get(db, uid, {"chat_id": str(chat)})
        assert got["settings"]["anti_link"] is True
        assert got["settings"]["warn_limit"] == 5


def test_shared_toggle_keys_static():
    # Every surface calls the same shared helpers (no parallel keys).
    for token in ("toggle_format_mode", "get_translate_settings",
                  "set_translate_settings", "get_presence_mode",
                  "set_presence_mode", "get_tracker_enabled",
                  "set_tracker_enabled", "get_connection_mode",
                  "set_connection_mode"):
        assert token in HELPER, token
        assert token in WEB, token
    for token in ("kw_set_enabled", "offline_set_settings",
                  "backup_set_settings", "backup_get_settings"):
        assert token in HELPER and token in WEB, token
    # Dot commands use the same setters.
    for token in ("_set_tracker_enabled", "_set_presence_mode",
                  "set_connection_mode", "get_format_modes",
                  "set_format_modes"):
        assert token in SELF_BOT, token

    # Self-features: identical key set in helper panel, Mini App
    # backend and Mini App frontend.
    keys = {"auto_read_pv", "auto_read_group", "auto_read_channel",
            "silence_all", "login_code_guard"}
    for k in keys:
        assert f'"{k}"' in HELPER and f'"{k}"' in WEB and f"'{k}'" in APP, k

    # Self on/off: bot_states "enabled" everywhere; the Mini App
    # switch must not derive from the (separate-service) registry.
    assert '"self_enabled"' in WEB
    assert 'get_all_state(tag)' in WEB
    assert "me.self_enabled != null ? me.self_enabled : me.self_running" in APP
    assert 'switchRow(\'selfOn\'' in APP and "!!me.self_running)" not in APP
    assert '"hf:sf:tgl:enabled"' in HELPER
    assert 'self._persist(enabled=True)' in SELF_BOT

    # Settings-backup toggle: "enabled" key (was "auto", a no-op).
    assert "{ enabled: e.target.checked }" in APP
    assert "{ auto: e.target.checked }" not in APP
    assert "j.settings.enabled" in APP
    assert "req.auto" in WEB  # legacy alias accepted server-side

    # Group page loads saved state; backend forwards query params.
    assert "/api/miniapp/p2/group-settings?chat_id=" in APP
    assert "request.query_params" in WEB

    # Presence off = normal on every surface (not always-offline).
    assert '"online" if new_value else "normal"' in ADMIN_BOT
    assert '"normal" if _cur == _want else _want' in HELPER

    # Clock toggles share bot_states keys.
    for k in ("time_enabled", "bio_enabled", "clock_base",
              "clock_hour12", "current_font"):
        assert k in HELPER and k in WEB, k


# ── 3) Shared activation ────────────────────────────────────────────

def test_activation_shared_both_ways():
    from cianet import miniapp_api as api
    from cianet.self_login import mark_activated, self_is_activated

    owner, tg = 111000, 222000
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "saas.db")
        # Stale official mode under both ids (locked everywhere).
        api.set_connection_mode(db, owner, "official")
        api.set_connection_mode(db, tg, "official")
        cfg = {"me_1": {"owner_user_id": owner, "tg_user_id": tg}}
        assert self_is_activated(cfg, owner, db) is False
        assert self_is_activated(cfg, tg, db) is False
        # Activation on one surface (bot wizard or Mini App — both
        # call mark_activated) unlocks both ids on both surfaces.
        written = {}
        mark_activated(db, owner, "me_1",
                       set_state=lambda t, k, v: written.update({k: v}),
                       tg_user_id=tg)
        assert written == {"enabled": True}
        assert api.get_connection_mode(db, owner) == "unofficial"
        assert api.get_connection_mode(db, tg) == "unofficial"
        assert self_is_activated(cfg, owner, db) is True
        assert self_is_activated(cfg, tg, db) is True
        # Durable record alone (stale/empty config in other service).
        assert self_is_activated({}, owner, db) is True
        assert self_is_activated({}, NORMAL_ID, db) is False

    # Both login surfaces use the shared activation side effects.
    assert "mark_activated(" in ADMIN_BOT  # bot wizard
    assert "mark_activated(" in WEB        # Mini App login
    assert "self_is_activated" in HELPER   # helper panel gate
    assert "self_is_activated" in SAAS     # main bot /start gate
    assert "self_is_activated" in WEB      # Mini App gate

    # Inactive user is prompted in both bot and Mini App.
    assert '"start_send_phone"' in SAAS
    assert "ارسال شماره" in SAAS
    assert "locked_buttons" in HELPER
    assert "رفتن به ربات اصلی و لاگین" in HELPER
    assert "فعال‌سازی در ربات اصلی" in APP and "openMainBotStart" in APP
    assert "needsActivation() ? 'login' : 'home'" in APP


if __name__ == "__main__":
    test_admin_ids_merge_env_file_even_with_owner_ids()
    test_get_role_reads_live_env_admin()
    test_admin_panel_not_hidden_by_activation_gate()
    test_shared_toggle_keys_functional()
    test_shared_toggle_keys_static()
    test_activation_shared_both_ways()
    print("ALL ADMIN + SHARED-STATE TESTS PASS")
