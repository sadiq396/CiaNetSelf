"""cianet/phase2.py — خدمات فاز ۲ سلف‌بات CiaNet Self v2 (پلن §7، §8، §9، §12، §16، §19).

ماژول سرویس‌های مستقل (self-contained) و stdlib-first. فقط با کتابخانه
استاندارد پایتون وارد می‌شود (``python3 -m py_compile`` بدون هیچ وابستگی
اضافی پاس می‌شود) و هیچ ایمپورتی از Telethon در سطح ماژول ندارد؛ ارسال
پیام در تلگرام کار این ماژول نیست و با والد (self.py / Mini App) است.

وابستگی‌های اختیاری (فقط داخل تابع، lazy) — اگر نصب نباشند، به‌جای کرش،
یک پیام خطای فارسی واضح برمی‌گردد/پرتاب می‌شود:
  * speech_recognition  → ویس به متن (Google Web Speech API)
  * gtts               → متن به ویس
  * yt_dlp             → دانلودر یوتیوب/اینستاگرام/تیک‌تاک
  * pyotp              → لازم نیست؛ TOTP این‌جا فقط با stdlib است
    (hmac/hashlib/base64/struct/time) پیاده شده.

هیچ توکن، API_ID/API_HASH، ADMIN_ID، رمز یا Secretای در این فایل نیست و
هاردکد نمی‌شود؛ همه شناسه‌ها از ورودی تابع می‌آیند.

جدول‌های ازپیش‌موجود در core.py که دوباره تعریف نمی‌شوند، بلکه با همان
اسکمای دقیق خودشان (``CREATE TABLE IF NOT EXISTS`` با همان ستون‌ها)
استفاده می‌شوند تا تداخل پیش نیاید:
  * ``discount_codes``  (core.py: کد، درصد، max_uses، used_count،
    expires_at به‌صورت ISO، created_by، is_active)
  * ``auto_replies``    (core.py: user_id، tag، keyword، reply، is_active)
  * ``self_accounts``   (core.py: سشن‌های سلف — برای list_sessions؛
    ستون‌های حساس api_hash/bot_token هرگز خوانده نمی‌شوند)
  * ``keyword_alerts``  (miniapp_api.py: id، user_id، keyword،
    created_at، UNIQUE(user_id, keyword)) — همان جدول فاز ۱ (§16).
بقیه جدول‌ها جدیدند و با ``ensure_phase2_tables(db_path)`` ساخته می‌شوند.

INTEGRATION.md (نحوه وصل شدن — برای والد):
  1. در ``cianet/bots/self.py`` (دیسپچر دستورهای نقطه‌دار، فاز ۱):
       from cianet.phase2 import ensure_phase2_tables, dispatch_phase2_command
     در استارت‌آپ یک بار ``ensure_phase2_tables(DB_PATH)`` را صدا بزنید
     (DB_PATH همان مسیر saas.db موجود است؛ فایل جدید ساخته نمی‌شود).
     در هندلر دستورها، قبل از «دستور ناشناخته»، این را امتحان کنید:
       reply = dispatch_phase2_command(DB_PATH, user_id, text)
       if reply is not None: await event.reply(reply); return
     یا برای کنترل کامل، ``register_phase2_commands()`` را بگیرید و هر
     دستور نقطه‌دار را به تابع سرویس همان ماژول وصل کنید.
  2. در Mini App (``cianet/miniapp_api.py`` + ``web_panel.py``):
     برای هر روت جدید ``/api/miniapp/phase2/*`` همین توابع را صدا بزنید؛
     همه توابع ورودی/خروجی ساده (dict/list/str) دارند و JSON-سازگارند.
     نمونه: روت چرخ شانس ← ``spin_wheel(db_path, user_id)``، روت
     امتیاز ← ``get_xp`` / ``leaderboard``، روت 2FA ← ``enable_2fa`` و
     ``verify_user_2fa``، روت دشمن ← ``list_enemies`` / ``set_enemy_reply``.
  3. بکاپ خودکار: یک cron/job دوره‌ای (والد) ``backup_database(db_path,
     backup_dir)`` را صدا بزند؛ این تابع خودش فقط ۷ نسخه آخر را نگه می‌دارد.
  4. گزارش هفتگی: ``weekly_report(db_path)`` فقط می‌خواند؛ اگر جدولی
     نباشد صفر برمی‌گرداند و در ``notes`` می‌گوید کدام جدول نبود.
  5. ایموجی پرمیوم: آیدی واقعی ایموجی متحرک پرمیوم را نداریم و جعل
     نمی‌کنیم؛ ``PREMIUM_EMOJI`` ایموجی معمولی + پرچم ``animated: False``
     می‌دهد و آیدی واقعی باید در Theme Studio توسط ادمین تنظیم شود (§7).
  6. دانلودر/ویس: روی سرور باید ``pip install yt-dlp SpeechRecognition
     gTTS`` نصب باشد؛ در غیر این صورت تابع‌ها پیام فارسی «نصب نیست»
     می‌دهند و بقیه ماژول سالم می‌ماند.
  7. ترجمه: بدون کلید API و با اندپوینت رایگان Google کار می‌کند؛ اگر
     گوگل در دسترس نباشد (فیلتر/قطع اینترنت)، خطای فارسی می‌دهد.
"""

import base64
import hashlib
import hmac
import json
import math
import os
import random
import re
import secrets
import shutil
import sqlite3
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

__all__ = [
    "ensure_phase2_tables",
    "translate_text", "SUPPORTED_TRANSLATE_LANGS",
    "transcribe_voice_file", "text_to_voice",
    "download_media",
    "fancy_text", "FANCY_STYLES",
    "set_afk", "clear_afk", "get_afk", "afk_reply_text",
    "add_auto_reply", "list_auto_replies", "delete_auto_reply", "match_auto_reply",
    "set_secretary_settings", "get_secretary_settings", "secretary_reply",
    "set_group_settings", "get_group_settings", "is_spam_text", "spam_reason",
    "add_forward_rule", "list_forward_rules", "delete_forward_rule", "match_forward_rules",
    "add_reminder", "due_reminders", "delete_reminder", "mark_reminder_done", "list_reminders",
    "create_giveaway", "enter_giveaway", "draw_giveaway", "list_giveaways",
    "spin_wheel", "get_streak", "WHEEL_PRIZES",
    "create_discount", "validate_discount", "use_discount",
    "set_reseller_parent", "reseller_level", "reseller_downline",
    "weekly_report",
    "backup_database",
    "generate_secret", "totp_uri", "verify_totp",
    "enable_2fa", "disable_2fa", "verify_user_2fa", "is_2fa_enabled",
    "list_sessions",
    "add_xp", "get_xp", "leaderboard", "xp_history",
    "add_friend", "remove_friend", "list_friends",
    "add_enemy", "remove_enemy", "list_enemies",
    "set_enemy_reply", "get_enemy_reply", "enemy_allowed", "NEUTRAL_ENEMY_REPLIES",
    "record_stat", "get_stats", "tag_user", "list_tags", "untag",
    "add_keyword", "list_keywords", "delete_keyword", "check_keywords",
    "PREMIUM_EMOJI", "premium_emoji",
    "PHASE2_FEATURES", "register_phase2_commands", "dispatch_phase2_command",
]

# ─── ابزارهای پایه ───────────────────────────────────────────────────

_MISSING_OPTIONAL = "این قابلیت روی سرور نصب نیست؛ لطفاً به ادمین بگویید آن را نصب کند."


def _connect(db_path):
    """اتصال sqlite3 با همان سبک miniapp_api.py (row_factory=Row)."""
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _today_str():
    return time.strftime("%Y-%m-%d", time.localtime())


def _ts_to_iso(ts):
    """Epoch (ثانیه) → رشته ISO UTC؛ اگر ts خالی/نامعتبر بود None."""
    if ts is None:
        return None
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(ts)))
    except (TypeError, ValueError, OverflowError):
        return None


def _iso_to_ts(value):
    """رشته ISO یا عدد → epoch؛ اگر نشد None. (برای expires_at قدیمی)."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return time.mktime(time.strptime(text, fmt)) - time.timezone
        except ValueError:
            continue
    return None


def _row_dict(row):
    return dict(row) if row is not None else None


# ─── ساخت جدول‌ها ────────────────────────────────────────────────────

def ensure_phase2_tables(db_path):
    """ساختن همه جدول‌های فاز ۲ (اگر نباشند). امن برای صدا زدن مکرر.

    جدول‌های discount_codes / auto_replies / keyword_alerts با همان
    اسکمای موجود در core.py و miniapp_api.py ساخته می‌شوند تا با دیتای
    فعلی تداخل نکنند؛ بقیه جدول‌ها جدیدند.
    """
    with _connect(db_path) as conn:
        # reuse: discount_codes — دقیقاً اسکمای core.py (v2.8.12)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS discount_codes ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  code TEXT UNIQUE NOT NULL,"
            "  percent INTEGER NOT NULL CHECK(percent > 0 AND percent <= 100),"
            "  max_uses INTEGER NOT NULL DEFAULT 1,"
            "  used_count INTEGER NOT NULL DEFAULT 0,"
            "  expires_at TEXT,"
            "  created_by INTEGER NOT NULL,"
            "  created_at TEXT NOT NULL,"
            "  is_active INTEGER NOT NULL DEFAULT 1"
            ")"
        )
        # reuse: auto_replies — دقیقاً اسکمای core.py (v2.9.9)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS auto_replies ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  tag TEXT NOT NULL,"
            "  keyword TEXT NOT NULL,"
            "  reply TEXT NOT NULL,"
            "  is_active INTEGER DEFAULT 1,"
            "  created_at TEXT NOT NULL"
            ")"
        )
        # reuse: keyword_alerts — دقیقاً اسکمای miniapp_api.py (§16)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS keyword_alerts ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  keyword TEXT NOT NULL,"
            "  created_at TEXT,"
            "  UNIQUE(user_id, keyword)"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS afk_status ("
            "  user_id INTEGER PRIMARY KEY,"
            "  message TEXT,"
            "  until_ts REAL,"
            "  set_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS secretary_settings ("
            "  user_id INTEGER PRIMARY KEY,"
            "  enabled INTEGER NOT NULL DEFAULT 0,"
            "  work_start TEXT NOT NULL DEFAULT '09:00',"
            "  work_end TEXT NOT NULL DEFAULT '18:00',"
            "  default_reply TEXT NOT NULL DEFAULT '',"
            "  updated_at TEXT"
            ")"
        )
        _sec_cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(secretary_settings)")}
        if "welcome_message" not in _sec_cols:
            conn.execute(
                "ALTER TABLE secretary_settings"
                " ADD COLUMN welcome_message TEXT NOT NULL DEFAULT ''")
        if "enabled_until" not in _sec_cols:
            conn.execute(
                "ALTER TABLE secretary_settings"
                " ADD COLUMN enabled_until REAL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS group_settings ("
            "  chat_id INTEGER PRIMARY KEY,"
            "  anti_spam INTEGER NOT NULL DEFAULT 0,"
            "  welcome_text TEXT,"
            "  slow_mode INTEGER NOT NULL DEFAULT 0,"
            "  updated_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS forward_rules ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  from_chat INTEGER NOT NULL,"
            "  to_chat INTEGER NOT NULL,"
            "  keywords TEXT NOT NULL DEFAULT '',"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS reminders ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  text TEXT NOT NULL,"
            "  remind_ts REAL NOT NULL,"
            "  done INTEGER NOT NULL DEFAULT 0,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS giveaways ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  title TEXT NOT NULL,"
            "  prize TEXT NOT NULL,"
            "  ends_ts REAL,"
            "  drawn INTEGER NOT NULL DEFAULT 0,"
            "  winner_id INTEGER,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS giveaway_entries ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  giveaway_id INTEGER NOT NULL,"
            "  user_id INTEGER NOT NULL,"
            "  created_at TEXT,"
            "  UNIQUE(giveaway_id, user_id)"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS wheel_spins ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  prize TEXT NOT NULL,"
            "  kind TEXT NOT NULL,"
            "  value INTEGER NOT NULL DEFAULT 0,"
            "  spin_date TEXT NOT NULL,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS daily_streaks ("
            "  user_id INTEGER PRIMARY KEY,"
            "  streak INTEGER NOT NULL DEFAULT 0,"
            "  last_date TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS reseller_tree ("
            "  user_id INTEGER PRIMARY KEY,"
            "  parent_id INTEGER,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_2fa ("
            "  user_id INTEGER PRIMARY KEY,"
            "  secret TEXT NOT NULL,"
            "  enabled INTEGER NOT NULL DEFAULT 0,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS xp_users ("
            "  user_id INTEGER PRIMARY KEY,"
            "  xp INTEGER NOT NULL DEFAULT 0,"
            "  updated_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS xp_history ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  amount INTEGER NOT NULL,"
            "  reason TEXT,"
            "  created_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS friends ("
            "  user_id INTEGER NOT NULL,"
            "  friend_id INTEGER NOT NULL,"
            "  name TEXT,"
            "  username TEXT,"
            "  added_at TEXT,"
            "  UNIQUE(user_id, friend_id)"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS enemies ("
            "  user_id INTEGER NOT NULL,"
            "  enemy_id INTEGER NOT NULL,"
            "  added_at TEXT,"
            "  UNIQUE(user_id, enemy_id)"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS enemy_replies ("
            "  user_id INTEGER PRIMARY KEY,"
            "  reply TEXT NOT NULL,"
            "  updated_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS enemy_hits ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  chat_id INTEGER NOT NULL,"
            "  ts REAL NOT NULL"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_stats ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  kind TEXT NOT NULL,"
            "  value INTEGER NOT NULL DEFAULT 1,"
            "  recorded_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_tags ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  target_id INTEGER NOT NULL,"
            "  tag TEXT NOT NULL,"
            "  created_at TEXT,"
            "  UNIQUE(user_id, target_id, tag)"
            ")"
        )


# ─── ۱. ترجمه ────────────────────────────────────────────────────────

SUPPORTED_TRANSLATE_LANGS = {
    "fa": "فارسی", "ps": "پشتو", "en": "انگلیسی", "ar": "عربی",
    "tr": "ترکی", "ur": "اردو", "ru": "روسی", "de": "آلمانی",
    "fr": "فرانسوی", "es": "اسپانیایی", "it": "ایتالیایی",
    "pt": "پرتغالی", "nl": "هلندی", "hi": "هندی", "bn": "بنگالی",
    "zh-CN": "چینی", "ja": "ژاپنی", "ko": "کره‌ای", "id": "اندونزیایی",
    "ms": "مالایی", "th": "تایلندی", "vi": "ویتنامی", "uk": "اوکراینی",
    "pl": "لهستانی", "sv": "سوئدی", "da": "دانمارکی", "no": "نروژی",
    "fi": "فنلاندی", "cs": "چکی", "el": "یونانی", "he": "عبری",
    "az": "آذربایجانی", "kk": "قزاقی", "uz": "ازبکی", "tg": "تاجیکی",
    "ku": "کردی", "am": "امهری", "sw": "سواحیلی", "fil": "فیلیپینی",
    "ro": "رومانیایی", "hu": "مجاری", "bg": "بلغاری", "sr": "صربی",
    "hr": "کرواتی", "sk": "اسلواکی", "lt": "لیتوانیایی", "lv": "لتونیایی",
    "et": "استونیایی", "ka": "گرجی", "hy": "ارمنی", "mn": "مغولی",
    "ne": "نپالی", "si": "سینهالی", "ta": "تامیلی", "te": "تلوگو",
    "ml": "مالایالام", "mr": "مراتی", "gu": "گجراتی", "pa": "پنجابی",
}
TRANSLATE_LANG_EN = {
    "fa": "Persian", "ps": "Pashto", "en": "English", "ar": "Arabic",
    "tr": "Turkish", "ur": "Urdu", "ru": "Russian", "de": "German",
    "fr": "French", "es": "Spanish", "it": "Italian", "pt": "Portuguese",
    "nl": "Dutch", "hi": "Hindi", "bn": "Bengali", "zh-CN": "Chinese",
    "ja": "Japanese", "ko": "Korean", "id": "Indonesian", "ms": "Malay",
    "th": "Thai", "vi": "Vietnamese", "uk": "Ukrainian", "pl": "Polish",
    "sv": "Swedish", "da": "Danish", "no": "Norwegian", "fi": "Finnish",
    "cs": "Czech", "el": "Greek", "he": "Hebrew", "az": "Azerbaijani",
    "kk": "Kazakh", "uz": "Uzbek", "tg": "Tajik", "ku": "Kurdish",
    "am": "Amharic", "sw": "Swahili", "fil": "Filipino", "ro": "Romanian",
    "hu": "Hungarian", "bg": "Bulgarian", "sr": "Serbian", "hr": "Croatian",
    "sk": "Slovak", "lt": "Lithuanian", "lv": "Latvian", "et": "Estonian",
    "ka": "Georgian", "hy": "Armenian", "mn": "Mongolian", "ne": "Nepali",
    "si": "Sinhala", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam",
    "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi",
}
_TRANSLATE_ALIASES = {"دری": "fa", "پشتون": "ps", "english": "en",
                      "farsi": "fa", "persian": "fa", "pashto": "ps",
                      "arabic": "ar", "turkish": "tr", "zh": "zh-CN",
                      "چینی ساده": "zh-CN"}


def resolve_translate_lang(value):
    """نام فارسی/انگلیسی یا کد زبان → کد canonical یا None."""
    if not value:
        return None
    key = str(value).strip()
    if key in SUPPORTED_TRANSLATE_LANGS:
        return key
    low = key.lower()
    for code in SUPPORTED_TRANSLATE_LANGS:
        if code.lower() == low:
            return code
    if low in _TRANSLATE_ALIASES:
        return _TRANSLATE_ALIASES[low]
    for code, fa_name in SUPPORTED_TRANSLATE_LANGS.items():
        if key == fa_name or low == TRANSLATE_LANG_EN[code].lower():
            return code
    return None


def search_translate_langs(query=""):
    """جستجوی زبان با اسم فارسی/انگلیسی/کد — [{code,name_fa,name_en}]."""
    q = str(query or "").strip().lower()
    out = []
    for code, fa_name in SUPPORTED_TRANSLATE_LANGS.items():
        en_name = TRANSLATE_LANG_EN[code]
        if not q or q in fa_name or q in en_name.lower() or q == code.lower():
            out.append({"code": code, "name_fa": fa_name, "name_en": en_name})
    return out

_TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"


def translate_text(text, target_lang="en", source_lang="auto"):
    """ترجمه متن با اندپوینت رایگان Google (بدون کلید API).

    زبان مقصد از SUPPORTED_TRANSLATE_LANGS (نام فارسی/انگلیسی هم قبول
    است). در صورت قطع اینترنت یا خطای گوگل،
    RuntimeError با پیام فارسی واضح پرتاب می‌شود (نه رشته خالی).
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("متن ترجمه خالی است.")
    target_lang = resolve_translate_lang(target_lang or "en")
    if not target_lang:
        raise ValueError(
            "زبان مقصد پشتیبانی نمی‌شود — اسم زبان یا کدش را بنویس، "
            "مثل انگلیسی / en / پشتو / ps."
        )
    params = {
        "client": "gtx",
        "sl": source_lang or "auto",
        "tl": target_lang,
        "dt": "t",
        "q": text,
    }
    url = _TRANSLATE_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "CiaNet-Self/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"خطا در ترجمه: دسترسی به سرویس ترجمه ممکن نشد ({exc}).")
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"خطا در ترجمه: پاسخ سرویس ترجمه خوانا نبود ({exc}).")
    try:
        parts = [seg[0] for seg in payload[0] if seg and seg[0]]
    except (TypeError, IndexError, KeyError) as exc:
        raise RuntimeError(f"خطا در ترجمه: پاسخ سرویس ترجمه ناقص بود ({exc}).")
    result = "".join(parts).strip()
    if not result:
        raise RuntimeError("خطا در ترجمه: ترجمه‌ای برگردانده نشد.")
    return result


