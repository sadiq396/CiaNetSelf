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
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone

# ─── سقف‌ها (دیسک سرور کوچک است؛ همه قابل تنظیم از همین‌جا) ──────
# حداکثر پیام نگه‌داشته‌شده برای هر چت پیوی (قدیمی‌ترها هرس می‌شوند).
MAX_MESSAGES_PER_CHAT = 1000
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
                    peer_name="", peer_username=""):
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
                " peer_name, peer_username, first_seen_at, last_seen_at)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(owner_id, chat_id) DO UPDATE SET"
                "  peer_name = COALESCE(NULLIF(excluded.peer_name, ''),"
                "                       chat_archive_chats.peer_name),"
                "  peer_username = COALESCE("
                "      NULLIF(excluded.peer_username, ''),"
                "      chat_archive_chats.peer_username),"
                "  last_seen_at = excluded.last_seen_at",
                (owner_id, chat_id, peer_name or "", peer_username or "",
                 now, now))
            # پیام تکراری (ری‌پلی آپدیت/ادیت) نسخه‌ی اول را نگه
            # می‌دارد؛ فقط اگر قبلاً رسانه نداشت و حالا دارد، کاملش کن.
            conn.execute(
                "INSERT INTO chat_archive_messages (owner_id, chat_id,"
                " msg_id, sender_id, sender_name, sender_username, out,"
                " date_ts, text, media_type, media_mime, media_path,"
                " media_size, media_note, file_name, reply_to_msg_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(owner_id, chat_id, msg_id) DO UPDATE SET"
                "  media_path = COALESCE(chat_archive_messages.media_path,"
                "                        excluded.media_path),"
                "  media_note = CASE WHEN"
                "      chat_archive_messages.media_path IS NULL"
                "      AND excluded.media_path IS NOT NULL"
                "      THEN NULL ELSE chat_archive_messages.media_note END",
                (owner_id, chat_id, msg_id, sender_id, sender_name or "",
                 sender_username or "", 1 if out else 0, float(date_ts),
                 text, media_type, media_mime, media_path, stored_size,
                 media_note, file_name or None, reply_to_msg_id))
        self._prune(owner_id, chat_id)
        return True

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

    def list_messages(self, owner_id, chat_id, limit=None):
        self.ensure_tables()
        sql = ("SELECT * FROM chat_archive_messages"
               " WHERE owner_id = ? AND chat_id = ?"
               " ORDER BY date_ts ASC, msg_id ASC")
        params = [int(owner_id), int(chat_id)]
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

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
    "photo": "🖼", "video": "🎬", "gif": "🎞", "voice": "🎙",
    "audio": "🎵", "video_note": "⭕", "sticker": "😀",
    "document": "📎", "contact": "👤", "location": "📍",
    "poll": "📊", "webpage": "🔗",
}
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


def _sender_html(name, username, sid) -> str:
    parts = [f'<span class="sender-name">{_esc(name)}</span>']
    if username:
        parts.append(
            f'<span class="sender-username" dir="ltr">@{_esc(username)}</span>')
    if sid:
        parts.append(
            f'<span class="sender-id">آیدی عددی: {_esc(sid)}</span>')
    color = _color_for(sid or name)
    return (f'<div class="sender" style="color:{color}">'
            + '<span class="sender-sep"> · </span>'.join(parts) + "</div>")


def _media_placeholder(msg, label, note) -> str:
    """کارت جای‌نگهدار رسانه مثل تلگرام: آیکن، نوع، اسم فایل، حجم."""
    media_type = msg.get("media_type") or ""
    icon = _MEDIA_ICONS.get(media_type, "📎")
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


