"""Inactive list vertical-text regression (user screenshot 2026-12-15 23:40)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / "web_static/miniapp/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "web_static/miniapp/styles.css").read_text(encoding="utf-8")
INDEX = (ROOT / "web_static/miniapp/index.html").read_text(encoding="utf-8")


assert 'class="ic-row"' in APP
assert 'class="ic-main"' in APP and 'class="ic-meta"' in APP
assert "آخرین فعالیت:" in APP
# old broken markup gone
assert '<label class="kv" style="cursor:pointer">' not in APP
# select-all / leave buttons in sticky actions above bottom nav
assert 'class="ic-actions"' in APP and 'id="icAll"' in APP and 'id="icRun"' in APP


assert ".kv>span:first-child{flex:1 1 45%;min-width:0" in CSS
assert ".ic-main{flex:1;min-width:0" in CSS
assert ".ic-actions{position:sticky;bottom:96px" in CSS


assert "حساب حذف‌شده" in APP and 'class="ic-id"' in APP


assert "?v=91" in INDEX and "?v=87" not in INDEX
print("test_inactive_list_layout_20261215 PASS")