# ─── ۲. ویس به متن / متن به ویس ───────────────────────────────────────

def transcribe_voice_file(path, lang="fa-IR"):
    """ویس به متن با SpeechRecognition + Google Web Speech API.

    ``path`` مسیر فایل صوتی (wav/ogg/mp3 و…). اگر کتابخانه نصب نباشد
    RuntimeError فارسی واضح می‌دهد. نیاز به اینترنت دارد.
    """
    try:
        import speech_recognition as sr
    except ImportError:
        raise RuntimeError(
            "تبدیل ویس به متن در دسترس نیست: کتابخانه SpeechRecognition نصب نیست. "
            + _MISSING_OPTIONAL
        )
    if not path or not os.path.exists(str(path)):
        raise ValueError("فایل صوتی پیدا نشد.")
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(str(path)) as source:
            audio = recognizer.record(source)
        return recognizer.recognize_google(audio, language=lang or "fa-IR")
    except sr.UnknownValueError:
        raise RuntimeError("صدای داخل فایل قابل تشخیص نبود؛ لطفاً واضح‌تر صحبت کنید.")
    except sr.RequestError as exc:
        raise RuntimeError(f"خطا در تبدیل ویس به متن: سرویس تشخیص صدا در دسترس نیست ({exc}).")


def text_to_voice(text, lang="fa", out_path=None):
    """متن به ویس با gTTS. خروجی فایل mp3 است و مسیر آن برگردانده می‌شود."""
    try:
        from gtts import gTTS
    except ImportError:
        raise RuntimeError(
            "تبدیل متن به ویس در دسترس نیست: کتابخانه gTTS نصب نیست. "
            + _MISSING_OPTIONAL
        )
    text = (text or "").strip()
    if not text:
        raise ValueError("متن برای تبدیل به ویس خالی است.")
    lang = (lang or "fa").strip().lower()
    if lang not in ("fa", "en", "ar", "tr"):
        lang = "fa"
    if out_path is None:
        out_path = os.path.join(
            "/tmp", f"cianet_tts_{int(time.time())}_{secrets.token_hex(4)}.mp3"
        )
    try:
        gTTS(text=text, lang=lang).save(str(out_path))
    except Exception as exc:
        raise RuntimeError(f"خطا در تبدیل متن به ویس: {exc}")
    return str(out_path)


# ─── ۳. دانلودر ──────────────────────────────────────────────────────

