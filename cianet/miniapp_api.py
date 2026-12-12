"""cianet/miniapp_api.py — Mini App backend helpers (CiaNet Self v2).

Pure-stdlib helpers for the Telegram Mini App backend. This module never
imports cianet.core / Telethon / FastAPI, so it can be imported in
isolation (tests, smoke checks) without credentials or a running bot.

Contents:
  * Telegram WebApp initData validation (per Telegram docs):
    data_check_string = sorted "key=value" lines (excluding "hash"),
    secret key = HMAC-SHA256(b"WebAppData", bot_token),
    compare with hmac.compare_digest. Bot tokens are ALWAYS passed in
    by the caller (the existing ADMIN_BOT_TOKEN / HELPER_BOT_TOKEN
    values from core) — never hardcoded here. The Mini App may be
    opened from EITHER bot (main or support/helper), and Telegram
    signs initData with the token of the bot it was opened from, so
    every configured bot token must be tried.
  * tg_user_profiles table (Telegram profile DB, plan §5): upsert/sync
    from a Telegram user dict. The phone is stored ONLY when Telegram
    itself provides it; a missing phone is never fabricated and never
    overwrites a previously stored one.
  * miniapp_themes table (per-user Mini App theme settings, plan §2).
  * keyword_alerts table (keyword alerts, plan §16).
  * Crypto market helper (plan §6): CoinGecko public API with a 60s
    in-process cache and a Binance fallback. All network calls have
    timeouts and fail soft (cached/empty payload + "error" field, never
    an exception escaping to the panel).

No secrets are logged or returned by anything in this module.
"""

import hashlib
import hmac
import ipaddress
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

# ─── Telegram WebApp initData validation ─────────────────────────────

# initData is considered stale after 24h (Telegram recommends checking
# auth_date; the Mini App itself always sends fresh data).
INIT_DATA_MAX_AGE_SEC = 24 * 3600


def validate_init_data(init_data: str, bot_token, max_age_sec=None):
    """Validate Telegram WebApp ``initData``.

    Args:
        init_data: raw query string from Telegram (the value of the
            ``X-Telegram-Init-Data`` header / ``Telegram.WebApp.initData``).
        bot_token: one bot token OR an iterable of bot tokens, passed
            in by the caller (existing ADMIN_BOT_TOKEN and
            HELPER_BOT_TOKEN values from core). Never hardcoded here.
            initData signed by ANY of them is accepted, because the
            Mini App can be opened from the main bot or the
            support/helper bot.
        max_age_sec: reject data older than this (auth_date check);
            None disables the age check. Defaults to 24h.

    Returns:
        The parsed ``user`` dict (Telegram user object) on success,
        or None when the data is missing, malformed, stale, or the
        signature does not match. The full parsed payload (including
        ``auth_date`` / ``query_id`` / ``chat`` when present) is
        attached as ``user["_init_data"]``? No — the raw payload is NOT
        attached; only the user dict is returned, to keep the caller
        surface minimal.
    """
    if max_age_sec is None:
        max_age_sec = INIT_DATA_MAX_AGE_SEC
    if not init_data or not isinstance(init_data, str):
        return None
    if isinstance(bot_token, str):
        tokens = [bot_token]
    else:
        try:
            tokens = list(bot_token or [])
        except TypeError:
            tokens = []
    # Dedupe, drop empties; order preserved.
    tokens = list(dict.fromkeys(
        t.strip() for t in tokens if isinstance(t, str) and t.strip()))
    if not tokens:
        return None
    try:
        # parse_qsl decodes percent-encoding; keep_blank_values so a
        # key with an empty value still participates in the check string.
        pairs = urllib.parse.parse_qsl(init_data, keep_blank_values=True)
    except Exception:
        return None
    data = dict(pairs)
    received_hash = data.pop("hash", None)
    if not received_hash:
        return None
    # Telegram also sends "signature" for third-party validation; it is
    # not part of the Bot-API hash check and must be excluded too.
    data.pop("signature", None)
    if max_age_sec is not None:
        try:
            auth_date = int(data.get("auth_date", "0"))
        except (TypeError, ValueError):
            return None
        if auth_date <= 0 or (time.time() - auth_date) > max_age_sec:
            return None
    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(data.items())
    )
    matched = False
    for token in tokens:
        secret_key = hmac.new(
            b"WebAppData", token.encode("utf-8"), hashlib.sha256
        ).digest()
        computed = hmac.new(
            secret_key, data_check_string.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if hmac.compare_digest(computed, received_hash):
            matched = True
            break
    if not matched:
        return None
    raw_user = data.get("user")
    if not raw_user:
        return None
    try:
        user = json.loads(raw_user)
    except (TypeError, ValueError):
        return None
    if not isinstance(user, dict) or "id" not in user:
        return None
    return user


# ─── SQLite helpers (SaaS DB) ─────────────────────────────────────────

def _connect(db_path):
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_tg_user_profiles_table(db_path):
    """Create tg_user_profiles if missing (plan §5). Safe to call often."""
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tg_user_profiles ("
            "  user_id INTEGER PRIMARY KEY,"
            "  username TEXT,"
            "  first_name TEXT,"
            "  last_name TEXT,"
            "  bio TEXT,"
            "  phone TEXT,"  # NULL unless Telegram itself provided it
            "  is_premium INTEGER DEFAULT 0,"
            "  photo_file_id TEXT,"
            "  photo_url TEXT,"
            "  last_seen TEXT,"
            "  updated_at TEXT"
            ")"
        )
        cols = {r[1] for r in conn.execute("PRAGMA table_info(tg_user_profiles)")}
        if "photo_url" not in cols:
            conn.execute("ALTER TABLE tg_user_profiles ADD COLUMN photo_url TEXT")


def upsert_tg_profile(db_path, user):
    """Sync one Telegram user dict into tg_user_profiles.

    ``user`` is a Telegram user object (from initData, a bot update, or
    a Telethon entity dump): keys id, username, first_name, last_name,
    bio/about, phone, is_premium, photo_file_id. Only fields actually
    present are written; ``phone`` is stored ONLY when provided — a
    missing/empty phone never overwrites a stored one and is never
    fabricated.
    """
    if not user or "id" not in user:
        return None
    ensure_tg_user_profiles_table(db_path)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    phone = user.get("phone")
    if phone is not None:
        phone = str(phone).strip() or None
    bio = user.get("bio") or user.get("about")
    photo = user.get("photo_file_id")
    photo_url = user.get("photo_url")
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT phone FROM tg_user_profiles WHERE user_id = ?",
            (int(user["id"]),),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO tg_user_profiles "
                "(user_id, username, first_name, last_name, bio, phone,"
                " is_premium, photo_file_id, photo_url, last_seen, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    int(user["id"]),
                    user.get("username"),
                    user.get("first_name"),
                    user.get("last_name"),
                    bio,
                    phone,
                    1 if user.get("is_premium") else 0,
                    photo,
                    photo_url,
                    now,
                    now,
                ),
            )
        else:
            # Keep the stored phone when the new payload has none.
            stored_phone = row["phone"]
            conn.execute(
                "UPDATE tg_user_profiles SET "
                " username = COALESCE(?, username),"
                " first_name = COALESCE(?, first_name),"
                " last_name = COALESCE(?, last_name),"
                " bio = COALESCE(?, bio),"
                " phone = ?,"
                " is_premium = ?,"
                " photo_file_id = COALESCE(?, photo_file_id),"
                " photo_url = COALESCE(?, photo_url),"
                " last_seen = ?, updated_at = ?"
                " WHERE user_id = ?",
                (
                    user.get("username"),
                    user.get("first_name"),
                    user.get("last_name"),
                    bio,
                    phone if phone is not None else stored_phone,
                    1 if user.get("is_premium") else 0,
                    photo,
                    photo_url,
                    now,
                    now,
                    int(user["id"]),
                ),
            )
    return get_tg_profile(db_path, int(user["id"]))


def get_tg_profile(db_path, user_id):
    """Return the stored profile dict for user_id, or None."""
    try:
        ensure_tg_user_profiles_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT user_id, username, first_name, last_name, bio,"
                " phone, is_premium, photo_file_id, photo_url, last_seen, updated_at"
                " FROM tg_user_profiles WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return None
    if not row:
        return None
    d = dict(row)
    d["is_premium"] = bool(d.get("is_premium"))
    return d


# ─── Per-user Mini App themes (plan §2) ───────────────────────────────

def ensure_miniapp_themes_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS miniapp_themes ("
            "  user_id INTEGER PRIMARY KEY,"
            "  theme_json TEXT NOT NULL DEFAULT '{}',"
            "  updated_at TEXT"
            ")"
        )


def get_theme(db_path, user_id):
    """Return the stored theme dict for a user ({} when none stored)."""
    try:
        ensure_miniapp_themes_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT theme_json FROM miniapp_themes WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return {}
    if not row or not row["theme_json"]:
        return {}
    try:
        data = json.loads(row["theme_json"])
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def save_theme(db_path, user_id, theme):
    """Store a per-user theme dict. Returns the stored dict."""
    if not isinstance(theme, dict):
        raise ValueError("theme must be a dict")
    ensure_miniapp_themes_table(db_path)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO miniapp_themes (user_id, theme_json, updated_at)"
            " VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " theme_json = excluded.theme_json,"
            " updated_at = excluded.updated_at",
            (int(user_id), json.dumps(theme, ensure_ascii=False), now),
        )
    return theme


# ─── Bot button theme (plan §2/§24) ──────────────────────────────────
# The Mini App button editor (Theme Studio) saves the admin's button
# design here, under the reserved user_id 0, so the *bot* can read it
# without any source change. No Telegram ID is hardcoded anywhere.
BOT_THEME_USER_ID = 0


def get_bot_theme(db_path):
    """Return the stored bot button theme dict ({} when none stored)."""
    try:
        return get_theme(db_path, BOT_THEME_USER_ID)
    except Exception:
        return {}


def save_bot_theme(db_path, theme):
    """Store the bot button theme dict (admin only via API)."""
    if not isinstance(theme, dict):
        raise ValueError("theme must be a dict")
    return save_theme(db_path, BOT_THEME_USER_ID, theme)


# ─── Shared UI language (Mini App + bot panel, one source) ───────────
# The Mini App language and the bot-panel language are the SAME setting,
# stored once in the shared SaaS DB (saas.db / DB_PATH). Changing it in
# either place is seen in the other; localStorage is only a paint cache.

def ensure_user_ui_prefs_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_ui_prefs ("
            "  user_id INTEGER PRIMARY KEY,"
            "  lang TEXT NOT NULL DEFAULT 'fa',"
            "  updated_at TEXT"
            ")"
        )


def get_ui_lang(db_path, user_id):
    """Shared UI language for a user: 'fa' (default) or 'en'."""
    try:
        ensure_user_ui_prefs_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT lang FROM user_ui_prefs WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
    except Exception:
        return "fa"
    return "en" if row and row["lang"] == "en" else "fa"


def set_ui_lang(db_path, user_id, lang):
    """Store the shared UI language. Returns the stored value."""
    lang = "en" if lang == "en" else "fa"
    ensure_user_ui_prefs_table(db_path)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_ui_prefs (user_id, lang, updated_at)"
            " VALUES (?, ?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " lang = excluded.lang, updated_at = excluded.updated_at",
            (int(user_id), lang, now),
        )
    return lang

# ─── Connection mode: official / unofficial Telegram API (§14) ──────
# One shared row for Mini App + bot panel + dot command + selfbot
# service. unofficial = Telethon selfbot connected (Telegram itself may
# show the unofficial-client warning). official = self session is
# terminated, only the official Bot API remains; when Telegram clears
# its warning is Telegram's decision, never promised instant.

CONNECTION_MODES = ("official", "unofficial")


def ensure_miniapp_settings_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS miniapp_settings ("
            "  user_id INTEGER, key TEXT, value TEXT,"
            "  PRIMARY KEY(user_id, key))")


def get_connection_mode(db_path, user_id):
    """Shared connection mode; default unofficial (a connected
    Telethon selfbot is an unofficial client)."""
    try:
        ensure_miniapp_settings_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT value FROM miniapp_settings"
                " WHERE user_id = ? AND key = 'connection_mode'",
                (int(user_id),)).fetchone()
    except Exception:
        return "unofficial"
    return "official" if row and row["value"] == "official" else "unofficial"


