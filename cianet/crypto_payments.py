# -*- coding: utf-8 -*-
"""Crypto-only subscription payments (CiaNet Self ᵛ¹ˑ³).

Pure-stdlib module operating on the shared SaaS SQLite DB.  It owns:

* admin receive-only USDT wallets (TRC20 / BEP20 / TON) — an address and
  a network only.  Private keys / seed phrases are never asked for,
  accepted, or stored; inputs that look like them are rejected.
* crypto invoices with an exact unique amount (unique decimal suffix),
  expiry, and states pending/paid/expired/cancelled.  A tx hash can be
  used for exactly one invoice (DB unique index + in-transaction check,
  also against the legacy ``orders.txid``).
* public chain polling (no API keys): TronGrid (TRC20), BSC public
  JSON-RPC ``eth_getLogs`` (BEP20), tonapi.io (TON jetton history).
  Rate limits (HTTP 429) raise :class:`RateLimited` so callers back off
  instead of hammering the provider.
* admin pricing for every priced item (subscription plans, the
  dedicated/reseller bot, group-subscription discount) in the same DB
  the bot and the Mini App share, so a price change applies to the next
  invoice immediately, with no restart and no source change.  Existing
  orders/invoices keep the amounts they were created with.

Subscription activation happens inside the same BEGIN IMMEDIATE
transaction that marks the invoice paid, and user+admin notifications
are queued in that transaction (``crypto_notifications``) for the bot
process to deliver.  Nothing here imports cianet.core / Telethon /
FastAPI, so it is unit-testable with a temp DB and stubbed chain APIs.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

NETWORKS = ("TRC20", "BEP20", "TON")
NETWORK_LABELS_FA = {
    "TRC20": "تتر TRC20 (ترون)",
    "BEP20": "تتر BEP20 (BNB Smart Chain)",
    "TON": "تتر TON (تون)",
}
# Official USDT contracts / jetton master per network.  Symbol alone is
# forgeable, so transfers must come from exactly these contracts.
USDT_CONTRACTS = {
    "TRC20": "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t",
    "BEP20": "0x55d398326f99059ff775485246999027b3197955",
    "TON": "EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs",
}
USDT_DECIMALS = {"TRC20": 6, "BEP20": 18, "TON": 6}

INVOICE_PENDING = "pending"
INVOICE_PAID = "paid"
INVOICE_EXPIRED = "expired"
INVOICE_CANCELLED = "cancelled"
DEFAULT_EXPIRY_MINUTES = 60

_DT_FMT = "%Y-%m-%d %H:%M:%S"
_DATE_FMT = "%Y-%m-%d"
DEDICATED_PLAN = "ربات اختصاصی"
GROUP_PLAN_PREFIX = "👥 گروهی"


class RateLimited(Exception):
    """Chain API answered 429 — caller must back off, not retry hard."""


class CryptoError(ValueError):
    """User-facing validation error (Persian message)."""


# ─── small helpers ────────────────────────────────────────────────────

def _now_dt(now=None):
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, timezone.utc)
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _fmt(dt):
    return _now_dt(dt).strftime(_DT_FMT)


def _parse_dt(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return _now_dt(value)
    try:
        return datetime.strptime(str(value), _DT_FMT).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _connect(db_path, immediate=False):
    conn = sqlite3.connect(str(db_path), timeout=10,
                           isolation_level=None if immediate else "")
    conn.row_factory = sqlite3.Row
    if immediate:
        conn.execute("BEGIN IMMEDIATE")
    return conn


def _dec(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _amount_str(value):
    """Canonical exact amount string, 4 decimal places (suffix space)."""
    d = _dec(value)
    if d is None:
        return None
    return format(d.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), "f")


def normalize_network(network):
    n = str(network or "").strip().upper()
    aliases = {"TRON": "TRC20", "TRC-20": "TRC20", "BSC": "BEP20",
               "BEP-20": "BEP20", "BNB": "BEP20", "TONCOIN": "TON"}
    n = aliases.get(n, n)
    return n if n in NETWORKS else None


# ─── address validation (receive-only; never keys/seeds) ─────────────

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58decode(text):
    n = 0
    for ch in text:
        if ch not in _B58:
            return None
        n = n * 58 + _B58.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + raw


def _valid_trc20(address):
    if not re.fullmatch(r"T[1-9A-HJ-NP-Za-km-z]{33}", address or ""):
        return False
    raw = _b58decode(address)
    if raw is None or len(raw) != 25 or raw[0] != 0x41:
        return False
    payload, checksum = raw[:21], raw[21:]
    digest = hashlib.sha256(hashlib.sha256(payload).digest()).digest()
    return digest[:4] == checksum


def _valid_bep20(address):
    return bool(re.fullmatch(r"0x[0-9a-fA-F]{40}", address or ""))


def _ton_account_key(address):
    """Canonical (workchain, hash-bytes) for a TON address, or None.

    Accepts friendly form (48-char base64url, EQ…/UQ…/kQ…/0Q…) and raw
    form (``0:<64 hex>`` / ``-1:<64 hex>``) so the same wallet matches
    however the chain API spells it."""
    a = (address or "").strip()
    m = re.fullmatch(r"(-?\d+):([0-9a-fA-F]{64})", a)
    if m:
        return (int(m.group(1)), bytes.fromhex(m.group(2)))
    if len(a) != 48 or not re.fullmatch(r"[A-Za-z0-9_\-]+", a):
        return None
    try:
        raw = base64.urlsafe_b64decode(a + "=" * (-len(a) % 4))
    except Exception:
        return None
    if len(raw) != 36:
        return None
    # friendly: tag byte (0x11 bounceable / 0x51 non-bounceable, ±0x80
    # testnet), workchain byte, 32-byte hash, 2-byte CRC16.
    if raw[0] & 0x7F not in (0x11, 0x51):
        return None
    crc = 0
    for byte in raw[:34]:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    if crc != int.from_bytes(raw[34:], "big"):
        return None
    wc = raw[1] if raw[1] < 128 else raw[1] - 256
    return (wc, raw[2:34])


def validate_address(network, address):
    """True only for a well-formed receive address on that network."""
    network = normalize_network(network)
    address = (address or "").strip()
    if not network or not address or " " in address:
        return False
    # A bare 64-hex string / long word list is a private key or seed
    # phrase, never an address we accept (raw TON has the ``0:`` prefix).
    if re.fullmatch(r"[0-9a-fA-F]{64}", address):
        return False
    if network == "TRC20":
        return _valid_trc20(address)
    if network == "BEP20":
        return _valid_bep20(address)
    return _ton_account_key(address) is not None


def addresses_equal(network, a, b):
    network = normalize_network(network)
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return False
    if network == "TON":
        ka, kb = _ton_account_key(a), _ton_account_key(b)
        return ka is not None and ka == kb
    if network == "BEP20":
        return a.lower() == b.lower()
    return a == b


# ─── schema ───────────────────────────────────────────────────────────

def ensure_crypto_tables(db_path):
    """Create crypto tables + pricing.price_usdt if missing. Idempotent.

    Also migrates the legacy single ``usdt_wallet`` setting (TRC20) into
    crypto_wallets once, so an existing deployment keeps receiving."""
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS crypto_wallets (
                network TEXT PRIMARY KEY,
                address TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                updated_by INTEGER,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS crypto_invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_no TEXT UNIQUE,
                user_id INTEGER NOT NULL,
                plan TEXT NOT NULL,
                duration_days INTEGER NOT NULL DEFAULT 30,
                network TEXT NOT NULL,
                wallet_address TEXT NOT NULL,
                base_amount_usdt TEXT NOT NULL,
                amount_usdt TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','paid','expired','cancelled')),
                tx_hash TEXT,
                order_id INTEGER,
                confirmed_by TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                paid_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_crypto_inv_user
                ON crypto_invoices(user_id, status);
            CREATE INDEX IF NOT EXISTS idx_crypto_inv_pending
                ON crypto_invoices(status, network, wallet_address);
            CREATE TABLE IF NOT EXISTS crypto_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_id INTEGER,
                recipient_role TEXT NOT NULL,
                recipient_id INTEGER,
                text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                created_at TEXT NOT NULL,
                sent_at TEXT,
                formats TEXT,
                photo_path TEXT,
                photo_mime TEXT
            );
            """
        )
        try:
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_crypto_inv_tx_unique "
                "ON crypto_invoices(tx_hash) WHERE tx_hash IS NOT NULL")
        except sqlite3.IntegrityError:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_crypto_inv_tx "
                "ON crypto_invoices(tx_hash)")
        # پیام همگانی قالب‌دار/عکس‌دار (ᵛ¹ˑ³): ستون‌های جدید روی DB قدیمی،
        # idempotent — formats JSON list، photo_path مسیر نسبی زیر DATA_DIR.
        _ncols = {r[1] for r in conn.execute(
            "PRAGMA table_info(crypto_notifications)")}
        for _col in ("formats", "photo_path", "photo_mime"):
            if _col not in _ncols:
                conn.execute(
                    f"ALTER TABLE crypto_notifications ADD COLUMN {_col} TEXT")
        # pricing.price_usdt (admin-set USDT price; NULL = convert toman)
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "pricing" in tables:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(pricing)")}
            if "price_usdt" not in cols:
                conn.execute("ALTER TABLE pricing ADD COLUMN price_usdt TEXT")
        # legacy TRC20 wallet migration (only when no TRC20 row exists)
        if "settings" in tables:
            row = conn.execute(
                "SELECT value FROM settings WHERE key='usdt_wallet'").fetchone()
            legacy = (row[0] or "").strip() if row else ""
            if legacy and validate_address("TRC20", legacy):
                conn.execute(
                    "INSERT OR IGNORE INTO crypto_wallets "
                    "(network, address, enabled, updated_by, updated_at) "
                    "VALUES ('TRC20', ?, 1, NULL, ?)", (legacy, _fmt(None)))
        conn.commit()


