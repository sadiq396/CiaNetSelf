# -*- coding: utf-8 -*-
"""کدهای ردیم اشتراک (CiaNet Self ᵛ¹ˑ⁶).

ماژول pure-stdlib روی همان دیتابیس مشترک SaaS. ادمین کد ردیم می‌سازد
(پلن/روز اشتراک، سقف استفاده، سقف هر کاربر، تاریخ انقضا، فعال/غیرفعال،
نمایش در زنگوله‌ی مینی‌اپ) و کاربر با همان کد در مینی‌اپ، ربات یا دستور
سلف اشتراکش را فعال/تمدید می‌کند.

قواعد امنیتی:
* مصرف کد و ساخت/تمدید اشتراک در یک تراکنش BEGIN IMMEDIATE اتمیک است؛
  سقف کلی و سقف هر کاربر داخل همان تراکنش چک می‌شود (race-safe).
* کد غیرفعال/منقضی/تمام‌شده هرگز مصرف نمی‌شود.
* ساخت/تغییر کد فقط برای ادمین است و این‌جا با ``is_admin`` اجباری
  چک می‌شود، نه فقط با مخفی‌کردن دکمه در رابط کاربری.
* اطلاع‌رسانی ربات از همان صف ``crypto_notifications`` می‌رود تا
  پروسه‌ی ربات آن را تحویل دهد (پیام همگانی کد + تایید ردیم به کاربر).
"""

from __future__ import annotations

import re
import secrets
import sqlite3
import string
from datetime import datetime, timedelta, timezone

_DT_FMT = "%Y-%m-%d %H:%M:%S"
_DATE_FMT = "%Y-%m-%d"
_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-]{2,31}$")


class RedeemError(ValueError):
    """خطای اعتبارسنجی با پیام فارسی برای کاربر."""


def _now_dt(now=None):
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, timezone.utc)
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _fmt(dt):
    return _now_dt(dt).strftime(_DT_FMT)


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value), _DT_FMT).replace(
            tzinfo=timezone.utc)
    except (TypeError, ValueError):
        try:
            return datetime.strptime(str(value), _DATE_FMT).replace(
                tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None


def _connect(db_path, immediate=False):
    conn = sqlite3.connect(str(db_path), timeout=10,
                           isolation_level=None if immediate else "")
    conn.row_factory = sqlite3.Row
    if immediate:
        conn.execute("BEGIN IMMEDIATE")
    return conn


def normalize_code(code) -> str:
    """نرمال‌سازی کد: حروف بزرگ، ارقام فارسی/عربی به لاتین، حذف فاصله."""
    s = str(code or "").strip().upper()
    s = s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                                  "01234567890123456789"))
    s = re.sub(r"\s+", "-", s)
    return s


def _generate_code() -> str:
    chars = string.ascii_uppercase + string.digits
    part = lambda: "".join(secrets.choice(chars) for _ in range(4))
    return f"GIFT-{part()}-{part()}"