def set_connection_mode(db_path, user_id, mode):
    mode = str(mode or "").strip().lower()
    if mode not in CONNECTION_MODES:
        raise ValueError("mode باید official یا unofficial باشد")
    ensure_miniapp_settings_table(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO miniapp_settings (user_id, key, value)"
            " VALUES (?, 'connection_mode', ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
            (int(user_id), mode))
    return mode


# ─── Keyword alerts (plan §16) ────────────────────────────────────────

def ensure_keyword_alerts_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS keyword_alerts ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  keyword TEXT NOT NULL,"
            "  created_at TEXT,"
            "  UNIQUE(user_id, keyword)"
            ")"
        )


def add_keyword_alerts(db_path, user_id, keywords):
    """Store keywords for a user (deduped). Returns the full list."""
    ensure_keyword_alerts_table(db_path)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    clean = []
    for kw in keywords or []:
        kw = str(kw).strip()
        if kw and kw not in clean:
            clean.append(kw[:100])
    with _connect(db_path) as conn:
        for kw in clean:
            conn.execute(
                "INSERT OR IGNORE INTO keyword_alerts"
                " (user_id, keyword, created_at) VALUES (?, ?, ?)",
                (int(user_id), kw, now),
            )
    return list_keyword_alerts(db_path, user_id)


def list_keyword_alerts(db_path, user_id):
    try:
        ensure_keyword_alerts_table(db_path)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT keyword FROM keyword_alerts WHERE user_id = ?"
                " ORDER BY created_at, id",
                (int(user_id),),
            ).fetchall()
    except Exception:
        return []
    return [r["keyword"] for r in rows]


def delete_keyword_alert(db_path, user_id, keyword):
    ensure_keyword_alerts_table(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "DELETE FROM keyword_alerts WHERE user_id = ? AND keyword = ?",
            (int(user_id), str(keyword)),
        )
    return list_keyword_alerts(db_path, user_id)


# ─── Global persistent message-format mode (plan §11/§32) ────────────
# Whichever format the user enables (quote / bold / italic / underline /
# strikethrough / monospace / spoiler) applies to EVERY outgoing selfbot
# message in ALL chats — groups, channels and PV — until turned off.
# Stored per user in the SaaS DB so Mini App, panel button and dot
# command all read/write the same state and it survives restarts.

FORMAT_MODE_TAGS = {
    "bold": "b", "italic": "i", "underline": "u", "strike": "s",
    "strikethrough": "s", "mono": "code", "monospace": "code",
    "code": "code", "quote": "blockquote", "spoiler": "tg-spoiler",
}
FORMAT_MODE_ALIASES = {
    "بولد": "bold", "برجسته": "bold", "bold": "bold",
    "کج": "italic", "ایتالیک": "italic", "italic": "italic",
    "زیرخط": "underline", "underline": "underline",
    "خط‌خورده": "strike", "خطخورده": "strike", "strike": "strike",
    "strikethrough": "strike",
    "مونو": "mono", "کد": "mono", "mono": "mono", "monospace": "mono",
    "نقل‌قول": "quote", "نقلقول": "quote", "quote": "quote",
    "اسپویلر": "spoiler", "spoiler": "spoiler",
}
FORMAT_MODE_FA = {
    "bold": "برجسته (بولد)", "italic": "کج (ایتالیک)",
    "underline": "زیرخط", "strike": "خط‌خورده", "mono": "مونو (کد)",
    "quote": "نقل‌قول", "spoiler": "اسپویلر",
}
FORMAT_OFF_WORDS = {"خاموش", "off", "none", "عادی", "معمولی", "پاک", ""}


def normalize_format_mode(value):
    """Canonical mode name ('bold'…'spoiler') or None for off/unknown."""
    if value is None:
        return None
    key = str(value).strip().lower()
    if key in FORMAT_OFF_WORDS:
        return None
    return FORMAT_MODE_ALIASES.get(key)


def ensure_format_mode_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_format_mode ("
            "  user_id INTEGER PRIMARY KEY,"
            "  mode TEXT,"
            "  updated_at TEXT"
            ")"
        )


FORMAT_MODE_ORDER = ("quote", "spoiler", "mono", "italic", "bold",
                     "underline", "strike")