def _table_exists(conn, name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone() is not None


def _setting(conn, key, default=None):
    if not _table_exists(conn, "settings"):
        return default
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def _set_setting(conn, key, value):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


# ─── admin wallets ────────────────────────────────────────────────────

def list_wallets(db_path, only_enabled=False):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM crypto_wallets ORDER BY network").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["label_fa"] = NETWORK_LABELS_FA.get(d["network"], d["network"])
        if only_enabled and not d["enabled"]:
            continue
        out.append(d)
    return out


def get_wallet(db_path, network):
    network = normalize_network(network)
    if not network:
        return None
    for w in list_wallets(db_path):
        if w["network"] == network:
            return w
    return None


def set_wallet(db_path, network, address, actor_id=None, is_admin=False,
               enabled=True):
    """Admin-only: set/replace the receive address for one network."""
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند کیف پول پرداخت را تنظیم کند.")
    network = normalize_network(network)
    if not network:
        raise CryptoError("شبکه نامعتبر است — TRC20، BEP20 یا TON.")
    address = (address or "").strip()
    if not validate_address(network, address):
        raise CryptoError(
            "آدرس کیف پول برای شبکه %s معتبر نیست. فقط آدرس دریافت "
            "(receive) را وارد کن — هرگز کلید خصوصی یا عبارت بازیابی "
            "(seed) را وارد نکن؛ سیستم آن‌ها را نمی‌خواهد و ذخیره نمی‌کند."
            % network)
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO crypto_wallets (network, address, enabled, "
            "updated_by, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(network) DO UPDATE SET address=excluded.address, "
            "enabled=excluded.enabled, updated_by=excluded.updated_by, "
            "updated_at=excluded.updated_at",
            (network, address, 1 if enabled else 0, actor_id, _fmt(None)))
        if network == "TRC20":
            # keep the legacy setting in sync for old readers/history
            _set_setting(conn, "usdt_wallet", address)
        conn.commit()
    return get_wallet(db_path, network)


def delete_wallet(db_path, network, actor_id=None, is_admin=False):
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند کیف پول پرداخت را حذف کند.")
    network = normalize_network(network)
    if not network:
        raise CryptoError("شبکه نامعتبر است.")
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM crypto_wallets WHERE network=?", (network,))
        conn.commit()
        return cur.rowcount > 0


# ─── admin pricing (every priced item, one shared DB state) ──────────

def _group_discount(conn):
    try:
        return max(0, min(50, int(_setting(conn, "group_sub_discount_percent", "15"))))
    except (TypeError, ValueError):
        return 15


def list_priced_items(db_path):
    """Every priced item in the product, for bot + Mini App admin UI.

    Subscription plans (pricing table, incl. derived group plans marked
    ``derived``), the dedicated/reseller bot price, and the group
    discount percent that prices group plans.  There are no wallet
    charge packages / paid add-ons in the product besides these; wallet
    balance itself is history, not a purchasable package."""
    ensure_crypto_tables(db_path)
    items = []
    with _connect(db_path) as conn:
        if _table_exists(conn, "pricing"):
            for r in conn.execute("SELECT * FROM pricing ORDER BY plan"):
                d = dict(r)
                items.append({
                    "key": "plan:" + d["plan"],
                    "kind": "plan",
                    "plan": d["plan"],
                    "label_fa": d["plan"],
                    "price_toman": int(d["price_toman"]),
                    "price_usdt": d.get("price_usdt"),
                    "duration_days": int(d["duration_days"]),
                    "derived": str(d["plan"]).startswith(GROUP_PLAN_PREFIX),
                })
        try:
            ded_toman = int(_setting(conn, "dedicated_bot_price", "2000000"))
        except (TypeError, ValueError):
            ded_toman = 2000000
        items.append({
            "key": "dedicated_bot",
            "kind": "dedicated_bot",
            "plan": DEDICATED_PLAN,
            "label_fa": "ربات اختصاصی (نمایندگی)",
            "price_toman": ded_toman,
            "price_usdt": _setting(conn, "dedicated_bot_price_usdt"),
            "duration_days": 0,
            "derived": False,
        })
        items.append({
            "key": "group_discount_percent",
            "kind": "percent",
            "plan": None,
            "label_fa": "درصد تخفیف اشتراک دسته‌جمعی",
            "price_toman": None,
            "price_usdt": None,
            "percent": _group_discount(conn),
            "duration_days": None,
            "derived": False,
        })
    return items


def _validate_usdt_price(value):
    if value is None or str(value).strip() == "":
        return None
    d = _dec(str(value).strip().replace(",", ""))
    if d is None or d <= 0 or d > Decimal("1000000"):
        raise CryptoError("قیمت USDT باید عددی بزرگ‌تر از صفر باشد.")
    if -d.as_tuple().exponent > 4:
        raise CryptoError("قیمت USDT حداکثر ۴ رقم اعشار می‌تواند داشته باشد.")
    return format(d.quantize(Decimal("0.0001")), "f")


def set_price(db_path, key, price_toman=None, price_usdt=None,
              duration_days=None, percent=None, actor_id=None,
              is_admin=False):
    """Admin-only price change. Applies to NEW invoices immediately;
    existing orders/invoices/history are never rewritten."""
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند قیمت‌ها را تغییر دهد.")
    ensure_crypto_tables(db_path)
    usdt = _validate_usdt_price(price_usdt) if price_usdt is not None else None
    clear_usdt = price_usdt is not None and str(price_usdt).strip() == ""
    with _connect(db_path, immediate=True) as conn:
        try:
            if key == "dedicated_bot":
                if price_toman is not None:
                    if int(price_toman) <= 0:
                        raise CryptoError("قیمت تومان باید بزرگ‌تر از صفر باشد.")
                    _set_setting(conn, "dedicated_bot_price", int(price_toman))
                if price_usdt is not None:
                    _set_setting(conn, "dedicated_bot_price_usdt", usdt or "")
            elif key == "group_discount_percent":
                val = percent if percent is not None else price_toman
                if val is None or not (0 <= int(val) <= 50):
                    raise CryptoError("درصد تخفیف دسته‌جمعی باید بین ۰ تا ۵۰ باشد.")
                _set_setting(conn, "group_sub_discount_percent", int(val))
            elif isinstance(key, str) and key.startswith("plan:"):
                plan = key[5:]
                row = conn.execute(
                    "SELECT * FROM pricing WHERE plan=?", (plan,)).fetchone()
                if row is None:
                    if price_toman is None or duration_days is None:
                        raise CryptoError("پلن پیدا نشد.")
                    conn.execute(
                        "INSERT INTO pricing (plan, price_toman, "
                        "duration_days, price_usdt) VALUES (?, ?, ?, ?)",
                        (plan, int(price_toman), int(duration_days), usdt))
                else:
                    new_toman = int(price_toman) if price_toman is not None \
                        else int(row["price_toman"])
                    new_days = int(duration_days) if duration_days is not None \
                        else int(row["duration_days"])
                    if new_toman <= 0 or not (1 <= new_days <= 3650):
                        raise CryptoError("قیمت/مدت پلن نامعتبر است.")
                    new_usdt = (None if clear_usdt else usdt) \
                        if price_usdt is not None else row["price_usdt"]
                    conn.execute(
                        "UPDATE pricing SET price_toman=?, duration_days=?, "
                        "price_usdt=? WHERE plan=?",
                        (new_toman, new_days, new_usdt, plan))
            else:
                raise CryptoError("آیتم قیمت‌گذاری نامعتبر است.")
            if _table_exists(conn, "logs"):
                conn.execute(
                    "INSERT INTO logs (actor_id, action, details, created_at) "
                    "VALUES (?, 'set_price', ?, ?)",
                    (actor_id, "key=%s toman=%s usdt=%s days=%s" % (
                        key, price_toman, price_usdt, duration_days), _fmt(None)))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    for item in list_priced_items(db_path):
        if item["key"] == key:
            return item
    return {"key": key}


def plan_base_usdt(db_path, plan, converted_usdt=None):
    """Base USDT for a new invoice: admin USDT price if set, else the
    caller-converted toman equivalent.  Dedicated bot included."""
    for item in list_priced_items(db_path):
        if item["plan"] == plan and item.get("price_usdt"):
            return Decimal(str(item["price_usdt"]))
    d = _dec(converted_usdt)
    return d if d is not None and d > 0 else None


# ─── invoices ─────────────────────────────────────────────────────────

def _invoice_dict(row):
    d = dict(row)
    d["network_label_fa"] = NETWORK_LABELS_FA.get(d["network"], d["network"])
    return d


def get_invoice(db_path, invoice_id):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM crypto_invoices WHERE id=?",
                           (int(invoice_id),)).fetchone()
    return _invoice_dict(row) if row else None


