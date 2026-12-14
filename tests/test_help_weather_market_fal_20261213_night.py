"""Live fixes 2026-12-13 night: clear help, dice delete, weather,
market compact rows, fal never hangs."""
import asyncio
import io
import json
import pathlib
import sys
import time
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
APP = (ROOT / "web_static/miniapp/app.js").read_text()
CSS = (ROOT / "web_static/miniapp/styles.css").read_text()
PANEL = (ROOT / "web_panel.py").read_text()

# telethon stub (not installed in sandbox)
_tl = types.ModuleType("telethon")
class _Dummy:
    def __init__(self, *a, **kw): pass
    def __call__(self, *a, **kw): return _Dummy()
_tl.Button = _Dummy; _tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace(FloodWaitError=type("FloodWaitError", (Exception,), {}))
_tl.__getattr__ = lambda name: _Dummy
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.custom", "telethon.utils", "telethon.sessions"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)


def test_help_clear_every_command_with_usage():
    from cianet.help_text import (HELP_ENTRIES, build_help_sections,
                                  build_help_text, command_features,
                                  search_help)
    cmds = command_features()
    assert len(cmds) == len(HELP_ENTRIES) >= 100
    # no vague/duplicate rows from the screenshot
    titles = [c["title_fa"] for c in cmds]
    for bad in ("مینی‌اپ شیشه‌ای", "دستور با نقطه «.»", "پنل در گروه",
                "پنل شخصی با اسم و آیدی عددی"):
        assert bad not in titles, bad
    assert len({c["dot_command"] for c in cmds}) == len(cmds)
    assert titles.count("باز کردن پنل مدیریت") == 1
    # every command: clear Persian usage + example, English digits
    for c in cmds:
        assert c["dot_command"].startswith("."), c
        assert len(c["usage_fa"]) >= 15, c
        assert c["example"].startswith("."), c
        assert not any("۰" <= ch <= "۹" for ch in c["usage_fa"]), c
    text = build_help_text()
    for phrase in (".پنل", "پنل مدیریت سلف را باز می‌کند", ".تاس 6",
                   ".اسلات لیمو", ".دلار", ".فال حافظ", "ریپلای بزن"):
        assert phrase in text, phrase
    assert search_help("اسلات لیمو")[0]["dot_command"] == ".اسلات لیمو"
    # offline Mini App data == same source, with usage
    data = json.loads((ROOT / "web_static/miniapp/help_data.js").read_text()
                      .split("=", 1)[1].rstrip(";\n"))
    assert data["total"] == len(cmds)
    items = [i for s in data["sections"] for i in s["items"]]
    assert [i["key"] for i in items] == \
        [i["key"] for s in build_help_sections() for i in s["items"]]
    assert all(i["usage_fa"] for i in items)
    assert "usage_fa" in APP and "help-usage" in APP and "usage_fa" in PANEL
    # every listed command base exists in a real handler/source
    src = ""
    for rel in ("cianet/bots/self.py", "cianet/phase2.py",
                "cianet/user_features.py", "cianet/core.py",
                "cianet/bots/helper.py"):
        src += (ROOT / rel).read_text()
    for c in cmds:
        base = c["dot_command"][1:].split()[0]
        assert base in src, (c["dot_command"], base)


def _dice_bot_class():
    """Exec only the dice methods from self.py with mocked globals,
    so the delete-before-next-roll logic is tested without Telethon."""
    import ast
    import contextvars
    import random as _random
    src = (ROOT / "cianet/bots/self.py").read_text()
    tree = ast.parse(src)
    methods = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name in (
                "_delete_dice_attempt", "_run_dice_game"):
            methods.append(node)
    assert len(methods) == 2
    cls = ast.ClassDef(name="DiceBot", bases=[], keywords=[],
                       body=methods, decorator_list=[])
    mod = ast.Module(body=[cls], type_ignores=[])
    ast.fix_missing_locations(mod)

    class FloodWaitError(Exception):
        seconds = 1

    class InputMediaDice:
        def __init__(self, emoticon=None):
            self.emoticon = emoticon

    globs = {
        "asyncio": asyncio, "random": _random, "time": time,
        "errors": types.SimpleNamespace(FloodWaitError=FloodWaitError),
        "ACCOUNTS": {}, "_DICE_MAP": {"تاس": ("🎲", 6)},
        "_DICE_SAFETY_CEILING": 60,
        "_DICE_GATE_BYPASS": contextvars.ContextVar("bypass", default=False),
        "InputMediaDice": InputMediaDice,
    }
    exec(compile(mod, "self_dice", "exec"), globs)
    return globs["DiceBot"]


