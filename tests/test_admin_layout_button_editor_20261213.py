# -*- coding: utf-8 -*-
"""Admin panel compact layout + ALL-buttons editor (2026-12-13 night).

User: «این هم خفن بکن، نگاه وسط شون چقد فاصله داره، جا خالی داره،
کوچیک در بکن قالب شونو» + «تمام دکمه های ربات نشون بده، وقتی رو
دکمه بزنم رنگ شو عوض بتونم، متن شو، هرچی شو».

Asserts: compact admin grid (small frames, 8px gap, labels visible,
odd last item full-width, English-digit stats, top bar not truncated),
registry completeness vs literal button routes in the bots, edit
round-trip (text/colour/icon/hidden/order persists and UI.btn applies
it), and admin-only editor API.
Run: python3 tests/test_admin_layout_button_editor_20261213.py
"""
import ast
import pathlib
import re
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
APP = (ROOT / "web_static/miniapp/app.js").read_text()
CSS = (ROOT / "web_static/miniapp/styles.css").read_text()
PANEL = (ROOT / "web_panel.py").read_text()


def test_admin_layout_compact():
    tail = CSS[CSS.index("پنل ادمین جمع‌وجور خفن"):]
    assert ".admin-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px" in tail
    assert "min-height:58px" in tail  # smaller frames, not tall cards
    assert ".admin-grid .row:last-child:nth-child(odd){grid-column:1/-1}" in tail
    assert ".admin-grid .row b{display:block" in tail  # label always visible
    assert "white-space:normal;overflow:visible" in tail
    assert "#ctlRow.has-admin #appearState{display:none}" in tail
    assert "has-admin" in APP  # top bar: label no longer truncated
    assert "calc(104px + env(safe-area-inset-bottom))" in tail
    admin = APP[APP.index("PAGES.admin ="):APP.index("PAGES.adminUsers")]
    assert "enNum(j.users, 0)" in admin and "faNum(j.users" not in admin
    assert "enNum(j.open_tickets, 0)" in admin


def _literal_routes():
    routes = set()
    pos = {"btn": 1, "go": 1, "confirm": 1, "danger": 1,
           "neutral": 1, "toggle": 2, "item": 2}
    for rel in ("cianet/bots/saas.py", "cianet/bots/helper.py",
                "cianet/bots/admin.py", "cianet/bots/reporter.py"):
        tree = ast.parse((ROOT / rel).read_text())
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "UI"
                    and node.func.attr in pos):
                continue
            i = pos[node.func.attr]
            if len(node.args) <= i:
                continue
            arg = node.args[i]
            if isinstance(arg, ast.Constant) and isinstance(
                    arg.value, (str, bytes)):
                r = arg.value.decode("utf-8", "ignore") \
                    if isinstance(arg.value, bytes) else arg.value
                if r and "*" not in r:
                    routes.add(r)
            elif isinstance(arg, ast.JoinedStr):
                r = "".join(v.value if isinstance(v, ast.Constant)
                            else "*" for v in arg.values)
                routes.add(r)
    return routes


def test_registry_completeness():
    from cianet.button_registry import BUTTONS, SECTIONS, override_for
    assert len(BUTTONS) >= 300, len(BUTTONS)
    assert len({b["id"] for b in BUTTONS}) == len(BUTTONS)
    secs = {s["id"] for s in SECTIONS}
    assert all(b["section"] in secs and b["text"] for b in BUTTONS)
    for must in ("user_login_account", "hb:fa:tools", "hfal:fa",
                 "hb:fa:tabchi", "hb:fa:read", "hb:fa:mute",
                 "hb:fa:games", "hb:fa:profile", "admin_hub",
                 "list", "add", "nav:back", "nav:home", "hclose"):
        assert any(b["id"] == must for b in BUTTONS), must
    missing = []
    for route in _literal_routes():
        if route.startswith("*"):  # page-nav prefix is dynamic (hpage/htoolspage)
            continue
        probe = route.replace("*", "1")
        saved = [{"id": b["id"]} for b in BUTTONS]
        if override_for(probe, saved) is None:
            missing.append(route)
    assert not missing, f"buttons missing from editor registry: {missing[:20]}"