def list_invoices(db_path, user_id=None, status=None, limit=50):
    ensure_crypto_tables(db_path)
    q = "SELECT * FROM crypto_invoices WHERE 1=1"
    args = []
    if user_id is not None:
        q += " AND user_id=?"
        args.append(int(user_id))
    if status:
        q += " AND status=?"
        args.append(status)
    q += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(int(limit), 200)))
    with _connect(db_path) as conn:
        return [_invoice_dict(r) for r in conn.execute(q, args)]


def expire_stale_invoices(db_path, now=None):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE crypto_invoices SET status='expired' "
            "WHERE status='pending' AND expires_at < ?", (_fmt(now),))
        conn.commit()
        return cur.rowcount


def create_invoice(db_path, user_id, plan, network, base_amount_usdt,
                   duration_days=30, order_id=None,
                   expires_minutes=DEFAULT_EXPIRY_MINUTES, now=None):
    """Create (or reuse a still-valid identical) crypto invoice.

    The payable amount is base + a unique 0.0001-step suffix that no
    other pending invoice on the same network+wallet uses, so an exact
    incoming transfer identifies exactly one invoice."""
    network = normalize_network(network)
    if not network:
        raise CryptoError("شبکه نامعتبر است — TRC20، BEP20 یا TON.")
    base = _dec(base_amount_usdt)
    if base is None or base <= 0:
        raise CryptoError("مبلغ فاکتور نامعتبر است.")
    base = base.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    wallet = get_wallet(db_path, network)
    if not wallet or not wallet["enabled"]:
        raise CryptoError(
            "کیف پول تتر شبکه %s هنوز توسط ادمین تنظیم نشده است." % network)
    now_dt = _now_dt(now)
    expire_stale_invoices(db_path, now_dt)
    with _connect(db_path, immediate=True) as conn:
        try:
            # Reuse only an identical still-pending invoice (same price);
            # after an admin price change the base differs, so a fresh
            # invoice with the new price is created.
            row = conn.execute(
                "SELECT * FROM crypto_invoices WHERE user_id=? AND plan=? "
                "AND network=? AND wallet_address=? AND base_amount_usdt=? "
                "AND status='pending' AND expires_at > ? "
                "AND (order_id IS ? OR order_id=?) ORDER BY id DESC LIMIT 1",
                (int(user_id), plan, network, wallet["address"],
                 _amount_str(base), _fmt(now_dt), order_id, order_id)).fetchone()
            if row is not None:
                conn.execute("COMMIT")
                return _invoice_dict(row)
            used = {r[0] for r in conn.execute(
                "SELECT amount_usdt FROM crypto_invoices WHERE status='pending' "
                "AND network=? AND wallet_address=?",
                (network, wallet["address"]))}
            amount = None
            start = secrets.randbelow(9999) + 1
            for i in range(9999):
                suffix = Decimal(((start + i - 1) % 9999) + 1) / Decimal(10000)
                candidate = _amount_str(base + suffix)
                if candidate not in used:
                    amount = candidate
                    break
            if amount is None:
                raise CryptoError("ظرفیت فاکتورهای هم‌زمان این شبکه پر است؛ کمی بعد تلاش کن.")
            expires_at = now_dt + timedelta(minutes=int(expires_minutes))
            cur = conn.execute(
                "INSERT INTO crypto_invoices (user_id, plan, duration_days, "
                "network, wallet_address, base_amount_usdt, amount_usdt, "
                "status, order_id, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                (int(user_id), plan, int(duration_days), network,
                 wallet["address"], _amount_str(base), amount, order_id,
                 _fmt(now_dt), _fmt(expires_at)))
            inv_id = cur.lastrowid
            conn.execute(
                "UPDATE crypto_invoices SET invoice_no=? WHERE id=?",
                ("CRY-%05d" % inv_id, inv_id))
            row = conn.execute("SELECT * FROM crypto_invoices WHERE id=?",
                               (inv_id,)).fetchone()
            conn.execute("COMMIT")
            return _invoice_dict(row)
        except Exception:
            conn.execute("ROLLBACK")
            raise


