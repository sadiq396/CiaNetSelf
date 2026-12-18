# -*- coding: utf-8 -*-
"""cianet/user_features.py — شش قابلیت کاربر CiaNet Self ᵛ¹ˑ⁵.

۱) پاسخ خودکار کلمه‌ای  ۲) پیام زمان‌بندی‌شده  ۳) ذخیره استوری/عکس پروفایل
۴) آمار گروه و اعضای فعال  ۵) بکاپ خودکار تنظیمات  ۶) پاسخ خودکار آفلاین/AFK

ماژول pure-stdlib است (بدون Telethon/FastAPI) تا در تست و هر سه سطح
(مینی‌اپ، پنل ربات راهنما، دستور نقطه‌دار سلف) با یک state مشترک DB
استفاده شود. ارسال واقعی پیام/دانلود رسانه کار سلف‌بات است؛ این‌جا فقط
DB، اعتبارسنجی، صف‌ها، محدودیت نرخ و متن‌های فارسی است.

امنیت/ضدبن:
- هر ردیف user_id دارد و همه‌ی خواندن/حذف‌ها با همان user_id فیلتر
  می‌شوند (ایزولاسیون بین کاربران).
- پاسخ کلمه‌ای: cooldown ‏۸ ثانیه + سقف ۲۰ پاسخ/ساعت برای هر فرستنده
  (همان الگوی دشمن)؛ به پیام خود کاربر و دستورها هرگز جواب نمی‌دهد.
- پاسخ آفلاین: فقط پیوی، نه ربات/خود کاربر/دستور؛ برای هر فرستنده
  پیام ۱، بعد از ۱۰ پیام دیگر و سپس هر ۱۵ پیام دیگر یک پاسخ
  (نه هر پیام)؛ با AFK موجود (afk_status) یکپارچه است.
- بکاپ فقط جدول‌های تنظیماتِ allowlist را می‌گیرد؛ سشن، توکن، رمز،
  کیف پول و سفارش هرگز داخل بکاپ تنظیمات نمی‌آیند.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

__all__ = [
    "ensure_user_feature_tables", "normalize_chat_ref", "is_command_text",
    # 1 keyword reply
    "kw_get_settings", "kw_set_enabled", "kw_add_rule", "kw_list_rules",
    "kw_delete_rule", "kw_set_rule_active", "match_keyword_reply",
    "KW_COOLDOWN_SEC", "KW_HOURLY_CAP",
    # 2 scheduled
    "parse_schedule_when", "schedule_add", "schedule_list",
    "schedule_cancel", "claim_due_scheduled", "finish_scheduled",
    "requeue_scheduled", "SCHEDULE_TIMEZONES",
    # 3 story/profile saver
    "story_enqueue", "story_list_requests", "story_list_items",
    "story_get_item", "claim_next_story_request",
    "claim_story_request_by_id", "story_add_item",
    "finish_story_request",
    # 4 group stats
    "gstats_enqueue", "gstats_list", "claim_next_gstats_request",
    "finish_gstats_request", "compute_group_stats", "format_group_stats_fa",
    # 4b group admins (owner + admins)
    "gadm_enqueue", "gadm_list", "claim_next_gadm_request",
    "claim_gadm_request_by_id", "finish_gadm_request",
    "format_group_admins_fa", "normalize_group_ref",
    # 5 settings backup
    "backup_get_settings", "backup_set_settings", "create_settings_backup",
    "list_settings_backups", "restore_settings_backup",
    "maybe_auto_backup", "BACKUP_TABLES",
    # 6 offline/AFK reply
    "offline_get_settings", "offline_set_settings", "offline_add_text",
    "offline_list_texts", "offline_delete_text", "offline_reply_decide",
    "offline_clear_hit", "offline_reset_hits",
    "OFFLINE_SECOND_AFTER", "OFFLINE_REPEAT_AFTER",
    # dot commands
    "is_user_feature_command", "dispatch_user_feature_command",
    "FEATURE_COMMAND_HELP_FA",
]

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                           "01234567890123456789")
KW_COOLDOWN_SEC = 8.0
KW_HOURLY_CAP = 20
# پاسخ آفلاین/AFK: پیام اول، +۱۰ پیام همان نفر، بعد هر +۱۵ پیام
OFFLINE_SECOND_AFTER = 10
OFFLINE_REPEAT_AFTER = 15
KW_MAX_RULES = 100
SCHEDULE_TIMEZONES = {"kabul": "Asia/Kabul", "tehran": "Asia/Tehran"}
_TZ_ALIASES = {
    "kabul": "Asia/Kabul", "asia/kabul": "Asia/Kabul",
    "کابل": "Asia/Kabul", "افغانستان": "Asia/Kabul", "afghanistan": "Asia/Kabul",
    "tehran": "Asia/Tehran", "asia/tehran": "Asia/Tehran",
    "تهران": "Asia/Tehran", "ایران": "Asia/Tehran", "iran": "Asia/Tehran",
}
_TZ_FA = {"Asia/Kabul": "کابل (افغانستان)", "Asia/Tehran": "تهران (ایران)"}


def _connect(db_path):
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _now_iso(ts=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ",
                         time.gmtime(time.time() if ts is None else ts))


def _uid(user_id):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        raise ValueError("کاربر نامعتبر است")
    if uid <= 0:
        raise ValueError("کاربر نامعتبر است")
    return uid


def normalize_chat_ref(ref):
    """آیدی عددی یا @یوزرنیم یا لینک t.me → شکل استاندارد یا None.

    همان قرارداد miniapp_api.normalize_chat_ref (ارقام فارسی هم قبول)."""
    if ref is None:
        return None
    text = str(ref).strip().translate(_FA_DIGITS)
    if not text:
        return None
    m = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/(@?[A-Za-z0-9_]{3,64})/?", text)
    if m:
        text = m.group(1)
    if re.fullmatch(r"-?\d{3,20}", text):
        return text
    if text.startswith("@"):
        text = text[1:]
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,63}", text):
        return "@" + text
    return None


def normalize_group_ref(ref):
    """لینک/@یوزرنیم/آیدی عددی گروه → شکل استاندارد یا None.

    لینک عمومی t.me/group و telegram.me/group و @group و آیدی عددی
    (با -100 هم) قبول است. لینک دعوت خصوصی (t.me/+… یا joinchat)
    عمداً None است: بدون عضویت نمی‌شود ادمین‌هایش را دید و حدس هم
    زده نمی‌شود."""
    if ref is None:
        return None
    text = str(ref).strip().translate(_FA_DIGITS)
    if not text:
        return None
    if re.search(r"(?:t|telegram)\.me/(?:\+|joinchat/)", text, re.I):
        return None
    return normalize_chat_ref(text)


_COMMAND_HEADS = {
    "پنل", "راهنما", "تایم", "سلف", "ترجمه", "قالب", "حذف", "کپی",
    "دشمن", "دوست", "متن", "ردیاب", "ضد", "حضور", "آنلاین", "آفلاین",
    "افلاین", "مشخصات", "تیکت", "افک", "یادآور", "پاسخ", "بکاپ",
    "ذخیره", "آمار", "پیام", "help", "panel", "start",
}


def is_command_text(text):
    """پیام دستور است؟ (نقطه/اسلش یا سرِ دستور شناخته‌شده‌ی بدون نقطه)"""
    t = (text or "").strip()
    if not t:
        return True
    if t[0] in "./／．":
        return True
    head = t.split(None, 1)[0].strip("‌")
    return head in _COMMAND_HEADS


def ensure_user_feature_tables(db_path):
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS kw_reply_settings (
              user_id INTEGER PRIMARY KEY,
              enabled INTEGER NOT NULL DEFAULT 1,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS kw_reply_rules (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              keyword TEXT NOT NULL,
              reply TEXT NOT NULL,
              is_active INTEGER NOT NULL DEFAULT 1,
              created_at TEXT,
              UNIQUE(user_id, keyword));
            CREATE TABLE IF NOT EXISTS kw_reply_hits (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              chat_id INTEGER NOT NULL,
              sender_id INTEGER NOT NULL,
              rule_id INTEGER,
              ts REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_kw_hits
              ON kw_reply_hits(user_id, sender_id, ts);
            CREATE TABLE IF NOT EXISTS user_scheduled_messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              chat_ref TEXT NOT NULL,
              text TEXT NOT NULL,
              timezone TEXT NOT NULL DEFAULT 'Asia/Tehran',
              run_at REAL NOT NULL,
              run_at_local TEXT,
              status TEXT NOT NULL DEFAULT 'pending',
              result TEXT,
              attempts INTEGER NOT NULL DEFAULT 0,
              created_at TEXT,
              updated_at TEXT);
            CREATE INDEX IF NOT EXISTS idx_user_sched_due
              ON user_scheduled_messages(status, run_at);
            CREATE TABLE IF NOT EXISTS story_save_requests (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              target_ref TEXT NOT NULL,
              want TEXT NOT NULL DEFAULT 'both',
              status TEXT NOT NULL DEFAULT 'pending',
              result TEXT,
              created_at TEXT,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS story_save_items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              request_id INTEGER,
              user_id INTEGER NOT NULL,
              target_ref TEXT,
              kind TEXT NOT NULL,
              caption TEXT,
              file_path TEXT,
              media_type TEXT,
              created_at TEXT);
            CREATE TABLE IF NOT EXISTS group_stats_requests (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              chat_ref TEXT NOT NULL,
              days INTEGER NOT NULL DEFAULT 7,
              status TEXT NOT NULL DEFAULT 'pending',
              result_json TEXT,
              result TEXT,
              created_at TEXT,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS group_admin_requests (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              chat_ref TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending',
              result_json TEXT,
              result TEXT,
              created_at TEXT,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS user_backup_settings (
              user_id INTEGER PRIMARY KEY,
              enabled INTEGER NOT NULL DEFAULT 1,
              interval_hours INTEGER NOT NULL DEFAULT 24,
              last_backup_at REAL,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS user_settings_backups (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              kind TEXT NOT NULL DEFAULT 'manual',
              label TEXT,
              payload_json TEXT NOT NULL,
              size_bytes INTEGER NOT NULL DEFAULT 0,
              created_at TEXT);
            CREATE TABLE IF NOT EXISTS offline_reply_settings (
              user_id INTEGER PRIMARY KEY,
              enabled INTEGER NOT NULL DEFAULT 0,
              cooldown_hours REAL NOT NULL DEFAULT 6,
              idle_minutes INTEGER NOT NULL DEFAULT 15,
              updated_at TEXT);
            CREATE TABLE IF NOT EXISTS offline_reply_texts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              text TEXT NOT NULL,
              created_at TEXT);
            CREATE TABLE IF NOT EXISTS offline_reply_hits (
              user_id INTEGER NOT NULL,
              sender_id INTEGER NOT NULL,
              last_ts REAL NOT NULL,
              msg_count INTEGER NOT NULL DEFAULT 0,
              next_reply_at INTEGER NOT NULL DEFAULT 1,
              PRIMARY KEY(user_id, sender_id));
            """
        )
        cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(offline_reply_hits)")}
        if "msg_count" not in cols:
            conn.execute("ALTER TABLE offline_reply_hits ADD COLUMN"
                         " msg_count INTEGER NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE offline_reply_hits ADD COLUMN"
                         " next_reply_at INTEGER NOT NULL DEFAULT 1")
            # ردیف قدیمی یعنی قبلاً یک پاسخ رفته؛ پاسخ بعدی بعد از
            # ۱۰ پیام دیگر همان نفر است، نه بلافاصله بعد از آپدیت.
            conn.execute("UPDATE offline_reply_hits SET msg_count = 1,"
                         " next_reply_at = 11")