def download_media(url, out_dir="downloads", progress_callback=None,
                   max_bytes=200 * 1024 * 1024):
    """دانلود واقعی یوتیوب/اینستاگرام/تیک‌تاک با yt-dlp.

    ویدیوی قابل‌پخش حداکثر ۷۲۰p و زیر سقف حجم ترجیح داده می‌شود تا
    داخل ربات ارسال شود. progress_callback(درصد) اختیاری است.
    """
    try:
        import yt_dlp
    except ImportError:
        raise RuntimeError(
            "دانلودر در دسترس نیست: کتابخانه yt-dlp نصب نیست. " + _MISSING_OPTIONAL
        )
    url = (url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("لینک معتبر نیست؛ فقط لینک‌های http/https قبول می‌شوند.")
    host = (parsed.hostname or "").lower()
    if host in ("localhost",) or host.endswith(".local"):
        raise ValueError("این لینک قابل دانلود نیست.")
    try:
        import ipaddress
        if ipaddress.ip_address(host).is_private:
            raise ValueError("این لینک قابل دانلود نیست.")
    except ValueError as exc:
        if "قابل دانلود" in str(exc):
            raise
    os.makedirs(str(out_dir), exist_ok=True)
    before = {str(p) for p in Path(str(out_dir)).rglob("*") if p.is_file()}

    def _hook(d):
        if progress_callback and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            try:
                if total:
                    progress_callback(min(100.0, done * 100.0 / total),
                                      done)
                else:
                    # کل نامعلوم: درصد None + بایت دانلودشده تا
                    # مصرف‌کننده نوار چرخان + MB نشان دهد.
                    progress_callback(None, done)
            except TypeError:
                # callback قدیمی تک‌آرگومانی
                try:
                    progress_callback(
                        min(100.0, done * 100.0 / total) if total else None)
                except Exception:
                    pass
            except Exception:
                pass

    mb = max(1, int(max_bytes) // 1048576)
    opts = {
        "outtmpl": os.path.join(str(out_dir), "%(title).80s-%(id)s.%(ext)s"),
        "format": (
            f"best[height<=720][filesize<{mb}M][ext=mp4]/"
            f"best[height<=720][filesize<{mb}M]/"
            f"bestvideo[height<=720][filesize<{mb}M]+bestaudio/"
            f"best[filesize<{mb}M]/best"
        ),
        "merge_output_format": "mp4",
        "max_filesize": int(max_bytes),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "progress_hooks": [_hook],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        raise RuntimeError(f"خطا در دانلود: {exc}")
    after = {str(p) for p in Path(str(out_dir)).rglob("*") if p.is_file()}
    new_files = sorted(
        f for f in (after - before)
        if not f.endswith((".part", ".ytdl", ".temp")))
    if not new_files:
        raise RuntimeError(
            "دانلود انجام نشد یا حجم ویدیو از سقف مجاز بیشتر است؛ "
            "لینک کوتاه‌تر/کم‌حجم‌تر بفرست.")
    return new_files


# ─── ۴. فونت‌ساز ─────────────────────────────────────────────────────

def _shift_map(start, chars):
    return {c: chr(start + i) for i, c in enumerate(chars)}


_ASCII_LOWER = "abcdefghijklmnopqrstuvwxyz"
_ASCII_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_DIGITS = "0123456789"

_FANCY_MAPS = {
    # bold serif (Mathematical Bold)
    "bold": {
        **_shift_map(0x1D41A, _ASCII_LOWER),
        **_shift_map(0x1D400, _ASCII_UPPER),
        **_shift_map(0x1D7CE, _DIGITS),
    },
    # monospace (Mathematical Monospace)
    "mono": {
        **_shift_map(0x1D68A, _ASCII_LOWER),
        **_shift_map(0x1D670, _ASCII_UPPER),
        **_shift_map(0x1D7F6, _DIGITS),
    },
    # circled
    "circled": {
        **{c: chr(0x24D0 + i) for i, c in enumerate(_ASCII_LOWER)},
        **{c: chr(0x24B6 + i) for i, c in enumerate(_ASCII_UPPER)},
        **{c: chr(0x2460 + int(c) - 1) if c != "0" else "⓪" for c in _DIGITS},
    },
    # small caps
    "smallcaps": {
        "a": "ᴀ", "b": "ʙ", "c": "ᴄ", "d": "ᴅ", "e": "ᴇ", "f": "ꜰ",
        "g": "ɢ", "h": "ʜ", "i": "ɪ", "j": "ᴊ", "k": "ᴋ", "l": "ʟ",
        "m": "ᴍ", "n": "ɴ", "o": "ᴏ", "p": "ᴘ", "q": "ǫ", "r": "ʀ",
        "s": "ꜱ", "t": "ᴛ", "u": "ᴜ", "v": "ᴠ", "w": "ᴡ", "x": "x",
        "y": "ʏ", "z": "ᴢ",
        "A": "ᴀ", "B": "ʙ", "C": "ᴄ", "D": "ᴅ", "E": "ᴇ", "F": "ꜰ",
        "G": "ɢ", "H": "ʜ", "I": "ɪ", "J": "ᴊ", "K": "ᴋ", "L": "ʟ",
        "M": "ᴍ", "N": "ɴ", "O": "ᴏ", "P": "ᴘ", "Q": "ǫ", "R": "ʀ",
        "S": "ꜱ", "T": "ᴛ", "U": "ᴜ", "V": "ᴠ", "W": "ᴡ", "X": "x",
        "Y": "ʏ", "Z": "ᴢ",
    },
    # Persian digits (اعداد فارسی)
    "persian_digits": {c: p for c, p in zip(_DIGITS, "۰۱۲۳۴۵۶۷۸۹")},
    # fullwidth
    "fullwidth": {
        **{c: chr(0xFF41 + i) for i, c in enumerate(_ASCII_LOWER)},
        **{c: chr(0xFF21 + i) for i, c in enumerate(_ASCII_UPPER)},
        **{c: chr(0xFF10 + int(c)) for c in _DIGITS},
    },
}

FANCY_STYLES = {
    "bold": "بولد",
    "mono": "مونو (تک‌فاصله)",
    "circled": "دایره‌ای",
    "smallcaps": "حروف کوچک تزئینی",
    "persian_digits": "اعداد فارسی",
    "fullwidth": "پهن",
}


def fancy_text(text, style="bold"):
    """فونت‌ساز با نگاشت خالص کاراکتر (بدون وابستگی).

    کاراکترهای ناشناخته (مثلاً حروف فارسی در سبک‌های لاتین) بدون تغییر
    می‌مانند. سبک نامعتبر → ValueError با لیست سبک‌های مجاز.
    """
    if style not in _FANCY_MAPS:
        raise ValueError(
            "سبک فونت نامعتبر است. سبک‌های مجاز: " + "، ".join(sorted(FANCY_STYLES))
        )
    mapping = _FANCY_MAPS[style]
    return "".join(mapping.get(ch, ch) for ch in (text or ""))

# ─── ۵. AFK هوشمند ──────────────────────────────────────────────────

def _reset_offline_counter(db_path, user_id):
    """شروع/پایان AFK شمارنده پاسخ آفلاین را از اول می‌کند."""
    try:
        from cianet import user_features as _uf
        _uf.offline_reset_hits(db_path, int(user_id))
    except Exception:
        pass


def set_afk(db_path, user_id, message=None, until_ts=None):
    """فعال کردن حالت AFK (غایب). until_ts خالی یعنی تا اطلاع ثانوی."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO afk_status (user_id, message, until_ts, set_at)"
            " VALUES (?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " message = excluded.message,"
            " until_ts = excluded.until_ts, set_at = excluded.set_at",
            (int(user_id), (message or "").strip() or None,
             float(until_ts) if until_ts is not None else None, _now_iso()),
        )
    _reset_offline_counter(db_path, user_id)
    return get_afk(db_path, user_id)


def clear_afk(db_path, user_id):
    """خاموش کردن AFK. True یعنی AFK فعال بود و خاموش شد."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM afk_status WHERE user_id = ?", (int(user_id),))
        done = cur.rowcount > 0
    if done:
        _reset_offline_counter(db_path, user_id)
    return done


def get_afk(db_path, user_id):
    """وضعیت AFK کاربر یا None. AFK منقضی‌شده خودکار پاک و None می‌شود."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT user_id, message, until_ts, set_at FROM afk_status"
                " WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return None
    if not row:
        return None
    d = _row_dict(row)
    if d.get("until_ts") is not None and float(d["until_ts"]) < time.time():
        clear_afk(db_path, user_id)
        return None
    return d


def afk_reply_text(db_path, user_id):
    """متن پاسخ خودکار AFK یا None (اگر AFK نباشد / منقضی شده باشد)."""
    status = get_afk(db_path, user_id)
    if not status:
        return None
    msg = status.get("message") or "در حال حاضر در دسترس نیستم."
    if status.get("until_ts"):
        when = time.strftime("%H:%M", time.localtime(float(status["until_ts"])))
        return f"⏰ من فعلاً غایبم ({msg}) — تا ساعت {when} برمی‌گردم."
    return f"⏰ من فعلاً غایبم ({msg})."


# ─── ۶. پاسخ خودکار ساده (بدون AI) + منشی خودکار ───────────────────

def add_auto_reply(db_path, user_id, keyword, reply, tag="default"):
    """افزودن پاسخ خودکار کلیدواژه‌ای. جدول auto_replies همان core.py است."""
    keyword = (keyword or "").strip()
    reply = (reply or "").strip()
    if not keyword or not reply:
        raise ValueError("کلیدواژه و متن پاسخ هر دو لازم‌اند.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO auto_replies (user_id, tag, keyword, reply, is_active, created_at)"
            " VALUES (?, ?, ?, ?, 1, ?)",
            (int(user_id), tag or "default", keyword, reply, _now_iso()),
        )
        return cur.lastrowid


def list_auto_replies(db_path, user_id):
    """لیست پاسخ‌های خودکار فعال کاربر."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT id, tag, keyword, reply, created_at FROM auto_replies"
                " WHERE user_id = ? AND is_active = 1 ORDER BY id",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


def delete_auto_reply(db_path, user_id, reply_id):
    """حذف پاسخ خودکار (غیرفعال کردن). True یعنی چیزی حذف شد."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE auto_replies SET is_active = 0 WHERE id = ? AND user_id = ?",
            (int(reply_id), int(user_id)),
        )
        return cur.rowcount > 0


def match_auto_reply(db_path, user_id, text):
    """اولین پاسخ خودکار که کلیدواژه‌اش در متن باشد (طولانی‌ترین کلیدواژه اول)."""
    if not text:
        return None
    haystack = str(text).casefold()
    best = None
    for item in list_auto_replies(db_path, user_id):
        kw = (item.get("keyword") or "").strip().casefold()
        if kw and kw in haystack:
            if best is None or len(kw) > len(best["keyword"]):
                best = item
    return best["reply"] if best else None


def set_secretary_settings(db_path, user_id, enabled, work_start="09:00",
                           work_end="18:00", default_reply="",
                           welcome_message=None, enabled_until='keep'):
    """تنظیمات منشی: ساعت کاری + متن خوش‌آمد + پاسخ خارج از ساعت کاری.

    welcome_message=None یعنی متن خوش‌آمد قبلی دست نخورد؛ رشته خالی
    یعنی حذف متن خوش‌آمد. هر دو متن را خود کاربر می‌نویسد/ویرایش/حذف
    می‌کند (مینی‌اپ، پنل، دستور .منشی)."""
    for value in (work_start, work_end):
        if not re.fullmatch(r"\d{2}:\d{2}", value or ""):
            raise ValueError("ساعت کاری باید به شکل HH:MM باشد (مثلاً 09:00).")
    ensure_phase2_tables(db_path)
    if enabled_until == 'keep':
        enabled_until = get_secretary_settings(
            db_path, user_id).get("enabled_until")
    if not enabled:
        enabled_until = None
    if welcome_message is None:
        welcome_message = get_secretary_settings(
            db_path, user_id).get("welcome_message") or ""
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO secretary_settings"
            " (user_id, enabled, work_start, work_end, default_reply,"
            "  welcome_message, enabled_until, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " enabled = excluded.enabled, work_start = excluded.work_start,"
            " work_end = excluded.work_end, default_reply = excluded.default_reply,"
            " welcome_message = excluded.welcome_message,"
            " enabled_until = excluded.enabled_until,"
            " updated_at = excluded.updated_at",
            (int(user_id), 1 if enabled else 0, work_start, work_end,
             default_reply or "", welcome_message or "", enabled_until,
             _now_iso()),
        )
    return get_secretary_settings(db_path, user_id)


def get_secretary_settings(db_path, user_id):
    """تنظیمات منشی کاربر (پیش‌فرض: خاموش، 09:00 تا 18:00)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT user_id, enabled, work_start, work_end, default_reply,"
                " welcome_message, enabled_until FROM secretary_settings"
                " WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        row = None
    if not row:
        return {"user_id": int(user_id), "enabled": False,
                "work_start": "09:00", "work_end": "18:00",
                "default_reply": "", "welcome_message": "",
                "enabled_until": None, "remaining_seconds": None}
    d = _row_dict(row)
    d["enabled"] = bool(d.get("enabled"))
    until = d.get("enabled_until")
    if d["enabled"] and until and float(until) <= time.time():
        # مدت ۱ تا ۱۲ ساعته تمام شد: خودش خاموش می‌شود (lazy auto-off)
        try:
            with _connect(db_path) as conn:
                conn.execute(
                    "UPDATE secretary_settings SET enabled=0,"
                    " enabled_until=NULL WHERE user_id=?", (int(user_id),))
        except Exception:
            pass
        d["enabled"] = False
        d["enabled_until"] = None
        until = None
    d["remaining_seconds"] = (
        max(0, int(float(until) - time.time()))
        if d["enabled"] and until else None)
    return d


def set_secretary_duration(db_path, user_id, hours):
    """منشی ۱ تا ۱۲ ساعت روشن بماند، بعد خودش خاموش شود.
    hours=0/None یعنی بدون محدودیت (رفتار قبلی: خارج ساعت کاری)."""
    cur = get_secretary_settings(db_path, user_id)
    if hours in (None, 0, "0"):
        return set_secretary_settings(
            db_path, user_id, True, cur["work_start"], cur["work_end"],
            cur.get("default_reply") or "",
            welcome_message=cur.get("welcome_message") or "",
            enabled_until=None)
    h = int(hours)
    if h < 1 or h > 12:
        raise ValueError("مدت منشی باید بین 1 تا 12 ساعت باشد.")
    return set_secretary_settings(
        db_path, user_id, True, cur["work_start"], cur["work_end"],
        cur.get("default_reply") or "",
        welcome_message=cur.get("welcome_message") or "",
        enabled_until=time.time() + h * 3600)


def _in_work_hours(start, end, now_hhmm=None):
    now_hhmm = now_hhmm or time.strftime("%H:%M", time.localtime())
    if start <= end:
        return start <= now_hhmm < end
    return now_hhmm >= start or now_hhmm < end  # شیفت شبانه


def secretary_reply(db_path, user_id, text, sender_name=None):
    """پاسخ منشی: داخل ساعت کاری → None (صاحب اکانت خودش جواب می‌دهد)؛
    خارج از ساعت کاری → اول پاسخ خودکار کلیدواژه‌ای، بعد پاسخ پیش‌فرض.
    ``{name}`` در متن پاسخ با نام فرستنده جایگزین می‌شود."""
    settings = get_secretary_settings(db_path, user_id)
    if not settings.get("enabled"):
        return None
    if not settings.get("enabled_until") and _in_work_hours(
            settings["work_start"], settings["work_end"]):
        return None
    reply = match_auto_reply(db_path, user_id, text)
    if reply is None:
        away = settings.get("default_reply") or ""
        welcome = settings.get("welcome_message") or ""
        if welcome and away:
            reply = welcome + "\n" + away
        elif welcome or away:
            reply = welcome or away
        else:
            reply = ("سلام {name} عزیز 👋 پیام شما دریافت شد؛ "
                     "به‌زودی پاسخ می‌دهم.")
    return reply.replace("{name}", sender_name or "دوست")


# ─── ۷. مدیریت گروه: ضداسپم ─────────────────────────────────────────

def set_group_settings(db_path, chat_id, anti_spam=None, welcome_text=None,
                       slow_mode=None):
    """تنظیمات گروه؛ فقط فیلدهای داده‌شده تغییر می‌کنند."""
    ensure_phase2_tables(db_path)
    current = get_group_settings(db_path, chat_id)
    anti_spam = current["anti_spam"] if anti_spam is None else bool(anti_spam)
    welcome_text = current["welcome_text"] if welcome_text is None else welcome_text
    slow_mode = current["slow_mode"] if slow_mode is None else int(slow_mode)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO group_settings (chat_id, anti_spam, welcome_text, slow_mode, updated_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(chat_id) DO UPDATE SET"
            " anti_spam = excluded.anti_spam,"
            " welcome_text = excluded.welcome_text,"
            " slow_mode = excluded.slow_mode, updated_at = excluded.updated_at",
            (int(chat_id), 1 if anti_spam else 0, welcome_text, slow_mode, _now_iso()),
        )
    return get_group_settings(db_path, chat_id)


def get_group_settings(db_path, chat_id):
    """تنظیمات گروه (پیش‌فرض: ضداسپم خاموش، بدون خوش‌آمد، slow mode صفر)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT chat_id, anti_spam, welcome_text, slow_mode"
                " FROM group_settings WHERE chat_id = ?",
                (int(chat_id),),
            ).fetchone()
    except Exception:
        row = None
    if not row:
        return {"chat_id": int(chat_id), "anti_spam": False,
                "welcome_text": None, "slow_mode": 0}
    d = _row_dict(row)
    d["anti_spam"] = bool(d.get("anti_spam"))
    return d


def spam_reason(text):
    """دلیل اسپم بودن متن یا None. خنثی و بدون فحش؛ فقط الگوهای فنی."""
    text = text or ""
    if not text.strip():
        return None
    links = len(re.findall(r"https?://|www\.|t\.me/", text, re.IGNORECASE))
    if links >= 3:
        return "تعداد لینک‌ها زیاد است (۳ لینک یا بیشتر)."
    if len(text) > 4000:
        return "پیام بیش از حد طولانی است."
    if re.search(r"(.)\1{7,}", text):
        return "تکرار بیش از حد یک کاراکتر."
    words = re.findall(r"\S+", text)
    if len(words) >= 20:
        from collections import Counter
        word, count = Counter(w.casefold() for w in words).most_common(1)[0]
        if count >= 10:
            return f"تکرار بیش از حد کلمه «{word}»."
    letters = [c for c in text if c.isalpha()]
    if len(letters) >= 30:
        upper = sum(1 for c in letters if c.isupper())
        if upper / len(letters) > 0.75:
            return "حروف بزرگ (کپس) بیش از حد زیاد است."
    return None


def is_spam_text(text):
    """آیا متن اسپم است؟ (هیوریستیک خنثی — برای جزئیات spam_reason را ببینید)."""
    return spam_reason(text) is not None


# ─── ۸. فوروارد خودکار ──────────────────────────────────────────────

def add_forward_rule(db_path, user_id, from_chat, to_chat, keywords=None):
    """قانون فوروارد: پیام‌های from_chat که شامل یکی از keywords باشند
    به to_chat می‌روند. keywords خالی یعنی همه پیام‌ها."""
    ensure_phase2_tables(db_path)
    kw_text = ",".join(k.strip() for k in (keywords or []) if k and k.strip())
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO forward_rules (user_id, from_chat, to_chat, keywords, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (int(user_id), int(from_chat), int(to_chat), kw_text, _now_iso()),
        )
        return cur.lastrowid


def list_forward_rules(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT id, from_chat, to_chat, keywords, created_at"
                " FROM forward_rules WHERE user_id = ? ORDER BY id",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    out = []
    for r in rows:
        d = _row_dict(r)
        d["keywords"] = [k for k in (d.get("keywords") or "").split(",") if k]
        out.append(d)
    return out


def delete_forward_rule(db_path, user_id, rule_id):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM forward_rules WHERE id = ? AND user_id = ?",
            (int(rule_id), int(user_id)),
        )
        return cur.rowcount > 0


def match_forward_rules(db_path, user_id, chat_id, text):
    """لیست to_chatهایی که پیام (chat_id, text) با قانون‌شان می‌خواند."""
    haystack = (text or "").casefold()
    matched = []
    for rule in list_forward_rules(db_path, user_id):
        if int(rule["from_chat"]) != int(chat_id):
            continue
        kws = rule.get("keywords") or []
        if not kws or any(k.casefold() in haystack for k in kws):
            matched.append(int(rule["to_chat"]))
    return matched


# ─── ۹. یادآور ──────────────────────────────────────────────────────

def add_reminder(db_path, user_id, text, remind_ts):
    """یادآور جدید. remind_ts زمان epoch (ثانیه) است."""
    text = (text or "").strip()
    if not text:
        raise ValueError("متن یادآور خالی است.")
    if float(remind_ts) <= time.time():
        raise ValueError("زمان یادآور باید در آینده باشد.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO reminders (user_id, text, remind_ts, done, created_at)"
            " VALUES (?, ?, ?, 0, ?)",
            (int(user_id), text, float(remind_ts), _now_iso()),
        )
        return cur.lastrowid


def due_reminders(db_path, now_ts=None):
    """یادآورهای سررسیده و هنوز ارسال‌نشده. (ارسال با والد است؛ این تابع
    فقط لیست می‌دهد — علامت‌گذاری با mark_reminder_done انجام می‌شود.)"""
    now_ts = float(now_ts) if now_ts is not None else time.time()
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT id, user_id, text, remind_ts, created_at FROM reminders"
                " WHERE done = 0 AND remind_ts <= ? ORDER BY remind_ts",
                (now_ts,),
            ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


def list_reminders(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT id, text, remind_ts, done, created_at FROM reminders"
                " WHERE user_id = ? ORDER BY remind_ts",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    out = []
    for r in rows:
        d = _row_dict(r)
        d["done"] = bool(d.get("done"))
        out.append(d)
    return out


def mark_reminder_done(db_path, reminder_id):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE reminders SET done = 1 WHERE id = ?", (int(reminder_id),)
        )
        return cur.rowcount > 0


def delete_reminder(db_path, user_id, reminder_id):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM reminders WHERE id = ? AND user_id = ?",
            (int(reminder_id), int(user_id)),
        )
        return cur.rowcount > 0


# ─── ۱۰. قرعه‌کشی ───────────────────────────────────────────────────

def create_giveaway(db_path, user_id, title, prize, ends_ts=None):
    title = (title or "").strip()
    prize = (prize or "").strip()
    if not title or not prize:
        raise ValueError("عنوان و جایزه قرعه‌کشی لازم‌اند.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO giveaways (user_id, title, prize, ends_ts, drawn, created_at)"
            " VALUES (?, ?, ?, ?, 0, ?)",
            (int(user_id), title, prize,
             float(ends_ts) if ends_ts is not None else None, _now_iso()),
        )
        return cur.lastrowid


def enter_giveaway(db_path, giveaway_id, user_id):
    """ثبت شرکت‌کننده؛ هر کاربر فقط یک بار. False یعنی قبلاً ثبت شده
    یا قرعه‌کشی بسته/قرعه‌کشی‌شده است."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT drawn, ends_ts FROM giveaways WHERE id = ?",
            (int(giveaway_id),),
        ).fetchone()
        if not row:
            return False
        if row["drawn"]:
            return False
        if row["ends_ts"] is not None and float(row["ends_ts"]) < time.time():
            return False
        try:
            conn.execute(
                "INSERT INTO giveaway_entries (giveaway_id, user_id, created_at)"
                " VALUES (?, ?, ?)",
                (int(giveaway_id), int(user_id), _now_iso()),
            )
        except sqlite3.IntegrityError:
            return False
        return True


def draw_giveaway(db_path, giveaway_id):
    """قرعه‌کشی تصادفی بین شرکت‌کننده‌ها. برنده ذخیره و برگردانده می‌شود؛
    اگر قبلاً قرعه‌کشی شده باشد همان برنده قبلی برمی‌گردد؛ اگر
    شرکت‌کننده‌ای نباشد None."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT drawn, winner_id FROM giveaways WHERE id = ?",
            (int(giveaway_id),),
        ).fetchone()
        if not row:
            raise ValueError("قرعه‌کشی پیدا نشد.")
        if row["drawn"]:
            return row["winner_id"]
        entries = conn.execute(
            "SELECT user_id FROM giveaway_entries WHERE giveaway_id = ?",
            (int(giveaway_id),),
        ).fetchall()
        if not entries:
            return None
        winner = random.choice([e["user_id"] for e in entries])
        conn.execute(
            "UPDATE giveaways SET drawn = 1, winner_id = ? WHERE id = ?",
            (int(winner), int(giveaway_id)),
        )
        return int(winner)


def list_giveaways(db_path, user_id=None):
    """لیست قرعه‌کشی‌ها (همه یا فقط مال یک کاربر) با تعداد شرکت‌کننده."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            if user_id is None:
                rows = conn.execute(
                    "SELECT g.*, COUNT(e.id) AS entries FROM giveaways g"
                    " LEFT JOIN giveaway_entries e ON e.giveaway_id = g.id"
                    " GROUP BY g.id ORDER BY g.id DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT g.*, COUNT(e.id) AS entries FROM giveaways g"
                    " LEFT JOIN giveaway_entries e ON e.giveaway_id = g.id"
                    " WHERE g.user_id = ? GROUP BY g.id ORDER BY g.id DESC",
                    (int(user_id),),
                ).fetchall()
    except Exception:
        return []
    out = []
    for r in rows:
        d = _row_dict(r)
        d["drawn"] = bool(d.get("drawn"))
        out.append(d)
    return out


# ─── ۱۱. چرخ شانس / جایزه روزانه ────────────────────────────────────

# (برچسب، نوع، مقدار، وزن) — نوع‌ها: discount=درصد تخفیف، xp=امتیاز، extra_days=روز اشتراک
WHEEL_PRIZES = [
    ("🎁 ۵٪ تخفیف", "discount", 5, 30),
    ("⭐ ۵۰ امتیاز", "xp", 50, 25),
    ("⭐ ۱۰۰ امتیاز", "xp", 100, 15),
    ("🎁 ۱۰٪ تخفیف", "discount", 10, 12),
    ("📅 ۱ روز اشتراک اضافه", "extra_days", 1, 10),
    ("🎁 ۲۰٪ تخفیف", "discount", 20, 5),
    ("⭐ ۲۰۰ امتیاز", "xp", 200, 3),
]


def get_streak(db_path, user_id):
    """رشته روزهای متوالی چرخاندن چرخ شانس (۰ اگر هرگز نچرخانده باشد)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT streak, last_date FROM daily_streaks WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return {"streak": 0, "last_date": None}
    if not row:
        return {"streak": 0, "last_date": None}
    return {"streak": int(row["streak"]), "last_date": row["last_date"]}


def spin_wheel(db_path, user_id):
    """چرخ شانس: روزی یک بار. برنده شدن جایزه XP به‌صورت خودکار به
    امتیاز کاربر اضافه می‌شود. اگر امروز قبلاً چرخانده باشد،
    ``{"already": True, ...}`` با جایزه امروز برمی‌گردد."""
    ensure_phase2_tables(db_path)
    today = _today_str()
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT prize, kind, value FROM wheel_spins"
            " WHERE user_id = ? AND spin_date = ? ORDER BY id DESC LIMIT 1",
            (int(user_id), today),
        ).fetchone()
        if row:
            d = _row_dict(row)
            d["already"] = True
            d["streak"] = get_streak(db_path, user_id)["streak"]
            return d
        labels = [p[0] for p in WHEEL_PRIZES]
        weights = [p[3] for p in WHEEL_PRIZES]
        prize_label, kind, value, _w = random.choices(WHEEL_PRIZES, weights=weights, k=1)[0]
        conn.execute(
            "INSERT INTO wheel_spins (user_id, prize, kind, value, spin_date, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (int(user_id), prize_label, kind, int(value), today, _now_iso()),
        )
        # به‌روزرسانی رشته روزانه
        streak_row = conn.execute(
            "SELECT streak, last_date FROM daily_streaks WHERE user_id = ?",
            (int(user_id),),
        ).fetchone()
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        if streak_row and streak_row["last_date"] == yesterday:
            streak = int(streak_row["streak"]) + 1
        elif streak_row and streak_row["last_date"] == today:
            streak = int(streak_row["streak"])
        else:
            streak = 1
        conn.execute(
            "INSERT INTO daily_streaks (user_id, streak, last_date) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET streak = excluded.streak,"
            " last_date = excluded.last_date",
            (int(user_id), streak, today),
        )
    if kind == "xp":
        add_xp(db_path, user_id, int(value), reason="چرخ شانس روزانه")
    return {"prize": prize_label, "kind": kind, "value": int(value),
            "spin_date": today, "already": False, "streak": streak}


# ─── ۱۲. کد تخفیف ───────────────────────────────────────────────────

def create_discount(db_path, code, percent, max_uses=1, expires_ts=None, created_by=0):
    """ساخت کد تخفیف. جدول discount_codes همان core.py است؛ expires_ts
    به رشته ISO تبدیل می‌شود. created_by آیدی ادمین سازنده است (۰=سیستم)."""
    code = (code or "").strip().upper()
    if not code:
        raise ValueError("کد تخفیف خالی است.")
    percent = int(percent)
    if not 1 <= percent <= 100:
        raise ValueError("درصد تخفیف باید بین ۱ تا ۱۰۰ باشد.")
    if int(max_uses) < 1:
        raise ValueError("حداکثر دفعات استفاده باید حداقل ۱ باشد.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO discount_codes"
                " (code, percent, max_uses, used_count, expires_at, created_by, created_at, is_active)"
                " VALUES (?, ?, ?, 0, ?, ?, ?, 1)",
                (code, percent, int(max_uses), _ts_to_iso(expires_ts),
                 int(created_by), _now_iso()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("این کد تخفیف قبلاً ساخته شده است.")
        return cur.lastrowid


def validate_discount(db_path, code):
    """بررسی کد تخفیف. dict معتبر یا None (نامعتبر/منقضی/تمام‌شده/غیرفعال).
    فیلد ``reason`` دلیل نامعتبر بودن را فارسی می‌گوید."""
    code = (code or "").strip().upper()
    if not code:
        return None
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT code, percent, max_uses, used_count, expires_at, is_active"
                " FROM discount_codes WHERE code = ?",
                (code,),
            ).fetchone()
    except Exception:
        return None
    if not row:
        return None
    d = _row_dict(row)
    if not d.get("is_active"):
        d["reason"] = "این کد تخفیف غیرفعال شده است."
        d["valid"] = False
        return d
    if int(d.get("used_count") or 0) >= int(d.get("max_uses") or 1):
        d["reason"] = "دفعات استفاده این کد تمام شده است."
        d["valid"] = False
        return d
    exp_ts = _iso_to_ts(d.get("expires_at"))
    if exp_ts is not None and exp_ts < time.time():
        d["reason"] = "این کد تخفیف منقضی شده است."
        d["valid"] = False
        return d
    d["valid"] = True
    d["reason"] = None
    return d


def use_discount(db_path, code):
    """مصرف یک بار از کد تخفیف (فقط اگر معتبر باشد). True یعنی مصرف شد."""
    info = validate_discount(db_path, code)
    if not info or not info.get("valid"):
        return False
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE discount_codes SET used_count = used_count + 1"
            " WHERE code = ? AND used_count < max_uses",
            ((code or "").strip().upper(),),
        )
        return cur.rowcount > 0


# ─── ۱۳. نمایندگی چندسطحی ───────────────────────────────────────────

MAX_RESELLER_DEPTH = 3


def set_reseller_parent(db_path, user_id, parent_id):
    """تعیین بالادستی نماینده. parent_id=None یعنی جدا کردن از درخت.
    چرخه و «خودت بالادستی خودت» رد می‌شود (ValueError)."""
    user_id = int(user_id)
    if parent_id is not None:
        parent_id = int(parent_id)
        if parent_id == user_id:
            raise ValueError("یک کاربر نمی‌تواند بالادستی خودش باشد.")
        # چرخه: اگر user_id در زنجیره بالادستی‌های parent_id باشد، رد کن.
        seen = set()
        cur = parent_id
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            while cur is not None and cur not in seen:
                seen.add(cur)
                if cur == user_id:
                    raise ValueError("این اتصال چرخه در درخت نمایندگی می‌سازد.")
                row = conn.execute(
                    "SELECT parent_id FROM reseller_tree WHERE user_id = ?", (cur,)
                ).fetchone()
                cur = row["parent_id"] if row else None
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO reseller_tree (user_id, parent_id, created_at) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET parent_id = excluded.parent_id",
            (user_id, parent_id, _now_iso()),
        )
    return reseller_level(db_path, user_id)


def reseller_level(db_path, user_id):
    """سطح کاربر در درخت نمایندگی (عمق؛ ریشه=۰). سقف ۳ برمی‌گردد."""
    depth = 0
    seen = set()
    cur = int(user_id)
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            while True:
                row = conn.execute(
                    "SELECT parent_id FROM reseller_tree WHERE user_id = ?", (cur,)
                ).fetchone()
                parent = row["parent_id"] if row else None
                if parent is None or parent in seen:
                    break
                seen.add(parent)
                depth += 1
                cur = parent
                if depth >= MAX_RESELLER_DEPTH:
                    break
    except Exception:
        return 0
    return min(depth, MAX_RESELLER_DEPTH)


def reseller_downline(db_path, user_id, max_depth=MAX_RESELLER_DEPTH):
    """زیردست‌های کاربر تا عمق max_depth. لیست dict با {user_id, level}."""
    ensure_phase2_tables(db_path)
    out = []
    frontier = [(int(user_id), 0)]
    seen = {int(user_id)}
    with _connect(db_path) as conn:
        while frontier:
            parent, level = frontier.pop(0)
            if level >= max_depth:
                continue
            rows = conn.execute(
                "SELECT user_id FROM reseller_tree WHERE parent_id = ?",
                (parent,),
            ).fetchall()
            for r in rows:
                uid = int(r["user_id"])
                if uid in seen:
                    continue
                seen.add(uid)
                out.append({"user_id": uid, "level": level + 1})
                frontier.append((uid, level + 1))
    return out


# ─── ۱۴. گزارش هفتگی ────────────────────────────────────────────────

def _safe_count(conn, sql, params=()):
    try:
        row = conn.execute(sql, params).fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return 0


def weekly_report(db_path, days=7):
    """گزارش دوره‌ای (پیش‌فرض ۷ روز). جدول‌های users/orders/accounts/
    wallet اگر نباشند، صفر برمی‌گردد و نام‌شان در notes می‌آید — هیچ
    جدولی ساخته نمی‌شود و هیچ عددی جعل نمی‌شود."""
    cutoff_iso = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - int(days) * 86400)
    )
    report = {
        "window_days": int(days),
        "users_total": 0,
        "new_users": 0,
        "accounts_total": 0,
        "orders_total": 0,
        "orders_paid": 0,
        "revenue_toman": 0,
        "notes": [],
    }
    try:
        with _connect(db_path) as conn:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            if "users" in tables:
                report["users_total"] = _safe_count(conn, "SELECT COUNT(*) FROM users")
                report["new_users"] = _safe_count(
                    conn, "SELECT COUNT(*) FROM users WHERE joined_at >= ?", (cutoff_iso,)
                )
            else:
                report["notes"].append("جدول users وجود ندارد.")
            if "self_accounts" in tables:
                report["accounts_total"] = _safe_count(
                    conn, "SELECT COUNT(*) FROM self_accounts"
                )
            else:
                report["notes"].append("جدول self_accounts وجود ندارد.")
            if "orders" in tables:
                report["orders_total"] = _safe_count(
                    conn, "SELECT COUNT(*) FROM orders WHERE created_at >= ?", (cutoff_iso,)
                )
                report["orders_paid"] = _safe_count(
                    conn, "SELECT COUNT(*) FROM orders WHERE status = 'paid' AND created_at >= ?",
                    (cutoff_iso,),
                )
                report["revenue_toman"] = _safe_count(
                    conn, "SELECT COALESCE(SUM(amount_toman), 0) FROM orders"
                    " WHERE status = 'paid' AND created_at >= ?", (cutoff_iso,),
                )
            else:
                report["notes"].append("جدول orders وجود ندارد.")
    except Exception as exc:
        report["notes"].append(f"خطا در خواندن گزارش: {exc}")
    return report


# ─── ۱۵. بکاپ خودکار ────────────────────────────────────────────────

BACKUP_KEEP = 7


def backup_database(db_path, backup_dir):
    """کپی فایل دیتابیس با نام زمان‌دار؛ فقط ۷ نسخه آخر نگه داشته
    می‌شود (قدیمی‌ترها حذف می‌شوند). مسیر فایل بکاپ برگردانده می‌شود."""
    src = Path(str(db_path))
    if not src.is_file():
        raise ValueError("فایل دیتابیس پیدا نشد.")
    dest_dir = Path(str(backup_dir))
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    dest = dest_dir / f"{src.stem}_{stamp}{src.suffix or '.db'}"
    shutil.copy2(src, dest)
    siblings = sorted(
        (p for p in dest_dir.iterdir()
         if p.is_file() and p.name.startswith(src.stem + "_")),
        key=lambda p: p.stat().st_mtime,
    )
    for old in siblings[:-BACKUP_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(dest)

# ─── ۱۶. ورود دومرحله‌ای (TOTP، فقط stdlib) ────────────────────────

def generate_secret(length=20):
    """ساخت Secret تصادفی Base32 برای TOTP (۱۶۰ بیت پیش‌فرض)."""
    return base64.b32encode(secrets.token_bytes(length)).decode("ascii").rstrip("=")


def _totp_code(secret, counter, digits=6):
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    msg = struct.pack(">Q", int(counter))
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp_uri(secret, account, issuer="CiaNet Self"):
    """URI استاندارد otpauth:// برای اسکن با Google Authenticator و مشابه‌ها."""
    label = urllib.parse.quote(f"{issuer}:{account}")
    params = urllib.parse.urlencode(
        {"secret": secret, "issuer": issuer, "algorithm": "SHA1",
         "digits": 6, "period": 30}
    )
    return f"otpauth://totp/{label}?{params}"


def verify_totp(secret, code, window=1):
    """بررسی کد ۶ رقمی TOTP؛ window=1 یعنی یک قدم ۳۰ ثانیه‌ای قبل/بعد هم قبول است."""
    code = str(code or "").strip().replace(" ", "")
    if not re.fullmatch(r"\d{6}", code):
        return False
    now_step = int(time.time()) // 30
    try:
        for step in range(now_step - int(window), now_step + int(window) + 1):
            if hmac.compare_digest(_totp_code(secret, step), code):
                return True
    except Exception:
        return False
    return False


def enable_2fa(db_path, user_id, account=None):
    """فعال‌سازی 2FA برای کاربر؛ dict با secret و uri برمی‌گردد.
    Secret فقط همین یک بار نمایش داده می‌شود — والد آن را در Mini App
    (QR/متن) نشان دهد و ذخیره نکند؛ در دیتابیس فقط Secret نگه داشته می‌شود."""
    ensure_phase2_tables(db_path)
    secret = generate_secret()
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_2fa (user_id, secret, enabled, created_at)"
            " VALUES (?, ?, 1, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET secret = excluded.secret,"
            " enabled = 1, created_at = excluded.created_at",
            (int(user_id), secret, _now_iso()),
        )
    return {"secret": secret,
            "uri": totp_uri(secret, account or str(user_id))}


