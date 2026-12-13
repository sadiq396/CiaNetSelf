# -*- coding: utf-8 -*-
"""فال حافظ فقط با یک API (خواسته کاربر 2026-12-13 شب):
https://formessage.com/api/hafez/fal — بدون منبع جایگزین/غزل محلی.
"""
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE = {
    "title": "غزل ۹۴ حافظ",
    "ghazal_no": 94,
    "verses": ["یوسف گم‌گشته بازآید به کنعان غم مخور",
               "کلبه احزان شود روزی گلستان غم مخور"],
    "interpretation": "غم مخور؛ گم‌شده بازمی‌گردد. صبر کلید گشایش است.",
}


def test_only_one_fal_api_in_code():
    src = (ROOT / "cianet/hafez.py").read_text()
    assert src.count("https://formessage.com/api/hafez/fal") >= 1
    for banned in ("emrani", "ganjoor", "fal-hafez-json", "githack",
                   "jsdelivr", "LOCAL_FALS", "FAL_APIS", "_CACHE"):
        assert banned not in src, banned
    for rel in ("cianet/bots/helper.py", "cianet/bots/self.py",
                "web_panel.py", "web_static/miniapp/app.js"):
        text = (ROOT / rel).read_text()
        for banned in ("emrani", "ganjoor", "fal-hafez-json"):
            assert banned not in text, (rel, banned)


def test_fetch_uses_exactly_user_api_and_parses():
    from cianet.hafez import FAL_API_URL, fetch_fal
    calls = []

    def opener(url, timeout):
        calls.append((url, timeout))
        return dict(FIXTURE)

    fal = fetch_fal(opener=opener)
    assert calls == [(FAL_API_URL, 8.0)]
    assert FAL_API_URL == "https://formessage.com/api/hafez/fal"
    assert fal["ok"] and fal["ghazal_no"] == 94
    assert len(fal["verses"]) == 2 and fal["summary"]
    assert fal["source"] == "formessage"


def test_parse_nested_and_persian_fields():
    from cianet.hafez import parse_fal_payload
    fal = parse_fal_payload({"data": {
        "غزل": "مصراع اول نمونه\nمصراع دوم نمونه",
        "تعبیر": "تعبیر نمونه فال است. جمله دوم هم هست.",
        "شماره": "۱۲"}})
    assert fal and fal["ok"] and len(fal["verses"]) == 2
    assert "تعبیر نمونه" in fal["interpretation"]


def test_api_failure_clear_error_no_local_fal():
    from cianet.hafez import fal_caption, fal_text, fetch_fal

    def boom(url, timeout):
        raise OSError("down")

    fal = fetch_fal(opener=boom)
    assert fal["ok"] is False and fal["verses"] == []
    assert "در دسترس نیست" in fal["error"]
    assert "دوباره تلاش" in fal_text(fal)
    assert "دوباره تلاش" in fal_caption(fal)
    # پاسخ نامعتبر هم خطای واضح است، نه فال ساختگی
    fal2 = fetch_fal(opener=lambda url, timeout: {"foo": "bar"})
    assert fal2["ok"] is False and fal2["verses"] == []


def test_all_three_surfaces_photo_no_date_error_path():
    from cianet.hafez import fal_caption, fal_image_bytes, fetch_fal
    fal = fetch_fal(opener=lambda url, timeout: dict(FIXTURE))
    cap = fal_caption(fal)
    assert "خلاصه فال" in cap and len(cap) <= 1024
    assert not any(y in cap for y in ("1405", "2026-", "ساعت"))
    from PIL import Image
    assert Image.open(io.BytesIO(fal_image_bytes(fal))).size == (720, 277)
    helper = (ROOT / "cianet/bots/helper.py").read_text()
    selfbot = (ROOT / "cianet/bots/self.py").read_text()
    panel = (ROOT / "web_panel.py").read_text()
    app = (ROOT / "web_static/miniapp/app.js").read_text()
    # دکمه پنل اصلی + دستور + مینی‌اپ؛ هر سه مسیر خطای واضح دارند
    assert "fal_caption_html(fal)" in helper and 'fal.get("ok")' in helper
    assert "fal_caption_html(fal)" in selfbot and 'fal.get("ok")' in selfbot
    assert 'fal.get("ok")' in panel and "image_base64" in panel
    assert "j.ok && j.verses" in app and "errText" in app
    assert "فال حافظ" in helper  # دکمه در پنل اصلی
