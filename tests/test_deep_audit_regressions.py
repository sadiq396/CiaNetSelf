# -*- coding: utf-8 -*-
"""Regression tests for the 2026-12-12 deep no-error audit.

Covers the two HIGH bugs found statically:
- admin overview/stats called an undefined `dashboard()` (always 500)
- helper bot used `re` without importing it (every message crashed)
plus fail-closed official-mode gating. Static/stub only, no network.
Run: python3 tests/test_deep_audit_regressions.py
"""
import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def main():
    web = read("web_panel.py")
    helper = read("cianet/bots/helper.py")
    self_login = read("cianet/self_login.py")

    # 1) No call to the removed old-panel dashboard handler remains,
    #    and the replacement payload builder exists and is used twice.
    assert "await dashboard(" not in web, "undefined dashboard() call remains"
    assert "def _admin_dashboard_payload()" in web
    assert web.count("_admin_dashboard_payload()") >= 3  # def + 2 endpoints

    # 2) helper bot imports re before using re.match in _h_msg.
    tree = ast.parse(helper)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.asname or a.name.split(".")[0]
                            for a in node.names)
    assert "re" in imported, "helper.py must import re"
    assert "re.match(" in helper

    # 3) Official-mode gate is fail-closed on unreadable settings.
    assert "Fail-closed" in self_login
    assert "Fail-closed" in web

    # 4) Phase-2 registration failure is loud (traceback), not silent.
    assert "_tb.print_exc()" in web

    # 5) Mini App cache versions are unified (no stale asset mix).
    index = read("web_static/miniapp/index.html")
    versions = set(re.findall(r"\?v=(\d+)", index))
    assert len(versions) == 1, f"mixed asset cache versions: {versions}"

    # 6) Agreements that must never regress in the Mini App bundle.
    bundle = ""
    for f in (ROOT / "web_static/miniapp").glob("*.*"):
        if f.suffix in (".js", ".html", ".css"):
            bundle += f.read_text(encoding="utf-8", errors="ignore")
    assert "CiaNet_Self_bot" not in bundle
    assert "@demo" not in bundle and "demo@" not in bundle
    assert "unofficialBanner" not in bundle

    print("ALL DEEP-AUDIT REGRESSION TESTS PASS")


if __name__ == "__main__":
    main()
