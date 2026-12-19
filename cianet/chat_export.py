# -*- coding: utf-8 -*-
"""خروجی HTML چت + آرشیو ماندگار پیام‌های پیوی (آیتم ۷، 2026-12-17).

خواسته‌ی مالک: وقتی چتی دوطرفه حذف می‌شود (حذف تاریخچه/دیالوگ)،
چت قبلی — متن، عکس، ویس و هرچه ذخیره شده — به‌صورت یک صفحه‌ی HTML
شبیه چت واقعی تلگرام با پروفایل کاربر، به‌صورت فایل HTML در پیوی
ربات بیاید.

محدودیت صادقانه (در خود صفحه‌ی خروجی هم نوشته می‌شود): فقط
پیام‌هایی قابل خروجی‌اند که *قبل از حذف* توسط سلف دیده و ذخیره
شده باشند. پیام/رسانه‌ای که هرگز ذخیره نشده (قبل از روشن‌شدن
ردیاب، وقتی سلف خاموش/آفلاین بوده، چت سکوت‌شده، چت ربات، رسانه‌ی
بزرگ‌تر از سقف) بعد از حذف دوطرفه از تلگرام قابل برگرداندن نیست.

این ماژول عمداً هیچ وابستگی به Telethon ندارد (فقط stdlib) تا
آرشیو و ساخت HTML جدا از کلاینت تست‌پذیر باشد. اتصال به رویدادهای
تلگرام در ``cianet/bots/self.py`` است:

- آرشیو: همان هندلر کش ردیاب (``_cache_message``) هر پیام پیوی
  ورودی/خروجی را — وقتی ردیاب روشن است — اینجا هم ذخیره می‌کند.
  رسانه همان bytes دانلودشده‌ی کش ردیاب است (دانلود دوباره نیست)
  و روی دیسک زیر ``tracker_media/archive/`` می‌نشیند تا با
  ری‌استارت/کرش (برخلاف کش RAM ردیاب) از بین نرود. پاک‌سازی
  استارتاپ (``cleanup_stale_tracker_files``) فقط فایل‌های سطح
  بالای tracker_media را پاک می‌کند، نه این زیرپوشه را.
- تریگر حذف چت: آپدیت خام ``UpdateDeleteHistory`` تلگرام (حذف
  تاریخچه از دستگاه دیگر یا حذف دوطرفه توسط طرف مقابل، اگر
  تلگرام این آپدیت را به این سشن برساند) + دستور دستی
  ``.خروجی چت`` در پیوی (یا با ریپلای روی پیام کاربر در گروه).
- تحویل: فایل HTML از مسیر موجود ``_deliver_to_bot_pv`` به پیوی
  ربات می‌رود و اگر ربات در دسترس نبود به Saved Messages.

امنیت: چت سرویس رسمی تلگرام (777000 — کدهای لاگین) هرگز آرشیو
نمی‌شود؛ شماره تلفن/سشن/توکن هیچ‌جا ذخیره یا خروجی نمی‌شود؛ همه‌ی
متن‌ها در HTML escape می‌شوند؛ فایل‌ها و پوشه‌ها خصوصی (0600/0700).
"""
from __future__ import annotations

import base64
import hashlib
import html as _html
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone

# ─── سقف‌ها (دیسک سرور کوچک است؛ همه قابل تنظیم از همین‌جا) ──────
# حداکثر پیام نگه‌داشته‌شده برای هر چت (قدیمی‌ترها هرس می‌شوند).
# خروجی پیوی = همه‌ی پیام‌ها (متن ارزان است؛ سقف رسانه‌ی مالک
# پایین‌تر دیسک را نگه می‌دارد)، پس سقف متن بالا است تا پیوی
# بلند وسط خروجی بریده نشود. خروجی گروه جدا سقف خودش را دارد.
MAX_MESSAGES_PER_CHAT = 20000
# خروجی گروه/کانال فقط تازه‌ترین ۵۰ پیام است (خواسته‌ی مالک)؛
# پیوی سقف تعداد ندارد و همه‌ی پیام‌هایش می‌آید.
GROUP_EXPORT_MESSAGE_LIMIT = 50
# حداکثر اندازه‌ی یک رسانه برای ذخیره روی دیسک (هم‌سقف کش ردیاب).
MAX_MEDIA_BYTES = 8 * 1024 * 1024
# سقف مجموع رسانه‌ی آرشیو هر مالک؛ رد شدن از آن یعنی رسانه‌ی
# قدیمی‌ترین پیام‌ها پاک می‌شود (خود پیام/متن می‌ماند).
MAX_OWNER_MEDIA_BYTES = 200 * 1024 * 1024
# سقف جاسازی base64 در HTML: هر رسانه و مجموع صفحه. رسانه‌ی بزرگ‌تر
# به‌صورت جای‌نگهدار با نوع/حجم می‌آید تا فایل HTML قابل ارسال بماند.
MAX_EMBED_MEDIA_BYTES = 8 * 1024 * 1024
MAX_EMBED_TOTAL_BYTES = 40 * 1024 * 1024
# عکس پروفایل فقط کوچک جاسازی می‌شود.
MAX_AVATAR_BYTES = 512 * 1024

TELEGRAM_SERVICE_ID = 777000


def is_group_chat_id(chat_id) -> bool:
    """chat_id علامت‌دار تلتون: منفی = گروه/کانال، مثبت = پیوی آدم."""
    try:
        return int(chat_id) < 0
    except (TypeError, ValueError):
        return False


def export_message_limit(chat_id, is_group=None):
    """سقف تعداد پیام خروجی: گروه ۵۰ تای تازه، پیوی None (همه)."""
    group = is_group_chat_id(chat_id) if is_group is None else bool(is_group)
    return GROUP_EXPORT_MESSAGE_LIMIT if group else None


def trim_export_messages(messages, chat_id, is_group=None):
    """پیام‌های خروجی (ترتیب زمانی) با سقف گروه؛ پیوی دست‌نخورده."""
    msgs = list(messages or [])
    limit = export_message_limit(chat_id, is_group=is_group)
    if limit is not None and len(msgs) > limit:
        return msgs[-limit:]
    return msgs


_EXPORT_COMMANDS = {
    "خروجی چت", "خروجی", "export chat", "chat export", "export",
}
_DELETE_ARCHIVE_COMMANDS = {
    "حذف آرشیو چت", "حذف ارشیو چت", "پاک کردن آرشیو چت",
}

_MEDIA_LABEL_FA = {
    "photo": "عکس", "video": "ویدیو", "gif": "گیف", "voice": "ویس",
    "audio": "فایل صوتی", "video_note": "ویدیوی دایره‌ای",
    "sticker": "استیکر", "document": "فایل", "contact": "مخاطب",
    "location": "موقعیت", "poll": "نظرسنجی", "webpage": "لینک",
}

_EXT_BY_TYPE = {
    "photo": "jpg", "video": "mp4", "gif": "mp4", "voice": "ogg",
    "audio": "mp3", "video_note": "mp4", "sticker": "webp",
    "document": "bin",
}
_EXT_BY_MIME = {
    "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp",
    "image/gif": "gif", "video/mp4": "mp4", "video/webm": "webm",
    "audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/mp4": "m4a",
    "application/pdf": "pdf", "application/zip": "zip",
    "application/x-tgsticker": "tgs",
}


def normalize_command(text) -> str:
    """نرمال‌سازی دستور: نیم‌فاصله/فاصله‌های اضافه یکی می‌شوند."""
    return " ".join(str(text or "").replace("‌", " ").split()).strip().lower()


def is_export_command(text) -> bool:
    return normalize_command(text) in _EXPORT_COMMANDS


def is_delete_archive_command(text) -> bool:
    return normalize_command(text) in _DELETE_ARCHIVE_COMMANDS


def marked_chat_id_from_peer(peer):
    """Peer تلگرام (duck-typed) ← chat_id علامت‌دار تلتون.

    PeerUser → user_id (مثبت، همان chat_id پیوی)، PeerChat →
    ‎-chat_id‎، PeerChannel → ‎-100<channel_id>‎. ناشناخته → None.
    """
    if peer is None:
        return None
    user_id = getattr(peer, "user_id", None)
    if user_id:
        return int(user_id)
    chat_id = getattr(peer, "chat_id", None)
    if chat_id:
        return -int(chat_id)
    channel_id = getattr(peer, "channel_id", None)
    if channel_id:
        return int("-100" + str(int(channel_id)))
    return None


def delete_history_chat_id(update):
    """اگر آپدیت خام «حذف تاریخچه» است، chat_id آن؛ وگرنه None.

    بر اساس نام کلاس چک می‌شود تا این ماژول به Telethon وابسته
    نباشد و آپدیت‌های دیگر (حذف پیام تکی و…) اشتباهی تریگر نشوند.
    """
    if update is None or type(update).__name__ != "UpdateDeleteHistory":
        return None
    return marked_chat_id_from_peer(getattr(update, "peer", None))


def _chmod_private(path, mode=0o600):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _safe_ext(media_type, media_mime, file_name=None):
    if file_name:
        ext = os.path.splitext(str(file_name))[1].lstrip(".").lower()
        if re.fullmatch(r"[a-z0-9]{1,8}", ext or ""):
            return ext
    if media_mime in _EXT_BY_MIME:
        return _EXT_BY_MIME[media_mime]
    return _EXT_BY_TYPE.get(media_type or "", "bin")


def format_size(num) -> str:
    try:
        num = float(num or 0)
    except (TypeError, ValueError):
        return ""
    if num <= 0:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024.0
    return ""


def _add_column(conn, table, column, decl):
    """ستون را اگر نیست اضافه می‌کند (مهاجرت سبک DB قدیمی)."""
    try:
        cols = {r[1] for r in conn.execute(
            f"PRAGMA table_info({table})").fetchall()}
        if cols and column not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    except Exception:
        pass