def test_edit_round_trip_applies_to_bot():
    from cianet import miniapp_api as ma
    from cianet.button_registry import sanitize_buttons
    try:
        import telethon  # noqa: F401
    except ImportError:  # sandbox without telethon: minimal stub
        import types
        stub = types.ModuleType("telethon")

        class _Btn:
            def __init__(self, text, data=None, url=None, style=None):
                self.text, self.data, self.url = text, data, url
                self.style = style

        class _Button:
            @staticmethod
            def inline(text, data, style=None):
                return _Btn(text, data, style=style)

            @staticmethod
            def url(text, url):
                return _Btn(text, url=url)

        stub.Button = _Button
        sys.modules["telethon"] = stub
        core = types.ModuleType("cianet.core")
        core.BUTTON_STYLE_SUPPORTED = True
        core.NAV_BACK, core.NAV_HOME, core.NAV_NOOP = (
            "nav:back", "nav:home", "nav:noop")
        core.UI_STATES_NEED_DOT = set()
        core.UI_STATE_STYLE = {}
        core.DB_PATH = ":memory:"
        sys.modules["cianet.core"] = core
    from cianet.bots.ui import UI
    saved = sanitize_buttons([
        {"id": "hb:fa:tools", "text": "ابزارهای من", "tone": "red",
         "icon": "🔥", "visible": True, "order": 0},
        {"id": "login", "text": "ورود سلف", "tone": "green"},
        {"id": "hclose", "visible": False},
        {"id": "not_a_button", "text": "x"},
        {"id": "hb:fa:games", "tone": "purple", "text": "بازی من"},
    ])
    ids = [b["id"] for b in saved]
    assert "not_a_button" not in ids
    assert "user_login_account" in ids  # legacy id normalized
    assert all(b.get("tone") in (None, "plain", "blue", "green", "red")
               for b in saved)
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "t.db")
        ma.save_bot_theme(db, {"buttons": saved})
        theme = ma.get_bot_theme(db)
        assert theme["buttons"] == saved
    UI._theme_cache = {"at": time.time(), "buttons": saved}
    try:
        btn = UI.go("🧰 ابزارها", "hb:fa:tools")
        assert btn.text == "🔥 ابزارهای من", btn.text
        btn2 = UI.go("📱 لاگین کردن سلف", "user_login_account")
        assert "ورود سلف" in btn2.text
        hidden = UI.danger("بستن پنل", "hclose")
        assert getattr(hidden, "_cianet_hidden", False)
        rows = UI.visible_rows([[btn, hidden], [hidden]])
        assert rows == [[btn]]
        items = [UI.go("🎮 بازی‌ها", "hb:fa:games"),
                 UI.go("🧰 ابزارها", "hb:fa:tools")]
        assert UI.button_data(UI.sort_buttons(items)[0]) == b"hb:fa:tools"
    finally:
        UI._theme_cache = {"at": 0.0, "buttons": []}


def test_editor_ui_and_admin_only():
    theme = APP[APP.index("PAGES.adminTheme"):APP.index("PAGES.adminAccounts")]
    for needle in ("registry", "btSearch", "data-bt=", "btText",
                   "data-bt-tone", "btIconCustom", "btVisible",
                   "btUp", "btDown", "btResetOne", "btResetAll",
                   "ویرایشگر همه دکمه‌های ربات"):
        assert needle in theme, needle
    get = PANEL[PANEL.index('@app.get("/api/miniapp/theme/bot")'):]
    get = get[:get.index("@app.post")]
    assert "_miniapp_require_admin(ctx)" in get
    assert "registry_payload" in get
    post = PANEL[PANEL.index('@app.post("/api/miniapp/theme/bot")'):]
    post = post[:post.index("@app.get", 10)]
    assert "_miniapp_require_admin(ctx)" in post
    assert "sanitize_buttons" in post


if __name__ == "__main__":
    test_admin_layout_compact()
    test_registry_completeness()
    test_edit_round_trip_applies_to_bot()
    test_editor_ui_and_admin_only()
    print("test_admin_layout_button_editor_20261213: PASS")