def cancel_invoice(db_path, invoice_id, user_id=None, is_admin=False):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        if is_admin:
            cur = conn.execute(
                "UPDATE crypto_invoices SET status='cancelled' "
                "WHERE id=? AND status='pending'", (int(invoice_id),))
        else:
            cur = conn.execute(
                "UPDATE crypto_invoices SET status='cancelled' "
                "WHERE id=? AND status='pending' AND user_id=?",
                (int(invoice_id), int(user_id)))
        conn.commit()
        return cur.rowcount > 0


def _queue_notifications(conn, invoice, admin_id=None, manual=False):
    plan = invoice["plan"]
    user_text = (
        "✅ پرداخت کریپتویی شما تایید شد و اشتراک «%s» فعال شد!\n"
        "🧾 فاکتور: %s\n💵 مبلغ: %s USDT (%s)"
        % (plan, invoice["invoice_no"], invoice["amount_usdt"], invoice["network"]))
    if int(invoice["duration_days"] or 0) <= 0:
        user_text = (
            "✅ پرداخت کریپتویی شما تایید شد!\n🧾 فاکتور: %s\n"
            "💵 مبلغ: %s USDT (%s)"
            % (invoice["invoice_no"], invoice["amount_usdt"], invoice["network"]))
    admin_text = (
        "💵 پرداخت کریپتویی %s\nکاربر: `%s`\nپلن: %s\nمبلغ: %s USDT (%s)\n"
        "🧾 فاکتور: %s%s"
        % ("دستی تایید شد" if manual else "خودکار تایید شد",
           invoice["user_id"], plan, invoice["amount_usdt"],
           invoice["network"], invoice["invoice_no"],
           ("\nهش: `%s`" % invoice["tx_hash"]) if invoice.get("tx_hash") else ""))
    conn.execute(
        "INSERT INTO crypto_notifications (invoice_id, recipient_role, "
        "recipient_id, text, status, created_at) VALUES (?, 'user', ?, ?, "
        "'queued', ?)", (invoice["id"], invoice["user_id"], user_text, _fmt(None)))
    conn.execute(
        "INSERT INTO crypto_notifications (invoice_id, recipient_role, "
        "recipient_id, text, status, created_at) VALUES (?, 'admin', ?, ?, "
        "'queued', ?)", (invoice["id"], admin_id, admin_text, _fmt(None)))