def normalize_format_modes(value):
    """Canonical list of independently-enabled formats.

    Stored comma-joined in the existing ``mode`` column, so old rows
    (single mode) keep working with no migration. Each of the seven
    formats has its own on/off switch (Mini App, panel button and dot
    command share this one state); turning one on never turns another
    off.
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        raw = list(value)
    else:
        raw = str(value).replace("،", ",").split(",")
    out = []
    for item in raw:
        canonical = normalize_format_mode(item)
        if canonical and canonical not in out:
            out.append(canonical)
    return [m for m in FORMAT_MODE_ORDER if m in out]


def get_format_modes(db_path, user_id):
    """All independently-enabled global formats for a user ([] = off)."""
    try:
        ensure_format_mode_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT mode FROM user_format_mode WHERE user_id = ?",
                (int(user_id),)).fetchone()
        return normalize_format_modes(row["mode"] if row else None)
    except Exception:
        return []


def get_format_mode(db_path, user_id):
    """First active format (back-compat) or None when all off."""
    modes = get_format_modes(db_path, user_id)
    return modes[0] if modes else None


def set_format_modes(db_path, user_id, modes):
    """Replace the enabled-format set; returns the stored list."""
    canonical = normalize_format_modes(modes)
    ensure_format_mode_table(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_format_mode (user_id, mode, updated_at) "
            "VALUES (?, ?, datetime('now')) "
            "ON CONFLICT(user_id) DO UPDATE SET mode = excluded.mode, "
            "updated_at = excluded.updated_at",
            (int(user_id), ",".join(canonical) or None),
        )
    return canonical


def set_format_mode(db_path, user_id, mode):
    """Legacy single-mode setter: None/'' clears all, else only that one."""
    canonical = normalize_format_mode(mode)
    set_format_modes(db_path, user_id, [canonical] if canonical else [])
    return canonical


def toggle_format_mode(db_path, user_id, mode):
    """Toggle ONE format independently; returns the full enabled list."""
    canonical = normalize_format_mode(mode)
    if not canonical:
        return set_format_modes(db_path, user_id, [])
    modes = get_format_modes(db_path, user_id)
    if canonical in modes:
        modes.remove(canonical)
    else:
        modes.append(canonical)
    return set_format_modes(db_path, user_id, modes)


def wrap_format_html(text, mode):
    """HTML-escape text and wrap in every enabled format's tag.

    ``mode`` may be a single name, a comma-joined string or a list.
    Blockquote/spoiler wrap outermost so Telegram renders them sanely.
    """
    import html as _html
    body = _html.escape(str(text))
    for canonical in reversed(normalize_format_modes(mode)):
        tag = FORMAT_MODE_TAGS[canonical]
        body = "<{0}>{1}</{0}>".format(tag, body)
    return body


# ─── ترجمه خودکار خروجی + ترجمه ریپلای (2026-12-11) ────────────────
# یک state مشترک و ماندگار برای هر سه جا (مینی‌اپ، دکمه پنل، دستور):
# enabled = ترجمه خودکار پیام‌های ارسالی در همه چت‌ها، out_lang =
# زبان مقصد پیام‌های خود کاربر، reply_lang = زبان مقصد ترجمه ریپلای.

def ensure_translate_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_translate_settings ("
            "  user_id INTEGER PRIMARY KEY,"
            "  enabled INTEGER NOT NULL DEFAULT 0,"
            "  out_lang TEXT NOT NULL DEFAULT 'en',"
            "  reply_lang TEXT NOT NULL DEFAULT 'fa',"
            "  updated_at TEXT"
            ")"
        )


def _translate_lang_or(value, default):
    try:
        from cianet.phase2 import resolve_translate_lang
        return resolve_translate_lang(value) or default
    except Exception:
        return default


def get_translate_settings(db_path, user_id):
    """{enabled, out_lang, out_lang_fa, reply_lang, reply_lang_fa}."""
    from cianet.phase2 import SUPPORTED_TRANSLATE_LANGS
    out = {"enabled": False, "out_lang": "en", "reply_lang": "fa"}
    try:
        ensure_translate_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT enabled, out_lang, reply_lang "
                "FROM user_translate_settings WHERE user_id = ?",
                (int(user_id),)).fetchone()
        if row:
            out = {"enabled": bool(row["enabled"]),
                   "out_lang": _translate_lang_or(row["out_lang"], "en"),
                   "reply_lang": _translate_lang_or(row["reply_lang"], "fa")}
    except Exception:
        pass
    out["out_lang_fa"] = SUPPORTED_TRANSLATE_LANGS.get(out["out_lang"], out["out_lang"])
    out["reply_lang_fa"] = SUPPORTED_TRANSLATE_LANGS.get(
        out["reply_lang"], out["reply_lang"])
    return out


def set_translate_settings(db_path, user_id, enabled=None,
                           out_lang=None, reply_lang=None):
    """به‌روزرسانی جزئی؛ زبان نامعتبر ValueError می‌دهد. dict برمی‌گردد."""
    cur = get_translate_settings(db_path, user_id)
    if enabled is not None:
        cur["enabled"] = bool(enabled)
    for field, value in (("out_lang", out_lang), ("reply_lang", reply_lang)):
        if value is not None:
            code = _translate_lang_or(value, None)
            if not code:
                raise ValueError(
                    "زبان را نشناختم — اسم زبان یا کدش را بنویس، "
                    "مثل انگلیسی / en / پشتو / ps.")
            cur[field] = code
    ensure_translate_table(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_translate_settings "
            "(user_id, enabled, out_lang, reply_lang, updated_at) "
            "VALUES (?, ?, ?, ?, datetime('now')) "
            "ON CONFLICT(user_id) DO UPDATE SET "
            "enabled = excluded.enabled, out_lang = excluded.out_lang, "
            "reply_lang = excluded.reply_lang, "
            "updated_at = excluded.updated_at",
            (int(user_id), 1 if cur["enabled"] else 0,
             cur["out_lang"], cur["reply_lang"]),
        )
    return get_translate_settings(db_path, user_id)


# ─── Content copy queue + anti-delete/edit tracker (2026-12-11) ─────
# The Mini App (panel process) and the helper-bot panel cannot use the
# user's selfbot client directly — the selfbot runs in its own
# service. So a copy request is queued in the shared SaaS DB and the
# selfbot service claims and executes it with the user's OWN account
# (only content that account can already open is copied; nothing here
# bypasses Telegram access control). The tracker on/off state and the
# delete/edit log live in the same DB so Mini App, panel button and
# dot command share one state, exactly like the format mode above.

import re as _re

_TG_LINK_RE = _re.compile(
    r"(?:https?://)?(?:t|telegram)\.me/(?:c/)?([^/?\s]+)/(?:\d+/)*(\d+)")


def parse_tg_link(link):
    """Parse a t.me message link -> (chat_ref, msg_id) or (None, None).

    Handles public links (t.me/name/123), private links
    (t.me/c/123456/78) and topic links (t.me/group/5/9 -> msg 9).
    The chat ref is a username or the numeric internal id as text.
    """
    if not link or not isinstance(link, str):
        return None, None
    m = _TG_LINK_RE.match(link.strip())
    if not m:
        return None, None
    ref = m.group(1)
    if not _re.fullmatch(r"[A-Za-z0-9_]+", ref):
        return None, None
    return ref, int(m.group(2))


def ensure_copy_tracker_tables(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS copy_requests ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  link TEXT NOT NULL,"
            "  status TEXT NOT NULL DEFAULT 'pending',"
            "  result TEXT,"
            "  created_at TEXT,"
            "  updated_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_tracker_settings ("
            "  user_id INTEGER PRIMARY KEY,"
            "  enabled INTEGER NOT NULL DEFAULT 0,"
            "  updated_at TEXT"
            ")"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS tracker_log ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  kind TEXT NOT NULL,"          # 'deleted' | 'edited'
            "  chat_id INTEGER,"
            "  sender_id INTEGER,"
            "  sender_name TEXT,"
            "  old_text TEXT,"
            "  new_text TEXT,"
            "  media_type TEXT,"
            "  created_at TEXT"
            ")"
        )


def _copy_row(row):
    return {
        "id": row["id"], "user_id": row["user_id"], "link": row["link"],
        "status": row["status"], "result": row["result"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def enqueue_copy_request(db_path, user_id, link):
    """Queue one copy request; returns the request dict.

    Raises ValueError for a link that is not a t.me message link.
    """
    ref, msg_id = parse_tg_link(link)
    if not ref:
        raise ValueError("لینک معتبر نیست — لینک پیام تلگرام را بفرست، "
                         "مثل https://t.me/channel/123")
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO copy_requests (user_id, link, status, created_at,"
            " updated_at) VALUES (?, ?, 'pending', datetime('now'),"
            " datetime('now'))",
            (int(user_id), str(link).strip()))
        row = conn.execute(
            "SELECT * FROM copy_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _copy_row(row)


def list_copy_requests(db_path, user_id, limit=10):
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM copy_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_copy_row(r) for r in rows]


def claim_next_copy_request(db_path, user_ids):
    """Atomically claim the oldest pending request for these user ids.

    The selfbot passes every id that may own it (owner_user_id,
    tg_user_id, own account id). A request stuck in 'running' for
    over 15 minutes (service restart mid-copy) becomes claimable
    again. Returns the request dict or None.
    """
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_copy_tracker_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM copy_requests WHERE user_id IN (%s) AND"
                " (status = 'pending' OR (status = 'running' AND"
                "  updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE copy_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?", (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _copy_row(row)
    claimed["status"] = "running"
    return claimed


def finish_copy_request(db_path, request_id, ok, result=""):
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE copy_requests SET status = ?, result = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed", str(result or "")[:500],
             int(request_id)))


# ─── Delete-my-messages queue (Mini App / panel section) ─────────────
# Same pattern as the copy queue: the Mini App / helper panel cannot
# use the user's selfbot client, so the request is queued in the
# shared DB and the selfbot executes it with the user's OWN account,
# deleting ONLY that account's own messages in the target chat.

DELETE_MY_MAX = 1000  # cap for a numbered request; "all" = no cap

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                           "01234567890123456789")


def normalize_chat_ref(ref):
    """Normalize a group/private chat reference -> canonical text or None.

    Accepts a numeric id (``123456789``, ``-1001234567890``), a
    username (``@name`` or ``name``) or a t.me link to the chat
    (``https://t.me/name``). Persian/Arabic digits are accepted.
    """
    if ref is None:
        return None
    text = str(ref).strip().translate(_FA_DIGITS)
    if not text:
        return None
    m = _re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/(@?[A-Za-z0-9_]{3,64})/?", text)
    if m:
        text = m.group(1)
    if _re.fullmatch(r"-?\d{3,20}", text):
        return text
    if text.startswith("@"):
        text = text[1:]
    if _re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,63}", text):
        return "@" + text
    return None


def normalize_delete_count(count):
    """None/'all'/'همه' -> None (all own messages); else int 1..1000.

    Raises ValueError with a Persian message for anything else.
    """
    if count is None:
        return None
    if isinstance(count, str):
        c = count.strip().translate(_FA_DIGITS)
        if c in ("", "all", "همه", "تمام"):
            return None
        if not c.isdigit():
            raise ValueError("تعداد معتبر نیست — عدد بفرست یا «همه» را انتخاب کن")
        count = int(c)
    try:
        n = int(count)
    except (TypeError, ValueError):
        raise ValueError("تعداد معتبر نیست — عدد بفرست یا «همه» را انتخاب کن")
    if n <= 0:
        raise ValueError("تعداد باید بیشتر از صفر باشد")
    if n > DELETE_MY_MAX:
        raise ValueError(
            "حداکثر %d پیام در یک درخواست عددی قابل حذف است؛ "
            "برای بیشتر، «همه» را انتخاب کن" % DELETE_MY_MAX)
    return n


def ensure_delete_tables(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS delete_my_requests ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  chat_ref TEXT NOT NULL,"
            "  limit_count INTEGER,"          # NULL = all own messages
            "  status TEXT NOT NULL DEFAULT 'pending',"
            "  deleted_count INTEGER NOT NULL DEFAULT 0,"
            "  result TEXT,"
            "  created_at TEXT,"
            "  updated_at TEXT"
            ")"
        )


def _delete_row(row):
    return {
        "id": row["id"], "user_id": row["user_id"],
        "chat_ref": row["chat_ref"], "limit_count": row["limit_count"],
        "status": row["status"], "deleted_count": row["deleted_count"],
        "result": row["result"], "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def enqueue_delete_request(db_path, user_id, chat_ref, count=None):
    """Queue one delete-my-messages request; returns the request dict.

    ``count=None`` (the default) means ALL of the user's own messages
    in that chat. Raises ValueError for a bad chat ref / count.
    """
    ref = normalize_chat_ref(chat_ref)
    if not ref:
        raise ValueError(
            "آیدی عددی یا یوزرنیم گروه/چت خصوصی را درست وارد کن، "
            "مثل @group یا -1001234567890")
    limit = normalize_delete_count(count)
    ensure_delete_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO delete_my_requests (user_id, chat_ref,"
            " limit_count, status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'pending', datetime('now'),"
            " datetime('now'))",
            (int(user_id), ref, limit))
        row = conn.execute(
            "SELECT * FROM delete_my_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _delete_row(row)


def list_delete_requests(db_path, user_id, limit=10):
    ensure_delete_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM delete_my_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_delete_row(r) for r in rows]


def claim_next_delete_request(db_path, user_ids):
    """Atomically claim the oldest pending delete request (same
    15-minute stale-running reclaim as the copy queue)."""
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_delete_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM delete_my_requests WHERE user_id IN (%s)"
                " AND (status = 'pending' OR (status = 'running' AND"
                "  updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE delete_my_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?",
                (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _delete_row(row)
    claimed["status"] = "running"
    return claimed


def update_delete_progress(db_path, request_id, deleted_count):
    ensure_delete_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE delete_my_requests SET deleted_count = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            (int(deleted_count), int(request_id)))


def finish_delete_request(db_path, request_id, ok, deleted_count=0,
                          result=""):
    ensure_delete_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE delete_my_requests SET status = ?,"
            " deleted_count = ?, result = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed", int(deleted_count),
             str(result or "")[:500], int(request_id)))


# ─── پاکسازی حساب‌های حذف‌شده (Deleted Account cleanup) ─────────────
# اسکن: سلف دیالوگ‌ها و مخاطب‌های «حساب حذف‌شده» را پیدا و پیش‌نمایش
# (تعداد + فهرست) ذخیره می‌کند؛ حذف فقط بعد از تایید کاربر و فقط روی
# همان فهرست تاییدشده اجرا می‌شود. access_hash فقط در DB می‌ماند و
# هرگز در خروجی عمومی API نمی‌آید.

def ensure_cleanup_tables(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS deleted_cleanup_requests ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  action TEXT NOT NULL,"            # scan | run
            "  scan_id INTEGER,"                # برای run: اسکن تاییدشده
            "  status TEXT NOT NULL DEFAULT 'pending',"
            "  found_count INTEGER NOT NULL DEFAULT 0,"
            "  deleted_count INTEGER NOT NULL DEFAULT 0,"
            "  preview TEXT,"                   # JSON فهرست پیدا‌شده‌ها
            "  result TEXT,"
            "  created_at TEXT,"
            "  updated_at TEXT"
            ")"
        )


def _cleanup_preview(row, public=True):
    try:
        items = json.loads(row["preview"] or "[]")
    except Exception:
        items = []
    if public:
        items = [{"id": it.get("id"), "name": it.get("name"),
                  "kind": it.get("kind")} for it in items
                 if isinstance(it, dict)]
    return items


def _cleanup_row(row, public=True):
    return {
        "id": row["id"], "user_id": row["user_id"],
        "action": row["action"], "scan_id": row["scan_id"],
        "status": row["status"], "found_count": row["found_count"],
        "deleted_count": row["deleted_count"],
        "preview": _cleanup_preview(row, public=public),
        "result": row["result"], "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def enqueue_cleanup_request(db_path, user_id, action, scan_id=None):
    """Queue a deleted-account cleanup scan/run.

    ``run`` requires ``scan_id`` of the user's own finished scan with
    at least one found account — deletion only ever touches that
    confirmed preview list.
    """
    action = str(action or "").strip().lower()
    if action not in ("scan", "run"):
        raise ValueError("عملیات نامعتبر است؛ اول اسکن کن")
    ensure_cleanup_tables(db_path)
    with _connect(db_path) as conn:
        if action == "run":
            if not scan_id:
                raise ValueError("اول اسکن کن و فهرست را تایید کن")
            scan = conn.execute(
                "SELECT * FROM deleted_cleanup_requests WHERE id = ?"
                " AND user_id = ? AND action = 'scan'"
                " AND status = 'done'",
                (int(scan_id), int(user_id))).fetchone()
            if scan is None or not _cleanup_preview(scan):
                raise ValueError(
                    "اسکن معتبری پیدا نشد؛ دوباره اسکن کن و تایید کن")
        cur = conn.execute(
            "INSERT INTO deleted_cleanup_requests (user_id, action,"
            " scan_id, status, created_at, updated_at)"
            " VALUES (?, ?, ?, 'pending', datetime('now'),"
            " datetime('now'))",
            (int(user_id), action,
             int(scan_id) if scan_id else None))
        row = conn.execute(
            "SELECT * FROM deleted_cleanup_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _cleanup_row(row)


def list_cleanup_requests(db_path, user_id, limit=10):
    ensure_cleanup_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM deleted_cleanup_requests WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit), 50)))).fetchall()
    return [_cleanup_row(r) for r in rows]


def get_cleanup_scan_items(db_path, scan_id):
    """Internal: full preview items (with access_hash) of a scan."""
    ensure_cleanup_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM deleted_cleanup_requests WHERE id = ?",
            (int(scan_id),)).fetchone()
    return _cleanup_preview(row, public=False) if row else []


def claim_next_cleanup_request(db_path, user_ids):
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_cleanup_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM deleted_cleanup_requests"
                " WHERE user_id IN (%s)"
                " AND (status = 'pending' OR (status = 'running' AND"
                "  updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE deleted_cleanup_requests SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?",
                (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _cleanup_row(row, public=False)
    claimed["status"] = "running"
    return claimed


def update_cleanup_progress(db_path, request_id, deleted_count):
    ensure_cleanup_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE deleted_cleanup_requests SET deleted_count = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            (int(deleted_count), int(request_id)))


def finish_cleanup_request(db_path, request_id, ok, found_count=0,
                           deleted_count=0, preview=None, result=""):
    ensure_cleanup_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE deleted_cleanup_requests SET status = ?,"
            " found_count = ?, deleted_count = ?, preview = ?,"
            " result = ?, updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed", int(found_count),
             int(deleted_count),
             json.dumps(preview or [], ensure_ascii=False),
             str(result or "")[:500], int(request_id)))


# ─── حذف کانال/گروه بی‌فعالیت (inactive channel/group cleanup) ───
# اسکن: سلف کانال‌ها/گروه‌هایی را که دست‌کم ``days`` روز (پیش‌فرض
# ۶۰ روز = ۲ ماه) فعالیت نداشته‌اند پیدا و پیش‌نمایش (نام + آخرین
# فعالیت + روزهای بی‌فعالیتی) ذخیره می‌کند؛ خروج فقط بعد از تایید
# کاربر و فقط از همان فهرست تاییدشده. access_hash فقط در DB می‌ماند.

INACTIVE_KINDS = ("channel", "group")
INACTIVE_DEFAULT_DAYS = 60


def _inactive_kind(kind):
    kind = str(kind or "").strip().lower()
    if kind not in INACTIVE_KINDS:
        raise ValueError("نوع نامعتبر است؛ کانال یا گروه")
    return kind


def _inactive_days(days):
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = INACTIVE_DEFAULT_DAYS
    return max(1, min(days, 3650))


def ensure_inactive_tables(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS inactive_cleanup_requests ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  kind TEXT NOT NULL,"              # channel | group
            "  action TEXT NOT NULL,"            # scan | run
            "  scan_id INTEGER,"                # برای run: اسکن تاییدشده
            "  days INTEGER NOT NULL DEFAULT 60,"
            "  status TEXT NOT NULL DEFAULT 'pending',"
            "  found_count INTEGER NOT NULL DEFAULT 0,"
            "  deleted_count INTEGER NOT NULL DEFAULT 0,"
            "  preview TEXT,"                   # JSON فهرست پیدا‌شده‌ها
            "  result TEXT,"
            "  created_at TEXT,"
            "  updated_at TEXT"
            ")"
        )


def _inactive_preview(row, public=True):
    try:
        items = json.loads(row["preview"] or "[]")
    except Exception:
        items = []
    if public:
        items = [{"id": it.get("id"), "name": it.get("name"),
                  "username": it.get("username"),
                  "kind": it.get("kind"),
                  "last_activity": it.get("last_activity"),
                  "days_inactive": it.get("days_inactive")}
                 for it in items if isinstance(it, dict)]
    return items


def _inactive_row(row, public=True):
    return {
        "id": row["id"], "user_id": row["user_id"],
        "kind": row["kind"], "action": row["action"],
        "scan_id": row["scan_id"], "days": row["days"],
        "status": row["status"], "found_count": row["found_count"],
        "deleted_count": row["deleted_count"],
        "preview": _inactive_preview(row, public=public),
        "result": row["result"], "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def enqueue_inactive_request(db_path, user_id, kind, action,
                             scan_id=None, days=None):
    """Queue an inactive channel/group scan/run.

    ``run`` requires ``scan_id`` of the user's own finished scan of
    the SAME kind with at least one found chat — leaving only ever
    touches that confirmed preview list.
    """
    kind = _inactive_kind(kind)
    action = str(action or "").strip().lower()
    if action not in ("scan", "run"):
        raise ValueError("عملیات نامعتبر است؛ اول اسکن کن")
    days = _inactive_days(days)
    ensure_inactive_tables(db_path)
    with _connect(db_path) as conn:
        if action == "run":
            if not scan_id:
                raise ValueError("اول اسکن کن و فهرست را تایید کن")
            scan = conn.execute(
                "SELECT * FROM inactive_cleanup_requests WHERE id = ?"
                " AND user_id = ? AND kind = ? AND action = 'scan'"
                " AND status = 'done'",
                (int(scan_id), int(user_id), kind)).fetchone()
            if scan is None or not _inactive_preview(scan):
                raise ValueError(
                    "اسکن معتبری پیدا نشد؛ دوباره اسکن کن و تایید کن")
            days = scan["days"]
        cur = conn.execute(
            "INSERT INTO inactive_cleanup_requests (user_id, kind,"
            " action, scan_id, days, status, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, 'pending', datetime('now'),"
            " datetime('now'))",
            (int(user_id), kind, action,
             int(scan_id) if scan_id else None, days))
        row = conn.execute(
            "SELECT * FROM inactive_cleanup_requests WHERE id = ?",
            (cur.lastrowid,)).fetchone()
    return _inactive_row(row)


def list_inactive_requests(db_path, user_id, kind=None, limit=10):
    ensure_inactive_tables(db_path)
    with _connect(db_path) as conn:
        if kind:
            rows = conn.execute(
                "SELECT * FROM inactive_cleanup_requests"
                " WHERE user_id = ? AND kind = ?"
                " ORDER BY id DESC LIMIT ?",
                (int(user_id), _inactive_kind(kind),
                 max(1, min(int(limit), 50)))).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM inactive_cleanup_requests"
                " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (int(user_id),
                 max(1, min(int(limit), 50)))).fetchall()
    return [_inactive_row(r) for r in rows]


def get_inactive_scan_items(db_path, scan_id):
    """Internal: full preview items (with access_hash) of a scan."""
    ensure_inactive_tables(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM inactive_cleanup_requests WHERE id = ?",
            (int(scan_id),)).fetchone()
    return _inactive_preview(row, public=False) if row else []


def claim_next_inactive_request(db_path, user_ids):
    ids = [int(u) for u in (user_ids or []) if u]
    if not ids:
        return None
    ensure_inactive_tables(db_path)
    marks = ",".join("?" * len(ids))
    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM inactive_cleanup_requests"
                " WHERE user_id IN (%s)"
                " AND (status = 'pending' OR (status = 'running' AND"
                "  updated_at < datetime('now', '-15 minutes')))"
                " ORDER BY id ASC LIMIT 1" % marks, ids).fetchone()
            if row is None:
                conn.execute("COMMIT")
                return None
            conn.execute(
                "UPDATE inactive_cleanup_requests"
                " SET status = 'running',"
                " updated_at = datetime('now') WHERE id = ?",
                (row["id"],))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    claimed = _inactive_row(row, public=False)
    claimed["status"] = "running"
    return claimed


def update_inactive_progress(db_path, request_id, deleted_count):
    ensure_inactive_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE inactive_cleanup_requests SET deleted_count = ?,"
            " updated_at = datetime('now') WHERE id = ?",
            (int(deleted_count), int(request_id)))


def finish_inactive_request(db_path, request_id, ok, found_count=0,
                            deleted_count=0, preview=None, result=""):
    ensure_inactive_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "UPDATE inactive_cleanup_requests SET status = ?,"
            " found_count = ?, deleted_count = ?, preview = ?,"
            " result = ?, updated_at = datetime('now') WHERE id = ?",
            ("done" if ok else "failed", int(found_count),
             int(deleted_count),
             json.dumps(preview or [], ensure_ascii=False),
             str(result or "")[:500], int(request_id)))


def get_tracker_enabled(db_path, user_id):
    """Shared anti-delete/edit toggle: True/False, or None if never set
    (so the selfbot can migrate its old per-account state once)."""
    try:
        ensure_copy_tracker_tables(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT enabled FROM user_tracker_settings"
                " WHERE user_id = ?", (int(user_id),)).fetchone()
        return bool(row["enabled"]) if row else None
    except Exception:
        return None


def set_tracker_enabled(db_path, user_id, enabled):
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_tracker_settings (user_id, enabled,"
            " updated_at) VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(user_id) DO UPDATE SET"
            " enabled = excluded.enabled, updated_at = excluded.updated_at",
            (int(user_id), 1 if enabled else 0))
    return bool(enabled)


TRACKER_LOG_MAX_PER_USER = 200


def add_tracker_log(db_path, user_id, kind, chat_id=None, sender_id=None,
                    sender_name="", old_text="", new_text="",
                    media_type=None):
    """Store one deleted/edited previous-version entry for the Mini App
    log view. Keeps only the newest TRACKER_LOG_MAX_PER_USER rows."""
    if kind not in ("deleted", "edited"):
        raise ValueError("kind must be 'deleted' or 'edited'")
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO tracker_log (user_id, kind, chat_id, sender_id,"
            " sender_name, old_text, new_text, media_type, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (int(user_id), kind,
             int(chat_id) if chat_id is not None else None,
             int(sender_id) if sender_id is not None else None,
             str(sender_name or "")[:200],
             str(old_text or "")[:4000], str(new_text or "")[:4000],
             media_type))
        conn.execute(
            "DELETE FROM tracker_log WHERE user_id = ? AND id NOT IN"
            " (SELECT id FROM tracker_log WHERE user_id = ?"
            "  ORDER BY id DESC LIMIT ?)",
            (int(user_id), int(user_id), TRACKER_LOG_MAX_PER_USER))
        return cur.lastrowid


def list_tracker_log(db_path, user_id, limit=50):
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM tracker_log WHERE user_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (int(user_id), max(1, min(int(limit), 200)))).fetchall()
    return [{
        "id": r["id"], "kind": r["kind"], "chat_id": r["chat_id"],
        "sender_id": r["sender_id"], "sender_name": r["sender_name"],
        "old_text": r["old_text"], "new_text": r["new_text"],
        "media_type": r["media_type"], "created_at": r["created_at"],
    } for r in rows]


def clear_tracker_log(db_path, user_id):
    ensure_copy_tracker_tables(db_path)
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM tracker_log WHERE user_id = ?",
                     (int(user_id),))


# ─── Presence mode: always-online / always-offline / normal ─────────
# One shared value per user, so the two modes are mutually exclusive
# by construction: 'online' (periodic online status ping), 'offline'
# (explicit offline status even while connected) or 'normal' (no
# forced status; Telegram decides). Mini App, panel button and dot
# command all read/write this same row.

PRESENCE_MODES = ("online", "offline", "normal")
PRESENCE_MODE_FA = {
    "online": "همیشه آنلاین", "offline": "همیشه آفلاین",
    "normal": "عادی (بدون اجبار)",
}
_PRESENCE_ALIASES = {
    "online": "online", "آنلاین": "online", "همیشه آنلاین": "online",
    "offline": "offline", "آفلاین": "offline", "افلاین": "offline",
    "همیشه آفلاین": "offline", "normal": "normal", "عادی": "normal",
    "off": "normal", "خاموش": "normal",
}


def normalize_presence_mode(value):
    if value is None:
        return None
    return _PRESENCE_ALIASES.get(str(value).strip().lower())


def ensure_presence_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_presence_settings ("
            "  user_id INTEGER PRIMARY KEY,"
            "  mode TEXT NOT NULL DEFAULT 'offline',"
            "  updated_at TEXT"
            ")"
        )


def get_presence_mode(db_path, user_id):
    """Shared presence mode, or None if never set (selfbot migrates)."""
    try:
        ensure_presence_table(db_path)
        with _connect(db_path) as conn:
            row = conn.execute(
                "SELECT mode FROM user_presence_settings WHERE user_id = ?",
                (int(user_id),)).fetchone()
        return normalize_presence_mode(row["mode"]) if row else None
    except Exception:
        return None


def set_presence_mode(db_path, user_id, mode):
    canonical = normalize_presence_mode(mode)
    if canonical is None:
        raise ValueError("حالت حضور نامعتبر است")
    ensure_presence_table(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO user_presence_settings (user_id, mode, updated_at)"
            " VALUES (?, ?, datetime('now'))"
            " ON CONFLICT(user_id) DO UPDATE SET mode = excluded.mode,"
            " updated_at = excluded.updated_at",
            (int(user_id), canonical))
    return canonical


# ─── User-editable enemy/friend reply texts ─────────────────────────
# Texts are written by the user themselves (Mini App / panel / dot
# command); no built-in profanity pack ships with CiaNet. Enemy falls
# back to neutral defaults when the user list is empty; friend
# auto-reply only fires when the user added at least one text.
# Rate limiting (8s cooldown, 20/hour per chat+sender) lives in the
# selfbot and is unchanged.

REPLY_KINDS = ("enemy", "friend")
REPLY_TEXT_MAX_LEN = 500
REPLY_TEXT_MAX_COUNT = 50


def _reply_kind(kind):
    k = str(kind or "").strip().lower()
    k = {"دشمن": "enemy", "دوست": "friend"}.get(k, k)
    if k not in REPLY_KINDS:
        raise ValueError("نوع متن پاسخ نامعتبر است")
    return k


def ensure_reply_texts_table(db_path):
    with _connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS user_reply_texts ("
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "  user_id INTEGER NOT NULL,"
            "  kind TEXT NOT NULL CHECK (kind IN ('enemy','friend')),"
            "  text TEXT NOT NULL,"
            "  created_at TEXT"
            ")")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_reply_texts_user"
            " ON user_reply_texts(user_id, kind, id)")


def _migrate_legacy_enemy_reply(db_path, user_id):
    """One-time: old single enemy reply becomes first list item.

    A marker in miniapp_settings makes it truly one-time: without it,
    deleting every enemy text resurrected the legacy reply on the
    next list read, so the user's delete never stuck."""
    try:
        ensure_miniapp_settings_table(db_path)
        with _connect(db_path) as conn:
            done = conn.execute(
                "SELECT value FROM miniapp_settings WHERE user_id = ?"
                " AND key = 'enemy_reply_migrated'",
                (int(user_id),)).fetchone()
            if done:
                return
            conn.execute(
                "INSERT OR REPLACE INTO miniapp_settings"
                " (user_id, key, value) VALUES (?, 'enemy_reply_migrated', '1')",
                (int(user_id),))
            row = conn.execute(
                "SELECT reply FROM enemy_replies WHERE user_id = ?",
                (int(user_id),)).fetchone()
        if row and (row["reply"] or "").strip():
            add_reply_text(db_path, user_id, "enemy", row["reply"])
    except Exception:
        pass


def list_reply_texts(db_path, user_id, kind):
    kind = _reply_kind(kind)
    ensure_reply_texts_table(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, text, created_at FROM user_reply_texts"
            " WHERE user_id = ? AND kind = ? ORDER BY id",
            (int(user_id), kind)).fetchall()
    if not rows and kind == "enemy":
        _migrate_legacy_enemy_reply(db_path, user_id)
        with _connect(db_path) as conn:
            rows = conn.execute(
                "SELECT id, text, created_at FROM user_reply_texts"
                " WHERE user_id = ? AND kind = ? ORDER BY id",
                (int(user_id), kind)).fetchall()
    return [dict(r) for r in rows]


def add_reply_text(db_path, user_id, kind, text):
    kind = _reply_kind(kind)
    text = (text or "").strip()
    if not text:
        raise ValueError("متن پاسخ خالی است")
    if len(text) > REPLY_TEXT_MAX_LEN:
        raise ValueError("متن پاسخ حداکثر ۵۰۰ کاراکتر است")
    ensure_reply_texts_table(db_path)
    with _connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM user_reply_texts"
            " WHERE user_id = ? AND kind = ?",
            (int(user_id), kind)).fetchone()["c"]
        if count >= REPLY_TEXT_MAX_COUNT:
            raise ValueError("حداکثر ۵۰ متن پاسخ می‌توانید داشته باشید")
        cur = conn.execute(
            "INSERT INTO user_reply_texts (user_id, kind, text, created_at)"
            " VALUES (?, ?, ?, datetime('now'))",
            (int(user_id), kind, text))
        return {"id": cur.lastrowid, "kind": kind, "text": text}