def disable_2fa(db_path, user_id):
    """خاموش کردن 2FA و حذف Secret. True یعنی 2FA فعال بود."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM user_2fa WHERE user_id = ?", (int(user_id),))
        return cur.rowcount > 0


def is_2fa_enabled(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT enabled FROM user_2fa WHERE user_id = ?", (int(user_id),)
            ).fetchone()
    except Exception:
        return False
    return bool(row and row["enabled"])


def verify_user_2fa(db_path, user_id, code):
    """بررسی کد 2FA کاربر (فقط وقتی 2FA فعال است؛ در غیر این صورت False)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT secret, enabled FROM user_2fa WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return False
    if not row or not row["enabled"]:
        return False
    return verify_totp(row["secret"], code)


# ─── ۱۷. لیست سشن‌ها ────────────────────────────────────────────────

def list_sessions(db_path):
    """لیست سشن‌های سلف از جدول موجود self_accounts (core.py).
    فقط فیلدهای غیرحساس خوانده می‌شوند؛ api_hash و bot_token هرگز
    خوانده/برگردانده نمی‌شوند. اگر جدول نباشد، لیست خالی + یادداشت
    برمی‌گردد؛ سشن جعل نمی‌شود."""
    try:
        with _connect(db_path) as conn:
            tables = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            if "self_accounts" not in tables:
                return {"sessions": [], "source": None,
                        "note": "جدول self_accounts وجود ندارد؛ سشنی ثبت نشده است."}
            rows = conn.execute(
                "SELECT id, user_id, tag, account_type, phone, expiry, created_at"
                " FROM self_accounts ORDER BY id"
            ).fetchall()
    except Exception as exc:
        return {"sessions": [], "source": None,
                "note": f"خواندن سشن‌ها ممکن نشد: {exc}"}
    sessions = []
    for r in rows:
        d = _row_dict(r)
        phone = d.get("phone")
        d["phone"] = (str(phone)[:3] + "****" + str(phone)[-2:]) if phone else None
        sessions.append(d)
    return {"sessions": sessions, "source": "self_accounts",
            "note": "سشن‌ها از جدول self_accounts خوانده شدند."}


