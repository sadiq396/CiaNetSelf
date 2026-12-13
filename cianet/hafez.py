# -*- coding: utf-8 -*-
"""فال حافظ — چند API رایگان با fallback زنجیره‌ای + پیام متنی خوانا.

ترتیب منابع (یکی جواب نداد، بعدی):
۱) API کاربر: https://formessage.com/api/hafez/fal
۲) emrani.net (همان مدل API فال حافظ)
۳) Ganjoor (غزل تصادفی حافظ)
۴) فایل JSON عمومی فال حافظ روی GitHub (raw)
۵) کش آخرین فال‌های موفق همین پروسه
۶) غزل‌های محلی همراه سورس (هرگز خالی برنمی‌گردد)

خروجی همیشه dict یکدست است:
{ok, title, ghazal_no, verses:[...], interpretation, source}
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.request

BOT_USERNAME = "@CiaNet_Self_bot"
PROVIDER_FA = "ارائه‌دهنده محمدصادق افغان"
PROVIDER_STYLED = "︎ ︎ ︎︎ ׄ𓏴︎ ︎︎ׄ︎︎︎𝑀𝑢ℎ𝑎𝑚𝑚𝑎𝑑𝒔𝒂𝒅𝒊𝒒 ︎ ͜︎ ︎ ͜ ⸝⸝︎𓀦𓊇"

# (نام منبع, آدرس) — به همین ترتیب امتحان می‌شوند
FAL_APIS = (
    ("formessage", "https://formessage.com/api/hafez/fal"),
    ("formessage-www", "https://www.formessage.com/api/hafez/fal"),
    ("emrani", "https://emrani.net/hafez/api/hafez/fal"),
    ("emrani-www", "https://www.emrani.net/hafez/api/hafez/fal"),
    ("emrani-http", "http://emrani.net/hafez/api/hafez/fal"),
    ("ganjoor",
     "https://api.ganjoor.net/api/ganjoor/poem/random?poetId=2&catId=10"),
    ("ganjoor-poet",
     "https://api.ganjoor.net/api/ganjoor/poem/random?poetId=2"),
    ("ganjoor-cat",
     "https://api.ganjoor.net/api/ganjoor/cat/10/poem/random"),
    ("github-json",
     "https://raw.githubusercontent.com/amirmarandidev/"
     "fal-hafez-json/main/fal.json"),
    ("github-json-master",
     "https://raw.githubusercontent.com/amirmarandidev/"
     "fal-hafez-json/master/fal.json"),
    ("jsdelivr-json",
     "https://cdn.jsdelivr.net/gh/amirmarandidev/"
     "fal-hafez-json@main/fal.json"),
    ("githack-json",
     "https://raw.githack.com/amirmarandidev/"
     "fal-hafez-json/main/fal.json"),
)

# غزل‌های محلی (مطلع‌های مشهور دیوان) — آخرین fallback، بدون شبکه
LOCAL_FALS = (
    {"title": "غزل ۱ حافظ", "ghazal_no": 1,
     "verses": ["الا یا ایها الساقی ادر کاسا و ناولها",
                "که عشق آسان نمود اول ولی افتاد مشکل‌ها",
                "به بوی نافه‌ای کآخر صبا زان طره بگشاید",
                "ز تاب جعد مشکینش چه خون افتاد در دل‌ها"],
     "interpretation": "راهی که آغازش آسان می‌نمود، دشواری‌هایی دارد؛ "
                       "با صبر و تدبیر از آن‌ها بگذر، گشایش نزدیک است."},
    {"title": "غزل ۳ حافظ", "ghazal_no": 3,
     "verses": ["اگر آن ترک شیرازی به دست آرد دل ما را",
                "به خال هندویش بخشم سمرقند و بخارا را",
                "بده ساقی می باقی که در جنت نخواهی یافت",
                "کنار آب رکن‌آباد و گلگشت مصلا را"],
     "interpretation": "دل به محبوبی سپرده‌ای و برایش از هر چیزی "
                       "می‌گذری؛ قدر لحظه‌های خوش امروز را بدان."},
    {"title": "غزل ۷ حافظ", "ghazal_no": 7,
     "verses": ["صوفی بیا که آینه صافی‌ست جام را",
                "تا بنگری صفای می لعل‌فام را",
                "راز درون پرده ز رندان مست پرس",
                "کاین حال نیست زاهد عالی‌مقام را"],
     "interpretation": "حقیقت را از اهل دل بپرس، نه از ظاهربینان؛ "
                       "صفای باطن راهت را روشن می‌کند."},
    {"title": "غزل ۱۴ حافظ", "ghazal_no": 14,
     "verses": ["رسید مژده که ایام غم نخواهد ماند",
                "چنان نماند چنین نیز هم نخواهد ماند",
                "من ارچه در نظر یار خاکسار شدم",
                "رقیب نیز چنین محترم نخواهد ماند"],
     "interpretation": "روزهای غم ماندگار نیست؛ مژده‌ی گشایش در راه "
                       "است و وضع امروز همیشگی نمی‌ماند."},
    {"title": "غزل ۲۶ حافظ", "ghazal_no": 26,
     "verses": ["زلف‌آشفته و خوی‌کرده و خندان‌لب و مست",
                "پیرهن‌چاک و غزل‌خوان و صراحی در دست",
                "نرگسش عربده‌جوی و لبش افسوس‌کنان",
                "نیم‌شب دوش به بالین من آمد بنشست"],
     "interpretation": "دیداری خوش و ناگهانی در پیش است؛ دلت را "
                       "برای خبری شیرین آماده کن."},
    {"title": "غزل ۴۷ حافظ", "ghazal_no": 47,
     "verses": ["خوشا شیراز و وضع بی‌مثالش",
                "خداوندا نگه دار از زوالش",
                "ز رکن‌آباد ما صد لوحش الله",
                "که عمر خضر می‌بخشد زلالش"],
     "interpretation": "قدر سرزمین و داشته‌هایت را بدان؛ آرامش و "
                       "برکت در همان جایی است که هستی."},
    {"title": "غزل ۹۴ حافظ", "ghazal_no": 94,
     "verses": ["یوسف گم‌گشته بازآید به کنعان غم مخور",
                "کلبه احزان شود روزی گلستان غم مخور",
                "ای دل غم‌دیده حالت به شود دل بد مکن",
                "وین سر شوریده بازآید به سامان غم مخور"],
     "interpretation": "غم مخور؛ گم‌شده بازمی‌گردد و کلبه‌ی اندوهت "
                       "روزی گلستان می‌شود. صبر، کلید گشایش توست."},
    {"title": "غزل ۱۲۰ حافظ", "ghazal_no": 120,
     "verses": ["سال‌ها دل طلب جام جم از ما می‌کرد",
                "وآنچه خود داشت ز بیگانه تمنا می‌کرد",
                "گوهری کز صدف کون و مکان بیرون است",
                "طلب از گمشدگان لب دریا می‌کرد"],
     "interpretation": "آنچه دنبالش می‌گردی، در خودت هست؛ از بیرون "
                       "تمنا نکن، به درونت نگاه کن."},
    {"title": "غزل ۱۶۴ حافظ", "ghazal_no": 164,
     "verses": ["دوش دیدم که ملائک در میخانه زدند",
                "گل آدم بسرشتند و به پیمانه زدند",
                "ساکنان حرم ستر و عفاف ملکوت",
                "با من راه‌نشین باده مستانه زدند"],
     "interpretation": "بختی آسمانی همراهت است؛ از این فرصت برای "
                       "شروع تازه استفاده کن."},
    {"title": "غزل ۲۶۶ حافظ", "ghazal_no": 266,
     "verses": ["ما ز یاران چشم یاری داشتیم",
                "خود غلط بود آنچه می‌پنداشتیم",
                "تا درخت دوستی بر کی دهد",
                "حالیا رفتیم و تخمی کاشتیم"],
     "interpretation": "از برخی یاران انتظار بی‌جا داشتی؛ بذر دوستی "
                       "راستین را بکار و به وقتش ثمرش را ببین."},
    {"title": "غزل ۳۵۷ حافظ", "ghazal_no": 357,
     "verses": ["نفس باد صبا مشک‌فشان خواهد شد",
                "عالم پیر دگرباره جوان خواهد شد",
                "ارغوان جام عقیقی به سمن خواهد داد",
                "چشم نرگس به شقایق نگران خواهد شد"],
     "interpretation": "بهار تازه‌ای در زندگی‌ات می‌آید؛ جهان پیر "
                       "دوباره جوان می‌شود و امیدت شکوفا خواهد شد."},
    {"title": "غزل ۴۶۲ حافظ", "ghazal_no": 462,
     "verses": ["به ملازمان سلطان که رساند این دعا را",
                "که به شکر پادشاهی ز نظر مران گدا را",
                "ز رقیب دیوسیرت به خدای خود پناهم",
                "مگر آن شهاب ثاقب مددی کند خدا را"],
     "interpretation": "درخواستت به گوش اهل قدرت می‌رسد؛ با ادب و "
                       "پشتکار پیگیر باش، پاسخ مثبت نزدیک است."},
)

_CACHE = []          # آخرین فال‌های موفق (برای وقتی همه APIها قطع‌اند)
_CACHE_MAX = 30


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
                for key in ("text", "verse", "mesra", "content", "title"):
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
                        "meaning", "description", "تعبیر", "تفسیر")), 1500)
                if parsed["ghazal_no"] is None:
                    parsed["ghazal_no"] = _ghazal_no(data)
                return parsed
    verses = []
    for key in ("verses", "verse", "poem", "ghazal", "text", "content",
                "beit", "abyat", "شعر", "غزل", "متن"):
        if data.get(key):
            verses = _verses_from(data[key])
            if len(verses) >= 2:
                break
    title = _clean_text(_first(data, ("title", "name", "عنوان")), 120)
    if not verses and title:
        # مدل github-json: title خودش مصراع اول/عنوان غزل است
        verses = _verses_from(title)
    interpretation = _clean_text(_first(data, (
        "interpretation", "interpreter", "tafsir", "meaning",
        "description", "desc", "تعبیر", "تفسیر", "معنی")), 1500)
    if len(verses) < 1 or (len(verses) < 2 and not interpretation):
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


def _http_get_json(url, timeout=6):
    req = urllib.request.Request(url, headers={
        "User-Agent": "CiaNet-Self/1.4 (Hafez fal)",
        "Accept": "application/json, text/plain, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
    return json.loads(raw.decode("utf-8", "replace"))


def fal_summary(fal) -> str:
    """خلاصه کوتاه تعبیر (۱-۲ جمله اول، حداکثر ~۲۲۰ نویسه)."""
    text = _clean_text((fal or {}).get("interpretation"), 1500)
    if not text:
        return "نیتت را نگه دار و با صبر قدم بردار؛ گشایش نزدیک است."
    parts = re.split(r"(?<=[.!؟])\s+", text.replace("\n", " "))
    out = " ".join(parts[:2]).strip()
    if len(out) > 220:
        out = out[:217].rsplit(" ", 1)[0] + "…"
    return out


def _with_summary(fal):
    fal = dict(fal)
    fal["summary"] = fal_summary(fal)
    return fal


def fetch_fal(timeout=2.0, apis=None, opener=None, rng=None,
              budget=6.0):
    """یک فال حافظ می‌گیرد؛ هرگز استثنا نمی‌اندازد، خالی برنمی‌گرداند
    و هرگز گیر نمی‌کند.

    ریشه‌ی باگ زنده (2026-12-13 شب): 12 API پشت سر هم با timeout
    شش‌ثانیه‌ای یعنی تا 72 ثانیه «در حال گرفتن فال…» در مینی‌اپ،
    دستور و دکمه. حالا هر API حداکثر 2 ثانیه و کل زنجیره حداکثر
    6 ثانیه وقت دارد؛ بعدش کش یا غزل محلی فوری برمی‌گردد.
    """
    rng = rng or random
    get = opener or _http_get_json
    deadline = time.monotonic() + max(0.5, float(budget))
    for name, url in (apis if apis is not None else FAL_APIS):
        remaining = deadline - time.monotonic()
        if remaining <= 0.2:
            break
        try:
            fal = parse_fal_payload(
                get(url, min(float(timeout), remaining)), name, rng)
        except Exception:
            fal = None
        if fal:
            _CACHE.append(fal)
            del _CACHE[:-_CACHE_MAX]
            return _with_summary(fal)
    if _CACHE:
        fal = dict(rng.choice(_CACHE))
        fal["source"] = "cache"
        return _with_summary(fal)
    fal = dict(rng.choice(LOCAL_FALS))
    fal.update({"ok": True, "source": "local"})
    return _with_summary(fal)


def fal_text(fal) -> str:
    """متن کامل و خوانای فال برای پیام متنی تلگرام (بدون عکس).

    غزل خط‌به‌خط و تعبیر کامل می‌آید؛ برخلاف کپشن عکس، سقف ۱۰۲۴
    کاراکتری ندارد و فقط به سقف پیام متنی تلگرام (۴۰۹۶) محدود است.
    """
    lines = [f"🔮 **فال حافظ** — {fal.get('title') or 'غزل حافظ'}", ""]
    verses = [str(v).strip() for v in (fal.get("verses") or []) if str(v).strip()]
    for i, verse in enumerate(verses):
        lines.append(verse)
        # فاصله بین بیت‌ها (هر دو مصراع) برای خوانایی
        if i % 2 == 1 and i != len(verses) - 1:
            lines.append("")
    lines += ["", "✨ **خلاصه فال:**", fal_summary(fal)]
    if fal.get("interpretation"):
        lines += ["", "📜 **تعبیر فال:**", str(fal["interpretation"]).strip()]
    lines += ["", f"✨ {BOT_USERNAME}"]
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
    """کپشن عکس فال (زیر سقف 1024 تلگرام): عنوان، شعر، خلاصه.
    هیچ تاریخ/ساعتی در فال نیست."""
    lines = [f"🔮 **فال حافظ** — {fal.get('title') or 'غزل حافظ'}", ""]
    verses = [str(v).strip() for v in (fal.get("verses") or [])
              if str(v).strip()][:8]
    lines += verses
    lines += ["", "✨ **خلاصه فال:**", fal_summary(fal)]
    return "\n".join(lines)[:1024]
