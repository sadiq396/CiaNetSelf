"""FINAL11 (2026-12-13 evening): help commands-only, Fal image+summary,
weather mapping/fallback, notification delete + ticket tap, live market,
clock-font layout, redeem delete/bell-1h/cap-12h, button-editor preview."""
import json
import pathlib
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

APP = (ROOT / "web_static/miniapp/app.js").read_text()
CSS = (ROOT / "web_static/miniapp/styles.css").read_text()
INDEX = (ROOT / "web_static/miniapp/index.html").read_text()
PANEL = (ROOT / "web_panel.py").read_text()
I18N = (ROOT / "web_static/miniapp/i18n.js").read_text()


def test_help_commands_only():
    from cianet.help_text import (FEATURES, build_help_index_text,
                                  build_help_sections, build_help_text,
                                  command_features, search_help)
    assert len(FEATURES) == 74
    cmds = command_features()
    assert len(cmds) >= 100 and all(c["dot_command"] and c["usage_fa"] for c in cmds)
    bad = {"miniapp_parity", "miniapp_login", "numeric_keypad",
           "miniapp_quote"}
    assert not (bad & {c["key"] for c in cmds})
    for sec in build_help_sections():
        assert all(i["dot_command"] for i in sec["items"])
    text = build_help_text()
    for phrase in ("برابری کامل", "لاگین سلف در مینی‌اپ",
                   "کیبورد عددی شیشه‌ای", "نقل‌قول در مینی‌اپ"):
        assert phrase not in text
    assert f"{len(cmds)} دستور" in build_help_index_text("fa")
    assert search_help("پنل") and all(
        i["dot_command"] for i in search_help("پنل"))
    data = json.loads((ROOT / "web_static/miniapp/help_data.js").read_text()
                      .split("=", 1)[1].rstrip(";\n"))
    assert data["total"] == len(cmds)
    assert "it.usage_fa" in APP
    assert "به چه کاری می‌آید" in APP
    for key in bad:
        assert key not in I18N
    assert "len(command_features())" in PANEL


def test_fal_more_apis_image_summary():
    # قانون جدید کاربر: فقط یک API فال حافظ، بدون جایگزین/محلی
    from cianet.hafez import (FAL_API_URL, _reset_fal_cache,
                              fal_image_bytes, fal_summary,
                              fal_text, fetch_fal)
    assert FAL_API_URL == "https://hafez-dxle.onrender.com/all"
    _reset_fal_cache()
    fal = fetch_fal(opener=lambda url, timeout: [{
        "title": "صبح روز افزون", "id": 1,
        "interpreter": "تعبیر نمونه است. جمله دوم."}])
    assert fal["ok"] and fal["summary"] and fal["interpretation"]
    assert "تعبیر فال" in fal_text(fal)
    assert fal_summary({"interpretation": ""}) == ""
    img = fal_image_bytes(fal)
    assert img[:8] == b"\x89PNG\r\n\x1a\n" and len(img) > 10000
    assert "image_base64" in PANEL and "fal-img" in APP
    assert "fal.summary" in APP
    helper = (ROOT / "cianet/bots/helper.py").read_text()
    selfbot = (ROOT / "cianet/bots/self.py").read_text()
    assert "fal_text_html" in helper and "fal_text_html" in selfbot  # fal text-only in bot 2026-12-14; photo only Mini App


def test_weather_mapping_search_fallback():
    import cianet.miniapp_api as m
    # frontend reads backend fields + single-city shape
    for token in ("temp_c", "name_fa", "desc_fa", "wind_kmh",
                  "j.city", "wx-days", "LocationManager"):
        assert token in APP, token
    # known city works even if geocoding is down; Kabul default first
    with patch.object(m, "_http_get_json", side_effect=OSError("down")):
        assert m.search_cities("هرات")[0]["name_fa"] == "هرات"
        assert m.search_cities("tehran")[0]["name_fa"] == "تهران"

    def fake(url, timeout=None):
        if "open-meteo" in url:
            raise OSError("down")
        return {"current_condition": [{
            "temp_C": "5", "FeelsLikeC": "3", "humidity": "40",
            "windspeedKmph": "9",
            "weatherDesc": [{"value": "Sunny"}],
            "observation_time": "10:00"}],
            "weather": [{"date": "2026-12-13", "maxtempC": "8",
                         "mintempC": "0"}]}

    m._WEATHER_CACHE.update(ts=0.0, data=None, fail_ts=0.0, fail=None)
    m._WEATHER_AT_CACHE.clear()
    with patch.object(m, "_http_get_json", fake):
        w = m.fetch_weather()
        assert w["ok"] and w["cities"][0]["name_fa"] == "کابل"
        assert w["cities"][0]["temp_c"] == 5.0
        one = m.fetch_weather_at(34.529, 69.171, "کابل")
        assert one["ok"] and one["city"]["temp_c"] == 5.0


