# -*- coding: utf-8 -*-
"""No dead bot buttons (live bug 2026-12-13: «بعضی دکمه‌های ربات کار نمیده»)
+ Mini App notification delete confirm dialog.

Enumerates every generated callback route (UI.* / Button.inline /
_menu_btn / _back_row / _page_nav / helper tools spec / dynamic _act)
per bot and asserts each has a registered handler (exact compare or
startswith prefix on the callback data variable). Also asserts the
dispatchers never die silently: unknown/role-rejected routes get an
alert, helper exceptions alert, panel ownership lock blocks only
others, admin users hub uses English digits + quote format, and
notification delete (single + clear-all) goes through the glassy
تأیید/لغو confirm dialog first.

Run: python3 tests/test_dead_buttons_20261213.py
"""
import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOTFILES = {
    "main": ["cianet/bots/saas.py", "cianet/bots/admin.py",
             "cianet/bots/reporter.py"],
    "helper": ["cianet/bots/helper.py"],
}
CONST = {"NAV_BACK": "nav:back", "NAV_HOME": "nav:home",
         "NAV_NOOP": "nav:noop"}
ROUTE_POS = {"btn": 1, "go": 1, "confirm": 1, "danger": 1,
             "neutral": 1, "toggle": 2, "item": 2, "refresh": 0}
DATA_VARS = {"data", "action", "route", "cb", "_route", "_data",
             "callback_data", "key", "_act", "act", "cmd", "_cb",
             "inner", "_inner"}