def _media_html(msg, budget):
    """HTML رسانه‌ی یک پیام؛ budget = [بایت باقی‌مانده‌ی جاسازی]."""
    media_type = msg.get("media_type")
    if not media_type:
        return ""
    label = _MEDIA_LABEL_FA.get(media_type, "رسانه")
    size_txt = format_size(msg.get("media_size"))
    path = msg.get("media_path")
    data = msg.get("media_bytes")
    if data is None and path and os.path.isfile(path):
        try:
            if os.path.getsize(path) <= MAX_EMBED_MEDIA_BYTES:
                with open(path, "rb") as fh:
                    data = fh.read()
        except OSError:
            data = None
    # مخاطب/موقعیت/نظرسنجی/لینک رسانه‌ی قابل پخش ندارند؛ همیشه کارت.
    embeddable = media_type not in ("contact", "location", "poll",
                                    "webpage")
    if embeddable and data and len(data) <= MAX_EMBED_MEDIA_BYTES \
            and len(data) <= budget[0]:
        budget[0] -= len(data)
        b64 = base64.b64encode(data).decode("ascii")
        mime = msg.get("media_mime") or ""
        if media_type in ("photo",) or (
                media_type == "sticker" and mime.startswith("image/")):
            cls = "bubble-media sticker-media" if media_type == "sticker" \
                else "bubble-media"
            return (f'<img class="{cls}" alt="{_esc(label)}"'
                    f' src="data:{_esc(mime or "image/jpeg")};base64,{b64}">')
        if media_type in ("video", "gif", "video_note") or (
                media_type == "sticker" and mime.startswith("video/")):
            loop = " autoplay loop muted playsinline" if media_type in (
                "gif", "sticker") else " controls playsinline"
            cls = "bubble-media video-note" if media_type == "video_note" \
                else "bubble-media"
            return (f'<video class="{cls}"{loop}'
                    f' src="data:{_esc(mime or "video/mp4")};base64,{b64}">'
                    "</video>")
        if media_type in ("voice", "audio"):
            icon = "🎙" if media_type == "voice" else "🎵"
            bars = "".join(
                f'<span style="height:{h}px"></span>'
                for h in (8, 14, 20, 11, 17, 23, 13, 19, 9, 15, 21, 12,
                          18, 10, 16, 22, 14, 8))
            return (f'<div class="voice-row">'
                    f'<span class="voice-icon">{icon}</span>'
                    f'<span class="voice-wave">{bars}</span>'
                    f'<audio controls preload="none"'
                    f' src="data:{_esc(mime or "audio/ogg")};base64,{b64}">'
                    "</audio></div>"
                    + (f'<div class="media-sub">{_esc(label)}'
                       + (f' · {_esc(size_txt)}' if size_txt else "")
                       + "</div>"))
        # فایل/سند: دانلود از داخل خود صفحه (data URI)
        fname = _esc(msg.get("file_name")
                     or f"file.{_safe_ext(media_type, mime)}")
        return (f'<a class="file-row" download="{fname}"'
                f' href="data:{_esc(mime or "application/octet-stream")}'
                f';base64,{b64}">'
                f'<span class="media-icon">📎</span>'
                f'<span class="media-meta">'
                f'<span class="media-title">{fname}</span>'
                + (f'<span class="media-sub">{_esc(label)} · '
                   f'{_esc(size_txt)}</span>' if size_txt else
                   f'<span class="media-sub">{_esc(label)}</span>')
                + "</span></a>")
    note = msg.get("media_note") or "رسانه در آرشیو نیست"
    if embeddable and (data or path):
        note = "رسانه به‌خاطر سقف حجم صفحه جاسازی نشد"
    elif not embeddable:
        note = msg.get("media_note") or "فقط مشخصاتش ذخیره شده است"
    return _media_placeholder(msg, label, note)


