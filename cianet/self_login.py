# -*- coding: utf-8 -*-
"""Shared self-activation rules for the Mini App and the bot wizard.

One implementation for the parts that must behave identically no
matter which surface the user logged in from:

- login-code normalisation (Telegram codes are exactly 5 digits;
  Persian/Arabic digits and spaces like ``12 345`` are accepted,
  letters are rejected instead of silently stripped),
- final account tag construction (name + Telegram id, never a
  reserved tag, never colliding with an existing config entry),
- duplicate detection (same phone / same Telegram account already
  in config.json),
- the activation side effects: connection mode back to
  ``unofficial`` (a fresh Telethon login *is* an unofficial client;
  leaving a previous ``official`` choice in place made the selfbot
  log itself straight back out) and ``enabled=True`` persisted
  (a freshly activated self must actually be on).

Pure stdlib + cianet.miniapp_api; never imports cianet.core or
Telethon, so it is importable in isolation for stub tests. The
bot_data ``set_state`` writer lives in core, so callers pass it in.
"""
from __future__ import annotations

import re
import secrets
import sqlite3
import time

_DIGIT_TRANSLATE = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

LOGIN_CODE_LEN = 5


def normalize_phone(raw):
    """Canonical +<digits> login phone, or None. Persian/Arabic digits ok."""
    if not raw:
        return None
    s = str(raw).strip().translate(_DIGIT_TRANSLATE)
    digits = re.sub(r"\D", "", s)
    if digits.startswith("00"):
        digits = digits[2:]
    if not (7 <= len(digits) <= 15):
        return None
    return "+" + digits
MAX_PASSWORD_ERRORS = 5


def normalize_login_code(raw):
    """Return the 5-digit code, or None when the input is not one.

    Accepts Persian/Arabic digits and separators (``12 345``,
    ``12-345``). Anything containing letters is rejected outright:
    stripping them would turn ``a12345`` into a code the user never
    typed.
    """
    if raw is None:
        return None
    s = str(raw).strip().translate(_DIGIT_TRANSLATE)
    if not s or re.search(r"[^\d\s\-]", s):
        return None
    digits = re.sub(r"\D", "", s)
    return digits if len(digits) == LOGIN_CODE_LEN else None


def make_final_tag(first_name, username, tg_user_id, cfg, reserved=()):
    """Stable final tag: ``<name>_<tg id>`` (random suffix on clash)."""
    base = re.sub(r"[^A-Za-z0-9_\-]", "",
                  (first_name or username or ""))[:16] or "user"
    cfg = cfg or {}
    reserved = set(reserved or ())
    final_tag = f"{base}_{tg_user_id}"
    while final_tag in cfg or final_tag in reserved:
        final_tag = f"{base}_{tg_user_id}_{secrets.token_hex(2)}"
    return final_tag


def account_owner_ids(acc):
    """Every uid an account entry claims as its owner/account."""
    ids = set()
    if isinstance(acc, dict):
        for key in ("owner_user_id", "tg_user_id", "user_id"):
            try:
                value = int(acc.get(key))
            except (TypeError, ValueError):
                continue
            if value:
                ids.add(value)
    return ids


def is_owned_by(acc, uid):
    try:
        return int(uid) in account_owner_ids(acc)
    except (TypeError, ValueError):
        return False


def existing_accounts(cfg, phone=None, tg_user_id=None):
    """[(tag, acc)] already in config for this phone / TG account."""
    out = []
    for tag, acc in (cfg or {}).items():
        if not isinstance(acc, dict):
            continue
        same_phone = bool(phone) and acc.get("phone") == phone
        same_user = False
        if tg_user_id:
            for key in ("tg_user_id", "user_id"):
                try:
                    if int(acc.get(key)) == int(tg_user_id):
                        same_user = True
                except (TypeError, ValueError):
                    pass
        if same_phone or same_user:
            out.append((tag, acc))
    return out


def activation_entry(api_id, api_hash, phone, tg_user_id, owner_user_id,
                     provision_source, proxy=None):
    """The config.json entry both login surfaces write.

    ``activated_at`` changes on every (re)login so the bot service's
    config watcher can tell a fresh activation from an unchanged
    entry and start exactly that runtime.
    """
    try:
        tg_user_id = int(tg_user_id)
    except (TypeError, ValueError):
        pass
    try:
        owner_user_id = int(owner_user_id) if owner_user_id is not None else None
    except (TypeError, ValueError):
        pass
    entry = {
        "type": "user",
        "api_id": api_id,
        "api_hash": api_hash,
        "phone": normalize_phone(phone) or phone,
        "user_id": tg_user_id,
        "tg_user_id": tg_user_id,
        "provision_source": provision_source,
        "api_mode": "unofficial",
        "activated_at": int(time.time()),
    }
    if owner_user_id is not None:
        entry["owner_user_id"] = owner_user_id
    if proxy:
        entry["proxy"] = proxy
    return entry