def confirm_invoice(db_path, invoice_id, tx_hash=None, confirmed_by="auto",
                    admin_id=None, is_admin=False, now=None):
    """Mark paid + activate subscription atomically; queue notifications.

    Manual confirmation (``confirmed_by='manual'``) requires is_admin.
    Returns {ok, invoice, plan, duration_days, user_id, order_id} or
    {ok: False, error: replay|invalid|expired|forbidden}."""
    if confirmed_by == "manual" and not is_admin:
        return {"ok": False, "error": "forbidden"}
    ensure_crypto_tables(db_path)
    tx = (tx_hash or "").strip().lower() or None
    now_dt = _now_dt(now)
    with _connect(db_path, immediate=True) as conn:
        try:
            if tx:
                used = conn.execute(
                    "SELECT id FROM crypto_invoices WHERE tx_hash=? "
                    "AND status='paid' LIMIT 1", (tx,)).fetchone()
                if used is None and _table_exists(conn, "orders"):
                    used = conn.execute(
                        "SELECT id FROM orders WHERE lower(txid)=? "
                        "AND status='paid' LIMIT 1", (tx,)).fetchone()
                if used is not None:
                    conn.execute("ROLLBACK")
                    return {"ok": False, "error": "replay"}
            row = conn.execute("SELECT * FROM crypto_invoices WHERE id=?",
                               (int(invoice_id),)).fetchone()
            if row is None or row["status"] != INVOICE_PENDING:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "invalid"}
            invoice = dict(row)
            if confirmed_by != "manual" and _parse_dt(invoice["expires_at"]) < now_dt:
                conn.execute(
                    "UPDATE crypto_invoices SET status='expired' WHERE id=?",
                    (invoice["id"],))
                conn.execute("COMMIT")
                return {"ok": False, "error": "expired"}
            try:
                cur = conn.execute(
                    "UPDATE crypto_invoices SET status='paid', tx_hash=?, "
                    "confirmed_by=?, paid_at=? WHERE id=? AND status='pending'",
                    (tx, confirmed_by, _fmt(now_dt), invoice["id"]))
            except sqlite3.IntegrityError:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "replay"}
            if cur.rowcount == 0:
                conn.execute("ROLLBACK")
                return {"ok": False, "error": "invalid"}
            invoice.update(status="paid", tx_hash=tx, confirmed_by=confirmed_by)
            # linked legacy order -> paid (finance history stays coherent)
            if invoice.get("order_id") and _table_exists(conn, "orders"):
                conn.execute(
                    "UPDATE orders SET status='paid', pay_method=?, txid=?, "
                    "paid_at=? WHERE id=? AND status='pending'",
                    ("crypto_" + invoice["network"].lower(), tx,
                     _fmt(now_dt), invoice["order_id"]))
            duration = int(invoice["duration_days"] or 0)
            if duration > 0 and _table_exists(conn, "subscriptions"):
                existing = conn.execute(
                    "SELECT * FROM subscriptions WHERE user_id=? AND "
                    "status='active' ORDER BY expire_date DESC LIMIT 1",
                    (invoice["user_id"],)).fetchone()
                base_dt = now_dt
                if existing is not None:
                    try:
                        exp = datetime.strptime(
                            existing["expire_date"], _DATE_FMT).replace(
                                tzinfo=timezone.utc)
                        if exp > now_dt:
                            base_dt = exp
                    except (TypeError, ValueError):
                        pass
                    conn.execute(
                        "UPDATE subscriptions SET status='superseded' "
                        "WHERE id=?", (existing["id"],))
                conn.execute(
                    "INSERT INTO subscriptions (user_id, plan, start_date, "
                    "expire_date, status, license_id, selfbot_tag, created_at) "
                    "VALUES (?, ?, ?, ?, 'active', NULL, NULL, ?)",
                    (invoice["user_id"], invoice["plan"],
                     now_dt.strftime(_DATE_FMT),
                     (base_dt + timedelta(days=duration)).strftime(_DATE_FMT),
                     _fmt(now_dt)))
            _queue_notifications(conn, invoice, admin_id=admin_id,
                                 manual=(confirmed_by == "manual"))
            if _table_exists(conn, "logs"):
                conn.execute(
                    "INSERT INTO logs (actor_id, action, details, created_at) "
                    "VALUES (?, 'crypto_invoice_paid', ?, ?)",
                    (admin_id or invoice["user_id"],
                     "invoice=%s plan=%s amount=%s %s by=%s" % (
                         invoice["invoice_no"], invoice["plan"],
                         invoice["amount_usdt"], invoice["network"],
                         confirmed_by), _fmt(now_dt)))
            conn.execute("COMMIT")
            return {"ok": True, "invoice": invoice,
                    "plan": invoice["plan"], "duration_days": duration,
                    "user_id": invoice["user_id"],
                    "order_id": invoice.get("order_id")}
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise


