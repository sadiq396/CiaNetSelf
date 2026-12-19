"""Mini App = sadiq (1.3) + inline panel buttons must show (2026-12-18).

User: «مینی اپ شو هم مینی اپ 1.3 بیار همون نسخه sadiq» and live
screenshot 237359: panel photo+caption in same chat, no buttons.
"""
import pathlib, re

ROOT = pathlib.Path(__file__).resolve().parents[1]
mini = ROOT / "web_static" / "miniapp"

# Mini App restored from sadiq: cache bumped, label ᵛ¹ˑ⁶,
# no ᵛ¹ˑ³ label, sadiq sizes (not the v1.4-grown files).
index = (mini / "index.html").read_text(encoding="utf-8")
assert index.count("?v=101") == 5, index.count("?v=101")
for name in ("index.html", "app.js", "styles.css", "i18n.js"):
    text = (mini / name).read_text(encoding="utf-8")
    assert "ᵛ¹ˑ³" not in text, name
assert (mini / "app.js").stat().st_size < 410_000  # sadiq + music page (ᵛ¹ˑ⁶)
assert (mini / "styles.css").stat().st_size < 135_000

helper = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")

# Photo result: buttons verified/attached on send_message markup.
assert "result.send_message.reply_markup = built" in helper
assert "inline panel result has no buttons" in helper
# Inline handler fallback: article panel WITH buttons, never silent.
assert 'title="پنل مدیریت CiaNet Self"' in helper
assert "inline fallback" in helper
# Self: markup checked on result.message, retry, no buttonless card.
assert 'getattr(results[0], "message", None)' in self_src
assert "نتیجه‌ی اینلاین دکمه نداشت" in self_src
assert "کارت بدون دکمه به‌اسم پنل فرستاده نمی‌شود" in self_src

# Real Telethon (when installed): builder.photo carries buttons.
try:
    import asyncio
    from telethon import Button
    from telethon.tl import types
    from telethon.tl.custom.inlinebuilder import InlineBuilder
except Exception:
    print("OK (telethon not installed, source checks only)")
else:
    class FakeClient:
        def build_reply_markup(self, buttons):
            from telethon.client.buttons import ButtonMethods
            return ButtonMethods.build_reply_markup(buttons)

        async def _parse_message_text(self, text, parse_mode):
            return text, []

    async def main():
        builder = InlineBuilder(FakeClient())
        photo = types.InputPhoto(id=1, access_hash=2, file_reference=b"x")
        rows = [[Button.inline("راهنما", b"hhelp:fa"),
                 Button.inline("ابزارها", b"hb:fa:tools")],
                [Button.inline("بستن پنل", b"hclose")]]
        result = await builder.photo(
            photo, text="پنل", parse_mode="html", buttons=rows)
        markup = result.send_message.reply_markup
        assert markup is not None and markup.rows
        count = sum(len(r.buttons) for r in markup.rows)
        assert count == 3, count
        assert bytes(result)  # serializes

    asyncio.run(main())
    print("OK miniapp sadiq + inline photo buttons")
