# -*- coding: utf-8 -*-
"""ایموجی پرمیوم ربات — پلن §7.

اصلاحیه کاربر: فروشگاه پرمیوم ساخته نمی‌شود؛ فقط ایموجی‌های ربات
پرمیوم باشند (ایموجی متحرک پرمیوم در پیام‌ها، منو و دکمه‌ها).

توجه مهم: شناسه‌های واقعی ایموجی متحرک پرمیوم تلگرام (custom emoji ID)
اینجا جعل/ساخته نمی‌شود — آن‌ها شناسه‌های واقعی تلگرام‌اند و ادمین
باید آن‌ها را در استودیو تم (Theme Studio) تنظیم کند. این ماژول فقط
ایموجی‌های معمولیِ جایگزین را نگه می‌دارد تا پیام‌ها بدون تنظیم ادمین
هم شیک باشند؛ وقتی ادمین در تم ایموجی پرمیوم را تنظیم کرد، همان
ایموجی جای این‌ها را می‌گیرد.
"""

from __future__ import annotations

# ایموجی هر قابلیت/منو — کلید همان keyهای help_text.FEATURES یا نام دکمه است.
PREMIUM_EMOJI = {
    "miniapp": "💎",
    "miniapp_roles": "👑",
    "miniapp_profile_header": "🪪",
    "miniapp_nav": "🧭",
    "miniapp_clock": "🕐",
    "miniapp_parity": "🔄",
    "theme_studio": "🎨",
    "ready_themes": "🌈",
    "dot_commands": "✨",
    "panel_in_group": "👥",
    "tg_profiles_db": "🗄️",
    "profile_card": "🪪",
    "crypto_chart": "📈",
    "market_tools": "💱",
    "premium_emoji": "💎",
    "enemy_manage": "🗡️",
    "antispam": "🛡️",
    "tabchi": "📣",
    "auto_translate": "🌐",
    "voice_to_text": "🎙️",
    "downloader": "⬇️",
    "font_maker": "🔤",
    "afk": "💤",
    "auto_reply": "🤖",
    "group_manage": "👥",
    "auto_forward": "↗️",
    "reminder": "⏰",
    "lottery": "🎰",
    "wheel": "🎡",
    "discount_code": "🎟️",
    "reseller": "🤝",
    "weekly_report": "📊",
    "auto_backup": "💾",
    "two_fa": "🔐",
    "sessions_list": "📱",
    "miniapp_login": "🔑",
    "numeric_keypad": "🔢",
    "miniapp_quote": "💬",
    "msg_format": "✍️",
    "auto_secretary": "📋",
    "xp_leaderboard": "🏆",
    "miniapp_charge": "💳",
    "self_profile_page": "👤",
    "unofficial_warning": "⚠️",
    "connection_mode": "🔌",
    "nav_buttons": "🔙",
    "convert_circle": "⭕",
    "convert_sticker": "🖼️",
    "convert_gif": "🎞️",
    "keyword_alert": "🔔",
    "panel_greeting": "👋",
    "welcome_card": "🌟",
    "friend_list": "💚",
    "stats_tag": "📊",
    "delete_own": "🗑️",
    "complete_help": "📖",
    "support_button": "🛟",
    # دکمه‌های اصلی ربات
    "buy_self": "🛒",
    "renew": "🔄",
    "account": "👤",
    "wallet": "💳",
    "my_orders": "📦",
    "support": "🛟",
}

# دکمه‌های ربات اصلی، به ترتیب توافق‌شده (§7):
# خرید سلف، تمدید اشتراک، حساب کاربری، کیف پول، سفارش‌های من، پشتیبانی
BUTTON_EMOJIS = [
    ("buy_self", "خرید سلف", "🛒"),
    ("renew", "تمدید اشتراک", "🔄"),
    ("account", "حساب کاربری", "👤"),
    ("wallet", "کیف پول", "💳"),
    ("my_orders", "سفارش‌های من", "📦"),
    ("support", "پشتیبانی", "🛟"),
]