def match_transfer(db_path, transfer, admin_id=None, now=None):
    """Match one incoming transfer {network,address,amount,tx_hash,
    timestamp} to a pending invoice by exact amount+address+network."""
    network = normalize_network(transfer.get("network"))
    amount = _amount_str(transfer.get("amount"))
    address = transfer.get("address") or transfer.get("to") or ""
    if not network or amount is None or not transfer.get("tx_hash"):
        return {"ok": False, "error": "invalid_transfer"}
    now_dt = _now_dt(now)
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM crypto_invoices WHERE status='pending' "
            "AND network=? AND amount_usdt=?", (network, amount)).fetchall()
    for row in rows:
        inv = dict(row)
        if not addresses_equal(network, inv["wallet_address"], address):
            continue
        expires = _parse_dt(inv["expires_at"])
        tx_dt = _parse_dt(transfer.get("timestamp")) \
            if transfer.get("timestamp") else None
        if expires and expires < now_dt and not (tx_dt and tx_dt <= expires):
            expire_stale_invoices(db_path, now_dt)
            return {"ok": False, "error": "expired", "invoice_id": inv["id"]}
        # Paid in time but detected late: confirm as of the transfer time.
        confirm_now = tx_dt if (tx_dt and expires and tx_dt <= expires
                                and expires < now_dt) else now_dt
        return confirm_invoice(db_path, inv["id"],
                               tx_hash=transfer["tx_hash"],
                               confirmed_by="auto", admin_id=admin_id,
                               now=confirm_now)
    return {"ok": False, "error": "no_match"}


def pending_notifications(db_path, limit=50):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM crypto_notifications WHERE status='queued' "
            "ORDER BY id LIMIT ?", (max(1, min(int(limit), 200)),))]


def _broadcast_payload(row):
    """ردیف broadcast → قرارداد مینی‌اپ: formats لیست، has_photo/photo_url."""
    from cianet.broadcast_format import parse_formats
    d = dict(row)
    has_photo = bool(d.get("photo_path"))
    return {
        "id": d["id"], "text": d.get("text") or "",
        "formats": parse_formats(d.get("formats")),
        "has_photo": has_photo,
        "photo_url": (f"/api/miniapp/broadcasts/{d['id']}/photo"
                      if has_photo else None),
        "photo_path": d.get("photo_path"),
        "photo_mime": d.get("photo_mime"),
        "status": d.get("status"), "created_at": d.get("created_at"),
        "sent_at": d.get("sent_at"),
    }


def queue_broadcast(db_path, text, actor_id=None, is_admin=False,
                    formats=None, photo_path=None, photo_mime=None,
                    status="queued"):
    """Queue an admin broadcast; the bot process delivers it to all users.

    formats: زیرمجموعه‌ی quote/spoiler/italic/bold/underline/
    strikethrough/monospace (هر کدام مستقل). photo_path مسیر نسبی زیر
    DATA_DIR (broadcast_photos/…) است؛ با عکس، متن کپشن است (حداکثر
    ۱۰۲۴) و می‌تواند خالی باشد. status='sent' برای پیامی که ربات
    خودش همین حالا فرستاده تا در اعلان‌ها/تاریخچه‌ی مینی‌اپ هم بیاید.
    """
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند پیام همگانی بفرستد.")
    from cianet.broadcast_format import (
        CAPTION_MAX, TEXT_MAX, dump_formats, normalize_formats)
    try:
        fmt_list = normalize_formats(formats)
    except ValueError as e:
        raise CryptoError(str(e))
    text = (text or "").strip()
    photo_path = (photo_path or "").strip() or None
    if status not in ("queued", "sent"):
        raise CryptoError("وضعیت پیام همگانی نامعتبر است.")
    if photo_path:
        if len(text) > CAPTION_MAX:
            raise CryptoError(
                "کپشن عکس پیام همگانی باید حداکثر ۱۰۲۴ کاراکتر باشد.")
    elif not text or len(text) > TEXT_MAX:
        raise CryptoError("متن پیام همگانی باید ۱ تا ۴۰۰۰ کاراکتر باشد.")
    ensure_crypto_tables(db_path)
    now = _fmt(None)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO crypto_notifications (invoice_id, recipient_role, "
            "recipient_id, text, status, created_at, sent_at, formats, "
            "photo_path, photo_mime) VALUES "
            "(NULL, 'broadcast', ?, ?, ?, ?, ?, ?, ?, ?)",
            (actor_id, text, status, now,
             now if status == "sent" else None,
             dump_formats(fmt_list), photo_path,
             (photo_mime or None) if photo_path else None))
        conn.commit()
        row = conn.execute(
            "SELECT * FROM crypto_notifications WHERE id=?",
            (cur.lastrowid,)).fetchone()
        return _broadcast_payload(row)


