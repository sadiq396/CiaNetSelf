# -*- coding: utf-8 -*-
"""Stub tests: price card candles fallback + readable Persian + ᵛ¹ˑ⁵.

Regression for live screenshot: USDT card had only dashed gridlines
(no candles), cramped/reversed Persian labels, footer v1.1.

Run: python3 tests/test_price_card.py
"""
import asyncio
import io
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub (not installed in sandbox) ─────────────────────
_tl = types.ModuleType("telethon")


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Dummy
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace()
_tl.__getattr__ = lambda name: _Dummy
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.custom", "telethon.utils", "telethon.sessions"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)

from cianet import core  # noqa: E402

ROWS = [("قیمت دلار", "$1.0005"),
        ("قیمت تومان", "294,619 تومان"),
        ("قیمت افغانی", "101 افغانی"),
        ("تغییر ۲۴ ساعته", "-0.01%"),
        ("حجم معاملات", "$141.4M"),
        ("ساعت", "08:53:59")]

# ── 1) render with flat USDT-like candles: bodies must be visible ──
flat = [(1.0005, 1.0009, 1.0001, 1.0006)] * 24 + \
       [(1.0006, 1.0008, 1.0000, 1.0002)] * 24
png = core.render_price_card_bytes("USDT", ROWS, None, (255, 45, 120),
                                  candles=flat)
assert png and png[:8] == b"\x89PNG\r\n\x1a\n", "card PNG"
from PIL import Image  # noqa: E402
img = Image.open(io.BytesIO(png)).convert("RGB")
assert img.size == (1280, 720), img.size
# chart area must contain green/red candle pixels, not only gridlines
chart = img.crop((72, 410, 1108, 622))
colors = chart.getcolors(maxcolors=1000000)
green = sum(n for n, (r, g, b) in colors if g > 150 and r < 110)
red = sum(n for n, (r, g, b) in colors if r > 180 and g < 150)
assert green > 500 and red > 500, (green, red)

# no candles at all still renders (price line + label), never crashes
png2 = core.render_price_card_bytes("USDT", ROWS, None, (255, 45, 120),
                                    candles=[])
assert png2 and len(png2) > 10000

# ── 2) footer/version source: no v1.1 anywhere in card code ──
src = (ROOT / "cianet/core.py").read_text()
assert "v1.1" not in src and "₁.₁" not in src
assert core.BUILD_VERSION == "CiaNet Self ᵛ¹ˑ⁵", core.BUILD_VERSION

# ── 3) candle fallbacks with stubbed HTTP ──
async def fake_http(url, timeout=5):
    if "binance" in url and "USDCUSDT" in url:
        # USDC price in USDT ~0.9995 -> inverse USDT ~1.0005
        return [[0, "0.9995", "0.9999", "0.9991", "0.9996", "1"]] * 48
    if "kraken" in url:
        return {"result": {"USDTUSD": [[0, "1.0004", "1.0009",
                                         "1.0001", "1.0006", "1", "1", 1]] * 48,
                           "last": 0}}
    raise RuntimeError("down")


core._price_http_get = fake_http
core._CANDLE_CACHE.clear()
got = asyncio.run(core.fetch_price_candles("USDT"))
assert len(got) == 48, got
assert abs(got[0][3] - 1 / 0.9996) < 1e-9, got[0]  # inverted close

# Binance down -> Kraken fallback
async def fake_http2(url, timeout=5):
    if "binance" in url:
        raise RuntimeError("geo-blocked")
    return await fake_http(url, timeout)


core._price_http_get = fake_http2
core._CANDLE_CACHE.clear()
got = asyncio.run(core.fetch_price_candles("USDT"))
assert len(got) == 48 and abs(got[0][0] - 1.0004) < 1e-9, got[:1]

# All candle APIs down -> CoinGecko market_chart hourly aggregation
async def fake_http3(url, timeout=5):
    if "market_chart" in url:
        prices = [[h * 3600000 + m * 600000, 1.0 + h * 0.0001 + m * 0.00001]
                  for h in range(48) for m in range(6)]
        return {"prices": prices}
    raise RuntimeError("down")


core._price_http_get = fake_http3
core._CANDLE_CACHE.clear()
got = asyncio.run(core.fetch_price_candles("USDT"))
assert len(got) == 48, len(got)
o, h, l, c = got[0]
assert l <= o <= h and l <= c <= h, got[0]

# unknown symbol -> [] (no fake candles)
assert asyncio.run(core.fetch_price_candles("XXXX")) == []

print("test_price_card: PASS")


# ── 4) ᵛ¹ˑ⁵ caption table: monospace, English digits, 24h stats ──
cap = core.format_price_caption("USDT", ROWS, candles=flat)
assert "```" not in cap and "قیمت:" in cap and "294,619 تومان" in cap, cap
assert "تغییرات 24 ساعت" in cap and "**تتر** | USDT" in cap and "> **" not in cap, cap
assert "حجم معاملات" in cap and "141.4M$" in cap, cap
assert not any("۰" <= ch <= "۹" for ch in cap), cap
import re as _re
assert _re.search(r"^\d{2}:\d{2}:\d{2}$", cap, _re.M), cap
# black background corners
assert img.getpixel((2, 2))[0] < 12 and img.getpixel((1277, 717))[0] < 12
print("test_price_card v1.5 caption: PASS")