def _table_columns(conn, table):
    try:
        return {r[1] for r in conn.execute(
            f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


class ChatArchiveStore:
    """آرشیو ماندگار پیام‌های پیوی در DB مشترک ساس + رسانه روی دیسک.

    کلید همه‌چیز (owner_id, chat_id) است تا آرشیو چند کاربر/سلف
    روی یک سرور قاطی نشود و خروجی هرکس فقط چت خودش باشد.
    """

    def __init__(self, db_path, media_dir,
                 max_messages_per_chat=MAX_MESSAGES_PER_CHAT,
                 max_media_bytes=MAX_MEDIA_BYTES,
                 max_owner_media_bytes=MAX_OWNER_MEDIA_BYTES):
        self.db_path = str(db_path)
        self.media_dir = str(media_dir)
        self.max_messages_per_chat = int(max_messages_per_chat)
        self.max_media_bytes = int(max_media_bytes)
        self.max_owner_media_bytes = int(max_owner_media_bytes)
        self._tables_ready = False

    # ── زیرساخت ────────────────────────────────────────────────
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def ensure_tables(self):
        if self._tables_ready:
            return
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS chat_archive_chats ("
                "  owner_id INTEGER NOT NULL,"
                "  chat_id INTEGER NOT NULL,"
                "  peer_name TEXT,"
                "  peer_username TEXT,"
                "  first_seen_at REAL,"
                "  last_seen_at REAL,"
                "  deleted_at REAL,"
                "  PRIMARY KEY (owner_id, chat_id)"
                ")")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS chat_archive_messages ("
                "  owner_id INTEGER NOT NULL,"
                "  chat_id INTEGER NOT NULL,"
                "  msg_id INTEGER NOT NULL,"
                "  sender_id INTEGER,"
                "  sender_name TEXT,"
                "  sender_username TEXT,"
                "  out INTEGER NOT NULL DEFAULT 0,"
                "  date_ts REAL,"
                "  text TEXT,"
                "  media_type TEXT,"
                "  media_mime TEXT,"
                "  media_path TEXT,"
                "  media_size INTEGER,"
                "  media_note TEXT,"
                "  file_name TEXT,"
                "  reply_to_msg_id INTEGER,"
                "  deleted INTEGER NOT NULL DEFAULT 0,"
                "  PRIMARY KEY (owner_id, chat_id, msg_id)"
                ")")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS chat_export_links ("
                "  token_hash TEXT PRIMARY KEY,"
                "  owner_id INTEGER NOT NULL,"
                "  chat_id INTEGER NOT NULL,"
                "  file_path TEXT NOT NULL,"
                "  created_at REAL NOT NULL,"
                "  expires_at REAL NOT NULL"
                ")")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chat_archive_msg"
                " ON chat_archive_messages (owner_id, chat_id, date_ts)")
            # ستون‌های تازه (ᵛ¹ˑ⁶): بیو، رفرنس نسبی رسانه (تا با
            # جابه‌جایی سرور/پوشه، مسیر مطلق کهنه رسانه را گم نکند)،
            # مدت ویس/ویدیو و هش کد کوتاه لینک. روی DB قدیمی هم
            # با ALTER اضافه می‌شوند، بدون دست‌زدن به داده‌ی موجود.
            _add_column(conn, "chat_archive_chats", "peer_bio", "TEXT")
            _add_column(conn, "chat_archive_messages", "media_ref",
                        "TEXT")
            _add_column(conn, "chat_archive_messages",
                        "media_duration", "REAL")
            _add_column(conn, "chat_export_links", "short_hash",
                        "TEXT")
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS"
                " idx_chat_export_short ON chat_export_links"
                " (short_hash) WHERE short_hash IS NOT NULL")
        self._tables_ready = True

    def _chat_media_dir(self, owner_id, chat_id):
        path = os.path.join(self.media_dir, str(int(owner_id)),
                            str(int(chat_id)))
        os.makedirs(path, mode=0o700, exist_ok=True)
        _chmod_private(os.path.join(self.media_dir, str(int(owner_id))), 0o700)
        _chmod_private(path, 0o700)
        return path

    # ── نوشتن ──────────────────────────────────────────────────
    def add_message(self, owner_id, chat_id, msg_id, *, text="",
                    sender_id=None, sender_name="", sender_username="",
                    out=False, date_ts=None, media_type=None,
                    media_mime=None, media_bytes=None, media_size=None,
                    file_name=None, reply_to_msg_id=None,
                    peer_name="", peer_username="", peer_bio="",
                    media_duration=None, _prune=True):
        """یک پیام پیوی را آرشیو می‌کند. True یعنی ذخیره شد.

        چت سرویس تلگرام (777000، کد لاگین) و پیام کاملاً خالی
        هرگز ذخیره نمی‌شوند. رسانه‌ی بزرگ‌تر از سقف ذخیره نمی‌شود
        ولی خود پیام با یادداشت «رسانه ذخیره نشد» می‌ماند.
        """
        try:
            owner_id = int(owner_id)
            chat_id = int(chat_id)
            msg_id = int(msg_id)
        except (TypeError, ValueError):
            return False
        if not owner_id or not chat_id or not msg_id:
            return False
        if chat_id == TELEGRAM_SERVICE_ID or sender_id == TELEGRAM_SERVICE_ID:
            return False
        text = str(text or "")
        if not text.strip() and not media_type:
            return False
        if date_ts is None:
            date_ts = time.time()
        self.ensure_tables()

        media_path = None
        media_ref = None
        media_note = None
        stored_size = None
        if media_type:
            reported = media_size
            if reported is None and media_bytes:
                reported = len(media_bytes)
            stored_size = int(reported) if reported else None
            if media_bytes and len(media_bytes) <= self.max_media_bytes:
                digest = hashlib.sha256(media_bytes).hexdigest()[:12]
                ext = _safe_ext(media_type, media_mime, file_name)
                fname = f"{msg_id}_{digest}.{ext}"
                fpath = os.path.join(
                    self._chat_media_dir(owner_id, chat_id), fname)
                if not os.path.exists(fpath):
                    tmp = fpath + ".tmp"
                    with open(tmp, "wb") as fh:
                        fh.write(media_bytes)
                    _chmod_private(tmp)
                    os.replace(tmp, fpath)
                media_path = fpath
                # رفرنس نسبی زیر پوشه‌ی آرشیو: با جابه‌جایی سرور
                # هم رسانه از روی همین رفرنس پیدا می‌شود.
                media_ref = os.path.join(str(owner_id), str(chat_id),
                                         fname)
                stored_size = len(media_bytes)
            elif media_bytes or (stored_size
                                 and stored_size > self.max_media_bytes):
                media_note = "رسانه بزرگ‌تر از سقف ذخیره بود و ذخیره نشد"
            else:
                media_note = "رسانه دانلود/ذخیره نشد"

        now = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO chat_archive_chats (owner_id, chat_id,"
                " peer_name, peer_username, peer_bio,"
                " first_seen_at, last_seen_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(owner_id, chat_id) DO UPDATE SET"
                "  peer_name = COALESCE(NULLIF(excluded.peer_name, ''),"
                "                       chat_archive_chats.peer_name),"
                "  peer_username = COALESCE("
                "      NULLIF(excluded.peer_username, ''),"
                "      chat_archive_chats.peer_username),"
                "  peer_bio = COALESCE(NULLIF(excluded.peer_bio, ''),"
                "                      chat_archive_chats.peer_bio),"
                "  last_seen_at = excluded.last_seen_at",
                (owner_id, chat_id, peer_name or "", peer_username or "",
                 peer_bio or "", now, now))
            # پیام تکراری (ری‌پلی آپدیت/ادیت/ادغام تاریخچه‌ی زنده)
            # نسخه‌ی اول را نگه می‌دارد، ولی هر فیلد خالی‌اش را از
            # نسخه‌ی تازه کامل می‌کند: رسانه‌ای که قبلاً دانلود نشده
            # بود، ریپلای، اسم فایل، مشخصات فرستنده و متن خالی.
            # پرچم deleted دست نمی‌خورد.
            conn.execute(
                "INSERT INTO chat_archive_messages (owner_id, chat_id,"
                " msg_id, sender_id, sender_name, sender_username, out,"
                " date_ts, text, media_type, media_mime, media_path,"
                " media_ref, media_size, media_note, file_name,"
                " reply_to_msg_id, media_duration)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
                "         ?, ?, ?)"
                " ON CONFLICT(owner_id, chat_id, msg_id) DO UPDATE SET"
                "  sender_id = COALESCE("
                "      chat_archive_messages.sender_id,"
                "      excluded.sender_id),"
                "  sender_name = COALESCE(NULLIF("
                "      chat_archive_messages.sender_name, ''),"
                "      excluded.sender_name),"
                "  sender_username = COALESCE(NULLIF("
                "      chat_archive_messages.sender_username, ''),"
                "      excluded.sender_username),"
                "  text = COALESCE(NULLIF("
                "      chat_archive_messages.text, ''), excluded.text),"
                "  media_type = COALESCE("
                "      chat_archive_messages.media_type,"
                "      excluded.media_type),"
                "  media_mime = COALESCE("
                "      chat_archive_messages.media_mime,"
                "      excluded.media_mime),"
                "  media_path = COALESCE(chat_archive_messages.media_path,"
                "                        excluded.media_path),"
                "  media_ref = COALESCE(chat_archive_messages.media_ref,"
                "                       excluded.media_ref),"
                "  media_size = COALESCE("
                "      chat_archive_messages.media_size,"
                "      excluded.media_size),"
                "  file_name = COALESCE(chat_archive_messages.file_name,"
                "                       excluded.file_name),"
                "  reply_to_msg_id = COALESCE("
                "      chat_archive_messages.reply_to_msg_id,"
                "      excluded.reply_to_msg_id),"
                "  media_duration = COALESCE("
                "      chat_archive_messages.media_duration,"
                "      excluded.media_duration),"
                "  media_note = CASE WHEN"
                "      chat_archive_messages.media_path IS NULL"
                "      AND excluded.media_path IS NOT NULL"
                "      THEN NULL ELSE chat_archive_messages.media_note END",
                (owner_id, chat_id, msg_id, sender_id, sender_name or "",
                 sender_username or "", 1 if out else 0, float(date_ts),
                 text, media_type, media_mime, media_path, media_ref,
                 stored_size, media_note, file_name or None,
                 reply_to_msg_id,
                 float(media_duration) if media_duration else None))
        if _prune:
            self._prune(owner_id, chat_id)
        return True

    def add_messages_bulk(self, owner_id, chat_id, rows):
        """چند پیام را یک‌جا آرشیو می‌کند (ادغام تاریخچه‌ی زنده).

        rows: لیست dict با همان کلیدهای add_message (msg_id لازم
        است). هرس فقط یک‌بار در پایان اجرا می‌شود تا ادغام ۵۰۰
        پیام، ۵۰۰ بار هرس/کوئری سنگین روی سرور ضعیف نگیرد.
        تعداد پیام ذخیره‌شده برمی‌گردد؛ ردیف خراب بقیه را نمی‌شکند.
        """
        stored = 0
        for row in rows or []:
            row = dict(row or {})
            msg_id = row.pop("msg_id", None)
            if not msg_id:
                continue
            try:
                if self.add_message(owner_id, chat_id, msg_id,
                                    _prune=False, **row):
                    stored += 1
            except Exception:
                continue
        if stored:
            try:
                self._prune(int(owner_id), int(chat_id))
            except Exception:
                pass
        return stored

    def resolve_media_path(self, row):
        """مسیر واقعی فایل رسانه‌ی یک ردیف آرشیو، یا None.

        اول رفرنس نسبی زیر پوشه‌ی آرشیو (ضد جابه‌جایی سرور)، بعد
        مسیر مطلق ذخیره‌شده. رفرنس بیرون از پوشه‌ی آرشیو هرگز
        قبول نمی‌شود (گارد پیمایش مسیر).
        """
        if not row:
            return None
        ref = row.get("media_ref")
        if ref:
            root = os.path.realpath(self.media_dir)
            cand = os.path.realpath(os.path.join(root, str(ref)))
            if cand.startswith(root + os.sep) and os.path.isfile(cand):
                return cand
        path = row.get("media_path")
        if path and os.path.isfile(str(path)):
            return str(path)
        # مسیر مطلق کهنه (سرور/پوشه عوض شده): از روی سه جزء آخر
        # مسیر قدیمی (<owner>/<chat>/<file>) زیر ریشه‌ی فعلی بگرد.
        if path:
            parts = str(path).replace("\\", "/").rstrip("/").split("/")
            if len(parts) >= 3:
                cand = os.path.join(self.media_dir, *parts[-3:])
                if os.path.isfile(cand):
                    return cand
        return None

    def _prune(self, owner_id, chat_id):
        """هرس سقف پیام هر چت و سقف مجموع رسانه‌ی مالک."""
        stale_files = []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT msg_id, media_path FROM chat_archive_messages"
                " WHERE owner_id = ? AND chat_id = ?"
                " ORDER BY date_ts DESC, msg_id DESC LIMIT -1 OFFSET ?",
                (owner_id, chat_id, self.max_messages_per_chat)).fetchall()
            for row in rows:
                if row["media_path"]:
                    stale_files.append(row["media_path"])
                conn.execute(
                    "DELETE FROM chat_archive_messages"
                    " WHERE owner_id = ? AND chat_id = ? AND msg_id = ?",
                    (owner_id, chat_id, row["msg_id"]))
            total = conn.execute(
                "SELECT COALESCE(SUM(media_size), 0) AS s"
                " FROM chat_archive_messages"
                " WHERE owner_id = ? AND media_path IS NOT NULL",
                (owner_id,)).fetchone()["s"]
            if total > self.max_owner_media_bytes:
                old = conn.execute(
                    "SELECT chat_id, msg_id, media_path, media_size"
                    " FROM chat_archive_messages"
                    " WHERE owner_id = ? AND media_path IS NOT NULL"
                    " ORDER BY date_ts ASC, msg_id ASC",
                    (owner_id,)).fetchall()
                for row in old:
                    if total <= self.max_owner_media_bytes:
                        break
                    stale_files.append(row["media_path"])
                    total -= int(row["media_size"] or 0)
                    conn.execute(
                        "UPDATE chat_archive_messages"
                        " SET media_path = NULL,"
                        "     media_note = 'رسانه به‌خاطر سقف فضای آرشیو پاک شد'"
                        " WHERE owner_id = ? AND chat_id = ? AND msg_id = ?",
                        (owner_id, row["chat_id"], row["msg_id"]))
        for path in stale_files:
            try:
                os.remove(path)
            except OSError:
                pass

    def mark_deleted(self, owner_id, chat_id, msg_ids):
        """پیام‌های حذف‌شده را در آرشیو علامت می‌زند (در خروجی مشخص‌اند)."""
        ids = [int(i) for i in (msg_ids or []) if i]
        if not ids:
            return 0
        self.ensure_tables()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE chat_archive_messages SET deleted = 1"
                " WHERE owner_id = ? AND chat_id = ? AND msg_id IN (%s)"
                % ",".join("?" * len(ids)),
                (int(owner_id), int(chat_id), *ids))
            return cur.rowcount

    def mark_chat_deleted(self, owner_id, chat_id):
        self.ensure_tables()
        with self._connect() as conn:
            conn.execute(
                "UPDATE chat_archive_chats SET deleted_at = ?"
                " WHERE owner_id = ? AND chat_id = ?",
                (time.time(), int(owner_id), int(chat_id)))

    def delete_archive(self, owner_id, chat_id):
        """آرشیو یک چت را کامل پاک می‌کند (ردیف‌ها + فایل‌های رسانه
        + لینک‌های خروجی و فایل‌هایشان)."""
        self.ensure_tables()
        link_files = []
        with self._connect() as conn:
            try:
                link_files = [r["file_path"] for r in conn.execute(
                    "SELECT file_path FROM chat_export_links"
                    " WHERE owner_id = ? AND chat_id = ?",
                    (int(owner_id), int(chat_id))).fetchall()]
                conn.execute(
                    "DELETE FROM chat_export_links"
                    " WHERE owner_id = ? AND chat_id = ?",
                    (int(owner_id), int(chat_id)))
            except Exception:
                link_files = []
            rows = conn.execute(
                "SELECT media_path FROM chat_archive_messages"
                " WHERE owner_id = ? AND chat_id = ?"
                " AND media_path IS NOT NULL",
                (int(owner_id), int(chat_id))).fetchall()
            cur = conn.execute(
                "DELETE FROM chat_archive_messages"
                " WHERE owner_id = ? AND chat_id = ?",
                (int(owner_id), int(chat_id)))
            conn.execute(
                "DELETE FROM chat_archive_chats"
                " WHERE owner_id = ? AND chat_id = ?",
                (int(owner_id), int(chat_id)))
            removed = cur.rowcount
        for row in rows:
            try:
                os.remove(row["media_path"])
            except OSError:
                pass
        for path in link_files:
            try:
                os.remove(path)
            except OSError:
                pass
        return removed

    # ── خواندن ─────────────────────────────────────────────────
    def get_chat(self, owner_id, chat_id):
        self.ensure_tables()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM chat_archive_chats"
                " WHERE owner_id = ? AND chat_id = ?",
                (int(owner_id), int(chat_id))).fetchone()
        return dict(row) if row else None

    def list_messages(self, owner_id, chat_id, limit=None,
                      latest_limit=None):
        self.ensure_tables()
        # latest_limit یعنی تازه‌ترین N پیام (خروجی گروه) ولی با
        # همان ترتیب زمانی صعودی برگردانده می‌شوند؛ limit قدیمی
        # (اولین N پیام) برای سازگاری صدا‌زننده‌های قبلی مانده است.
        if latest_limit:
            sql = ("SELECT * FROM chat_archive_messages"
                   " WHERE owner_id = ? AND chat_id = ?"
                   " ORDER BY date_ts DESC, msg_id DESC LIMIT ?")
            params = [int(owner_id), int(chat_id), int(latest_limit)]
        else:
            sql = ("SELECT * FROM chat_archive_messages"
                   " WHERE owner_id = ? AND chat_id = ?"
                   " ORDER BY date_ts ASC, msg_id ASC")
            params = [int(owner_id), int(chat_id)]
            if limit:
                sql += " LIMIT ?"
                params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        if latest_limit:
            rows = list(reversed(rows))
        out = []
        for r in rows:
            row = dict(r)
            # مسیر رسانه را به فایل واقعی امروز وصل کن (رفرنس نسبی
            # / جابه‌جایی سرور) تا صفحه و سرو رسانه گم نکنند.
            if row.get("media_type"):
                row["media_path"] = self.resolve_media_path(row)
            out.append(row)
        return out

    def count_messages(self, owner_id, chat_id):
        self.ensure_tables()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM chat_archive_messages"
                " WHERE owner_id = ? AND chat_id = ?",
                (int(owner_id), int(chat_id))).fetchone()
        return int(row["c"]) if row else 0