def _activation_conn(db_path):
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS self_activations ("
        " user_id INTEGER PRIMARY KEY, tag TEXT, activated_at INTEGER)")
    # شماره‌ی لاگین هم durable ذخیره می‌شود: قبلاً فقط در config بود و
    # با حذف/جایگزینی اکانت یا مسیرهای قدیمی، ادمین «مخفی» می‌دید.
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(self_activations)")]
    if "phone" not in cols:
        conn.execute(
            "ALTER TABLE self_activations ADD COLUMN phone TEXT")
    return conn


def record_activation(db_path, user_ids, tag=None, phone=None):
    """Durable shared activation record in saas.db.

    Bot and Mini App are separate services; both already share
    saas.db even if one process has a stale config cache or the
    config entry only carries a legacy/string id. Recording every
    id of the same login (bot owner id + Telegram account id) makes
    activation identical on both surfaces.
    """
    if not db_path:
        return False
    ids = []
    for v in (user_ids if isinstance(user_ids, (list, tuple, set))
              else [user_ids]):
        try:
            v = int(v)
        except (TypeError, ValueError):
            continue
        if v and v not in ids:
            ids.append(v)
    if not ids:
        return False
    try:
        with _activation_conn(db_path) as conn:
            phone = normalize_phone(phone)
            for v in ids:
                conn.execute(
                    "INSERT INTO self_activations"
                    " (user_id, tag, activated_at, phone) VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(user_id) DO UPDATE SET"
                    " tag=excluded.tag, activated_at=excluded.activated_at,"
                    " phone=COALESCE(excluded.phone, self_activations.phone)",
                    (v, tag, int(time.time()), phone))
        return True
    except Exception:
        return False


def activation_recorded(db_path, uid):
    """Recorded tag for uid, or None (truthy tag / '' when recorded)."""
    if not db_path:
        return None
    try:
        with _activation_conn(db_path) as conn:
            row = conn.execute(
                "SELECT tag FROM self_activations WHERE user_id = ?",
                (int(uid),)).fetchone()
        return (row[0] or "") if row else None
    except Exception:
        return None


def activation_records(db_path):
    """{user_id: (phone, activated_at, tag)} — durable login phones."""
    out = {}
    if not db_path:
        return out
    try:
        with _activation_conn(db_path) as conn:
            for uid, tag, at, phone in conn.execute(
                    "SELECT user_id, tag, activated_at, phone"
                    " FROM self_activations"):
                out[int(uid)] = (normalize_phone(phone), at, tag)
    except Exception:
        pass
    return out


def self_is_activated(cfg, uid, db_path=None):
    """Shared activation truth for Mini App, bot panel and /start.

    Activated = a config account owned by this user (owner_user_id,
    tg_user_id OR legacy user_id, int-cast so string ids in old
    config.json still match) or a durable activation record in the
    shared DB, AND connection mode is not ``official``.
    """
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return False
    if not uid:
        return False
    owned_tag = None
    for tag, acc in (cfg or {}).items():
        if is_owned_by(acc, uid):
            owned_tag = tag
            break
    recorded = activation_recorded(db_path, uid)
    if not owned_tag and recorded is None:
        return False
    if not owned_tag and cfg and recorded and recorded not in cfg:
        # Account was removed from a non-empty config: the durable
        # record must not resurrect it. (Empty cfg = other service
        # reading a different/stale config — record still counts.)
        return False
    if db_path:
        try:
            from cianet import miniapp_api as _ma
            if _ma.get_connection_mode(db_path, uid) == "official":
                return False
        except Exception:
            # Fail-closed: unreadable connection mode stays locked.
            return False
    return True


def mark_activated(saas_db_path, owner_user_id, tag, set_state=None,
                   tg_user_id=None, phone=None):
    """Shared activation side effects; best-effort, never raises.

    - connection mode -> unofficial (the new Telethon session is an
      unofficial client; a stale official choice would make the
      presence loop terminate it seconds after login),
    - enabled=True persisted in bot_data state (default is False,
      so without this a Mini App activation ran with features off
      while a bot activation turned them on).
    """
    result = {"connection_mode": None, "enabled": None}
    result["recorded"] = record_activation(
        saas_db_path, [owner_user_id, tg_user_id], tag, phone=phone)
    # Connection mode is keyed by whichever id the surface used
    # (bot sender / Mini App identity / Telegram account id). Clear
    # a stale ``official`` under BOTH ids, or activation in the bot
    # could still read as locked in the Mini App (and vice versa).
    for _uid in (owner_user_id, tg_user_id):
        if not _uid:
            continue
        try:
            from cianet import miniapp_api as _ma
            result["connection_mode"] = _ma.set_connection_mode(
                saas_db_path, int(_uid), "unofficial")
        except Exception:
            pass
    if set_state is not None and tag:
        try:
            set_state(tag, "enabled", True)
            result["enabled"] = True
        except Exception:
            pass
    return result
