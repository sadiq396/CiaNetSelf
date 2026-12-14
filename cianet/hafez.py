# -*- coding: utf-8 -*-
"""فال حافظ — API کاربر (2026-12-14).

تنها منبع فال: https://hafez-dxle.onrender.com/all
پاسخ: لیست JSON از {id, title, interpreter} (۲۰۰ فال بررسی شد).
مسیر /fal هم روی همان سرویس یک فال تصادفی تکی می‌دهد، ولی کش
/all بهتر است: فال‌های بعدی فوری‌اند و تکرارِ پشت‌سرهم ندارد.
لیست سمت سرور کش می‌شود (تازه‌سازی دوره‌ای) و هر بار یک فال
تصادفیِ متفاوت از قبلی انتخاب می‌شود. هیچ غزل محلی/منبع دیگری
نیست؛ اگر API جواب نداد و کشی هم نبود، خطای واضح فارسی با
امکان تلاش دوباره برمی‌گردد (Render ممکن است خواب باشد و
اولین درخواست تا ~۳۰ ثانیه طول بکشد).

خروجی موفق: {ok: True, title, ghazal_no, verses: [],
interpretation, summary, source: "hafez-dxle"}
خروجی خطا:  {ok: False, verses: [], error: <متن فارسی>, ...}
"""
from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import urllib.request

BOT_USERNAME = "@CiaNet_Self_bot"
PROVIDER_FA = "ارائه‌دهنده محمدصادق افغان"
PROVIDER_STYLED = "︎ ︎ ︎︎ ׄ𓏴︎ ︎︎ׄ︎︎︎𝑀𝑢ℎ𝑎𝑚𝑚𝑎𝑑𝒔𝒂𝒅𝒊𝒒 ︎ ͜︎ ︎ ͜ ⸝⸝︎𓀦𓊇"

FAL_API_URL = "https://hafez-dxle.onrender.com/all"
FAL_ERROR_FA = ("🔮 فال حافظ فعلاً در دسترس نیست؛ "
                "سرور فال در حال آماده‌شدن است، چند لحظه بعد "
                "دوباره تلاش کن.")
# کش لیست فال‌ها: تازه‌سازی هر ۶ ساعت؛ در خطای تازه‌سازی، کش
# قبلی سرو می‌شود تا فال هیچ‌وقت بی‌دلیل قطع نشود.
_FAL_CACHE_TTL_SEC = 6 * 3600
_FAL_CACHE = {"ts": 0.0, "items": [], "last_id": None}
_FAL_LOCK = threading.Lock()


def _reset_fal_cache():
    """فقط برای تست‌ها: کش فال را خالی می‌کند."""
    with _FAL_LOCK:
        _FAL_CACHE.update({"ts": 0.0, "items": [], "last_id": None})


def _clean_text(value, limit=4000):
    text = re.sub(r"<[^>]+>", "\n", str(value or ""))
    text = text.replace("\r", "\n")
    lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)[:limit].strip()


def _verses_from(value, limit=8):
    """متن غزل (رشته/لیست/لیست دیکشنری) → لیست مصراع‌های تمیز."""
    out = []
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, dict):
                for key in ("text", "verse", "mesra", "mesra1", "mesra2",
                        "first", "second", "m1", "m2", "content",
                        "title"):
                    if item.get(key):
                        out.extend(_verses_from(item[key], limit))
                        break
            else:
                out.extend(_verses_from(item, limit))
    else:
        text = _clean_text(value)
        # جداکننده‌های رایج مصراع: خط جدید، « / »، « * »
        parts = re.split(r"\n| / | \* ", text)
        out = [p.strip(" -*•") for p in parts if p.strip(" -*•")]
    # مصراع خیلی بلند (متن کامل بدون جداکننده) را نگه ندار
    out = [v for v in out if 2 <= len(v) <= 120]
    return out[:limit]


def _first(d, keys):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, "", []):
            return d[k]
    return None