def premium_emoji(key: str, default: str = "✨") -> str:
    """ایموجی پرمیوم یک قابلیت/دکمه؛ اگر تنظیم نشده باشد، ایموجی پیش‌فرض."""
    return PREMIUM_EMOJI.get(key, default)


def main_button_labels():
    """برچسب‌های دکمه‌های اصلی ربات با ایموجی، به ترتیب (§7)."""
    return [f"{emoji} {label}" for _key, label, emoji in BUTTON_EMOJIS]


# ─── ایموجی پرمیوم هر دکمه (مشترک ربات + مینی‌اپ) ──────────────────
# منبع واحد: همان جدول p2_premium_emoji که ربات اصلی و مینی‌اپ از قبل
# می‌خوانند (key, emoji, custom_emoji_id, updated_at). برای دکمه‌ها
# key = شناسه دکمه در button_registry است (مثلاً user_wallet یا
# hb:fa:tools یا الگوی hf:kw:del:*). کلیدهای قدیمی قابلیت‌ها
# (miniapp، theme_studio و ...) سر جایشان می‌مانند و خراب نمی‌شوند.
#
# چطور روی دکمه تلگرام دیده می‌شود (بررسی‌شده روی telethon 1.46):
#   Button.inline(text, data, style=..., icon=<custom_emoji_id:int>)
#   Button.url(text, url, style=..., icon=<custom_emoji_id:int>)
# در TL می‌شود KeyboardInlineButton.style =
# KeyboardButtonStyle(bg_primary/bg_danger/bg_success, icon=<int>) —
# همان icon_custom_emoji_id بات‌ API. تلگرام خودش ایموجی متحرک
# پرمیوم را کنار متن دکمه رندر می‌کند؛ داخل متن دکمه نمی‌شود
# entity ایموجی سفارشی گذاشت (متن دکمه entity نمی‌گیرد)، پس تنها
# راه واقعی همین فیلد icon است. telethon قدیمی‌تر که icon ندارد:
# دکمه بدون آیکون پرمیوم ساخته می‌شود و هیچ‌چیز نمی‌شکند (برچسب و
# ایموجی معمولی‌اش سر جایش می‌ماند).

import copy as _copy
import re as _re
import sqlite3 as _sqlite3
import time as _time

# اسم فارسی کلیدهای قدیمی قابلیت‌ها — ویرایشگر نباید کلید انگلیسی
# (miniapp / theme_studio / ...) را به ادمین نشان دهد.
PREMIUM_LABELS_FA = {
    "buy_self": "دکمه خرید سلف", "renew": "دکمه تمدید اشتراک",
    "account": "دکمه حساب کاربری", "wallet": "دکمه کیف پول",
    "my_orders": "دکمه سفارش‌های من", "support": "دکمه پشتیبانی",
    "support_button": "دکمه ارتباط با پشتیبانی",
    "miniapp": "مینی‌اپ", "miniapp_roles": "نقش‌های مینی‌اپ",
    "miniapp_profile_header": "هدر پروفایل مینی‌اپ",
    "miniapp_nav": "ناوبری مینی‌اپ", "miniapp_clock": "ساعت مینی‌اپ",
    "miniapp_parity": "برابری مینی‌اپ و ربات",
    "theme_studio": "استودیو تم و دکمه‌ها",
    "ready_themes": "تم‌های آماده", "dot_commands": "دستورهای نقطه‌ای",
    "panel_in_group": "پنل در گروه", "tg_profiles_db": "دیتابیس پروفایل‌ها",
    "profile_card": "کارت اطلاعات کاربر",
    "crypto_chart": "نمودار قیمت کریپتو",
    "market_tools": "ابزار بازار و مبدل ارز",
    "premium_emoji": "ایموجی پرمیوم", "enemy_manage": "مدیریت دشمن",
    "antispam": "ضداسپم گروه", "tabchi": "تبچی",
    "auto_translate": "ترجمه خودکار", "voice_to_text": "ویس به متن",
    "downloader": "دانلودر", "font_maker": "فونت ساعت",
    "afk": "حالت غایب", "auto_reply": "پاسخ خودکار",
    "group_manage": "مدیریت گروه", "auto_forward": "فوروارد خودکار",
    "reminder": "یادآور", "lottery": "قرعه‌کشی", "wheel": "چرخ شانس",
    "discount_code": "کد تخفیف", "reseller": "نمایندگی",
    "weekly_report": "گزارش هفتگی", "auto_backup": "بکاپ خودکار",
    "two_fa": "رمز دو مرحله‌ای", "sessions_list": "سشن‌های فعال",
    "miniapp_login": "فعال‌سازی سلف", "numeric_keypad": "کیبورد عددی کد",
    "miniapp_quote": "نقل‌قول پیام ربات", "msg_format": "قالب پیام",
    "auto_secretary": "منشی خودکار",
    "xp_leaderboard": "امتیاز و جدول رتبه",
    "miniapp_charge": "شارژ کیف پول",
    "self_profile_page": "صفحه پروفایل سلف",
    "unofficial_warning": "هشدار اتصال غیررسمی",
    "connection_mode": "نوع اتصال رسمی و غیررسمی",
    "nav_buttons": "دکمه بازگشت", "convert_circle": "تبدیل عکس به دایره",
    "convert_sticker": "تبدیل عکس به استیکر",
    "convert_gif": "تبدیل عکس به گیف", "keyword_alert": "هشدار کلمه کلیدی",
    "panel_greeting": "خوش‌آمد پنل", "welcome_card": "کارت خوش‌آمد",
    "friend_list": "لیست دوست", "stats_tag": "آمار و تگ",
    "delete_own": "حذف پیام‌هام", "complete_help": "راهنمای کامل",
}

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
# شناسه واقعی ایموجی سفارشی تلگرام یک int64 است (معمولاً ۱۸-۱۹ رقم).
_CUSTOM_ID_RE = _re.compile(r"^[0-9]{5,20}$")