def _row(row):
    return dict(row) if row is not None else None


# ═══ ۱) پاسخ خودکار کلمه‌ای ═══════════════════════════════════════

def kw_get_settings(db_path, user_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT enabled FROM kw_reply_settings WHERE user_id = ?",
            (_uid(user_id),)).fetchone()
    # پیش‌فرض روشن است: کاربر با افزودن قانون صریحاً آن را خواسته؛
    # خاموش‌کردن از هر سه جا ممکن است.
    return {"enabled": bool(row["enabled"]) if row else True}


def kw_set_enabled(db_path, user_id, enabled):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO kw_reply_settings (user_id, enabled, updated_at)"
            " VALUES (?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
            " enabled = excluded.enabled, updated_at = excluded.updated_at",
            (_uid(user_id), 1 if enabled else 0, _now_iso()))
    return kw_get_settings(db_path, user_id)


def kw_add_rule(db_path, user_id, keyword, reply):
    uid = _uid(user_id)
    keyword = str(keyword or "").strip()
    reply = str(reply or "").strip()
    if not keyword or len(keyword) > 100:
        raise ValueError("کلمه کلیدی را وارد کن (حداکثر ۱۰۰ کاراکتر)")
    if not reply or len(reply) > 1000:
        raise ValueError("متن پاسخ را وارد کن (حداکثر ۱۰۰۰ کاراکتر)")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM kw_reply_rules WHERE user_id = ?",
            (uid,)).fetchone()["c"]
        if n >= KW_MAX_RULES:
            raise ValueError(f"حداکثر {KW_MAX_RULES} قانون پاسخ کلمه‌ای داری")
        cur = conn.execute(
            "INSERT INTO kw_reply_rules (user_id, keyword, reply,"
            " is_active, created_at) VALUES (?, ?, ?, 1, ?)"
            " ON CONFLICT(user_id, keyword) DO UPDATE SET"
            " reply = excluded.reply, is_active = 1",
            (uid, keyword, reply, _now_iso()))
        row = conn.execute(
            "SELECT * FROM kw_reply_rules WHERE user_id = ? AND keyword = ?",
            (uid, keyword)).fetchone()
    return _row(row)


def kw_list_rules(db_path, user_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM kw_reply_rules WHERE user_id = ? ORDER BY id",
            (_uid(user_id),)).fetchall()
    return [_row(r) for r in rows]


def kw_delete_rule(db_path, user_id, rule_id=None, keyword=None, index=None):
    """حذف با آیدی، کلمه، یا شماره‌ی لیست (۱-مبنا). True یعنی حذف شد."""
    uid = _uid(user_id)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        if index is not None:
            rows = conn.execute(
                "SELECT id FROM kw_reply_rules WHERE user_id = ?"
                " ORDER BY id", (uid,)).fetchall()
            i = int(index) - 1
            if i < 0 or i >= len(rows):
                return False
            rule_id = rows[i]["id"]
        if rule_id is not None:
            cur = conn.execute(
                "DELETE FROM kw_reply_rules WHERE id = ? AND user_id = ?",
                (int(rule_id), uid))
        elif keyword:
            cur = conn.execute(
                "DELETE FROM kw_reply_rules WHERE user_id = ?"
                " AND keyword = ?", (uid, str(keyword).strip()))
        else:
            return False
        return cur.rowcount > 0


def kw_edit_rule(db_path, user_id, reply, rule_id=None, index=None,
                 keyword=None):
    """ویرایش متن پاسخ (و در صورت دادن، کلمه) قانون با آیدی/شماره لیست."""
    uid = _uid(user_id)
    reply = str(reply or "").strip()
    if not reply or len(reply) > 1000:
        raise ValueError("متن پاسخ را وارد کن (حداکثر ۱۰۰۰ کاراکتر)")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        if rule_id is None and index is not None:
            rows = conn.execute(
                "SELECT id FROM kw_reply_rules WHERE user_id = ? ORDER BY id",
                (uid,)).fetchall()
            i = int(index) - 1
            if i < 0 or i >= len(rows):
                raise ValueError("شماره قانون پیدا نشد")
            rule_id = rows[i]["id"]
        if rule_id is None:
            raise ValueError("شناسه قانون لازم است")
        if keyword:
            keyword = str(keyword).strip()
            if len(keyword) > 100:
                raise ValueError("کلمه کلیدی حداکثر ۱۰۰ کاراکتر است")
            cur = conn.execute(
                "UPDATE kw_reply_rules SET keyword = ?, reply = ?,"
                " is_active = 1 WHERE id = ? AND user_id = ?",
                (keyword, reply, int(rule_id), uid))
        else:
            cur = conn.execute(
                "UPDATE kw_reply_rules SET reply = ?"
                " WHERE id = ? AND user_id = ?",
                (reply, int(rule_id), uid))
        if not cur.rowcount:
            raise ValueError("قانون پیدا نشد")
        row = conn.execute(
            "SELECT * FROM kw_reply_rules WHERE id = ?",
            (int(rule_id),)).fetchone()
    return _row(row)


def kw_set_rule_active(db_path, user_id, rule_id, active):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE kw_reply_rules SET is_active = ?"
            " WHERE id = ? AND user_id = ?",
            (1 if active else 0, int(rule_id), _uid(user_id)))
        return cur.rowcount > 0


def _normalize_match_text(text):
    t = str(text or "").lower()
    t = t.replace("ي", "ی").replace("ك", "ک").replace("‌", " ")
    return re.sub(r"\s+", " ", t).strip()


def match_keyword_reply(db_path, user_id, text, chat_id, sender_id,
                        now=None, record=True):
    """اگر پیام ورودی قانون فعالی را شامل شود و محدودیت نرخ اجازه دهد،
    متن پاسخ را برمی‌گرداند؛ وگرنه None.

    هرگز: پیام خود کاربر، دستور، متن خالی، قابلیت خاموش.
    محدودیت نرخ (مثل دشمن): ۸ ثانیه cooldown برای هر (چت، فرستنده)
    و حداکثر ۲۰ پاسخ در ساعت برای هر فرستنده. طولانی‌ترین کلمه اول.
    """
    try:
        uid = _uid(user_id)
        sid = int(sender_id)
    except (TypeError, ValueError):
        return None
    if sid == uid or sid == 777000 or not str(text or "").strip():
        return None
    if is_command_text(text):
        return None
    if not kw_get_settings(db_path, uid)["enabled"]:
        return None
    rules = [r for r in kw_list_rules(db_path, uid) if r["is_active"]]
    if not rules:
        return None
    haystack = _normalize_match_text(text)
    matched = None
    for rule in sorted(rules, key=lambda r: -len(r["keyword"])):
        if _normalize_match_text(rule["keyword"]) in haystack:
            matched = rule
            break
    if matched is None:
        return None
    ts = time.time() if now is None else float(now)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            last = conn.execute(
                "SELECT MAX(ts) AS m FROM kw_reply_hits WHERE user_id = ?"
                " AND chat_id = ? AND sender_id = ?",
                (uid, int(chat_id), sid)).fetchone()["m"]
            if last is not None and ts - float(last) < KW_COOLDOWN_SEC:
                conn.execute("COMMIT")
                return None
            hour = conn.execute(
                "SELECT COUNT(*) AS c FROM kw_reply_hits WHERE user_id = ?"
                " AND sender_id = ? AND ts > ?",
                (uid, sid, ts - 3600)).fetchone()["c"]
            if hour >= KW_HOURLY_CAP:
                conn.execute("COMMIT")
                return None
            if record:
                conn.execute(
                    "INSERT INTO kw_reply_hits (user_id, chat_id,"
                    " sender_id, rule_id, ts) VALUES (?, ?, ?, ?, ?)",
                    (uid, int(chat_id), sid, matched["id"], ts))
                # پاک‌سازی سبک hits قدیمی‌تر از یک روز
                conn.execute(
                    "DELETE FROM kw_reply_hits WHERE user_id = ? AND ts < ?",
                    (uid, ts - 86400))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return matched["reply"]


# ═══ ۲) پیام زمان‌بندی‌شده ═════════════════════════════════════════

def _tz_name(value):
    key = str(value or "").strip().lower().replace("‌", "")
    tz = _TZ_ALIASES.get(key)
    if not tz:
        raise ValueError(
            "منطقه زمانی را «کابل» (افغانستان) یا «تهران» (ایران) انتخاب کن")
    return tz