def delete_reply_text(db_path, user_id, kind, text_id=None, index=None):
    """Delete by row id, or by 1-based index in the user's list."""
    kind = _reply_kind(kind)
    ensure_reply_texts_table(db_path)
    if text_id is None and index is not None:
        items = list_reply_texts(db_path, user_id, kind)
        if not (1 <= int(index) <= len(items)):
            raise ValueError("شماره متن پیدا نشد")
        text_id = items[int(index) - 1]["id"]
    if text_id is None:
        raise ValueError("شناسه متن لازم است")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM user_reply_texts"
            " WHERE id = ? AND user_id = ? AND kind = ?",
            (int(text_id), int(user_id), kind))
    return cur.rowcount > 0


def edit_reply_text(db_path, user_id, kind, text, text_id=None, index=None):
    """ویرایش متن پاسخ دشمن/دوست با آیدی یا شماره لیست (۱-مبنا)."""
    kind = _reply_kind(kind)
    text = (text or "").strip()
    if not text:
        raise ValueError("متن پاسخ خالی است")
    if len(text) > REPLY_TEXT_MAX_LEN:
        raise ValueError("متن پاسخ حداکثر ۵۰۰ کاراکتر است")
    ensure_reply_texts_table(db_path)
    if text_id is None and index is not None:
        items = list_reply_texts(db_path, user_id, kind)
        if not (1 <= int(index) <= len(items)):
            raise ValueError("شماره متن پیدا نشد")
        text_id = items[int(index) - 1]["id"]
    if text_id is None:
        raise ValueError("شناسه متن لازم است")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "UPDATE user_reply_texts SET text = ?"
            " WHERE id = ? AND user_id = ? AND kind = ?",
            (text, int(text_id), int(user_id), kind))
        if not cur.rowcount:
            raise ValueError("متن پیدا نشد")
    return {"id": int(text_id), "kind": kind, "text": text}