def parse_fal_payload(data, source="api", rng=None):
    """پاسخ هر API فال → dict یکدست یا None (اگر فال معتبری نبود).

    شکل‌های پشتیبانی‌شده: dict تکی، dict تو در تو (data/result/fal)،
    لیست فال‌ها (تصادفی یکی)، فیلدهای فارسی/انگلیسی رایج غزل و تعبیر.
    """
    rng = rng or random
    if isinstance(data, list):
        items = [x for x in data if isinstance(x, (dict, str))]
        if not items:
            return None
        return parse_fal_payload(rng.choice(items), source, rng)
    if isinstance(data, str):
        verses = _verses_from(data)
        if len(verses) >= 2:
            return {"ok": True, "title": "فال حافظ", "ghazal_no": None,
                    "verses": verses, "interpretation": "",
                    "source": source}
        return None
    if not isinstance(data, dict):
        return None
    # تو در تو: {"data": {...}} / {"result": {...}} / {"fal": {...}}
    for key in ("data", "result", "fal", "poem", "ghazal", "item"):
        inner = data.get(key)
        if isinstance(inner, (dict, list)):
            parsed = parse_fal_payload(inner, source, rng)
            if parsed:
                # تعبیر/شماره ممکن است بیرونِ لایه داخلی باشد
                if not parsed["interpretation"]:
                    parsed["interpretation"] = _clean_text(_first(data, (
                        "interpretation", "interpreter", "tafsir",
                        "meaning", "description", "explanation",
                        "commentary", "تعبیر", "تفسیر")), 1500)
                if parsed["ghazal_no"] is None:
                    parsed["ghazal_no"] = _ghazal_no(data)
                return parsed
    verses = []
    for key in ("verses", "verse", "poem", "poem_text", "ghazal",
                "ghazal_text", "poetry", "fal_text", "text", "content",
                "beit", "beyt", "abyat", "شعر", "غزل", "متن"):
        if data.get(key):
            verses = _verses_from(data[key])
            if len(verses) >= 2:
                break
    title = _clean_text(_first(data, ("title", "name", "عنوان")), 120)
    interpretation = _clean_text(_first(data, (
        "interpretation", "interpreter", "tafsir", "meaning",
        "description", "desc", "explanation", "commentary",
        "interpret", "تعبیر", "تفسیر", "معنی")), 4000)
    if not verses and title and not interpretation:
        # مدل github-json: title خودش مصراع اول/عنوان غزل است.
        # ولی در API کاربر ({id,title,interpreter}) عنوان فقط
        # عنوان است و نباید به‌عنوان مصراع تکرار شود.
        verses = _verses_from(title)
    if not interpretation and (len(verses) < 1
                               or (len(verses) < 2 and not title)):
        return None
    if interpretation and not verses and not title:
        return None
    no = _ghazal_no(data)
    if not title or len(title) > 60:
        title = f"غزل {no} حافظ" if no else "فال حافظ"
    return {"ok": True, "title": title, "ghazal_no": no,
            "verses": verses, "interpretation": interpretation,
            "source": source}


def _ghazal_no(d):
    raw = _first(d, ("ghazal_no", "ghazalNo", "number", "no", "id",
                     "شماره", "شماره غزل"))
    try:
        no = int(re.sub(r"\D", "", str(raw))) if raw is not None else None
    except Exception:
        no = None
    return no if no and 0 < no < 10000 else None


def _http_get_json(url, timeout=8):
    # هدرهای مرورگری: بعضی هاست‌ها به UA ربات پاسخ خالی می‌دهند
    # (empty reply زنده دیده شد)؛ پاسخ JSON یا متن ساده هر دو خوانده
    # می‌شود تا شکل پاسخ API هرچه باشد فال گم نشود.
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Linux; Android 13) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/124.0 Mobile Safari/537.36"),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.5",
        "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        raise ValueError("empty fal response")
    try:
        return json.loads(text)
    except ValueError:
        return text  # متن ساده؛ parse_fal_payload خودش مصراع می‌سازد


def fal_summary(fal) -> str:
    """خلاصه کوتاه تعبیر (۱-۲ جمله اول، حداکثر ~۲۲۰ نویسه)."""
    text = _clean_text((fal or {}).get("interpretation")
                       or (fal or {}).get("summary"), 1500)
    if not text:
        return ""
    parts = re.split(r"(?<=[.!؟])\s+", text.replace("\n", " "))
    out = " ".join(parts[:2]).strip()
    if len(out) > 220:
        out = out[:217].rsplit(" ", 1)[0] + "…"
    return out