# ─── ۱۸. سطح / XP + جدول امتیاز ─────────────────────────────────────

def _level_for_xp(xp):
    """سطح = floor(sqrt(xp/100)) + 1؛ XP لازم برای سطح بعد = 100 * level^2."""
    xp = max(0, int(xp))
    level = int(math.floor(math.sqrt(xp / 100.0))) + 1
    return level, 100 * level * level


def add_xp(db_path, user_id, amount, reason=None):
    """افزودن (یا کم کردن) XP؛ مجموع هرگز منفی نمی‌شود. وضعیت جدید برمی‌گردد."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO xp_users (user_id, xp, updated_at) VALUES (?, 0, ?)"
            " ON CONFLICT(user_id) DO NOTHING",
            (int(user_id), _now_iso()),
        )
        conn.execute(
            "INSERT INTO xp_history (user_id, amount, reason, created_at)"
            " VALUES (?, ?, ?, ?)",
            (int(user_id), int(amount), reason, _now_iso()),
        )
        conn.execute(
            "UPDATE xp_users SET xp = MAX(0, xp + ?), updated_at = ? WHERE user_id = ?",
            (int(amount), _now_iso(), int(user_id)),
        )
    return get_xp(db_path, user_id)


def get_xp(db_path, user_id):
    """{xp, level, next_level_xp} کاربر."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT xp FROM xp_users WHERE user_id = ?", (int(user_id),)
            ).fetchone()
    except Exception:
        row = None
    xp = int(row["xp"]) if row else 0
    level, next_xp = _level_for_xp(xp)
    return {"user_id": int(user_id), "xp": xp, "level": level, "next_level_xp": next_xp}


def leaderboard(db_path, limit=10):
    """۱۰ نفر اول بر اساس XP."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT user_id, xp FROM xp_users ORDER BY xp DESC, user_id ASC LIMIT ?",
                (int(limit),),
            ).fetchall()
    except Exception:
        return []
    out = []
    for rank, r in enumerate(rows, start=1):
        level, next_xp = _level_for_xp(int(r["xp"]))
        out.append({"rank": rank, "user_id": int(r["user_id"]),
                    "xp": int(r["xp"]), "level": level, "next_level_xp": next_xp})
    return out


def xp_history(db_path, user_id, limit=20):
    """تاریخچه تغییرات XP کاربر (جدیدترین اول)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT amount, reason, created_at FROM xp_history"
                " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (int(user_id), int(limit)),
            ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


# ─── ۱۹. لیست دوست / دشمن ───────────────────────────────────────────

def _mirror_p2(db_path, table, user_id, target_id, name):
    """آینه‌ی دوست/دشمن در جدول p2_* مینی‌اپ (best-effort)."""
    try:
        from cianet import miniapp_phase2 as _mp2
        _mp2.ensure_phase2_tables(db_path)
        col = "friend_id" if table == "p2_friends" else "target_id"
        name_col = "friend_name" if table == "p2_friends" else "target_name"
        with _connect(db_path) as conn:
            conn.execute(
                f"INSERT OR IGNORE INTO {table} (user_id, {col}, {name_col},"
                " created_at) VALUES (?, ?, ?, ?)",
                (int(user_id), int(target_id), name, _now_iso()))
    except Exception:
        pass


def _mirror_p2_delete(db_path, table, user_id, target_id):
    try:
        from cianet import miniapp_phase2 as _mp2
        _mp2.ensure_phase2_tables(db_path)
        col = "friend_id" if table == "p2_friends" else "target_id"
        with _connect(db_path) as conn:
            conn.execute(
                f"DELETE FROM {table} WHERE user_id = ? AND {col} = ?",
                (int(user_id), int(target_id)))
    except Exception:
        pass


def add_friend(db_path, user_id, friend_id, name=None, username=None):
    """افزودن دوست. False یعنی قبلاً در لیست بوده."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        try:
            conn.execute(
                "INSERT INTO friends (user_id, friend_id, name, username, added_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (int(user_id), int(friend_id), name, username, _now_iso()),
            )
        except sqlite3.IntegrityError:
            return False
    _mirror_p2(db_path, "p2_friends", user_id, friend_id, name)
    return True


def remove_friend(db_path, user_id, friend_id):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM friends WHERE user_id = ? AND friend_id = ?",
            (int(user_id), int(friend_id)),
        )
        removed = cur.rowcount > 0
    _mirror_p2_delete(db_path, "p2_friends", user_id, friend_id)
    return removed


def list_friends(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT friend_id, name, username, added_at FROM friends"
                " WHERE user_id = ? ORDER BY added_at, friend_id",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


NEUTRAL_ENEMY_REPLIES = [
    "سلام، الان نمی‌تونم جواب بدم. 👋",
    "پیام شما دریافت شد؛ بعداً پاسخ می‌دهم.",
    "ممنون از پیامت؛ فعلاً مشغولم.",
    "سلام! الان در دسترس نیستم، لطفاً بعداً پیام بده.",
    "پیامت رسید؛ به‌زودی برمی‌گردم. ✨",
]
# نکته امنیتی: پاسخ‌های دشمن همیشه خنثی‌اند. هیچ بسته فحش یا توهینی
# در این ماژول نیست و اضافه نمی‌شود — ارسال خودکار توهین ریسک بن و
# گزارش تلگرام دارد (پلن §8). ادمین فقط می‌تواند یک پاسخ خنثی و
# قابل‌ویرایش خودش را جایگزین کند.


def add_enemy(db_path, user_id, enemy_id):
    """افزودن دشمن. False یعنی قبلاً در لیست بوده."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        try:
            conn.execute(
                "INSERT INTO enemies (user_id, enemy_id, added_at) VALUES (?, ?, ?)",
                (int(user_id), int(enemy_id), _now_iso()),
            )
        except sqlite3.IntegrityError:
            return False
    _mirror_p2(db_path, "p2_enemies", user_id, enemy_id, None)
    return True


def remove_enemy(db_path, user_id, enemy_id):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM enemies WHERE user_id = ? AND enemy_id = ?",
            (int(user_id), int(enemy_id)),
        )
        removed = cur.rowcount > 0
    _mirror_p2_delete(db_path, "p2_enemies", user_id, enemy_id)
    return removed