def parse_schedule_when(date_str, time_str=None, tz_value="tehran", now=None):
    """تاریخ+ساعت محلی در کابل/تهران → (epoch_utc, tz, متن محلی).

    date_str می‌تواند «2026-12-12» یا «2026-12-12 21:30» یا ISO با T
    باشد؛ ارقام فارسی قبول است. زمان گذشته خطای فارسی می‌دهد."""
    tz = _tz_name(tz_value)
    raw = str(date_str or "").strip().translate(_FA_DIGITS)
    if time_str:
        raw = raw + " " + str(time_str).strip().translate(_FA_DIGITS)
    raw = raw.replace("T", " ").replace("/", "-")
    raw = re.sub(r"\s+", " ", raw).strip()
    dt = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    if dt is None:
        raise ValueError(
            "تاریخ و ساعت را درست وارد کن، مثل 2026-12-12 و 21:30")
    try:
        _tzinfo = ZoneInfo(tz)
    except Exception:
        # ویندوز بدون tzdata: آفست ثابت کابل/تهران
        from datetime import timedelta, timezone as _tzmod
        _off = {"Asia/Kabul": 4.5, "Asia/Tehran": 3.5}.get(tz, 0)
        _tzinfo = _tzmod(timedelta(hours=_off))
    local = dt.replace(tzinfo=_tzinfo)
    epoch = local.timestamp()
    ts_now = time.time() if now is None else float(now)
    if epoch <= ts_now:
        raise ValueError(
            "زمان انتخاب‌شده گذشته است — یک زمان در آینده انتخاب کن")
    return epoch, tz, local.strftime("%Y-%m-%d %H:%M")


def _sched_row(row):
    d = _row(row)
    if d:
        d["timezone_fa"] = _TZ_FA.get(d.get("timezone"), d.get("timezone"))
    return d


def schedule_add(db_path, user_id, chat_ref, text, date_str, time_str=None,
                 tz_value="tehran", now=None):
    uid = _uid(user_id)
    ref = normalize_chat_ref(chat_ref)
    if not ref:
        raise ValueError(
            "آیدی عددی یا یوزرنیم چت مقصد را درست وارد کن، مثل @group")
    body = str(text or "").strip()
    if not body or len(body) > 4096:
        raise ValueError("متن پیام زمان‌بندی‌شده را وارد کن (حداکثر ۴۰۹۶ کاراکتر)")
    epoch, tz, local = parse_schedule_when(date_str, time_str, tz_value, now=now)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM user_scheduled_messages"
            " WHERE user_id = ? AND status = 'pending'", (uid,)).fetchone()["c"]
        if pending >= 100:
            raise ValueError("حداکثر ۱۰۰ پیام زمان‌بندی‌شده در انتظار داری")
        cur = conn.execute(
            "INSERT INTO user_scheduled_messages (user_id, chat_ref, text,"
            " timezone, run_at, run_at_local, status, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (uid, ref, body, tz, epoch, local, _now_iso(), _now_iso()))
        row = conn.execute(
            "SELECT * FROM user_scheduled_messages WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _sched_row(row)


def schedule_list(db_path, user_id, limit=30):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM user_scheduled_messages WHERE user_id = ?"
            " ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,"
            " run_at ASC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), 100)))).fetchall()
    return [_sched_row(r) for r in rows]


def schedule_cancel(db_path, user_id, sched_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE user_scheduled_messages SET status = 'cancelled',"
            " updated_at = ? WHERE id = ? AND user_id = ?"
            " AND status = 'pending'",
            (_now_iso(), int(sched_id), _uid(user_id)))
        return cur.rowcount > 0


def claim_due_scheduled(db_path, user_ids, now=None):
    """قدیمی‌ترین پیام سررسیدشده‌ی این کاربران را اتمیک claim می‌کند."""
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ts = time.time() if now is None else float(now)
    ensure_user_feature_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM user_scheduled_messages WHERE user_id IN (%s)"
                " AND ((status = 'pending' AND run_at <= ?)"
                "      OR (status = 'sending' AND updated_at < ?))"
                " ORDER BY run_at ASC LIMIT 1" % marks,
                (*ids, ts, _now_iso(ts - 900))).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE user_scheduled_messages SET status = 'sending',"
                " attempts = attempts + 1, updated_at = ? WHERE id = ?",
                (_now_iso(ts), row["id"]))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _sched_row(row)
    claimed["status"] = "sending"
    claimed["attempts"] = int(claimed.get("attempts") or 0) + 1
    return claimed


def finish_scheduled(db_path, sched_id, ok, result=""):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE user_scheduled_messages SET status = ?, result = ?,"
            " updated_at = ? WHERE id = ?",
            ("sent" if ok else "failed", str(result or "")[:500],
             _now_iso(), int(sched_id)))


def requeue_scheduled(db_path, sched_id, delay_sec=60, result=""):
    """برگرداندن به صف (FloodWait/گیت ضدبن) با تأخیر."""
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE user_scheduled_messages SET status = 'pending',"
            " run_at = ?, result = ?, updated_at = ? WHERE id = ?",
            (time.time() + max(5, float(delay_sec)),
             str(result or "")[:500], _now_iso(), int(sched_id)))


# ═══ ۳) ذخیره استوری و عکس پروفایل ════════════════════════════════

def story_enqueue(db_path, user_id, target_ref, want="both"):
    uid = _uid(user_id)
    ref = normalize_chat_ref(target_ref)
    if not ref:
        raise ValueError("یوزرنیم یا آیدی عددی کاربر را درست وارد کن، مثل @user")
    want = str(want or "both").strip().lower()
    if want not in ("both", "story", "profile"):
        want = "both"
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO story_save_requests (user_id, target_ref, want,"
            " status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'pending', ?, ?)",
            (uid, ref, want, _now_iso(), _now_iso()))
        row = conn.execute(
            "SELECT * FROM story_save_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _row(row)


def story_list_requests(db_path, user_id, limit=10):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM story_save_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_row(r) for r in rows]


def story_list_items(db_path, user_id, limit=30):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, request_id, target_ref, kind, caption,"
            " media_type, created_at FROM story_save_items"
            " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), 100)))).fetchall()
    return [_row(r) for r in rows]


def story_get_item(db_path, user_id, item_id):
    """آیتم ذخیره‌شده فقط برای مالکش (شامل file_path برای سرو فایل)."""
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM story_save_items WHERE id = ? AND user_id = ?",
            (int(item_id), _uid(user_id))).fetchone()
    return _row(row)


def claim_next_story_request(db_path, user_ids):
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_user_feature_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM story_save_requests WHERE user_id IN (%s)"
                " AND (status = 'pending' OR (status = 'running'"
                "      AND updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE story_save_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?", (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _row(row)
    claimed["status"] = "running"
    return claimed


def claim_story_request_by_id(db_path, request_id):
    """claim اتمیک یک درخواست مشخص (دستور نقطه‌دار مستقیم اجرا می‌کند
    تا صف پس‌زمینه همان درخواست را دوباره اجرا نکند)."""
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM story_save_requests WHERE id = ?"
                " AND status = 'pending'", (int(request_id),)).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE story_save_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?",
                (int(request_id),))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _row(row)
    claimed["status"] = "running"
    return claimed


def story_add_item(db_path, user_id, request_id, target_ref, kind,
                   file_path, caption="", media_type=""):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO story_save_items (request_id, user_id,"
            " target_ref, kind, caption, file_path, media_type,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (request_id, _uid(user_id), target_ref,
             kind if kind in ("story", "profile") else "story",
             str(caption or "")[:500], str(file_path or ""),
             str(media_type or "")[:50], _now_iso()))
        return cur.lastrowid


def finish_story_request(db_path, request_id, ok, result=""):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE story_save_requests SET status = ?, result = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed", str(result or "")[:800],
             int(request_id)))


# ═══ ۴) آمار گروه و اعضای فعال ════════════════════════════════════

def _gstats_days(days):
    try:
        d = int(str(days).translate(_FA_DIGITS)) if days is not None else 7
    except (TypeError, ValueError):
        raise ValueError("بازه آمار را با عدد روز وارد کن، مثل 7 یا 30")
    if d < 1 or d > 90:
        raise ValueError("بازه آمار باید بین ۱ تا ۹۰ روز باشد")
    return d


def gstats_enqueue(db_path, user_id, chat_ref, days=7):
    uid = _uid(user_id)
    # لینک عمومی https://t.me/group و @یوزرنیم و آیدی عددی هر سه قبول؛
    # لینک دعوت خصوصی (t.me/+…) رد می‌شود چون بدون عضویت آماری نیست.
    ref = normalize_group_ref(chat_ref)
    if not ref:
        raise ValueError(
            "لینک گروه، @یوزرنیم یا آیدی عددی گروه را درست وارد کن، "
            "مثل https://t.me/group یا @group؛ لینک دعوت خصوصی "
            "(t.me/+…) بدون عضویت قابل بررسی نیست")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO group_stats_requests (user_id, chat_ref, days,"
            " status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'pending', ?, ?)",
            (uid, ref, _gstats_days(days), _now_iso(), _now_iso()))
        row = conn.execute(
            "SELECT * FROM group_stats_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _gstats_row(row)


def _gstats_row(row):
    d = _row(row)
    if d is not None:
        raw = d.pop("result_json", None)
        try:
            d["stats"] = json.loads(raw) if raw else None
        except (TypeError, ValueError):
            d["stats"] = None
    return d


def gstats_list(db_path, user_id, limit=10):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM group_stats_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_gstats_row(r) for r in rows]


def claim_next_gstats_request(db_path, user_ids):
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_user_feature_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM group_stats_requests WHERE user_id IN (%s)"
                " AND (status = 'pending' OR (status = 'running'"
                "      AND updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE group_stats_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?", (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _gstats_row(row)
    claimed["status"] = "running"
    return claimed


def finish_gstats_request(db_path, request_id, ok, stats=None, result=""):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE group_stats_requests SET status = ?,"
            " result_json = ?, result = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed",
             json.dumps(stats, ensure_ascii=False) if stats else None,
             str(result or "")[:800], int(request_id)))


def compute_group_stats(messages, days=7, now=None, top=15):
    """آمار خالص از لیست پیام‌ها: [{sender_id, sender_name, ts}].

    فقط پیام‌های داخل بازه شمرده می‌شوند؛ رتبه‌بندی فعال‌ترین اعضا،
    مجموع، تعداد اعضای فعال و شمارش روزانه برمی‌گردد."""
    d = _gstats_days(days)
    ts_now = time.time() if now is None else float(now)
    since = ts_now - d * 86400
    counts = {}
    names = {}
    per_day = {}
    total = 0
    for msg in messages or []:
        try:
            sid = int(msg.get("sender_id"))
            ts = float(msg.get("ts"))
        except (TypeError, ValueError, AttributeError):
            continue
        if ts < since or ts > ts_now + 300:
            continue
        total += 1
        counts[sid] = counts.get(sid, 0) + 1
        name = str(msg.get("sender_name") or "").strip()
        if name and sid not in names:
            names[sid] = name
        day = time.strftime("%Y-%m-%d", time.gmtime(ts))
        per_day[day] = per_day.get(day, 0) + 1
    ranking = [
        {"sender_id": sid, "name": names.get(sid, ""), "count": count,
         "percent": round(count * 100.0 / total, 1) if total else 0}
        for sid, count in sorted(counts.items(),
                                 key=lambda kv: (-kv[1], kv[0]))[:top]
    ]
    return {
        "days": d, "total_messages": total,
        "active_members": len(counts), "ranking": ranking,
        "per_day": [{"date": k, "count": per_day[k]}
                    for k in sorted(per_day)],
        "since": since, "until": ts_now,
    }


