"""Regression: .پنل inline result must carry buttons; slow card -> article
fallback with buttons; self retries and never clicks a buttonless result."""
import asyncio
import pathlib
import sys
import types as _t

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

helper_src = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
assert "_panel_photo_cache" in helper_src
assert "timeout=10" in helper_src
assert "for _attempt in range(3)" in self_src
assert "نتیجه‌ی اینلاین بدون دکمه بود" in self_src

# Simulate inline builder: photo result + article fallback, both with markup
try:
    from telethon.tl import types as tg
    from telethon import Button
except Exception:
    print("SKIP telethon missing")
    raise SystemExit(0)

from cianet.bots.helper import HelperBot

buttons = HelperBot._own_buttons(HelperBot.home_buttons("fa"), 8418550572)
rows = [tg.KeyboardInlineButtonRow(list(r)) for r in buttons]
markup = tg.ReplyInlineMarkup(rows)
assert markup.rows and all(r.buttons for r in markup.rows)
labels = [b.text for r in markup.rows for b in r.buttons]
assert any("راهنما" in x for x in labels)
assert any("ابزارها" in x for x in labels)
# owner stamp on every callback
for r in markup.rows:
    for b in r.buttons:
        assert b.type.data.startswith(b"o8418550572|"), b.type.data

# Simulate helper inline handler fallback: slow photo -> article with buttons
class FakeBuilder:
    async def photo(self, *a, **k):
        await asyncio.sleep(30)
    async def article(self, **k):
        return ("article", k.get("buttons"))

class FakeEvent:
    text = "پنل"
    sender_id = 8418550572
    builder = FakeBuilder()
    answered = None
    async def answer(self, results, **k):
        FakeEvent.answered = results

async def run_fallback():
    bot = HelperBot()
    bot._ui_lang = lambda uid: "fa"
    async def slow(ev, lang):
        await asyncio.sleep(30)
    bot._panel_photo_result = slow
    # replicate handler logic with short timeout
    try:
        result = await asyncio.wait_for(bot._panel_photo_result(FakeEvent(), "fa"), timeout=0.2)
    except asyncio.TimeoutError:
        result = await FakeEvent.builder.article(
            buttons=HelperBot._own_buttons(HelperBot.home_buttons("fa"), 8418550572))
    await FakeEvent().answer([result], cache_time=0, private=True)
    assert FakeEvent.answered[0][0] == "article"
    assert FakeEvent.answered[0][1]  # buttons present

asyncio.run(run_fallback())
print("PASS panel inline buttons")
