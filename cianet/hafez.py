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
import urllib.request

BOT_USERNAME = "@CiaNet_Self_bot"
PROVIDER_FA = "ارائه‌دهنده محمدصادق افغان"
PROVIDER_STYLED = "︎ ︎ ︎︎ ׄ𓏴︎ ︎︎ׄ︎︎︎𝑀𝑢ℎ𝑎𝑚𝑚𝑎𝑑𝒔𝒂𝒅𝒊𝒒 ︎ ͜︎ ︎ ͜ ⸝⸝︎𓀦𓊇"

# (نام منبع, آدرس) — به همین ترتیب امتحان می‌شوند
FAL_APIS = (
    ("formessage", "https://formessage.com/api/hafez/fal"),
    ("emrani", "https://emrani.net/hafez/api/hafez/fal"),
    ("emrani-http", "http://emrani.net/hafez/api/hafez/fal"),
    ("ganjoor",
     "https://api.ganjoor.net/api/ganjoor/poem/random?poetId=2&catId=10"),
    ("github-json",
     "https://raw.githubusercontent.com/amirmarandidev/"
     "fal-hafez-json/main/fal.json"),
    ("github-json-master",
     "https://raw.githubusercontent.com/amirmarandidev/"
     "fal-hafez-json/master/fal.json"),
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
        "User-Agent": "CiaNet-Self/1.1 (Hafez fal)",
        "Accept": "application/json, text/plain, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(2_000_000)
    return json.loads(raw.decode("utf-8", "replace"))


def fetch_fal(timeout=6, apis=None, opener=None, rng=None):
    """یک فال حافظ می‌گیرد؛ هرگز استثنا نمی‌اندازد و خالی برنمی‌گرداند."""
    rng = rng or random
    get = opener or _http_get_json
    for name, url in (apis if apis is not None else FAL_APIS):
        try:
            fal = parse_fal_payload(get(url, timeout), name, rng)
        except Exception:
            fal = None
        if fal:
            _CACHE.append(fal)
            del _CACHE[:-_CACHE_MAX]
            return fal
    if _CACHE:
        fal = dict(rng.choice(_CACHE))
        fal["source"] = "cache"
        return fal
    fal = dict(rng.choice(LOCAL_FALS))
    fal.update({"ok": True, "source": "local"})
    return fal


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
    if fal.get("interpretation"):
        lines += ["", "📜 **تعبیر فال:**", str(fal["interpretation"]).strip()]
    lines += ["", f"✨ {BOT_USERNAME}"]
    return "\n".join(lines)[:4096]


# سازگاری با صدا‌زننده‌های قدیمی: کپشن هم همان متن کامل فال است،
# ولی دیگر هیچ کارت عکسی ساخته یا ارسال نمی‌شود.
fal_caption = fal_text