def list_broadcasts(db_path, limit=20):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        return [_broadcast_payload(r) for r in conn.execute(
            "SELECT * FROM crypto_notifications WHERE recipient_role='broadcast' "
            "ORDER BY id DESC LIMIT ?", (max(1, min(int(limit), 100)),))]


def get_broadcast(db_path, broadcast_id):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM crypto_notifications WHERE id=? "
            "AND recipient_role='broadcast'",
            (int(broadcast_id),)).fetchone()
        return _broadcast_payload(row) if row else None


def delete_broadcasts(db_path, ids=None, all=False, is_admin=False):
    """حذف تاریخچه‌ی همگانی (تکی/چندتایی/همه) — فقط ادمین.

    ردیف حذف‌شده از اعلان‌های همه‌ی کاربران هم می‌رود؛ نشانه‌های
    خوانده/حذف‌شده‌ی همان کلیدها هم پاک می‌شود. photo_paths برای
    حذف best-effort فایل عکس برگردانده می‌شود (مسیر نسبی زیر DATA_DIR).
    """
    if not is_admin:
        raise PermissionError("فقط ادمین می‌تواند پیام همگانی را حذف کند.")
    ensure_crypto_tables(db_path)
    wanted = []
    for i in ids or []:
        try:
            wanted.append(int(i))
        except (TypeError, ValueError):
            continue
    with _connect(db_path) as conn:
        if all:
            rows = conn.execute(
                "SELECT id, photo_path FROM crypto_notifications "
                "WHERE recipient_role='broadcast'").fetchall()
        elif wanted:
            marks = ",".join("?" * len(wanted))
            rows = conn.execute(
                "SELECT id, photo_path FROM crypto_notifications "
                f"WHERE recipient_role='broadcast' AND id IN ({marks})",
                wanted).fetchall()
        else:
            rows = []
        gone_ids = [r[0] for r in rows]
        photo_paths = [r[1] for r in rows if r[1]]
        if gone_ids:
            marks = ",".join("?" * len(gone_ids))
            conn.execute(
                f"DELETE FROM crypto_notifications WHERE id IN ({marks})",
                gone_ids)
            keys = [f"broadcast:{i}" for i in gone_ids]
            kmarks = ",".join("?" * len(keys))
            for table in ("miniapp_notification_read",
                          "miniapp_notification_dismissed"):
                if _table_exists(conn, table):
                    conn.execute(
                        f"DELETE FROM {table} WHERE notif_key IN ({kmarks})",
                        keys)
        conn.commit()
    return {"ok": True, "deleted": len(gone_ids),
            "photo_paths": photo_paths}


def mark_notification_sent(db_path, notification_id):
    ensure_crypto_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE crypto_notifications SET status='sent', sent_at=? "
            "WHERE id=?", (_fmt(None), int(notification_id)))
        conn.commit()


# ─── chain APIs (public, no keys) ─────────────────────────────────────