def list_enemies(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT enemy_id, added_at FROM enemies WHERE user_id = ? ORDER BY added_at",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


def set_enemy_reply(db_path, user_id, reply):
    """تعیین پاسخ خنثی دشمن (قابل ویرایش از Mini App). پاسخ خالی رد می‌شود."""
    reply = (reply or "").strip()
    if not reply:
        raise ValueError("متن پاسخ دشمن خالی است.")
    if len(reply) > 500:
        raise ValueError("متن پاسخ دشمن حداکثر ۵۰۰ کاراکتر است.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO enemy_replies (user_id, reply, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET reply = excluded.reply,"
            " updated_at = excluded.updated_at",
            (int(user_id), reply, _now_iso()),
        )
    return reply


def get_enemy_reply(db_path, user_id):
    """پاسخ دشمن کاربر؛ اگر تنظیم نشده باشد، اولین پاسخ خنثی پیش‌فرض."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT reply FROM enemy_replies WHERE user_id = ?", (int(user_id),)
            ).fetchone()
    except Exception:
        row = None
    if row and row["reply"]:
        return row["reply"]
    return NEUTRAL_ENEMY_REPLIES[0]


ENEMY_COOLDOWN_SEC = 8
ENEMY_MAX_PER_HOUR = 20


def enemy_allowed(db_path, user_id, chat_id, record=True):
    """محدودیت نرخ دشمن (پلن §8): ۸ ثانیه فاصله بین دو پاسخ در یک چت و
    حداکثر ۲۰ پاسخ در ساعت برای هر فرستنده/چت. اگر مجاز باشد و
    record=True، همین فراخوانی به‌عنوان یک پاسخ ثبت می‌شود."""
    now = time.time()
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        last = conn.execute(
            "SELECT MAX(ts) AS last_ts FROM enemy_hits WHERE user_id = ? AND chat_id = ?",
            (int(user_id), int(chat_id)),
        ).fetchone()
        if last and last["last_ts"] is not None and now - float(last["last_ts"]) < ENEMY_COOLDOWN_SEC:
            return False
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM enemy_hits"
            " WHERE user_id = ? AND chat_id = ? AND ts >= ?",
            (int(user_id), int(chat_id), now - 3600),
        ).fetchone()["c"]
        if count >= ENEMY_MAX_PER_HOUR:
            return False
        if record:
            conn.execute(
                "INSERT INTO enemy_hits (user_id, chat_id, ts) VALUES (?, ?, ?)",
                (int(user_id), int(chat_id), now),
            )
        return True


# ─── ۲۰. آمار و تگ ──────────────────────────────────────────────────

STAT_KINDS = ("messages_sent", "groups_active", "commands_used")


def record_stat(db_path, user_id, kind, value=1):
    """ثبت یک رویداد آماری. kind یکی از messages_sent / groups_active /
    commands_used است (بقیه kindها هم قبول می‌شوند و در get_stats می‌آیند)."""
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO user_stats (user_id, kind, value, recorded_at)"
            " VALUES (?, ?, ?, ?)",
            (int(user_id), str(kind), int(value), _now_iso()),
        )
        return cur.lastrowid


def get_stats(db_path, user_id):
    """مجموع آمار کاربر: {messages_sent, groups_active, commands_used, total_events}."""
    stats = {k: 0 for k in STAT_KINDS}
    total = 0
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT kind, COALESCE(SUM(value), 0) AS total FROM user_stats"
                " WHERE user_id = ? GROUP BY kind",
                (int(user_id),),
            ).fetchall()
    except Exception:
        rows = []
    for r in rows:
        stats[str(r["kind"])] = int(r["total"])
        total += int(r["total"])
    stats["total_events"] = total
    return stats


def tag_user(db_path, user_id, target_id, tag):
    """برچسب زدن به یک کاربر. False یعنی همین تگ قبلاً ثبت شده."""
    tag = (tag or "").strip()
    if not tag:
        raise ValueError("متن تگ خالی است.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        try:
            conn.execute(
                "INSERT INTO user_tags (user_id, target_id, tag, created_at)"
                " VALUES (?, ?, ?, ?)",
                (int(user_id), int(target_id), tag[:100], _now_iso()),
            )
        except sqlite3.IntegrityError:
            return False
        return True


def list_tags(db_path, user_id, target_id=None):
    """لیست تگ‌ها (همه یا فقط مال یک کاربر هدف)."""
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            if target_id is None:
                rows = conn.execute(
                    "SELECT target_id, tag, created_at FROM user_tags"
                    " WHERE user_id = ? ORDER BY created_at",
                    (int(user_id),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT target_id, tag, created_at FROM user_tags"
                    " WHERE user_id = ? AND target_id = ? ORDER BY created_at",
                    (int(user_id), int(target_id)),
                ).fetchall()
    except Exception:
        return []
    return [_row_dict(r) for r in rows]


def untag(db_path, user_id, target_id, tag):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM user_tags WHERE user_id = ? AND target_id = ? AND tag = ?",
            (int(user_id), int(target_id), tag),
        )
        return cur.rowcount > 0


# ─── ۲۱. هشدار کلمه کلیدی (جدول فاز ۱) ─────────────────────────────

def add_keyword(db_path, user_id, keyword):
    """افزودن کلمه هشدار؛ همان جدول keyword_alerts فاز ۱ (miniapp_api.py)
    با همان ستون‌ها. لیست کامل کلمه‌های کاربر برمی‌گردد."""
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("کلمه هشدار خالی است.")
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO keyword_alerts (user_id, keyword, created_at)"
            " VALUES (?, ?, ?)",
            (int(user_id), keyword[:100], _now_iso()),
        )
    return list_keywords(db_path, user_id)


def list_keywords(db_path, user_id):
    try:
        ensure_phase2_tables(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT keyword FROM keyword_alerts WHERE user_id = ?"
                " ORDER BY created_at, id",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    return [r["keyword"] for r in rows]


def delete_keyword(db_path, user_id, keyword):
    ensure_phase2_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM keyword_alerts WHERE user_id = ? AND keyword = ?",
            (int(user_id), keyword),
        )
        return cur.rowcount > 0


def check_keywords(db_path, user_id, text):
    """کلمه‌های هشدار کاربر که در متن آمده‌اند (مقایسه بدون حساسیت به بزرگی/کوچکی)."""
    if not text:
        return []
    haystack = str(text).casefold()
    return [kw for kw in list_keywords(db_path, user_id) if kw.casefold() in haystack]


# ─── ۲۲. ایموجی پرمیوم ─────────────────────────────────────────────

# توجه (§7): آیدی واقعی ایموجی متحرک پرمیوم تلگرام را نداریم و جعل
# نمی‌کنیم — ایموجی سفارشی تلگرام (custom emoji) یک شناسه عددی واقعی
# دارد که فقط وقتی ادمین در Theme Studio آن را از یک ایموجی پرمیوم
# واقعی تلگرام برمی‌دارد، معتبر است. این دیکشنری ایموجی معمولی +
# پرچم animated=False می‌دهد؛ وقتی ادمین آیدی واقعی را در تم تنظیم
# کرد، والد باید همان آیدی را جایگزین کند.
PREMIUM_EMOJI = {
    "panel": {"emoji": "✨", "animated": False},
    "buy": {"emoji": "🛒", "animated": False},
    "renew": {"emoji": "🔄", "animated": False},
    "account": {"emoji": "👤", "animated": False},
    "wallet": {"emoji": "💳", "animated": False},
    "orders": {"emoji": "📦", "animated": False},
    "support": {"emoji": "🛟", "animated": False},
    "self": {"emoji": "🤖", "animated": False},
    "translate": {"emoji": "🌐", "animated": False},
    "font": {"emoji": "🔤", "animated": False},
    "wheel": {"emoji": "🎡", "animated": False},
    "giveaway": {"emoji": "🎁", "animated": False},
    "reminder": {"emoji": "⏰", "animated": False},
    "afk": {"emoji": "🌙", "animated": False},
    "download": {"emoji": "⬇️", "animated": False},
    "voice": {"emoji": "🎙️", "animated": False},
    "stats": {"emoji": "📊", "animated": False},
    "friends": {"emoji": "👥", "animated": False},
    "enemies": {"emoji": "🛡️", "animated": False},
    "settings": {"emoji": "⚙️", "animated": False},
    "back": {"emoji": "⬅️", "animated": False},
    "confirm": {"emoji": "✅", "animated": False},
    "cancel": {"emoji": "❌", "animated": False},
    "premium": {"emoji": "💎", "animated": False},
    "clock": {"emoji": "🕐", "animated": False},
    "crypto": {"emoji": "💰", "animated": False},
    "group": {"emoji": "👨‍👩‍👧‍👦", "animated": False},
    "forward": {"emoji": "↗️", "animated": False},
    "secretary": {"emoji": "📋", "animated": False},
    "backup": {"emoji": "💾", "animated": False},
    "report": {"emoji": "📈", "animated": False},
    "discount": {"emoji": "🏷️", "animated": False},
    "reseller": {"emoji": "🤝", "animated": False},
    "level": {"emoji": "⭐", "animated": False},
    "tag": {"emoji": "🔖", "animated": False},
    "keyword": {"emoji": "🔔", "animated": False},
    "convert": {"emoji": "🖼️", "animated": False},
    "delete": {"emoji": "🗑️", "animated": False},
    "help": {"emoji": "❓", "animated": False},
}


def premium_emoji(key):
    """ایموجی (معمولی) یک قابلیت؛ کلید ناشناخته → ✨.
    برای ایموجی متحرک واقعی، آیدی باید در Theme Studio تنظیم شود (§7)."""
    entry = PREMIUM_EMOJI.get(str(key or ""))
    return entry["emoji"] if entry else "✨"

# ─── ۲۳. رجیستری قابلیت‌ها (برای راهنمای خودکار، پلن §21) ──────────

PHASE2_FEATURES = [
    {"key": "translate", "title_fa": "ترجمه متن", "dot_command": ".ترجمه",
     "example": ".ترجمه en سلام چطوری", "category": "ابزار"},
    {"key": "voice_to_text", "title_fa": "ویس به متن", "dot_command": ".ویس",
     "example": "روی ویس ریپلای کن و بنویس .ویس", "category": "ابزار"},
    {"key": "text_to_voice", "title_fa": "متن به ویس", "dot_command": ".متن به ویس",
     "example": ".متن به ویس سلام چطوری", "category": "ابزار"},
    {"key": "download", "title_fa": "دانلودر (یوتیوب/اینستاگرام/تیک‌تاک)",
     "dot_command": ".دانلود", "example": ".دانلود https://youtube.com/...",
     "category": "ابزار"},
    {"key": "afk", "title_fa": "AFK هوشمند (غایب)", "dot_command": ".افک",
     "example": ".افک فعلاً نیستم", "category": "سلف"},
    {"key": "auto_reply", "title_fa": "پاسخ خودکار (بدون AI)", "dot_command": ".پاسخ خودکار",
     "example": ".پاسخ خودکار سلام | سلام عزیز", "category": "سلف"},
    {"key": "secretary", "title_fa": "منشی خودکار", "dot_command": ".منشی",
     "example": ".منشی روشن", "category": "سلف"},
    {"key": "group", "title_fa": "مدیریت گروه و ضداسپم", "dot_command": ".ضداسپم",
     "example": ".ضداسپم روشن", "category": "گروه"},
    {"key": "forward", "title_fa": "فوروارد خودکار", "dot_command": ".فوروارد",
     "example": ".فوروارد لیست", "category": "سلف"},
    {"key": "reminder", "title_fa": "یادآور", "dot_command": ".یادآور",
     "example": ".یادآور ۱۰ تماس با مشتری", "category": "ابزار"},
    {"key": "giveaway", "title_fa": "قرعه‌کشی", "dot_command": ".قرعه کشی",
     "example": ".قرعه کشی جایزه ۱ ماه اشتراک", "category": "سرگرمی"},
    {"key": "wheel", "title_fa": "چرخ شانس و جایزه روزانه", "dot_command": ".چرخ شانس",
     "example": ".چرخ شانس", "category": "سرگرمی"},
    {"key": "discount", "title_fa": "کد تخفیف", "dot_command": ".تخفیف",
     "example": ".تخفیف CIA20", "category": "فروش"},
    {"key": "reseller", "title_fa": "نمایندگی چندسطحی", "dot_command": ".نماینده",
     "example": ".نماینده سطح", "category": "فروش"},
    {"key": "weekly_report", "title_fa": "گزارش هفتگی", "dot_command": ".گزارش هفتگی",
     "example": ".گزارش هفتگی", "category": "ادمین"},
    {"key": "backup", "title_fa": "بکاپ خودکار دیتابیس", "dot_command": ".بکاپ",
     "example": ".بکاپ", "category": "ادمین"},
    {"key": "twofa", "title_fa": "ورود دومرحله‌ای (2FA)", "dot_command": ".2fa",
     "example": ".2fa فعال", "category": "امنیت"},
    {"key": "sessions", "title_fa": "لیست سشن‌ها", "dot_command": ".سشن ها",
     "example": ".سشن ها", "category": "سلف"},
    {"key": "xp", "title_fa": "سطح و امتیاز (XP)", "dot_command": ".امتیاز",
     "example": ".امتیاز", "category": "سرگرمی"},
    {"key": "leaderboard", "title_fa": "جدول امتیاز روزانه", "dot_command": ".جدول امتیاز",
     "example": ".جدول امتیاز", "category": "سرگرمی"},
    {"key": "friends", "title_fa": "لیست دوست", "dot_command": ".دوست",
     "example": ".دوست لیست", "category": "سلف"},
    {"key": "enemies", "title_fa": "مدیریت دشمن (پاسخ خنثی)", "dot_command": ".دشمن",
     "example": ".دشمن لیست", "category": "سلف"},
    {"key": "stats", "title_fa": "آمار و تگ", "dot_command": ".آمار",
     "example": ".آمار", "category": "سلف"},
    {"key": "tag", "title_fa": "تگ کاربر", "dot_command": ".تگ",
     "example": ".تگ 123456 دوست", "category": "سلف"},
    {"key": "keyword", "title_fa": "هشدار کلمه کلیدی", "dot_command": ".هشدار کلمه",
     "example": ".هشدار کلمه اسم من", "category": "سلف"},
    {"key": "premium_emoji", "title_fa": "ایموجی پرمیوم", "dot_command": ".ایموجی",
     "example": ".ایموجی پنل", "category": "ظاهر"},
]


# ─── ۲۴. ثبت دستورهای نقطه‌دار + دیسپچ ─────────────────────────────

def register_phase2_commands():
    """دستور نقطه‌دار → نام تابع هندلر (رشته). والد در self.py این
    نگاشت را می‌گیرد و هر دستور را به سرویس همان ماژول وصل می‌کند."""
    return {
        ".ترجمه": "handle_translate",
        ".ویس": "handle_voice_to_text",
        ".ویس به متن": "handle_voice_to_text",
        ".متن به ویس": "handle_text_to_voice",
        ".دانلود": "handle_download",
        ".افک": "handle_afk",
        ".پاسخ خودکار": "handle_auto_reply",
        ".منشی": "handle_secretary",
        ".ضداسپم": "handle_group_antispam",
        ".مدیریت گروه": "handle_group_antispam",
        ".فوروارد خودکار": "handle_forward",
        ".کد تخفیف": "handle_discount",
        ".نمایندگی": "handle_reseller",
        ".afk": "handle_afk",
        ".فوروارد": "handle_forward",
        ".یادآور": "handle_reminder",
        ".قرعه کشی": "handle_giveaway",
        ".چرخ شانس": "handle_wheel",
        ".تخفیف": "handle_discount",
        ".نماینده": "handle_reseller",
        ".گزارش هفتگی": "handle_weekly_report",
        ".بکاپ": "handle_backup",
        ".2fa": "handle_2fa",
        ".ورود دومرحله‌ای": "handle_2fa",
        ".سشن ها": "handle_sessions",
        ".امتیاز": "handle_xp",
        ".جدول امتیاز": "handle_leaderboard",
        ".دوست": "handle_friends",
        ".دشمن": "handle_enemies",
        ".آمار": "handle_stats",
        ".تگ": "handle_tag",
        ".هشدار کلمه": "handle_keyword_alert",
        ".ایموجی": "handle_premium_emoji",
    }


def dispatch_phase2_command(db_path, user_id, text):
    """دیسپچ ساده دستورهای نقطه‌دار فاز ۲: متن پاسخ فارسی برمی‌گرداند
    یا None اگر متن دستور فاز ۲ نباشد (والد بعد دستورهای دیگر را چک کند).
    خطاها به‌صورت پیام فارسی برگردانده می‌شوند، نه exception."""
    if not text or not str(text).strip().startswith("."):
        return None
    body = str(text).strip()[1:].strip()
    if not body:
        return None

    def _args(rest):
        return (rest or "").strip()

    try:
        # .ترجمه [زبان] متن — زبان ندادی → انگلیسی
        if body == "ترجمه" or body.startswith("ترجمه "):
            rest = _args(body[len("ترجمه"):])
            parts = rest.split(None, 1)
            _lang0 = resolve_translate_lang(parts[0]) if parts else None
            if _lang0 and len(parts) == 2:
                return f"🌐 {translate_text(parts[1], _lang0)}"
            if not rest:
                return ("🌐 استفاده: .ترجمه متن | .ترجمه انگلیسی متن | "
                        "روی پیام ریپلای: .ترجمه\n"
                        "ترجمه خودکار: .ترجمه روشن · .ترجمه زبان انگلیسی · "
                        ".ترجمه ریپلای زبان فارسی · .ترجمه خاموش")
            return f"🌐 {translate_text(rest, 'en')}"

        # فونت‌ساز به درخواست کاربر حذف شده است؛ «.فونت <نام>» دستور
        # فونت رقم‌های ساعت سلف است و در self.py مدیریت می‌شود.
        if body == "فونت" or body.startswith("فونت "):
            return None

        # .چرخ شانس
        if body == "چرخ شانس":
            result = spin_wheel(db_path, user_id)
            if result.get("already"):
                return f"🎡 امروز قبلاً چرخاندی! جایزه امروزت: {result['prize']} (رشته: {result['streak']} روز)"
            return (f"🎡 جایزه امروزت: {result['prize']} 🎉\n"
                    f"رشته روزانه‌ات: {result['streak']} روز")

        # .امتیاز
        if body == "امتیاز":
            info = get_xp(db_path, user_id)
            return (f"⭐ امتیاز تو: {info['xp']} XP\n"
                    f"سطح: {info['level']} — تا سطح بعد: {info['next_level_xp']} XP")

        # .جدول امتیاز
        if body == "جدول امتیاز":
            rows = leaderboard(db_path, 10)
            if not rows:
                return "⭐ هنوز کسی امتیاز نگرفته است."
            lines = ["🏆 جدول امتیاز:"]
            for r in rows:
                lines.append(f"{r['rank']}. کاربر {r['user_id']} — {r['xp']} XP (سطح {r['level']})")
            return "\n".join(lines)

        # .افک [متن] / .افک خاموش
        if body == "افک" or body.startswith("افک "):
            rest = _args(body[len("افک"):])
            if rest in ("خاموش", "off", "غیرفعال"):
                clear_afk(db_path, user_id)
                return "🌙 حالت غایب خاموش شد؛ خوش برگشتی! 👋"
            set_afk(db_path, user_id, rest or None)
            return f"🌙 حالت غایب فعال شد{': ' + rest if rest else ''}."

        # .منشی — متن خوش‌آمد و پاسخ منشی را خود کاربر ویرایش می‌کند
        if body == "منشی" or body.startswith("منشی "):
            rest = _args(body[len("منشی"):])
            cur = get_secretary_settings(db_path, user_id)
            def _save(**kw):
                vals = {"enabled": cur["enabled"],
                        "work_start": cur["work_start"],
                        "work_end": cur["work_end"],
                        "default_reply": cur.get("default_reply") or "",
                        "welcome_message": cur.get("welcome_message") or ""}
                vals.update(kw)
                return set_secretary_settings(db_path, user_id, **vals)
            _dur = re.fullmatch(
                r"(?:مدت\s+|روشن\s+)([0-9۰-۹]{1,2})\s*(?:ساعت)?", rest)
            if _dur:
                _h = int(_dur.group(1).translate(
                    str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))
                if not 1 <= _h <= 12:
                    return "ℹ️ مدت منشی باید بین 1 تا 12 ساعت باشد. مثال: .منشی مدت 3"
                set_secretary_duration(db_path, user_id, _h)
                return (f"📋 منشی خودکار {_h} ساعت روشن شد؛ "
                        "بعدش خودش خاموش می‌شود.")
            if rest in ("بدون محدودیت", "مدت 0", "مدت صفر"):
                set_secretary_duration(db_path, user_id, 0)
                return "📋 منشی خودکار بدون محدودیت روشن شد (خارج ساعت کاری)."
            if rest in ("روشن", "on", "فعال"):
                _save(enabled=True)
                return "📋 منشی خودکار روشن شد."
            if rest in ("خاموش", "off", "غیرفعال"):
                _save(enabled=False)
                return "📋 منشی خودکار خاموش شد."
            if rest.startswith(("خوش آمد ", "خوشامد ", "خوش‌آمد ")):
                txt = rest.split(None, 1)[1].strip() if " " in rest else ""
                if txt in ("حذف", "پاک"):
                    _save(welcome_message="")
                    return "✅ متن خوش‌آمد منشی حذف شد."
                _save(welcome_message=txt)
                return f"✅ متن خوش‌آمد منشی ذخیره شد:\n«{txt}»"
            if rest.startswith(("متن ", "پاسخ ")):
                txt = rest.split(None, 1)[1].strip()
                if txt in ("حذف", "پاک"):
                    _save(default_reply="")
                    return "✅ متن پاسخ منشی حذف شد."
                _save(default_reply=txt)
                return f"✅ متن پاسخ منشی ذخیره شد:\n«{txt}»"
            if rest.startswith("ساعت "):
                m = re.fullmatch(r"ساعت\s+(\d{1,2}:\d{2})\s+(\d{1,2}:\d{2})",
                                 rest)
                if not m:
                    return "ℹ️ مثال: .منشی ساعت 09:00 18:00"
                _save(work_start=m.group(1).zfill(5),
                      work_end=m.group(2).zfill(5))
                return f"✅ ساعت کاری منشی: {m.group(1)} تا {m.group(2)}"
            return (
                "📋 **منشی خودکار** — "
                f"{'🟢 روشن' if cur['enabled'] else '⚪ خاموش'}\n"
                f"ساعت کاری: {cur['work_start']} تا {cur['work_end']}\n"
                f"متن خوش‌آمد: «{cur.get('welcome_message') or '—'}»\n"
                f"متن پاسخ: «{cur.get('default_reply') or '—'}»\n\n"
                "`.منشی روشن` · `.منشی خاموش`\n"
                "`.منشی خوش‌آمد سلام {name} عزیز` · `.منشی خوش‌آمد حذف`\n"
                "`.منشی متن الان نیستم، برمی‌گردم` · `.منشی متن حذف`\n"
                "`.منشی ساعت 09:00 18:00` · `.منشی مدت 3` (1 تا 12 ساعت، "
                "بعد خودش خاموش می‌شود)")

        # .یادآور <دقیقه> متن / .یادآور لیست
        if body == "یادآور" or body.startswith("یادآور "):
            rest = _args(body[len("یادآور"):])
            if rest == "لیست":
                items = [r for r in list_reminders(db_path, user_id) if not r["done"]]
                if not items:
                    return "⏰ یادآور فعالی نداری."
                lines = ["⏰ یادآورهای تو:"]
                for r in items:
                    when = time.strftime("%H:%M", time.localtime(r["remind_ts"]))
                    lines.append(f"• {r['id']}: {r['text']} — {when}")
                return "\n".join(lines)
            parts = rest.split(None, 1)
            if len(parts) < 2 or not parts[0].isdigit():
                return "⏰ استفاده: .یادآور ۱۰ متن یادآور  (عدد = دقیقه)"
            rid = add_reminder(db_path, user_id, parts[1], time.time() + int(parts[0]) * 60)
            return f"⏰ یادآور ثبت شد (#{rid}) — {parts[0]} دقیقه دیگر خبرت می‌کنم."

        # .دوست لیست / .دوست <آیدی> [نام]
        if body == "دوست" or body.startswith("دوست "):
            rest = _args(body[len("دوست"):])
            if rest in ("لیست", ""):
                friends = list_friends(db_path, user_id)
                if not friends:
                    return "👥 لیست دوستت خالی است."
                lines = ["👥 دوستان تو:"]
                for f in friends:
                    lines.append(f"• {f.get('name') or f['friend_id']} ({f['friend_id']})")
                return "\n".join(lines)
            parts = rest.split(None, 1)
            if parts[0] == "حذف" and len(parts) == 2 and parts[1].isdigit():
                remove_friend(db_path, user_id, int(parts[1]))
                return f"👥 کاربر {parts[1]} از لیست دوست حذف شد."
            if parts[0].isdigit():
                add_friend(db_path, user_id, int(parts[0]),
                           parts[1] if len(parts) > 1 else None)
                return f"👥 کاربر {parts[0]} به لیست دوست اضافه شد."
            return "👥 استفاده: .دوست لیست یا .دوست 123456 نام"

        # .دشمن لیست / .دشمن <آیدی>
        if body == "دشمن" or body.startswith("دشمن "):
            rest = _args(body[len("دشمن"):])
            if rest in ("لیست", ""):
                enemies = list_enemies(db_path, user_id)
                if not enemies:
                    return "🛡️ لیست دشمنت خالی است."
                return "🛡️ دشمن‌های تو:\n" + "\n".join(f"• {e['enemy_id']}" for e in enemies)
            _ep = rest.split(None, 1)
            if _ep[0] == "حذف" and len(_ep) == 2 and _ep[1].isdigit():
                remove_enemy(db_path, user_id, int(_ep[1]))
                return f"🛡️ کاربر {_ep[1]} از لیست دشمن حذف شد."
            if rest.isdigit():
                add_enemy(db_path, user_id, int(rest))
                return f"🛡️ کاربر {rest} به لیست دشمن اضافه شد. پاسخ خنثی: «{get_enemy_reply(db_path, user_id)}»"
            return "🛡️ استفاده: .دشمن لیست یا .دشمن 123456"

        # .آمار
        if body == "آمار":
            s = get_stats(db_path, user_id)
            return (f"📊 آمار تو:\n"
                    f"پیام‌های ارسال‌شده: {s['messages_sent']}\n"
                    f"گروه‌های فعال: {s['groups_active']}\n"
                    f"دستورهای استفاده‌شده: {s['commands_used']}")

        # .هشدار کلمه <کلمه> / .هشدار کلمه لیست
        if body == "هشدار کلمه" or body.startswith("هشدار کلمه "):
            rest = _args(body[len("هشدار کلمه"):])
            if rest in ("لیست", ""):
                kws = list_keywords(db_path, user_id)
                return "🔔 کلمه‌های هشدار تو: " + ("، ".join(kws) if kws else "هیچ‌کدام") + "."
            if rest.startswith("حذف "):
                delete_keyword(db_path, user_id, rest[4:].strip())
                return f"🔔 کلمه «{rest[4:].strip()}» از هشدارها حذف شد."
            add_keyword(db_path, user_id, rest)
            return f"🔔 کلمه «{rest}» به هشدارها اضافه شد."

        # .ایموجی <کلید>
        if body == "ایموجی" or body.startswith("ایموجی "):
            rest = _args(body[len("ایموجی"):])
            return f"{premium_emoji(rest) if rest else '✨'} ایموجی قابلیت «{rest or 'پنل'}»"

        # .گزارش هفتگی (فقط خواندن)
        if body == "گزارش هفتگی":
            rep = weekly_report(db_path)
            lines = [f"📈 گزارش {rep['window_days']} روز اخیر:",
                     f"کاربران: {rep['users_total']} (جدید: {rep['new_users']})",
                     f"اکانت‌های سلف: {rep['accounts_total']}",
                     f"سفارش‌ها: {rep['orders_total']} (پرداخت‌شده: {rep['orders_paid']})",
                     f"درآمد: {rep['revenue_toman']:,} تومان"]
            if rep["notes"]:
                lines.append("یادداشت: " + " | ".join(rep["notes"]))
            return "\n".join(lines)


        # ── برابری دستور نقطه‌دار با مینی‌اپ/پنل (audit 2026-12-11) ──
        # همه روی همان جدول‌های مشترک phase2/miniapp_phase2 کار می‌کنند.
        _norm = " ".join(body.replace("‌", " ").split())
        _low = _norm.lower()

        def _rest(prefix):
            return _norm[len(prefix):].strip() if _norm.startswith(prefix) else None

        # .afk alias of .افک
        if _low == "afk" or _low.startswith("afk "):
            rest = _norm[3:].strip()
            if rest in ("خاموش", "off", "غیرفعال"):
                clear_afk(db_path, user_id)
                return "🌙 حالت غایب خاموش شد؛ خوش برگشتی! 👋"
            set_afk(db_path, user_id, rest or None)
            return f"🌙 حالت غایب فعال شد{': ' + rest if rest else ''}."

        # .ویس به متن / .متن به ویس — صف مشترک مینی‌اپ (p2_voice_jobs)
        if _norm in ("ویس به متن", "ویس", "متن به ویس") or _norm.startswith("متن به ویس "):
            from cianet import miniapp_phase2 as _mp2
            if _norm.startswith("متن به ویس"):
                _txt = _norm[len("متن به ویس"):].strip()
                if not _txt:
                    return "🎙️ استفاده: .متن به ویس سلام دنیا"
                _r = _mp2.text_to_voice(db_path, user_id, {"text": _txt})
                return "🎙️ " + (_r.get("note") or _r.get("error") or "در صف تولید ویس قرار گرفت.")
            _r = _mp2.voice_transcribe(db_path, user_id, {})
            return "🎙️ " + (_r.get("instruction") or "ویس را بفرست تا متنش بیاید.")

        # .دانلود <لینک> — همان صف دانلود مینی‌اپ
        if _norm == "دانلود" or _norm.startswith("دانلود "):
            _url = _norm[len("دانلود"):].strip()
            if not _url:
                return "📥 استفاده: .دانلود https://www.instagram.com/reel/… (اینستاگرام/یوتیوب/تیک‌تاک)"
            from cianet import miniapp_phase2 as _mp2
            _r = _mp2.download_request(db_path, user_id, {"url": _url})
            return f"📥 دانلود شروع می‌شود (#{_r.get('id')} — {_r.get('platform')})؛ ویدیو داخل ربات برایت ارسال می‌شود."

        # .پاسخ خودکار [لیست|حذف id|کلمه = پاسخ]
        if _norm == "پاسخ خودکار" or _norm.startswith("پاسخ خودکار "):
            rest = _norm[len("پاسخ خودکار"):].strip()
            if rest in ("", "لیست"):
                items = list_auto_replies(db_path, user_id)
                if not items:
                    return "💬 پاسخ خودکاری نداری. افزودن: .پاسخ خودکار سلام = سلام عزیز"
                return "💬 پاسخ‌های خودکار:\n" + "\n".join(
                    f"• #{i['id']} «{i.get('keyword')}» ← {i.get('reply')}" for i in items)
            if rest.startswith("حذف ") and rest[4:].strip().isdigit():
                delete_auto_reply(db_path, user_id, int(rest[4:].strip()))
                return "💬 پاسخ خودکار حذف شد."
            if "=" in rest:
                kw, rep = [s.strip() for s in rest.split("=", 1)]
                if kw and rep:
                    add_auto_reply(db_path, user_id, kw, rep)
                    return f"💬 پاسخ خودکار ثبت شد: «{kw}» ← «{rep}»"
            return "💬 استفاده: .پاسخ خودکار کلمه = پاسخ | .پاسخ خودکار لیست | .پاسخ خودکار حذف 1"

        # .مدیریت گروه / .ضداسپم <chat_id> روشن|خاموش|وضعیت
        for _pre in ("مدیریت گروه", "ضداسپم", "ضد اسپم"):
            if _norm == _pre or _norm.startswith(_pre + " "):
                rest = _norm[len(_pre):].strip().split()
                if len(rest) < 1 or not rest[0].lstrip("-").isdigit():
                    return ("🛡️ استفاده: .ضداسپم -1001234567890 روشن\n"
                            ".مدیریت گروه -1001234567890 وضعیت — آیدی عددی گروه را بده؛ "
                            "همین تنظیم در مینی‌اپ ← ابزارها ← مدیریت گروه و ضداسپم هم هست.")
                _chat = int(rest[0]); _act = rest[1] if len(rest) > 1 else "وضعیت"
                if _act in ("روشن", "on"):
                    set_group_settings(db_path, _chat, anti_spam=True)
                elif _act in ("خاموش", "off"):
                    set_group_settings(db_path, _chat, anti_spam=False)
                _s = get_group_settings(db_path, _chat)
                return (f"🛡️ گروه {_chat}: ضداسپم {'🟢 روشن' if _s['anti_spam'] else '⚪ خاموش'}"
                        f" — خوش‌آمد: {_s.get('welcome_text') or '—'} — slow mode: {_s.get('slow_mode') or 0}")

        # .فوروارد خودکار [لیست|حذف id|از به]
        if _norm == "فوروارد خودکار" or _norm.startswith("فوروارد خودکار "):
            rest = _norm[len("فوروارد خودکار"):].strip()
            if rest in ("", "لیست"):
                items = list_forward_rules(db_path, user_id)
                if not items:
                    return "↪️ قانون فورواردی نداری. افزودن: .فوروارد خودکار -100111 -100222"
                return "↪️ فورواردهای خودکار:\n" + "\n".join(
                    f"• #{i['id']} {i['from_chat']} ← {i['to_chat']}" for i in items)
            if rest.startswith("حذف ") and rest[4:].strip().isdigit():
                delete_forward_rule(db_path, user_id, int(rest[4:].strip()))
                return "↪️ قانون فوروارد حذف شد."
            _p = rest.split()
            if len(_p) >= 2 and _p[0].lstrip("-").isdigit() and _p[1].lstrip("-").isdigit():
                _id = add_forward_rule(db_path, user_id, int(_p[0]), int(_p[1]),
                                       keywords=_p[2:] or None)
                return f"↪️ فوروارد خودکار ثبت شد (#{_id}): {_p[0]} ← {_p[1]}"
            return "↪️ استفاده: .فوروارد خودکار <از> <به> [کلمه…] | لیست | حذف 1"

        # .قرعه کشی [لیست|ساخت عنوان = جایزه|شرکت id|قرعه id]
        if _norm in ("قرعه کشی", "قرعه‌کشی") or _norm.startswith(("قرعه کشی ", "قرعه‌کشی ")):
            rest = _norm.split(" ", 2)[-1].strip() if _norm.count(" ") >= 2 else ""
            if rest in ("", "لیست"):
                items = list_giveaways(db_path, user_id)
                if not items:
                    return "🎁 قرعه‌کشی‌ای نداری. ساخت: .قرعه کشی ساخت جشن = یک ماه اشتراک"
                return "🎁 قرعه‌کشی‌ها:\n" + "\n".join(
                    f"• #{i['id']} {i.get('title')} — جایزه: {i.get('prize')} — شرکت‌کننده: {i.get('entries', 0)}"
                    + (f" — برنده: {i.get('winner_id')}" if i.get('winner_id') else "")
                    for i in items)
            if rest.startswith("ساخت "):
                _spec = rest[5:].strip()
                if "=" in _spec:
                    _title, _prize = [s.strip() for s in _spec.split("=", 1)]
                    _id = create_giveaway(db_path, user_id, _title, _prize)
                    return f"🎁 قرعه‌کشی ساخته شد (#{_id}). شرکت: .قرعه کشی شرکت {_id}"
                return "🎁 استفاده: .قرعه کشی ساخت عنوان = جایزه"
            if rest.startswith("شرکت ") and rest[5:].strip().isdigit():
                _ok = enter_giveaway(db_path, int(rest[5:].strip()), user_id)
                return "🎁 در قرعه‌کشی ثبت شدی." if _ok else "🎁 ثبت نشد — قبلاً شرکت کردی یا قرعه‌کشی بسته است."
            if rest.startswith("قرعه ") and rest[5:].strip().isdigit():
                _w = draw_giveaway(db_path, int(rest[5:].strip()))
                return f"🎁 برنده: {_w}" if _w else "🎁 هنوز شرکت‌کننده‌ای نیست."
            return "🎁 استفاده: .قرعه کشی لیست | ساخت عنوان = جایزه | شرکت 1 | قرعه 1"

        # .کد تخفیف alias of .تخفیف
        if _norm == "کد تخفیف" or _norm.startswith("کد تخفیف "):
            rest = _norm[len("کد تخفیف"):].strip()
            if not rest:
                return "🏷️ استفاده: .کد تخفیف CIA20"
            info = validate_discount(db_path, rest)
            if not info:
                return "🏷️ این کد تخفیف وجود ندارد."
            if not info.get("valid"):
                return f"🏷️ {info.get('reason') or 'کد تخفیف معتبر نیست.'}"
            return f"🏷️ کد {info['code']} معتبر است: {info['percent']}٪ تخفیف."

        # .نماینده / .نمایندگی [وضعیت|بالادستی id]
        if _norm in ("نماینده", "نمایندگی") or _norm.startswith(("نماینده ", "نمایندگی ")):
            rest = _norm.split(" ", 1)[1].strip() if " " in _norm else ""
            if rest.startswith("بالادستی ") and rest[9:].strip().isdigit():
                set_reseller_parent(db_path, user_id, int(rest[9:].strip()))
                return "🤝 بالادستی نمایندگی ثبت شد."
            _down = reseller_downline(db_path, user_id)
            return (f"🤝 نمایندگی تو: سطح {reseller_level(db_path, user_id)} — "
                    f"زیردست: {len(_down)} نفر.\n"
                    "ثبت بالادستی: .نماینده بالادستی 123456 — جزئیات در مینی‌اپ ← ابزارها ← نمایندگی.")

        # .بکاپ (تنظیمات) — .بکاپ تنظیمات در user_features است
        if _norm == "بکاپ":
            return ("💾 بکاپ تنظیمات: .بکاپ تنظیمات\n"
                    "بکاپ خودکار دیتابیس کار ادمین است و در پنل ادمین مینی‌اپ انجام می‌شود.")

        # .2fa / .ورود دومرحله‌ای [وضعیت|فعال|بررسی کد|خاموش]
        if _low in ("2fa",) or _low.startswith("2fa ") or _norm.startswith("ورود دومرحله"):
            rest = _norm.split(" ", 1)[1].strip() if " " in _norm else ""
            if _norm.startswith("ورود"):
                rest = _norm[len("ورود دومرحله ای"):].strip() or _norm[len("ورود دومرحله‌ای"):].strip()
            if rest in ("فعال", "روشن", "setup"):
                _r = enable_2fa(db_path, user_id)
                return ("🔐 ورود دومرحله‌ای فعال شد. این کلید را در اپ Authenticator ثبت کن "
                        "(فقط همین‌جا نشان داده می‌شود):\n" + str(_r.get("uri") or _r.get("secret") or ""))
            if rest in ("خاموش", "غیرفعال"):
                disable_2fa(db_path, user_id)
                return "🔐 ورود دومرحله‌ای خاموش شد."
            if rest.startswith("بررسی ") and rest[6:].strip().isdigit():
                _ok = verify_user_2fa(db_path, user_id, rest[6:].strip())
                return "🔐 کد درست است ✅" if _ok else "🔐 کد نادرست است ❌"
            return ("🔐 ورود دومرحله‌ای: " + ("🟢 فعال" if is_2fa_enabled(db_path, user_id) else "⚪ غیرفعال")
                    + "\n.2fa فعال · .2fa بررسی 123456 · .2fa خاموش")

        # .سشن ها / .سشن‌ها
        if _norm in ("سشن ها", "سشن‌ها", "سشن"):
            _r = list_sessions(db_path)
            _items = [s for s in _r.get("sessions", [])
                      if str(s.get("user_id")) == str(user_id)] or _r.get("sessions", [])
            if not _items:
                return "📱 سشن فعالی ثبت نشده است."
            return "📱 سشن‌های سلف:\n" + "\n".join(
                f"• {s.get('tag') or s.get('id')} — {s.get('phone') or '—'} — انقضا: {s.get('expiry') or '—'}"
                for s in _items[:20])

        # .تگ [لیست|حذف id تگ|id تگ]
        if _norm == "تگ" or _norm.startswith("تگ "):
            rest = _norm[3:].strip()
            if rest in ("", "لیست"):
                items = list_tags(db_path, user_id)
                if not items:
                    return "🏷️ تگی نداری. افزودن: .تگ 123456 مشتری"
                return "🏷️ تگ‌ها:\n" + "\n".join(
                    f"• {i['target_id']}: {i['tag']}" for i in items)
            _p = rest.split(None, 2)
            if _p[0] == "حذف" and len(_p) == 3 and _p[1].isdigit():
                untag(db_path, user_id, int(_p[1]), _p[2])
                return "🏷️ تگ حذف شد."
            if len(_p) >= 2 and _p[0].isdigit():
                tag_user(db_path, user_id, int(_p[0]), rest.split(None, 1)[1])
                return "🏷️ تگ ثبت شد."
            return "🏷️ استفاده: .تگ لیست | .تگ 123456 مشتری | .تگ حذف 123456 مشتری"

        # .تبچی راهنما (اجرا در self.py است؛ اینجا فقط وضعیت‌خوانی امن)
        if _norm == "تبچی":
            return ("🔁 تبچی: .تبچی روشن ← روی پیام ریپلای ← .انتخاب تبچی 10\n"
                    ".تبچی وضعیت · .تبچی خاموش — فاصله ۵ تا ۱۴۴۰ دقیقه، بدون اسپم به غریبه‌ها.")


        # .تخفیف <کد>
        if body == "تخفیف" or body.startswith("تخفیف "):
            rest = _args(body[len("تخفیف"):])
            if not rest:
                return "🏷️ استفاده: .تخفیف CIA20"
            info = validate_discount(db_path, rest)
            if not info:
                return "🏷️ این کد تخفیف وجود ندارد."
            if not info.get("valid"):
                return f"🏷️ {info.get('reason') or 'کد تخفیف معتبر نیست.'}"
            return f"🏷️ کد {info['code']} معتبر است: {info['percent']}٪ تخفیف."
    except (ValueError, RuntimeError) as exc:
        return f"⚠️ {exc}"
    except Exception as exc:  # هرگز دیسپچر را نکُش
        return f"⚠️ خطای غیرمنتظره در اجرای دستور: {exc}"
    return None