def build_chat_html(profile, messages, *, tz=None, reason="",
                    exported_at=None,
                    max_embed_total=MAX_EMBED_TOTAL_BYTES) -> str:
    """صفحه‌ی HTML تک‌فایل، راست‌به‌چپ، شبیه چت واقعی تلگرام.

    profile: dict با peer_name/peer_username/chat_id و اختیاری
    avatar_bytes/avatar_mime/peer_id و owner_name/owner_username/
    owner_id (برای مشخصات پیام‌های خودی). messages: ردیف‌های
    آرشیو (dict) به ترتیب زمانی؛ هر پیام sender_name/
    sender_username/sender_id/out/date_ts/text/media_* دارد.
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
    exported_at = exported_at or datetime.now(tz)
    budget = [int(max_embed_total)]

    avatar = profile.get("avatar_bytes")
    avatar_src = ""
    if avatar and len(avatar) <= MAX_AVATAR_BYTES:
        avatar_mime = str(profile.get("avatar_mime") or "image/jpeg")
        if not avatar_mime.startswith("image/"):
            avatar_mime = "image/jpeg"
        avatar_src = (f"data:{avatar_mime};base64,"
                      + base64.b64encode(avatar).decode("ascii"))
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
            "day": dt.date() if dt else None,
        })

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
        badge = ('<span class="del-badge">حذف شده</span>'
                 if msg.get("deleted") else "")
        # اسم+@یوزرنیم+آیدی عددی فرستنده بالای اولین پیام هر گروه،
        # هم برای پیام خودی هم طرف مقابل (خواسته‌ی مالک).
        sender_html = _sender_html(item["name"], item["username"],
                                   item["sid"]) if first_in_group else ""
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
            reply_html = (
                '<div class="reply-quote">'
                f'<div class="reply-name">{_esc(r_name)}</div>'
                f'<div class="reply-text" dir="auto">'
                f'{_esc(snippet[:160])}</div></div>')
        text = _linkify(_esc(msg.get("text") or ""))
        text_html = (f'<div class="bubble-text" dir="auto">{text}</div>'
                     if text else "")
        media_html = _media_html(msg, budget)
        ticks = ('<span class="ticks" aria-label="خوانده شده">✓✓</span>'
                 if is_out else "")
        meta_html = (
            f'<div class="bubble-meta" title="{_esc(full_date)}">'
            f'<span class="bubble-time" dir="ltr">{_esc(time_str)}</span>'
            f'{ticks}</div>') if (time_str or ticks) else ""
        # آواتار کوچک فرستنده کنار آخرین پیام گروه ورودی، مثل گروه
        # تلگرام؛ عکس طرف مقابل اگر باشد، وگرنه حروف اول اسم.
        avatar_cell = ""
        if not is_out:
            if last_in_group:
                if avatar_src and (not item["sid"]
                                   or item["sid"] == chat_id_txt):
                    avatar_cell = (
                        f'<img class="msg-avatar" alt=""'
                        f' src="{avatar_src}">')
                else:
                    avatar_cell = (
                        f'<div class="msg-avatar avatar-fallback"'
                        f' aria-hidden="true" style="background:'
                        f'{_color_for(item["sid"] or item["name"])}">'
                        f'{_esc(_initials(item["name"]))}</div>')
            else:
                avatar_cell = '<div class="msg-avatar-spacer"></div>'
        row_classes = "row " + ("row-out" if is_out else "row-in")
        if first_in_group:
            row_classes += " row-group-first"
        bubbles.append(
            f'<div class="{row_classes}">{avatar_cell}'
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

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>چت با {_esc(peer_name)} — CiaNet Self</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; color:#e8eef2;
    font-family:'Segoe UI',Tahoma,system-ui,sans-serif;
    background:#0e1621;
    background-image:
      radial-gradient(circle at 15% 20%, rgba(82,136,193,.08) 0 90px, transparent 91px),
      radial-gradient(circle at 85% 70%, rgba(82,136,193,.06) 0 120px, transparent 121px),
      radial-gradient(circle at 60% 10%, rgba(255,255,255,.03) 0 60px, transparent 61px);
    background-attachment:fixed; }}
  .header {{ background:#17212b; padding:8px 14px; display:flex;
    align-items:center; gap:11px; position:sticky; top:0; z-index:5;
    border-bottom:1px solid #0a0f16;
    box-shadow:0 1px 4px rgba(0,0,0,.35); }}
  .header-back {{ color:#8a98a5; font-size:22px; line-height:1;
    flex:0 0 auto; user-select:none; }}
  .avatar {{ width:42px; height:42px; border-radius:50%;
    object-fit:cover; flex:0 0 auto; }}
  .avatar-fallback {{ display:flex; align-items:center;
    justify-content:center; font-weight:700; color:#fff; }}
  .avatar.avatar-fallback {{ font-size:16px; }}
  .header-info {{ min-width:0; flex:1 1 auto; }}
  .header-name {{ font-size:16px; font-weight:600; line-height:1.3;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  .header-sub {{ font-size:12.5px; color:#8a98a5; line-height:1.5;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
  .header-actions {{ color:#8a98a5; font-size:18px; letter-spacing:6px;
    flex:0 0 auto; user-select:none; }}
  .notice {{ max-width:720px; margin:12px auto 0; width:calc(100% - 24px);
    padding:9px 14px; background:rgba(24,37,51,.92);
    border-radius:14px; font-size:12.5px; line-height:1.9;
    color:#a9bccb; text-align:center;
    box-shadow:0 1px 2px rgba(0,0,0,.35); }}
  .reason {{ font-weight:600; color:#e8eef2; }}
  .chat-area {{ padding:12px 12px 18px; display:flex;
    flex-direction:column; gap:2px; max-width:720px; margin:0 auto; }}
  .day-sep {{ text-align:center; margin:14px 0 9px; position:sticky;
    top:64px; z-index:2; }}
  .day-sep span {{ background:rgba(28,43,58,.92); color:#d7e6f2;
    font-size:12px; font-weight:600; padding:4px 13px;
    border-radius:14px; box-shadow:0 1px 2px rgba(0,0,0,.3); }}
  .row {{ display:flex; width:100%; align-items:flex-end; gap:6px; }}
  .row-group-first {{ margin-top:9px; }}
  .row-in {{ justify-content:flex-start; }}
  .row-out {{ justify-content:flex-end; }}
  .msg-avatar, .msg-avatar-spacer {{ width:30px; height:30px;
    flex:0 0 auto; }}
  .msg-avatar {{ border-radius:50%; object-fit:cover; font-size:12px; }}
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
  .bubble.deleted {{ outline:2px solid #e05656; background:#3a1f24; }}
  .bubble.deleted.has-tail::after {{ background:none; }}
  .del-badge {{ display:inline-block; background:#e05656; color:#fff;
    font-size:11px; padding:1px 8px; border-radius:8px; margin-bottom:5px; }}
  .sender {{ font-size:13px; font-weight:600; margin-bottom:2px;
    line-height:1.5; }}
  .sender-username, .sender-id {{ font-weight:500; opacity:.85;
    font-size:12px; }}
  .sender-sep {{ opacity:.55; }}
  .reply-quote {{ border-right:3px solid #5288c1;
    background:rgba(255,255,255,.06); border-radius:6px;
    padding:4px 8px; margin-bottom:5px; }}
  .reply-name {{ font-size:12px; font-weight:600; color:#7fb3e0; }}
  .reply-text {{ font-size:12.5px; color:#c4d3df; white-space:pre-wrap;
    overflow:hidden; text-overflow:ellipsis; }}
  .bubble-text {{ font-size:14.5px; line-height:1.55;
    white-space:pre-wrap; }}
  .msg-link {{ color:#7fc1ff; text-decoration:none; }}
  .mention {{ color:#7fc1ff; }}
  .bubble-meta {{ display:flex; align-items:center; gap:3px;
    justify-content:flex-start; direction:ltr; margin-top:2px;
    font-size:11px; color:#8a98a5; user-select:none; }}
  .bubble.out .bubble-meta {{ color:#a9c6e2; }}
  .ticks {{ color:#6fc3ff; font-size:11px; letter-spacing:-3px;
    margin-right:3px; }}
  .bubble-media {{ max-width:100%; max-height:420px; border-radius:11px;
    margin-bottom:4px; display:block; }}
  .sticker-media {{ max-width:170px; max-height:170px;
    border-radius:0; }}
  .video-note {{ width:200px; height:200px; object-fit:cover;
    border-radius:50%; }}
  .media-placeholder, .file-row {{ display:flex; align-items:center;
    gap:10px; padding:5px 2px; min-width:min(240px,62vw); }}
  .media-icon {{ width:42px; height:42px; border-radius:50%;
    background:#2b5278; display:flex; align-items:center;
    justify-content:center; font-size:19px; flex:0 0 auto; }}
  .bubble.out .media-icon {{ background:#3d6b99; }}
  .media-meta {{ display:flex; flex-direction:column; min-width:0; }}
  .media-title {{ font-size:13.5px; font-weight:600; color:#e8eef2;
    overflow-wrap:anywhere; line-height:1.45; }}
  .media-sub {{ font-size:12px; color:#8a98a5; line-height:1.5; }}
  .bubble.out .media-sub {{ color:#a9c6e2; }}
  .voice-row {{ display:flex; align-items:center; gap:8px; }}
  .voice-icon {{ width:42px; height:42px; border-radius:50%;
    background:#2b5278; display:flex; align-items:center;
    justify-content:center; font-size:18px; flex:0 0 auto; }}
  .bubble.out .voice-icon {{ background:#3d6b99; }}
  .voice-wave {{ display:flex; align-items:center; gap:2px;
    direction:ltr; }}
  .voice-wave span {{ width:3px; border-radius:2px;
    background:#7fb3e0; display:block; }}
  audio {{ width:210px; max-width:56vw; height:34px; }}
  .file-row {{ color:#9ecbff; text-decoration:none; }}
  .empty {{ text-align:center; color:#8a98a5; padding:36px 12px;
    font-size:14px; line-height:2; }}
  .composer {{ position:sticky; bottom:0; background:#17212b;
    border-top:1px solid #0a0f16; padding:9px 12px; }}
  .composer-inner {{ max-width:696px; margin:0 auto; display:flex;
    align-items:center; gap:10px; color:#8a98a5; font-size:13.5px; }}
  .composer-field {{ flex:1 1 auto; background:#0e1621;
    border-radius:20px; padding:9px 15px; }}
  .footer {{ text-align:center; color:#5f7285; font-size:11.5px;
    padding:10px 12px 16px; line-height:1.9; }}
</style>
</head>
<body>
  <div class="header">
    <div class="header-back" aria-hidden="true">‹</div>
    {avatar_html}
    <div class="header-info">
      <div class="header-name">{_esc(peer_name)}</div>
      <div class="header-sub">{header_sub}</div>
    </div>
    <div class="header-actions" aria-hidden="true">🔍 ⋮</div>
  </div>
  <div class="notice">
    {reason_html}
    این صفحه فقط پیام‌هایی را دارد که سلف <b>قبل از حذف چت</b> دیده و
    ذخیره کرده بود (ردیاب روشن بوده). پیام یا رسانه‌ای که ذخیره نشده
    باشد، بعد از حذف دوطرفه از تلگرام قابل برگرداندن نیست.
    <br>زمان خروجی: {_esc(exported_at.strftime("%Y-%m-%d %H:%M"))}
  </div>
  <div class="chat-area">
    {''.join(bubbles)}
  </div>
  <div class="footer">CiaNet Self ᵛ¹ˑ³ — خروجی چت</div>
  <div class="composer"><div class="composer-inner">
    <span aria-hidden="true">😀</span>
    <div class="composer-field">این خروجی فقط خواندنی است</div>
    <span aria-hidden="true">📎 🎙</span>
  </div></div>
</body>
</html>
"""