def ensure_redeem_tables(db_path) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS redeem_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                title TEXT,
                plan TEXT NOT NULL,
                duration_days INTEGER NOT NULL,
                max_uses INTEGER NOT NULL DEFAULT 1,
                used_count INTEGER NOT NULL DEFAULT 0,
                per_user_limit INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                show_in_bell INTEGER NOT NULL DEFAULT 1,
                announce_text TEXT,
                expires_at TEXT,
                created_by INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS redeem_redemptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                subscription_id INTEGER,
                redeemed_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_redeem_red_code_user
                ON redeem_redemptions(code_id, user_id);
            CREATE INDEX IF NOT EXISTS idx_redeem_red_user
                ON redeem_redemptions(user_id);
            """
        )
        cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(redeem_codes)")}
        if "cap_full_at" not in cols:
            conn.execute(
                "ALTER TABLE redeem_codes ADD COLUMN cap_full_at TEXT")
        conn.commit()


def purge_capped_codes(db_path, now=None) -> int:
    """حذف خودکار کدهایی که سقفشان ۱۲ ساعت پیش پر شده است.

    کدهای قدیمیِ بدون cap_full_at با updated_at سنجیده می‌شوند.
    خروجی: تعداد کد حذف‌شده. هرگز استثنا نمی‌اندازد.
    """
    try:
        ensure_redeem_tables(db_path)
        cutoff = _fmt(_now_dt(now) - timedelta(hours=12))
        with _connect(db_path) as conn:
            cur = conn.execute(
                "DELETE FROM redeem_codes WHERE used_count >= max_uses"
                " AND COALESCE(cap_full_at, updated_at, created_at) <= ?",
                (cutoff,))
            conn.commit()
            return int(cur.rowcount or 0)
    except Exception:
        return 0


def _row(r):
    if r is None:
        return None
    d = dict(r)
    d["is_active"] = bool(d.get("is_active"))
    d["show_in_bell"] = bool(d.get("show_in_bell"))
    d["remaining"] = max(0, int(d.get("max_uses") or 0)
                         - int(d.get("used_count") or 0))
    exp = _parse_dt(d.get("expires_at"))
    d["expired"] = bool(exp and exp <= _now_dt())
    return d


def _require_admin(is_admin):
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند کد ردیم را مدیریت کند.")


def _int_in(value, lo, hi, label):
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise RedeemError(f"{label} باید عدد باشد.")
    if isinstance(value, bool) or v < lo or v > hi:
        raise RedeemError(f"{label} باید بین {lo} و {hi} باشد.")
    return v


def create_code(db_path, *, created_by, is_admin, duration_days,
                max_uses=1, per_user_limit=1, plan=None, title=None,
                code=None, expires_in_days=None, expires_at=None,
                show_in_bell=True, announce_text=None, now=None):
    """ساخت کد ردیم توسط ادمین. کد خالی یعنی ساخت خودکار GIFT-XXXX-XXXX."""
    _require_admin(is_admin)
    duration_days = _int_in(duration_days, 1, 3650, "روزهای اشتراک")
    max_uses = _int_in(max_uses, 1, 100000, "سقف استفاده")
    per_user_limit = _int_in(per_user_limit, 1, 1000, "سقف هر کاربر")
    plan = (str(plan or "").strip() or f"اشتراک {duration_days} روزه")[:80]
    title = (str(title or "").strip() or "کد هدیه اشتراک")[:120]
    announce_text = (str(announce_text or "").strip() or None)
    if announce_text and len(announce_text) > 1000:
        raise RedeemError("متن اطلاع‌رسانی خیلی بلند است.")
    now_dt = _now_dt(now)
    exp = None
    if expires_at:
        exp = _parse_dt(expires_at)
        if exp is None:
            raise RedeemError("تاریخ انقضا معتبر نیست.")
    elif expires_in_days not in (None, "", 0):
        days = _int_in(expires_in_days, 1, 3650, "روزهای اعتبار کد")
        exp = now_dt + timedelta(days=days)
    if exp is not None and exp <= now_dt:
        raise RedeemError("تاریخ انقضا باید در آینده باشد.")
    ensure_redeem_tables(db_path)
    with _connect(db_path, immediate=True) as conn:
        try:
            if code:
                code = normalize_code(code)
                if not _CODE_RE.match(code):
                    raise RedeemError(
                        "کد باید ۳ تا ۳۲ نویسه‌ی حرف/عدد/خط تیره باشد.")
                if conn.execute("SELECT 1 FROM redeem_codes WHERE code=?",
                                (code,)).fetchone():
                    raise RedeemError("این کد قبلاً ساخته شده است.")
            else:
                code = None
                for _ in range(20):
                    cand = _generate_code()
                    if not conn.execute(
                            "SELECT 1 FROM redeem_codes WHERE code=?",
                            (cand,)).fetchone():
                        code = cand
                        break
                if not code:
                    raise RedeemError("ساخت کد یکتا انجام نشد؛ دوباره تلاش کن.")
            cur = conn.execute(
                "INSERT INTO redeem_codes (code, title, plan, duration_days,"
                " max_uses, used_count, per_user_limit, is_active,"
                " show_in_bell, announce_text, expires_at, created_by,"
                " created_at, updated_at) VALUES (?,?,?,?,?,0,?,1,?,?,?,?,?,?)",
                (code, title, plan, duration_days, max_uses, per_user_limit,
                 1 if show_in_bell else 0, announce_text,
                 _fmt(exp) if exp else None, created_by, _fmt(now_dt),
                 _fmt(now_dt)))
            row = conn.execute("SELECT * FROM redeem_codes WHERE id=?",
                               (cur.lastrowid,)).fetchone()
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return _row(row)


def list_codes(db_path, limit=100):
    purge_capped_codes(db_path)
    ensure_redeem_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM redeem_codes ORDER BY created_at DESC, id DESC"
            " LIMIT ?", (max(1, min(int(limit), 500)),)).fetchall()
    return [_row(r) for r in rows]


def get_code(db_path, code_id=None, code=None):
    ensure_redeem_tables(db_path)
    with _connect(db_path) as conn:
        if code_id is not None:
            row = conn.execute("SELECT * FROM redeem_codes WHERE id=?",
                               (int(code_id),)).fetchone()
        else:
            row = conn.execute("SELECT * FROM redeem_codes WHERE code=?",
                               (normalize_code(code),)).fetchone()
    return _row(row)


def _update(db_path, code_id, is_admin, fields, now=None):
    _require_admin(is_admin)
    ensure_redeem_tables(db_path)
    sets = ", ".join(f"{k}=?" for k in fields)
    with _connect(db_path) as conn:
        cur = conn.execute(
            f"UPDATE redeem_codes SET {sets}, updated_at=? WHERE id=?",
            (*fields.values(), _fmt(now), int(code_id)))
        conn.commit()
        if cur.rowcount == 0:
            raise RedeemError("کد ردیم پیدا نشد.")
    return get_code(db_path, code_id=code_id)


def set_active(db_path, code_id, active, *, is_admin):
    return _update(db_path, code_id, is_admin,
                   {"is_active": 1 if active else 0})


def toggle_code(db_path, code_id, *, is_admin):
    cur = get_code(db_path, code_id=code_id)
    if not cur:
        raise RedeemError("کد ردیم پیدا نشد.")
    return set_active(db_path, code_id, not cur["is_active"],
                      is_admin=is_admin)


def set_show_in_bell(db_path, code_id, show, *, is_admin):
    return _update(db_path, code_id, is_admin,
                   {"show_in_bell": 1 if show else 0})


def update_code(db_path, code_id, *, is_admin, title=None, plan=None,
                duration_days=None, max_uses=None, per_user_limit=None,
                announce_text=None, expires_in_days=None):
    fields = {}
    if title is not None:
        fields["title"] = str(title).strip()[:120] or "کد هدیه اشتراک"
    if plan is not None:
        fields["plan"] = str(plan).strip()[:80]
    if duration_days is not None:
        fields["duration_days"] = _int_in(duration_days, 1, 3650,
                                          "روزهای اشتراک")
    if max_uses is not None:
        fields["max_uses"] = _int_in(max_uses, 1, 100000, "سقف استفاده")
    if per_user_limit is not None:
        fields["per_user_limit"] = _int_in(per_user_limit, 1, 1000,
                                           "سقف هر کاربر")
    if announce_text is not None:
        fields["announce_text"] = str(announce_text).strip()[:1000] or None
    if expires_in_days is not None:
        if int(expires_in_days or 0) <= 0:
            fields["expires_at"] = None
        else:
            days = _int_in(expires_in_days, 1, 3650, "روزهای اعتبار کد")
            fields["expires_at"] = _fmt(_now_dt() + timedelta(days=days))
    if not fields:
        raise RedeemError("چیزی برای تغییر فرستاده نشد.")
    return _update(db_path, code_id, is_admin, fields)


def delete_code(db_path, code_id, *, is_admin):
    """حذف کد توسط ادمین — حتی کد استفاده‌شده؛ بعد از حذف کد برای
    هیچ کاربری کار نمی‌کند (اشتراک‌های فعال‌شده سر جایشان می‌مانند)."""
    _require_admin(is_admin)
    ensure_redeem_tables(db_path)
    with _connect(db_path, immediate=True) as conn:
        try:
            row = conn.execute(
                "SELECT used_count FROM redeem_codes WHERE id=?",
                (int(code_id),)).fetchone()
            if not row:
                raise RedeemError("کد ردیم پیدا نشد.")
            conn.execute("DELETE FROM redeem_codes WHERE id=?",
                         (int(code_id),))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return {"ok": True, "deleted": int(code_id)}


def available_codes(db_path, user_id, now=None):
    """کدهای قابل دیدن در زنگوله: فعال، منقضی‌نشده، ظرفیت‌دار،
    نمایش‌درزنگوله و هنوز برای این کاربر قابل استفاده."""
    purge_capped_codes(db_path, now=now)
    ensure_redeem_tables(db_path)
    now_dt = _now_dt(now)
    out = []
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM redeem_codes WHERE is_active=1 AND show_in_bell=1"
            " ORDER BY created_at DESC").fetchall()
        for r in rows:
            d = _row(r)
            if d["expired"]:
                continue
            agg = conn.execute(
                "SELECT COUNT(*), MAX(redeemed_at) FROM redeem_redemptions"
                " WHERE code_id=? AND user_id=?",
                (d["id"], int(user_id))).fetchone()
            mine = int(agg[0] or 0)
            d["my_uses"] = mine
            d["can_redeem"] = (mine < int(d["per_user_limit"])
                               and d["used_count"] < d["max_uses"])
            if d["can_redeem"]:
                out.append(d)
            elif mine:
                # بعد از استفاده، اعلان زنگوله فقط ۱ ساعت می‌ماند و
                # بعد از اعلان‌های مینی‌اپ گم می‌شود.
                last = _parse_dt(agg[1])
                if last and now_dt - last < timedelta(hours=1):
                    d["used_recently"] = True
                    out.append(d)
    return out


def announcement_text(item) -> str:
    lines = [
        "🔔🎁 **کد هدیه اشتراک CiaNet Self**",
        "",
        f"**{item.get('title') or 'کد هدیه اشتراک'}**",
    ]
    if item.get("announce_text"):
        lines += ["", str(item["announce_text"])]
    lines += [
        "",
        f"🎟 کد: `{item['code']}`",
        f"⭐ اشتراک: {item['plan']} ({item['duration_days']} روز)",
        f"👥 ظرفیت باقی‌مانده: {item.get('remaining', item['max_uses'])} نفر",
    ]
    if item.get("expires_at"):
        lines.append(f"⏳ اعتبار کد تا: {item['expires_at']} (UTC)")
    lines += [
        "",
        "از زنگوله‌ی بالای مینی‌اپ یا دکمه‌ی «🎁 کد هدیه» در ربات "
        "همین کد را وارد کن تا اشتراکت فعال شود.",
    ]
    return "\n".join(lines)


def queue_bot_announcement(db_path, code_id, *, actor_id, is_admin):
    """ارسال کد به همه‌ی کاربران از ربات (صف پیام همگانی موجود)."""
    _require_admin(is_admin)
    item = get_code(db_path, code_id=code_id)
    if not item:
        raise RedeemError("کد ردیم پیدا نشد.")
    if not item["is_active"]:
        raise RedeemError("کد غیرفعال است؛ اول فعالش کن بعد ارسال کن.")
    from cianet.crypto_payments import queue_broadcast
    return queue_broadcast(db_path, announcement_text(item),
                           actor_id=actor_id, is_admin=True)


def redeem(db_path, code, user_id, username=None, now=None):
    """مصرف کد و فعال/تمدید اشتراک — اتمیک در یک تراکنش.

    خروجی موفق: {ok, code, plan, duration_days, expire_date, remaining}
    شکست: {ok: False, error, message} و هیچ مصرفی ثبت نمی‌شود.
    """
    code = normalize_code(code)
    if not code or not _CODE_RE.match(code):
        return {"ok": False, "error": "invalid",
                "message": "این کد معتبر نیست."}
    ensure_redeem_tables(db_path)
    now_dt = _now_dt(now)
    with _connect(db_path, immediate=True) as conn:
        try:
            row = conn.execute("SELECT * FROM redeem_codes WHERE code=?",
                               (code,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "invalid",
                        "message": "این کد معتبر نیست."}
            item = _row(row)
            if not item["is_active"]:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "inactive",
                        "message": "این کد غیرفعال شده است."}
            if item["expired"]:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "expired",
                        "message": "مهلت این کد تمام شده است."}
            if item["used_count"] >= item["max_uses"]:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "used_up",
                        "message": "ظرفیت این کد تمام شده است."}
            mine = conn.execute(
                "SELECT COUNT(*) FROM redeem_redemptions"
                " WHERE code_id=? AND user_id=?",
                (item["id"], int(user_id))).fetchone()[0]
            if mine >= int(item["per_user_limit"]):
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "per_user_limit",
                        "message": "تو قبلاً از این کد استفاده کرده‌ای."}
            cur = conn.execute(
                "UPDATE redeem_codes SET used_count=used_count+1,"
                " updated_at=?, cap_full_at=CASE"
                " WHEN used_count+1 >= max_uses THEN ?"
                " ELSE cap_full_at END"
                " WHERE id=? AND is_active=1"
                " AND used_count < max_uses",
                (_fmt(now_dt), _fmt(now_dt), item["id"]))
            if cur.rowcount == 0:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "used_up",
                        "message": "ظرفیت این کد تمام شده است."}
            # کاربر را ثبت/به‌روز کن (بدون دست‌کاری مالکیت نمایندگی)
            existing = conn.execute(
                "SELECT user_id FROM users WHERE user_id=?",
                (int(user_id),)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE users SET username=COALESCE(?, username)"
                    " WHERE user_id=?", (username, int(user_id)))
            else:
                conn.execute(
                    "INSERT INTO users (user_id, username, first_name,"
                    " reseller_id, created_at) VALUES (?,?,NULL,NULL,?)",
                    (int(user_id), username, _fmt(now_dt)))
            # تمدید از روی انقضای فعلی (روزهای باقی‌مانده دور نمی‌ریزد)
            sub = conn.execute(
                "SELECT * FROM subscriptions WHERE user_id=?"
                " AND status='active' ORDER BY expire_date DESC LIMIT 1",
                (int(user_id),)).fetchone()
            base = now_dt
            if sub:
                exp = _parse_dt(sub["expire_date"])
                if exp and exp > now_dt:
                    base = exp
                conn.execute(
                    "UPDATE subscriptions SET status='superseded'"
                    " WHERE id=? AND status='active'", (sub["id"],))
            expire_str = (base + timedelta(
                days=int(item["duration_days"]))).strftime(_DATE_FMT)
            cur = conn.execute(
                "INSERT INTO subscriptions (user_id, plan, start_date,"
                " expire_date, status, license_id, selfbot_tag, created_at)"
                " VALUES (?,?,?,?, 'active', NULL, NULL, ?)",
                (int(user_id), item["plan"], now_dt.strftime(_DATE_FMT),
                 expire_str, _fmt(now_dt)))
            sub_id = cur.lastrowid
            conn.execute(
                "INSERT INTO redeem_redemptions (code_id, user_id,"
                " subscription_id, redeemed_at) VALUES (?,?,?,?)",
                (item["id"], int(user_id), sub_id, _fmt(now_dt)))
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
    return {"ok": True, "code": code, "plan": item["plan"],
            "duration_days": int(item["duration_days"]),
            "expire_date": expire_str, "subscription_id": sub_id,
            "remaining": max(0, item["max_uses"] - item["used_count"] - 1),
            "message": (f"🎉 اشتراک «{item['plan']}» به مدت "
                        f"{item['duration_days']} روز فعال شد؛ "
                        f"تا {expire_str}.")}


def user_history(db_path, user_id, limit=50):
    ensure_redeem_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT r.id, r.redeemed_at, c.code, c.title, c.plan,"
            " c.duration_days FROM redeem_redemptions r"
            " JOIN redeem_codes c ON c.id=r.code_id"
            " WHERE r.user_id=? ORDER BY r.id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit), 200)))).fetchall()
    return [dict(r) for r in rows]


def code_redemptions(db_path, code_id, limit=100):
    ensure_redeem_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM redeem_redemptions WHERE code_id=?"
            " ORDER BY id DESC LIMIT ?",
            (int(code_id), max(1, min(int(limit), 500)))).fetchall()
    return [dict(r) for r in rows]


def stats(db_path):
    ensure_redeem_tables(db_path)
    with _connect(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM redeem_codes").fetchone()[0]
        active = conn.execute(
            "SELECT COUNT(*) FROM redeem_codes WHERE is_active=1"
        ).fetchone()[0]
        used = conn.execute(
            "SELECT COALESCE(SUM(used_count),0) FROM redeem_codes"
        ).fetchone()[0]
    return {"codes": int(total), "active_codes": int(active),
            "total_redemptions": int(used)}


__all__ = [
    "RedeemError", "normalize_code", "ensure_redeem_tables", "create_code",
    "list_codes", "get_code", "set_active", "toggle_code",
    "set_show_in_bell", "update_code", "delete_code", "available_codes",
    "announcement_text", "queue_bot_announcement", "redeem",
    "purge_capped_codes",
    "user_history", "code_redemptions", "stats",
]