# ─── ساخت صفحه‌ی HTML شبیه چت تلگرام ─────────────────────────────
# ظاهر: چت واقعی تلگرام (تم تیره) — هدر با عکس/اسم/@یوزرنیم/آیدی
# عددی طرف مقابل، حباب پیام خودی/طرف مقابل با دم حباب و گروه‌بندی
# پیام‌های پشت‌سرهم یک فرستنده، اسم+@یوزرنیم+آیدی عددی فرستنده
# بالای اولین پیام هر گروه، جداکننده‌ی تاریخ، ساعت و تیک داخل
# حباب، و کارت جای‌نگهدار تلگرامی برای رسانه‌ی جاسازی‌نشده.

# پالت رنگ آواتار/اسم فرستنده‌ی تلگرام (بر اساس آیدی عددی).
_TG_COLORS = ("#e17076", "#eda86c", "#a695e7", "#7bc862",
              "#6ec9cb", "#65aadd", "#ee7aae")
_MEDIA_ICONS = {
    "photo": "image", "video": "video", "gif": "gif", "voice": "mic",
    "audio": "music", "video_note": "video", "sticker": "smile",
    "document": "file", "contact": "user", "location": "location",
    "poll": "poll", "webpage": "link",
}

# آیکن‌های خطی SVG شبیه تلگرام (بدون ایموجی/فایل خارجی).
_ICON_PATHS = {
    "back": '<path d="M9 5l7 7-7 7"/>',
    "search": '<circle cx="11" cy="11" r="7"/>'
              '<path d="M21 21l-4.3-4.3"/>',
    "more": '<circle cx="12" cy="5" r="1.6" fill="currentColor"'
            ' stroke="none"/><circle cx="12" cy="12" r="1.6"'
            ' fill="currentColor" stroke="none"/>'
            '<circle cx="12" cy="19" r="1.6" fill="currentColor"'
            ' stroke="none"/>',
    "check": '<path d="M4 12.5l5 5L20 6.5"/>',
    "checks": '<path d="M2.5 13.5l4.5 4.5L17 7.5"/>'
              '<path d="M11 17.5l1.5 1.5L22 9"/>',
    "download": '<path d="M12 4v10m0 0l-4-4m4 4l4-4"/>'
                '<path d="M5 20h14"/>',
    "play": '<path d="M8 5v14l11-7z" fill="currentColor"'
            ' stroke="none"/>',
    "pause": '<rect x="6" y="5" width="4" height="14" rx="1"'
             ' fill="currentColor" stroke="none"/>'
             '<rect x="14" y="5" width="4" height="14" rx="1"'
             ' fill="currentColor" stroke="none"/>',
    "file": '<path d="M7 3h7l4 4v14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1'
            'V4a1 1 0 0 1 1-1z"/><path d="M14 3v4h4"/>',
    "pin": '<path d="M9 4h6l-1 7 3 3v2H7v-2l3-3z"/>'
           '<path d="M12 16v5"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/>'
           '<path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "attach": '<path d="M21 12.5l-8.5 8.5a5.5 5.5 0 0 1-7.8-7.8L13 5a3.7'
              ' 3.7 0 0 1 5.2 5.2l-8.2 8.2a1.85 1.85 0 0 1-2.6-2.6L15 8"/>',
    "smile": '<circle cx="12" cy="12" r="9"/>'
             '<path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/>'
             '<circle cx="9" cy="9.5" r="1" fill="currentColor"'
             ' stroke="none"/><circle cx="15" cy="9.5" r="1"'
             ' fill="currentColor" stroke="none"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "chevron-down": '<path d="M5 9l7 7 7-7"/>',
    "image": '<rect x="3" y="5" width="18" height="14" rx="2"/>'
             '<circle cx="8.5" cy="10" r="1.6"/>'
             '<path d="M21 16l-5-5-9 9"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/>'
             '<path d="M16 10l5-3v10l-5-3"/>',
    "gif": '<rect x="3" y="5" width="18" height="14" rx="2"/>'
           '<path d="M7 15v-6h4M7 12h3M14 15V9h3M14 12h3"/>',
    "music": '<path d="M9 18V6l10-2v11"/>'
             '<circle cx="6.5" cy="18" r="2.5"/>'
             '<circle cx="16.5" cy="15" r="2.5"/>',
    "user": '<circle cx="12" cy="8" r="4"/>'
            '<path d="M4 21c1.5-4 5-5.5 8-5.5s6.5 1.5 8 5.5"/>',
    "location": '<path d="M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11z"/>'
                '<circle cx="12" cy="10" r="2.6"/>',
    "poll": '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    "link": '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1.5 1.5"/>'
            '<path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7L12.5 18.5"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/>'
            '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/>'
            '<circle cx="12" cy="8" r="1" fill="currentColor"'
            ' stroke="none"/>',
}


def _icon(name, cls="ic"):
    inner = _ICON_PATHS.get(name, _ICON_PATHS["file"])
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none"'
            f' stroke="currentColor" stroke-width="2"'
            f' stroke-linecap="round" stroke-linejoin="round"'
            f' aria-hidden="true">{inner}</svg>')
_FA_MONTHS = ("ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن",
              "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر")
_URL_RE = re.compile(r"https?://[^\s<]+")
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z][A-Za-z0-9_]{3,31})")


def _esc(value) -> str:
    return _html.escape(str(value or ""), quote=True)


def _initials(name) -> str:
    parts = [p for p in re.split(r"\s+", str(name or "").strip()) if p]
    if not parts:
        return "؟"
    return "".join(p[0] for p in parts[:2]).upper()


def _color_for(key) -> str:
    try:
        return _TG_COLORS[abs(int(key)) % len(_TG_COLORS)]
    except (TypeError, ValueError):
        return _TG_COLORS[sum(str(key or "").encode()) % len(_TG_COLORS)]


def _plain_id(value):
    """آیدی عددی ساده، بدون ویرگول/جداکننده؛ نامعتبر → ''."""
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return ""


def _linkify(escaped_text) -> str:
    """لینک/منشن داخل متن escape‌شده، مثل تلگرام (بدون XSS)."""
    def _url(m):
        url = m.group(0).rstrip(").,،؛")
        tail = m.group(0)[len(url):]
        return (f'<a class="msg-link" href="{url}" target="_blank"'
                f' rel="noopener noreferrer">{url}</a>{tail}')
    out = _URL_RE.sub(_url, escaped_text)
    return _MENTION_RE.sub(
        r'<span class="mention" dir="ltr">@\1</span>', out)


def _sender_identity(msg, profile, is_out):
    """(اسم, یوزرنیم بدون @, آیدی عددی) فرستنده با جایگزین امن.

    پیام ورودیِ بدون مشخصات فرستنده در پیوی یعنی خود طرف مقابل؛
    پیام خروجی یعنی مالک سلف (اگر پروفایل مالک داده شده باشد).
    """
    name = str(msg.get("sender_name") or "").strip()
    username = str(msg.get("sender_username") or "").strip().lstrip("@")
    sid = _plain_id(msg.get("sender_id"))
    if is_out:
        name = name or str(profile.get("owner_name") or "").strip() or "من"
        username = username or str(
            profile.get("owner_username") or "").strip().lstrip("@")
        sid = sid or _plain_id(profile.get("owner_id"))
    else:
        name = name or str(profile.get("peer_name") or "").strip()
        username = username or str(
            profile.get("peer_username") or "").strip().lstrip("@")
        sid = sid or _plain_id(profile.get("peer_id")) \
            or _plain_id(profile.get("chat_id"))
        name = name or (("@" + username) if username else sid) or "کاربر"
    return name, username, sid


def _sender_html(name, username, sid, profile_key=None) -> str:
    parts = [f'<span class="sender-name">{_esc(name)}</span>']
    if username:
        parts.append(
            f'<span class="sender-username" dir="ltr">@{_esc(username)}</span>')
    if sid:
        parts.append(
            f'<span class="sender-id">آیدی عددی: {_esc(sid)}</span>')
    color = _color_for(sid or name)
    key = _esc(profile_key or sid or username or name)
    return (f'<button type="button" class="sender"'
            f' data-profile="{key}" style="color:{color}">'
            + '<span class="sender-sep"> · </span>'.join(parts)
            + "</button>")


