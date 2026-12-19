# -*- coding: utf-8 -*-
"""Backend final 2026-12-14: fal cache/random, market 1s cache +
single-flight + sparkline + AFN sanity, self-off gate on all
surfaces, plain numeric ID, weather reverse-geocode/errors.
Run: python3 tests/test_backend_final_20261214.py
"""
import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


# ── market ────────────────────────────────────────────────────────

def test_market_ttl_1s_single_flight():
    from cianet import miniapp_api as m
    assert m._MARKET_TTL_SEC == 1
    calls = []
    orig = m._fetch_market_fresh

    def slow_fresh(usd_to_toman=None):
        calls.append(1)
        time.sleep(0.3)
        payload = {"ok": True, "items": [], "cached": False}
        m._MARKET_CACHE.update({"ts": time.time(), "data": payload})
        return dict(payload)

    m._fetch_market_fresh = slow_fresh
    m._MARKET_CACHE.update({"ts": 0.0, "data": None})
    try:
        threads = [threading.Thread(target=m.fetch_market)
                   for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # ۸ poll هم‌زمان = فقط ۱ واکشی بالادست
        assert len(calls) == 1, calls
        # poll بعدی داخل ۱ ثانیه از کش می‌آید
        out = m.fetch_market()
        assert out["cached"] is True and len(calls) == 1
    finally:
        m._fetch_market_fresh = orig
        m._MARKET_CACHE.update({"ts": 0.0, "data": None})


def test_market_sparkline_shape_and_history():
    from cianet import miniapp_api as m
    assert len(m._downsample_spark(list(range(168)))) == 24
    assert m._downsample_spark([1, None, 2]) == [1.0, 2.0]
    m._PRICE_HISTORY.clear()
    items = [
        {"symbol": "BTC", "price_usd": 100.0,
         "sparkline_7d": list(range(168))},
        {"symbol": "XAU", "price_usd": 50.0, "sparkline_7d": []},
    ]
    m._attach_sparklines(items)
    assert len(items[0]["sparkline"]) == 24
    assert items[0]["sparkline"][-1] == 100.0  # قیمت فعلی آخر است
    assert items[0]["sparkline_7d"] == items[0]["sparkline"]
    # طلا اسپارک‌لاین بالادست ندارد: از tickهای انباشته ساخته می‌شود
    m._attach_sparklines([{"symbol": "XAU", "price_usd": 51.0,
                           "sparkline_7d": []}])
    third = {"symbol": "XAU", "price_usd": 52.0, "sparkline_7d": []}
    m._attach_sparklines([third])
    assert third["sparkline"] == [50.0, 51.0, 52.0]
    m._PRICE_HISTORY.clear()


def test_afn_sanity_and_converter():
    from cianet import miniapp_api as m
    assert m._sane_usd_afn(66.9) == 66.9
    assert m._sane_usd_afn(109) is None   # باگ قدیمی رد می‌شود
    assert m._sane_usd_afn(0) is None and m._sane_usd_afn("x") is None
    unit = {"USD": 1.0, "AFN": 1 / 66.9, "IRT": 1 / 294490,
            "USDT": 1.0}
    assert abs(m.convert_amount(100, "USD", "AFN", unit) - 6690) < 1
    assert abs(m.convert_amount(6690, "AFN", "USD", unit) - 100) < 0.1
    assert abs(m.convert_amount(1, "USDT", "AFN", unit) - 66.9) < 0.01
    assert m.convert_amount(1, "XXX", "AFN", unit) is None


# ── self-off gate ─────────────────────────────────────────────────

def test_self_off_gate_dot_commands():
    src = _src("cianet/bots/self.py")
    # فقط .سلف روشن و .پنل (+ مسیر تایید خاموش) وقتی خاموش است
    assert '"سلف روشن", "سلف خاموش", "سلف خاموش تایید"' in src
    assert "سلف خاموش است" in src
    # راهنما دیگر در لیست مجازِ خاموش نیست
    gate = src[src.index("# سلف خاموش: هیچ دستور/قابلیتی"):]
    gate = gate[:gate.index("# ─── شش قابلیت تازه")]
    assert '"راهنما"' not in gate and '"help"' not in gate
    # خاموش‌کردن با دستور تایید می‌خواهد
    assert "سلف خاموش شود؟" in src
    assert "_self_off_confirm_at" in src
    # خاموش‌کردن از پنل/مینی‌اپ واقعاً _power_off_full را اجرا می‌کند
    assert "do NOT pre-set self.enabled" in src


def test_self_off_gate_panel_buttons():
    src = _src("cianet/bots/helper.py")
    assert "_self_off_callback_allowed" in src
    assert '"hf:sf:tgl:enabled"' in src
    assert "سلف خاموش است" in src
    # تایید/لغو خاموش‌کردن در پنل
    assert "hf:sf:offok" in src and "hf:sf:offcancel" in src
    assert "تایید خاموش‌کردن" in src


def test_self_off_gate_miniapp_endpoints():
    src = _src("web_panel.py")
    assert "_miniapp_path_blocked_when_self_off" in src
    assert '403, "سلف خاموش است' in src
    # allowlist: وضعیت/روشن‌کردن + ادمین
    for allowed in ("/api/miniapp/me", "/api/miniapp/self-toggle",
                    "/api/miniapp/admin"):
        assert allowed in src
    # منطق تابع را جدا اجرا کن (بدون FastAPI)
    seg = src[src.index("_MINIAPP_SELF_OFF_ALLOWED = ("):]
    seg = seg[:seg.index("def _miniapp_admin_ids")]
    ns = {}
    exec(seg, ns)
    blocked = ns["_miniapp_path_blocked_when_self_off"]
    for path in ("/api/miniapp/market", "/api/miniapp/weather",
                 "/api/miniapp/hafez", "/api/miniapp/converter",
                 "/api/miniapp/clock", "/api/miniapp/p2/voice",
                 "/api/miniapp/help", "/api/miniapp/wallet"):
        assert blocked(path), path
    for path, method in (("/api/miniapp/me", "GET"),
                         ("/api/miniapp/self-toggle", "POST"),
                         ("/api/miniapp/admin/users", "GET"),
                         ("/api/miniapp/ui-lang", "POST"),
                         ("/api/miniapp/theme", "GET"),
                         ("/api/miniapp/connection-mode", "GET")):
        assert not blocked(path, method), path
    assert blocked("/api/miniapp/theme", "POST")
    assert blocked("/api/miniapp/connection-mode", "POST")


# ── plain numeric ID ──────────────────────────────────────────────

def test_plain_id_everywhere_money_keeps_separators():
    from cianet.miniapp_api import info_card_text, plain_id
    assert plain_id(6891242026) == "6891242026"
    assert plain_id("6,891,242,026") == "6891242026"
    assert plain_id("۶۸۹۱۲۴۲۰۲۶") == "6891242026"
    card = info_card_text("محمدصادق", "6,891,242,026")
    assert "`6891242026`" in card and "6,891" not in card
    from cianet.welcome import (build_panel_caption,
                                build_panel_caption_html)
    assert "6891242026" in build_panel_caption("محمدصادق",
                                               "6,891,242,026")
    assert "6,891" not in build_panel_caption_html("محمدصادق",
                                                   6891242026)
    # پول جداکننده دارد (فرمت قیمت دست نخورده)
    core = _src("cianet/core.py")
    assert 'return f"{n:,.{dec}f}"' in core
    # کارت ادمین/تیکت هم plain_id
    saas = _src("cianet/bots/saas.py")
    assert "plain_id(uid)" in saas and "plain_id(user_id)" in saas


# ── weather ───────────────────────────────────────────────────────

def test_weather_reverse_geocode_and_clear_errors():
    from cianet import miniapp_api as m
    orig = m._http_get_json

    def fake(url, timeout=None):
        if "bigdatacloud" in url:
            return {"city": "کابل", "principalSubdivision": "ولایت کابل",
                    "countryName": "افغانستان"}
        raise OSError("down")

    m._http_get_json = fake
    try:
        place = m.reverse_geocode(34.529, 69.171)
    finally:
        m._http_get_json = orig
    assert place["name_fa"] == "کابل"
    assert place["region"] == "ولایت کابل"
    assert place["country"] == "افغانستان"
    # مختصات غلط = خطای فارسی واضح، نه سکوت
    bad = m.fetch_weather_at(999, 999)
    assert bad["ok"] is False and "موقعیت معتبر نیست" in bad["error_fa"]
    # پیش‌فرض کابل اول است
    assert m._WEATHER_CITIES[0][1] == "کابل"
    # جستجوی شهر: خطای واضح در endpoint
    panel = _src("web_panel.py")
    assert "شهری با این نام پیدا نشد" in panel
    assert "error_fa" in _src("cianet/miniapp_api.py")


def test_version_label_kept():
    import json
    brand = json.loads(_src("BRAND.json"))
    assert brand["version"] == "1.6"
    assert brand["display_version"] == "ᵛ¹ˑ⁶"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