def format_group_stats_fa(stats, chat_title=""):
    if not stats:
        return "📊 آماری در دسترس نیست."
    lines = [f"📊 **آمار گروه**{(' — ' + chat_title) if chat_title else ''}",
             f"بازه: {stats['days']} روز اخیر"]
    if stats.get("members_count") is not None:
        lines.append(f"تعداد اعضا: **{stats['members_count']}**")
    lines += [f"مجموع پیام‌ها: **{stats['total_messages']}**",
              f"اعضای فعال: **{stats['active_members']}**"]
    if stats.get("ranking"):
        lines.append("\n🏆 **فعال‌ترین اعضا:**")
        for i, r in enumerate(stats["ranking"], 1):
            who = r.get("name") or str(r["sender_id"])
            lines.append(
                f"{i}. {who} — {r['count']} پیام ({r['percent']}٪)")
    else:
        lines.append("\nدر این بازه پیامی در گروه نبوده است.")
    admins = stats.get("admins") or {}
    if isinstance(admins, dict) and (admins.get("owner")
                                     or admins.get("admins")):
        names = []
        if admins.get("owner"):
            o = admins["owner"]
            names.append("👑 " + (o.get("name")
                                  or ("@" + o["username"]
                                      if o.get("username") else str(o.get("id")))))
        for a in (admins.get("admins") or [])[:20]:
            names.append(a.get("name")
                         or ("@" + a["username"] if a.get("username")
                             else str(a.get("id"))))
        lines.append("\n🛡 **ادمین‌ها:** " + "، ".join(names))
    return "\n".join(lines)


# ═══ ۴ب) ادمین‌های گروه (مالک اول، بعد ادمین‌ها) ═══════════════

def gadm_enqueue(db_path, user_id, chat_ref):
    uid = _uid(user_id)
    ref = normalize_group_ref(chat_ref)
    if not ref:
        raise ValueError(
            "لینک عمومی، @یوزرنیم یا آیدی عددی گروه را درست وارد کن، "
            "مثل https://t.me/group یا @group؛ لینک دعوت خصوصی "
            "(t.me/+…) بدون عضویت قابل بررسی نیست")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO group_admin_requests (user_id, chat_ref,"
            " status, created_at, updated_at)"
            " VALUES (?, ?, 'pending', ?, ?)",
            (uid, ref, _now_iso(), _now_iso()))
        row = conn.execute(
            "SELECT * FROM group_admin_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _gadm_row(row)


def _gadm_row(row):
    d = _row(row)
    if d is not None:
        raw = d.pop("result_json", None)
        try:
            d["admins"] = json.loads(raw) if raw else None
        except (TypeError, ValueError):
            d["admins"] = None
    return d


def gadm_list(db_path, user_id, limit=10):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM group_admin_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_gadm_row(r) for r in rows]


def _claim_gadm(db_path, where, params):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM group_admin_requests WHERE " + where +
                " ORDER BY id ASC LIMIT 1", params).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE group_admin_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?", (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _gadm_row(row)
    claimed["status"] = "running"
    return claimed


def claim_next_gadm_request(db_path, user_ids):
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    marks = ",".join("?" * len(ids))
    return _claim_gadm(
        db_path,
        "user_id IN (%s) AND (status = 'pending' OR"
        " (status = 'running'"
        "  AND updated_at < datetime('now', '-15 minutes')))" % marks,
        ids)


def claim_gadm_request_by_id(db_path, request_id):
    return _claim_gadm(
        db_path,
        "id = ? AND (status = 'pending' OR (status = 'running'"
        " AND updated_at < datetime('now', '-15 minutes')))",
        [int(request_id)])


def finish_gadm_request(db_path, request_id, ok, data=None, result=""):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE group_admin_requests SET status = ?,"
            " result_json = ?, result = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed",
             json.dumps(data, ensure_ascii=False) if data else None,
             str(result or "")[:4000], int(request_id)))


def _md_safe(text):
    return re.sub(r"[*_`\[\]]", "", str(text or "")).strip()


def format_group_admins_fa(data):
    """مالک اول، بعد ادمین‌ها: نام + @یوزرنیم + آیدی عددی."""
    if not data:
        return "👑 اطلاعاتی در دسترس نیست."
    title = _md_safe(data.get("chat_title") or data.get("chat_ref") or "")
    uname = str(data.get("chat_username") or "").strip().lstrip("@")
    lines = [f"👑 **ادمین‌های گروه**{(' — ' + title) if title else ''}"]
    if uname:
        lines.append(f"گروه: @{uname}")
    owner = data.get("owner")
    admins = [a for a in (data.get("admins") or []) if a]

    def _who(a):
        name = _md_safe(a.get("name")) or "بدون نام"
        un = str(a.get("username") or "").strip().lstrip("@")
        return (f"{name} — @{un} — آیدی: `{a.get('id')}`" if un else
                f"{name} — بدون یوزرنیم — آیدی: `{a.get('id')}`")

    if owner:
        lines.append(f"\n👑 **مالک گروه:**\n{_who(owner)}")
    else:
        lines.append("\n👑 مالک گروه در لیست ادمین‌ها دیده نشد.")
    if admins:
        lines.append(f"\n🛡️ **ادمین‌ها ({len(admins)} نفر):**")
        for i, a in enumerate(admins, 1):
            lines.append(f"{i}. {_who(a)}")
    else:
        lines.append("\n🛡️ ادمین دیگری ندارد.")
    if data.get("truncated"):
        lines.append("\n… لیست خیلی بلند بود و همین‌جا بریده شد.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# آیدی عددی گروه/کانال (2026-12-17): لینک/@یوزرنیم/آیدی ← آیدی
# عددی کامل (Bot API) + آیدی خام + مالک اگر تلگرام نشان بدهد.
# مالک پنهان، پنهان می‌ماند؛ چیزی ساخته نمی‌شود.
# ---------------------------------------------------------------------------

def ensure_chat_id_table(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_id_requests ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "user_id INTEGER NOT NULL, chat_ref TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'pending', "
        "result_json TEXT, result TEXT, "
        "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
        "finished_at TEXT)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_id_user "
        "ON chat_id_requests(user_id, id)")


def _chat_id_row(row):
    data = None
    if row["result_json"]:
        try:
            data = json.loads(row["result_json"])
        except Exception:
            data = None
    return {"id": row["id"], "user_id": row["user_id"],
            "chat_ref": row["chat_ref"], "status": row["status"],
            "data": data, "result": row["result"],
            "created_at": row["created_at"],
            "finished_at": row["finished_at"]}


def chat_id_enqueue(db_path, user_id, chat_ref):
    ref = str(chat_ref or "").strip()
    if not ref:
        raise ValueError(
            "لینک عمومی، @یوزرنیم یا آیدی عددی گروه/کانال را وارد کن")
    if len(ref) > 300:
        raise ValueError("لینک خیلی بلند است")
    with _connect(db_path) as conn:
        ensure_chat_id_table(conn)
        cur = conn.execute(
            "INSERT INTO chat_id_requests(user_id, chat_ref) "
            "VALUES(?,?)", (int(user_id), ref))
        rid = cur.lastrowid
        conn.commit()
        row = conn.execute(
            "SELECT * FROM chat_id_requests WHERE id=?",
            (rid,)).fetchone()
    return _chat_id_row(row)


def chat_id_list(db_path, user_id, limit=10):
    with _connect(db_path) as conn:
        ensure_chat_id_table(conn)
        rows = conn.execute(
            "SELECT * FROM chat_id_requests WHERE user_id=? "
            "ORDER BY id DESC LIMIT ?",
            (int(user_id), max(1, min(50, int(limit))))).fetchall()
    return [_chat_id_row(r) for r in rows]


def claim_next_chat_id_request(db_path, user_ids):
    ids = ([int(u) for u in user_ids if u]
           if isinstance(user_ids, (list, tuple, set))
           else [int(user_ids)])
    if not ids:
        return None
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        ensure_chat_id_table(conn)
        row = conn.execute(
            "SELECT * FROM chat_id_requests WHERE user_id IN (%s) "
            "AND status='pending' ORDER BY id LIMIT 1" % marks,
            ids).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE chat_id_requests SET status='running' WHERE id=?",
            (row["id"],))
        conn.commit()
        row = conn.execute(
            "SELECT * FROM chat_id_requests WHERE id=?",
            (row["id"],)).fetchone()
    return _chat_id_row(row)


def finish_chat_id_request(db_path, request_id, ok, data, result):
    with _connect(db_path) as conn:
        ensure_chat_id_table(conn)
        conn.execute(
            "UPDATE chat_id_requests SET status=?, result_json=?, "
            "result=?, finished_at=CURRENT_TIMESTAMP WHERE id=?",
            ("done" if ok else "failed",
             json.dumps(data, ensure_ascii=False) if data else None,
             str(result or "")[:8000], int(request_id)))
        conn.commit()


def format_chat_identity_fa(data):
    """کارت پرمیوم آیدی عددی؛ آیدی‌ها داخل `code` برای کپی با ضربه."""
    if not data:
        return "🪪 **آیدی عددی**\n❌ نتیجه‌ای نیست."
    kind = data.get("kind_fa") or "گروه/کانال"
    lines = [f"🪪 **آیدی عددی {kind}**", ""]
    if data.get("title"):
        lines.append(f"◈ نام: **{data['title']}**")
    if data.get("username"):
        lines.append(f"◈ یوزرنیم: @{data['username']}")
    lines.append(f"◈ آیدی عددی کامل: `{data.get('marked_id')}`")
    lines.append(f"◈ آیدی خام: `{data.get('raw_id')}`")
    if data.get("members_count") is not None:
        lines.append(
            f"◈ اعضا/مشترک‌ها: {int(data['members_count']):,}"
            .replace(",", ""))
    owner = data.get("owner")
    if owner:
        who = owner.get("name") or "مالک"
        if owner.get("username"):
            who += f" (@{owner['username']})"
        lines.append(f"👑 مالک: **{who}** — `{owner.get('id')}`")
    elif data.get("kind") != "user":
        lines.append(
            "👑 مالک: تلگرام مالک این گروه/کانال را نشان نمی‌دهد؛ "
            "پنهان است و نمی‌شود پیدایش کرد.")
    lines.append("\nروی آیدی عددی بزن تا کپی شود.")
    return "\n".join(lines)


