# -*- coding: utf-8 -*-
"""فال حافظ فقط با یک API (خواسته کاربر 2026-12-14):
https://hafez-dxle.onrender.com/all — لیست {id,title,interpreter}
کش‌شده سمت سرور، هر بار فال تصادفی متفاوت، بدون منبع جایگزین/
غزل محلی. formessage.com حذف شده است.
"""
import io
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIXTURE = [
    {"id": 1, "title": "صبح روز افزون",
     "interpreter": "ای صاحب فال، تلاش کن. صبر کلید گشایش است."},
    {"id": 2, "title": "غرور حُسن",
     "interpreter": "ای صاحب فال، مهربان باش. دل‌ها را به دست آور."},
    {"id": 3, "title": "نسیم صبحگاهی",
     "interpreter": "ای صاحب فال، خبر خوب می‌رسد. امیدوار باش."},
]


def test_only_one_fal_api_in_code():
    src = (ROOT / "cianet/hafez.py").read_text()
    assert src.count("https://hafez-dxle.onrender.com/all") >= 1
    for banned in ("formessage", "emrani", "ganjoor",
                   "fal-hafez-json", "LOCAL_FALS", "FAL_APIS"):
        assert banned not in src, banned
    for rel in ("cianet/bots/helper.py", "cianet/bots/self.py",
                "web_panel.py"):
        text = (ROOT / rel).read_text()
        assert "formessage" not in text, rel


def test_fetch_uses_user_api_cache_and_random_no_repeat():
    from cianet.hafez import FAL_API_URL, _reset_fal_cache, fetch_fal
    _reset_fal_cache()
    calls = []

    def opener(url, timeout):
        calls.append((url, timeout))
        return [dict(x) for x in FIXTURE]

    rng = random.Random(42)
    fals = [fetch_fal(opener=opener, rng=rng) for _ in range(6)]
    assert calls == [(FAL_API_URL, 30.0)]
    assert FAL_API_URL == "https://hafez-dxle.onrender.com/all"
    assert all(f["ok"] and f["interpretation"] and f["summary"]
               and f["verses"] == [] for f in fals)
    assert all(f["source"] == "hafez-dxle" for f in fals)
    ids = [f["ghazal_no"] for f in fals]
    assert all(a != b for a, b in zip(ids, ids[1:])), ids
    _reset_fal_cache()


def test_parse_interpreter_only_and_nested():
    from cianet.hafez import parse_fal_payload
    fal = parse_fal_payload({"id": 191, "title": "حضرت سیمرغ",
                             "interpreter": "تعبیر فال است."})
    assert fal and fal["ok"] and fal["ghazal_no"] == 191
    assert fal["title"] == "حضرت سیمرغ" and fal["verses"] == []
    fal2 = parse_fal_payload({"data": {
        "غزل": "مصراع اول نمونه\nمصراع دوم نمونه",
        "تعبیر": "تعبیر نمونه فال است. جمله دوم هم هست.",
        "شماره": "۱۲"}})
    assert fal2 and fal2["ok"] and len(fal2["verses"]) == 2


def test_api_failure_clear_error_no_local_fal():
    from cianet.hafez import (_reset_fal_cache, fal_caption,
                              fal_text, fetch_fal)
    _reset_fal_cache()

    def boom(url, timeout):
        raise OSError("down")

    fal = fetch_fal(opener=boom)
    assert fal["ok"] is False and fal["verses"] == []
    assert "در دسترس نیست" in fal["error"]
    assert "دوباره تلاش" in fal_text(fal)
    assert "دوباره تلاش" in fal_caption(fal)
    _reset_fal_cache()
    fal2 = fetch_fal(opener=lambda url, timeout: {"foo": "bar"})
    assert fal2["ok"] is False and fal2["verses"] == []
    _reset_fal_cache()


def test_stale_cache_served_when_refresh_fails():
    import cianet.hafez as h
    h._reset_fal_cache()
    fal = h.fetch_fal(opener=lambda u, t: [dict(x) for x in FIXTURE],
                      rng=random.Random(1))
    assert fal["ok"]
    h._FAL_CACHE["ts"] = 0.0

    def boom(url, timeout):
        raise OSError("down")

    fal2 = h.fetch_fal(opener=boom, rng=random.Random(2))
    assert fal2["ok"] and fal2["interpretation"]
    h._reset_fal_cache()


def test_bot_text_only_miniapp_photo_no_date():
    from cianet.hafez import (_reset_fal_cache, fal_caption,
                              fal_image_bytes, fal_text_html, fetch_fal)
    _reset_fal_cache()
    fal = fetch_fal(opener=lambda u, t: [dict(x) for x in FIXTURE],
                    rng=random.Random(3))
    html = fal_text_html(fal)
    assert html.startswith("<blockquote>") and "expandable" not in html
    assert fal["title"] in html and "تعبیر فال" in html
    assert not any(y in html for y in ("1405", "2026-", "ساعت"))
    cap = fal_caption(fal)
    assert "خلاصه فال" in cap and len(cap) <= 1024
    from PIL import Image
    assert Image.open(io.BytesIO(fal_image_bytes(fal))).size == (720, 277)
    helper = (ROOT / "cianet/bots/helper.py").read_text()
    selfbot = (ROOT / "cianet/bots/self.py").read_text()
    panel = (ROOT / "web_panel.py").read_text()
    seg = helper[helper.index("async def send_hafez_fal"):]
    seg = seg[:seg.index("async def send_speed_test")]
    assert "fal_image_bytes" not in seg and "fal_text_html" in seg
    for btn in ("فال دیگر", "پنل اصلی", "بستن پنل"):
        assert btn in seg
    assert "fal_text_html" in selfbot
    assert "image_base64" in panel and "fetch_fal" in panel
    _reset_fal_cache()


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