def route_of(node):
    if isinstance(node, ast.Constant) and isinstance(node.value,
                                                     (str, bytes)):
        return (node.value.decode("utf-8", "replace")
                if isinstance(node.value, bytes) else node.value)
    if isinstance(node, ast.JoinedStr):
        return "".join(str(v.value) if isinstance(v, ast.Constant)
                       else "{}" for v in node.values)
    if isinstance(node, ast.Name) and node.id in CONST:
        return CONST[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = route_of(node.left), route_of(node.right)
        if left is not None and right is not None:
            return left + right
        if left is not None:
            return left + "{}"
        return None
    if (isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "encode"):
        return route_of(node.func.value)
    return None


def varname(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Subscript):
        return varname(node.value)
    if isinstance(node, ast.Call) and isinstance(node.func,
                                                  ast.Attribute):
        return varname(node.func.value)
    return None


def audit(bot, files):
    gen, exact, prefix = [], set(), set()
    for rel in files:
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                f = node.func
                if (isinstance(f, ast.Attribute)
                        and isinstance(f.value, ast.Name)
                        and f.value.id == "UI"):
                    m = f.attr
                    if m in ROUTE_POS and len(node.args) > ROUTE_POS[m]:
                        r = route_of(node.args[ROUTE_POS[m]])
                        if r:
                            gen.append(r)
                    elif m == "noop":
                        gen.append("nav:noop")
                    elif m == "nav_row":
                        gen += ["nav:back", "nav:home"]
                    elif m == "section_header":
                        gen.append("hdr:{}")
                if (isinstance(f, ast.Attribute) and f.attr == "inline"
                        and len(node.args) >= 2
                        and not (isinstance(f.value, ast.Name)
                                 and f.value.id == "UI")):
                    r = route_of(node.args[1])
                    if r:
                        gen.append(r)
                if (isinstance(f, ast.Attribute)
                        and f.attr == "_menu_btn"
                        and len(node.args) >= 2):
                    r = route_of(node.args[1])
                    if r:
                        gen.append(r)
                if isinstance(f, ast.Attribute) and f.attr == "_back_row":
                    gen.append(route_of(node.args[0]) if node.args
                               else "reporter:home")
                if (isinstance(f, ast.Attribute)
                        and f.attr == "_page_nav"
                        and len(node.args) >= 4):
                    r = route_of(node.args[3])
                    if r:
                        gen.append(r + ":{}:{}")
                if (isinstance(f, ast.Attribute)
                        and f.attr == "startswith"
                        and varname(f.value) in DATA_VARS and node.args):
                    a = node.args[0]
                    elts = (a.elts if isinstance(a, (ast.Tuple, ast.List))
                            else [a])
                    for e in elts:
                        r = route_of(e)
                        if r:
                            prefix.add(r)
            if isinstance(node, ast.Compare):
                sides = [node.left] + node.comparators
                for i, s in enumerate(sides):
                    if varname(s) in DATA_VARS:
                        for j, o in enumerate(sides):
                            if i == j:
                                continue
                            if isinstance(o, (ast.Tuple, ast.List,
                                              ast.Set)):
                                for e in o.elts:
                                    r = route_of(e)
                                    if r:
                                        exact.add(r)
                            else:
                                r = route_of(o)
                                if r:
                                    exact.add(r)
            if (bot == "helper" and isinstance(node, ast.Tuple)
                    and len(node.elts) == 3):
                r = route_of(node.elts[2])
                if r and re.match(r"^h[a-z]", r) and (
                        ":" in r or r == "hcleanup"):
                    gen.append(r)
    if bot == "main":  # dynamic _act / renew_plan expansions
        for a in ("feat", "appear", "conn", "status", "send", "sess",
                  "tfa", "getcode", "guard", "enable", "disable", "del"):
            gen.append("uacc_act:%s:{}:{}" % a)
        gen.append("renew_plan:{}")

    def handled(route):
        if route in exact:
            return True
        base = route.split("{}")[0]
        if any(route.startswith(p) or (base and base.startswith(p))
               for p in prefix):
            return True
        head = route.split(":")[0]
        return ":" in route and head in exact

    # '{}:{}:{}' is _page_nav's own f-string template, expanded at
    # call sites via the prefix argument (counted above).
    uniq = sorted({r for r in gen if not r.startswith("{}")})
    dead = [r for r in uniq if not handled(r)]
    return uniq, dead


def test_no_dead_buttons():
    for bot, files in BOTFILES.items():
        uniq, dead = audit(bot, files)
        assert len(uniq) > 100, (bot, len(uniq))
        assert not dead, (bot, dead)


def test_dispatchers_never_silent():
    saas = (ROOT / "cianet/bots/saas.py").read_text(encoding="utf-8")
    admin = (ROOT / "cianet/bots/admin.py").read_text(encoding="utf-8")
    helper = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
    # main bot: fallthrough result checked, alert on unhandled
    assert "_handled = await self.admin_panel.handle_callback" in saas
    assert "if not _handled:" in saas
    assert "این دکمه برای تو فعال نیست یا قدیمی شده است" in saas
    # screenshot hub routes handled for admin/owner
    assert 'data.startswith("users_section_")' in saas
    assert 'data == "user_search_start"' in saas
    assert 'data == "admin_users"' in saas
    # admin: antiban confirm returns True; standalone unknown alerts
    assert "await self._handle_antiban_confirm(event, data)\n            return True" in admin
    assert "if not await self.handle_callback(event):" in admin
    # helper: unknown route + hf unknown + exception all alert
    assert helper.count("این دکمه قدیمی شده است") >= 3
    assert "خطا در پردازش این دکمه" in helper
    # panel ownership lock: owner/admin/private allowed, others blocked
    assert "sender_id == owner" in helper
    assert "PANEL_NOT_YOURS" in helper
    assert "_check_panel_owner" in helper


def test_users_hub_format():
    saas = (ROOT / "cianet/bots/saas.py").read_text(encoding="utf-8")
    hub = saas[saas.index("async def _admin_show_users_hub"):
               saas.index("async def _owner_show_orphan_bots")]
    assert "fa_digits" not in hub  # English digits
    assert 'f"> {UI.GREEN} {len(direct)} اشتراک مستقیم' in hub
    assert "({len(direct)})" in hub and "({len(admins)})" in hub
    section = saas[saas.index("async def _show_users_section"):
                   saas.index("def _get_user_reseller")]
    assert "fa_digits" not in section


def test_notification_delete_confirm():
    app = (ROOT / "web_static/miniapp/app.js").read_text(encoding="utf-8")
    page = app[app.index("PAGES.notifications"):
               app.index("function paintBell")]
    # single delete: confirm first, delete only inside callback
    single = page[page.index("[data-del]"):page.index("var delAll")]
    assert "askConfirm('مطمئنی؟', 'این اعلان حذف شود؟'" in single
    assert single.index("askConfirm") < single.index(
        "/api/miniapp/notifications/delete")
    assert "'تأیید', 'لغو'" in single
    # clear-all: same confirm dialog
    clear = page[page.index("var delAll"):]
    assert "askConfirm('مطمئنی؟', 'همه اعلان‌ها حذف شوند؟'" in clear
    assert "'تأیید', 'لغو'" in clear
    # cancel keeps it: modalNo only hides + drops callback, no delete
    modal_no = app[app.index("$('modalNo')"):app.index("function api(")]
    assert "confirmCb = null" in modal_no
    assert "notifications/delete" not in modal_no
    # glassy sheet + تأیید/لغو labels wired
    css = (ROOT / "web_static/miniapp/styles.css").read_text(
        encoding="utf-8")
    assert "#modal .sheet" in css and "backdrop-filter" in css
    assert "$('modalYes').textContent = yesLabel" in app
    assert "$('modalNo').textContent = noLabel" in app


if __name__ == "__main__":
    test_no_dead_buttons()
    test_dispatchers_never_silent()
    test_users_hub_format()
    test_notification_delete_confirm()
    print("test_dead_buttons_20261213: PASS")