def premium_label_fa(key):
    """اسم فارسی یک کلید ایموجی پرمیوم/دکمه؛ هرگز خودِ کلید انگلیسی نیست."""
    k = str(key or "")
    if k in PREMIUM_LABELS_FA:
        return PREMIUM_LABELS_FA[k]
    try:
        from cianet.button_registry import BY_ID, persian_label
        if k in BY_ID:
            return persian_label(k)
    except Exception:
        pass
    return "بخش سفارشی"


def validate_custom_emoji_id(value):
    """شناسه عددی ایموجی پرمیوم را تمیز و بررسی می‌کند -> int.

    رقم فارسی/عربی هم قبول است. خالی/غیرعددی/خیلی کوتاه یا بلند
    ValueError با پیام فارسی می‌دهد؛ شناسه جعل یا حدس زده نمی‌شود.
    """
    if isinstance(value, bool) or value is None:
        raise ValueError("آیدی عددی ایموجی پرمیوم را وارد کن")
    text = str(value).strip().translate(_FA_DIGITS)
    text = text.replace(" ", "")
    if not _CUSTOM_ID_RE.match(text):
        raise ValueError(
            "آیدی ایموجی پرمیوم باید فقط عدد باشد (۵ تا ۲۰ رقم)")
    num = int(text)
    if num <= 0 or num > 9223372036854775807:
        raise ValueError("آیدی ایموجی پرمیوم معتبر نیست")
    return num


def _valid_custom_id_or_none(value):
    try:
        return validate_custom_emoji_id(value)
    except (TypeError, ValueError):
        return None


def ensure_premium_emoji_table(db_path):
    """جدول مشترک p2_premium_emoji (همان اسکیمای ربات/مینی‌اپ)."""
    with _sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS p2_premium_emoji ("
            "key TEXT PRIMARY KEY, emoji TEXT, custom_emoji_id TEXT, "
            "updated_at TEXT)")


def _now():
    return _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime())