def _with_summary(fal):
    fal = dict(fal)
    fal["summary"] = fal_summary(fal)
    return fal


def _fal_items_from_payload(data):
    """پاسخ /all (لیست {id,title,interpreter}) → لیست فال تمیز."""
    if isinstance(data, dict):
        for key in ("data", "result", "fals", "items", "all"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    items = []
    if isinstance(data, list):
        for raw in data:
            fal = parse_fal_payload(raw, "hafez-dxle")
            if fal:
                items.append(fal)
    return items


def _pick_fal(items, rng=None):
    """یک فال تصادفی، متفاوت از فال قبلی (اگر بیش از یکی هست)."""
    rng = rng or random
    pool = items
    last = _FAL_CACHE.get("last_id")
    if len(items) > 1 and last is not None:
        pool = [f for f in items if f.get("ghazal_no") != last] or items
    fal = dict(rng.choice(pool))
    _FAL_CACHE["last_id"] = fal.get("ghazal_no")
    return _with_summary(fal)


def fetch_fal(timeout=30.0, opener=None, rng=None):
    """فال حافظ از API کاربر: https://hafez-dxle.onrender.com/all

    لیست فال‌ها سمت سرور کش می‌شود (تازه‌سازی هر ۶ ساعت،
    single-flight با قفل) و هر بار یک فال تصادفیِ متفاوت از
    قبلی برمی‌گردد؛ فال‌های کش‌شده فوری‌اند. اولین واکشی روی
    Render خواب ممکن است طول بکشد، پس تایم‌اوت پیش‌فرض ۳۰
    ثانیه است. اگر تازه‌سازی خطا داد ولی کش قبلی هست، همان
    کش سرو می‌شود؛ بدون کش، خطای واضح فارسی + تلاش دوباره.
    """
    get = opener or _http_get_json
    now = time.time()
    with _FAL_LOCK:
        items = _FAL_CACHE["items"]
        if items and now - _FAL_CACHE["ts"] < _FAL_CACHE_TTL_SEC:
            return _pick_fal(items, rng)
        fresh = None
        # یک تلاش دوباره روی پاسخ خالی/تایم‌اوت کوتاه (بیدارشدن
        # Render)؛ سقف هر تلاش همان timeout درخواستی است.
        for _attempt in range(2):
            try:
                fresh = _fal_items_from_payload(
                    get(FAL_API_URL, max(2.0, float(timeout))))
            except Exception:
                fresh = None
            if fresh:
                break
        if fresh:
            _FAL_CACHE.update({"ts": time.time(), "items": fresh})
            return _pick_fal(fresh, rng)
        if items:  # کش کهنه بهتر از خطاست
            return _pick_fal(items, rng)
    return {"ok": False, "title": "فال حافظ", "ghazal_no": None,
            "verses": [], "interpretation": "", "summary": "",
            "source": "hafez-dxle", "error": FAL_ERROR_FA}


def fal_text(fal) -> str:
    """متن فال برای پیام متنی تلگرام (بدون عکس، بدون تاریخ):
    عنوان + تعبیر کامل. API کاربر غزل ندارد، پس مصراعی ساخته
    نمی‌شود؛ اگر روزی verses آمد همان‌جا نشان داده می‌شود."""
    if not fal.get("ok", True) or not (
            fal.get("interpretation") or fal.get("verses")):
        return fal.get("error") or FAL_ERROR_FA
    lines = [f"🔮 **فال حافظ** — {fal.get('title') or 'فال حافظ'}", ""]
    verses = [str(v).strip() for v in (fal.get("verses") or [])
              if str(v).strip()]
    for i, verse in enumerate(verses):
        lines.append(verse)
        if i % 2 == 1 and i != len(verses) - 1:
            lines.append("")
    if verses and fal.get("interpretation"):
        lines.append("")
    if fal.get("interpretation"):
        lines += ["📜 **تعبیر فال:**",
                  str(fal["interpretation"]).strip()]
    return "\n".join(lines)[:4096]


def fal_image_bytes(fal) -> bytes:
    """عکس خود فال: بنر پهن افقی 720×277 (اندازه‌ی نمونه‌ی کاربر)،
    پرمیوم و تیره با قاب طلایی؛ شعر و خلاصه زیر عکس در کپشن می‌آید
    و هیچ تاریخ/ساعتی در فال نیست."""
    import io
    import math
    from PIL import Image, ImageDraw
    from cianet.fa_text import draw_fa, fa_font
    W, H = 720, 277
    img = Image.new("RGB", (W, H), (5, 6, 12))
    d = ImageDraw.Draw(img, "RGBA")
    for x in range(W):  # گرادیان افقی تیره‌ی شیک
        t = x / W
        d.line([(x, 0), (x, H)],
               fill=(int(8 + 26 * t), int(7 + 16 * t), int(16 + 34 * t)))
    # هاله‌ی طلایی نرم وسط
    for r in range(190, 0, -6):
        a = int(46 * (1 - r / 190))
        d.ellipse([W // 2 - r, H // 2 - r // 2, W // 2 + r, H // 2 + r // 2],
                  fill=(240, 196, 90, a // 6))
    gold, white, muted = (240, 196, 90), (245, 245, 250), (200, 203, 220)
    d.rounded_rectangle([14, 14, W - 14, H - 14], 26,
                        outline=(240, 196, 90, 190), width=3)
    d.rounded_rectangle([26, 26, W - 26, H - 26], 20,
                        outline=(255, 255, 255, 50), width=1)
    # ستاره‌های ریز
    for i in range(46):
        x = (i * 167) % (W - 70) + 35
        y = (i * 89) % (H - 60) + 30
        r = 1.6 if i % 3 else 2.6
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 230, 170, 150))
    # هلال ماه طلایی بالای عنوان
    cx, cy = W // 2, 66
    d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=gold)
    d.ellipse([cx - 8, cy - 30, cx + 34, cy + 22], fill=(16, 14, 30))
    fonts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "assets", "fonts")
    def font(size, bold=True):
        name = "Vazirmatn-Bold.ttf" if bold else "Vazirmatn-Regular.ttf"
        return fa_font(os.path.join(fonts_dir, name), size)
    def center(y, text, fnt, fill):
        draw_fa(d, (W / 2, y), text, fnt, fill, anchor="ma")
    center(104, "فال حافظ", font(58), white)
    center(178, str(fal.get("title") or "غزل حافظ"), font(30, False), muted)
    d.line([(W // 2 - 90, 232), (W // 2 + 90, 232)], fill=gold, width=3)
    for dx in (-110, 110):
        x = W // 2 + dx
        d.polygon([(x, 224), (x + 8, 232), (x, 240), (x - 8, 232)],
                  fill=gold)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def fal_caption(fal) -> str:
    """کپشن عکس فال در مینی‌اپ (زیر سقف 1024 تلگرام): عنوان +
    خلاصه‌ی تعبیر. هیچ تاریخ/ساعتی در فال نیست."""
    if not fal.get("ok", True) or not (
            fal.get("interpretation") or fal.get("verses")):
        return fal.get("error") or FAL_ERROR_FA
    lines = [f"🔮 **فال حافظ** — {fal.get('title') or 'فال حافظ'}", ""]
    verses = [str(v).strip() for v in (fal.get("verses") or [])
              if str(v).strip()][:8]
    lines += verses
    summary = fal_summary(fal)
    if summary:
        if verses:
            lines.append("")
        lines += ["✨ **خلاصه فال:**", summary]
    return "\n".join(lines)[:1024]


def _fal_html(text):
    """متن فال به HTML امن تلگرام؛ شعر هر نویسه‌ای داشته باشد
    (**، _، `، [) پارسر markdown نمی‌شکند — ریشه‌ی خطای دکمه‌ی
    پنل و دستور .فال حافظ درحالی‌که مینی‌اپ سالم بود."""
    import html as _html
    body = _html.escape(str(text or ""))
    body = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", body, flags=re.S)
    return body


def fal_caption_html(fal) -> str:
    return _fal_html(fal_caption(fal))


def fal_text_html(fal) -> str:
    """فال متنی ربات (بدون عکس): نقل‌قول برجسته‌ی کامل و
    گسترش‌یافته، نه جمع‌شده — خواسته‌ی کاربر 2026-12-14."""
    return "<blockquote>" + _fal_html(fal_text(fal)) + "</blockquote>"
