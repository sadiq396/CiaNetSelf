# -*- coding: utf-8 -*-
"""شکل‌دهی متن فارسی برای PIL بدون وابستگی به libraqm.

روی سرورهایی که Pillow بدون libraqm نصب شده، ``direction="rtl"``
خطا می‌دهد و متن فارسی جدا و برعکس چاپ می‌شود (باگ کارت قیمت در
تست زنده). این ماژول بدون هیچ وابستگی خارجی، حروف فارسی/عربی را به
فرم‌های نمایشی (Presentation Forms) تبدیل و ترتیب دیداری راست‌به‌چپ
را می‌سازد تا متن با رسم ساده‌ی چپ‌به‌راست درست دیده شود.

اگر libraqm موجود باشد، ``shape_fa`` متن را دست‌نخورده برمی‌گرداند و
``has_raqm()`` True است تا صدا‌زننده از ``direction="rtl"`` استفاده کند.
اگر arabic_reshaper + python-bidi نصب باشند، از آن‌ها استفاده می‌شود؛
در غیر این صورت شکل‌دهنده‌ی داخلی همین فایل کار می‌کند.
"""
from __future__ import annotations

# فرم‌های نمایشی: (تنها، پایانی، آغازی، میانی) — None یعنی آن فرم نیست
_FORMS = {
    "ء": ("\uFE80", None, None, None),
    "آ": ("\uFE81", "\uFE82", None, None),
    "أ": ("\uFE83", "\uFE84", None, None),
    "ؤ": ("\uFE85", "\uFE86", None, None),
    "إ": ("\uFE87", "\uFE88", None, None),
    "ئ": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),
    "ا": ("\uFE8D", "\uFE8E", None, None),
    "ب": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),
    "ة": ("\uFE93", "\uFE94", None, None),
    "ت": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),
    "ث": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),
    "ج": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),
    "ح": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),
    "خ": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),
    "د": ("\uFEA9", "\uFEAA", None, None),
    "ذ": ("\uFEAB", "\uFEAC", None, None),
    "ر": ("\uFEAD", "\uFEAE", None, None),
    "ز": ("\uFEAF", "\uFEB0", None, None),
    "س": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),
    "ش": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),
    "ص": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),
    "ض": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),
    "ط": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),
    "ظ": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),
    "ع": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),
    "غ": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),
    "ف": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),
    "ق": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),
    "ك": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),
    "ل": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),
    "م": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),
    "ن": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),
    "ه": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),
    "و": ("\uFEED", "\uFEEE", None, None),
    "ى": ("\uFEEF", "\uFEF0", None, None),
    "ي": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),
    # حروف فارسی
    "پ": ("\uFB56", "\uFB57", "\uFB58", "\uFB59"),
    "چ": ("\uFB7A", "\uFB7B", "\uFB7C", "\uFB7D"),
    "ژ": ("\uFB8A", "\uFB8B", None, None),
    "ک": ("\uFB8E", "\uFB8F", "\uFB90", "\uFB91"),
    "گ": ("\uFB92", "\uFB93", "\uFB94", "\uFB95"),
    "ی": ("\uFBFC", "\uFBFD", "\uFBFE", "\uFBFF"),
    "ۀ": ("\uFBA4", "\uFBA5", None, None),
}
# حروفی که به حرف بعدی نمی‌چسبند (فقط از قبل می‌گیرند)
_RIGHT_JOINING = set("اآأإدذرزژوؤةى")
_NON_JOINING = set("ء")
# لیگاچر لام+الف: (تنها، پایانی)
_LAM_ALEF = {"ا": ("\uFEFB", "\uFEFC"), "آ": ("\uFEF5", "\uFEF6"),
             "أ": ("\uFEF7", "\uFEF8"), "إ": ("\uFEF9", "\uFEFA")}
_ZWNJ = "\u200c"
_TATWEEL = "\u0640"


def has_raqm() -> bool:
    try:
        from PIL import features
        return bool(features.check("raqm"))
    except Exception:
        return False


def _is_rtl_char(ch: str) -> bool:
    if ch in (_ZWNJ, "\u200d"):
        return True
    if ch.isdigit():  # ارقام (لاتین/فارسی/عربی) ترتیب چپ‌به‌راست دارند
        return False
    o = ord(ch)
    return (0x0590 <= o <= 0x08FF or 0xFB50 <= o <= 0xFDFF
            or 0xFE70 <= o <= 0xFEFF)