def get_premium_mapping(db_path):
    """نگاشت کامل: پیش‌فرض‌های قابلیت‌ها + ردیف‌های ذخیره‌شده.

    خروجی {key: {emoji, custom_emoji_id, label}} — label همیشه فارسی
    است تا ویرایشگر ربات/مینی‌اپ کلید انگلیسی نشان ندهد.
    """
    out = {k: {"emoji": v, "custom_emoji_id": None,
               "label": premium_label_fa(k)}
           for k, v in PREMIUM_EMOJI.items()}
    try:
        ensure_premium_emoji_table(db_path)
        with _sqlite3.connect(str(db_path)) as conn:
            conn.row_factory = _sqlite3.Row
            for r in conn.execute(
                    "SELECT key, emoji, custom_emoji_id "
                    "FROM p2_premium_emoji ORDER BY key"):
                cid = _valid_custom_id_or_none(r["custom_emoji_id"])
                prev = out.get(r["key"]) or {}
                out[r["key"]] = {
                    "emoji": r["emoji"] or prev.get("emoji"),
                    "custom_emoji_id": str(cid) if cid else None,
                    "label": premium_label_fa(r["key"]),
                }
    except Exception:
        pass
    return out


def button_premium_icons(db_path):
    """فقط آیکون پرمیوم دکمه‌های رجیستری: {button_id: int(custom_id)}."""
    try:
        from cianet.button_registry import BY_ID
    except Exception:
        BY_ID = {}
    icons = {}
    for key, val in get_premium_mapping(db_path).items():
        if key not in BY_ID:
            continue
        cid = _valid_custom_id_or_none((val or {}).get("custom_emoji_id"))
        if cid:
            icons[key] = cid
    return icons


def list_buttons_with_premium(db_path):
    """همه دکمه‌های ربات با اسم فارسی، بخش و آیدی پرمیوم فعلی هرکدام."""
    from cianet.button_registry import SECTIONS, list_buttons_for_editor
    icons = button_premium_icons(db_path)
    return {"sections": SECTIONS,
            "buttons": list_buttons_for_editor(icons),
            "map": {k: str(v) for k, v in icons.items()}}


def get_button_premium_emoji(db_path, button_id):
    """آیدی پرمیوم یک دکمه (int) یا None."""
    return button_premium_icons(db_path).get(str(button_id or ""))


def set_button_premium_emoji(db_path, button_id, custom_emoji_id,
                             emoji=None):
    """ثبت/تغییر آیدی ایموجی پرمیوم یک دکمه؛ ایموجی معمولی قبلی می‌ماند."""
    from cianet.button_registry import is_known_button, persian_label
    bid = str(button_id or "").strip()
    if not is_known_button(bid):
        raise ValueError("این دکمه شناخته‌شده نیست")
    cid = validate_custom_emoji_id(custom_emoji_id)
    ensure_premium_emoji_table(db_path)
    with _sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO p2_premium_emoji "
            "(key, emoji, custom_emoji_id, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET "
            "custom_emoji_id=excluded.custom_emoji_id, "
            "emoji=COALESCE(excluded.emoji, p2_premium_emoji.emoji), "
            "updated_at=excluded.updated_at",
            (bid, (str(emoji).strip()[:20] or None) if emoji else None,
             str(cid), _now()))
    return {"ok": True, "button_id": bid, "id": bid,
            "label": persian_label(bid), "custom_emoji_id": str(cid),
            "premium_emoji_id": str(cid)}


def remove_button_premium_emoji(db_path, button_id):
    """حذف آیدی پرمیوم یک دکمه (ایموجی معمولی ذخیره‌شده‌اش می‌ماند)."""
    from cianet.button_registry import is_known_button, persian_label
    bid = str(button_id or "").strip()
    if not is_known_button(bid):
        raise ValueError("این دکمه شناخته‌شده نیست")
    ensure_premium_emoji_table(db_path)
    with _sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "UPDATE p2_premium_emoji SET custom_emoji_id=NULL, "
            "updated_at=? WHERE key=?", (_now(), bid))
        conn.execute(
            "DELETE FROM p2_premium_emoji WHERE key=? "
            "AND (emoji IS NULL OR emoji='') "
            "AND (custom_emoji_id IS NULL OR custom_emoji_id='')", (bid,))
    return {"ok": True, "button_id": bid, "id": bid,
            "label": persian_label(bid), "custom_emoji_id": None,
            "premium_emoji_id": None}