# ═══ ۵) بکاپ خودکار تنظیمات ═══════════════════════════════════════
# فقط جدول‌های تنظیمات کاربر؛ هیچ سشن/توکن/رمز/کیف‌پول/سفارشی این‌جا
# نیست. همه با ستون user_id فیلتر می‌شوند.
BACKUP_TABLES = [
    "user_format_mode", "user_translate_settings", "user_tracker_settings",
    "user_presence_settings", "user_reply_texts", "keyword_alerts",
    "miniapp_themes", "price_alerts", "user_favorites",
    "afk_status", "secretary_settings", "forward_rules",
    "friends", "enemies", "user_tags", "auto_replies",
    "p2_afk", "p2_secretary", "p2_group_settings", "p2_auto_forward",
    "p2_friends", "p2_enemies", "p2_tags", "p2_settings",
    "p2_auto_replies",
    "kw_reply_settings", "kw_reply_rules",
    "offline_reply_settings", "offline_reply_texts",
    "user_backup_settings",
    # زبان رابط + نوع اتصال + پاسخ قدیمی دشمن هم تنظیمات مشترک‌اند؛
    # بدون این‌ها بازیابی بکاپ آن‌ها را به حالت قبل برنمی‌گرداند.
    "user_ui_prefs", "miniapp_settings", "enemy_replies",
]
BACKUP_MAX_KEEP = 10
BACKUP_MAX_BYTES = 2 * 1024 * 1024


def backup_get_settings(db_path, user_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM user_backup_settings WHERE user_id = ?",
            (_uid(user_id),)).fetchone()
    if not row:
        return {"enabled": True, "interval_hours": 24,
                "last_backup_at": None}
    return {"enabled": bool(row["enabled"]),
            "interval_hours": int(row["interval_hours"]),
            "last_backup_at": row["last_backup_at"]}


def backup_set_settings(db_path, user_id, enabled=None, interval_hours=None):
    uid = _uid(user_id)
    cur = backup_get_settings(db_path, uid)
    if enabled is not None:
        cur["enabled"] = bool(enabled)
    if interval_hours is not None:
        try:
            hours = int(str(interval_hours).translate(_FA_DIGITS))
        except (TypeError, ValueError):
            raise ValueError("دوره بکاپ را با عدد ساعت وارد کن، مثل 24")
        if hours < 1 or hours > 720:
            raise ValueError("دوره بکاپ باید بین ۱ تا ۷۲۰ ساعت باشد")
        cur["interval_hours"] = hours
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_backup_settings (user_id, enabled,"
            " interval_hours, last_backup_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
            " enabled = excluded.enabled,"
            " interval_hours = excluded.interval_hours,"
            " updated_at = excluded.updated_at",
            (uid, 1 if cur["enabled"] else 0, cur["interval_hours"],
             cur["last_backup_at"], _now_iso()))
    return backup_get_settings(db_path, uid)


def _existing_tables(conn):
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}


def _table_columns(conn, table):
    return [r[1] for r in conn.execute(
        f"PRAGMA table_info({table})").fetchall()]


def create_settings_backup(db_path, user_id, kind="manual", now=None):
    """اسنپ‌شات تنظیمات کاربر؛ ردیف بکاپ (بدون payload) برمی‌گردد."""
    uid = _uid(user_id)
    ts = time.time() if now is None else float(now)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        existing = _existing_tables(conn)
        tables = {}
        for table in BACKUP_TABLES:
            if table not in existing:
                continue
            cols = _table_columns(conn, table)
            if "user_id" not in cols:
                continue
            rows = conn.execute(
                f"SELECT * FROM {table} WHERE user_id = ?", (uid,)).fetchall()
            tables[table] = [dict(r) for r in rows]
        payload = {"version": 1, "user_id": uid,
                   "created_at": _now_iso(ts), "tables": tables}
        payload_json = json.dumps(payload, ensure_ascii=False)
        if len(payload_json.encode("utf-8")) > BACKUP_MAX_BYTES:
            raise ValueError("حجم تنظیمات برای بکاپ خیلی زیاد است")
        label = ("بکاپ خودکار" if kind == "auto" else "بکاپ دستی") \
            + " — " + time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts))
        cur = conn.execute(
            "INSERT INTO user_settings_backups (user_id, kind, label,"
            " payload_json, size_bytes, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (uid, kind if kind in ("auto", "manual") else "manual", label,
             payload_json, len(payload_json.encode("utf-8")), _now_iso(ts)))
        backup_id = cur.lastrowid
        # فقط تازه‌ترین‌ها نگه داشته می‌شوند
        conn.execute(
            "DELETE FROM user_settings_backups WHERE user_id = ? AND id"
            " NOT IN (SELECT id FROM user_settings_backups"
            "         WHERE user_id = ? ORDER BY id DESC LIMIT ?)",
            (uid, uid, BACKUP_MAX_KEEP))
        conn.execute(
            "INSERT INTO user_backup_settings (user_id, enabled,"
            " interval_hours, last_backup_at, updated_at)"
            " VALUES (?, 1, 24, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
            " last_backup_at = excluded.last_backup_at",
            (uid, ts, _now_iso(ts)))
        row = conn.execute(
            "SELECT id, user_id, kind, label, size_bytes, created_at"
            " FROM user_settings_backups WHERE id = ?",
            (backup_id,)).fetchone()
    out = _row(row)
    out["tables"] = {k: len(v) for k, v in tables.items() if v}
    return out


def list_settings_backups(db_path, user_id, limit=10):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, user_id, kind, label, size_bytes, created_at"
            " FROM user_settings_backups WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (_uid(user_id), max(1, min(int(limit), BACKUP_MAX_KEEP)))).fetchall()
    return [_row(r) for r in rows]


def restore_settings_backup(db_path, user_id, backup_id):
    """بازیابی تنظیمات از بکاپ خود کاربر.

    فقط جدول‌های allowlist، فقط ستون‌های فعلی، user_id همیشه مالک
    فعلی اجبار می‌شود و idها تازه ساخته می‌شوند تا با کاربر دیگری
    تداخل نکنند. خلاصه‌ی {جدول: تعداد} برمی‌گردد."""
    uid = _uid(user_id)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT payload_json FROM user_settings_backups"
            " WHERE id = ? AND user_id = ?",
            (int(backup_id), uid)).fetchone()
        if row is None:
            raise ValueError("این بکاپ پیدا نشد")
        try:
            payload = json.loads(row["payload_json"])
        except (TypeError, ValueError):
            raise ValueError("فایل بکاپ خراب است")
        tables = payload.get("tables") or {}
        existing = _existing_tables(conn)
        summary = {}
        conn.execute("BEGIN IMMEDIATE")
        try:
            for table, rows in tables.items():
                if table not in BACKUP_TABLES or table not in existing:
                    continue
                cols = [c for c in _table_columns(conn, table)
                        if c != "id"]
                if "user_id" not in cols:
                    continue
                conn.execute(
                    f"DELETE FROM {table} WHERE user_id = ?", (uid,))
                inserted = 0
                for item in rows or []:
                    if not isinstance(item, dict):
                        continue
                    use = [c for c in cols if c in item]
                    if "user_id" not in use:
                        use.append("user_id")
                    values = [uid if c == "user_id" else item.get(c)
                              for c in use]
                    cur = conn.execute(
                        f"INSERT OR IGNORE INTO {table}"
                        f" ({', '.join(use)})"
                        f" VALUES ({', '.join('?' * len(use))})", values)
                    inserted += cur.rowcount
                summary[table] = inserted
            # بازیابی نباید last_backup_at را به گذشته برگرداند وگرنه
            # بکاپ خودکار بلافاصله بعد از بازیابی دوباره شلیک می‌شود.
            if "user_backup_settings" in existing:
                conn.execute(
                    "INSERT INTO user_backup_settings (user_id, enabled,"
                    " interval_hours, last_backup_at, updated_at)"
                    " VALUES (?, 1, 24, ?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET"
                    " last_backup_at = excluded.last_backup_at",
                    (uid, time.time(), _now_iso()))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return summary


def maybe_auto_backup(db_path, user_id, now=None):
    """اگر بکاپ خودکار روشن و دوره‌اش رسیده باشد، بکاپ می‌گیرد."""
    uid = _uid(user_id)
    ts = time.time() if now is None else float(now)
    settings = backup_get_settings(db_path, uid)
    if not settings["enabled"]:
        return None
    last = settings.get("last_backup_at")
    if last is not None and \
            ts - float(last) < settings["interval_hours"] * 3600:
        return None
    return create_settings_backup(db_path, uid, kind="auto", now=ts)


# ═══ ۶) پاسخ خودکار آفلاین / AFK ══════════════════════════════════

def offline_reset_hits(db_path, user_id):
    """شمارنده همه فرستنده‌ها پاک می‌شود (شروع دوره تازه پاسخ آفلاین)."""
    try:
        ensure_user_feature_tables(db_path)
        with _connect(db_path) as conn:
            conn.execute("DELETE FROM offline_reply_hits WHERE user_id = ?",
                         (_uid(user_id),))
    except Exception:
        pass


def offline_get_settings(db_path, user_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM offline_reply_settings WHERE user_id = ?",
            (_uid(user_id),)).fetchone()
    if not row:
        return {"enabled": False, "cooldown_hours": 6.0,
                "idle_minutes": 15}
    return {"enabled": bool(row["enabled"]),
            "cooldown_hours": float(row["cooldown_hours"]),
            "idle_minutes": int(row["idle_minutes"])}


