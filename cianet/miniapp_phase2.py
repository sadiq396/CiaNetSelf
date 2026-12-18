"""cianet/miniapp_phase2.py — Mini App Phase 2 API helpers (CiaNet Self v2).

Pure-stdlib helpers + a route table for the Phase 2 Mini App features
(plan §7, §8, §9, §12, §16, §19). This module never imports FastAPI,
Telethon or cianet.core, and never touches tokens / API_ID / API_HASH /
ADMIN_ID / passwords / secrets. It can be imported in isolation.

Wiring (done by the parent in web_panel.py, NOT here):
    from cianet import miniapp_phase2 as _p2
    for route in _p2.PHASE2_ROUTES:
        # register an inline FastAPI function that:
        #   * calls _miniapp_auth(request)  -> ctx (user_id, is_admin)
        #   * enforces route["admin"] via _miniapp_require_admin(ctx)
        #   * reads the JSON body ({} for GET)
        #   * returns route["handler"](_miniapp_db_path(), ctx["user_id"], body)
        #   * maps ValueError -> HTTP 400 with the Persian message

Handler contract:
    handler(db_path, user_id, body: dict) -> dict
    * user_id comes ONLY from auth (never from the body — a "user_id"
      key in the body is ignored).
    * user_id must be a positive int, otherwise ValueError.
    * Bad input raises ValueError with a Persian message.
    * Every handler calls ensure_phase2_tables(db_path) first
      (via the _with_tables wrapper).

cianet.phase2 (the sibling backend-services module) is imported LAZILY
inside _phase2(): if it is not present yet, every handler falls back to
the local SQLite implementation below and marks live-only actions
(translate / transcription / TTS / download) as "needs_phase2" instead
of failing. Nothing here fabricates a translation, a transcript or a
downloaded file.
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
import sqlite3
import string
import time
import urllib.parse
from datetime import datetime, timezone

# ─── Lazy import of the sibling services module ───────────────────────

_P2 = {"mod": None, "tried": False}


def _phase2():
    """Return the cianet.phase2 module, or None when it is not there yet."""
    if not _P2["tried"]:
        _P2["tried"] = True
        try:
            from cianet import phase2 as _p2
            _P2["mod"] = _p2
        except Exception:
            _P2["mod"] = None
    return _P2["mod"]


def phase2_available():
    """True when cianet.phase2 could be imported."""
    return _phase2() is not None


def _delegate(*names, args=(), kwargs=None):
    """Best-effort call into cianet.phase2.

    Tries each candidate function name in order with *args/**kwargs.
    Returns ("ok", value) on success, ("error", exc) when the service
    itself raised, or None when no candidate exists / the signatures
    differ (TypeError on every candidate). Callers fall back to the
    local SQLite implementation on None; on ("error", ValueError) they
    usually re-raise it (phase2's Persian message), on other errors
    they return {"ok": False, "error": str(exc)}.
    """
    mod = _phase2()
    if mod is None:
        return None
    kwargs = kwargs or {}
    saw_type_error = False
    for name in names:
        fn = getattr(mod, name, None)
        if not callable(fn):
            continue
        try:
            return ("ok", fn(*args, **kwargs))
        except TypeError:
            saw_type_error = True
            continue
        except Exception as exc:
            return ("error", exc)
    return None if saw_type_error else None


def _iso_to_epoch(value):
    """ISO datetime string -> epoch seconds (None when unparsable)."""
    if not value:
        return None
    try:
        text = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError):
        return None


def _epoch_to_iso(ts):
    """Epoch seconds -> ISO UTC string (None when unparsable)."""
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OverflowError):
        return None


def _service_tables(db_path):
    """Best-effort: create phase2's own tables too (needed for mirrors
    into friends/enemies/user_tags/... and for delegated reads)."""
    mod = _phase2()
    if mod is not None:
        try:
            mod.ensure_phase2_tables(db_path)
        except Exception:
            pass


def _mirror(db_path, sql, params=()):
    """Best-effort write into a phase2 table; never breaks the handler."""
    try:
        _service_tables(db_path)
        with _connect(db_path) as conn:
            conn.execute(sql, params)
    except Exception:
        pass


# ─── Small validation / DB helpers ────────────────────────────────────

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def _validate_user(user_id):
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        raise ValueError("آیدی کاربر نامعتبر است")
    if user_id <= 0:
        raise ValueError("آیدی کاربر نامعتبر است")
    return user_id


def _body(body):
    if body is None:
        return {}
    if not isinstance(body, dict):
        raise ValueError("بدنه درخواست باید یک آبجکت JSON باشد")
    return body


def _req_str(body, key, label, max_len=500):
    v = body.get(key)
    if v is None or str(v).strip() == "":
        raise ValueError(f"{label} را وارد کنید")
    v = str(v).strip()
    if len(v) > max_len:
        raise ValueError(f"{label} خیلی طولانی است")
    return v


def _opt_str(body, key, default="", max_len=500):
    v = body.get(key, default)
    if v is None:
        return default
    v = str(v).strip()
    return v[:max_len]


def _req_int(body, key, label, minimum=None, maximum=None):
    v = body.get(key)
    if v is None or (isinstance(v, str) and v.strip() == ""):
        raise ValueError(f"{label} را وارد کنید")
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{label} باید عدد باشد")
    if isinstance(n, bool):
        raise ValueError(f"{label} باید عدد باشد")
    if minimum is not None and n < minimum:
        raise ValueError(f"{label} نمی‌تواند کمتر از {minimum} باشد")
    if maximum is not None and n > maximum:
        raise ValueError(f"{label} نمی‌تواند بیشتر از {maximum} باشد")
    return n


def _opt_int(body, key, default=None, minimum=None, maximum=None):
    if body.get(key) is None:
        return default
    return _req_int(body, key, key, minimum=minimum, maximum=maximum)


def _opt_bool(body, key, default=False):
    v = body.get(key, default)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on")
    return bool(v)


def _connect(db_path):
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(db_path, sql, params=()):
    with _connect(db_path) as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(db_path, sql, params=()):
    rows = _rows(db_path, sql, params)
    return rows[0] if rows else None


# ─── Phase 2 tables (all created idempotently) ────────────────────────

_PHASE2_SCHEMA = [
    # ترجمه: کش کوتاه‌مدت ترجمه‌ها (متن + زبان مقصد یکتا نیست؛ صرفاً لاگ)
    "CREATE TABLE IF NOT EXISTS p2_translations ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  source_lang TEXT, target_lang TEXT, source_text TEXT,"
    "  translated_text TEXT, created_at TEXT)",
    # ویس به متن / متن به ویس: صف کارها
    "CREATE TABLE IF NOT EXISTS p2_voice_jobs ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  kind TEXT NOT NULL, file_id TEXT, local_path TEXT, text TEXT,"
    "  status TEXT DEFAULT 'queued', result TEXT, created_at TEXT)",
    # دانلودر: صف دانلود URL
    "CREATE TABLE IF NOT EXISTS p2_downloads ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  url TEXT NOT NULL, platform TEXT, status TEXT DEFAULT 'queued',"
    "  note TEXT, created_at TEXT)",
    # AFK
    "CREATE TABLE IF NOT EXISTS p2_afk ("
    "  user_id INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0,"
    "  message TEXT, since TEXT, updated_at TEXT)",
    # پاسخ خودکار ساده (بدون AI)
    "CREATE TABLE IF NOT EXISTS p2_auto_replies ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  trigger TEXT NOT NULL, reply TEXT NOT NULL,"
    "  enabled INTEGER DEFAULT 1, created_at TEXT)",
    # منشی خودکار
    "CREATE TABLE IF NOT EXISTS p2_secretary ("
    "  user_id INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0,"
    "  welcome_message TEXT, away_message TEXT, updated_at TEXT)",
    # تنظیمات گروه (ضداسپم و ...)
    "CREATE TABLE IF NOT EXISTS p2_group_settings ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  chat_id TEXT NOT NULL, anti_spam INTEGER DEFAULT 0,"
    "  anti_link INTEGER DEFAULT 0, warn_limit INTEGER DEFAULT 3,"
    "  mute_minutes INTEGER DEFAULT 10, updated_at TEXT,"
    "  UNIQUE(user_id, chat_id))",
    # فوروارد خودکار
    "CREATE TABLE IF NOT EXISTS p2_auto_forward ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  source_chat TEXT NOT NULL, target_chat TEXT NOT NULL,"
    "  enabled INTEGER DEFAULT 1, created_at TEXT)",
    # یادآور
    "CREATE TABLE IF NOT EXISTS p2_reminders ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  text TEXT NOT NULL, remind_at TEXT NOT NULL, chat_id TEXT,"
    "  done INTEGER DEFAULT 0, created_at TEXT)",
    # قرعه‌کشی
    "CREATE TABLE IF NOT EXISTS p2_giveaways ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  title TEXT NOT NULL, prize TEXT, winners_count INTEGER DEFAULT 1,"
    "  status TEXT DEFAULT 'open', winner TEXT, created_at TEXT)",
    "CREATE TABLE IF NOT EXISTS p2_giveaway_entries ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, giveaway_id INTEGER NOT NULL,"
    "  entrant_id INTEGER NOT NULL, entrant_name TEXT,"
    "  created_at TEXT, UNIQUE(giveaway_id, entrant_id))",
    # چرخ شانس (یک چرخش در روز)
    "CREATE TABLE IF NOT EXISTS p2_wheel_spins ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  prize TEXT NOT NULL, xp INTEGER DEFAULT 0, spin_date TEXT,"
    "  created_at TEXT)",
    # کد تخفیف
    "CREATE TABLE IF NOT EXISTS p2_discounts ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,"
    "  percent INTEGER NOT NULL, max_uses INTEGER DEFAULT 1,"
    "  uses INTEGER DEFAULT 0, expires_at TEXT, created_by INTEGER,"
    "  created_at TEXT)",
    # نمایندگی چند سطحی
    "CREATE TABLE IF NOT EXISTS p2_resellers ("
    "  user_id INTEGER PRIMARY KEY, referrer_id INTEGER,"
    "  code TEXT, created_at TEXT)",
    # گزارش هفتگی (ذخیره خلاصه تولیدشده)
    "CREATE TABLE IF NOT EXISTS p2_weekly_reports ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  week_start TEXT, summary_json TEXT, created_at TEXT)",
    # بکاپ
    "CREATE TABLE IF NOT EXISTS p2_backups ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  status TEXT DEFAULT 'queued', note TEXT, created_at TEXT)",
    # ورود دومرحله‌ای (2FA) — فقط هش/وضعیت؛ رمز TOTP با TOTP استاندارد
    "CREATE TABLE IF NOT EXISTS p2_twofa ("
    "  user_id INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0,"
    "  secret_b32 TEXT, created_at TEXT, updated_at TEXT)",
    # سشن‌های تلگرام (ثبت‌شده؛ لیست زنده با phase2/Telethon می‌آید)
    "CREATE TABLE IF NOT EXISTS p2_sessions ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  device TEXT, platform TEXT, ip TEXT, last_active TEXT,"
    "  current INTEGER DEFAULT 0, created_at TEXT)",
    # سطح / XP
    "CREATE TABLE IF NOT EXISTS p2_xp ("
    "  user_id INTEGER PRIMARY KEY, xp INTEGER DEFAULT 0,"
    "  updated_at TEXT)",
    # دوست‌ها
    "CREATE TABLE IF NOT EXISTS p2_friends ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  friend_id INTEGER NOT NULL, friend_name TEXT, created_at TEXT,"
    "  UNIQUE(user_id, friend_id))",
    # دشمن‌ها (نسخه امن: فقط جواب خنثی، با محدودیت نرخ در سلف‌بات)
    "CREATE TABLE IF NOT EXISTS p2_enemies ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  target_id INTEGER NOT NULL, target_name TEXT, reason TEXT,"
    "  until TEXT, created_at TEXT, UNIQUE(user_id, target_id))",
    # تنظیمات عمومی فاز ۲ (جواب دشمن و ...)
    "CREATE TABLE IF NOT EXISTS p2_settings ("
    "  user_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT,"
    "  updated_at TEXT, PRIMARY KEY(user_id, key))",
    # آمار و تگ
    "CREATE TABLE IF NOT EXISTS p2_tags ("
    "  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
    "  ref_id TEXT NOT NULL, tag TEXT NOT NULL, created_at TEXT)",
    # ایموجی پرمیوم (نگاشت کلید -> ایموجی/ایموجی سفارشی تلگرام)
    "CREATE TABLE IF NOT EXISTS p2_premium_emoji ("
    "  key TEXT PRIMARY KEY, emoji TEXT, custom_emoji_id TEXT,"
    "  updated_at TEXT)",
]


def ensure_phase2_tables(db_path):
    """Create all Phase 2 tables if missing. Safe to call often.

    Also creates phase2's own tables (best-effort) so delegated
    services and mirrors always find their tables.
    """
    with _connect(db_path) as conn:
        for stmt in _PHASE2_SCHEMA:
            conn.execute(stmt)
    _service_tables(db_path)


def _with_tables(fn):
    """Wrap a handler so its tables exist before it runs."""

    def wrapped(db_path, user_id, body):
        ensure_phase2_tables(db_path)
        return fn(db_path, user_id, body)

    wrapped.__name__ = fn.__name__
    wrapped.__doc__ = fn.__doc__
    return wrapped


# ─── Generic per-user CRUD helpers ────────────────────────────────────

def _list_owned(db_path, table, user_id, order="id DESC"):
    return _rows(
        db_path,
        f"SELECT * FROM {table} WHERE user_id = ? ORDER BY {order}",
        (user_id,),
    )


def _delete_owned(db_path, table, user_id, row_id):
    with _connect(db_path) as conn:
        cur = conn.execute(
            f"DELETE FROM {table} WHERE id = ? AND user_id = ?",
            (row_id, user_id),
        )
        if cur.rowcount == 0:
            raise ValueError("موردی با این شناسه برای شما پیدا نشد")
    return {"ok": True}


def _xp_level(xp):
    """Level from XP — same formula as phase2._level_for_xp:
    level = floor(sqrt(xp/100)) + 1; XP for next level = 100*level^2.
    Returns (level, xp_in_level, xp_to_next)."""
    xp = max(0, int(xp or 0))
    level = int(math.floor(math.sqrt(xp / 100.0))) + 1
    next_level_xp = 100 * level * level
    prev_level_xp = 100 * (level - 1) * (level - 1)
    return level, xp - prev_level_xp, next_level_xp - xp


def add_xp(db_path, user_id, amount, reason=""):
    """Add XP to a user. Returns {xp, level, xp_in_level, xp_to_next}."""
    _validate_user(user_id)
    ensure_phase2_tables(db_path)
    amount = int(amount)
    delegated = _delegate("add_xp", args=(db_path, user_id, amount),
                          kwargs={"reason": reason or None})
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], dict):
        d = dict(delegated[1])
        total = int(d.get("xp") or 0)
        level, in_level, to_next = _xp_level(total)
        return {"ok": True, "xp": total, "level": level,
                "xp_in_level": in_level, "xp_to_next": to_next,
                "reason": reason or ""}
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_xp (user_id, xp, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " xp = p2_xp.xp + excluded.xp, updated_at = excluded.updated_at",
            (user_id, amount, _now()),
        )
        row = conn.execute(
            "SELECT xp FROM p2_xp WHERE user_id = ?", (user_id,)
        ).fetchone()
    total = int(row["xp"]) if row else 0
    level, in_level, to_next = _xp_level(total)
    return {"ok": True, "xp": total, "level": level,
            "xp_in_level": in_level, "xp_to_next": to_next,
            "reason": reason or ""}


# ─── 1) ترجمه ─────────────────────────────────────────────────────────

@_with_tables
def translate(db_path, user_id, body):
    """POST /translate — ترجمه متن به زبان مقصد."""
    _validate_user(user_id)
    body = _body(body)
    text = _req_str(body, "text", "متن", max_len=2000)
    target = _opt_str(body, "target_lang", "fa", 10).lower() or "fa"
    source = _opt_str(body, "source_lang", "auto", 10).lower() or "auto"
    if target not in ("fa", "en", "ar", "tr"):
        raise ValueError("زبان مقصد پشتیبانی نمی‌شود — fa ،en ،ar ،tr")
    delegated = _delegate("translate_text",
                          args=(text, target, source))
    if delegated and delegated[0] == "ok":
        result = delegated[1]
        if isinstance(result, dict):
            translated = result.get("translated_text") or result.get("text") or ""
        else:
            translated = str(result or "")
        if not translated:
            return {"ok": False,
                    "error": "ترجمه‌ای برگردانده نشد — دوباره تلاش کنید"}
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO p2_translations (user_id, source_lang,"
                " target_lang, source_text, translated_text, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, source, target, text, translated, _now()),
            )
        return {"ok": True, "translated_text": translated,
                "target_lang": target, "source_lang": source}
    if delegated and delegated[0] == "error":
        return {"ok": False, "error": str(delegated[1])}
    # بدون phase2: ترجمه ساخته نمی‌شود؛ فقط راهنما برمی‌گردد.
    return {"ok": False, "needs_phase2": True,
            "error": "سرویس ترجمه هنوز فعال نشده است — ماژول phase2 لازم است",
            "hint": "متن را در سلف‌بات با دستور .ترجمه بفرستید"}


# ─── 2) ویس به متن / متن به ویس ───────────────────────────────────────

@_with_tables
def voice_status(db_path, user_id, body):
    """GET /voice/status — وضعیت سرویس ویس و صف کارهای کاربر."""
    _validate_user(user_id)
    jobs = _rows(
        db_path,
        "SELECT * FROM p2_voice_jobs WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (user_id,),
    )
    return {"ok": True, "phase2_available": phase2_available(),
            "jobs": jobs,
            "note": "برای تبدیل ویس، ویس را به سلف‌بات بفرستید یا فایل را انتخاب کنید"}


@_with_tables
def voice_transcribe(db_path, user_id, body):
    """POST /voice/transcribe — تبدیل ویس به متن.

    فقط وقتی یک مسیر فایل محلی (local_path) داده شده و phase2 موجود
    است، رونویسی واقعی انجام می‌شود. در غیر این صورت، دستورالعمل
    «ویس را به سلف‌بات بفرست» برمی‌گردد — هیچ متنی ساخته نمی‌شود.
    """
    _validate_user(user_id)
    body = _body(body)
    file_id = _opt_str(body, "file_id", "", 200)
    local_path = _opt_str(body, "local_path", "", 500)
    message_id = _opt_int(body, "message_id", None, minimum=1)
    if local_path:
        delegated = _delegate("transcribe_voice_file",
                              args=(local_path, "fa-IR"))
        if delegated and delegated[0] == "ok":
            text = delegated[1] if isinstance(delegated[1], str) else (
                delegated[1].get("text") if isinstance(delegated[1], dict) else "")
            text = str(text or "").strip()
            with _connect(db_path) as conn:
                conn.execute(
                    "INSERT INTO p2_voice_jobs (user_id, kind, file_id,"
                    " local_path, status, result, created_at)"
                    " VALUES (?, 'stt', ?, ?, 'done', ?, ?)",
                    (user_id, file_id or None, local_path, text, _now()),
                )
            return {"ok": True, "text": text}
        if delegated and delegated[0] == "error":
            return {"ok": False, "error": str(delegated[1])}
        return {"ok": False, "needs_phase2": True,
                "error": "رونویسی ویس هنوز فعال نشده است — ماژول phase2 لازم است"}
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_voice_jobs (user_id, kind, file_id, status,"
            " result, created_at) VALUES (?, 'stt', ?, 'waiting_file', ?, ?)",
            (user_id, file_id or None,
             "منتظر دریافت ویس از سلف‌بات", _now()),
        )
    return {"ok": True, "status": "waiting_file",
            "instruction": "ویس را به سلف‌بات بفرستید (یا در سلف‌بات روی ویس ریپلای بزنید و بنویسید .ویس به متن)؛ بعد از دریافت، متن آن اینجا نمایش داده می‌شود",
            "file_id": file_id or None, "message_id": message_id}


@_with_tables
def text_to_voice(db_path, user_id, body):
    """POST /voice/tts — تبدیل متن به ویس (صف؛ تولید واقعی با phase2)."""
    _validate_user(user_id)
    body = _body(body)
    text = _req_str(body, "text", "متن", max_len=1000)
    voice = _opt_str(body, "voice", "default", 50)
    lang = _opt_str(body, "lang", "fa", 10).lower() or "fa"
    if lang not in ("fa", "en", "ar", "tr"):
        lang = "fa"
    delegated = _delegate("text_to_voice", args=(text, lang))
    if delegated and delegated[0] == "ok":
        path = delegated[1] if isinstance(delegated[1], str) else (
            delegated[1].get("audio_path") if isinstance(delegated[1], dict) else "")
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO p2_voice_jobs (user_id, kind, text, status,"
                " result, created_at) VALUES (?, 'tts', ?, 'done', ?, ?)",
                (user_id, text, str(path or ""), _now()),
            )
        return {"ok": True, "audio_path": str(path or ""),
                "note": "فایل صوتی ساخته شد؛ سلف‌بات آن را برای شما می‌فرستد"}
    if delegated and delegated[0] == "error":
        return {"ok": False, "error": str(delegated[1])}
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_voice_jobs (user_id, kind, text, status,"
            " result, created_at) VALUES (?, 'tts', ?, 'queued', ?, ?)",
            (user_id, text, "در صف تولید ویس", _now()),
        )
    return {"ok": True, "status": "queued",
            "note": "درخواست تبدیل به ویس در صف قرار گرفت؛ تولید واقعی بعد از فعال شدن ماژول phase2 انجام می‌شود"}


# ─── 3) دانلودر ──────────────────────────────────────────────────────

SUPPORTED_PLATFORMS = ("instagram", "youtube", "tiktok", "telegram", "other")


@_with_tables
def download_request(db_path, user_id, body):
    """POST /download — اعتبارسنجی URL + ثبت در صف دانلود.

    فقط URL اعتبارسنجی و در صف ثبت می‌شود؛ دانلود واقعی سرورساید با
    phase2 انجام می‌شود و هیچ فایلی اینجا ساخته نمی‌شود.
    """
    _validate_user(user_id)
    body = _body(body)
    url = _req_str(body, "url", "لینک", max_len=1000)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("لینک نامعتبر است — باید با http یا https شروع شود")
    host = parsed.netloc.lower()
    if host.startswith("instagram.com") or host.endswith(".instagram.com"):
        platform = "instagram"
    elif "youtube.com" in host or host == "youtu.be":
        platform = "youtube"
    elif "tiktok.com" in host:
        platform = "tiktok"
    elif "t.me" in host:
        platform = "telegram"
    else:
        platform = "other"
    delegated = None  # دانلود هم‌زمان انجام نمی‌شود؛ فقط در صف ثبت می‌شود.
    status = "queued"
    note = "در صف دانلود قرار گرفت"
    if delegated and delegated[0] == "error":
        note = "در صف ثبت شد؛ سرویس دانلود فعلاً در دسترس نیست"
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_downloads (user_id, url, platform, status,"
            " note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, url, platform, status, note, _now()),
        )
        job_id = cur.lastrowid
    return {"ok": True, "id": job_id, "platform": platform,
            "status": status, "note": note,
            "needs_phase2": not phase2_available()}


@_with_tables
def download_list(db_path, user_id, body):
    """GET /download/list — صف دانلودهای کاربر."""
    _validate_user(user_id)
    return {"ok": True, "items": _list_owned(db_path, "p2_downloads", user_id)}


# ─── 4) فونت‌ساز ─────────────────────────────────────────────────────

_FONT_MAPS = {}
_LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
_FONT_ALPHABETS = {
    # bold
    "bold": "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    # italic
    "italic": "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧0123456789",
    # monospace
    "mono": "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    # script
    "script": "𝒜ℬ𝒞𝒟ℰℱ𝒢ℋℐ𝒥𝒦ℒℳ𝒩𝒪𝒫𝒬ℛ𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵𝒶𝒷𝒸𝒹ℯ𝒻ℊ𝒽𝒾𝒿𝓀𝓁𝓂𝓃ℴ𝓅𝓆𝓇𝓈𝓉𝓊𝓋𝓌𝓍𝓎𝓏0123456789",
    # circled
    "circled": "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ⓪①②③④⑤⑥⑦⑧⑨",
}
for _name, _alpha in _FONT_ALPHABETS.items():
    if len(_alpha) == len(_LATIN):
        _FONT_MAPS[_name] = dict(zip(_LATIN, _alpha))


@_with_tables
def font_make(db_path, user_id, body):
    """POST /font — فونت‌ساز: متن لاتین/عدد را به استایل یونیکد تبدیل می‌کند.

    حروف فارسی بدون تغییر می‌مانند (یونیکد برای آن‌ها استایل ندارد).
    """
    _validate_user(user_id)
    body = _body(body)
    text = _req_str(body, "text", "متن", max_len=500)
    style = _opt_str(body, "style", "bold", 20).lower()
    if style == "all":
        styles = {}
        mod = _phase2()
        names = []
        if mod is not None:
            try:
                names = list(getattr(mod, "FANCY_STYLES", {}) or {})
            except Exception:
                names = []
        for name in names or sorted(_FONT_MAPS):
            delegated = _delegate("fancy_text", args=(text, name))
            if delegated and delegated[0] == "ok":
                styles[name] = str(delegated[1])
            elif name in _FONT_MAPS:
                styles[name] = "".join(_FONT_MAPS[name].get(ch, ch) for ch in text)
        if not styles:
            styles = {name: "".join(m.get(ch, ch) for ch in text)
                      for name, m in _FONT_MAPS.items()}
        return {"ok": True, "text": text, "styles": styles}
    delegated = _delegate("fancy_text", args=(text, style))
    if delegated and delegated[0] == "ok":
        return {"ok": True, "style": style, "text": str(delegated[1]),
                "styles_available": sorted(_FONT_MAPS)}
    if style not in _FONT_MAPS:
        raise ValueError("استایل فونت نامعتبر است — bold ،italic ،mono ،script ،circled یا all")
    mapping = _FONT_MAPS[style]
    return {"ok": True, "style": style,
            "text": "".join(mapping.get(ch, ch) for ch in text),
            "styles_available": sorted(_FONT_MAPS)}


# ─── 5) AFK ─────────────────────────────────────────────────────────

@_with_tables
def afk_get(db_path, user_id, body):
    """GET /afk — وضعیت AFK کاربر."""
    _validate_user(user_id)
    delegated = _delegate("get_afk", args=(db_path, user_id))
    if delegated and delegated[0] == "ok":
        d = delegated[1]
        if not d:
            return {"ok": True, "afk": {"enabled": False, "message": ""}}
        return {"ok": True, "afk": {
            "enabled": True, "message": d.get("message") or "",
            "until_ts": d.get("until_ts"), "since": d.get("set_at")}}
    row = _one(db_path, "SELECT * FROM p2_afk WHERE user_id = ?", (user_id,))
    return {"ok": True, "afk": row or {"enabled": False, "message": ""}}


@_with_tables
def afk_set(db_path, user_id, body):
    """POST /afk — روشن/خاموش کردن AFK با پیام دلخواه."""
    _validate_user(user_id)
    body = _body(body)
    enabled = _opt_bool(body, "enabled", False)
    message = _opt_str(body, "message", "", 300)
    if _phase2() is not None:
        if enabled:
            delegated = _delegate("set_afk", args=(db_path, user_id),
                                  kwargs={"message": message or None})
        else:
            delegated = _delegate("clear_afk", args=(db_path, user_id))
        if delegated and delegated[0] == "ok":
            return {"ok": True, "enabled": enabled, "message": message}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_afk (user_id, enabled, message, since, updated_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,"
            " message=excluded.message,"
            " since=CASE WHEN excluded.enabled=1 THEN excluded.since ELSE NULL END,"
            " updated_at=excluded.updated_at",
            (user_id, 1 if enabled else 0, message,
             _now() if enabled else None, _now()),
        )
    return {"ok": True, "enabled": enabled, "message": message}


# ─── 6) پاسخ خودکار ─────────────────────────────────────────────────

@_with_tables
def auto_replies_list(db_path, user_id, body):
    """GET /auto-replies — لیست پاسخ‌های خودکار کاربر."""
    _validate_user(user_id)
    delegated = _delegate("list_auto_replies", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        items = [{"id": it.get("id"), "trigger": it.get("keyword"),
                  "reply": it.get("reply"), "tag": it.get("tag"),
                  "created_at": it.get("created_at")}
                 for it in delegated[1]]
        return {"ok": True, "items": items}
    return {"ok": True, "items": _list_owned(db_path, "p2_auto_replies", user_id)}


@_with_tables
def auto_replies_add(db_path, user_id, body):
    """POST /auto-replies — افزودن پاسخ خودکار ساده (بدون AI)."""
    _validate_user(user_id)
    body = _body(body)
    trigger = _req_str(body, "trigger", "کلمه محرک", max_len=200)
    reply = _req_str(body, "reply", "پاسخ", max_len=1000)
    if _phase2() is not None:
        delegated = _delegate("add_auto_reply",
                              args=(db_path, user_id, trigger, reply))
        if delegated and delegated[0] == "ok":
            return {"ok": True, "id": delegated[1],
                    "trigger": trigger, "reply": reply}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_auto_replies (user_id, trigger, reply,"
            " enabled, created_at) VALUES (?, ?, ?, 1, ?)",
            (user_id, trigger, reply, _now()),
        )
        row_id = cur.lastrowid
    return {"ok": True, "id": row_id, "trigger": trigger, "reply": reply}


@_with_tables
def auto_replies_delete(db_path, user_id, body):
    """POST /auto-replies/delete — حذف یک پاسخ خودکار."""
    _validate_user(user_id)
    body = _body(body)
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    if _phase2() is not None:
        delegated = _delegate("delete_auto_reply", args=(db_path, user_id, row_id))
        if delegated and delegated[0] == "ok":
            if not delegated[1]:
                raise ValueError("موردی با این شناسه برای شما پیدا نشد")
            return {"ok": True}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    return _delete_owned(db_path, "p2_auto_replies", user_id, row_id)


# ─── 7) منشی خودکار ─────────────────────────────────────────────────

@_with_tables
def secretary_get(db_path, user_id, body):
    """GET /secretary — تنظیمات منشی خودکار."""
    _validate_user(user_id)
    out = {"enabled": False, "welcome_message": "", "away_message": "",
           "work_start": "09:00", "work_end": "18:00"}
    delegated = _delegate("get_secretary_settings", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], dict):
        d = delegated[1]
        out.update({"enabled": bool(d.get("enabled")),
                    "work_start": d.get("work_start") or "09:00",
                    "work_end": d.get("work_end") or "18:00",
                    "away_message": d.get("default_reply") or "",
                    "welcome_message": d.get("welcome_message") or "",
                    "enabled_until": d.get("enabled_until"),
                    "remaining_seconds": d.get("remaining_seconds")})
    row = _one(db_path, "SELECT * FROM p2_secretary WHERE user_id = ?",
               (user_id,))
    if row:
        out["welcome_message"] = row.get("welcome_message") or out["welcome_message"]
        if not (delegated and delegated[0] == "ok"):
            out.update({"enabled": bool(row.get("enabled")),
                        "away_message": row.get("away_message") or ""})
    return {"ok": True, "secretary": out}


@_with_tables
def secretary_set(db_path, user_id, body):
    """POST /secretary — ذخیره تنظیمات منشی خودکار."""
    _validate_user(user_id)
    body = _body(body)
    enabled = _opt_bool(body, "enabled", False)
    welcome = _opt_str(body, "welcome_message", "", 500)
    away = _opt_str(body, "away_message", "", 500)
    work_start = _opt_str(body, "work_start", "09:00", 5)
    work_end = _opt_str(body, "work_end", "18:00", 5)
    for value in (work_start, work_end):
        if not re.fullmatch(r"\d{2}:\d{2}", value or ""):
            raise ValueError("ساعت کاری باید به شکل HH:MM باشد (مثلاً 09:00)")
    if _phase2() is not None:
        delegated = _delegate(
            "set_secretary_settings",
            args=(db_path, user_id, enabled, work_start, work_end, away),
            kwargs={"welcome_message": welcome})
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
        if "duration_hours" in body and body.get("duration_hours") is not None:
            _h = body.get("duration_hours")
            if not isinstance(_h, int) or not 0 <= _h <= 12:
                raise ValueError("مدت منشی باید بین 1 تا 12 ساعت باشد")
            delegated = _delegate(
                "set_secretary_duration", args=(db_path, user_id, _h))
            if delegated and delegated[0] == "error":
                raise ValueError(str(delegated[1]))
            enabled = True
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_secretary (user_id, enabled, welcome_message,"
            " away_message, updated_at) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled,"
            " welcome_message=excluded.welcome_message,"
            " away_message=excluded.away_message,"
            " updated_at=excluded.updated_at",
            (user_id, 1 if enabled else 0, welcome, away, _now()),
        )
    return {"ok": True, "enabled": enabled,
            "welcome_message": welcome, "away_message": away,
            "work_start": work_start, "work_end": work_end}


# ─── 8) تنظیمات گروه (ضداسپم) ───────────────────────────────────────

@_with_tables
def group_settings_get(db_path, user_id, body):
    """GET /group-settings — تنظیمات گروه‌ها (chat_id اختیاری؛ بدون آن همه)."""
    _validate_user(user_id)
    body = _body(body)
    chat_id = _opt_str(body, "chat_id", "", 100)
    if chat_id:
        merged = {"chat_id": chat_id, "anti_spam": False, "anti_link": False,
                  "warn_limit": 3, "mute_minutes": 10, "welcome_text": None,
                  "slow_mode": 0}
        delegated = None
        try:
            chat_int = int(chat_id)
        except (TypeError, ValueError):
            chat_int = None
        if chat_int is not None:
            delegated = _delegate("get_group_settings", args=(db_path, chat_int))
            if delegated and delegated[0] == "ok" and isinstance(delegated[1], dict):
                d = delegated[1]
                merged.update({"anti_spam": bool(d.get("anti_spam")),
                               "welcome_text": d.get("welcome_text"),
                               "slow_mode": int(d.get("slow_mode") or 0)})
        row = _one(db_path,
                   "SELECT * FROM p2_group_settings WHERE user_id = ? AND chat_id = ?",
                   (user_id, chat_id))
        if row:
            merged.update({"anti_link": bool(row.get("anti_link")),
                           "warn_limit": int(row.get("warn_limit") or 3),
                           "mute_minutes": int(row.get("mute_minutes") or 10)})
            if delegated is None or delegated[0] != "ok":
                merged["anti_spam"] = bool(row.get("anti_spam"))
        return {"ok": True, "settings": merged}
    return {"ok": True,
            "items": _list_owned(db_path, "p2_group_settings", user_id)}


@_with_tables
def group_settings_set(db_path, user_id, body):
    """POST /group-settings — ذخیره ضداسپم/ضدلینک یک گروه."""
    _validate_user(user_id)
    body = _body(body)
    chat_id = _req_str(body, "chat_id", "شناسه گروه", max_len=100)
    anti_spam = _opt_bool(body, "anti_spam", False)
    anti_link = _opt_bool(body, "anti_link", False)
    warn_limit = _opt_int(body, "warn_limit", 3, minimum=1, maximum=10)
    mute_minutes = _opt_int(body, "mute_minutes", 10, minimum=1, maximum=1440)
    welcome_text = _opt_str(body, "welcome_text", "", 500)
    slow_mode = _opt_int(body, "slow_mode", 0, minimum=0, maximum=3600)
    try:
        chat_int = int(chat_id)
    except (TypeError, ValueError):
        chat_int = None
    if chat_int is not None and _phase2() is not None:
        delegated = _delegate(
            "set_group_settings", args=(db_path, chat_int),
            kwargs={"anti_spam": anti_spam,
                    "welcome_text": welcome_text or None,
                    "slow_mode": slow_mode})
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_group_settings (user_id, chat_id, anti_spam,"
            " anti_link, warn_limit, mute_minutes, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(user_id, chat_id) DO UPDATE SET"
            " anti_spam=excluded.anti_spam, anti_link=excluded.anti_link,"
            " warn_limit=excluded.warn_limit,"
            " mute_minutes=excluded.mute_minutes,"
            " updated_at=excluded.updated_at",
            (user_id, chat_id, 1 if anti_spam else 0, 1 if anti_link else 0,
             warn_limit, mute_minutes, _now()),
        )
    return {"ok": True, "chat_id": chat_id, "anti_spam": anti_spam,
            "anti_link": anti_link, "warn_limit": warn_limit,
            "mute_minutes": mute_minutes, "welcome_text": welcome_text,
            "slow_mode": slow_mode}


# ─── 9) فوروارد خودکار ──────────────────────────────────────────────

@_with_tables
def auto_forward_list(db_path, user_id, body):
    """GET /auto-forward — قوانین فوروارد خودکار."""
    _validate_user(user_id)
    delegated = _delegate("list_forward_rules", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        items = [{"id": it.get("id"),
                  "source_chat": str(it.get("from_chat")),
                  "target_chat": str(it.get("to_chat")),
                  "keywords": it.get("keywords") or [],
                  "enabled": True, "created_at": it.get("created_at")}
                 for it in delegated[1]]
        return {"ok": True, "items": items}
    return {"ok": True, "items": _list_owned(db_path, "p2_auto_forward", user_id)}


@_with_tables
def auto_forward_add(db_path, user_id, body):
    """POST /auto-forward — افزودن قانون فوروارد (مبدا -> مقصد)."""
    _validate_user(user_id)
    body = _body(body)
    source = _req_str(body, "source_chat", "چت مبدا", max_len=100)
    target = _req_str(body, "target_chat", "چت مقصد", max_len=100)
    if source == target:
        raise ValueError("چت مبدا و مقصد نمی‌توانند یکی باشند")
    keywords = body.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [k.strip() for k in keywords.split(",") if k.strip()]
    if not isinstance(keywords, list):
        raise ValueError("کلمات کلیدی باید لیست باشند")
    try:
        src_int, tgt_int = int(source), int(target)
    except (TypeError, ValueError):
        src_int = tgt_int = None
    if src_int is not None and _phase2() is not None:
        delegated = _delegate(
            "add_forward_rule",
            args=(db_path, user_id, src_int, tgt_int),
            kwargs={"keywords": [str(k)[:100] for k in keywords]})
        if delegated and delegated[0] == "ok":
            return {"ok": True, "id": delegated[1],
                    "source_chat": source, "target_chat": target,
                    "keywords": keywords}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_auto_forward (user_id, source_chat, target_chat,"
            " enabled, created_at) VALUES (?, ?, ?, 1, ?)",
            (user_id, source, target, _now()),
        )
        row_id = cur.lastrowid
    return {"ok": True, "id": row_id, "source_chat": source,
            "target_chat": target, "keywords": keywords}


@_with_tables
def auto_forward_delete(db_path, user_id, body):
    """POST /auto-forward/delete — حذف قانون فوروارد."""
    _validate_user(user_id)
    body = _body(body)
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    if _phase2() is not None:
        delegated = _delegate("delete_forward_rule",
                              args=(db_path, user_id, row_id))
        if delegated and delegated[0] == "ok":
            if not delegated[1]:
                raise ValueError("موردی با این شناسه برای شما پیدا نشد")
            return {"ok": True}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    return _delete_owned(db_path, "p2_auto_forward", user_id, row_id)


# ─── 10) یادآور ─────────────────────────────────────────────────────

@_with_tables
def reminders_list(db_path, user_id, body):
    """GET /reminders — یادآورهای کاربر (فعال‌ها اول)."""
    _validate_user(user_id)
    delegated = _delegate("list_reminders", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        items = []
        for it in delegated[1]:
            d = dict(it)
            d["remind_at"] = _epoch_to_iso(d.get("remind_ts")) or d.get("remind_at")
            items.append(d)
        items.sort(key=lambda r: (bool(r.get("done")), r.get("remind_at") or ""))
        return {"ok": True, "items": items}
    items = _rows(
        db_path,
        "SELECT * FROM p2_reminders WHERE user_id = ?"
        " ORDER BY done ASC, remind_at ASC",
        (user_id,),
    )
    return {"ok": True, "items": items}


@_with_tables
def reminders_add(db_path, user_id, body):
    """POST /reminders — افزودن یادآور (remind_at به ISO، مثل 2026-12-11T10:00:00Z)."""
    _validate_user(user_id)
    body = _body(body)
    text = _req_str(body, "text", "متن یادآور", max_len=500)
    remind_at = _req_str(body, "remind_at", "زمان یادآور", max_len=50)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?",
                        remind_at):
        raise ValueError("زمان یادآور نامعتبر است — مثل 2026-12-11T10:00:00Z")
    chat_id = _opt_str(body, "chat_id", "", 100)
    if _phase2() is not None:
        epoch = _iso_to_epoch(remind_at)
        if epoch is None:
            raise ValueError("زمان یادآور نامعتبر است — مثل 2026-12-11T10:00:00Z")
        delegated = _delegate("add_reminder", args=(db_path, user_id, text, epoch))
        if delegated and delegated[0] == "ok":
            return {"ok": True, "id": delegated[1], "text": text,
                    "remind_at": remind_at}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_reminders (user_id, text, remind_at, chat_id,"
            " done, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (user_id, text, remind_at, chat_id or None, _now()),
        )
        row_id = cur.lastrowid
    return {"ok": True, "id": row_id, "text": text, "remind_at": remind_at}


@_with_tables
def reminders_delete(db_path, user_id, body):
    """POST /reminders/delete — حذف یادآور."""
    _validate_user(user_id)
    body = _body(body)
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    if _phase2() is not None:
        delegated = _delegate("delete_reminder", args=(db_path, user_id, row_id))
        if delegated and delegated[0] == "ok":
            if not delegated[1]:
                raise ValueError("موردی با این شناسه برای شما پیدا نشد")
            return {"ok": True}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    return _delete_owned(db_path, "p2_reminders", user_id, row_id)


@_with_tables
def reminders_due(db_path, user_id, body):
    """GET /reminders/due — یادآورهای سررسیدشده و انجام‌نشده."""
    _validate_user(user_id)
    delegated = _delegate("due_reminders", args=(db_path,))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        items = [it for it in delegated[1]
                 if int(it.get("user_id") or 0) == user_id]
        for it in items:
            it["remind_at"] = _epoch_to_iso(it.get("remind_ts"))
        return {"ok": True, "items": items, "count": len(items)}
    items = _rows(
        db_path,
        "SELECT * FROM p2_reminders WHERE user_id = ? AND done = 0"
        " AND remind_at <= ? ORDER BY remind_at ASC",
        (user_id, _now()),
    )
    return {"ok": True, "items": items, "count": len(items)}


# ─── 11) قرعه‌کشی ───────────────────────────────────────────────────

@_with_tables
def giveaway_create(db_path, user_id, body):
    """POST /giveaway/create — ساخت قرعه‌کشی."""
    _validate_user(user_id)
    body = _body(body)
    title = _req_str(body, "title", "عنوان قرعه‌کشی", max_len=200)
    prize = _opt_str(body, "prize", "", 200)
    winners = _opt_int(body, "winners_count", 1, minimum=1, maximum=20)
    if _phase2() is not None:
        ends_ts = None
        ends_at = _opt_str(body, "ends_at", "", 50)
        if ends_at:
            ends_ts = _iso_to_epoch(ends_at)
            if ends_ts is None:
                raise ValueError("زمان پایان قرعه‌کشی نامعتبر است")
        delegated = _delegate(
            "create_giveaway",
            args=(db_path, user_id, title, prize or "🎁 جایزه"),
            kwargs={"ends_ts": ends_ts})
        if delegated and delegated[0] == "ok":
            return {"ok": True, "id": delegated[1], "title": title,
                    "prize": prize, "winners_count": winners,
                    "status": "open",
                    "note": "قرعه‌کشی phase2 فقط یک برنده انتخاب می‌کند؛ تعداد برنده در Mini App ثبت شد"}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_giveaways (user_id, title, prize,"
            " winners_count, status, created_at)"
            " VALUES (?, ?, ?, ?, 'open', ?)",
            (user_id, title, prize, winners, _now()),
        )
        row_id = cur.lastrowid
    return {"ok": True, "id": row_id, "title": title,
            "prize": prize, "winners_count": winners, "status": "open"}


@_with_tables
def giveaway_list(db_path, user_id, body):
    """GET /giveaway/list — قرعه‌کشی‌های کاربر + تعداد شرکت‌کننده‌ها."""
    _validate_user(user_id)
    delegated = _delegate("list_giveaways", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        items = []
        for it in delegated[1]:
            d = dict(it)
            d["status"] = "drawn" if d.get("drawn") else "open"
            d["winner"] = d.get("winner_id")
            d["winners_count"] = 1
            items.append(d)
        return {"ok": True, "items": items}
    items = _rows(
        db_path,
        "SELECT g.*, (SELECT COUNT(*) FROM p2_giveaway_entries e"
        " WHERE e.giveaway_id = g.id) AS entries"
        " FROM p2_giveaways g WHERE g.user_id = ? ORDER BY g.id DESC",
        (user_id,),
    )
    return {"ok": True, "items": items}


@_with_tables
def giveaway_enter(db_path, user_id, body):
    """POST /giveaway/enter — شرکت در قرعه‌کشی (با آیدی خود کاربر)."""
    _validate_user(user_id)
    body = _body(body)
    gid = _req_int(body, "giveaway_id", "شناسه قرعه‌کشی", minimum=1)
    name = _opt_str(body, "entrant_name", "", 100)
    if _phase2() is not None:
        delegated = _delegate("enter_giveaway", args=(db_path, gid, user_id))
        if delegated and delegated[0] == "ok":
            if not delegated[1]:
                raise ValueError("قبلاً در این قرعه‌کشی شرکت کرده‌اید یا قرعه‌کشی بسته است")
            return {"ok": True, "giveaway_id": gid}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    row = _one(db_path, "SELECT * FROM p2_giveaways WHERE id = ?", (gid,))
    if not row:
        raise ValueError("قرعه‌کشی پیدا نشد")
    if row["status"] != "open":
        raise ValueError("این قرعه‌کشی بسته شده است")
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO p2_giveaway_entries"
            " (giveaway_id, entrant_id, entrant_name, created_at)"
            " VALUES (?, ?, ?, ?)",
            (gid, user_id, name or None, _now()),
        )
    return {"ok": True, "giveaway_id": gid}


@_with_tables
def giveaway_draw(db_path, user_id, body):
    """POST /giveaway/draw — قرعه‌کشی و انتخاب برنده (فقط سازنده)."""
    _validate_user(user_id)
    body = _body(body)
    gid = _req_int(body, "giveaway_id", "شناسه قرعه‌کشی", minimum=1)
    if _phase2() is not None:
        mine = _delegate("list_giveaways", args=(db_path, user_id))
        owner_ok = False
        if mine and mine[0] == "ok":
            owner_ok = any(int(it.get("id") or 0) == gid for it in mine[1])
        if not owner_ok:
            raise ValueError("فقط سازنده قرعه‌کشی می‌تواند برنده را انتخاب کند")
        delegated = _delegate("draw_giveaway", args=(db_path, gid))
        if delegated and delegated[0] == "ok":
            winner_id = delegated[1]
            if winner_id is None:
                raise ValueError("هنوز کسی در قرعه‌کشی شرکت نکرده است")
            return {"ok": True, "giveaway_id": gid,
                    "winners": [{"entrant_id": int(winner_id)}],
                    "winner_text": str(winner_id)}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    row = _one(db_path, "SELECT * FROM p2_giveaways WHERE id = ?", (gid,))
    if not row:
        raise ValueError("قرعه‌کشی پیدا نشد")
    if int(row["user_id"]) != user_id:
        raise ValueError("فقط سازنده قرعه‌کشی می‌تواند برنده را انتخاب کند")
    if row["status"] != "open":
        raise ValueError("این قرعه‌کشی قبلاً بسته شده است")
    entries = _rows(
        db_path,
        "SELECT * FROM p2_giveaway_entries WHERE giveaway_id = ?",
        (gid,),
    )
    if not entries:
        raise ValueError("هنوز کسی در قرعه‌کشی شرکت نکرده است")
    count = min(int(row["winners_count"] or 1), len(entries))
    winners = random.sample(entries, count)
    winner_text = ", ".join(
        str(w.get("entrant_name") or w["entrant_id"]) for w in winners)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE p2_giveaways SET status='drawn', winner=? WHERE id=?",
            (winner_text, gid),
        )
    return {"ok": True, "giveaway_id": gid,
            "winners": winners, "winner_text": winner_text}


# ─── 12) چرخ شانس (ᵛ¹ˑ⁴: جایزه روز اشتراک) + خرید کیف پول + اعلان ──
# منطق مشترک در cianet.core است (همان که پنل ربات و سلف صدا می‌زنند)
# و این‌جا تنبل import می‌شود تا این ماژول همچنان جدا import شود.

def _core():
    from cianet import core as _c
    return _c


@_with_tables
def wheel_status(db_path, user_id, body):
    """GET /wheel/status — امروز چرخانده‌ام؟ + جوایز روز اشتراک."""
    _validate_user(user_id)
    return _core().wheel_status_for(user_id, db_path=db_path)


@_with_tables
def wheel_spin(db_path, user_id, body):
    """POST /wheel/spin — چرخ روزانه؛ جایزه ۱–۳۰ روز اشتراک فعال می‌شود."""
    _validate_user(user_id)
    res = _core().spin_wheel_subscription(user_id, db_path=db_path)
    if not res.get("ok"):
        return {"ok": False, "spun_today": True,
                "prize": res.get("prize"), "days": res.get("days"),
                "error": res.get("message")}
    return res


@_with_tables
def wallet_items(db_path, user_id, body):
    """GET /wallet/items — هرچه با موجودی کیف پول قابل خرید است."""
    _validate_user(user_id)
    core = _core()
    items = core.wallet_purchasable_items(user_id, db_path=db_path)
    balance = items[0]["balance"] if items else 0
    return {"ok": True, "balance": balance, "items": items}


@_with_tables
def wallet_purchase(db_path, user_id, body):
    """POST /wallet/purchase — خرید اشتراک/کد لایسنس/نمایندگی با کیف پول.

    بدنه: {item: "plan:<نام پلن>" | "license:<نام پلن>" | "agency"}.
    خرید کد لایسنس همان لحظه کد account یک‌بارمصرف می‌سازد و در
    پاسخ (license_code) برمی‌گرداند. موجودی ناکافی خطای فارسی واضح
    می‌دهد و هیچ پولی کسر نمی‌شود."""
    _validate_user(user_id)
    body = _body(body)
    item = _opt_str(body, "item", "", 200) or _opt_str(body, "plan", "", 200)
    if item and not item.startswith(("plan:", "license:")) and item not in (
            "agency", "dedicated_bot", "reseller"):
        item = "plan:" + item
    if not item:
        raise ValueError("آیتم خرید را انتخاب کن")
    res = _core().wallet_purchase(user_id, item, db_path=db_path)
    if not res.get("ok"):
        raise ValueError(res.get("message") or "خرید انجام نشد")
    return res


@_with_tables
def notifications_cleanup(db_path, user_id, body):
    """POST /notifications/cleanup — حذف خودکار اعلان‌های منقضی.

    مینی‌اپ قبل از خواندن لیست/زنگوله صدا می‌زند: همگانی منقضی
    (پیش‌فرض ۲ روز یا مدت ادمین) برای همه حذف و اعلان شخصی قدیمی‌تر
    از ۲ روز از زنگوله همین کاربر برداشته می‌شود."""
    _validate_user(user_id)
    return _core().cleanup_expired_notifications(
        user_id=user_id, db_path=db_path)


@_with_tables
def notifications_seen(db_path, user_id, body):
    """POST /notifications/seen — دیده‌شده دیگر در لیست نشان داده نمی‌شود."""
    _validate_user(user_id)
    body = _body(body)
    keys = body.get("keys") or []
    if not isinstance(keys, list):
        raise ValueError("کلیدهای اعلان باید لیست باشد")
    return _core().mark_notifications_seen(user_id, keys, db_path=db_path)


@_with_tables
def admin_notification_expiry(db_path, user_id, body):
    """POST /admin/notifications/expiry — مدت ماندن همگانی (ادمین، ۱–۳۰ روز)."""
    _validate_user(user_id)
    body = _body(body)
    broadcast_id = _req_int(body, "broadcast_id", "شناسه پیام همگانی",
                            minimum=1)
    days = _req_int(body, "expiry_days", "مدت ماندن اعلان (روز)",
                    minimum=1, maximum=30)
    res = _core().set_broadcast_expiry(
        broadcast_id, days, set_by=user_id, db_path=db_path)
    if not res.get("ok"):
        raise ValueError(res.get("message") or "ثبت مدت اعلان انجام نشد")
    return res


# ─── 13) کد تخفیف ───────────────────────────────────────────────────

@_with_tables
def discount_create(db_path, user_id, body):
    """POST /discounts/create — ساخت کد تخفیف (ادمین)."""
    _validate_user(user_id)
    body = _body(body)
    code = _req_str(body, "code", "کد تخفیف", max_len=50).upper()
    if not re.fullmatch(r"[A-Z0-9\-_]+", code):
        raise ValueError("کد تخفیف فقط می‌تواند شامل حروف لاتین، عدد، - و _ باشد")
    percent = _req_int(body, "percent", "درصد تخفیف", minimum=1, maximum=100)
    max_uses = _opt_int(body, "max_uses", 1, minimum=1, maximum=10000)
    expires_at = _opt_str(body, "expires_at", "", 50)
    expires_ts = _iso_to_epoch(expires_at) if expires_at else None
    if expires_at and expires_ts is None:
        raise ValueError("زمان انقضا نامعتبر است — مثل 2026-12-31T23:59:59Z")
    if _phase2() is not None:
        delegated = _delegate(
            "create_discount",
            args=(db_path, code, percent),
            kwargs={"max_uses": max_uses, "expires_ts": expires_ts,
                    "created_by": user_id})
        if delegated and delegated[0] == "ok":
            return {"ok": True, "code": code, "percent": percent,
                    "max_uses": max_uses, "id": delegated[1]}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    try:
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO p2_discounts (code, percent, max_uses, uses,"
                " expires_at, created_by, created_at)"
                " VALUES (?, ?, ?, 0, ?, ?, ?)",
                (code, percent, max_uses, expires_at or None,
                 user_id, _now()),
            )
    except sqlite3.IntegrityError:
        raise ValueError("این کد تخفیف قبلاً ساخته شده است")
    return {"ok": True, "code": code, "percent": percent,
            "max_uses": max_uses}


@_with_tables
def discount_validate(db_path, user_id, body):
    """POST /discounts/validate — بررسی اعتبار کد تخفیف (بدون مصرف)."""
    _validate_user(user_id)
    body = _body(body)
    code = _req_str(body, "code", "کد تخفیف", max_len=50).upper()
    if _phase2() is not None:
        delegated = _delegate("validate_discount", args=(db_path, code))
        if delegated and delegated[0] == "ok":
            d = delegated[1]
            if not d:
                return {"ok": False, "valid": False, "error": "کد تخفیف پیدا نشد"}
            if not d.get("valid"):
                return {"ok": False, "valid": False,
                        "error": d.get("reason") or "کد تخفیف معتبر نیست"}
            return {"ok": True, "valid": True, "code": code,
                    "percent": int(d.get("percent") or 0)}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    row = _one(db_path, "SELECT * FROM p2_discounts WHERE code = ?", (code,))
    if not row:
        return {"ok": False, "valid": False, "error": "کد تخفیف پیدا نشد"}
    if int(row["uses"] or 0) >= int(row["max_uses"] or 1):
        return {"ok": False, "valid": False, "error": "این کد دیگر قابل استفاده نیست"}
    if row["expires_at"] and row["expires_at"] < _now():
        return {"ok": False, "valid": False, "error": "این کد منقضی شده است"}
    return {"ok": True, "valid": True, "code": code,
            "percent": int(row["percent"])}


@_with_tables
def discount_list(db_path, user_id, body):
    """GET /discounts/list — کدهای تخفیف (برای کاربر: فقط کدهای معتبر)."""
    _validate_user(user_id)
    try:
        items = _rows(
            db_path,
            "SELECT code, percent, max_uses, used_count AS uses,"
            " expires_at, created_at FROM discount_codes"
            " ORDER BY id DESC LIMIT 50",
        )
        if items:
            return {"ok": True, "items": items}
    except Exception:
        pass
    items = _rows(
        db_path,
        "SELECT code, percent, max_uses, uses, expires_at, created_at"
        " FROM p2_discounts ORDER BY id DESC LIMIT 50",
    )
    return {"ok": True, "items": items}


# ─── 14) نمایندگی ───────────────────────────────────────────────────

@_with_tables
def reseller_tree(db_path, user_id, body):
    """GET /reseller/tree — کد نمایندگی من + زیرمجموعه‌های مستقیم."""
    _validate_user(user_id)
    row = _one(db_path, "SELECT * FROM p2_resellers WHERE user_id = ?",
               (user_id,))
    if not row:
        code = "CIA" + base64.b32encode(
            hashlib.sha256(str(user_id).encode()).digest()[:5]
        ).decode().rstrip("=")[:8]
        with _connect(db_path) as conn:
            conn.execute(
                "INSERT INTO p2_resellers (user_id, referrer_id, code,"
                " created_at) VALUES (?, NULL, ?, ?)",
                (user_id, code, _now()),
            )
        row = {"user_id": user_id, "referrer_id": None, "code": code}
    children = []
    level = 0
    delegated = _delegate("reseller_downline", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        children = [c for c in delegated[1] if int(c.get("level") or 0) == 1]
        lvl = _delegate("reseller_level", args=(db_path, user_id))
        if lvl and lvl[0] == "ok":
            level = int(lvl[1] or 0)
    if not children:
        children = _rows(
            db_path,
            "SELECT user_id, code, created_at FROM p2_resellers"
            " WHERE referrer_id = ? ORDER BY created_at",
            (user_id,),
        )
    return {"ok": True, "code": row["code"],
            "referrer_id": row.get("referrer_id"),
            "level": level,
            "direct_referrals": children,
            "direct_count": len(children)}


@_with_tables
def reseller_join(db_path, user_id, body):
    """POST /reseller/join — پیوستن به زیرمجموعه یک نماینده (parent_id)."""
    _validate_user(user_id)
    body = _body(body)
    parent_id = _req_int(body, "parent_id", "آیدی نماینده", minimum=1)
    if parent_id == user_id:
        raise ValueError("نمی‌توانید بالادستی خودتان باشید")
    if _phase2() is not None:
        delegated = _delegate("set_reseller_parent",
                              args=(db_path, user_id, parent_id))
        if delegated and delegated[0] == "ok":
            with _connect(db_path) as conn:
                conn.execute(
                    "INSERT INTO p2_resellers (user_id, referrer_id, code,"
                    " created_at) VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET"
                    " referrer_id=excluded.referrer_id",
                    (user_id, parent_id,
                     "CIA" + base64.b32encode(
                         hashlib.sha256(str(user_id).encode()).digest()[:5]
                     ).decode().rstrip("=")[:8], _now()),
                )
            return {"ok": True, "parent_id": parent_id,
                    "level": delegated[1]}
        if delegated and delegated[0] == "error":
            raise ValueError(str(delegated[1]))
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_resellers (user_id, referrer_id, code, created_at)"
            " VALUES (?, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET referrer_id=excluded.referrer_id",
            (user_id, parent_id,
             "CIA" + base64.b32encode(
                 hashlib.sha256(str(user_id).encode()).digest()[:5]
             ).decode().rstrip("=")[:8], _now()),
        )
    return {"ok": True, "parent_id": parent_id}


# ─── 15) گزارش هفتگی ────────────────────────────────────────────────

@_with_tables
def weekly_report(db_path, user_id, body):
    """GET /weekly-report — خلاصه هفتگی فعالیت کاربر (از جدول‌های فاز ۲)."""
    _validate_user(user_id)
    week_ago = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 7 * 86400))
    counts = {}
    for local_table, service_table, label in (
            ("p2_reminders", "reminders", "reminders"),
            ("p2_giveaways", "giveaways", "giveaways"),
            ("p2_wheel_spins", "wheel_spins", "wheel_spins"),
            ("p2_downloads", None, "downloads"),
            ("p2_translations", None, "translations")):
        best = 0
        for table in (local_table, service_table):
            if table is None:
                continue
            try:
                row = _one(
                    db_path,
                    f"SELECT COUNT(*) AS c FROM {table}"
                    " WHERE user_id = ? AND created_at >= ?",
                    (user_id, week_ago),
                )
                best = max(best, int(row["c"]) if row else 0)
            except Exception:
                pass
        counts[label] = best
    xp_row = _one(db_path, "SELECT xp FROM xp_users WHERE user_id = ?",
                  (user_id,))
    if not xp_row:
        xp_row = _one(db_path, "SELECT xp FROM p2_xp WHERE user_id = ?",
                      (user_id,))
    total_xp = int(xp_row["xp"]) if xp_row else 0
    level, in_level, to_next = _xp_level(total_xp)
    summary = {"week_ago": week_ago, "counts": counts,
               "total_xp": total_xp, "level": level,
               "xp_in_level": in_level, "xp_to_next": to_next}
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_weekly_reports (user_id, week_start,"
            " summary_json, created_at) VALUES (?, ?, ?, ?)",
            (user_id, week_ago, json.dumps(summary, ensure_ascii=False),
             _now()),
        )
    return {"ok": True, "report": summary}


# ─── 16) بکاپ ──────────────────────────────────────────────────────

@_with_tables
def backup_trigger(db_path, user_id, body):
    """POST /backup/trigger — درخواست بکاپ (ادمین).

    بکاپ واقعی را phase2 انجام می‌دهد؛ بدون آن، درخواست ثبت و در صف
    می‌ماند و هیچ فایلی ساخته نمی‌شود.
    """
    _validate_user(user_id)
    delegated = None
    if _phase2() is not None:
        backup_dir = os.path.join(
            os.path.dirname(os.path.abspath(str(db_path))), "backups")
        delegated = _delegate("backup_database",
                              args=(db_path, backup_dir))
    status = "queued"
    note = "درخواست بکاپ ثبت شد؛ بکاپ واقعی بعد از فعال شدن ماژول phase2 انجام می‌شود"
    if delegated and delegated[0] == "ok":
        status = "done"
        note = "بکاپ انجام شد: " + os.path.basename(str(delegated[1]))
    elif delegated and delegated[0] == "error":
        status = "failed"
        note = "بکاپ انجام نشد: " + str(delegated[1])
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_backups (user_id, status, note, created_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, status, note, _now()),
        )
        row_id = cur.lastrowid
    return {"ok": True, "id": row_id, "status": status, "note": note,
            "needs_phase2": not phase2_available()}


@_with_tables
def backup_list(db_path, user_id, body):
    """GET /backup/list — تاریخچه بکاپ‌ها (ادمین)."""
    _validate_user(user_id)
    return {"ok": True, "items": _list_owned(db_path, "p2_backups", user_id)}


# ─── 17) ورود دومرحله‌ای (2FA با TOTP استاندارد) ───────────────────

def _totp_code(secret_b32, when=None, digits=6, period=30):
    """RFC 6238 TOTP (SHA-1). Pure stdlib; used for real 2FA verify."""
    if when is None:
        when = int(time.time())
    key = base64.b32decode(secret_b32.upper())
    counter = int(when // period)
    msg = counter.to_bytes(8, "big")
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = ((digest[offset] & 0x7F) << 24
            | (digest[offset + 1] & 0xFF) << 16
            | (digest[offset + 2] & 0xFF) << 8
            | (digest[offset + 3] & 0xFF)) % (10 ** digits)
    return str(code).zfill(digits)


@_with_tables
def twofa_status(db_path, user_id, body):
    """GET /2fa/status — آیا 2FA فعال است؟"""
    _validate_user(user_id)
    delegated = _delegate("is_2fa_enabled", args=(db_path, user_id))
    if delegated and delegated[0] == "ok":
        return {"ok": True, "enabled": bool(delegated[1])}
    row = _one(db_path, "SELECT enabled FROM p2_twofa WHERE user_id = ?",
               (user_id,))
    return {"ok": True, "enabled": bool(row and row["enabled"])}


@_with_tables
def twofa_setup(db_path, user_id, body):
    """POST /2fa/setup — ساخت رمز TOTP (secret برگردانده می‌شود تا کاربر
    آن را در اپ احراز هویت ثبت کند؛ تا تایید کد، فعال نمی‌شود)."""
    _validate_user(user_id)
    row = _one(db_path, "SELECT * FROM p2_twofa WHERE user_id = ?",
               (user_id,))
    if row and row["enabled"]:
        raise ValueError("ورود دومرحله‌ای قبلاً فعال است")
    secret = None
    uri = None
    delegated = _delegate("generate_secret")
    if delegated and delegated[0] == "ok":
        secret = str(delegated[1])
    if not secret:
        secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    uri_d = _delegate("totp_uri", args=(secret, str(user_id)))
    if uri_d and uri_d[0] == "ok":
        uri = str(uri_d[1])
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_twofa (user_id, enabled, secret_b32,"
            " created_at, updated_at) VALUES (?, 0, ?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET secret_b32=excluded.secret_b32,"
            " updated_at=excluded.updated_at",
            (user_id, secret, _now(), _now()),
        )
    out = {"ok": True, "enabled": False, "secret": secret,
           "note": "این رمز را در اپ احراز هویت (مثل Google Authenticator) ثبت کنید و بعد کد ۶ رقمی را برای فعال‌سازی بفرستید"}
    if uri:
        out["uri"] = uri
    return out


@_with_tables
def twofa_verify(db_path, user_id, body):
    """POST /2fa/verify — تایید کد ۶ رقمی و فعال‌سازی 2FA."""
    _validate_user(user_id)
    body = _body(body)
    code = _req_str(body, "code", "کد تایید", max_len=10)
    code = re.sub(r"\D", "", code)
    if len(code) != 6:
        raise ValueError("کد تایید باید ۶ رقم باشد")
    row = _one(db_path, "SELECT * FROM p2_twofa WHERE user_id = ?",
               (user_id,))
    if not row or not row["secret_b32"]:
        raise ValueError("اول با /2fa/setup یک رمز بسازید")
    delegated = _delegate("verify_totp", args=(row["secret_b32"], code))
    valid = None
    if delegated and delegated[0] == "ok":
        valid = bool(delegated[1])
    if valid is None:
        now = int(time.time())
        valid = any(
            hmac.compare_digest(_totp_code(row["secret_b32"], when=now + d), code)
            for d in (-30, 0, 30)
        )
    if not valid:
        raise ValueError("کد تایید اشتباه است")
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE p2_twofa SET enabled=1, updated_at=? WHERE user_id=?",
            (_now(), user_id),
        )
    # آینه در جدول user_2fa تا verify_user_2fa در phase2 هم کار کند.
    _mirror(
        db_path,
        "INSERT INTO user_2fa (user_id, secret, enabled, created_at)"
        " VALUES (?, ?, 1, ?)"
        " ON CONFLICT(user_id) DO UPDATE SET secret=excluded.secret,"
        " enabled=1",
        (user_id, row["secret_b32"], _now()),
    )
    return {"ok": True, "enabled": True}


# ─── 18) سشن‌ها ────────────────────────────────────────────────────

@_with_tables
def sessions_list(db_path, user_id, body):
    """GET /sessions — سشن‌های ثبت‌شده کاربر.

    لیست زنده سشن‌های تلگرام (Telethon) را phase2 می‌دهد؛ بدون آن،
    فقط سشن‌های ثبت‌شده در جدول برگردانده می‌شود.
    """
    _validate_user(user_id)
    items = _list_owned(db_path, "p2_sessions", user_id)
    delegated = _delegate("list_sessions", args=(db_path,))
    live = None
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], dict):
        all_live = delegated[1].get("sessions") or []
        # فقط سشن‌های خود کاربر — سشن بقیه کاربران هرگز برنگردد.
        live = [s for s in all_live
                if int(s.get("user_id") or 0) == user_id]
    return {"ok": True, "items": items,
            "live_sessions": live,
            "needs_phase2": live is None}


# ─── 19) XP و جدول امتیاز ──────────────────────────────────────────

@_with_tables
def xp_get(db_path, user_id, body):
    """GET /xp — سطح و XP من."""
    _validate_user(user_id)
    delegated = _delegate("get_xp", args=(db_path, user_id))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], dict):
        d = delegated[1]
        total = int(d.get("xp") or 0)
        level, in_level, to_next = _xp_level(total)
        rank = None
        try:
            rank_row = _one(
                db_path,
                "SELECT COUNT(*) AS c FROM xp_users WHERE xp > ?", (total,))
            rank = int(rank_row["c"]) + 1 if total > 0 else None
        except Exception:
            rank = None
        return {"ok": True, "xp": total, "level": level,
                "xp_in_level": in_level, "xp_to_next": to_next,
                "rank": rank}
    row = _one(db_path, "SELECT xp FROM p2_xp WHERE user_id = ?", (user_id,))
    total = int(row["xp"]) if row else 0
    level, in_level, to_next = _xp_level(total)
    rank_row = _one(
        db_path,
        "SELECT COUNT(*) AS c FROM p2_xp WHERE xp > ?", (total,))
    return {"ok": True, "xp": total, "level": level,
            "xp_in_level": in_level, "xp_to_next": to_next,
            "rank": (int(rank_row["c"]) + 1) if total > 0 else None}


@_with_tables
def leaderboard(db_path, user_id, body):
    """GET /leaderboard — جدول امتیاز (۲۰ نفر اول) + رتبه من."""
    _validate_user(user_id)
    delegated = _delegate("leaderboard", args=(db_path, 20))
    if delegated and delegated[0] == "ok" and isinstance(delegated[1], list):
        board = []
        for it in delegated[1]:
            d = dict(it)
            d["is_me"] = int(d.get("user_id") or 0) == user_id
            board.append(d)
        me = xp_get(db_path, user_id, {})
        return {"ok": True, "board": board, "my_rank": me.get("rank"),
                "my_xp": me.get("xp"), "my_level": me.get("level")}
    rows = _rows(
        db_path,
        "SELECT user_id, xp FROM p2_xp ORDER BY xp DESC LIMIT 20",
    )
    board = []
    for i, r in enumerate(rows, start=1):
        level, _in, _next = _xp_level(int(r["xp"]))
        board.append({"rank": i, "user_id": int(r["user_id"]),
                      "xp": int(r["xp"]), "level": level,
                      "is_me": int(r["user_id"]) == user_id})
    me = xp_get(db_path, user_id, {})
    return {"ok": True, "board": board, "my_rank": me.get("rank"),
            "my_xp": me.get("xp"), "my_level": me.get("level")}


# ─── 20) دوست‌ها ───────────────────────────────────────────────────

@_with_tables
def friends_list(db_path, user_id, body):
    """GET /friends — لیست دوست‌ها (همگام با .دوست در سلف)."""
    _validate_user(user_id)
    _mirror(db_path,
            "INSERT OR IGNORE INTO p2_friends (user_id, friend_id,"
            " friend_name, created_at) SELECT user_id, friend_id, name,"
            " added_at FROM friends WHERE user_id = ?", (user_id,))
    return {"ok": True, "items": _list_owned(db_path, "p2_friends", user_id)}


@_with_tables
def friends_add(db_path, user_id, body):
    """POST /friends — افزودن دوست (با آیدی عددی تلگرام)."""
    _validate_user(user_id)
    body = _body(body)
    friend_id = _req_int(body, "friend_id", "آیدی دوست", minimum=1)
    if friend_id == user_id:
        raise ValueError("نمی‌توانید خودتان را به‌عنوان دوست اضافه کنید")
    name = _opt_str(body, "friend_name", "", 100)
    with _connect(db_path) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO p2_friends (user_id, friend_id, friend_name,"
                " created_at) VALUES (?, ?, ?, ?)",
                (user_id, friend_id, name or None, _now()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("این کاربر قبلاً در لیست دوست‌های شماست")
        row_id = cur.lastrowid
    # آینه در جدول friends تا سلف‌بات هم دوست را بشناسد.
    _mirror(db_path,
            "INSERT OR IGNORE INTO friends (user_id, friend_id, name, added_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, friend_id, name or None, _now()))
    return {"ok": True, "id": row_id, "friend_id": friend_id,
            "friend_name": name}


@_with_tables
def friends_delete(db_path, user_id, body):
    """POST /friends/delete — حذف دوست."""
    _validate_user(user_id)
    body = _body(body)
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    row = _one(db_path, "SELECT friend_id FROM p2_friends WHERE id = ? AND user_id = ?",
               (row_id, user_id))
    out = _delete_owned(db_path, "p2_friends", user_id, row_id)
    if row:
        _mirror(db_path,
                "DELETE FROM friends WHERE user_id = ? AND friend_id = ?",
                (user_id, row["friend_id"]))
    return out


# ─── 21) دشمن‌ها (نسخه امن) ────────────────────────────────────────

@_with_tables
def enemies_list(db_path, user_id, body):
    """GET /enemies — لیست دشمن‌ها (همگام با .دشمن در سلف)."""
    _validate_user(user_id)
    _mirror(db_path,
            "INSERT OR IGNORE INTO p2_enemies (user_id, target_id,"
            " created_at) SELECT user_id, enemy_id, added_at"
            " FROM enemies WHERE user_id = ?", (user_id,))
    return {"ok": True, "items": _list_owned(db_path, "p2_enemies", user_id)}


@_with_tables
def enemies_add(db_path, user_id, body):
    """POST /enemies — افزودن دشمن (فقط جواب خنثی؛ بدون بسته فحش)."""
    _validate_user(user_id)
    body = _body(body)
    target_id = _req_int(body, "target_id", "آیدی دشمن", minimum=1)
    if target_id == user_id:
        raise ValueError("نمی‌توانید خودتان را دشمن کنید")
    name = _opt_str(body, "target_name", "", 100)
    reason = _opt_str(body, "reason", "", 200)
    until = _opt_str(body, "until", "", 50)
    with _connect(db_path) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO p2_enemies (user_id, target_id, target_name,"
                " reason, until, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, target_id, name or None, reason or None,
                 until or None, _now()),
            )
        except sqlite3.IntegrityError:
            raise ValueError("این کاربر قبلاً در لیست دشمن‌هاست")
        row_id = cur.lastrowid
    # آینه در جدول enemies تا سلف‌بات هم دشمن را بشناسد.
    _mirror(db_path,
            "INSERT OR IGNORE INTO enemies (user_id, enemy_id, added_at)"
            " VALUES (?, ?, ?)",
            (user_id, target_id, _now()))
    return {"ok": True, "id": row_id, "target_id": target_id,
            "target_name": name}


@_with_tables
def enemies_delete(db_path, user_id, body):
    """POST /enemies/delete — حذف دشمن (تکی)."""
    _validate_user(user_id)
    body = _body(body)
    if _opt_bool(body, "all", False):
        with _connect(db_path) as conn:
            conn.execute("DELETE FROM p2_enemies WHERE user_id = ?",
                         (user_id,))
        _mirror(db_path, "DELETE FROM enemies WHERE user_id = ?",
                (user_id,))
        return {"ok": True, "deleted_all": True}
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    row = _one(db_path, "SELECT target_id FROM p2_enemies WHERE id = ? AND user_id = ?",
               (row_id, user_id))
    out = _delete_owned(db_path, "p2_enemies", user_id, row_id)
    if row:
        _mirror(db_path,
                "DELETE FROM enemies WHERE user_id = ? AND enemy_id = ?",
                (user_id, row["target_id"]))
    return out


@_with_tables
def enemy_reply_get(db_path, user_id, body):
    """GET /enemy-reply — جواب خنثی فعلی دشمن."""
    _validate_user(user_id)
    try:
        from cianet import miniapp_api as _ma
        _texts = _ma.list_reply_texts(db_path, user_id, "enemy")
        if _texts:
            return {"ok": True, "reply": _texts[0]["text"],
                    "replies": [t["text"] for t in _texts]}
    except Exception:
        pass
    row = _one(db_path,
               "SELECT value FROM p2_settings WHERE user_id = ? AND key = 'enemy_reply'",
               (user_id,))
    if row:
        return {"ok": True, "reply": row["value"]}
    try:
        erow = _one(db_path,
                    "SELECT reply FROM enemy_replies WHERE user_id = ?",
                    (user_id,))
    except Exception:
        erow = None
    if erow and erow.get("reply"):
        return {"ok": True, "reply": erow["reply"]}
    return {"ok": True, "reply": "در حال حاضر در دسترس نیستم 🙂"}


@_with_tables
def enemy_reply_set(db_path, user_id, body):
    """POST /enemy-reply — متن پاسخ دشمن نوشته‌ی خود کاربر (با محدودیت نرخ)."""
    _validate_user(user_id)
    body = _body(body)
    reply = _req_str(body, "reply", "جواب دشمن", max_len=500)
    # متن نوشته‌ی خود کاربر است؛ هیچ بسته آماده‌ای در ربات نیست و
    # مسئولیت متن با خود کاربر است. محدودیت نرخ در سلف‌بات می‌ماند.
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO p2_settings (user_id, key, value, updated_at)"
            " VALUES (?, 'enemy_reply', ?, ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value,"
            " updated_at=excluded.updated_at",
            (user_id, reply, _now()),
        )
    # آینه در جدول enemy_replies تا سلف‌بات همان جواب را بدهد.
    _mirror(db_path,
            "INSERT INTO enemy_replies (user_id, reply, updated_at)"
            " VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET reply=excluded.reply,"
            " updated_at=excluded.updated_at",
            (user_id, reply, _now()))
    # و در لیست مشترک متن‌های دشمن (همان که سلف واقعاً می‌فرستد و
    # مینی‌اپ/پنل/دستور ویرایش می‌کنند) تا این API جدا نماند.
    try:
        from cianet import miniapp_api as _ma
        _texts = _ma.list_reply_texts(db_path, user_id, "enemy")
        if reply not in [t["text"] for t in _texts]:
            _ma.add_reply_text(db_path, user_id, "enemy", reply)
    except Exception:
        pass
    return {"ok": True, "reply": reply}


# ─── 22) آمار و تگ ─────────────────────────────────────────────────

@_with_tables
def stats_get(db_path, user_id, body):
    """GET /stats — آمار من (دوست، دشمن، یادآور، XP، کلمه کلیدی و ...)."""
    _validate_user(user_id)
    out = {}
    # دوست/دشمن/تگ هم در p2_* و هم آینه در جدول‌های phase2 نوشته می‌شوند،
    # پس فقط p2_* شمرده می‌شود تا دو بار حساب نشود. یادآور/پاسخ/قرعه‌کشی
    # یا به phase2 تفویض می‌شوند یا در p2_* می‌مانند — بیشینه دو جدول.
    for table, label in (
            ("p2_friends", "friends"), ("p2_enemies", "enemies"),
            ("p2_tags", "tags")):
        row = _one(db_path,
                   f"SELECT COUNT(*) AS c FROM {table} WHERE user_id = ?",
                   (user_id,))
        out[label] = int(row["c"]) if row else 0
    for local_table, service_table, label in (
            ("p2_reminders", "reminders", "reminders"),
            ("p2_auto_replies", "auto_replies", "auto_replies"),
            ("p2_giveaways", "giveaways", "giveaways")):
        best = 0
        for table in (local_table, service_table):
            try:
                row = _one(db_path,
                           f"SELECT COUNT(*) AS c FROM {table} WHERE user_id = ?",
                           (user_id,))
                best = max(best, int(row["c"]) if row else 0)
            except Exception:
                pass
        out[label] = best
    row = _one(db_path,
               "SELECT COUNT(*) AS c FROM p2_downloads WHERE user_id = ?",
               (user_id,))
    out["downloads"] = int(row["c"]) if row else 0
    try:
        from cianet import miniapp_api as _ma
        out["keyword_alerts"] = len(_ma.list_keyword_alerts(db_path, user_id))
    except Exception:
        out["keyword_alerts"] = 0
    _xp = xp_get(db_path, user_id, {})
    out["xp"] = int(_xp.get("xp") or 0)
    out["level"] = int(_xp.get("level") or 1)
    return {"ok": True, "stats": out}


@_with_tables
def tags_list(db_path, user_id, body):
    """GET /tags — تگ‌های من (همگام با .تگ در سلف)."""
    _validate_user(user_id)
    _mirror(db_path,
            "INSERT INTO p2_tags (user_id, ref_id, tag, created_at)"
            " SELECT user_id, CAST(target_id AS TEXT), tag, created_at"
            " FROM user_tags WHERE user_id = ? AND NOT EXISTS"
            " (SELECT 1 FROM p2_tags WHERE p2_tags.user_id = user_tags.user_id"
            "  AND p2_tags.ref_id = CAST(user_tags.target_id AS TEXT)"
            "  AND p2_tags.tag = user_tags.tag)", (user_id,))
    return {"ok": True, "items": _list_owned(db_path, "p2_tags", user_id)}


@_with_tables
def tags_add(db_path, user_id, body):
    """POST /tags — افزودن تگ به یک چت/کاربر (ref_id مثل آیدی عددی یا یوزرنیم)."""
    _validate_user(user_id)
    body = _body(body)
    ref_id = _req_str(body, "ref_id", "شناسه چت/کاربر", max_len=100)
    tag = _req_str(body, "tag", "تگ", max_len=50)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO p2_tags (user_id, ref_id, tag, created_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, ref_id, tag, _now()),
        )
        row_id = cur.lastrowid
    # آینه در جدول user_tags وقتی ref_id عددی است (سلف‌بات همان را می‌خواند).
    try:
        target_int = int(ref_id)
        _mirror(db_path,
                "INSERT OR IGNORE INTO user_tags (user_id, target_id, tag, created_at)"
                " VALUES (?, ?, ?, ?)",
                (user_id, target_int, tag, _now()))
    except (TypeError, ValueError):
        pass
    return {"ok": True, "id": row_id, "ref_id": ref_id, "tag": tag}


@_with_tables
def tags_delete(db_path, user_id, body):
    """POST /tags/delete — حذف تگ."""
    _validate_user(user_id)
    body = _body(body)
    row_id = _req_int(body, "id", "شناسه", minimum=1)
    row = _one(db_path, "SELECT ref_id, tag FROM p2_tags WHERE id = ? AND user_id = ?",
               (row_id, user_id))
    out = _delete_owned(db_path, "p2_tags", user_id, row_id)
    if row:
        try:
            target_int = int(row["ref_id"])
            _mirror(db_path,
                    "DELETE FROM user_tags WHERE user_id = ? AND target_id = ? AND tag = ?",
                    (user_id, target_int, row["tag"]))
        except (TypeError, ValueError):
            pass
    return out


# ─── 23) هشدار کلمه کلیدی (استفاده مجدد از جدول miniapp_api) ───────

@_with_tables
def keyword_alerts_list(db_path, user_id, body):
    """GET /keyword-alerts — کلمه‌های هشدار من (جدول miniapp_api)."""
    _validate_user(user_id)
    try:
        from cianet import miniapp_api as _ma
        return {"ok": True,
                "keywords": _ma.list_keyword_alerts(db_path, user_id)}
    except Exception:
        return {"ok": True, "keywords": []}


@_with_tables
def keyword_alerts_add(db_path, user_id, body):
    """POST /keyword-alerts — افزودن کلمه هشدار."""
    _validate_user(user_id)
    body = _body(body)
    keywords = body.get("keywords")
    if keywords is None:
        kw = _req_str(body, "keyword", "کلمه کلیدی", max_len=100)
        keywords = [kw]
    if not isinstance(keywords, list) or not keywords:
        raise ValueError("کلمه کلیدی را وارد کنید")
    try:
        from cianet import miniapp_api as _ma
        saved = _ma.add_keyword_alerts(db_path, user_id, keywords)
        return {"ok": True, "keywords": saved}
    except Exception:
        raise ValueError("ثبت کلمه کلیدی انجام نشد")


@_with_tables
def keyword_alerts_delete(db_path, user_id, body):
    """POST /keyword-alerts/delete — حذف کلمه هشدار."""
    _validate_user(user_id)
    body = _body(body)
    keyword = _req_str(body, "keyword", "کلمه کلیدی", max_len=100)
    try:
        from cianet import miniapp_api as _ma
        saved = _ma.delete_keyword_alert(db_path, user_id, keyword)
        return {"ok": True, "keywords": saved}
    except Exception:
        raise ValueError("حذف کلمه کلیدی انجام نشد")


# ─── 24) ایموجی پرمیوم ─────────────────────────────────────────────
# نگاشت مشترک ربات + مینی‌اپ روی p2_premium_emoji. برای هر دکمه ربات
# key = شناسه دکمه در button_registry و custom_emoji_id = آیدی عددی
# ایموجی پرمیوم تلگرام است؛ اسم نمایشی هر دکمه/کلید همیشه فارسی
# برمی‌گردد تا ویرایشگر کلید انگلیسی (miniapp و ...) نشان ندهد.
# همه این مسیرها admin=True هستند (web_panel ادمین را چک می‌کند).

@_with_tables
def premium_emoji_get(db_path, user_id, body):
    """GET /premium-emoji — نگاشت کامل + همه دکمه‌ها با اسم فارسی."""
    _validate_user(user_id)
    from cianet import premium_emoji as _pe
    listed = _pe.list_buttons_with_premium(db_path)
    return {"ok": True, "map": _pe.get_premium_mapping(db_path),
            "sections": listed["sections"], "buttons": listed["buttons"],
            "button_map": listed["map"]}


@_with_tables
def premium_emoji_set(db_path, user_id, body):
    """POST /premium-emoji — ثبت/حذف ایموجی پرمیوم یک کلید (ادمین)."""
    _validate_user(user_id)
    body = _body(body)
    from cianet import premium_emoji as _pe
    key = _req_str(body, "key", "کلید ایموجی", max_len=100)
    if body.get("remove") or body.get("delete"):
        return _pe.remove_premium_emoji_key(db_path, key)
    emoji = _opt_str(body, "emoji", "", 20)
    custom_id = _opt_str(body, "custom_emoji_id", "", 100)
    # آیدی غیرعددی اینجا رد می‌شود، نه اینکه ذخیره و بعد بی‌اثر بماند.
    return _pe.set_premium_emoji_key(db_path, key, emoji=emoji,
                                     custom_emoji_id=custom_id)


@_with_tables
def premium_emoji_buttons(db_path, user_id, body):
    """GET /premium-emoji/buttons — همه دکمه‌ها، فارسی، با آیدی فعلی."""
    _validate_user(user_id)
    from cianet import premium_emoji as _pe
    listed = _pe.list_buttons_with_premium(db_path)
    return {"ok": True, "sections": listed["sections"],
            "buttons": listed["buttons"], "map": listed["map"]}


def _premium_button_id(body):
    body = _body(body)
    for field in ("button_id", "id", "key"):
        value = str(body.get(field) or "").strip()
        if value:
            return value[:100]
    raise ValueError("دکمه را انتخاب کن")


@_with_tables
def premium_emoji_button_set(db_path, user_id, body):
    """POST /premium-emoji/buttons/set — آیدی پرمیوم یک دکمه (ادمین).

    آیدی خالی یعنی حذف آیدی همان دکمه.
    """
    _validate_user(user_id)
    body = _body(body)
    from cianet import premium_emoji as _pe
    button_id = _premium_button_id(body)
    custom_id = _opt_str(body, "custom_emoji_id", "", 100) or \
        _opt_str(body, "premium_emoji_id", "", 100)
    if not custom_id or body.get("remove") or body.get("delete"):
        result = _pe.remove_button_premium_emoji(db_path, button_id)
    else:
        result = _pe.set_button_premium_emoji(db_path, button_id,
                                              custom_id)
    result["buttons"] = _pe.list_buttons_with_premium(db_path)["buttons"]
    return result


@_with_tables
def premium_emoji_button_remove(db_path, user_id, body):
    """POST /premium-emoji/buttons/remove — حذف آیدی پرمیوم دکمه."""
    _validate_user(user_id)
    from cianet import premium_emoji as _pe
    result = _pe.remove_button_premium_emoji(
        db_path, _premium_button_id(body))
    result["buttons"] = _pe.list_buttons_with_premium(db_path)["buttons"]
    return result


# ─── Route table (wired inline by web_panel.py — no decorators here) ─

def _route(method, path, handler, admin=False):
    return {"method": method, "path": path, "handler": handler,
            "admin": bool(admin)}


PHASE2_ROUTES = [
    _route("POST", "/api/miniapp/p2/translate", translate),
    _route("GET", "/api/miniapp/p2/voice/status", voice_status),
    _route("POST", "/api/miniapp/p2/voice/transcribe", voice_transcribe),
    _route("POST", "/api/miniapp/p2/voice/tts", text_to_voice),
    _route("POST", "/api/miniapp/p2/download", download_request),
    _route("GET", "/api/miniapp/p2/download/list", download_list),
    _route("GET", "/api/miniapp/p2/afk", afk_get),
    _route("POST", "/api/miniapp/p2/afk", afk_set),
    _route("GET", "/api/miniapp/p2/auto-replies", auto_replies_list),
    _route("POST", "/api/miniapp/p2/auto-replies", auto_replies_add),
    _route("POST", "/api/miniapp/p2/auto-replies/delete", auto_replies_delete),
    _route("GET", "/api/miniapp/p2/secretary", secretary_get),
    _route("POST", "/api/miniapp/p2/secretary", secretary_set),
    _route("GET", "/api/miniapp/p2/group-settings", group_settings_get),
    _route("POST", "/api/miniapp/p2/group-settings", group_settings_set),
    _route("GET", "/api/miniapp/p2/auto-forward", auto_forward_list),
    _route("POST", "/api/miniapp/p2/auto-forward", auto_forward_add),
    _route("POST", "/api/miniapp/p2/auto-forward/delete", auto_forward_delete),
    _route("GET", "/api/miniapp/p2/reminders", reminders_list),
    _route("POST", "/api/miniapp/p2/reminders", reminders_add),
    _route("POST", "/api/miniapp/p2/reminders/delete", reminders_delete),
    _route("GET", "/api/miniapp/p2/reminders/due", reminders_due),
    _route("POST", "/api/miniapp/p2/giveaway/create", giveaway_create),
    _route("GET", "/api/miniapp/p2/giveaway/list", giveaway_list),
    _route("POST", "/api/miniapp/p2/giveaway/enter", giveaway_enter),
    _route("POST", "/api/miniapp/p2/giveaway/draw", giveaway_draw),
    _route("GET", "/api/miniapp/p2/wheel/status", wheel_status),
    _route("POST", "/api/miniapp/p2/wheel/spin", wheel_spin),
    _route("GET", "/api/miniapp/p2/wallet/items", wallet_items),
    _route("POST", "/api/miniapp/p2/wallet/purchase", wallet_purchase),
    _route("POST", "/api/miniapp/p2/notifications/cleanup",
           notifications_cleanup),
    _route("POST", "/api/miniapp/p2/notifications/seen",
           notifications_seen),
    _route("POST", "/api/miniapp/admin/notifications/expiry",
           admin_notification_expiry, admin=True),
    _route("POST", "/api/miniapp/p2/discounts/create", discount_create, admin=True),
    _route("POST", "/api/miniapp/p2/discounts/validate", discount_validate),
    _route("GET", "/api/miniapp/p2/discounts/list", discount_list),
    _route("GET", "/api/miniapp/p2/reseller/tree", reseller_tree),
    _route("POST", "/api/miniapp/p2/reseller/join", reseller_join),
    _route("GET", "/api/miniapp/p2/weekly-report", weekly_report),
    _route("POST", "/api/miniapp/p2/backup/trigger", backup_trigger, admin=True),
    _route("GET", "/api/miniapp/p2/backup/list", backup_list, admin=True),
    _route("GET", "/api/miniapp/p2/2fa/status", twofa_status),
    _route("POST", "/api/miniapp/p2/2fa/setup", twofa_setup),
    _route("POST", "/api/miniapp/p2/2fa/verify", twofa_verify),
    _route("GET", "/api/miniapp/p2/sessions", sessions_list),
    _route("GET", "/api/miniapp/p2/xp", xp_get),
    _route("GET", "/api/miniapp/p2/leaderboard", leaderboard),
    _route("GET", "/api/miniapp/p2/friends", friends_list),
    _route("POST", "/api/miniapp/p2/friends", friends_add),
    _route("POST", "/api/miniapp/p2/friends/delete", friends_delete),
    _route("GET", "/api/miniapp/p2/enemies", enemies_list),
    _route("POST", "/api/miniapp/p2/enemies", enemies_add),
    _route("POST", "/api/miniapp/p2/enemies/delete", enemies_delete),
    _route("GET", "/api/miniapp/p2/enemy-reply", enemy_reply_get),
    _route("POST", "/api/miniapp/p2/enemy-reply", enemy_reply_set),
    _route("GET", "/api/miniapp/p2/stats", stats_get),
    _route("GET", "/api/miniapp/p2/tags", tags_list),
    _route("POST", "/api/miniapp/p2/tags", tags_add),
    _route("POST", "/api/miniapp/p2/tags/delete", tags_delete),
    _route("GET", "/api/miniapp/p2/keyword-alerts", keyword_alerts_list),
    _route("POST", "/api/miniapp/p2/keyword-alerts", keyword_alerts_add),
    _route("POST", "/api/miniapp/p2/keyword-alerts/delete", keyword_alerts_delete),
    _route("GET", "/api/miniapp/p2/premium-emoji", premium_emoji_get, admin=True),
    _route("POST", "/api/miniapp/p2/premium-emoji", premium_emoji_set, admin=True),
    _route("GET", "/api/miniapp/p2/premium-emoji/buttons",
           premium_emoji_buttons, admin=True),
    _route("POST", "/api/miniapp/p2/premium-emoji/buttons/set",
           premium_emoji_button_set, admin=True),
    _route("POST", "/api/miniapp/p2/premium-emoji/buttons/remove",
           premium_emoji_button_remove, admin=True),
]
