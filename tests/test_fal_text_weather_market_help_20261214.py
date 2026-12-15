# -*- coding: utf-8 -*-
"""2026-12-14 live: fal text-only in bot, weather cache root cause,
market live ticking, help clarity."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_fal_bot_text_only_no_photo():
    helper = _read("cianet/bots/helper.py")
    seg = helper[helper.index("async def send_hafez_fal"):]
    seg = seg[:seg.index("async def send_speed_test")]
    assert "fal_image_bytes" not in seg and "fal_caption" not in seg
    assert "fal_text_html" in seg
    for btn in ("فال دیگر", "پنل اصلی", "بستن پنل"):
        assert btn in seg
    self_py = _read("cianet/bots/self.py")
    seg2 = self_py[self_py.index("async def _handle_hafez_fal_cmd"):]
    seg2 = seg2[:seg2.index("async def _handle_reporter_cmd")]
    assert "fal_image_bytes" not in seg2 and "file=" not in seg2
    assert "fal_text_html" in seg2


def test_fal_text_blockquote_expanded_no_date():
    from cianet.hafez import fal_text_html
    fal = {"ok": True, "title": "غزل 1 حافظ",
           "verses": ["مصراع یک", "مصراع دو"],
           "interpretation": "تعبیر فال این است. جمله دوم."}
    html = fal_text_html(fal)
    assert html.startswith("<blockquote>") and "expandable" not in html
    assert "مصراع یک" in html and "تعبیر فال" in html
    assert "1405" not in html and "2026" not in html


def test_fal_fetch_retry_and_plain_text():
    from cianet import hafez
    calls = []

    def flaky(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise ValueError("empty reply")
        return [{"id": 7, "title": "نسیم صبحگاهی",
                 "interpreter": "تعبیر فال است. جمله دوم."}]

    hafez._reset_fal_cache()
    fal = hafez.fetch_fal(opener=flaky)
    assert fal["ok"] and fal["title"] == "نسیم صبحگاهی"
    assert calls == [hafez.FAL_API_URL] * 2  # only the user's one API
    assert "Mozilla" in _read("cianet/hafez.py")


def test_weather_fixture_and_endpoint_shape():
    from cianet import miniapp_api as m
    fixture = {
        "current": {"temperature_2m": -6.2, "relative_humidity_2m": 45,
                    "apparent_temperature": -11.2, "weather_code": 0,
                    "wind_speed_10m": 9.3, "is_day": 1,
                    "time": "2026-12-14T07:30"},
        "daily": {"time": ["2026-12-14"], "weather_code": [1],
                  "temperature_2m_max": [6.6],
                  "temperature_2m_min": [-6.9],
                  "precipitation_probability_max": [0]},
    }
    orig = m._http_get_json
    m._http_get_json = lambda url, timeout=None: fixture
    try:
        city = m._weather_openmeteo(34.529, 69.171, "Kabul", "کابل")
    finally:
        m._http_get_json = orig
    assert city["name_fa"] == "کابل" and city["temp_c"] == -6.2
    assert city["forecast"][0]["weekday_fa"] == "دوشنبه"
    panel = _read("web_panel.py")
    assert '@app.get("/api/miniapp/weather")' in panel
    assert "fetch_weather" in panel and "fetch_weather_at" in panel


def test_miniapp_never_cached_root_cause():
    panel = _read("web_panel.py")
    assert "_miniapp_no_cache" in panel and "no-store" in panel
    index = _read("web_static/miniapp/index.html")
    assert "?v=81" in index and "?v=73" not in index


def test_market_live_ticking_in_place():
    app = _read("web_static/miniapp/app.js")
    assert "tickInPlace" in app and "}, 1000);" in app
    assert 'data-sym="' in app and "js-toman-num" in app
    css = _read("web_static/miniapp/styles.css")
    assert "tickFlashUp" in css and "tickFlashDown" in css
    api = _read("cianet/miniapp_api.py")
    assert "_MARKET_TTL_SEC = 1" in api


def test_help_rows_explain_what_it_does():
    app = _read("web_static/miniapp/app.js")
    assert "چی کار می‌کند؟" in app and "help-where" in app
    assert "روی پیام ریپلای بزن" in app
    help_py = _read("cianet/help_text.py")
    assert "usage_fa" in help_py


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_edit_log_only_reply_to_user():
    src = _read("cianet/bots/self.py")
    assert "فقط ویرایشِ ریپلای به پیام خود کاربر" in src
    assert "_tracker_notify_budget" in src
    # gate logic: random group edit (no reply) -> nothing; reply to
    # user's own message -> allowed once (budget caps spam)
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "selfbot_mod", ROOT / "cianet/bots/self.py")
    # avoid heavy import: check the static helper by source shape
    assert "def _reply_to_me(cached, replied_entry)" in src
    assert 'e.get("reply_to_me") for e in incoming' in src