# ─── Crypto market (plan §6) ──────────────────────────────────────────

# CoinGecko id -> (ticker symbol, display name, logo glyph)
COINS = [
    ("bitcoin", "BTC", "Bitcoin", "₿"),
    ("ethereum", "ETH", "Ethereum", "Ξ"),
    ("tether", "USDT", "Tether", "₮"),
    ("toncoin", "TON", "Toncoin", "💎"),
    ("tron", "TRX", "TRON", "◈"),
    ("solana", "SOL", "Solana", "◎"),
    ("binancecoin", "BNB", "BNB", "◆"),
    ("dogecoin", "DOGE", "Dogecoin", "Ð"),
    ("ripple", "XRP", "XRP", "✕"),
    ("litecoin", "LTC", "Litecoin", "Ł"),
    ("notcoin", "NOT", "Notcoin", "N"),
]
# Real coin logos (CoinGecko CDN). The markets endpoint already returns
# an "image" URL per coin; this map fills the gaps when the Binance
# fallback is used (Binance has no images) and for gold (Tether Gold
# coin logo). The frontend also has an onerror letter fallback, so a
# stale URL can never break the market page.
_CG_IMG = "https://assets.coingecko.com/coins/images/{}/large/{}"
COIN_IMAGE_FALLBACK = {
    "bitcoin": _CG_IMG.format(1, "bitcoin.png"),
    "ethereum": _CG_IMG.format(279, "ethereum.png"),
    "tether": _CG_IMG.format(325, "tether.png"),
    "toncoin": _CG_IMG.format(17980, "ton_symbol.png"),
    "tron": _CG_IMG.format(1094, "tron.png"),
    "solana": _CG_IMG.format(4128, "solana.png"),
    "binancecoin": _CG_IMG.format(825, "bnb.png"),
    "dogecoin": _CG_IMG.format(5, "dogecoin.png"),
    "ripple": _CG_IMG.format(44, "xrp.png"),
    "litecoin": _CG_IMG.format(2, "litecoin.png"),
    "gold": _CG_IMG.format(10672, "tether-gold.png"),
}

_CG_IDS = ",".join(c[0] for c in COINS)
_CG_BY_ID = {c[0]: c for c in COINS}

_MARKET_CACHE = {"ts": 0.0, "data": None}
_MARKET_TTL_SEC = 60
_USDT_IRR_CACHE = {"ts": 0.0, "rate": None}
_USD_AFN_CACHE = {"ts": 0.0, "rate": None}
_HTTP_TIMEOUT_SEC = 10


