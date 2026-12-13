# -*- coding: utf-8 -*-
"""Mini App admin gate: ADMIN_ID sees «پنل ادمین» + full panel;
normal users see no admin option/trace and backend blocks them.

Run: python3 tests/test_miniapp_admin_gate.py
"""
import ast
import os
import pathlib
import re
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = (ROOT / "web_panel.py").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()


def _load_admin_ids_fn():
    tree = ast.parse(WEB)
    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef)
              and n.name == "_miniapp_admin_ids")
    ns = {"Path": pathlib.Path, "_PROJECT_DIR": ROOT / "no-such-dir"}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "web_panel.py",
                 "exec"), ns)
    return ns["_miniapp_admin_ids"]


def test_admin_ids_live_env():
    fn = _load_admin_ids_fn()
    fake = types.SimpleNamespace(ADMIN_ID=0, OWNER_ID=0, OWNER_IDS=set())
    old = {k: os.environ.get(k) for k in ("ADMIN_ID", "OWNER_IDS")}
    try:
        os.environ["ADMIN_ID"] = "111222333"
        os.environ.pop("OWNER_IDS", None)
        # env wins even when module captured 0 at import (panel service
        # started without EnvironmentFile) — the live bug.
        assert fn(fake) == {111222333}
        os.environ["OWNER_IDS"] = "444, 555"
        assert fn(fake) == {111222333, 444, 555}
        os.environ.pop("ADMIN_ID"); os.environ.pop("OWNER_IDS")
        fake2 = types.SimpleNamespace(ADMIN_ID=777, OWNER_ID=777,
                                      OWNER_IDS={777, 888})
        assert fn(fake2) == {777, 888}
        # normal user id is never in the admin set
        assert 999000111 not in fn(fake2)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_auth_payload_and_enforcement():
    assert "admin_ids = _miniapp_admin_ids(m)" in WEB
    assert "is_owner = str(role).lower() == \"owner\" or uid in admin_ids" in WEB
    assert '"is_admin": bool(ctx.get("is_admin"))' in WEB
    assert '"is_owner": bool(ctx.get("is_owner"))' in WEB
    # every /api/miniapp/admin/* route is backend-guarded
    routes = re.findall(
        r'@app\.(?:get|post|put|patch|delete)\("(/api/miniapp/admin[^"]*)"\)'
        r'\s*\n(?:async )?def (\w+)', WEB)
    assert len(routes) >= 40, routes
    for path, fn_name in routes:
        block = WEB[WEB.index(f"def {fn_name}"):]
        block = block[:2500].split("\n@app.")[0]
        assert ("_miniapp_require_admin(ctx)" in block
                or "_miniapp_require_owner(ctx)" in block), (path, fn_name)


def test_ui_admin_only():
    # clear «پنل ادمین» option, rendered ONLY when server says is_admin
    assert "'پنل ادمین'" in APP
    # single «پنل ادمین» button beside روشن/تاریک, built only for admin
    assert "adminCtlSlot" in (ROOT / "web_static/miniapp/index.html").read_text()
    assert "state.me._verified && state.me.is_admin" in APP
    assert "sub('admin')" in APP
    # no unconditional admin row anywhere
    for m in re.finditer(r"row\(ICON\.crown[^\n]*'admin'\)", APP):
        before = APP[max(0, m.start() - 200):m.start()]
        assert "is_admin" in before, APP[m.start():m.start() + 120]
    # navigation + page guards: normal user cannot reach admin pages
    assert "if (isAdminPage(page) && !(state.me && state.me.is_admin)) page = 'home';" in APP
    assert "function adminGuard()" in APP
    assert "PAGES.admin = function" in APP
    # full panel sections present for admin
    for page in ("adminUsers", "adminTickets", "adminPricing",
                 "adminBroadcast", "adminTheme", "adminAccounts",
                 "adminLicenses", "adminBots", "adminRedeem",
                 "adminPremiumEmoji"):
        assert f"PAGES.{page}" in APP, page
    # owner-only rows additionally gated
    assert "(state.me.is_owner ?" in APP  # owner-only section block


if __name__ == "__main__":
    test_admin_ids_live_env()
    test_auth_payload_and_enforcement()
    test_ui_admin_only()
    print("ALL MINIAPP ADMIN GATE TESTS PASS")