def set_premium_emoji_key(db_path, key, emoji=None, custom_emoji_id=None):
    """ثبت کلید قدیمی قابلیت/دکمه با اعتبارسنجی عددی آیدی (مسیر مشترک)."""
    k = str(key or "").strip()[:100]
    if not k:
        raise ValueError("کلید ایموجی را وارد کن")
    cid = (validate_custom_emoji_id(custom_emoji_id)
           if str(custom_emoji_id or "").strip() else None)
    em = str(emoji or "").strip()[:20] or None
    if not em and not cid:
        raise ValueError("ایموجی یا آیدی ایموجی پرمیوم را وارد کن")
    ensure_premium_emoji_table(db_path)
    with _sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO p2_premium_emoji "
            "(key, emoji, custom_emoji_id, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET "
            "emoji=COALESCE(excluded.emoji, p2_premium_emoji.emoji), "
            "custom_emoji_id=COALESCE(excluded.custom_emoji_id, "
            "p2_premium_emoji.custom_emoji_id), "
            "updated_at=excluded.updated_at",
            (k, em, str(cid) if cid else None, _now()))
    return {"ok": True, "key": k, "label": premium_label_fa(k),
            "emoji": em, "custom_emoji_id": str(cid) if cid else None}


def remove_premium_emoji_key(db_path, key):
    """حذف کامل override یک کلید (برگشت به پیش‌فرض)."""
    k = str(key or "").strip()[:100]
    if not k:
        raise ValueError("کلید ایموجی را وارد کن")
    ensure_premium_emoji_table(db_path)
    with _sqlite3.connect(str(db_path)) as conn:
        conn.execute("DELETE FROM p2_premium_emoji WHERE key=?", (k,))
    return {"ok": True, "key": k, "label": premium_label_fa(k),
            "custom_emoji_id": None}


# ─── اعمال روی دکمه واقعی تلگرام ───────────────────────────────────

def button_icon_supported():
    """آیا telethon نصب‌شده پارامتر icon روی Button.inline دارد؟"""
    try:
        import inspect
        from telethon import Button
        return "icon" in inspect.signature(Button.inline).parameters
    except Exception:
        return False


def premium_entity_info(custom_emoji_id):
    """اطلاعات لازم سازنده دکمه/پیام برای یک آیدی پرمیوم.

    icon_custom_emoji_id همان فیلد بات‌API/‏TL style.icon است؛ برای
    متن پیام entity از نوع custom_emoji لازم است (داخل متن دکمه
    entity جا نمی‌شود).
    """
    cid = validate_custom_emoji_id(custom_emoji_id)
    return {"custom_emoji_id": str(cid), "icon": cid,
            "icon_custom_emoji_id": str(cid),
            "entity": {"type": "custom_emoji",
                       "custom_emoji_id": str(cid),
                       "offset": 0, "length": 1}}


def premium_icon_kwargs(custom_emoji_id):
    """kwargs آماده Button.inline/url؛ بدون پشتیبانی telethon خالی است."""
    cid = _valid_custom_id_or_none(custom_emoji_id)
    if not cid or not button_icon_supported():
        return {}
    return {"icon": cid}


def make_inline_button(text, data, custom_emoji_id=None, style=None):
    """دکمه inline با آیکون پرمیوم واقعی؛ telethon قدیمی: بدون آیکون."""
    from telethon import Button
    kwargs = premium_icon_kwargs(custom_emoji_id)
    if style:
        kwargs["style"] = style
    try:
        return Button.inline(text, data, **kwargs)
    except TypeError:
        kwargs.pop("icon", None)
        return Button.inline(text, data, **kwargs)


def make_url_button(text, url, custom_emoji_id=None, style=None):
    """دکمه لینک با آیکون پرمیوم واقعی؛ telethon قدیمی: بدون آیکون."""
    from telethon import Button
    kwargs = premium_icon_kwargs(custom_emoji_id)
    if style:
        kwargs["style"] = style
    try:
        return Button.url(text, url, **kwargs)
    except TypeError:
        kwargs.pop("icon", None)
        return Button.url(text, url, **kwargs)