def write_export_file(store, owner_id, chat_id, *, profile=None,
                      reason="", tz=None, out_dir=None):
    """از آرشیو یک چت فایل HTML می‌سازد؛ (مسیر, تعداد پیام) یا (None, 0)."""
    messages = store.list_messages(owner_id, chat_id)
    if not messages:
        return None, 0
    chat = store.get_chat(owner_id, chat_id) or {}
    merged = {
        "chat_id": int(chat_id),
        "peer_name": (profile or {}).get("peer_name")
        or chat.get("peer_name") or str(chat_id),
        "peer_username": (profile or {}).get("peer_username")
        or chat.get("peer_username") or "",
        "avatar_bytes": (profile or {}).get("avatar_bytes"),
        "avatar_mime": (profile or {}).get("avatar_mime"),
        "peer_id": (profile or {}).get("peer_id"),
        "owner_name": (profile or {}).get("owner_name"),
        "owner_username": (profile or {}).get("owner_username"),
        "owner_id": (profile or {}).get("owner_id"),
    }
    html_doc = build_chat_html(merged, messages, tz=tz, reason=reason)
    out_dir = out_dir or os.path.join(store.media_dir, "exports")
    os.makedirs(out_dir, mode=0o700, exist_ok=True)
    _chmod_private(out_dir, 0o700)
    fname = f"chat_export_{int(chat_id)}_{int(time.time())}.html"
    path = os.path.join(out_dir, fname)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    _chmod_private(path)
    return path, len(messages)