def offline_set_settings(db_path, user_id, enabled=None,
                         cooldown_hours=None, idle_minutes=None):
    uid = _uid(user_id)
    cur = offline_get_settings(db_path, uid)
    _was_enabled = cur["enabled"]
    if enabled is not None:
        cur["enabled"] = bool(enabled)
    if cooldown_hours is not None:
        try:
            hours = float(str(cooldown_hours).translate(_FA_DIGITS))
        except (TypeError, ValueError):
            raise ValueError("فاصله پاسخ آفلاین را با عدد ساعت وارد کن، مثل 6")
        if hours < 0.25 or hours > 72:
            raise ValueError("فاصله پاسخ آفلاین باید بین ۱۵ دقیقه تا ۷۲ ساعت باشد")
        cur["cooldown_hours"] = hours
    if idle_minutes is not None:
        try:
            minutes = int(str(idle_minutes).translate(_FA_DIGITS))
        except (TypeError, ValueError):
            raise ValueError("زمان بی‌فعالیتی را با عدد دقیقه وارد کن، مثل 15")
        if minutes < 1 or minutes > 1440:
            raise ValueError("زمان بی‌فعالیتی باید بین ۱ تا ۱۴۴۰ دقیقه باشد")
        cur["idle_minutes"] = minutes
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO offline_reply_settings (user_id, enabled,"
            " cooldown_hours, idle_minutes, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
            " enabled = excluded.enabled,"
            " cooldown_hours = excluded.cooldown_hours,"
            " idle_minutes = excluded.idle_minutes,"
            " updated_at = excluded.updated_at",
            (uid, 1 if cur["enabled"] else 0, cur["cooldown_hours"],
             cur["idle_minutes"], _now_iso()))
    if enabled is not None and bool(enabled) != _was_enabled:
        # روشن/خاموش‌کردن یعنی دوره تازه: پیام بعدی هر نفر «پیام اول» است.
        offline_reset_hits(db_path, uid)
    return offline_get_settings(db_path, uid)


def offline_add_text(db_path, user_id, text):
    uid = _uid(user_id)
    body = str(text or "").strip()
    if not body or len(body) > 1000:
        raise ValueError("متن پاسخ آفلاین را وارد کن (حداکثر ۱۰۰۰ کاراکتر)")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM offline_reply_texts"
            " WHERE user_id = ?", (uid,)).fetchone()["c"]
        if n >= 50:
            raise ValueError("حداکثر ۵۰ متن پاسخ آفلاین داری")
        cur = conn.execute(
            "INSERT INTO offline_reply_texts (user_id, text, created_at)"
            " VALUES (?, ?, ?)", (uid, body, _now_iso()))
        row = conn.execute(
            "SELECT * FROM offline_reply_texts WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    offline_reset_hits(db_path, uid)
    return _row(row)


def offline_list_texts(db_path, user_id):
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM offline_reply_texts WHERE user_id = ?"
            " ORDER BY id", (_uid(user_id),)).fetchall()
    return [_row(r) for r in rows]


def offline_delete_text(db_path, user_id, text_id=None, index=None):
    uid = _uid(user_id)
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        if index is not None:
            rows = conn.execute(
                "SELECT id FROM offline_reply_texts WHERE user_id = ?"
                " ORDER BY id", (uid,)).fetchall()
            i = int(index) - 1
            if i < 0 or i >= len(rows):
                return False
            text_id = rows[i]["id"]
        if text_id is None:
            return False
        cur = conn.execute(
            "DELETE FROM offline_reply_texts WHERE id = ? AND user_id = ?",
            (int(text_id), uid))
        done = cur.rowcount > 0
    if done:
        offline_reset_hits(db_path, uid)
    return done


def offline_edit_text(db_path, user_id, text, text_id=None, index=None):
    """ویرایش متن پاسخ آفلاین با آیدی یا شماره لیست (۱-مبنا)."""
    uid = _uid(user_id)
    body = str(text or "").strip()
    if not body or len(body) > 1000:
        raise ValueError("متن پاسخ آفلاین را وارد کن (حداکثر ۱۰۰۰ کاراکتر)")
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        if text_id is None and index is not None:
            rows = conn.execute(
                "SELECT id FROM offline_reply_texts WHERE user_id = ?"
                " ORDER BY id", (uid,)).fetchall()
            i = int(index) - 1
            if i < 0 or i >= len(rows):
                raise ValueError("شماره متن پیدا نشد")
            text_id = rows[i]["id"]
        if text_id is None:
            raise ValueError("شناسه متن لازم است")
        cur = conn.execute(
            "UPDATE offline_reply_texts SET text = ?"
            " WHERE id = ? AND user_id = ?",
            (body, int(text_id), uid))
        if not cur.rowcount:
            raise ValueError("متن پیدا نشد")
        row = conn.execute(
            "SELECT * FROM offline_reply_texts WHERE id = ?",
            (int(text_id),)).fetchone()
    offline_reset_hits(db_path, uid)
    return _row(row)


def offline_clear_hit(db_path, user_id, sender_id):
    """وقتی خود کاربر به آن نفر پیام داد، cooldown او پاک می‌شود."""
    try:
        ensure_user_feature_tables(db_path)
        with _connect(db_path) as conn:
            conn.execute(
                "DELETE FROM offline_reply_hits"
                " WHERE user_id = ? AND sender_id = ?",
                (_uid(user_id), int(sender_id)))
    except Exception:
        pass


def offline_reply_decide(db_path, user_id, sender_id, text, *,
                         is_private=True, is_bot=False, afk_active=False,
                         afk_message=None, last_own_activity_ts=None,
                         now=None, record=True):
    """تصمیم پاسخ آفلاین/AFK برای یک پیام پیوی ورودی.

    قانون شمارشی برای هر فرستنده جدا: پیام اول پاسخ می‌گیرد، پاسخ
    دوم بعد از ۱۰ پیام دیگر همان نفر (پیام ۱۱)، و بعد از آن هر
    ۱۵ پیام دیگر (۲۶، ۴۱، ...). نه هر پیام و نه بر اساس ساعت.
    فقط پیام‌های واجد شرایط در دوره آفلاین/AFK شمرده می‌شوند.
    AFK فعال حتی اگر «پاسخ آفلاین» خاموش باشد همین قانون را دارد.
    """
    try:
        uid = _uid(user_id)
        sid = int(sender_id)
    except (TypeError, ValueError):
        return None
    if not is_private or is_bot or sid == uid or sid == 777000:
        return None
    if not str(text or "").strip() or is_command_text(text):
        return None
    settings = offline_get_settings(db_path, uid)
    ts = time.time() if now is None else float(now)
    idle_ok = False
    if last_own_activity_ts is not None:
        idle_ok = (ts - float(last_own_activity_ts)
                   >= settings["idle_minutes"] * 60)
    if afk_active:
        pass
    elif settings["enabled"] and idle_ok:
        pass
    else:
        return None
    ensure_user_feature_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT msg_count, next_reply_at FROM offline_reply_hits"
                " WHERE user_id = ? AND sender_id = ?",
                (uid, sid)).fetchone()
            count = int(row["msg_count"]) if row else 0
            next_at = int(row["next_reply_at"]) if row else 1
            count += 1
            if count < next_at:
                if record:
                    conn.execute(
                        "INSERT INTO offline_reply_hits (user_id, sender_id,"
                        " last_ts, msg_count, next_reply_at)"
                        " VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id,"
                        " sender_id) DO UPDATE SET"
                        " msg_count = excluded.msg_count,"
                        " next_reply_at = excluded.next_reply_at",
                        (uid, sid, ts, count, next_at))
                conn.execute("COMMIT")
                return None
            # نوبت پاسخ: اول→+۱۰، بعد همیشه +۱۵
            step = OFFLINE_SECOND_AFTER if next_at <= 1 \
                else OFFLINE_REPEAT_AFTER
            if record:
                conn.execute(
                    "INSERT INTO offline_reply_hits (user_id, sender_id,"
                    " last_ts, msg_count, next_reply_at)"
                    " VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id,"
                    " sender_id) DO UPDATE SET last_ts = excluded.last_ts,"
                    " msg_count = excluded.msg_count,"
                    " next_reply_at = excluded.next_reply_at",
                    (uid, sid, ts, count, count + step))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    if settings["enabled"]:
        texts = [t["text"] for t in offline_list_texts(db_path, uid)]
        if texts:
            return random.choice(texts)
    if afk_message:
        return f"⏰ من فعلاً غایبم ({afk_message})."
    return "⏰ در حال حاضر در دسترس نیستم؛ پیامت را دیدم و برمی‌گردم."


# ═══ دستورهای نقطه‌دار (فقط با نقطه؛ گیت در self.py) ═══════════

FEATURE_COMMAND_HELP_FA = (
    "🧰 دستورهای تازه:\n"
    "• .پاسخ کلمه‌ای افزودن سلام = سلام عزیز\n"
    "• .پاسخ کلمه‌ای لیست · حذف 1 · روشن · خاموش\n"
    "• .پیام زمان‌بندی افزودن @group 2026-12-12 21:30 تهران متن پیام\n"
    "• .پیام زمان‌بندی لیست · لغو 1\n"
    "• .کپی استوری (در پیوی کاربر) · .کپی استوری @user · .کپی وضعیت 123456789\n"
    "• .ذخیره استوری @user · .ذخیره عکس پروفایل @user · .ذخیره استوری لیست\n"
    "• .آمار گروه (در همان گروه) · .آمار گروه @group 30\n"
    "• .ادمین گروه (در همان گروه) · .ادمین های گروه · .ادمین گروه https://t.me/group\n"
    "• .بکاپ تنظیمات · لیست · بازیابی 1 تایید · روشن · خاموش\n"
    "• .پاسخ آفلاین روشن · افزودن متن · لیست · ویرایش 1 = متن تازه · حذف 1 · فاصله 6 · خاموش"
)

# پیشوندها با نیم‌فاصله/بدون نیم‌فاصله هر دو پذیرفته می‌شوند
_PREFIXES = [
    ("kw", ("پاسخ کلمه ای", "پاسخ خودکار کلمه ای", "پاسخ کلمه")),
    ("sched", ("پیام زمان بندی", "زمان بندی پیام", "پیام زمانبندی")),
    ("story", ("کپی استوری", "کپی وضعیت", "کپی وضیعت",
               "ذخیره استوری", "ذخیره عکس پروفایل", "ذخیره پروفایل")),
    ("gstats", ("آمار گروه", "آمار اعضای فعال", "اعضای فعال")),
    ("gadm", ("ادمین های گروه", "ادمینها", "ادمین گروه",
              "مدیرهای گروه", "مدیر گروه")),
    ("backup", ("بکاپ تنظیمات", "بک آپ تنظیمات")),
    ("offline", ("پاسخ آفلاین", "پاسخ افلاین", "پاسخ غایب")),
]