def _shape_word(word: str) -> str:
    """یک واژه‌ی فارسی را شکل می‌دهد (ترتیب منطقی حفظ می‌شود)."""
    # نرمال‌سازی: ي/ك عربی در متن فارسی به ی/ک
    word = word.replace("ي", "ی").replace("ك", "ک").replace(_TATWEEL, "")
    chars = list(word)
    out = []
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch == _ZWNJ:
            i += 1
            continue
        forms = _FORMS.get(ch)
        if forms is None:
            out.append(ch)
            i += 1
            continue
        prev = chars[i - 1] if i > 0 else ""
        # چسبیدن از قبل: حرف قبلی باید به بعدی بچسبد
        joins_prev = (prev in _FORMS and prev not in _RIGHT_JOINING
                      and prev not in _NON_JOINING)
        # لیگاچر لا
        if ch == "ل" and i + 1 < len(chars) and chars[i + 1] in _LAM_ALEF:
            lig = _LAM_ALEF[chars[i + 1]]
            out.append(lig[1] if joins_prev else lig[0])
            i += 2
            continue
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        joins_next = (nxt in _FORMS and nxt not in _NON_JOINING
                      and ch not in _RIGHT_JOINING
                      and ch not in _NON_JOINING)
        if joins_prev and joins_next:
            out.append(forms[3] or forms[1] or forms[0])
        elif joins_prev:
            out.append(forms[1] or forms[0])
        elif joins_next:
            out.append(forms[2] or forms[0])
        else:
            out.append(forms[0])
        i += 1
    return "".join(out)


def _visual_order(text: str) -> str:
    """ترتیب دیداری برای پاراگراف راست‌به‌چپ (بدون libraqm).

    قطعه‌های فارسی شکل داده و برعکس می‌شوند؛ قطعه‌های لاتین/عدد
    دست‌نخورده می‌مانند و ترتیب قطعه‌ها برعکس می‌شود.
    """
    runs = []  # (is_rtl, text)
    for ch in text:
        rtl = _is_rtl_char(ch)
        if ch.isspace() and runs:
            # فاصله به قطعه‌ی قبلی می‌چسبد تا جدا نشود
            runs[-1] = (runs[-1][0], runs[-1][1] + ch)
            continue
        if runs and runs[-1][0] == rtl:
            runs[-1] = (rtl, runs[-1][1] + ch)
        else:
            runs.append((rtl, ch))
    out = []
    for rtl, chunk in reversed(runs):
        if rtl:
            shaped = " ".join(_shape_word(w) for w in chunk.split(" "))
            out.append(shaped[::-1])
        else:
            out.append(chunk)
    return "".join(out)


def shape_fa(text) -> str:
    """متن فارسی آماده‌ی رسم با PIL.

    با libraqm متن اصلی برگردانده می‌شود (صدا‌زننده direction="rtl"
    می‌گذارد)؛ بدون آن، متن شکل‌داده‌شده با ترتیب دیداری برگردانده
    می‌شود و باید بدون direction رسم شود.
    """
    text = str(text or "")
    if not text or not any(_is_rtl_char(c) for c in text):
        return text
    if has_raqm():
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return _visual_order(text)


def draw_fa(draw, xy, text, font, fill, anchor="la"):
    """متن فارسی را درست روی ImageDraw می‌کشد (با یا بدون libraqm)."""
    if has_raqm():
        draw.text(xy, str(text), font=font, fill=fill, anchor=anchor,
                  direction="rtl", language="fa")
    else:
        draw.text(xy, shape_fa(text), font=font, fill=fill, anchor=anchor)


def fa_textlength(draw, text, font) -> float:
    """عرض متن فارسی همان‌طور که رسم می‌شود."""
    if has_raqm():
        return draw.textlength(str(text), font=font, direction="rtl",
                               language="fa")
    return draw.textlength(shape_fa(text), font=font)


def fa_font(path, size):
    """فونت با موتور چیدمان درست: RAQM اگر هست، وگرنه BASIC تا
    فرم‌های نمایشی شکل‌داده‌شده مستقیم رسم شوند (نه tofu)."""
    from PIL import ImageFont
    layout = (ImageFont.Layout.RAQM if has_raqm()
              else ImageFont.Layout.BASIC)
    return ImageFont.truetype(path, size, layout_engine=layout)