# ─── لینک امن خروجی چت (2026-12-17) ─────────────────────────────
# به‌جای فایل HTML، لینک می‌آید؛ روی لینک بزنی پروفایل/یوزرنیم/
# آیدی عددی/عکس و چت قبلی همان صفحه‌ی HTML است. توکن تصادفی بلند
# است و فقط هش آن در DB می‌نشیند؛ لینک ۳۰ روزه منقضی می‌شود و با
# حذف آرشیو چت، لینک و فایلش هم پاک می‌شوند. هرکس لینک را داشته
# باشد صفحه را می‌بیند، پس لینک را برای کسی نفرست.

EXPORT_LINK_TTL_SECONDS = 30 * 24 * 3600


def _token_hash(token):
    return hashlib.sha256(str(token or "").encode()).hexdigest()


def create_export_link(store, owner_id, chat_id, *, profile=None,
                       reason="", tz=None,
                       ttl_seconds=EXPORT_LINK_TTL_SECONDS):
    """اسنپ‌شات HTML + توکن لینک می‌سازد؛ (token, تعداد پیام)."""
    path, count = write_export_file(
        store, owner_id, chat_id, profile=profile, reason=reason,
        tz=tz)
    if not path:
        return None, 0
    token = secrets.token_urlsafe(32)
    now = time.time()
    store.ensure_tables()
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
            "INSERT INTO chat_export_links (token_hash, owner_id,"
            " chat_id, file_path, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (_token_hash(token), int(owner_id), int(chat_id), path,
             now, now + int(ttl_seconds)))
    for stale_path in stale:
        try:
            os.remove(stale_path)
        except OSError:
            pass
    return token, count


def resolve_export_link(db_path, token):
    """توکن لینک ← مسیر فایل HTML اگر معتبر و منقضی‌نشده باشد."""
    if not token or len(str(token)) < 20 or len(str(token)) > 200:
        return None
    try:
        conn = sqlite3.connect(str(db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM chat_export_links WHERE token_hash = ?",
                (_token_hash(token),)).fetchone()
            if row is None:
                return None
            if float(row["expires_at"] or 0) < time.time():
                conn.execute(
                    "DELETE FROM chat_export_links WHERE token_hash = ?",
                    (_token_hash(token),))
                conn.commit()
                try:
                    os.remove(row["file_path"])
                except OSError:
                    pass
                return None
            path = row["file_path"]
            return path if path and os.path.isfile(path) else None
        finally:
            conn.close()
    except Exception:
        return None