def _norm_cmd(text):
    t = str(text or "").strip()
    if t[:1] in (".", "．", "․"):
        t = t[1:].strip()
    return re.sub(r"\s+", " ", t.replace("‌", " ")).strip()


def _match_prefix(text):
    norm = _norm_cmd(text)
    for kind, prefixes in _PREFIXES:
        for prefix in prefixes:
            if norm == prefix or norm.startswith(prefix + " "):
                return kind, prefix, norm[len(prefix):].strip()
    return None, None, norm


def is_user_feature_command(text):
    return _match_prefix(text)[0] is not None


def _fa_num(value):
    return str(value).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def dispatch_user_feature_command(db_path, user_id, text, *,
                                  current_chat_ref=None,
                                  current_chat_title="",
                                  current_peer_ref=None):
    """دیسپچ دستور نقطه‌دار/بدون‌نقطه‌ی شش قابلیت.

    برمی‌گرداند: None (دستور ما نیست) یا (متن پاسخ فارسی, action|None).
    action برای کارهایی است که کلاینت سلف لازم دارند:
    {"kind": "group_stats", "chat_ref", "days"} یا
    {"kind": "story_save", "request"} — بقیه همین‌جا انجام شده‌اند.
    """
    kind, prefix, rest = _match_prefix(text)
    if kind is None:
        return None
    uid = _uid(user_id)
    try:
        if kind == "kw":
            return _cmd_kw(db_path, uid, rest), None
        if kind == "sched":
            return _cmd_sched(db_path, uid, rest), None
        if kind == "backup":
            return _cmd_backup(db_path, uid, rest), None
        if kind == "offline":
            return _cmd_offline(db_path, uid, rest), None
        if kind == "story":
            return _cmd_story(db_path, uid, prefix, rest, current_peer_ref)
        if kind == "gstats":
            return _cmd_gstats(db_path, uid, rest, current_chat_ref)
        if kind == "gadm":
            return _cmd_gadm(db_path, uid, rest, current_chat_ref)
    except ValueError as exc:
        return f"❌ {exc}", None
    return None


def _cmd_kw(db_path, uid, rest):
    if rest in ("روشن", "on", "فعال"):
        kw_set_enabled(db_path, uid, True)
        return "✅ پاسخ خودکار کلمه‌ای روشن شد."
    if rest in ("خاموش", "off", "غیرفعال"):
        kw_set_enabled(db_path, uid, False)
        return "✅ پاسخ خودکار کلمه‌ای خاموش شد."
    if rest.startswith("افزودن "):
        body = rest[len("افزودن "):].strip()
        sep = "=" if "=" in body else ("|" if "|" in body else None)
        if not sep:
            return ("ℹ️ مثال: .پاسخ کلمه‌ای افزودن سلام = سلام عزیز\n"
                    "هر پیامی کلمه‌ی «سلام» را داشته باشد، پاسخش می‌رود.")
        keyword, reply = (p.strip() for p in body.split(sep, 1))
        kw_add_rule(db_path, uid, keyword, reply)
        return f"✅ قانون اضافه شد: «{keyword}» ← «{reply}»"
    if rest.startswith("ویرایش "):
        body = rest[len("ویرایش "):].strip()
        m = re.match(r"^(\d+|[۰-۹]+)\s*=\s*(.+)$", body, re.S)
        if not m:
            return ("ℹ️ مثال: .پاسخ کلمه‌ای ویرایش 1 = متن تازه\n"
                    "شماره از .پاسخ کلمه‌ای لیست است.")
        item = kw_edit_rule(db_path, uid, m.group(2).strip(),
                            index=int(m.group(1).translate(_FA_DIGITS)))
        return f"✅ قانون ویرایش شد: «{item['keyword']}» ← «{item['reply']}»"
    if rest.startswith("حذف "):
        arg = rest[len("حذف "):].strip()
        arg_en = arg.translate(_FA_DIGITS)
        done = (kw_delete_rule(db_path, uid, index=int(arg_en))
                if arg_en.isdigit()
                else kw_delete_rule(db_path, uid, keyword=arg))
        return "✅ قانون حذف شد." if done else "❌ چنین قانونی پیدا نشد."
    rules = kw_list_rules(db_path, uid)
    enabled = kw_get_settings(db_path, uid)["enabled"]
    lines = [f"💬 **پاسخ خودکار کلمه‌ای** — "
             f"{'🟢 روشن' if enabled else '⚪ خاموش'}",
             "محدودیت نرخ: ۸ ثانیه فاصله و حداکثر ۲۰ پاسخ در ساعت "
             "برای هر نفر (ضد بن)."]
    if rules:
        for i, r in enumerate(rules, 1):
            state = "🟢" if r["is_active"] else "⚪"
            lines.append(f"{i}. {state} «{r['keyword']}» ← «{r['reply']}»")
    else:
        lines.append("قانونی نیست. افزودن:\n"
                     ".پاسخ کلمه‌ای افزودن سلام = سلام عزیز")
    lines.append("\n.پاسخ کلمه‌ای روشن · خاموش · ویرایش 1 = متن تازه · حذف 1")
    return "\n".join(lines)


def _cmd_sched(db_path, uid, rest):
    if rest.startswith("افزودن "):
        body = rest[len("افزودن "):].strip()
        # @chat 2026-12-12 21:30 تهران متن…  (تهران/کابل اختیاری، پیش‌فرض تهران)
        m = re.match(
            r"^(\S+)\s+([\d۰-۹٠-٩]{4}[-/][\d۰-۹٠-٩]{1,2}[-/][\d۰-۹٠-٩]{1,2})\s+"
            r"([\d۰-۹٠-٩]{1,2}:[\d۰-۹٠-٩]{2}(?::[\d۰-۹٠-٩]{2})?)\s+(.*)$",
            body, re.S)
        if not m:
            return ("ℹ️ مثال:\n.پیام زمان‌بندی افزودن @group "
                    "2026-12-12 21:30 تهران سلام، جلسه یادت نره\n"
                    "منطقه زمانی: تهران یا کابل (پیش‌فرض تهران).")
        chat_ref, date_s, time_s, tail = m.groups()
        tz_value, msg = "tehran", tail.strip()
        parts = tail.strip().split(None, 1)
        if parts and parts[0].replace("‌", "") in (
                "تهران", "ایران", "کابل", "افغانستان",
                "tehran", "kabul", "iran", "afghanistan"):
            tz_value = parts[0]
            msg = parts[1].strip() if len(parts) > 1 else ""
        item = schedule_add(db_path, uid, chat_ref, msg, date_s, time_s,
                            tz_value)
        return (f"✅ پیام زمان‌بندی شد (#{item['id']}) برای "
                f"{item['chat_ref']} در {item['run_at_local']} "
                f"به وقت {item['timezone_fa']}.\n"
                f"لغو: .پیام زمان‌بندی لغو {item['id']}")
    if rest.startswith(("لغو ", "حذف ")):
        arg = rest.split(None, 1)[1].strip().translate(_FA_DIGITS)
        if not arg.isdigit():
            return "ℹ️ شماره پیام را بنویس: .پیام زمان‌بندی لغو 1"
        done = schedule_cancel(db_path, uid, int(arg))
        return ("✅ پیام زمان‌بندی‌شده لغو شد." if done
                else "❌ پیام در انتظاری با این شماره پیدا نشد.")
    items = schedule_list(db_path, uid)
    st = {"pending": "⏳ در انتظار", "sending": "🔄 در حال ارسال",
          "sent": "✅ ارسال شد", "failed": "❌ ناموفق",
          "cancelled": "🚫 لغو شد"}
    lines = ["⏰ **پیام‌های زمان‌بندی‌شده**"]
    if items:
        for it in items:
            lines.append(
                f"• #{it['id']} {st.get(it['status'], it['status'])} — "
                f"{it['chat_ref']} · {it['run_at_local']} "
                f"({it['timezone_fa']})\n  {it['text'][:120]}")
    else:
        lines.append("پیامی نیست. افزودن:\n.پیام زمان‌بندی افزودن "
                     "@group 2026-12-12 21:30 تهران متن پیام")
    lines.append("\nلغو: .پیام زمان‌بندی لغو 1")
    return "\n".join(lines)


def _cmd_story(db_path, uid, prefix, rest, current_peer_ref=None):
    if rest in ("لیست", "وضعیت", "") and prefix == "ذخیره استوری":
        if rest == "":
            return ("ℹ️ مثال: .ذخیره استوری @user\n"
                    "استوری‌ها و عکس‌های پروفایل کاربر (فقط آن‌هایی که "
                    "اکانت خودت می‌بیند) ذخیره و به پیوی رباتت می‌آید.\n"
                    "فقط عکس پروفایل: .ذخیره عکس پروفایل @user")
        reqs = story_list_requests(db_path, uid, limit=5)
        items = story_list_items(db_path, uid, limit=10)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال ذخیره",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["📸 **ذخیره استوری و عکس پروفایل**"]
        for r in reqs:
            lines.append(f"• {st.get(r['status'], r['status'])} — "
                         f"{r['target_ref']}"
                         + (f"\n  {r['result']}" if r.get("result") else ""))
        if items:
            lines.append("\n**ذخیره‌شده‌ها:**")
            for it in items:
                kind_fa = "استوری" if it["kind"] == "story" else "عکس پروفایل"
                lines.append(f"• {kind_fa} {it['target_ref'] or ''} — "
                             f"{it['created_at'] or ''}")
            lines.append("دیدن فایل‌ها در مینی‌اپ ← ذخیره استوری؛ "
                         "نسخه‌شان هم به پیوی ربات آمده است.")
        if not reqs and not items:
            lines.append("هنوز چیزی ذخیره نشده. مثال: .ذخیره استوری @user")
        return "\n".join(lines), None
    is_copy_story = prefix.startswith("کپی ")
    want = ("story" if is_copy_story else
            "profile" if "عکس" in prefix or "پروفایل" in prefix else "both")
    target = rest.split()[0] if rest.split() else ""
    if is_copy_story and not target:
        # در پیوی کاربر، خودِ همان کاربر هدف است؛ در گروه/پیام‌های
        # ذخیره‌شده بدون یوزرنیم/آیدی چیزی حدس زده نمی‌شود.
        target = str(current_peer_ref or "").strip()
        if not target:
            return ("ℹ️ در پیوی کاربر بنویس: `.کپی استوری` یا "
                    "`.کپی وضعیت`\nیا یوزرنیم/آیدی عددی را کنارش "
                    "بگذار: `.کپی استوری @user` · "
                    "`.کپی وضعیت 123456789`", None)
    req = story_enqueue(db_path, uid, target, want)
    if is_copy_story:
        return (f"⏳ در حال کپی استوری/وضعیت {req['target_ref']}…\n"
                "استوری‌های فعلی‌ای که اکانت خودت می‌بیند دانلود و "
                "داخل پیوی ربات ارسال می‌شود؛ اگر استوری نداشته باشد "
                "یا خصوصی باشد، همان‌جا واضح گفته می‌شود.",
                {"kind": "story_save", "request": req})
    return (f"⏳ درخواست ذخیره برای {req['target_ref']} ثبت شد؛ "
            "سلف خودت استوری‌ها و عکس‌های پروفایلی را که اکانتت "
            "می‌بیند ذخیره می‌کند و به پیوی رباتت می‌فرستد.",
            {"kind": "story_save", "request": req})


