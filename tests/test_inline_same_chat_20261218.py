"""Inline panel = exact sadiq path (user order 2026-12-18).

sadiq worked everywhere: one plain inline_query(helper, "پنل") and
results[0].click(target, hide_via=True) in the same chat. Later layers
(entity=, button counting, retries, direct helper-PV send, photo cache,
manual markup install) broke it live repeatedly. Keep them out.
"""
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
helper_src = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")

panel_fn = self_src[self_src.index("async def _send_help_panel"):]
panel_fn = panel_fn[:panel_fn.index("# ─── حذف پیام‌های خودم")]
assert 'self.client.inline_query(\n                    self.HELPER_USERNAME,' in panel_fn
assert '"راهنما" if help_only else "پنل"), timeout=20' in panel_fn
assert "await results[0].click(target, hide_via=True)" in panel_fn
for banned in ("entity=", "_inline_result_button_count(results",
               "send_panel_direct", "پیوی ربات کمکی فرستادم"):
    assert banned not in panel_fn, banned

inline_h = helper_src[helper_src.index("@self.client.on(events.InlineQuery)"):]
assert "result = await self._panel_photo_result(event, lang)" in inline_h
assert "await event.answer(\n                    [result], cache_time=0, private=True)" in inline_h
for banned in ("wait_for", "_ensure_result_buttons", "_result_button_count",
               "builder.article(\n                        title=\"CiaNet Self\""):
    assert banned not in inline_h, banned

photo_fn = helper_src[helper_src.index("async def _panel_photo_result"):]
photo_fn = photo_fn[:photo_fn.index("async def _send_panel_message")]
assert "event.builder.photo(" in photo_fn
for banned in ("_panel_photo_cache", "_ensure_result_buttons"):
    assert banned not in photo_fn, banned
print("OK inline sadiq path")