def _media_placeholder(msg, label, note) -> str:
    """کارت جای‌نگهدار رسانه مثل تلگرام: آیکن، نوع، اسم فایل، حجم."""
    media_type = msg.get("media_type") or ""
    icon = _icon(_MEDIA_ICONS.get(media_type, "file"), "ic media-ic")
    size_txt = format_size(msg.get("media_size"))
    fname = str(msg.get("file_name") or "").strip()
    title = fname or label
    sub_bits = [b for b in (label if fname else "", size_txt, note) if b]
    sub = " · ".join(sub_bits)
    return (
        f'<div class="media-placeholder media-{_esc(media_type)}">'
        f'<span class="media-icon">{icon}</span>'
        f'<span class="media-meta">'
        f'<span class="media-title">{_esc(title)}</span>'
        + (f'<span class="media-sub">{_esc(sub)}</span>' if sub else "")
        + "</span></div>")


def _fmt_duration(seconds) -> str:
    try:
        total = int(round(float(seconds or 0)))
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    return f"{total // 60}:{total % 60:02d}"


def _media_html(msg, budget, media_base=None):
    """HTML رسانه‌ی یک پیام؛ کلیک‌پذیر و قابل بازکردن.

    اگر media_base داده شده باشد (لینک خروجی: ‎/e/<code>/media‎)
    رسانه‌ی ذخیره‌شده از همان endpoint سرو می‌شود (بدون سقف
    جاسازی، با Range برای ویدیو/ویس)؛ وگرنه مثل قبل داخل خود
    فایل base64 جاسازی می‌شود (فایل تکی). رسانه‌ی ذخیره‌نشده
    جای‌نگهدار تمیز می‌گیرد. budget = [بایت باقی‌مانده‌ی جاسازی].
    """
    media_type = msg.get("media_type")
    if not media_type:
        return ""
    label = _MEDIA_LABEL_FA.get(media_type, "رسانه")
    size_txt = format_size(msg.get("media_size"))
    mime = str(msg.get("media_mime") or "")
    path = msg.get("media_path")
    stored = bool(path and os.path.isfile(str(path)))
    msg_id = msg.get("msg_id")
    src = None
    if media_base and stored and msg_id:
        src = f"{media_base.rstrip('/')}/{int(msg_id)}"
    data = msg.get("media_bytes")
    if src is None and data is None and stored:
        try:
            if os.path.getsize(path) <= MAX_EMBED_MEDIA_BYTES:
                with open(path, "rb") as fh:
                    data = fh.read()
        except OSError:
            data = None
    # مخاطب/موقعیت/نظرسنجی/لینک رسانه‌ی قابل پخش ندارند؛ همیشه کارت.
    embeddable = media_type not in ("contact", "location", "poll",
                                    "webpage")
    if embeddable and src is None and data \
            and len(data) <= MAX_EMBED_MEDIA_BYTES \
            and len(data) <= budget[0]:
        budget[0] -= len(data)
        default_mime = {
            "photo": "image/jpeg", "sticker": "image/webp",
            "video": "video/mp4", "gif": "video/mp4",
            "video_note": "video/mp4", "voice": "audio/ogg",
            "audio": "audio/mpeg",
        }.get(media_type, "application/octet-stream")
        src = (f"data:{_esc(mime or default_mime)};base64,"
               + base64.b64encode(data).decode("ascii"))
    if embeddable and src:
        fname = _esc(msg.get("file_name")
                     or f"file.{_safe_ext(media_type, mime)}")
        dl_href = src + ("?dl=1" if not src.startswith("data:") else "")
        if media_type == "photo" or (
                media_type == "sticker" and mime.startswith("image/")):
            cls = "bubble-media sticker-media" if media_type == "sticker" \
                else "bubble-media"
            return (
                f'<button type="button" class="media-open"'
                f' data-lightbox="image" data-src="{src}"'
                f' data-name="{fname}" aria-label="باز کردن {_esc(label)}">'
                f'<img class="{cls}" alt="{_esc(label)}" loading="lazy"'
                f' src="{src}"></button>')
        if media_type in ("video", "gif", "video_note") or (
                media_type == "sticker" and mime.startswith("video/")):
            is_gif = media_type in ("gif", "sticker")
            attrs = " autoplay loop muted playsinline" if is_gif \
                else " controls playsinline preload=\"metadata\""
            cls = "bubble-media video-note" if media_type == "video_note" \
                else "bubble-media"
            dur = _fmt_duration(msg.get("media_duration"))
            badge = "" if is_gif else (
                f'<span class="video-badge">{_icon("play", "ic ic-sm")}'
                + (f'<span dir="ltr">{dur}</span>' if dur else "")
                + "</span>")
            return (
                f'<div class="video-wrap">'
                f'<video class="{cls}"{attrs} src="{src}"></video>'
                f'{badge}'
                f'<button type="button" class="media-expand"'
                f' data-lightbox="video" data-src="{src}"'
                f' data-name="{fname}"'
                f' aria-label="باز کردن {_esc(label)}">'
                f'{_icon("video", "ic ic-sm")}</button></div>')
        if media_type in ("voice", "audio"):
            dur = _fmt_duration(msg.get("media_duration"))
            bars = "".join(
                f'<span style="height:{h}px"></span>'
                for h in (8, 14, 20, 11, 17, 23, 13, 19, 9, 15, 21, 12,
                          18, 10, 16, 22, 14, 8, 13, 19, 11, 16))
            title = _esc(msg.get("file_name") or label)
            return (
                f'<div class="voice-row" data-player>'
                f'<button type="button" class="voice-play"'
                f' aria-label="پخش {_esc(label)}">'
                f'<span class="ic-play">{_icon("play", "ic")}</span>'
                f'<span class="ic-pause" hidden>'
                f'{_icon("pause", "ic")}</span></button>'
                f'<span class="voice-main">'
                f'<span class="voice-wave">{bars}'
                f'<span class="voice-progress"></span></span>'
                f'<span class="voice-meta">'
                f'<span class="voice-time" dir="ltr">'
                f'{dur or "0:00"}</span>'
                f'<span class="media-sub">{title}'
                + (f' · {_esc(size_txt)}' if size_txt else "")
                + f'</span></span></span>'
                f'<audio preload="none" src="{src}"></audio></div>')
        # فایل/سند/استیکر متحرک: دانلود با آیکن دانلود تلگرامی
        return (f'<a class="file-row" download="{fname}"'
                f' href="{dl_href}">'
                f'<span class="media-icon">'
                f'{_icon("download", "ic media-ic")}</span>'
                f'<span class="media-meta">'
                f'<span class="media-title">{fname}</span>'
                + (f'<span class="media-sub">{_esc(label)} · '
                   f'{_esc(size_txt)}</span>' if size_txt else
                   f'<span class="media-sub">{_esc(label)}</span>')
                + "</span></a>")
    note = msg.get("media_note") or "رسانه در آرشیو نیست"
    if embeddable and (data or stored):
        note = "رسانه به‌خاطر سقف حجم صفحه جاسازی نشد"
    elif not embeddable:
        note = msg.get("media_note") or "فقط مشخصاتش ذخیره شده است"
    return _media_placeholder(msg, label, note)