def _http_json(url, payload=None, timeout=15, opener=None):
    data = None
    headers = {"Accept": "application/json", "User-Agent": "CiaNetSelf/1.3"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RateLimited(url.split("?")[0])
        raise
    return json.loads(body.decode("utf-8", "replace"))


def parse_trongrid(payload, wallet):
    out = []
    for tx in (payload or {}).get("data") or []:
        info = tx.get("token_info") or {}
        if str(info.get("address") or "").lower() != USDT_CONTRACTS["TRC20"].lower():
            continue
        if str(info.get("symbol") or "").upper() != "USDT":
            continue
        if not addresses_equal("TRC20", tx.get("to"), wallet):
            continue
        decimals = int(info.get("decimals") or USDT_DECIMALS["TRC20"])
        amount = Decimal(str(tx.get("value") or 0)) / (Decimal(10) ** decimals)
        ts = tx.get("block_timestamp")
        out.append({
            "network": "TRC20", "address": tx.get("to"),
            "amount": _amount_str(amount),
            "tx_hash": tx.get("transaction_id"),
            "timestamp": _fmt(ts / 1000) if ts else None,
        })
    return [t for t in out if t["tx_hash"]]


def parse_bsc_logs(payload, wallet):
    """BSC JSON-RPC eth_getLogs result -> USDT Transfer logs to wallet."""
    out = []
    wallet_topic = "0x" + "0" * 24 + wallet.lower().replace("0x", "")
    for log in (payload or {}).get("result") or []:
        if str(log.get("address") or "").lower() != USDT_CONTRACTS["BEP20"]:
            continue
        topics = [str(t).lower() for t in log.get("topics") or []]
        if len(topics) < 3 or topics[2] != wallet_topic:
            continue
        amount = Decimal(int(log.get("data") or "0x0", 16)) / \
            (Decimal(10) ** USDT_DECIMALS["BEP20"])
        out.append({
            "network": "BEP20", "address": wallet,
            "amount": _amount_str(amount),
            "tx_hash": log.get("transactionHash"),
            "timestamp": None,
        })
    return [t for t in out if t["tx_hash"]]


def parse_tonapi(payload, wallet):
    """tonapi.io jetton history events -> incoming USDT transfers."""
    out = []
    events = (payload or {}).get("events") or (payload or {}).get("transactions") or []
    for ev in events:
        for action in ev.get("actions") or []:
            jt = action.get("JettonTransfer") or action.get("jetton_transfer") or {}
            if not jt:
                continue
            jetton = jt.get("jetton") or {}
            master = jetton.get("address") or jt.get("jetton_master") or ""
            if master and not addresses_equal("TON", master, USDT_CONTRACTS["TON"]):
                continue
            recipient = (jt.get("recipient") or {}).get("address") \
                if isinstance(jt.get("recipient"), dict) else jt.get("recipient")
            if recipient and not addresses_equal("TON", recipient, wallet):
                continue
            decimals = int(jetton.get("decimals") or USDT_DECIMALS["TON"])
            amount = Decimal(str(jt.get("amount") or 0)) / (Decimal(10) ** decimals)
            ts = ev.get("timestamp")
            out.append({
                "network": "TON", "address": recipient or wallet,
                "amount": _amount_str(amount),
                "tx_hash": ev.get("event_id") or ev.get("tx_hash") or ev.get("hash"),
                "timestamp": _fmt(ts) if ts else None,
            })
    return [t for t in out if t["tx_hash"]]


BSC_RPC_URL = "https://bsc-dataseed.binance.org"
_TRANSFER_TOPIC = ("0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef")


def fetch_transfers(network, wallet, http_json=None, timeout=15):
    """Recent incoming USDT transfers to ``wallet`` from the public API.

    ``http_json(url, payload=None)`` is injectable for stub tests."""
    network = normalize_network(network)
    get = http_json or (lambda url, payload=None: _http_json(url, payload, timeout))
    if network == "TRC20":
        url = ("https://api.trongrid.io/v1/accounts/%s/transactions/trc20"
               "?only_to=true&limit=50&contract_address=%s"
               % (urllib.parse.quote(wallet), USDT_CONTRACTS["TRC20"]))
        return parse_trongrid(get(url), wallet)
    if network == "BEP20":
        latest = get(BSC_RPC_URL, {"jsonrpc": "2.0", "id": 1,
                                   "method": "eth_blockNumber", "params": []})
        block = int((latest or {}).get("result") or "0x0", 16)
        from_block = max(0, block - 5000)  # ~4h of BSC blocks
        payload = get(BSC_RPC_URL, {
            "jsonrpc": "2.0", "id": 2, "method": "eth_getLogs",
            "params": [{
                "fromBlock": hex(from_block), "toBlock": "latest",
                "address": USDT_CONTRACTS["BEP20"],
                "topics": [_TRANSFER_TOPIC, None,
                           "0x" + "0" * 24 + wallet.lower().replace("0x", "")],
            }]})
        return parse_bsc_logs(payload, wallet)
    if network == "TON":
        url = ("https://tonapi.io/v2/accounts/%s/jettons/history?limit=50"
               % urllib.parse.quote(wallet, safe=""))
        return parse_tonapi(get(url), wallet)
    raise CryptoError("شبکه نامعتبر است.")


def check_pending_invoices(db_path, fetcher=None, admin_id=None, now=None):
    """Poll chain APIs for every pending invoice; confirm exact matches.

    One fetch per (network, wallet).  A rate-limited / failing network
    is reported and skipped — other networks still process, and the
    caller backs off before the next round."""
    now_dt = _now_dt(now)
    expire_stale_invoices(db_path, now_dt)
    pending = list_invoices(db_path, status=INVOICE_PENDING, limit=200)
    groups = {}
    for inv in pending:
        groups.setdefault((inv["network"], inv["wallet_address"]), []).append(inv)
    results = {"checked": len(pending), "paid": [], "errors": {}}
    fetch = fetcher or fetch_transfers
    for (network, wallet), _invs in groups.items():
        try:
            transfers = fetch(network, wallet)
        except RateLimited:
            results["errors"][network] = "rate_limited"
            continue
        except Exception as e:  # network/API hiccup: retry next round
            results["errors"][network] = type(e).__name__
            continue
        for transfer in transfers or []:
            res = match_transfer(db_path, transfer, admin_id=admin_id, now=now_dt)
            if res.get("ok"):
                results["paid"].append(res)
    return results


__all__ = [
    "NETWORKS", "NETWORK_LABELS_FA", "USDT_CONTRACTS", "RateLimited",
    "CryptoError", "normalize_network", "validate_address",
    "addresses_equal", "ensure_crypto_tables", "list_wallets",
    "get_wallet", "set_wallet", "delete_wallet", "list_priced_items",
    "set_price", "plan_base_usdt", "create_invoice", "get_invoice",
    "list_invoices", "cancel_invoice", "expire_stale_invoices",
    "confirm_invoice", "match_transfer", "pending_notifications",
    "mark_notification_sent", "queue_broadcast", "list_broadcasts",
    "get_broadcast", "delete_broadcasts", "fetch_transfers", "parse_trongrid",
    "parse_bsc_logs", "parse_tonapi", "check_pending_invoices",
]