def test_notifications_ticket_tap_and_delete():
    assert "data-ticket" in APP and "state.ticketId" in APP
    assert "ticketDetail" in APP
    assert "wireLongPressSelect" in APP and "sel-trash" in APP
    assert "/api/miniapp/notifications/delete" in APP
    assert "miniapp_notification_dismissed" in PANEL
    assert '"key": f"ticket:{r[\'id\']}"' in PANEL
    assert '"key": f"redeem:{c[\'id\']}"' in PANEL


def test_market_live_premium():
    import cianet.miniapp_api as m
    assert m._MARKET_TTL_SEC <= 15
    for token in ("live-dot", "tick-",
                  "marketTimer", "1000", "convert()", "▲", "▼"):
        assert token in APP, token
    assert "@keyframes tickUp" in CSS and "@keyframes tickDown" in CSS
    assert ".hero-price.up" in CSS and ".hero-price.down" in CSS


def test_clock_fonts_readable():
    core = (ROOT / "cianet/core.py").read_text()
    assert "repeat(2,minmax(0,1fr))" in CSS
    assert "direction:ltr" in CSS and "white-space:nowrap" in CSS
    assert 'dir="ltr"' in APP and "انتخاب‌شده" in APP
    # segmented digits must not use tofu Unicode on Android
    assert "🯰" not in core and "０１２３４５６７８９" in core
    assert core.count('"segmented"') >= 1


def _redeem_db(tmp):
    db = str(pathlib.Path(tmp) / "t.db")
    with sqlite3.connect(db) as conn:
        conn.executescript(
            "CREATE TABLE users (user_id INTEGER PRIMARY KEY,"
            " username TEXT, first_name TEXT, reseller_id INTEGER,"
            " created_at TEXT);"
            "CREATE TABLE subscriptions (id INTEGER PRIMARY KEY"
            " AUTOINCREMENT, user_id INTEGER, plan TEXT, start_date TEXT,"
            " expire_date TEXT, status TEXT, license_id INTEGER,"
            " selfbot_tag TEXT, created_at TEXT);")
        conn.execute("INSERT INTO users (user_id) VALUES (111)")
        conn.execute("INSERT INTO users (user_id) VALUES (222)")
        conn.commit()
    return db


def test_redeem_delete_used_bell_1h_cap_12h():
    from cianet import redeem as r
    with tempfile.TemporaryDirectory() as tmp:
        db = _redeem_db(tmp)
        code = r.create_code(db, created_by=999, code="GIFT1", title="هدیه", plan="pro",
                             duration_days=30, max_uses=5,
                             per_user_limit=1, is_admin=True)
        out = r.redeem(db, "GIFT1", 111)
        assert out["ok"]
        # bell: visible right after use, gone after 1 hour for that user
        mine = [c for c in r.available_codes(db, 111)
                if c["code"] == "GIFT1"]
        assert mine and mine[0]["used_recently"]
        later = datetime.now(timezone.utc) + timedelta(minutes=61)
        assert not [c for c in r.available_codes(db, 111, now=later)
                    if c["code"] == "GIFT1"]
        # other user still sees it as redeemable
        other = [c for c in r.available_codes(db, 222)
                 if c["code"] == "GIFT1"]
        assert other and other[0]["can_redeem"]
        # admin can delete a used code; then it is unusable for everyone
        r.delete_code(db, code["id"], is_admin=True)
        assert not [c for c in r.list_codes(db) if c["code"] == "GIFT1"]
        assert r.redeem(db, "GIFT1", 222)["ok"] is False
        # cap full -> auto-delete after 12 hours
        c2 = r.create_code(db, created_by=999, code="CAP1", title="سقف", plan="pro",
                           duration_days=7, max_uses=1, per_user_limit=1,
                           is_admin=True)
        r.redeem(db, "CAP1", 111)
        assert [c for c in r.list_codes(db) if c["code"] == "CAP1"]
        future = datetime.now(timezone.utc) + timedelta(hours=13)
        assert r.purge_capped_codes(db, now=future) >= 1
        assert not [c for c in r.list_codes(db) if c["code"] == "CAP1"]
        assert c2["id"]


def test_button_editor_preview_and_toggle():
    for token in ("btList", "paintList", "tone-", "hidden-btn",
                  "ویرایشگر همه دکمه‌های ربات", "نمایش داده می‌شود",
                  "پنهان است", "switch big", "btSearch", "registry"):
        assert token in APP, token
    for cls in (".bot-btn.tone-blue", ".bot-btn.tone-green",
                ".bot-btn.tone-red", ".bot-btn.tone-plain",
                ".switch.big input:checked"):
        assert cls in CSS, cls
    assert "?v=89" in INDEX


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("ALL FINAL11 TESTS PASS")