def _http_get_json(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "CiaNet-Self-MiniApp/1.0", "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_SEC) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_usd_to_toman():
    """USD -> Toman rate (cached 60s).

    Primary: CoinGecko USDT/IRR price (Toman = IRR / 10). CoinGecko
    does not serve IRR on the simple-price endpoint (it returns an
    empty object), so the fallback is the free open.er-api.com
    USD rates feed (rates.IRR / 10). Returns a float, or None when
    both lookups fail (caller then omits Toman prices).
    """
    now = time.time()
    if _USDT_IRR_CACHE["rate"] and now - _USDT_IRR_CACHE["ts"] < _MARKET_TTL_SEC:
        return _USDT_IRR_CACHE["rate"]
    rate = None
    try:
        data = _http_get_json(
            "https://api.coingecko.com/api/v3/simple/price"
            "?ids=tether&vs_currencies=irr"
        )
        irr = float((data.get("tether") or {}).get("irr") or 0)
        if irr > 0:
            rate = irr / 10.0
    except Exception:
        pass
    if rate is None:
        try:
            data = _http_get_json("https://open.er-api.com/v6/latest/USD")
            irr = float((data.get("rates") or {}).get("IRR") or 0)
            if irr > 0:
                rate = irr / 10.0
        except Exception:
            pass
    if rate:
        _USDT_IRR_CACHE.update({"ts": now, "rate": rate})
        return rate
    return _USDT_IRR_CACHE["rate"]


def _get_usd_to_afn():
    """USD -> Afghani (AFN) rate (cached 5 min, open.er-api.com).

    Returns a float or None; never raises. This is what lets every
    crypto price and the converter speak Afghani as well as Toman
    and USD (plan §31).
    """
    now = time.time()
    if _USD_AFN_CACHE["rate"] and now - _USD_AFN_CACHE["ts"] < 300:
        return _USD_AFN_CACHE["rate"]
    try:
        data = _http_get_json("https://open.er-api.com/v6/latest/USD")
        afn = float((data.get("rates") or {}).get("AFN") or 0)
        if afn > 0:
            _USD_AFN_CACHE.update({"ts": now, "rate": afn})
            return afn
    except Exception:
        pass
    return _USD_AFN_CACHE["rate"]


# ─── Currency converter: USD <-> AFN <-> Toman <-> crypto (§31) ───────
# Every unit is priced in USD (its "unit_usd"): USD=1, AFN=1/usd_afn,
# IRT (Toman)=1/usd_toman, a coin = its USD price. Converting is then
# amount * unit_usd[from] / unit_usd[to] — all directions, one pivot.
CONVERTER_FIAT = (
    ("USD", "دلار آمریکا", "$"),
    ("AFN", "افغانی", "؋"),
    ("IRT", "تومان", "تومان"),
)


def convert_amount(amount, from_code, to_code, unit_usd):
    """Pure converter math. ``unit_usd`` maps code -> USD value of 1
    unit. Returns the converted float, or None for unknown codes /
    bad amounts. No network — unit-testable in isolation."""
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return None
    frm = str(from_code or "").strip().upper()
    to = str(to_code or "").strip().upper()
    # Friendly aliases the bot/frontend may send.
    frm = {"TOMAN": "IRT", "IRR": "IRT", "AFGHANI": "AFN",
           "DOLLAR": "USD"}.get(frm, frm)
    to = {"TOMAN": "IRT", "IRR": "IRT", "AFGHANI": "AFN",
          "DOLLAR": "USD"}.get(to, to)
    a = (unit_usd or {}).get(frm)
    b = (unit_usd or {}).get(to)
    if not a or not b or a <= 0 or b <= 0:
        return None
    return amount * float(a) / float(b)


def _converter_unit_usd(market, usd_toman, usd_afn):
    unit = {"USD": 1.0}
    if usd_afn:
        unit["AFN"] = 1.0 / float(usd_afn)
    if usd_toman:
        unit["IRT"] = 1.0 / float(usd_toman)
    for it in (market or {}).get("items") or []:
        sym = str(it.get("symbol") or "").upper()
        price = it.get("price_usd")
        if sym and price:
            unit[sym] = float(price)
    return unit


def fetch_converter():
    """Converter snapshot: live USD/AFN/Toman rates + every coin.

    Shape: {ok, usd_toman, usd_afn, afn_toman, toman_afn, units:
    [{code,name_fa,symbol,unit_usd,image}], coins:[market items],
    updated_at, error}. Fails soft like the rest of the market code.
    """
    market = fetch_market()
    usd_toman = market.get("usd_to_toman") or _get_usd_to_toman()
    usd_afn = market.get("usd_to_afn") or _get_usd_to_afn()
    unit_usd = _converter_unit_usd(market, usd_toman, usd_afn)
    units = []
    for code, name_fa, symbol in CONVERTER_FIAT:
        if code in unit_usd:
            units.append({"code": code, "name_fa": name_fa,
                          "symbol": symbol, "unit_usd": unit_usd[code],
                          "image": None})
    for it in market.get("items") or []:
        sym = str(it.get("symbol") or "").upper()
        if sym in ("USD",) or sym not in unit_usd:
            continue
        units.append({"code": sym, "name_fa": it.get("name") or sym,
                      "symbol": sym, "unit_usd": unit_usd[sym],
                      "image": it.get("image")})
    afn_toman = (usd_toman / usd_afn) if (usd_toman and usd_afn) else None
    return {
        "ok": bool(usd_toman and usd_afn),
        "usd_toman": usd_toman,
        "usd_afn": usd_afn,
        "afn_toman": afn_toman,                      # 1 AFN = ? Toman
        "toman_afn": (1.0 / afn_toman) if afn_toman else None,
        "units": units,
        "coins": market.get("items") or [],
        "unit_usd": unit_usd,
        "updated_at": int(time.time()),
        "error": None if (usd_toman and usd_afn) else "fx_rate_unavailable",
    }


def _market_from_coingecko(usd_to_toman):
    url = (
        "https://api.coingecko.com/api/v3/coins/markets"
        f"?vs_currency=usd&ids={urllib.parse.quote(_CG_IDS)}"
        "&order=market_cap_desc&per_page=50&page=1"
        "&sparkline=true&price_change_percentage=24h"
    )
    data = _http_get_json(url)
    by_id = {d.get("id"): d for d in data if isinstance(d, dict)}
    items = []
    for cg_id, symbol, name, glyph in COINS:
        d = by_id.get(cg_id)
        if not d:
            continue
        price = d.get("current_price")
        spark = (d.get("sparkline_in_7d") or {}).get("price") or []
        items.append({
            "id": cg_id,
            "symbol": symbol,
            "name": name,
            "logo": glyph,
            "image": d.get("image"),
            "price_usd": price,
            "price_toman": (round(price * usd_to_toman) if price is not None and usd_to_toman else None),
            "change_24h": d.get("price_change_percentage_24h"),
            "high_24h": d.get("high_24h"),
            "low_24h": d.get("low_24h"),
            "market_cap": d.get("market_cap"),
            "volume_24h": d.get("total_volume"),
            "sparkline_7d": [float(p) for p in spark if p is not None],
        })
    if not items:
        raise ValueError("CoinGecko returned no coins")
    return items, "coingecko"


def _binance_items(symbols, usd_to_toman):
    """Build market items for the given tickers from Binance.

    Used both as the full fallback (all coins) and to fill in coins
    that CoinGecko omitted from its response (e.g. TON).
    """
    qs = urllib.parse.quote(json.dumps(
        [s + "USDT" for s in symbols if s != "USDT"]))
    tickers = None
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            tickers = _http_get_json(f"{host}/api/v3/ticker/24hr?symbols={qs}")
            break
        except Exception:
            continue
    if tickers is None:
        raise ValueError("Binance tickers unavailable")
    by_sym = {t.get("symbol"): t for t in tickers if isinstance(t, dict)}
    items = []
    for cg_id, symbol, name, glyph in COINS:
        if symbol not in symbols:
            continue
        if symbol == "USDT":
            items.append({
                "id": cg_id, "symbol": symbol, "name": name, "logo": glyph,
                "image": None, "price_usd": 1.0,
                "price_toman": (round(usd_to_toman) if usd_to_toman else None),
                "change_24h": 0.0, "high_24h": 1.0, "low_24h": 1.0,
                "market_cap": None, "volume_24h": None, "sparkline_7d": [],
            })
            continue
        t = by_sym.get(symbol + "USDT")
        if not t:
            continue
        try:
            price = float(t["lastPrice"])
        except (KeyError, TypeError, ValueError):
            continue
        spark = []
        try:
            klines = _http_get_json(
                "https://data-api.binance.vision/api/v3/klines"
                f"?symbol={symbol}USDT&interval=1d&limit=7"
            )
            spark = [float(k[4]) for k in klines if len(k) > 4]
        except Exception:
            spark = []
        try:
            change = float(t.get("priceChangePercent") or 0)
        except (TypeError, ValueError):
            change = None
        items.append({
            "id": cg_id,
            "symbol": symbol,
            "name": name,
            "logo": glyph,
            "image": None,
            "price_usd": price,
            "price_toman": (round(price * usd_to_toman) if usd_to_toman else None),
            "change_24h": change,
            "high_24h": _safe_float(t.get("highPrice")),
            "low_24h": _safe_float(t.get("lowPrice")),
            "market_cap": None,
            "volume_24h": _safe_float(t.get("quoteVolume")),
            "sparkline_7d": spark,
        })
    return items


def _market_from_binance(usd_to_toman):
    items = _binance_items([c[1] for c in COINS], usd_to_toman)
    if not items:
        raise ValueError("Binance returned no tickers")
    return items, "binance"


def _safe_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _simple_price_items(symbols, usd_to_toman):
    """Last-resort CoinGecko simple/price fill for coins the markets
    endpoint omitted or returned without a price (BNB empty card).
    Includes 24h change; never raises."""
    wanted = [c for c in COINS if c[1] in symbols]
    if not wanted:
        return []
    try:
        data = _http_get_json(
            "https://api.coingecko.com/api/v3/simple/price?ids="
            + urllib.parse.quote(",".join(c[0] for c in wanted))
            + "&vs_currencies=usd&include_24hr_change=true")
    except Exception:
        return []
    items = []
    for cg_id, symbol, name, glyph in wanted:
        d = data.get(cg_id) or {}
        price = _safe_float(d.get("usd"))
        if not price:
            continue
        items.append({
            "id": cg_id, "symbol": symbol, "name": name, "logo": glyph,
            "image": COIN_IMAGE_FALLBACK.get(cg_id), "price_usd": price,
            "price_toman": (round(price * usd_to_toman)
                            if usd_to_toman else None),
            "change_24h": _safe_float(d.get("usd_24h_change")),
            "high_24h": None, "low_24h": None, "market_cap": None,
            "volume_24h": None, "sparkline_7d": [],
        })
    return items


def fetch_market(usd_to_toman=None):
    """Fetch the crypto market snapshot (plan §6).

    Args:
        usd_to_toman: explicit USD->Toman rate; when None it is looked
            up from CoinGecko (USDT/IRR) and cached.

    Returns a dict that always has the shape::
        {"ok": bool, "items": [...], "usd_to_toman": float|None,
         "source": "coingecko"|"binance"|"cache"|None,
         "cached": bool, "error": str|None, "updated_at": epoch}
    Network failures never raise: on failure the last cached payload
    (if any) is returned with ok=False, otherwise an empty item list.
    Gold (XAU, 18K gram) comes from the Iranian market feed the bot
    itself uses (Navasan GitHub JSON) with a PAXG global fallback.
    """
    now = time.time()
    cached = _MARKET_CACHE["data"]
    if cached and now - _MARKET_CACHE["ts"] < _MARKET_TTL_SEC:
        out = dict(cached)
        out["cached"] = True
        return out
    if usd_to_toman is None:
        usd_to_toman = _get_usd_to_toman()
    items, source, error = None, None, None
    try:
        items, source = _market_from_coingecko(usd_to_toman)
    except Exception as e:
        error = f"coingecko_failed: {type(e).__name__}"
        try:
            items, source = _market_from_binance(usd_to_toman)
            error = None
        except Exception as e2:
            error = f"{error}; binance_failed: {type(e2).__name__}"
            items = None
    if items is None:
        # Fail soft: serve the stale cache when we have one.
        if cached:
            out = dict(cached)
            out.update({"ok": False, "cached": True, "error": error})
            return out
        return {
            "ok": False, "items": [], "usd_to_toman": usd_to_toman,
            "usd_to_afn": _get_usd_to_afn(), "afn_to_toman": None,
            "source": None, "cached": False, "error": error,
            "updated_at": int(now),
        }
    # CoinGecko sometimes omits a coin from its response (observed:
    # TON). Fill the gaps from Binance so the list stays complete.
    # Every canonical coin must render with a price: fill coins the
    # primary source omitted OR returned priceless (BNB empty-card bug)
    # from Binance, then CoinGecko simple/price, then the last cached
    # snapshot; only then a placeholder row (frontend shows a dash,
    # never a blank card).
    items = [it for it in items if it.get("price_usd")]
    present = {it["symbol"] for it in items}
    missing = [c[1] for c in COINS if c[1] not in present]
    if missing:
        for filler in (_binance_items, _simple_price_items):
            if not missing:
                break
            try:
                filled = [f for f in filler(missing, usd_to_toman)
                          if f.get("price_usd")]
            except Exception:
                filled = []
            if filled:
                items.extend(filled)
                present = {it["symbol"] for it in items}
                missing = [s for s in missing if s not in present]
                source = (source or "") + "+fill"
        if missing and cached:
            stale = {it["symbol"]: it for it in cached.get("items") or []
                     if it.get("price_usd")}
            for sym in list(missing):
                if sym in stale:
                    items.append(dict(stale[sym]))
                    missing.remove(sym)
        for cg_id, symbol, name, glyph in COINS:
            if symbol in missing:
                items.append({
                    "id": cg_id, "symbol": symbol, "name": name,
                    "logo": glyph, "image": COIN_IMAGE_FALLBACK.get(cg_id),
                    "price_usd": None, "price_toman": None,
                    "change_24h": None, "high_24h": None, "low_24h": None,
                    "market_cap": None, "volume_24h": None,
                    "sparkline_7d": [], "note": "price_unavailable",
                })
        order = {c[1]: i for i, c in enumerate(COINS)}
        items.sort(key=lambda it: order.get(it["symbol"], 99))
    missing_symbols = missing
    # USD + gold rows (plan §6: BTC..NOT + USD/IRR + gold).
    if usd_to_toman:
        items.append({
            "id": "usd", "symbol": "USD", "name": "US Dollar",
            "logo": "$", "image": None, "price_usd": 1.0,
            "price_toman": round(usd_to_toman),
            "change_24h": 0.0, "high_24h": None, "low_24h": None,
            "market_cap": None, "volume_24h": None, "sparkline_7d": [],
        })
    gold_toman, gold_usd = _fetch_gold_sync(usd_to_toman)
    items.append({
        "id": "gold", "symbol": "XAU", "name": "Gold 18K (gram)",
        "logo": "Au", "image": COIN_IMAGE_FALLBACK["gold"],
        "price_usd": gold_usd,
        "price_toman": gold_toman, "change_24h": None,
        "high_24h": None, "low_24h": None,
        "market_cap": None, "volume_24h": None, "sparkline_7d": [],
        "note": None if gold_toman else "gold_price_unavailable",
    })
    # Every coin shows its REAL logo: fill any missing image (Binance
    # fallback rows) from the CoinGecko CDN map.
    for it in items:
        if not it.get("image"):
            it["image"] = COIN_IMAGE_FALLBACK.get(it.get("id"))
    # Afghani price for every coin too (plan §31): USD price x USD/AFN.
    usd_to_afn = _get_usd_to_afn()
    for it in items:
        price = it.get("price_usd")
        it["price_afn"] = (round(float(price) * usd_to_afn)
                           if price is not None and usd_to_afn else None)
    payload = {
        "ok": True, "items": items, "usd_to_toman": usd_to_toman,
        "usd_to_afn": usd_to_afn,
        "afn_to_toman": (usd_to_toman / usd_to_afn)
                        if (usd_to_toman and usd_to_afn) else None,
        "source": source, "cached": False, "error": None,
        "missing_symbols": missing_symbols,
        "updated_at": int(now),
    }
    _MARKET_CACHE.update({"ts": now, "data": payload})
    return dict(payload)


# ─── Gold (Iranian market, sync) ──────────────────────────────────────

def _fetch_gold_sync(usd_to_toman):
    """Gold 18K gram price: (price_toman, price_usd) or (None, None).

    Primary: the same Navasan GitHub JSON the selfbot uses (Iranian
    market, Toman per gram of 18K gold, freshness-checked). Fallback:
    PAXG global price converted to an 18K gram. Never raises.
    """
    try:
        d = _http_get_json(
            "https://raw.githubusercontent.com/HosseinOdd/Navasan-API/main/data/gold.json")
        item = (d or {}).get("18ayar") or {}
        val = float(item.get("value") or 0)
        ts = item.get("date")
        fresh = True
        if ts:
            try:
                fresh = (time.time() - float(ts)) < 12 * 3600
            except (TypeError, ValueError):
                fresh = True
        if val > 0 and fresh:
            usd = (val / usd_to_toman) if usd_to_toman else None
            return round(val), usd
    except Exception:
        pass
    try:
        d = _http_get_json(
            "https://api.coingecko.com/api/v3/simple/price"
            "?ids=pax-gold&vs_currencies=usd")
        oz = float(d["pax-gold"]["usd"])
        gram_usd = oz / 31.1035 * 0.75  # 18K gram from troy ounce
        toman = round(gram_usd * usd_to_toman) if usd_to_toman else None
        return toman, gram_usd
    except Exception:
        return None, None


# ─── Weather: Kabul + Tehran (Open-Meteo, free, no key) ──────────────

_WEATHER_CACHE = {"ts": 0.0, "data": None}
_WEATHER_TTL_SEC = 1800
_WEATHER_CITIES = (
    ("Kabul", "کابل", 34.529, 69.171),
    ("Tehran", "تهران", 35.689, 51.389),
)
# Machine-readable condition + icon per WMO code, so every client
# (Mini App card, forecast rows, bot message) shows the SAME clear
# icon for cloudy / rain / snow / fog / thunder / clear etc.
_WMO_CONDITION = {
    0: ("clear", "☀️"), 1: ("mainly-clear", "🌤️"),
    2: ("partly-cloudy", "⛅"), 3: ("cloudy", "☁️"),
    45: ("fog", "🌫️"), 48: ("fog", "🌫️"),
    51: ("drizzle", "🌦️"), 53: ("drizzle", "🌦️"),
    55: ("drizzle", "🌦️"), 56: ("freezing-rain", "🌧️"),
    57: ("freezing-rain", "🌧️"), 61: ("rain", "🌧️"),
    63: ("rain", "🌧️"), 65: ("heavy-rain", "🌧️"),
    66: ("freezing-rain", "🌧️"), 67: ("freezing-rain", "🌧️"),
    71: ("snow", "🌨️"), 73: ("snow", "❄️"),
    75: ("heavy-snow", "❄️"), 77: ("snow", "🌨️"),
    80: ("showers", "🌦️"), 81: ("showers", "🌦️"),
    82: ("heavy-rain", "🌧️"), 85: ("snow-showers", "🌨️"),
    86: ("snow-showers", "🌨️"), 95: ("thunderstorm", "⛈️"),
    96: ("thunderstorm-hail", "⛈️"), 99: ("thunderstorm-hail", "⛈️"),
}


def weather_condition(code, is_day=1):
    """(condition_key, icon) for a WMO weather code. Clear nights
    get the moon; unknown codes fall back to a plain cloud."""
    try:
        code = int(code)
    except (TypeError, ValueError):
        return "cloudy", "☁️"
    key, icon = _WMO_CONDITION.get(code, ("cloudy", "☁️"))
    if code in (0, 1) and not is_day:
        return "clear-night", "🌙"
    return key, icon


_WMO_FA = {
    0: "آفتابی", 1: "عمدتاً آفتابی", 2: "نیمه‌ابری", 3: "ابری",
    45: "مه", 48: "مه یخ‌زده", 51: "نم‌نم باران", 53: "باران خفیف",
    55: "بارانی", 56: "باران یخ‌زده", 57: "باران یخ‌زده",
    61: "باران خفیف", 63: "بارانی", 65: "باران شدید",
    66: "باران یخ‌زده", 67: "باران یخ‌زده", 71: "برف خفیف",
    73: "برفی", 75: "برف شدید", 77: "دانه‌های برف",
    80: "رگبار خفیف", 81: "رگبار", 82: "رگبار شدید",
    85: "رگبار برف", 86: "رگبار برف شدید", 95: "رعدوبرق",
    96: "رعدوبرق و تگرگ", 99: "رعدوبرق و تگرگ",
}


def _weather_for(lat, lon, name_en="", name_fa="", country=""):
    """Current weather + 5-day forecast for one coordinate pair
    (Open-Meteo, free, no key). Returns a city dict or None."""
    d = _http_get_json(
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={float(lat)}&longitude={float(lon)}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,"
        "weather_code,wind_speed_10m,is_day"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max&forecast_days=5&timezone=auto")
    cur = (d or {}).get("current") or {}
    if not cur:
        return None
    code = cur.get("weather_code")
    daily = (d or {}).get("daily") or {}
    forecast = []
    for i, day in enumerate(daily.get("time") or []):
        def _at(key, i=i):
            vals = daily.get(key) or []
            return vals[i] if i < len(vals) else None
        fcode = _at("weather_code")
        _fcond, _ficon = weather_condition(fcode)
        forecast.append({
            "date": day, "code": fcode,
            "condition": _fcond, "icon": _ficon,
            "desc_fa": _WMO_FA.get(fcode, "—"),
            "max_c": _at("temperature_2m_max"),
            "min_c": _at("temperature_2m_min"),
            "rain_pct": _at("precipitation_probability_max"),
        })
    _cond, _icon = weather_condition(code, cur.get("is_day", 1))
    return {
        "name_en": name_en, "name_fa": name_fa or name_en,
        "country": country, "lat": float(lat), "lon": float(lon),
        "temp_c": cur.get("temperature_2m"),
        "feels_c": cur.get("apparent_temperature"),
        "humidity": cur.get("relative_humidity_2m"),
        "wind_kmh": cur.get("wind_speed_10m"),
        "is_day": cur.get("is_day"),
        "code": code, "condition": _cond, "icon": _icon,
        "desc_fa": _WMO_FA.get(code, "—"),
        "time": cur.get("time"), "forecast": forecast,
    }


def fetch_weather():
    """Current weather for Kabul and Tehran (Open-Meteo, 30-min cache).

    Fails soft: returns the stale cache or an empty city list with an
    error field; never raises.
    """
    now = time.time()
    cached = _WEATHER_CACHE["data"]
    if cached and now - _WEATHER_CACHE["ts"] < _WEATHER_TTL_SEC:
        out = dict(cached)
        out["cached"] = True
        return out
    cities = []
    error = None
    for name_en, name_fa, lat, lon in _WEATHER_CITIES:
        try:
            city = _weather_for(lat, lon, name_en, name_fa)
            if city:
                cities.append(city)
        except Exception as e:
            error = f"weather_failed: {type(e).__name__}"
    if not cities:
        if cached:
            out = dict(cached)
            out.update({"ok": False, "cached": True, "error": error})
            return out
        return {"ok": False, "cities": [], "cached": False,
                "error": error, "updated_at": int(now)}
    payload = {"ok": True, "cities": cities, "cached": False,
               "error": error, "updated_at": int(now)}
    _WEATHER_CACHE.update({"ts": now, "data": payload})
    return dict(payload)


def search_cities(query, count=8):
    """City search for the weather page (plan §31) via the Open-Meteo
    geocoding API. Returns [{name, name_fa, country, admin1, lat, lon,
    timezone}]; empty list on no match / network failure."""
    q = str(query or "").strip()
    if len(q) < 2:
        return []
    try:
        d = _http_get_json(
            "https://geocoding-api.open-meteo.com/v1/search?name="
            + urllib.parse.quote(q)
            + f"&count={int(count)}&language=fa&format=json")
    except Exception:
        return []
    out = []
    for r in (d or {}).get("results") or []:
        try:
            out.append({
                "name": r.get("name") or "",
                "name_fa": r.get("name") or "",
                "country": r.get("country") or "",
                "country_code": r.get("country_code") or "",
                "admin1": r.get("admin1") or "",
                "lat": float(r["latitude"]), "lon": float(r["longitude"]),
                "timezone": r.get("timezone") or "",
            })
        except (KeyError, TypeError, ValueError):
            continue
    return out


def fetch_weather_at(lat, lon, name=""):
    """Weather for the user's own location / a searched city (§31).

    Coordinates come from Telegram LocationManager or the browser
    geolocation (only with the user's permission, handled in the
    frontend). Fails soft with ok=False; never raises.
    """
    try:
        lat = float(lat); lon = float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("coords out of range")
    except (TypeError, ValueError):
        return {"ok": False, "city": None, "error": "bad_coordinates",
                "updated_at": int(time.time())}
    try:
        city = _weather_for(lat, lon, name, name)
    except Exception as e:
        return {"ok": False, "city": None,
                "error": f"weather_failed: {type(e).__name__}",
                "updated_at": int(time.time())}
    if not city:
        return {"ok": False, "city": None, "error": "no_weather_data",
                "updated_at": int(time.time())}
    if not city.get("name_fa"):
        city["name_fa"] = "منطقه‌ی شما"
        city["name_en"] = "Your location"
    return {"ok": True, "city": city, "error": None,
            "updated_at": int(time.time())}


# ─── Fiat currency rates (open.er-api.com, free, no key) ─────────────

_FIAT_CACHE = {"ts": 0.0, "data": None}
_FIAT_TTL_SEC = 1800
_FIAT_CODES = (
    ("USD", "دلار آمریکا", "$"),
    ("EUR", "یورو", "€"),
    ("GBP", "پوند انگلیس", "£"),
    ("AED", "درهم امارات", "د.إ"),
    ("TRY", "لیر ترکیه", "₺"),
    ("AFN", "افغانی", "؋"),
    ("CNY", "یوان چین", "¥"),
    ("JPY", "ین ژاپن", "¥"),
)


def fetch_fiat():
    """Fiat rates with Toman prices (30-min cache, fails soft).

    Source: open.er-api.com USD rates. ``price_toman`` is the Toman
    price of one unit of the currency (USD/Toman from IRR / 10).
    """
    now = time.time()
    cached = _FIAT_CACHE["data"]
    if cached and now - _FIAT_CACHE["ts"] < _FIAT_TTL_SEC:
        out = dict(cached)
        out["cached"] = True
        return out
    try:
        d = _http_get_json("https://open.er-api.com/v6/latest/USD")
        rates = (d or {}).get("rates") or {}
        irr = float(rates.get("IRR") or 0)
        if irr <= 0:
            raise ValueError("no IRR rate")
        usd_toman = irr / 10.0
        usd_afn = float(rates.get("AFN") or 0) or None
        out_rates = []
        for code, name_fa, symbol in _FIAT_CODES:
            per_usd = float(rates.get(code) or 0)
            if per_usd <= 0:
                continue
            out_rates.append({
                "code": code, "name_fa": name_fa, "symbol": symbol,
                "per_usd": per_usd,
                "price_toman": round(usd_toman / per_usd),
                # Afghani price of one unit too (plan §31 converter).
                "price_afn": (round(usd_afn / per_usd, 2)
                              if usd_afn else None),
            })
        if not out_rates:
            raise ValueError("no fiat rates")
        payload = {"ok": True, "usd_toman": round(usd_toman),
                   "usd_afn": usd_afn,
                   "afn_toman": (usd_toman / usd_afn) if usd_afn else None,
                   "rates": out_rates, "cached": False, "error": None,
                   "updated_at": int(now)}
        _FIAT_CACHE.update({"ts": now, "data": payload})
        return dict(payload)
    except Exception as e:
        if cached:
            out = dict(cached)
            out.update({"ok": False, "cached": True,
                        "error": f"fiat_failed: {type(e).__name__}"})
            return out
        return {"ok": False, "usd_toman": None, "usd_afn": None,
                "afn_toman": None, "rates": [],
                "cached": False, "error": f"fiat_failed: {type(e).__name__}",
                "updated_at": int(now)}


# ─── Price alerts + favorite coins ────────────────────────────────────

def _ensure_market_tables(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS price_alerts ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, "
        "symbol TEXT NOT NULL, target_usd REAL NOT NULL, "
        "direction TEXT NOT NULL DEFAULT 'above', "
        "created_at INTEGER NOT NULL, triggered_at INTEGER, "
        "notified INTEGER NOT NULL DEFAULT 0)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS user_favorites ("
        "user_id INTEGER NOT NULL, symbol TEXT NOT NULL, "
        "created_at INTEGER NOT NULL, PRIMARY KEY (user_id, symbol))")


def list_price_alerts(db_path, user_id):
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        rows = conn.execute(
            "SELECT id, symbol, target_usd, direction, created_at, "
            "triggered_at FROM price_alerts WHERE user_id = ? "
            "ORDER BY id DESC LIMIT 50", (int(user_id),)).fetchall()
    return [dict(r) for r in rows]


def add_price_alert(db_path, user_id, symbol, target_usd, direction):
    symbol = str(symbol or "").strip().upper()[:12]
    direction = "below" if str(direction).lower() == "below" else "above"
    target = float(target_usd)
    if not symbol or target <= 0:
        raise ValueError("symbol/target invalid")
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        count = conn.execute(
            "SELECT COUNT(*) FROM price_alerts WHERE user_id = ? "
            "AND triggered_at IS NULL", (int(user_id),)).fetchone()[0]
        if count >= 20:
            raise ValueError("حداکثر ۲۰ هشدار فعال")
        cur = conn.execute(
            "INSERT INTO price_alerts (user_id, symbol, target_usd, "
            "direction, created_at) VALUES (?, ?, ?, ?, ?)",
            (int(user_id), symbol, target, direction, int(time.time())))
        conn.commit()
        alert_id = cur.lastrowid
    return {"id": alert_id, "symbol": symbol, "target_usd": target,
            "direction": direction}


def delete_price_alert(db_path, user_id, alert_id):
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        conn.execute("DELETE FROM price_alerts WHERE id = ? AND user_id = ?",
                     (int(alert_id), int(user_id)))
        conn.commit()
    return list_price_alerts(db_path, user_id)


def evaluate_price_alerts(db_path, items):
    """Mark alerts whose target was crossed; return newly triggered.

    ``items`` is the market item list (symbol + price_usd). Each
    returned alert dict has user_id/symbol/target_usd/direction and
    the crossing ``price_usd``. The caller notifies the user and then
    calls mark_alerts_notified.
    """
    prices = {}
    for it in items or []:
        sym = str(it.get("symbol") or "").upper()
        price = it.get("price_usd")
        if sym and price is not None:
            try:
                prices[sym] = float(price)
            except (TypeError, ValueError):
                pass
    if not prices:
        return []
    triggered = []
    now = int(time.time())
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        rows = conn.execute(
            "SELECT id, user_id, symbol, target_usd, direction "
            "FROM price_alerts WHERE triggered_at IS NULL").fetchall()
        for r in rows:
            price = prices.get(str(r["symbol"]).upper())
            if price is None:
                continue
            hit = (price >= r["target_usd"] if r["direction"] == "above"
                   else price <= r["target_usd"])
            if hit:
                conn.execute(
                    "UPDATE price_alerts SET triggered_at = ? WHERE id = ?",
                    (now, r["id"]))
                d = dict(r)
                d["price_usd"] = price
                triggered.append(d)
        conn.commit()
    return triggered


def mark_alerts_notified(db_path, alert_ids):
    if not alert_ids:
        return
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        conn.executemany(
            "UPDATE price_alerts SET notified = 1 WHERE id = ?",
            [(int(i),) for i in alert_ids])
        conn.commit()


def list_favorites(db_path, user_id):
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        rows = conn.execute(
            "SELECT symbol FROM user_favorites WHERE user_id = ? "
            "ORDER BY created_at", (int(user_id),)).fetchall()
    return [r["symbol"] for r in rows]


def toggle_favorite(db_path, user_id, symbol):
    symbol = str(symbol or "").strip().upper()[:12]
    if not symbol:
        raise ValueError("symbol invalid")
    with _connect(db_path) as conn:
        _ensure_market_tables(conn)
        exists = conn.execute(
            "SELECT 1 FROM user_favorites WHERE user_id = ? AND symbol = ?",
            (int(user_id), symbol)).fetchone()
        if exists:
            conn.execute(
                "DELETE FROM user_favorites WHERE user_id = ? AND symbol = ?",
                (int(user_id), symbol))
        else:
            conn.execute(
                "INSERT OR IGNORE INTO user_favorites "
                "(user_id, symbol, created_at) VALUES (?, ?, ?)",
                (int(user_id), symbol, int(time.time())))
        conn.commit()
    return list_favorites(db_path, user_id)


# ─── Clean-IP test: geo lookup of the user's own IP (plan §31) ────────
# Providers (free, no key): ipwho.is (HTTPS) primary, ipapi.co (HTTPS)
# fallback; ip-api.com best-effort for proxy/hosting/mobile flags.
# Only the requesting user's own IP is looked up from the Mini App;
# the bot command may look up an IP the user typed. Never raises.

def _flag_emoji(country_code):
    cc = str(country_code or "").strip().upper()
    if len(cc) != 2 or not cc.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc)


def fetch_ip_info(ip=None):
    """Geo-IP info + clean verdict for ``ip`` (None = caller's own
    public IP as seen by the provider, used by the bot command).

    Returns {ok, ip, country, country_code, flag, region, city,
    postal, address, lat, lon, timezone, isp, org, asn, proxy,
    hosting, mobile, clean, verdict_fa, error, updated_at}.
    Private/reserved IPs are reported honestly, not looked up.
    """
    ip = str(ip or "").strip()
    if ip:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return {"ok": False, "ip": ip, "error": "bad_ip",
                    "verdict_fa": "آی‌پی معتبر نیست",
                    "updated_at": int(time.time())}
        if addr.is_private or addr.is_loopback or addr.is_reserved \
                or addr.is_link_local or addr.is_unspecified:
            return {"ok": False, "ip": ip, "error": "private_ip",
                    "clean": None,
                    "verdict_fa": "آی‌پی خصوصی/محلی است — موقعیت عمومی ندارد",
                    "updated_at": int(time.time())}
    info = {"ok": False, "ip": ip or None, "error": None,
            "updated_at": int(time.time())}
    # 1) ipwho.is (HTTPS, no key)
    try:
        url = "https://ipwho.is/" + urllib.parse.quote(ip)
        d = _http_get_json(url)
        if d and d.get("success"):
            conn = d.get("connection") or {}
            tz = d.get("timezone") or {}
            info.update({
                "ok": True, "ip": d.get("ip") or ip,
                "country": d.get("country"), "country_code": d.get("country_code"),
                "region": d.get("region"), "city": d.get("city"),
                "postal": d.get("postal"), "lat": d.get("latitude"),
                "lon": d.get("longitude"),
                "timezone": tz.get("id") if isinstance(tz, dict) else tz,
                "isp": conn.get("isp"), "org": conn.get("org"),
                "asn": conn.get("asn"),
            })
    except Exception:
        pass
    # 2) ipapi.co fallback / fill gaps (HTTPS, no key)
    if not info.get("ok") or not info.get("postal"):
        try:
            url = ("https://ipapi.co/" + urllib.parse.quote(ip) + "/json/"
                   if ip else "https://ipapi.co/json/")
            d = _http_get_json(url)
            if d and not d.get("error"):
                info.update({
                    "ok": True,
                    "ip": info.get("ip") or d.get("ip"),
                    "country": info.get("country") or d.get("country_name"),
                    "country_code": info.get("country_code") or d.get("country_code"),
                    "region": info.get("region") or d.get("region"),
                    "city": info.get("city") or d.get("city"),
                    "postal": info.get("postal") or d.get("postal"),
                    "lat": info.get("lat") if info.get("lat") is not None else d.get("latitude"),
                    "lon": info.get("lon") if info.get("lon") is not None else d.get("longitude"),
                    "timezone": info.get("timezone") or d.get("timezone"),
                    "isp": info.get("isp") or d.get("org"),
                    "org": info.get("org") or d.get("org"),
                    "asn": info.get("asn") or d.get("asn"),
                })
        except Exception:
            pass
    if not info.get("ok"):
        info["error"] = "ip_lookup_failed"
        info["verdict_fa"] = "اطلاعات آی‌پی دریافت نشد — دوباره تلاش کنید"
        return info
    # 3) Proxy / hosting / mobile flags (best effort, ip-api.com).
    info.update({"proxy": None, "hosting": None, "mobile": None})
    try:
        target = info.get("ip") or ip
        d = _http_get_json(
            "http://ip-api.com/json/" + urllib.parse.quote(str(target))
            + "?fields=status,proxy,hosting,mobile,zip,isp,org,as")
        if d and d.get("status") == "success":
            info["proxy"] = bool(d.get("proxy"))
            info["hosting"] = bool(d.get("hosting"))
            info["mobile"] = bool(d.get("mobile"))
            info["postal"] = info.get("postal") or d.get("zip")
            info["isp"] = info.get("isp") or d.get("isp")
            info["org"] = info.get("org") or d.get("org")
    except Exception:
        pass
    # Clean verdict: proxy/VPN or datacenter hosting = not clean.
    if info.get("proxy"):
        info["clean"] = False
        info["verdict_fa"] = "پروکسی/VPN شناسایی شد — آی‌پی تمیز نیست"
    elif info.get("hosting"):
        info["clean"] = False
        info["verdict_fa"] = "آی‌پی دیتاسنتر/سرور است — برای استفاده‌ی عادی تمیز نیست"
    elif info.get("proxy") is False and info.get("hosting") is False:
        info["clean"] = True
        info["verdict_fa"] = "آی‌پی تمیز است ✓"
    else:
        info["clean"] = None
        info["verdict_fa"] = "وضعیت تمیزی آی‌پی مشخص نشد"
    # IP security / cleanliness score (heuristic, honest label).
    _score = 100; _risks = []
    if info.get("proxy"):
        _score -= 55; _risks.append("پروکسی/VPN شناسایی شد")
    if info.get("hosting"):
        _score -= 35; _risks.append("آی‌پی دیتاسنتر/سرور است")
    if info.get("proxy") is None and info.get("hosting") is None:
        _score = None; _risks.append("پرچم پروکسی/دیتاسنتر در دسترس نبود")
    if info.get("mobile"):
        _risks.append("اتصال موبایل")
    info["security_score"] = _score
    info["security_level_fa"] = (
        "نامشخص" if _score is None else
        "امن و تمیز" if _score >= 90 else
        "متوسط" if _score >= 60 else "پرخطر / ناتمیز")
    info["security_risks_fa"] = _risks
    info["flag"] = _flag_emoji(info.get("country_code"))
    parts = [info.get("city"), info.get("region"), info.get("country")]
    info["address"] = "، ".join(str(x) for x in parts if x)
    return info


# ─── Internet speed test (server side, for panel / dot command) ─────
# Mini App measures the *user's* connection against this server via
# /api/miniapp/speedtest/* ; panel & .تست سرعت measure the *server's*
# connection against Cloudflare's public speed endpoints and label it
# honestly as server speed. Never raises.
def run_server_speed_test(download_bytes=10_000_000,
                          upload_bytes=5_000_000):
    import urllib.request as _rq
    out = {"ok": False, "ping_ms": None, "jitter_ms": None,
           "download_mbps": None, "upload_mbps": None,
           "server": "Cloudflare", "updated_at": int(time.time())}
    # ping: several tiny requests, min + jitter
    _times = []
    for _ in range(5):
        try:
            _t0 = time.perf_counter()
            with _rq.urlopen(
                    "https://speed.cloudflare.com/__down?bytes=0",
                    timeout=10) as _r:
                _r.read()
            _times.append((time.perf_counter() - _t0) * 1000)
        except Exception:
            pass
    if _times:
        out["ping_ms"] = round(min(_times), 1)
        out["jitter_ms"] = round(max(_times) - min(_times), 1)
    # download
    try:
        _t0 = time.perf_counter(); _got = 0
        with _rq.urlopen(
                "https://speed.cloudflare.com/__down?bytes="
                + str(int(download_bytes)), timeout=30) as _r:
            while True:
                _chunk = _r.read(262144)
                if not _chunk:
                    break
                _got += len(_chunk)
        _dt = max(time.perf_counter() - _t0, 0.001)
        if _got:
            out["download_mbps"] = round(_got * 8 / _dt / 1e6, 2)
            out["download_bytes"] = _got
    except Exception:
        pass
    # upload
    try:
        _payload = b"\0" * int(upload_bytes)
        _req = _rq.Request("https://speed.cloudflare.com/__up",
                           data=_payload, method="POST",
                           headers={"Content-Type":
                                    "application/octet-stream"})
        _t0 = time.perf_counter()
        with _rq.urlopen(_req, timeout=30) as _r:
            _r.read()
        _dt = max(time.perf_counter() - _t0, 0.001)
        out["upload_mbps"] = round(len(_payload) * 8 / _dt / 1e6, 2)
        out["upload_bytes"] = len(_payload)
    except Exception:
        pass
    out["ok"] = any(out.get(k) is not None for k in
                    ("ping_ms", "download_mbps", "upload_mbps"))
    return out