def _cmd_gstats(db_path, uid, rest, current_chat_ref):
    parts = rest.split()
    chat_ref, days = None, 7
    for part in parts:
        en = part.translate(_FA_DIGITS)
        if en.isdigit() and len(en) <= 2:
            days = _gstats_days(en)
        elif chat_ref is None:
            chat_ref = part
    if not chat_ref:
        chat_ref = current_chat_ref
    if not chat_ref:
        return ("ℹ️ در همان گروه بنویس: .آمار گروه\n"
                "یا لینک/@یوزرنیم/آیدی گروه را بده: "
                ".آمار گروه https://t.me/group 7\n"
                "(عدد آخر = بازه‌ی روز، پیش‌فرض ۷)", None)
    ref = normalize_group_ref(chat_ref)
    if not ref:
        raise ValueError(
            "لینک گروه، @یوزرنیم یا آیدی عددی گروه را درست وارد کن، "
            "مثل https://t.me/group یا @group")
    return ("⏳ در حال شمردن پیام‌های گروه…",
            {"kind": "group_stats", "chat_ref": ref, "days": days})


def _cmd_gadm(db_path, uid, rest, current_chat_ref):
    arg = rest.split()[0] if rest.split() else ""
    if arg:
        # با لینک/@یوزرنیم در هرجا: نتیجه داخل پیوی ربات می‌آید
        req = gadm_enqueue(db_path, uid, arg)
        return (f"⏳ در حال گرفتن ادمین‌های {req['chat_ref']}…\n"
                "مالک اول و بعد ادمین‌ها (نام، یوزرنیم و آیدی عددی) "
                "داخل پیوی ربات ارسال می‌شود؛ فقط گروهی که اکانت "
                "خودت به آن دسترسی دارد.",
                {"kind": "group_admins", "deliver": "bot_pv",
                 "request": req})
    if current_chat_ref:
        # بدون آرگومان در همان گروه: همان‌جا در گروه نشان داده می‌شود
        return ("⏳ در حال گرفتن ادمین‌های گروه…",
                {"kind": "group_admins", "deliver": "chat",
                 "chat_ref": str(current_chat_ref)})
    return ("ℹ️ در همان گروه بنویس: `.ادمین گروه` یا "
            "`.ادمین های گروه`\nیا لینک/@یوزرنیم گروه را کنارش "
            "بگذار تا نتیجه داخل پیوی ربات بیاید:\n"
            "`.ادمین گروه https://t.me/group` · `.ادمین گروه @group`",
            None)


def _cmd_backup(db_path, uid, rest):
    if rest in ("روشن", "on", "فعال"):
        backup_set_settings(db_path, uid, enabled=True)
        return "✅ بکاپ خودکار تنظیمات روشن شد."
    if rest in ("خاموش", "off", "غیرفعال"):
        backup_set_settings(db_path, uid, enabled=False)
        return "✅ بکاپ خودکار تنظیمات خاموش شد."
    if rest.startswith("دوره "):
        arg = rest[len("دوره "):].strip().split()[0]
        s = backup_set_settings(db_path, uid, interval_hours=arg)
        return f"✅ دوره بکاپ خودکار شد هر {s['interval_hours']} ساعت."
    if rest.startswith("بازیابی "):
        parts = rest[len("بازیابی "):].strip().split()
        arg = parts[0].translate(_FA_DIGITS) if parts else ""
        if not arg.isdigit():
            return "ℹ️ مثال: .بکاپ تنظیمات بازیابی 1 تایید"
        if len(parts) < 2 or parts[1] not in ("تایید", "تأیید", "yes"):
            return (f"⚠️ بازیابی بکاپ #{arg} تنظیمات فعلی‌ات را با "
                    "تنظیمات آن بکاپ جایگزین می‌کند.\n"
                    f"برای تایید بنویس: .بکاپ تنظیمات بازیابی {arg} تایید")
        summary = restore_settings_backup(db_path, uid, int(arg))
        total = sum(summary.values())
        return (f"✅ تنظیمات از بکاپ #{arg} بازیابی شد "
                f"({total} ردیف در {len(summary)} بخش).")
    if rest in ("لیست", "وضعیت"):
        s = backup_get_settings(db_path, uid)
        items = list_settings_backups(db_path, uid)
        lines = ["💾 **بکاپ تنظیمات**",
                 f"بکاپ خودکار: {'🟢 روشن' if s['enabled'] else '⚪ خاموش'}"
                 f" — هر {s['interval_hours']} ساعت"]
        if items:
            for it in items:
                lines.append(f"• #{it['id']} {it['label']} "
                             f"({it['size_bytes']} بایت)")
            lines.append("\nبازیابی: .بکاپ تنظیمات بازیابی 1 تایید")
        else:
            lines.append("بکاپی نیست. همین حالا: .بکاپ تنظیمات")
        return "\n".join(lines)
    # بدون آرگومان: بکاپ دستی همین حالا
    item = create_settings_backup(db_path, uid, kind="manual")
    s = backup_get_settings(db_path, uid)
    return (f"✅ بکاپ تنظیمات گرفته شد (#{item['id']}، "
            f"{item['size_bytes']} بایت).\n"
            f"بکاپ خودکار: {'🟢 روشن' if s['enabled'] else '⚪ خاموش'}"
            f" — هر {s['interval_hours']} ساعت.\n"
            "لیست: .بکاپ تنظیمات لیست")


def _cmd_offline(db_path, uid, rest):
    if rest in ("روشن", "on", "فعال"):
        offline_set_settings(db_path, uid, enabled=True)
        s = offline_get_settings(db_path, uid)
        return ("✅ پاسخ خودکار آفلاین روشن شد.\n"
                "وقتی AFK باشی یا "
                f"{s['idle_minutes']} دقیقه فعالیتی نداشته باشی، به "
                "پیام‌های پیوی پاسخ می‌رود؛ برای هر نفر پیام اول، "
                "بعد از ۱۰ پیام دیگر و سپس هر ۱۵ پیام دیگر یک پاسخ.")
    if rest in ("خاموش", "off", "غیرفعال"):
        offline_set_settings(db_path, uid, enabled=False)
        return "✅ پاسخ خودکار آفلاین خاموش شد."
    if rest.startswith("افزودن "):
        body = rest[len("افزودن "):].strip()
        offline_add_text(db_path, uid, body)
        return f"✅ متن پاسخ آفلاین اضافه شد: «{body}»"
    if rest.startswith("ویرایش "):
        body = rest[len("ویرایش "):].strip()
        m = re.match(r"^(\d+|[۰-۹]+)\s*=\s*(.+)$", body, re.S)
        if not m:
            return ("ℹ️ مثال: .پاسخ آفلاین ویرایش 1 = متن تازه\n"
                    "شماره از .پاسخ آفلاین لیست است.")
        item = offline_edit_text(
            db_path, uid, m.group(2).strip(),
            index=int(m.group(1).translate(_FA_DIGITS)))
        return f"✅ متن پاسخ آفلاین ویرایش شد: «{item['text']}»"
    if rest.startswith("حذف "):
        arg = rest[len("حذف "):].strip().translate(_FA_DIGITS)
        if not arg.isdigit():
            return "ℹ️ شماره متن را بنویس: .پاسخ آفلاین حذف 1"
        done = offline_delete_text(db_path, uid, index=int(arg))
        return "✅ متن حذف شد." if done else "❌ چنین متنی پیدا نشد."
    if rest.startswith("فاصله "):
        arg = rest[len("فاصله "):].strip().split()[0]
        s = offline_set_settings(db_path, uid, cooldown_hours=arg)
        return ("✅ قانون پاسخ آفلاین شمارشی است: پیام اول هر نفر، "
                "بعد از ۱۰ پیام دیگر و سپس هر ۱۵ پیام دیگر؛ "
                "فاصله ساعتی دیگر اعمال نمی‌شود.")
    if rest.startswith("بی فعالیتی ") or rest.startswith("بیکاری "):
        arg = rest.split()[-1]
        s = offline_set_settings(db_path, uid, idle_minutes=arg)
        return f"✅ آفلاین یعنی {s['idle_minutes']} دقیقه بی‌فعالیتی."
    s = offline_get_settings(db_path, uid)
    texts = offline_list_texts(db_path, uid)
    lines = [f"🌙 **پاسخ خودکار آفلاین** — "
             f"{'🟢 روشن' if s['enabled'] else '⚪ خاموش'}",
             f"وقتی AFK باشی یا {s['idle_minutes']} دقیقه فعالیتی "
             "نداشته باشی، به پیوی‌ها پاسخ می‌رود؛ برای هر نفر پیام "
             "اول، بعد از ۱۰ پیام دیگر و سپس هر ۱۵ پیام دیگر یک پاسخ. "
             "به ربات‌ها و "
             "دستورها جواب نمی‌دهد."]
    if texts:
        for i, t in enumerate(texts, 1):
            lines.append(f"{i}. {t['text']}")
    else:
        lines.append("متنی نیست — پیام AFK یا متن پیش‌فرض می‌رود. "
                     "افزودن: .پاسخ آفلاین افزودن الان نیستم، برمی‌گردم")
    lines.append("\n.پاسخ آفلاین روشن · خاموش · ویرایش 1 = متن تازه · حذف 1")
    return "\n".join(lines)