_STATUS_DOTS = ("🟢", "🔴", "🟡", "⚪", "⏸")
_ICON_RANGES = ((0x1F300, 0x1FAFF), (0x2190, 0x21FF), (0x2300, 0x23FF),
                (0x2460, 0x27BF), (0x2B00, 0x2BFF), (0xFE00, 0xFE0F))


def _strip_lead_decorative_icon(label):
    """ایموجی تزئینی اول برچسب را برمی‌دارد (نقطه وضعیت می‌ماند)."""
    s = str(label or "").lstrip()
    if s.startswith(_STATUS_DOTS):
        return s
    while s:
        cp = ord(s[0])
        if any(a <= cp <= b for a, b in _ICON_RANGES):
            s = s[1:].lstrip()
            continue
        break
    return s or str(label or "")


def _button_route(btn):
    """callback route دکمه در هر دو نسل telethon (+ شناسه صریح سازنده)."""
    explicit = getattr(btn, "_cianet_button_id", None)
    if explicit:
        return str(explicit)
    data = getattr(btn, "data", None)
    if data is None:
        data = getattr(getattr(btn, "type", None), "data", None)
    if isinstance(data, (bytes, bytearray)):
        return bytes(data).decode("utf-8", "ignore")
    return str(data or "")


def _icon_for_route(route, mapping):
    """آیدی پرمیوم route: دقیق، بعد الگوهای * رجیستری، بعد مهر مالک."""
    if not route or not isinstance(mapping, dict):
        return None
    try:
        from cianet.button_registry import _route_candidates
        candidates = list(_route_candidates(route))
    except Exception:
        candidates = [route]
    for cand in candidates:
        val = mapping.get(cand)
        if isinstance(val, dict):
            val = val.get("custom_emoji_id") or val.get("premium_emoji_id")
        cid = _valid_custom_id_or_none(val)
        if cid:
            return cid
    return None


def _with_premium_icon(btn, cid, strip_lead_icon=True):
    """کپی دکمه با style.icon=آیدی پرمیوم (رنگ قبلی حفظ می‌شود)."""
    new = _copy.copy(btn)
    style = getattr(btn, "style", None)
    applied = False
    try:
        from telethon.tl import types as _types
        style_cls = getattr(_types, "KeyboardButtonStyle", None)
        import inspect as _inspect
        if style_cls is not None and "icon" in _inspect.signature(
                style_cls.__init__).parameters:
            new.style = style_cls(
                bg_primary=getattr(style, "bg_primary", None),
                bg_danger=getattr(style, "bg_danger", None),
                bg_success=getattr(style, "bg_success", None),
                icon=cid)
            applied = True
    except Exception:
        applied = False
    if not applied and style is not None and hasattr(style, "icon"):
        new.style = _copy.copy(style)
        new.style.icon = cid
        applied = True
    if applied:
        new._cianet_premium_emoji_id = cid
        if strip_lead_icon and getattr(new, "text", None):
            new.text = _strip_lead_decorative_icon(new.text)
    return new


def apply_premium_icons(rows, mapping, strip_lead_icon=True):
    """آیکون پرمیوم را روی ردیف‌های دکمه آماده اعمال می‌کند.

    rows: لیست ردیف‌ها (یا لیست تخت دکمه‌ها)؛ mapping:
    {button_id: custom_emoji_id} — مثل خروجی button_premium_icons.
    دکمه با callback route خودش (و الگوی * رجیستری) تطبیق داده
    می‌شود؛ دکمه لینک اگر سازنده‌اش _cianet_button_id گذاشته باشد.
    ورودی دست نمی‌خورد؛ ردیف‌های تازه برمی‌گردند. اگر telethon
    نصب‌شده icon نداشته باشد دکمه‌ها همان‌طور برمی‌گردند.
    """
    if not rows:
        return rows
    flat = not isinstance(rows[0], (list, tuple))
    out_rows = []
    for row in ([rows] if flat else rows):
        out = []
        for btn in (row or []):
            if btn is None:
                out.append(btn)
                continue
            cid = _icon_for_route(_button_route(btn), mapping)
            out.append(_with_premium_icon(btn, cid, strip_lead_icon)
                       if cid else btn)
        out_rows.append(out)
    return out_rows[0] if flat else out_rows