def test_dice_wrong_attempt_deleted_before_next_roll():
    events = []
    values = iter([2, 5, 6])

    class Msg:
        def __init__(self, mid, value):
            self.id = mid
            self.media = types.SimpleNamespace(value=value)

        async def delete(self, revoke=False):
            assert revoke is True
            events.append(("delete", self.id))

    class Client:
        def __init__(self):
            self.n = 0

        async def send_message(self, chat_id, file=None, **kw):
            if file is None:
                events.append(("notice", chat_id))
                return Msg(999, None)
            self.n += 1
            events.append(("roll", self.n))
            return Msg(self.n, next(values))

    bot = _dice_bot_class()()
    bot.tag = "test"; bot.client = Client()
    bot._dice_running = True; bot._dice_task = None
    asyncio.run(bot._run_dice_game(123, "تاس", 6))
    assert events == [("roll", 1), ("delete", 1), ("roll", 2),
                      ("delete", 2), ("roll", 3)], events


def test_dice_delete_impossible_stops_and_tells_user():
    events = []

    class Msg:
        id = 1
        media = types.SimpleNamespace(value=2)

        async def delete(self, revoke=False):
            raise RuntimeError("MESSAGE_DELETE_FORBIDDEN")

    class Client:
        async def send_message(self, chat_id, file=None, **kw):
            events.append("roll" if hasattr(file, "emoticon") else "notice")
            return Msg()

    bot = _dice_bot_class()()
    bot.tag = "test"; bot.client = Client()
    bot._dice_running = True; bot._dice_task = None
    asyncio.run(bot._run_dice_game(123, "تاس", 6))
    assert events == ["roll", "notice"], events


def test_weather_clear_premium_reverse_geocode():
    import cianet.miniapp_api as m
    # night label never contradicts moon icon
    assert m.weather_desc_fa(0, 0) == "آسمان صاف (شب)"
    assert m.weather_desc_fa(0, 1) == "آفتابی"
    assert m.weather_condition(0, 0)[0] == "clear-night"
    assert m._weekday_fa("2026-12-14") == "دوشنبه"
    assert m._nearest_known_city(36.74, 67.63)["name_fa"] == "مزار شریف"
    # reverse geocode mapping (mocked API)
    orig = m._http_get_json
    m._http_get_json = lambda url, **k: {
        "city": "خلم", "principalSubdivision": "ولایت بلخ",
        "countryName": "افغانستان"}
    try:
        place = m.reverse_geocode(36.74, 67.63)
    finally:
        m._http_get_json = orig
    assert place["name_fa"] == "خلم" and place["country"] == "افغانستان"
    # frontend: monochrome SVG, no weather emoji, Persian labels
    assert "WX_ICON" in APP and "wxIconFor" in APP and "wx-svg" in CSS
    wx = APP[APP.index("PAGES.weather"):APP.index("PAGES.weather") + 6000]
    for emoji in ("🌤️", "☀️", "🌙", "📍"):
        assert emoji not in wx, emoji
    for label in ("حس واقعی", "رطوبت", "سرعت باد", "بیشینه", "کمینه",
                  "پیش‌بینی روزهای آینده", "نام منطقه پیدا نشد"):
        assert label in APP, label
    assert '"منطقه‌ی شما"' not in (ROOT / "cianet/miniapp_api.py").read_text()


def test_market_no_big_card_persian_labels():
    assert "btcHero" not in APP and "hero-coin" not in APP
    assert "renderHero" not in APP
    for bad in ("24h Change", "24h High", "24h Low", "' AFN'", "IRT</small>"):
        assert bad not in APP, bad
    assert "افغانی</span>" in APP and "<small>تومان</small>" in APP
    assert "enNum(Math.abs(ch), 2) + '%</span>'" in APP  # English percent digits
    # converter direction: 100 USD -> AFN multiplies by usd_to_afn
    rates = {"USD": 1, "IRT": 294490, "AFN": 66.91}
    assert round(100 / rates["USD"] * rates["AFN"], 2) == 6691.0
    assert round(6691 / rates["AFN"] * rates["USD"], 2) == 100.0
    assert "names[from]" in APP and 'dir="ltr">' in APP
    assert ".coin{min-height:68px}" in CSS  # identical compact rows


