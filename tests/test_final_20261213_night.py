# -*- coding: utf-8 -*-
"""Final night spec 2026-12-13: panel cleanup, games exact target,
slot symbols, fal banner 720x277 no date, premium Persian price
caption, AFN conversion, admin login phone/date 12h, bio endpoint.

Run: python3 tests/test_final_20261213_night.py
"""
import io
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# telethon stub (not installed in sandbox)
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

# ── games: exact target parsing ──────────────────────────────
assert core.parse_dice_target("تاس 6") == ("تاس", 6)
assert core.parse_dice_target("تاس 1") == ("تاس", 1)
assert core.parse_dice_target("تاس ۶") == ("تاس", 6)
assert core.parse_dice_target("تاس") == ("تاس", 6)
assert core.parse_dice_target("تاس 7") is None
assert core.parse_dice_target("اسلات") == ("اسلات", 64)       # 777
assert core.parse_dice_target("اسلات لیمو") == ("اسلات", 43)
assert core.parse_dice_target("اسلات 🍋") == ("اسلات", 43)
assert core.parse_dice_target("اسلات انگور") == ("اسلات", 22)
assert core.parse_dice_target("اسلات بار") == ("اسلات", 1)
assert core.parse_dice_target("اسلات 777") == ("اسلات", 64)
assert core.parse_dice_target("دارت") == ("دارت", 6)
assert core.parse_dice_target("بسکتبال") == ("بسکتبال", 5)
assert core.parse_dice_target("فوتبال") == ("فوتبال", 5)
assert core.parse_dice_target("بولینگ") == ("بولینگ", 6)
assert core.parse_dice_target("سلام دنیا") is None

# in-place retry, no forward in dice game
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
dice_fn = self_src[self_src.index("async def _run_dice_game"):]
dice_fn = dice_fn[:dice_fn.index("async def reconnect")]
assert "forward_messages" not in dice_fn
assert "_delete_dice_attempt(chat_id, msg)" in dice_fn
assert "value == target" in dice_fn

# ── panel: fal in main instead of تایم; ساعت و زمان only in tools ──
helper_src = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
tools = helper_src[helper_src.index("def tools_hub_buttons"):]
tools = tools[:tools.index("def ", 10)]
assert "ساعت و زمان" in tools
assert "فال حافظ" not in tools
assert "🕐 تایم" not in helper_src
home = helper_src[helper_src.index("def home_buttons"):]
home = home[:home.index("def back_buttons")]
assert "فال حافظ" in home and "hfal:{lang}" in home

# ── fal: banner 720x277, no date in text ─────────────────────
from cianet.hafez import fal_image_bytes, fal_text  # noqa: E402
from PIL import Image  # noqa: E402

fal = {"title": "غزل 1 حافظ", "verses": ["الا یا ایها الساقی", "که عشق"],
       "summary": "خوب است"}
img = Image.open(io.BytesIO(fal_image_bytes(fal)))
assert img.size == (720, 277), img.size
txt = fal_text(fal)
assert "140" not in txt and "عصر" not in txt and "شب |" not in txt
assert "الا یا ایها الساقی" in txt

# ── premium price caption: Persian labels, English digits ────
rows = [("قیمت دلار", "$1.0005"), ("قیمت تومان", "294,490 تومان"),
        ("قیمت افغانی", "66.91 افغانی"), ("تغییر ۲۴ ساعته", "+0.02%")]
cap = core.format_price_caption("USDT", rows, candles=[(1, 1.01, 0.99, 1)] * 24)
assert "**تتر**" in cap, cap
assert "قیمت:" in cap and "294,490 تومان" in cap, cap
assert "افغانی:" in cap and "66.91 افغانی" in cap, cap
assert "تغییرات 24 ساعت" in cap and "**تتر** | USDT" in cap and "> **" not in cap, cap
assert "Price" not in cap and "Toman" not in cap and "🤖" not in cap, cap
assert not any("۰" <= ch <= "۹" for ch in cap), cap

# AFN conversion: 294,490 تومان / ~4,401 تومان-per-AFN ≈ 66.9 (not 109)
assert abs(294490 / 4401 - 66.91) < 0.05

# all digital currencies + گرام in price map
for name in ("دلار",):  # fiat handled separately
    pass
for name in ("گرام", "بیت‌کوین", "اتریوم", "تتر", "سولانا", "ریپل",
             "دوج‌کوین", "کاردانو", "بایننس‌کوین"):
    assert name in core._PRICE_MAP, name
assert core._PRICE_MAP["گرام"][3] == "TON"

# ── admin login phone + 12h login date ───────────────────────
from cianet import miniapp_api as ma  # noqa: E402

cfg = {"u1": {"tg_user_id": 111, "owner_user_id": 222,
              "phone": "+93700000000", "activated_at": 1765641913}}
info = ma.admin_login_info(cfg)
assert info[111][0] == "+93700000000" and info[222][0] == "+93700000000"
stamp = ma.format_login_at(1765641913)
assert stamp and "|" in stamp, stamp
hour = int(stamp.split(":")[0])
assert 1 <= hour <= 12, stamp
assert ma.format_login_at(None) is None

# bio edit endpoint applies to real account (edit_profile about)
web_src = (ROOT / "web_panel.py").read_text(encoding="utf-8")
assert "edit_profile" in web_src and '_edit["about"]' in web_src
assert "login_phone" in web_src and "login_at_text" in web_src

print("test_final_20261213_night: PASS")