def build_chat_html(profile, messages, *, tz=None, reason="",
                    exported_at=None,
                    max_embed_total=MAX_EMBED_TOTAL_BYTES,
                    media_base=None) -> str:
    """صفحه‌ی خروجی شبیه چت واقعی تلگرام (تم تیره، راست‌به‌چپ).

    profile: peer_name/peer_username/chat_id و اختیاری peer_bio،
    avatar_bytes/avatar_mime/peer_id، owner_name/owner_username/
    owner_id/owner_bio/owner_avatar_bytes و pinned
    ({msg_id, text, name}). messages: ردیف‌های آرشیو به ترتیب
    زمانی. media_base اگر داده شود رسانه‌ی ذخیره‌شده از endpoint
    لینک خروجی سرو می‌شود (کلیک‌پذیر/قابل پخش/دانلود)، وگرنه
    داخل خود فایل جاسازی می‌شود.

    صفحه تعاملی است: جستجو در پیام‌ها، منوی ⋮، نوار پین، پروفایل
    با لمس آواتار/اسم، لایت‌باکس عکس/ویدیو، پلیر ویس، لمس ریپلای
    برای پرش به پیام اصلی با هایلایت، و دکمه‌ی شناور رفتن به پایین.
    """
    tz = tz or timezone.utc
    profile = profile or {}
    messages = list(messages or [])
    chat_id = profile.get("chat_id")
    chat_id_txt = _plain_id(chat_id)
    peer_username = str(profile.get("peer_username") or "").strip() \
        .lstrip("@")
    peer_name = str(profile.get("peer_name") or "").strip() \
        or (("@" + peer_username) if peer_username else "") \
        or chat_id_txt or "چت"
    peer_bio = str(profile.get("peer_bio") or "").strip()
    exported_at = exported_at or datetime.now(tz)
    budget = [int(max_embed_total)]

    def _avatar_src(raw, mime):
        if raw and len(raw) <= MAX_AVATAR_BYTES:
            mime = str(mime or "image/jpeg")
            if not mime.startswith("image/"):
                mime = "image/jpeg"
            return (f"data:{mime};base64,"
                    + base64.b64encode(raw).decode("ascii"))
        return ""

    avatar_src = _avatar_src(profile.get("avatar_bytes"),
                             profile.get("avatar_mime"))
    owner_avatar_src = _avatar_src(
        profile.get("owner_avatar_bytes"),
        profile.get("owner_avatar_mime"))

    peer_key = chat_id_txt or peer_username or peer_name
    if avatar_src:
        avatar_html = (f'<img class="avatar" alt="{_esc(peer_name)}"'
                       f' src="{avatar_src}">')
    else:
        avatar_html = (
            f'<div class="avatar avatar-fallback" aria-hidden="true"'
            f' style="background:{_color_for(chat_id_txt or peer_name)}">'
            f'{_esc(_initials(peer_name))}</div>')

    sub_parts = []
    if peer_username:
        sub_parts.append(
            f'<span dir="ltr">@{_esc(peer_username)}</span>')
    else:
        sub_parts.append("بدون یوزرنیم")
    if chat_id_txt:
        sub_parts.append(f"آیدی عددی: {_esc(chat_id_txt)}")
    sub_parts.append(f"{len(messages)} پیام ذخیره‌شده")
    header_sub = '<span class="header-sep"> · </span>'.join(sub_parts)

    # زمان/هویت هر پیام یک‌بار حساب شود تا گروه‌بندی درست باشد.
    prepared = []
    for msg in messages:
        dt = None
        ts = msg.get("date_ts")
        if ts:
            try:
                dt = datetime.fromtimestamp(float(ts), tz)
            except (TypeError, ValueError, OSError):
                dt = None
        is_out = bool(msg.get("out"))
        name, username, sid = _sender_identity(msg, profile, is_out)
        prepared.append({
            "msg": msg, "dt": dt, "out": is_out, "name": name,
            "username": username, "sid": sid,
            "key": (is_out, sid or username or name),
            "pkey": sid or username or name,
            "day": dt.date() if dt else None,
        })

    # پروفایل‌ها برای شیت پروفایل (لمس آواتار/اسم): طرف مقابل،
    # مالک و هر فرستنده‌ی گروه با مشخصاتی که ذخیره شده است.
    profiles = {}

    def _add_profile(key, name, username, sid, bio="", avatar=""):
        if not key:
            return
        entry = profiles.setdefault(str(key), {
            "name": name, "username": username, "id": sid,
            "bio": bio, "avatar": avatar,
            "color": _color_for(sid or name),
            "initials": _initials(name), "count": 0})
        for field, value in (("name", name), ("username", username),
                             ("id", sid), ("bio", bio),
                             ("avatar", avatar)):
            if value and not entry.get(field):
                entry[field] = value

    _add_profile(peer_key, peer_name, peer_username, chat_id_txt,
                 peer_bio, avatar_src)
    owner_name = str(profile.get("owner_name") or "").strip()
    owner_username = str(profile.get("owner_username") or "") \
        .strip().lstrip("@")
    owner_id_txt = _plain_id(profile.get("owner_id"))
    if owner_name or owner_username or owner_id_txt:
        _add_profile(owner_id_txt or owner_username or owner_name,
                     owner_name or "من", owner_username, owner_id_txt,
                     str(profile.get("owner_bio") or "").strip(),
                     owner_avatar_src)
    for item in prepared:
        avatar = ""
        if item["sid"] and item["sid"] == chat_id_txt:
            avatar = avatar_src
        elif item["out"]:
            avatar = owner_avatar_src
        bio = peer_bio if item["sid"] == chat_id_txt and chat_id_txt \
            else ""
        _add_profile(item["pkey"], item["name"], item["username"],
                     item["sid"], bio, avatar)
        profiles[str(item["pkey"])]["count"] += 1
    profiles_json = json.dumps(profiles, ensure_ascii=False) \
        .replace("<", "\\u003c").replace(">", "\\u003e") \
        .replace("&", "\\u0026")

    by_id = {m.get("msg_id"): m for m in messages}
    bubbles = []
    last_day = None
    for i, item in enumerate(prepared):
        msg, dt, is_out = item["msg"], item["dt"], item["out"]
        day_changed = dt is not None and item["day"] != last_day
        if day_changed:
            last_day = item["day"]
            bubbles.append(
                f'<div class="day-sep" data-date="{dt.strftime("%Y-%m-%d")}">'
                f'<span>{dt.day} {_FA_MONTHS[dt.month - 1]} {dt.year}'
                "</span></div>")
        prev = prepared[i - 1] if i else None
        nxt = prepared[i + 1] if i + 1 < len(prepared) else None
        first_in_group = day_changed or prev is None \
            or prev["key"] != item["key"] or prev["day"] != item["day"]
        last_in_group = nxt is None or nxt["key"] != item["key"] \
            or nxt["day"] != item["day"]
        time_str = dt.strftime("%H:%M") if dt else ""
        full_date = dt.strftime("%Y-%m-%d %H:%M") if dt else ""
        classes = "bubble " + ("out" if is_out else "in")
        if first_in_group:
            classes += " group-first"
        if last_in_group:
            classes += " group-last has-tail"
        if msg.get("deleted"):
            classes += " deleted"
        if msg.get("media_type") == "sticker" \
                and not str(msg.get("text") or "").strip():
            classes += " bubble-sticker-only"
        badge = ('<span class="del-badge">حذف شده</span>'
                 if msg.get("deleted") else "")
        # اسم+@یوزرنیم+آیدی عددی فرستنده بالای اولین پیام هر گروه،
        # هم برای پیام خودی هم طرف مقابل (خواسته‌ی مالک)؛ لمسش
        # پروفایل همان فرستنده را باز می‌کند.
        sender_html = ""
        if first_in_group:
            sender_html = _sender_html(
                item["name"], item["username"], item["sid"],
                profile_key=item["pkey"])
        reply_html = ""
        reply_id = msg.get("reply_to_msg_id")
        if reply_id and reply_id in by_id:
            replied = by_id[reply_id]
            r_out = bool(replied.get("out"))
            r_name, _r_user, _r_id = _sender_identity(
                replied, profile, r_out)
            snippet = (replied.get("text") or "").strip()
            if not snippet and replied.get("media_type"):
                snippet = "[" + _MEDIA_LABEL_FA.get(
                    replied["media_type"], "رسانه") + "]"
            # لمس ریپلای = پرش به پیام اصلی + هایلایت، مثل تلگرام.
            reply_html = (
                f'<button type="button" class="reply-quote"'
                f' data-jump="{int(reply_id)}">'
                f'<span class="reply-name">{_esc(r_name)}</span>'
                f'<span class="reply-text" dir="auto">'
                f'{_esc(snippet[:160])}</span></button>')
        elif reply_id:
            reply_html = (
                '<div class="reply-quote reply-missing">'
                '<span class="reply-name">پیام اصلی</span>'
                '<span class="reply-text">در این خروجی ذخیره نشده '
                'است</span></div>')
        text = _linkify(_esc(msg.get("text") or ""))
        text_html = (f'<div class="bubble-text" dir="auto">{text}</div>'
                     if text else "")
        media_html = _media_html(msg, budget, media_base=media_base)
        ticks = ('<span class="ticks" aria-label="خوانده شده">'
                 + _icon("checks", "ic ic-ticks") + "</span>"
                 if is_out else "")
        meta_html = (
            f'<div class="bubble-meta" title="{_esc(full_date)}">'
            f'<span class="bubble-time" dir="ltr">{_esc(time_str)}</span>'
            f'{ticks}</div>') if (time_str or ticks) else ""
        # آواتار کوچک فرستنده کنار آخرین پیام گروه ورودی، مثل گروه
        # تلگرام؛ لمسش پروفایل را باز می‌کند.
        avatar_cell = ""
        if not is_out:
            if last_in_group:
                if avatar_src and (not item["sid"]
                                   or item["sid"] == chat_id_txt):
                    inner = (f'<img class="msg-avatar" alt=""'
                             f' src="{avatar_src}">')
                else:
                    inner = (
                        f'<div class="msg-avatar avatar-fallback"'
                        f' aria-hidden="true" style="background:'
                        f'{_color_for(item["sid"] or item["name"])}">'
                        f'{_esc(_initials(item["name"]))}</div>')
                avatar_cell = (
                    f'<button type="button" class="msg-avatar-btn"'
                    f' data-profile="{_esc(item["pkey"])}"'
                    f' aria-label="پروفایل {_esc(item["name"])}">'
                    f'{inner}</button>')
            else:
                avatar_cell = '<div class="msg-avatar-spacer"></div>'
        row_classes = "row " + ("row-out" if is_out else "row-in")
        if first_in_group:
            row_classes += " row-group-first"
        msg_id = msg.get("msg_id")
        row_id = f' id="msg-{int(msg_id)}"' if msg_id else ""
        bubbles.append(
            f'<div class="{row_classes}"{row_id} '
            f'data-msg-id="{_esc(msg_id or "")}">{avatar_cell}'
            f'<div class="{classes}">{badge}{sender_html}{reply_html}'
            f'{media_html}{text_html}{meta_html}'
            "</div></div>")

    if not bubbles:
        bubbles.append(
            '<div class="empty">هیچ پیامی از این چت قبل از حذف ذخیره '
            "نشده بود.</div>")

    reason_html = ""
    if reason:
        reason_html = f'<div class="reason">{_esc(reason)}</div>'

    pinned = profile.get("pinned") or {}
    pin_html = ""
    if pinned.get("text") or pinned.get("msg_id"):
        jump = (f' data-jump="{int(pinned["msg_id"])}"'
                if pinned.get("msg_id") else "")
        pin_html = (
            f'<button type="button" class="pin-bar"{jump}>'
            f'<span class="pin-icon">{_icon("pin", "ic ic-sm")}</span>'
            f'<span class="pin-meta"><span class="pin-title">'
            f'پیام پین‌شده</span>'
            f'<span class="pin-text" dir="auto">'
            f'{_esc(str(pinned.get("text") or "")[:140])}</span>'
            f'</span></button>')

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>چت با {_esc(peer_name)} — CiaNet Self</title>
<style>
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{ margin:0; color:#e8eef2;
    font-family:'Segoe UI',Tahoma,system-ui,sans-serif;
    background:#0e1621;
    background-image:
      radial-gradient(circle at 15% 20%, rgba(82,136,193,.10) 0 90px, transparent 91px),
      radial-gradient(circle at 85% 70%, rgba(82,136,193,.08) 0 120px, transparent 121px),
      radial-gradient(circle at 60% 10%, rgba(255,255,255,.04) 0 60px, transparent 61px),
      radial-gradient(circle at 30% 85%, rgba(82,136,193,.06) 0 70px, transparent 71px);
    background-attachment:fixed; }}
  button {{ font-family:inherit; }}
  .ic {{ width:22px; height:22px; flex:0 0 auto; }}
  .ic-sm {{ width:16px; height:16px; }}
  .topbar {{ position:sticky; top:0; z-index:20; }}
  .header {{ background:#17212b; padding:7px 10px; display:flex;
    align-items:center; gap:9px;
    border-bottom:1px solid #0a0f16;
    box-shadow:0 1px 4px rgba(0,0,0,.35); }}
  .icon-btn {{ background:none; border:0; color:#8a98a5; cursor:pointer;
    width:38px; height:38px; border-radius:50%; display:flex;
    align-items:center; justify-content:center; padding:0; }}
  .icon-btn:hover, .icon-btn:active {{ background:rgba(255,255,255,.07);
    color:#d7e6f2; }}
  .header-profile {{ display:flex; align-items:center; gap:11px;
    flex:1 1 auto; min-width:0; background:none; border:0; color:inherit;
    cursor:pointer; text-align:right; padding:2px 4px; border-radius:12px; }}
  .avatar {{ width:42px; height:42px; border-radius:50%;
    object-fit:cover; flex:0 0 auto; }}
  .avatar-fallback {{ display:flex; align-items:center;
    justify-content:center; font-weight:700; color:#fff; }}
  .avatar.avatar-fallback {{ font-size:16px; }}
  .header-info {{ min-width:0; flex:1 1 auto; }}
  .header-name {{ display:block; font-size:16px; font-weight:600;
    line-height:1.3; white-space:nowrap; overflow:hidden;
    text-overflow:ellipsis; }}
  .header-sub {{ display:block; font-size:12.5px; color:#8a98a5;
    line-height:1.5;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  .header-actions {{ display:flex; align-items:center; flex:0 0 auto;
    position:relative; }}
  .menu {{ position:absolute; top:44px; inset-inline-end:0; min-width:210px;
    background:#1c2b3a; border-radius:12px; padding:6px; z-index:30;
    box-shadow:0 8px 28px rgba(0,0,0,.55); }}
  .menu[hidden] {{ display:none; }}
  .menu button {{ display:flex; align-items:center; gap:11px; width:100%;
    background:none; border:0; color:#e8eef2; font-size:14px;
    padding:10px 12px; border-radius:8px; cursor:pointer;
    text-align:right; }}
  .menu button:hover {{ background:rgba(255,255,255,.07); }}
  .menu .ic {{ width:19px; height:19px; color:#8a98a5; }}
  .search-bar {{ background:#17212b; padding:8px 12px; display:flex;
    align-items:center; gap:9px; border-bottom:1px solid #0a0f16; }}
  .search-bar[hidden] {{ display:none; }}
  .search-bar .ic {{ color:#8a98a5; width:19px; height:19px; }}
  .search-bar input {{ flex:1 1 auto; background:#0e1621; color:#e8eef2;
    border:0; outline:0; border-radius:20px; padding:9px 15px;
    font-size:14px; font-family:inherit; }}
  .search-count {{ color:#8a98a5; font-size:12.5px; white-space:nowrap; }}
  .pin-bar {{ width:100%; background:#17212b; border:0;
    border-bottom:1px solid #0a0f16; color:inherit; cursor:pointer;
    display:flex; align-items:center; gap:10px; padding:7px 14px;
    text-align:right; }}
  .pin-icon {{ color:#5288c1; display:flex; }}
  .pin-meta {{ display:flex; flex-direction:column; min-width:0;
    border-inline-start:3px solid #5288c1; padding-inline-start:9px; }}
  .pin-title {{ font-size:12.5px; font-weight:600; color:#7fb3e0; }}
  .pin-text {{ font-size:12.5px; color:#a9bccb; white-space:nowrap;
    overflow:hidden; text-overflow:ellipsis; }}
  .notice {{ max-width:720px; margin:12px auto 0; width:calc(100% - 24px);
    padding:9px 14px; background:rgba(24,37,51,.92);
    border-radius:14px; font-size:12.5px; line-height:1.9;
    color:#a9bccb; text-align:center;
    box-shadow:0 1px 2px rgba(0,0,0,.35); }}
  .reason {{ font-weight:600; color:#e8eef2; }}
  .chat-area {{ padding:12px 12px 18px; display:flex;
    flex-direction:column; gap:2px; max-width:720px; margin:0 auto; }}
  .day-sep {{ text-align:center; margin:14px 0 9px; position:sticky;
    top:66px; z-index:2; pointer-events:none; }}
  .day-sep span {{ background:rgba(28,43,58,.92); color:#d7e6f2;
    font-size:12px; font-weight:600; padding:4px 13px;
    border-radius:14px; box-shadow:0 1px 2px rgba(0,0,0,.3); }}
  .row {{ display:flex; width:100%; align-items:flex-end; gap:6px;
    border-radius:16px; }}
  .row-group-first {{ margin-top:9px; }}
  .row-in {{ justify-content:flex-start; }}
  .row-out {{ justify-content:flex-end; }}
  .row.flash {{ animation:flash 1.8s ease; }}
  @keyframes flash {{ 0%,55% {{ background:rgba(82,136,193,.38); }}
    100% {{ background:transparent; }} }}
  .row[hidden], .day-sep[hidden] {{ display:none; }}
  .msg-avatar, .msg-avatar-spacer {{ width:30px; height:30px;
    flex:0 0 auto; }}
  .msg-avatar {{ border-radius:50%; object-fit:cover; font-size:12px; }}
  .msg-avatar-btn {{ background:none; border:0; padding:0; cursor:pointer;
    border-radius:50%; flex:0 0 auto; }}
  .bubble {{ max-width:min(78%,520px); padding:6px 10px 4px;
    border-radius:15px; position:relative; word-wrap:break-word;
    overflow-wrap:anywhere; box-shadow:0 1px 2px rgba(0,0,0,.35); }}
  .bubble.in {{ background:#182533; }}
  .bubble.out {{ background:#2b5278; }}
  .bubble.in.group-first {{ border-top-right-radius:6px; }}
  .bubble.in.has-tail {{ border-bottom-right-radius:4px; }}
  .bubble.out.group-first {{ border-top-left-radius:6px; }}
  .bubble.out.has-tail {{ border-bottom-left-radius:4px; }}
  .bubble.has-tail::after {{ content:""; position:absolute; bottom:0;
    width:9px; height:12px; }}
  .bubble.in.has-tail::after {{ right:-6px;
    background:radial-gradient(circle at 100% 0, transparent 9px, #182533 9.5px); }}
  .bubble.out.has-tail::after {{ left:-6px;
    background:radial-gradient(circle at 0 0, transparent 9px, #2b5278 9.5px); }}
  .bubble.bubble-sticker-only {{ background:transparent;
    box-shadow:none; padding:2px; }}
  .bubble.bubble-sticker-only.has-tail::after {{ background:none; }}
  .bubble.deleted {{ outline:2px solid #e05656; background:#3a1f24; }}
  .bubble.deleted.has-tail::after {{ background:none; }}
  .del-badge {{ display:inline-block; background:#e05656; color:#fff;
    font-size:11px; padding:1px 8px; border-radius:8px; margin-bottom:5px; }}
  .sender {{ font-size:13px; font-weight:600; margin-bottom:2px;
    line-height:1.5; background:none; border:0; padding:0;
    cursor:pointer; text-align:right; display:block; }}
  .sender-username, .sender-id {{ font-weight:500; opacity:.85;
    font-size:12px; }}
  .sender-sep {{ opacity:.55; }}
  .reply-quote {{ display:block; width:100%; text-align:right;
    border:0; border-right:3px solid #5288c1; cursor:pointer;
    background:rgba(255,255,255,.06); border-radius:6px;
    padding:4px 8px; margin-bottom:5px; color:inherit; }}
  .reply-quote:hover {{ background:rgba(255,255,255,.11); }}
  .reply-missing {{ cursor:default; }}
  .reply-name {{ display:block; font-size:12px; font-weight:600;
    color:#7fb3e0; }}
  .reply-text {{ display:block; font-size:12.5px; color:#c4d3df;
    white-space:pre-wrap; overflow:hidden; text-overflow:ellipsis; }}
  .bubble-text {{ font-size:14.5px; line-height:1.55;
    white-space:pre-wrap; }}
  .msg-link {{ color:#7fc1ff; text-decoration:none; }}
  .mention {{ color:#7fc1ff; }}
  .bubble-meta {{ display:flex; align-items:center; gap:3px;
    justify-content:flex-start; direction:ltr; margin-top:2px;
    font-size:11px; color:#8a98a5; user-select:none; }}
  .bubble.out .bubble-meta {{ color:#a9c6e2; }}
  .bubble-sticker-only .bubble-meta {{ background:rgba(24,37,51,.85);
    border-radius:9px; padding:1px 7px; width:max-content; }}
  .ticks {{ color:#6fc3ff; display:inline-flex; }}
  .ic-ticks {{ width:17px; height:17px; }}
  .media-open {{ background:none; border:0; padding:0; cursor:zoom-in;
    display:block; max-width:100%; }}
  .bubble-media {{ max-width:100%; max-height:420px; border-radius:11px;
    margin-bottom:4px; display:block; }}
  .sticker-media {{ max-width:170px; max-height:170px;
    border-radius:0; }}
  .video-note {{ width:200px; height:200px; object-fit:cover;
    border-radius:50%; }}
  .video-wrap {{ position:relative; max-width:100%; }}
  .video-wrap video {{ width:100%; }}
  .video-badge {{ position:absolute; bottom:12px; inset-inline-start:8px;
    background:rgba(0,0,0,.55); color:#fff; border-radius:11px;
    padding:2px 8px; font-size:11.5px; display:flex; align-items:center;
    gap:4px; pointer-events:none; }}
  .media-expand {{ position:absolute; top:6px; inset-inline-end:6px;
    width:32px; height:32px; border-radius:50%; border:0; cursor:pointer;
    background:rgba(0,0,0,.5); color:#fff; display:flex;
    align-items:center; justify-content:center; }}
  .media-placeholder, .file-row {{ display:flex; align-items:center;
    gap:10px; padding:5px 2px; min-width:min(240px,62vw); }}
  .media-icon {{ width:42px; height:42px; border-radius:50%;
    background:#2b5278; display:flex; align-items:center;
    justify-content:center; color:#d7e6f2; flex:0 0 auto; }}
  .bubble.out .media-icon {{ background:#3d6b99; }}
  .media-ic {{ width:20px; height:20px; }}
  .media-meta {{ display:flex; flex-direction:column; min-width:0; }}
  .media-title {{ font-size:13.5px; font-weight:600; color:#e8eef2;
    overflow-wrap:anywhere; line-height:1.45; }}
  .media-sub {{ font-size:12px; color:#8a98a5; line-height:1.5; }}
  .bubble.out .media-sub {{ color:#a9c6e2; }}
  .voice-row {{ display:flex; align-items:center; gap:9px;
    min-width:min(260px,66vw); padding:3px 0; }}
  .voice-play {{ width:44px; height:44px; border-radius:50%; border:0;
    background:#5288c1; color:#fff; cursor:pointer; display:flex;
    align-items:center; justify-content:center; flex:0 0 auto; }}
  .bubble.out .voice-play {{ background:#3d6b99; }}
  .voice-main {{ display:flex; flex-direction:column; gap:3px;
    flex:1 1 auto; min-width:0; }}
  .voice-wave {{ position:relative; display:flex; align-items:center;
    gap:2px; direction:ltr; height:26px; cursor:pointer; }}
  .voice-wave > span:not(.voice-progress) {{ width:3px;
    border-radius:2px; background:#7fb3e0; display:block;
    position:relative; z-index:1; }}
  .voice-progress {{ position:absolute; top:0; bottom:0; left:0;
    width:0; background:rgba(127,179,224,.28); border-radius:6px;
    z-index:0; }}
  .voice-meta {{ display:flex; align-items:center; gap:8px; }}
  .voice-time {{ font-size:12px; color:#a9bccb; }}
  .voice-row audio {{ display:none; }}
  .file-row {{ color:#9ecbff; text-decoration:none; }}
  .empty {{ text-align:center; color:#8a98a5; padding:36px 12px;
    font-size:14px; line-height:2; }}
  .scroll-down {{ position:fixed; bottom:78px; inset-inline-end:14px;
    width:44px; height:44px; border-radius:50%; border:0; cursor:pointer;
    background:#1c2b3a; color:#d7e6f2; display:flex; align-items:center;
    justify-content:center; box-shadow:0 4px 16px rgba(0,0,0,.5);
    z-index:25; opacity:0; pointer-events:none; transform:translateY(8px);
    transition:opacity .18s, transform .18s; }}
  .scroll-down.show {{ opacity:1; pointer-events:auto;
    transform:none; }}
  .composer {{ position:sticky; bottom:0; background:#17212b;
    border-top:1px solid #0a0f16; padding:9px 12px; z-index:15; }}
  .composer-inner {{ max-width:696px; margin:0 auto; display:flex;
    align-items:center; gap:6px; color:#8a98a5; font-size:13.5px; }}
  .composer .ic {{ width:24px; height:24px; }}
  .composer-field {{ flex:1 1 auto; background:#0e1621;
    border-radius:20px; padding:9px 15px; }}
  .footer {{ text-align:center; color:#5f7285; font-size:11.5px;
    padding:10px 12px 16px; line-height:1.9; }}
  .overlay {{ position:fixed; inset:0; background:rgba(0,0,0,.72);
    z-index:50; display:flex; align-items:flex-end;
    justify-content:center; }}
  .overlay[hidden] {{ display:none; }}
  .profile-sheet {{ background:#17212b; width:min(480px,100%);
    border-radius:18px 18px 0 0; padding:0 0 18px; overflow:hidden;
    max-height:88vh; overflow-y:auto; }}
  .profile-top {{ position:relative; background:#1c2b3a;
    padding:26px 18px 16px; text-align:center; }}
  .profile-avatar {{ width:96px; height:96px; border-radius:50%;
    object-fit:cover; margin:0 auto; font-size:34px; }}
  .profile-name {{ font-size:19px; font-weight:700; margin-top:11px; }}
  .profile-close {{ position:absolute; top:10px; inset-inline-end:10px; }}
  .profile-rows {{ padding:10px 18px 0; }}
  .profile-row {{ display:flex; align-items:center; gap:12px;
    width:100%; background:none; border:0; color:inherit;
    padding:11px 2px; cursor:pointer; text-align:right;
    border-bottom:1px solid rgba(255,255,255,.06); }}
  .profile-row .ic {{ color:#8a98a5; width:20px; height:20px; }}
  .profile-row-main {{ flex:1 1 auto; min-width:0; }}
  .profile-row-value {{ font-size:14.5px; overflow-wrap:anywhere;
    white-space:pre-wrap; }}
  .profile-row-label {{ font-size:12px; color:#8a98a5; }}
  .profile-copied {{ color:#7bc862; font-size:12px; }}
  .lightbox {{ align-items:center; background:rgba(0,0,0,.92); }}
  .lightbox-media {{ max-width:96vw; max-height:84vh; border-radius:8px; }}
  .lightbox-bar {{ position:absolute; top:10px; inset-inline:10px;
    display:flex; justify-content:space-between; align-items:center;
    color:#fff; }}
  .lightbox-bar a {{ color:#fff; display:flex; align-items:center;
    gap:7px; text-decoration:none; font-size:13.5px;
    background:rgba(255,255,255,.12); padding:8px 13px;
    border-radius:20px; }}
  .lightbox-bar .icon-btn {{ background:rgba(255,255,255,.12);
    color:#fff; }}
</style>
</head>
<body>
  <div class="topbar">
    <div class="header">
      <button type="button" class="icon-btn" id="back-btn"
        aria-label="برگشت">{_icon("back")}</button>
      <button type="button" class="header-profile"
        data-profile="{_esc(peer_key)}" aria-label="پروفایل">
        {avatar_html}
        <span class="header-info">
          <span class="header-name">{_esc(peer_name)}</span>
          <span class="header-sub">{header_sub}</span>
        </span>
      </button>
      <div class="header-actions">
        <button type="button" class="icon-btn" id="search-btn"
          aria-label="جستجو">{_icon("search")}</button>
        <button type="button" class="icon-btn" id="more-btn"
          aria-label="بیشتر">{_icon("more")}</button>
        <div class="menu" id="more-menu" hidden>
          <button type="button" data-profile="{_esc(peer_key)}">
            {_icon("user")}پروفایل</button>
          <button type="button" id="menu-search">
            {_icon("search")}جستجو در پیام‌ها</button>
          <button type="button" id="menu-copy-link">
            {_icon("link")}کپی لینک خروجی</button>
          <button type="button" id="menu-bottom">
            {_icon("chevron-down")}رفتن به آخرین پیام</button>
        </div>
      </div>
    </div>
    <div class="search-bar" id="search-bar" hidden>
      {_icon("search")}
      <input id="search-input" type="search" dir="auto"
        placeholder="جستجو در پیام‌ها…">
      <span class="search-count" id="search-count"></span>
      <button type="button" class="icon-btn" id="search-close"
        aria-label="بستن جستجو">{_icon("close")}</button>
    </div>
    {pin_html}
  </div>
  <div class="notice">
    {reason_html}
    این صفحه فقط پیام‌هایی را دارد که سلف <b>قبل از حذف چت</b> دیده و
    ذخیره کرده بود (ردیاب روشن بوده). پیام یا رسانه‌ای که ذخیره نشده
    باشد، بعد از حذف دوطرفه از تلگرام قابل برگرداندن نیست.
    <br>زمان خروجی: {_esc(exported_at.strftime("%Y-%m-%d %H:%M"))}
  </div>
  <div class="chat-area" id="chat-area">
    {''.join(bubbles)}
  </div>
  <div class="footer">CiaNet Self ᵛ¹ˑ⁶ — خروجی چت</div>
  <button type="button" class="scroll-down" id="scroll-down"
    aria-label="رفتن به پایین">{_icon("chevron-down")}</button>
  <div class="composer"><div class="composer-inner">
    <span aria-hidden="true">{_icon("smile")}</span>
    <div class="composer-field">این خروجی فقط خواندنی است</div>
    <span aria-hidden="true">{_icon("attach")}</span>
    <span aria-hidden="true">{_icon("mic")}</span>
  </div></div>

  <div class="overlay" id="profile-overlay" hidden>
    <div class="profile-sheet" role="dialog" aria-label="پروفایل">
      <div class="profile-top">
        <button type="button" class="icon-btn profile-close"
          id="profile-close" aria-label="بستن">{_icon("close")}</button>
        <div id="profile-avatar-slot"></div>
        <div class="profile-name" id="profile-name"></div>
      </div>
      <div class="profile-rows" id="profile-rows"></div>
    </div>
  </div>

  <div class="overlay lightbox" id="lightbox" hidden>
    <div class="lightbox-bar">
      <a id="lightbox-download" href="#" download>
        {_icon("download", "ic ic-sm")}دانلود</a>
      <button type="button" class="icon-btn" id="lightbox-close"
        aria-label="بستن">{_icon("close")}</button>
    </div>
    <div id="lightbox-slot"></div>
  </div>

<script type="application/json" id="profiles-data">{profiles_json}</script>
<script>
(function () {{
  "use strict";
  var profiles = {{}};
  try {{ profiles = JSON.parse(
    document.getElementById("profiles-data").textContent); }}
  catch (e) {{ profiles = {{}}; }}

  function toBottom(smooth) {{
    window.scrollTo({{ top: document.body.scrollHeight,
      behavior: smooth ? "smooth" : "auto" }});
  }}
  // تلگرام چت را از آخرین پیام باز می‌کند.
  toBottom(false);
  setTimeout(function () {{ toBottom(false); }}, 60);

  var downBtn = document.getElementById("scroll-down");
  function onScroll() {{
    var dist = document.body.scrollHeight
      - (window.scrollY + window.innerHeight);
    downBtn.classList.toggle("show", dist > 520);
  }}
  window.addEventListener("scroll", onScroll, {{ passive: true }});
  onScroll();
  downBtn.addEventListener("click", function () {{ toBottom(true); }});

  function jumpTo(id) {{
    var el = document.getElementById("msg-" + id);
    if (!el) return;
    el.hidden = false;
    el.scrollIntoView({{ block: "center", behavior: "smooth" }});
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
    setTimeout(function () {{ el.classList.remove("flash"); }}, 1900);
  }}
  document.querySelectorAll("[data-jump]").forEach(function (el) {{
    el.addEventListener("click", function () {{
      jumpTo(el.getAttribute("data-jump"));
    }});
  }});

  document.getElementById("back-btn").addEventListener("click",
    function () {{
      if (window.history.length > 1) window.history.back();
      else window.scrollTo({{ top: 0, behavior: "smooth" }});
    }});

  // ── منوی ⋮ ──
  var menu = document.getElementById("more-menu");
  document.getElementById("more-btn").addEventListener("click",
    function (ev) {{ ev.stopPropagation(); menu.hidden = !menu.hidden; }});
  document.addEventListener("click", function () {{ menu.hidden = true; }});
  document.getElementById("menu-bottom").addEventListener("click",
    function () {{ toBottom(true); }});
  document.getElementById("menu-copy-link").addEventListener("click",
    function () {{ copyText(window.location.href, this); }});

  function copyText(text, el) {{
    function done() {{
      if (!el) return;
      var old = el.getAttribute("data-label");
      var note = document.createElement("span");
      note.className = "profile-copied";
      note.textContent = "کپی شد";
      el.appendChild(note);
      setTimeout(function () {{ note.remove(); }}, 1400);
    }}
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(done, done);
    }} else {{
      var ta = document.createElement("textarea");
      ta.value = text; document.body.appendChild(ta);
      ta.select();
      try {{ document.execCommand("copy"); }} catch (e) {{}}
      ta.remove(); done();
    }}
  }}

  // ── جستجو در پیام‌ها ──
  var searchBar = document.getElementById("search-bar");
  var searchInput = document.getElementById("search-input");
  var searchCount = document.getElementById("search-count");
  function openSearch() {{
    searchBar.hidden = false; searchInput.focus();
  }}
  function closeSearch() {{
    searchBar.hidden = true; searchInput.value = "";
    applySearch("");
  }}
  function applySearch(q) {{
    q = (q || "").trim().toLowerCase();
    var found = 0;
    document.querySelectorAll(".row").forEach(function (row) {{
      var hit = !q || row.textContent.toLowerCase().indexOf(q) >= 0;
      row.hidden = !hit;
      if (hit && q) found += 1;
    }});
    document.querySelectorAll(".day-sep").forEach(function (sep) {{
      sep.hidden = !!q;
    }});
    searchCount.textContent = q ? found + " پیام" : "";
  }}
  document.getElementById("search-btn").addEventListener("click",
    openSearch);
  document.getElementById("menu-search").addEventListener("click",
    openSearch);
  document.getElementById("search-close").addEventListener("click",
    closeSearch);
  searchInput.addEventListener("input", function () {{
    applySearch(searchInput.value);
  }});

  // ── پروفایل ──
  var overlay = document.getElementById("profile-overlay");
  function profileRow(iconSvg, value, label, copyValue, ltr) {{
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "profile-row";
    var main = document.createElement("span");
    main.className = "profile-row-main";
    var val = document.createElement("span");
    val.className = "profile-row-value";
    val.textContent = value;
    if (ltr) val.dir = "ltr";
    var lab = document.createElement("span");
    lab.className = "profile-row-label";
    lab.textContent = label;
    main.appendChild(val);
    main.appendChild(document.createElement("br"));
    main.appendChild(lab);
    btn.innerHTML = iconSvg;
    btn.appendChild(main);
    if (copyValue) {{
      btn.addEventListener("click", function () {{
        copyText(copyValue, btn);
      }});
    }}
    return btn;
  }}
  var ICONS = {{
    user: '{_icon("user")}', info: '{_icon("info")}',
    link: '{_icon("link")}'
  }};
  function openProfile(key) {{
    var p = profiles[key];
    if (!p) return;
    var slot = document.getElementById("profile-avatar-slot");
    slot.textContent = "";
    if (p.avatar) {{
      var img = document.createElement("img");
      img.className = "profile-avatar"; img.src = p.avatar;
      img.alt = p.name || "";
      slot.appendChild(img);
    }} else {{
      var div = document.createElement("div");
      div.className = "profile-avatar avatar-fallback";
      div.style.background = p.color || "#5288c1";
      div.textContent = p.initials || "؟";
      slot.appendChild(div);
    }}
    document.getElementById("profile-name").textContent = p.name || "";
    var rows = document.getElementById("profile-rows");
    rows.textContent = "";
    if (p.username) rows.appendChild(profileRow(
      ICONS.link, "@" + p.username, "یوزرنیم — لمس برای کپی",
      "@" + p.username, true));
    if (p.id) rows.appendChild(profileRow(
      ICONS.user, String(p.id), "آیدی عددی — لمس برای کپی",
      String(p.id), true));
    if (p.bio) rows.appendChild(profileRow(
      ICONS.info, p.bio, "بیو", "", false));
    if (p.count) rows.appendChild(profileRow(
      ICONS.info, String(p.count), "پیام در این خروجی", "", false));
    overlay.hidden = false;
  }}
  document.querySelectorAll("[data-profile]").forEach(function (el) {{
    el.addEventListener("click", function () {{
      openProfile(el.getAttribute("data-profile"));
    }});
  }});
  document.getElementById("profile-close").addEventListener("click",
    function () {{ overlay.hidden = true; }});
  overlay.addEventListener("click", function (ev) {{
    if (ev.target === overlay) overlay.hidden = true;
  }});

  // ── لایت‌باکس عکس/ویدیو ──
  var lightbox = document.getElementById("lightbox");
  var lbSlot = document.getElementById("lightbox-slot");
  var lbDownload = document.getElementById("lightbox-download");
  function openLightbox(kind, src, name) {{
    lbSlot.textContent = "";
    var el;
    if (kind === "video") {{
      el = document.createElement("video");
      el.controls = true; el.autoplay = true; el.playsInline = true;
    }} else {{
      el = document.createElement("img");
      el.alt = name || "";
    }}
    el.className = "lightbox-media";
    el.src = src;
    lbSlot.appendChild(el);
    lbDownload.href = src.indexOf("data:") === 0 ? src : src + "?dl=1";
    if (name) lbDownload.setAttribute("download", name);
    lightbox.hidden = false;
  }}
  function closeLightbox() {{
    lightbox.hidden = true; lbSlot.textContent = "";
  }}
  document.querySelectorAll("[data-lightbox]").forEach(function (el) {{
    el.addEventListener("click", function () {{
      openLightbox(el.getAttribute("data-lightbox"),
        el.getAttribute("data-src"), el.getAttribute("data-name"));
    }});
  }});
  document.getElementById("lightbox-close").addEventListener("click",
    closeLightbox);
  lightbox.addEventListener("click", function (ev) {{
    if (ev.target === lightbox) closeLightbox();
  }});
  document.addEventListener("keydown", function (ev) {{
    if (ev.key === "Escape") {{
      closeLightbox(); overlay.hidden = true; menu.hidden = true;
    }}
  }});

  // ── پلیر ویس/صوت ──
  function fmt(sec) {{
    if (!isFinite(sec) || sec < 0) sec = 0;
    sec = Math.round(sec);
    return Math.floor(sec / 60) + ":"
      + ("0" + (sec % 60)).slice(-2);
  }}
  document.querySelectorAll("[data-player]").forEach(function (row) {{
    var audio = row.querySelector("audio");
    var btn = row.querySelector(".voice-play");
    var iconPlay = row.querySelector(".ic-play");
    var iconPause = row.querySelector(".ic-pause");
    var wave = row.querySelector(".voice-wave");
    var progress = row.querySelector(".voice-progress");
    var time = row.querySelector(".voice-time");
    btn.addEventListener("click", function () {{
      document.querySelectorAll("[data-player] audio").forEach(
        function (other) {{ if (other !== audio) other.pause(); }});
      if (audio.paused) audio.play(); else audio.pause();
    }});
    audio.addEventListener("play", function () {{
      iconPlay.hidden = true; iconPause.hidden = false;
    }});
    audio.addEventListener("pause", function () {{
      iconPlay.hidden = false; iconPause.hidden = true;
    }});
    audio.addEventListener("ended", function () {{
      iconPlay.hidden = false; iconPause.hidden = true;
      progress.style.width = "0";
      if (audio.duration) time.textContent = fmt(audio.duration);
    }});
    audio.addEventListener("loadedmetadata", function () {{
      if (audio.duration) time.textContent = fmt(audio.duration);
    }});
    audio.addEventListener("timeupdate", function () {{
      if (audio.duration) {{
        progress.style.width =
          (100 * audio.currentTime / audio.duration) + "%";
        time.textContent = fmt(audio.currentTime);
      }}
    }});
    wave.addEventListener("click", function (ev) {{
      if (!audio.duration) return;
      var rect = wave.getBoundingClientRect();
      var ratio = (ev.clientX - rect.left) / rect.width;
      audio.currentTime = Math.max(0, Math.min(1, ratio))
        * audio.duration;
    }});
  }});
}})();
</script>
</body>
</html>
"""


def write_export_file(store, owner_id, chat_id, *, profile=None,
                      reason="", tz=None, out_dir=None,
                      media_base=None, allow_empty=False,
                      is_group=None):
    """از آرشیو یک چت فایل HTML می‌سازد؛ (مسیر, تعداد پیام) یا (None, 0).

    allow_empty=True یعنی حتی چت بدون پیام ذخیره‌شده هم صفحه‌اش
    ساخته می‌شود (پروفایل + «پیامی ذخیره نشده») تا خروجی پیوی
    هیچ‌وقت با «ساخته نشد» ناکام نماند؛ چت سرویس 777000 هرگز.
    """
    if int(chat_id) == TELEGRAM_SERVICE_ID:
        return None, 0
    # گروه: فقط تازه‌ترین ۵۰ پیام از آرشیو خوانده می‌شود (نه همه‌ی
    # آرشیو و بعد برش) تا ساخت صفحه روی سرور ضعیف سریع بماند؛
    # پیوی: همه‌ی پیام‌ها.
    messages = store.list_messages(
        owner_id, chat_id,
        latest_limit=export_message_limit(chat_id, is_group=is_group))
    if not messages and not allow_empty:
        return None, 0
    chat = store.get_chat(owner_id, chat_id) or {}
    profile = profile or {}
    merged = {
        "chat_id": int(chat_id),
        "peer_name": profile.get("peer_name")
        or chat.get("peer_name") or str(chat_id),
        "peer_username": profile.get("peer_username")
        or chat.get("peer_username") or "",
        "peer_bio": profile.get("peer_bio")
        or chat.get("peer_bio") or "",
        "avatar_bytes": profile.get("avatar_bytes"),
        "avatar_mime": profile.get("avatar_mime"),
        "peer_id": profile.get("peer_id"),
        "owner_name": profile.get("owner_name"),
        "owner_username": profile.get("owner_username"),
        "owner_id": profile.get("owner_id"),
        "owner_bio": profile.get("owner_bio"),
        "owner_avatar_bytes": profile.get("owner_avatar_bytes"),
        "owner_avatar_mime": profile.get("owner_avatar_mime"),
        "pinned": profile.get("pinned"),
    }
    html_doc = build_chat_html(merged, messages, tz=tz, reason=reason,
                               media_base=media_base)
    out_dir = out_dir or os.path.join(store.media_dir, "exports")
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    _chmod_private(out_dir, 0o700)
    fname = (f"chat_export_{int(chat_id)}_{int(time.time())}_"
             f"{secrets.token_hex(3)}.html")
    path = os.path.join(out_dir, fname)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    _chmod_private(path)
    return path, len(messages)


# ─── لینک خروجی چت: کد کوتاه /e/<code> + توکن بلند قدیمی ────────
# به‌جای فایل HTML، لینک کوتاه می‌آید: ‎/e/Ab3xY9kQ‎ (۸ نویسه).
# لینک‌های بلند قدیمی ‎/chat-export/<token>‎ هم همچنان کار
# می‌کنند. فقط هش کد/توکن در DB می‌نشیند؛ لینک ۳۰ روزه منقضی
# می‌شود و با حذف آرشیو چت، لینک و فایلش هم پاک می‌شوند. هرکس
# لینک را داشته باشد صفحه و رسانه‌اش را می‌بیند، پس لینک را
# برای کسی نفرست. رسانه‌ی ذخیره‌شده از ‎/e/<code>/media/<msg_id>‎
# سرو می‌شود و فقط برای همان چتِ همان لینک.

EXPORT_LINK_TTL_SECONDS = 30 * 24 * 3600
_SHORT_CODE_ALPHABET = (
    "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789")
SHORT_CODE_LENGTH = 8


def _token_hash(token):
    return hashlib.sha256(str(token or "").encode()).hexdigest()


def _new_short_code():
    return "".join(secrets.choice(_SHORT_CODE_ALPHABET)
                   for _ in range(SHORT_CODE_LENGTH))


def is_short_code(value) -> bool:
    text = str(value or "")
    return (6 <= len(text) <= 12
            and all(c in _SHORT_CODE_ALPHABET for c in text))


def create_export_link(store, owner_id, chat_id, *, profile=None,
                       reason="", tz=None,
                       ttl_seconds=EXPORT_LINK_TTL_SECONDS,
                       allow_empty=False, is_group=None):
    """اسنپ‌شات HTML + کد کوتاه لینک می‌سازد؛ (code, تعداد پیام).

    صفحه رسانه‌اش را از ‎/e/<code>/media/<msg_id>‎ می‌گیرد، پس
    کد قبل از ساخت HTML انتخاب می‌شود. توکن بلند هم ساخته و
    هشش ذخیره می‌شود تا مسیر قدیمی ‎/chat-export/<token>‎ برای
    همین اسنپ‌شات هم کار کند (خود توکن برگردانده نمی‌شود).
    """
    store.ensure_tables()
    code = None
    with store._connect() as conn:
        for _ in range(20):
            cand = _new_short_code()
            exists = conn.execute(
                "SELECT 1 FROM chat_export_links WHERE short_hash = ?",
                (_token_hash(cand),)).fetchone()
            if not exists:
                code = cand
                break
    if not code:
        return None, 0
    path, count = write_export_file(
        store, owner_id, chat_id, profile=profile, reason=reason,
        tz=tz, media_base=f"/e/{code}/media",
        allow_empty=allow_empty, is_group=is_group)
    if not path:
        return None, 0
    long_token = secrets.token_urlsafe(32)
    now = time.time()
    with store._connect() as conn:
        # لینک‌های منقضی همان مالک را هم تمیز کن
        stale = [r["file_path"] for r in conn.execute(
            "SELECT file_path FROM chat_export_links"
            " WHERE owner_id = ? AND expires_at < ?",
            (int(owner_id), now)).fetchall()]
        conn.execute(
            "DELETE FROM chat_export_links"
            " WHERE owner_id = ? AND expires_at < ?",
            (int(owner_id), now))
        conn.execute(
            "INSERT INTO chat_export_links (token_hash, short_hash,"
            " owner_id, chat_id, file_path, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_token_hash(long_token), _token_hash(code),
             int(owner_id), int(chat_id), path,
             now, now + int(ttl_seconds)))
    for stale_path in stale:
        try:
            os.remove(stale_path)
        except OSError:
            pass
    return code, count


def _resolve_link_row(db_path, code_or_token):
    """ردیف لینک معتبر (کد کوتاه یا توکن بلند قدیمی) یا None.

    منقضی‌شده همان‌جا پاک می‌شود (ردیف + فایل اسنپ‌شات).
    """
    value = str(code_or_token or "").strip()
    if not value or len(value) > 200:
        return None
    if len(value) < 6:
        return None
    try:
        conn = sqlite3.connect(str(db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            cols = _table_columns(conn, "chat_export_links")
            if not cols:
                return None
            row = None
            if is_short_code(value) and "short_hash" in cols:
                row = conn.execute(
                    "SELECT * FROM chat_export_links"
                    " WHERE short_hash = ?",
                    (_token_hash(value),)).fetchone()
            if row is None and len(value) >= 20:
                row = conn.execute(
                    "SELECT * FROM chat_export_links"
                    " WHERE token_hash = ?",
                    (_token_hash(value),)).fetchone()
            if row is None:
                return None
            if float(row["expires_at"] or 0) < time.time():
                conn.execute(
                    "DELETE FROM chat_export_links"
                    " WHERE token_hash = ?", (row["token_hash"],))
                conn.commit()
                try:
                    os.remove(row["file_path"])
                except OSError:
                    pass
                return None
            return dict(row)
        finally:
            conn.close()
    except Exception:
        return None


def resolve_export_link(db_path, token):
    """کد کوتاه/توکن لینک ← مسیر فایل HTML اگر معتبر باشد."""
    row = _resolve_link_row(db_path, token)
    if not row:
        return None
    path = row.get("file_path")
    return path if path and os.path.isfile(path) else None


_MIME_BY_EXT = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
    "webp": "image/webp", "gif": "image/gif", "mp4": "video/mp4",
    "webm": "video/webm", "mov": "video/quicktime",
    "ogg": "audio/ogg", "oga": "audio/ogg", "mp3": "audio/mpeg",
    "m4a": "audio/mp4", "opus": "audio/ogg", "pdf": "application/pdf",
    "zip": "application/zip", "tgs": "application/x-tgsticker",
}


def resolve_export_media(db_path, code_or_token, msg_id,
                         media_root=None):
    """رسانه‌ی یک پیام از روی لینک خروجی؛ dict یا None.

    فقط رسانه‌ی همان (owner, chat)ِ همان لینک و همان msg_id
    برگردانده می‌شود؛ کاربر هیچ مسیری نمی‌دهد (فقط کد + عدد
    پیام) و مسیر نهایی هم باید زیر ریشه‌ی آرشیو و داخل پوشه‌ی
    همان مالک/چت باشد (گارد پیمایش مسیر). خروجی:
    {path, mime, file_name, media_type, size}
    """
    try:
        msg_id = int(msg_id)
    except (TypeError, ValueError):
        return None
    if not msg_id:
        return None
    row = _resolve_link_row(db_path, code_or_token)
    if not row:
        return None
    owner_id, chat_id = int(row["owner_id"]), int(row["chat_id"])
    try:
        conn = sqlite3.connect(str(db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            msg = conn.execute(
                "SELECT * FROM chat_archive_messages"
                " WHERE owner_id = ? AND chat_id = ? AND msg_id = ?",
                (owner_id, chat_id, msg_id)).fetchone()
        finally:
            conn.close()
    except Exception:
        return None
    if msg is None:
        return None
    msg = dict(msg)
    if not msg.get("media_type"):
        return None

    candidates = []
    ref = msg.get("media_ref")
    if ref and media_root:
        candidates.append(os.path.join(str(media_root), str(ref)))
    if msg.get("media_path"):
        candidates.append(str(msg["media_path"]))
        if media_root:
            parts = str(msg["media_path"]).replace("\\", "/") \
                .rstrip("/").split("/")
            if len(parts) >= 3:
                candidates.append(os.path.join(
                    str(media_root), *parts[-3:]))
    path = None
    for cand in candidates:
        real = os.path.realpath(cand)
        if not os.path.isfile(real):
            continue
        # فایل باید دقیقاً زیر <root>/<owner>/<chat>/ باشد؛ ریشه
        # از خود مسیر کاندید درمی‌آید تا مسیر مطلق قدیمی هم
        # (بدون media_root) با همین قاعده سنجیده شود.
        tail = [str(owner_id), str(chat_id)]
        parts = real.split(os.sep)
        if parts[-3:-1] != tail:
            continue
        if media_root:
            root = os.path.realpath(str(media_root))
            if not real.startswith(root + os.sep):
                # مسیر مطلق قدیمی بیرون از ریشه‌ی فعلی فقط وقتی
                # قبول است که نسخه‌ی زیر ریشه وجود نداشته باشد
                # و دُم مسیر دقیقاً مال همین مالک/چت باشد.
                if any(os.path.isfile(os.path.realpath(c))
                       and os.path.realpath(c).startswith(
                           root + os.sep) for c in candidates):
                    continue
        path = real
        break
    if not path:
        return None
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    mime = str(msg.get("media_mime") or "").strip() \
        or _MIME_BY_EXT.get(ext) \
        or mimetypes.guess_type(path)[0] \
        or "application/octet-stream"
    # MIME خطرناک/اجرایی هرگز با همان نوع سرو نمی‌شود.
    if mime.split(";")[0].strip().lower() in (
            "text/html", "image/svg+xml", "application/xhtml+xml",
            "text/javascript", "application/javascript"):
        mime = "application/octet-stream"
    file_name = str(msg.get("file_name") or "").strip() \
        or f"{msg.get('media_type') or 'file'}_{msg_id}.{ext or 'bin'}"
    file_name = re.sub(r"[\r\n\"/\\]+", "_", file_name)[:180]
    try:
        size = os.path.getsize(path)
    except OSError:
        size = int(msg.get("media_size") or 0)
    return {"path": path, "mime": mime, "file_name": file_name,
            "media_type": msg.get("media_type"), "size": size}