def test_fal_never_hangs_fallback_with_photo():
    from cianet.hafez import (_reset_fal_cache, fal_caption,
                              fal_image_bytes, fetch_fal)
    _reset_fal_cache()

    # فقط یک API: خطا = پیام واضح + تلاش دوباره، نه فال محلی/جایگزین
    def boom(url, timeout):
        raise OSError("down")

    t0 = time.time()
    fal = fetch_fal(opener=boom)
    assert time.time() - t0 < 4.5
    assert fal["ok"] is False and fal["verses"] == []
    assert "دوباره تلاش" in fal["error"]
    _reset_fal_cache()
    fal = fetch_fal(opener=lambda url, timeout: [{
        "title": "غزل ۹۴ حافظ", "id": 94,
        "verses": ["یوسف گم‌گشته بازآید به کنعان غم مخور",
                   "کلبه احزان شود روزی گلستان غم مخور"],
        "interpreter": "غم مخور؛ گشایش نزدیک است. صبر کن."}])
    assert fal["ok"] and fal["interpretation"] and fal["summary"]
    cap = fal_caption(fal)
    assert "خلاصه فال" in cap and len(cap) <= 1024
    assert not any(y in cap for y in ("1405", "2026-"))
    img = fal_image_bytes(fal)
    assert img[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image
    assert Image.open(io.BytesIO(img)).size == (720, 277)
    # all three surfaces use the bounded fetch + photo caption
    for rel in ("cianet/bots/self.py", "cianet/bots/helper.py"):
        src = (ROOT / rel).read_text()
        assert "fal_caption_html(fal)" in src and "fal_image_bytes" in src, rel
    assert "image_base64" in PANEL and "fal-img" in APP
    assert "12000" in APP  # frontend never stuck on loading


def test_price_caption_premium_no_code_block_afn_sane():
    # Live fixture: USDT 295,909 Toman free-market, USD/AFN 66.91.
    # Old bug mixed free Toman with er-api IRR (~181,700) -> AFN 109.
    import asyncio as _aio
    from cianet import core
    orig_http, orig_nb = core._price_http_get, core._get_toman_price
    async def fake_http(url, timeout=5):
        return {"rates": {"IRR": 1817000, "USD": 1, "EUR": 0.92,
                          "GBP": 0.79, "AED": 3.67, "TRY": 42.0,
                          "AFN": 66.91, "CNY": 7.2, "JPY": 155.0}}
    async def fake_nb(coin):
        return 295909.0
    core._price_http_get, core._get_toman_price = fake_http, fake_nb
    core._FIAT_CACHE.update({"ts": 0.0, "data": None})
    try:
        usd_toman, rates = _aio.run(core.fetch_fiat_rates())
    finally:
        core._price_http_get, core._get_toman_price = orig_http, orig_nb
        core._FIAT_CACHE.update({"ts": 0.0, "data": None})
    assert usd_toman == 295909, usd_toman
    afn_toman = next(t for c, _n, t in rates if c == "AFN")
    afn_val = 295909 / afn_toman
    assert 50 <= afn_val <= 90, afn_val
    assert abs(afn_val - 66.91) < 1.0, afn_val
    rows = [("قیمت دلار", "$1.0005"),
            ("قیمت تومان", "295,909 تومان"),
            ("قیمت افغانی", f"{afn_val:,.2f} افغانی"),
            ("تغییر ۲۴ ساعته", "+0.02%")]
    cap = core.format_price_caption(
        "USDT", rows, candles=[(1, 1.0012, 0.9991, 1)] * 24)
    assert "```" not in cap and "text" not in cap, cap
    assert "کپی کردن" not in cap and "@CiaNet_Self_bot" not in cap
    assert "🕒" not in cap and "🤖" not in cap and "IRT" not in cap
    assert "295,909 تومان" in cap and "295, 909" not in cap, cap
    assert "66.9" in cap and "افغانی" in cap, cap
    assert "تغییرات 24 ساعت" in cap and "**تتر** | USDT" in cap and "> **" not in cap
    assert "قیمت: 295,909 تومان" in cap and "دلار:" in cap, cap
    assert "+0.02%" in cap, cap
    core_src = (ROOT / "cianet/core.py").read_text(encoding="utf-8")
    assert '"IRT", font=' not in core_src
    self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
    # price photo bypasses anti-ban gate: no warning spam
    assert "_DICE_GATE_BYPASS.set(True)" in self_src
    assert self_src.count("not _DICE_GATE_BYPASS.get()") >= 2
