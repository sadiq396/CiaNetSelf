"""
web_panel.py — CiaNet Self Mini App Backend (FastAPI)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

بک‌اند مینی‌اپ CiaNet Self ᵛ¹ˑ⁶: فقط APIهای /api/miniapp/* (ورود با
هویت تلگرام، بدون رمز) و /api/health. مدیریت کامل داخل مینی‌اپ
(بخش ادمین) و ربات ادمین است. ریشه‌ی دامنه و مسیرهای قدیمی به
/miniapp/ ریدایرکت می‌شوند.

Run:
  uvicorn web_panel:app --host 127.0.0.1 --port 8000
"""

import asyncio
import hashlib
import hmac
import json
import os
# v2.23.7 (AUDIT-46 #3): re در سطح ماژول import نشده بود ولی
# version_rollback از re.fullmatch استفاده می‌کند (از v2.23.5) — هر
# rollbackِ واقعی با NameError → 500 شکست می‌خورد؛ تست رفتاری T37 گرفت.
import re
import secrets
import shutil
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure project dir on path
_PROJECT_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(_PROJECT_DIR))

from fastapi import FastAPI, HTTPException, Request, Response, Depends, status
# v2.13.0 (DEBUG-2 CSRF): Header dependency for X-CSRF-Token validation.
# به‌عنوان _Header import شده تا با HTML <header> که در template‌ها ممکنه
# تعریف بشه، تداخل نداشته باشه.
from fastapi import Header as _Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sqlite3

# lazy import main module to avoid circular imports / heavy startup
_main_mod = None
def _main():
    global _main_mod
    if _main_mod is None:
        import main as _m
        _main_mod = _m
    return _main_mod


def _core():
    """
    v2.22.2 (AUDIT-40): ماژولِ زنده‌ی cianet.core — همان instance ای که
    بات و همه‌ی گیت‌های runtime (مثل _MAINTENANCE_MODE در ensure_started)
    از آن می‌خوانند. uvicorn در همان پروسه‌ی بات اجرا می‌شود، پس نوشتن
    روی این ماژول بلافاصله روی گیت‌های واقعی اثر می‌گذارد.
    """
    global _core_mod
    if _core_mod is None:
        import cianet.core as _c
        _core_mod = _c
    return _core_mod


_core_mod = None


# PATCH (TEST-G9-ANALYTICS FIX-F): track panel startup time so /api/health
# can report real uptime. Without this, /api/health always said "ok"
# regardless of whether the DB was reachable or accounts were running —
# a silent no-op for monitoring.
_PANEL_START_TIME = time.time()


# ─── Configuration ────────────────────────────────────────────────────

# CORS: dev + production
ALLOWED_ORIGINS = os.environ.get("PANEL_CORS_ORIGINS", "http://localhost:3000").split(",")
# v2.23.6 (AUDIT-43 43-d#9): «*» با allow_credentials خطرناک است — starlette
# هر origin ای را reflect می‌کند و cookie-authenticated API از هر سایتی
# قابلِ فراخوانی می‌شود. اگر اپراتور چنین ست کرد، بالا نیاییم (fail-fast)
# تا «فیکسِ CORS» ناشیانه کلِ پنل را باز نکند.
if "*" in [o.strip() for o in ALLOWED_ORIGINS]:
    raise RuntimeError(
        "PANEL_CORS_ORIGINS='*' با allow_credentials مجاز نیست — "
        "origin های واقعی را صریح فهرست کن (با کاما جدا)."
    )

DATA_DIR = _main().DATA_DIR if hasattr(_main(), 'DATA_DIR') else (_PROJECT_DIR / "data")
SAAS_DB = _main().DB_PATH if hasattr(_main(), 'DB_PATH') else (DATA_DIR / "saas.db")




# ─── FastAPI app ─────────────────────────────────────────────────────
app = FastAPI(
    title="CiaNet Self Mini App API",
    description="Backend API for the CiaNet Self Mini App",
    version="1.4.0",
    # v2.14.2 (T4 deviation / §13.8): کنترلِ مستندِ PANEL_DOCS_ENABLED که
    # در v2.14.0 ادعا شده بود ولی پیاده نشده بود — حالا با 0 شدنِ env،
    # docs/redoc/openapi همه غیرفعال می‌شوند.
    docs_url=("/api/docs" if os.environ.get("PANEL_DOCS_ENABLED", "0").strip() == "1" else None),
    redoc_url=("/api/redoc" if os.environ.get("PANEL_DOCS_ENABLED", "0").strip() == "1" else None),
    openapi_url=("/openapi.json" if os.environ.get("PANEL_DOCS_ENABLED", "0").strip() == "1" else None),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in ALLOWED_ORIGINS],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


# v2.23.6 (AUDIT-43 43-d#10): هدرهای امنیتیِ پایه — nosniff و clickjacking
# و referrer برای همهٔ پاسخ‌ها (API + استاتیک). HSTS عمداً نیست چون پشتِ
# TLS-terminator (مانند Nginx) بسته به روش استقرار تنظیم می‌شود.
@app.middleware("http")
async def _security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


async def _price_alert_checker():
    """Notify users when a price alert target is crossed.

    Runs every 3 minutes; uses the 60s-cached market snapshot (so it
    adds almost no upstream traffic) and the existing ADMIN_BOT_TOKEN
    via the Bot API. All errors are swallowed with a log line.
    """
    import json as _json
    import urllib.request as _ur
    while True:
        try:
            await asyncio.sleep(180)
            api = _miniapp_api()
            market = await asyncio.to_thread(api.fetch_market)
            items = (market or {}).get("items") or []
            if not items:
                continue
            triggered = api.evaluate_price_alerts(_miniapp_db_path(), items)
            if not triggered:
                continue
            token = ""
            try:
                token = getattr(_main(), "ADMIN_BOT_TOKEN", "") or ""
            except Exception:
                token = ""
            token = token or os.environ.get("ADMIN_BOT_TOKEN", "")
            notified = []
            for alert in triggered:
                if token:
                    arrow = "بالاتر رفت از" if alert["direction"] == "above" else "پایین‌تر آمد از"
                    text = (f"🔔 هشدار قیمت {alert['symbol']}\n"
                            f"قیمت به ${alert['price_usd']:,.4f} رسید و {arrow} "
                            f"${alert['target_usd']:,.4f} عبور کرد.")
                    try:
                        def _send():
                            req = _ur.Request(
                                f"https://api.telegram.org/bot{token}/sendMessage",
                                data=_json.dumps({
                                    "chat_id": alert["user_id"],
                                    "text": text,
                                }).encode("utf-8"),
                                headers={"Content-Type": "application/json"})
                            with _ur.urlopen(req, timeout=10) as resp:
                                resp.read()
                        await asyncio.to_thread(_send)
                    except Exception as e:
                        print(f"⚠️ [price-alert] notify failed: {type(e).__name__}")
                        continue
                notified.append(alert["id"])
            api.mark_alerts_notified(_miniapp_db_path(), notified)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"⚠️ [price-alert] checker error: {type(e).__name__}: {e}")


@app.on_event("startup")
async def _startup():
    _port = os.environ.get("PORT", "").strip() or os.environ.get("CIANET_PANEL_PORT", "8000")
    print(f"🌐 CiaNet Self Mini App API on port {_port} (/miniapp/)", flush=True)
    print(f"   CORS origins: {ALLOWED_ORIGINS}", flush=True)
    print(f"   Data dir: {DATA_DIR}", flush=True)
    # Price-alert checker (Mini App market): every 3 minutes compare
    # open alerts with the cached market snapshot and notify the user
    # through the main bot. Fully guarded — a failure here must never
    # affect the Mini App.
    try:
        asyncio.create_task(_price_alert_checker())
    except Exception:
        pass


@app.exception_handler(Exception)
async def _global_exc_handler(request: Request, exc: Exception):
    # v2.13.0 (DEBUG-2 EXC-LEAK): قبلاً str(exc)[:200] به کلاینت نشون داده
    # می‌شد که می‌توانست schema دیتابیس، مسیر فایل، یا stack trace رو لو بده.
    # حالا: فقط لاگ سرور-side، پیام عمومی به کلاینت.
    import traceback
    import secrets as _sec
    # Generate a unique error ID so admin can correlate with server logs
    _err_id = _sec.token_hex(8)
    print(f"❌ [web_panel][{_err_id}] {request.method} {request.url.path}: {type(exc).__name__}: {exc}")
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error_id": _err_id,
            "message": "خطای داخلی سرور — با پشتیبانی تماس بگیرید و کد خطا را ارائه دهید.",
        },
    )


# ─── Auth endpoints ──────────────────────────────────────────────────
# v2.12.31 (DEBUG-1 MEDIUM-5): Rate-limiting برای admin login.
# قبلاً هیچ rate-limit نبود و admin password می‌توانست brute-force شود.
# حالا: 5 تلاش ناموفق در 5 دقیقه → 15 دقیقه block.
_login_failures: Dict[str, list] = {}  # ip → [timestamps]
_LOGIN_FAIL_WINDOW = 300   # 5 minutes
_LOGIN_FAIL_THRESHOLD = 5  # 5 failures
_LOGIN_BLOCK_DURATION = 900  # 15 minutes block
_login_blocks: Dict[str, float] = {}  # ip → block_until


def _get_client_ip(request: Request) -> str:
    """Extract client IP — XFF فقط از trusted proxies (§13.9 / §20.12).

    v2.14.2 (BUG-12w): قبلاً leftmost X-Forwarded-For بدون هیچ چکِ trust
    برگردانده می‌شد که هر کلاینتی می‌توانست جعلش کند (rate-limit bypass /
    brute-force از پشت reverse proxy). حالا: فقط اگر request.client.host
    یک trusted proxy از env PANEL_TRUSTED_PROXIES باشد، XFF خوانده می‌شود
    و rightmost non-trusted hop برگردانده می‌شود؛ در غیر این صورت خودِ
    request.client.host.
    """
    trusted_proxies = [p.strip() for p in os.environ.get(
        "PANEL_TRUSTED_PROXIES", "127.0.0.1,::1").split(",") if p.strip()]
    # v2.23.9 (AUDIT-47 51-a#11): strip مثل ALLOWED_ORIGINS — قبلاً
    # «127.0.0.1, ::1» (با فاصله) ورودیِ ::1 را بی‌صدا غیرفعال می‌کرد.
    if request.client and request.client.host in trusted_proxies:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            # Use rightmost non-trusted hop
            for hop in reversed(fwd.split(",")):
                hop = hop.strip()
                if hop not in trusted_proxies:
                    return hop
    return request.client.host if request.client else "unknown"








# ─── Health check (public) ───────────────────────────────────────────
@app.api_route("/api/health", methods=["GET", "HEAD"])
async def health():
    info = {"status": "ok"}
    try:
        m = _main()
        with m._conn() as c:
            c.execute("SELECT 1").fetchone()
    except Exception as e:
        info["status"] = "degraded"
        print(f"❌ [health] DB ping failed: {type(e).__name__}: {e}")
    return info


# v2.9.4: محاسبه‌ی روزهای باقی‌مانده از اشتراک
def _calc_days_left(sub: dict) -> int:
    if not sub:
        return 0
    try:
        from datetime import datetime
        expire_str = sub.get("expire_date")
        if not expire_str:
            return 0
        expire = datetime.fromisoformat(expire_str.replace("Z", ""))
        now = datetime.utcnow()
        delta = (expire - now).days
        return max(0, delta)
    except Exception:
        return 0


# ─── v2.9.7: Phase 3 — Analytics API ────────────────────────────────────


# ─── End Phase 3 ────────────────────────────────────────────────────────


# ─── v2.9.8: Phase 4 — Iranian payment gateway (Zarinpal) ──────────────


# v2.12.9 (QA-USER): صفحات فارسی HTML به‌جای JSON خام برای کاربرِ غیرتکنیکال.
# قبل از این patch، کاربر بعد از پرداخت Zarinpal/Zibal یه صفحه‌ی سفید با
# JSON خام می‌دید — حالا یه صفحه‌ی حرفه‌ای فارسی می‌بینه و توی تلگرام هم
# تایید می‌گیره.
# v2.12.10 (QA2-EXPERT/QA2-DEBUG UX2): ref_id و reason با html.escape
# پوشانده می‌شن تا اگه Zarinpal/Zibal رشته‌ی حاوی HTML کاراکتر برگردوند،
# صفحه XSS نشه. None هم به‌جای نمایش «None»، «-» نشون داده می‌شه.
from starlette.responses import HTMLResponse as _HTMLResponse
import html as _html_module


# ─── End Phase 4 ────────────────────────────────────────────────────────


# ─── v2.9.9: Phase 5 — Scheduling + Auto-reply + Affiliate ──────────────


# ─── End Phase 5 ────────────────────────────────────────────────────────


# ─── v2.8.5: Account Settings + Chat API ─────────────────────────────
# این endpoint‌ها به Telethon client زنده نیاز دارند — فقط وقتی کار می‌کنند
# که web_panel در همین پروسه‌ی selfbot اجرا شود (embed mode).


# ─── v2.8.4: Live Session API — user picks a selfbot & enters "control mode" ───
# کاربر بعد از لاگین با لایسنس، اکانت‌های self خودش رو می‌بینه. روی هر کدام
# بزنه تا وارد «حالت کنترل» بشه — بدون نیاز به کد تلگرام یا لایسنس دوباره.
# این یه session موقت می‌سازه که فقط برای همون اکانت اجرا می‌شه.


# ══════════════════════════════════════════════════════════════════
# Mini App API — /api/miniapp/* (CiaNet Self v2, plan §1/§5/§6/§10/§14/§16)
# Backend only. Auth: Telegram initData (header X-Telegram-Init-Data,
# validated against BOTH existing bot tokens from core — ADMIN_BOT_TOKEN
# and HELPER_BOT_TOKEN, never hardcoded — because the Mini App may be
# opened from the main bot or the support/helper bot and Telegram signs
# initData with that bot's token), falling back to the existing
# user session cookie, then the admin session cookie (so the Mini App
# also works when opened from the panel). No existing route is changed.
# ══════════════════════════════════════════════════════════════════

_miniapp_api_mod = None


def _miniapp_api():
    """Lazy import of cianet.miniapp_api (pure stdlib helpers)."""
    global _miniapp_api_mod
    if _miniapp_api_mod is None:
        from cianet import miniapp_api as _ma
        _miniapp_api_mod = _ma
    return _miniapp_api_mod


def _miniapp_db_path() -> str:
    return str(SAAS_DB)


_MINIAPP_SELF_CONTROL_PREFIXES = (
    "/api/miniapp/clock", "/api/miniapp/chats", "/api/miniapp/accounts",
    "/api/miniapp/format-mode", "/api/miniapp/translate-settings",
    "/api/miniapp/copy", "/api/miniapp/delete-my",
    "/api/miniapp/music",
    "/api/miniapp/deleted-cleanup", "/api/miniapp/inactive-cleanup",
    "/api/miniapp/tracker", "/api/miniapp/self-features",
    "/api/miniapp/presence", "/api/miniapp/reply-texts",
    "/api/miniapp/kw-reply", "/api/miniapp/scheduled",
    "/api/miniapp/story-save", "/api/miniapp/group-stats",
    "/api/miniapp/group-admins",
    "/api/miniapp/settings-backup", "/api/miniapp/offline-reply",
    "/api/miniapp/keyword-alerts", "/api/miniapp/self-toggle",
    "/api/miniapp/profile", "/api/miniapp/connection-mode",
    "/api/miniapp/sessions",
    "/api/miniapp/p2/translate", "/api/miniapp/p2/voice",
    "/api/miniapp/p2/download", "/api/miniapp/p2/afk",
    "/api/miniapp/p2/auto-replies", "/api/miniapp/p2/secretary",
    "/api/miniapp/p2/group-settings", "/api/miniapp/p2/auto-forward",
    "/api/miniapp/p2/reminders", "/api/miniapp/p2/2fa",
    "/api/miniapp/p2/sessions", "/api/miniapp/p2/friends",
    "/api/miniapp/p2/enemies", "/api/miniapp/p2/enemy-reply",
    "/api/miniapp/p2/stats", "/api/miniapp/p2/tags",
    "/api/miniapp/p2/keyword-alerts",
    # Panel-locked account features (helper panel + main-bot menu lock
    # these until activation; Mini App must lock the same set — wallet,
    # tickets, market, help, redeem, license activation and self-login
    # stay open so an inactive user can subscribe/support/activate).
    "/api/miniapp/tabchi",
    "/api/miniapp/p2/giveaway", "/api/miniapp/p2/wheel",
    "/api/miniapp/p2/reseller", "/api/miniapp/p2/weekly-report",
    "/api/miniapp/p2/xp", "/api/miniapp/p2/leaderboard",
    # Parity pass 2: reporter + own dedicated bot + reseller dashboard
    # are panel-locked account features. Group-subscription purchase
    # stays OPEN (like wallet) — its buyers have no subscription yet.
    "/api/miniapp/reporter", "/api/miniapp/dedicated-bot",
    "/api/miniapp/free-sub",
    "/api/miniapp/reseller-dashboard",
)


def _miniapp_path_needs_activation(path: str, method: str = "GET") -> bool:
    # Reading the connection mode must work while locked (official
    # mode is exactly the locked state); changing it needs activation.
    if path == "/api/miniapp/connection-mode":
        return (method or "GET").upper() != "GET"
    return any(path == p or path.startswith(p + "/")
               for p in _MINIAPP_SELF_CONTROL_PREFIXES)


# سلف خاموش (2026-12-14): هیچ قابلیتی در مینی‌اپ کار نمی‌کند —
# فقط وضعیت/روشن‌کردن دوباره (me + self-toggle)، زبان و تمِ
# خواندنی (برای رندر صفحه‌ی قفل)، فعال‌سازی و پنل ادمین.
_MINIAPP_SELF_OFF_ALLOWED = (
    "/api/miniapp/me",
    "/api/miniapp/ui-lang",
    "/api/miniapp/self-toggle",
    "/api/miniapp/self-login",
    "/api/miniapp/admin",
)


def _miniapp_path_blocked_when_self_off(path: str,
                                       method: str = "GET") -> bool:
    """True یعنی این endpoint وقتی سلف خاموش است باید 403 بگیرد."""
    path = str(path or "")
    if not path.startswith("/api/miniapp/"):
        return False
    if any(path == p or path.startswith(p + "/")
           for p in _MINIAPP_SELF_OFF_ALLOWED):
        return False
    # خواندن حالت اتصال/تم برای صفحه‌ی قفل لازم است؛ تغییرشان نه.
    if path in ("/api/miniapp/connection-mode",
                "/api/miniapp/theme") \
            and (method or "GET").upper() == "GET":
        return False
    return True


def _miniapp_admin_ids(m) -> set:
    """Admin/owner Telegram IDs for the Mini App, read LIVE.

    ADMIN_ID (env) is the admin: when that user enters the Mini App
    they get the full «پنل ادمین»; everyone else sees no trace of it.
    Read dynamically (os.environ first, then the module value captured
    at import, then the project/.env files) because the panel service
    may start before/without EnvironmentFile — a stale import-time
    ADMIN_ID=0 silently hid the admin panel from the real admin.
    Only the two ID keys are read from env files, never secrets.
    """
    ids = set()
    def _add(raw):
        for part in str(raw or "").replace(";", ",").split(","):
            part = part.strip().strip('"').strip("'")
            if part.isdigit() and int(part) > 0:
                ids.add(int(part))
    import os as _os
    _add(_os.environ.get("ADMIN_ID"))
    _add(_os.environ.get("OWNER_IDS"))
    _add(getattr(m, "ADMIN_ID", 0))
    _add(getattr(m, "OWNER_ID", 0))
    for _oid in (getattr(m, "OWNER_IDS", set()) or set()):
        _add(_oid)
    # Always merge the env files too: a non-empty OWNER_IDS (env or
    # module) must not hide an ADMIN_ID that only exists in .env —
    # that hid «پنل ادمین» from the real admin while other owners
    # were recognised. Only the two ID keys are read, never secrets.
    for cand in (_PROJECT_DIR / ".env", Path("/etc/cianet.env"),
                 Path("/etc/selfbot.env")):
        try:
            if not cand.is_file():
                continue
            for line in cand.read_text(encoding="utf-8",
                                       errors="ignore").splitlines():
                line = line.strip()
                if line.startswith(("ADMIN_ID=", "OWNER_IDS=")):
                    _add(line.split("=", 1)[1])
        except Exception:
            pass
    return ids


def _miniapp_bot_tokens(m) -> list:
    """Both bot tokens, read LIVE (env, module, then env files).

    The panel service may start without EnvironmentFile, leaving the
    import-time module tokens empty while the bot service (with the
    real .env) runs fine — Mini App auth then rejected every real
    initData. Read the same env files the admin-id lookup uses.
    Values are used only for HMAC validation, never logged/returned.
    """
    import os as _os
    tokens = []
    def _add(val):
        val = str(val or "").strip().strip('"').strip("'")
        if val and val not in tokens:
            tokens.append(val)
    for _name in ("ADMIN_BOT_TOKEN", "HELPER_BOT_TOKEN"):
        _add(_os.environ.get(_name, ""))
        _add(getattr(m, _name, ""))
    for cand in (_PROJECT_DIR / ".env", Path("/etc/cianet.env"),
                 Path("/etc/selfbot.env")):
        try:
            if not cand.is_file():
                continue
            for line in cand.read_text(encoding="utf-8",
                                       errors="ignore").splitlines():
                line = line.strip()
                if line.startswith("export "):
                    line = line[7:].lstrip()
                for _name in ("ADMIN_BOT_TOKEN=", "HELPER_BOT_TOKEN="):
                    if line.startswith(_name):
                        _add(line.split("=", 1)[1])
        except Exception:
            pass
    return tokens


def _miniapp_auth(request: Request) -> dict:
    """Validate the Mini App caller.

    Only the X-Telegram-Init-Data header (Telegram identity, no
    password, no cookies). Returns
    {"user_id", "user", "role", "is_admin", "auth_via"}.
    Raises 401 without valid initData.
    """
    m = _main()
    init_data = request.headers.get("x-telegram-init-data") or ""
    if init_data:
        # Telegram signs initData with the token of the bot the Mini
        # App was opened from. Users open it from the support/helper
        # bot too, so BOTH tokens must validate — checking only the
        # admin token made every helper-bot entry fail with
        # "initData نامعتبر است" and the UI showed fake data.
        _tokens = _miniapp_bot_tokens(m)
        user = _miniapp_api().validate_init_data(init_data, _tokens)
        if user is None:
            raise HTTPException(401, "initData نامعتبر است")
        uid = int(user["id"])
        # Best-effort profile sync (plan §5); a DB hiccup must not
        # break auth.
        try:
            _miniapp_api().upsert_tg_profile(_miniapp_db_path(), user)
        except Exception:
            pass
        role = m.get_role(uid, m.OWNER_ID)
        # ADMIN_ID env = admin/owner of the Mini App (full panel);
        # DB ADMIN role also counts. Normal users: is_admin False and
        # the UI renders no admin option at all.
        admin_ids = _miniapp_admin_ids(m)
        is_owner = str(role).lower() == "owner" or uid in admin_ids
        is_admin = bool(is_owner
                        or str(role).lower() in ("admin", "owner"))
        # Activation gate (server-side, admin exempt): self-control
        # endpoints stay locked until the self is activated, even if
        # a stale/forged client calls them directly. Wallet, tickets,
        # market, help, redeem and self-login stay open so an inactive
        # user can subscribe, get support and activate.
        _path = getattr(getattr(request, "url", None), "path", "") or ""
        _method = getattr(request, "method", "GET")
        if not is_admin and _miniapp_path_needs_activation(
                    _path, _method) \
                and not _miniapp_self_logged_in(uid):
            raise HTTPException(
                403, "سلف هنوز فعال نیست — اول سلف را فعال کن")
        # سلف خاموش = هیچ قابلیتی کار نمی‌کند (مینی‌اپ/پنل/دستور
        # یک state مشترک دارند)؛ فقط toggle/status و پنل ادمین.
        if not is_admin and _miniapp_path_blocked_when_self_off(
                _path, _method):
            _state = _miniapp_self_state(uid)
            if _state["self_logged_in"] and not _state["self_enabled"]:
                raise HTTPException(
                    403, "سلف خاموش است — هیچ قابلیتی کار نمی‌کند؛ "
                         "اول سلف را روشن کن")
        return {"user_id": uid, "user": user, "role": role,
                "is_admin": bool(is_admin), "is_owner": bool(is_owner),
                "auth_via": "init_data"}
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Mini App auth required — initData لازم است",
    )


def _miniapp_require_admin(ctx: dict) -> None:
    if not ctx.get("is_admin"):
        raise HTTPException(403, "فقط ادمین")


def _miniapp_require_owner(ctx: dict) -> None:
    """OWNER-only parity with bot: backup/restore, update/version and
    sensitive-permission management are never available to ADMIN."""
    if not ctx.get("is_owner"):
        raise HTTPException(403, "فقط مالک سیستم (OWNER)")


def _miniapp_live_client(uid: int):
    """Live Telethon client for one of the user's selfbots.

    Keyed by the Mini App identity (initData).
    Returns (tag, acc, client). Raises 404 (no selfbot) or 503
    (selfbot not connected).
    """
    m = _main()
    cfg = m.load_config()
    mine = m.accounts_of_user(cfg, uid)
    if not mine:
        raise HTTPException(404, "هیچ سلف‌باتی برای شما ثبت نشده است")
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        try:
            if not m.account_belongs_to(acc, tag, uid):
                continue
        except Exception:
            continue
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        if entry is None:
            continue
        bot = getattr(entry, "bot", None)
        client = getattr(bot, "client", None) if bot is not None else None
        if client is None:
            continue
        try:
            connected = client.is_connected()
        except Exception:
            connected = False
        if not connected:
            continue
        return tag, acc, client
    raise HTTPException(
        503, "سلف‌بات شما در حال حاضر متصل نیست — صبر کن یا از پنل /start بزن")


def _miniapp_self_state(uid: int) -> dict:
    """Self activation state for the Mini App gate.

    The panel (uvicorn) and the selfbot run as SEPARATE services, so
    this process's ACCOUNTS registry is normally empty even while the
    user's selfbot is happily running in the selfbot service. Gating
    on the live registry therefore forced every already-activated
    user back into phone login. The durable truth is config.json: an
    account owned by this user means the self was activated (logged
    in) — that is what unlocks self control. ``self_running`` still
    reports a live runtime when this process can see one.
    """
    state = {"self_has_account": False, "self_logged_in": False,
             "self_running": False, "self_enabled": False}
    try:
        m = _main()
        cfg = m.load_config()
        mine = m.accounts_of_user(cfg, uid)
        for tag, acc in mine.items():
            if not isinstance(acc, dict):
                continue
            state["self_has_account"] = True
            # Shared on/off truth is bot_states["enabled"] — the exact
            # key the dot command (.سلف روشن/خاموش), the bot panel
            # toggle and the Mini App self-toggle all write. The live
            # registry is empty in the panel service, so deriving the
            # Mini App switch from self_running showed OFF after a
            # dot/panel turn-on.
            _enabled_known = False
            try:
                _st = m.get_all_state(tag) or {}
                if _st.get("enabled") is not None:
                    state["self_enabled"] = bool(_st.get("enabled"))
                    _enabled_known = True
            except Exception:
                pass
            entry = getattr(m, "ACCOUNTS", {}).get(tag)
            bot = getattr(entry, "bot", None) if entry is not None else None
            if bot is not None and getattr(bot, "my_id", None):
                state["self_running"] = True
                if not _enabled_known and \
                        getattr(bot, "enabled", None) is not None:
                    state["self_enabled"] = bool(bot.enabled)
        # Fail-closed on official mode (inside self_is_activated).
        # ONE shared truth with the bot (config ownership incl. legacy
        # user_id/string ids + durable DB activation record + official
        # mode lock). Previously this re-implemented ownership strictly,
        # so a bot-activated user showed "سلف فعال نیست" in Mini App.
        from cianet.self_login import self_is_activated
        state["self_logged_in"] = self_is_activated(
            cfg, uid, _miniapp_db_path())
        if state["self_logged_in"]:
            state["self_has_account"] = True
        else:
            state["self_running"] = False
            state["self_enabled"] = False
    except Exception:
        pass
    return state


def _miniapp_self_logged_in(uid: int) -> bool:
    """True when the user has an activated (logged-in) self account."""
    return _miniapp_self_state(uid)["self_logged_in"]


def _miniapp_me_payload(uid: int, ctx: dict) -> dict:
    """Payload for GET /api/miniapp/me (mirrors /api/user/me)."""
    m = _main()
    try:
        u = m.get_user(uid) or {}
    except Exception:
        u = {}
    try:
        balance = m.get_wallet_balance(uid)
    except Exception:
        balance = 0
    try:
        sub = m.get_active_subscription(uid)
    except Exception:
        sub = None
    try:
        cfg = m.load_config()
        n_bots = len(m.accounts_of_user(cfg, uid))
    except Exception:
        n_bots = 0
    tg_user = ctx.get("user") or {}
    # Real Telegram profile: initData identity wins over stale DB rows;
    # bio/phone/photo come from tg_user_profiles (synced from Telegram
    # itself — phone only when Telegram provided it, else None).
    try:
        prof = _miniapp_api().get_tg_profile(_miniapp_db_path(), uid) or {}
    except Exception:
        prof = {}
    photo_url = tg_user.get("photo_url") or prof.get("photo_url")
    return {
        "user_id": uid,
        "username": tg_user.get("username") or u.get("username") or prof.get("username"),
        "first_name": tg_user.get("first_name") or u.get("first_name") or prof.get("first_name"),
        "last_name": tg_user.get("last_name") or prof.get("last_name"),
        "photo_url": photo_url,
        "bio": prof.get("bio"),
        "phone": prof.get("phone"),  # None -> hidden
        "profile": {
            "user_id": uid,
            "username": tg_user.get("username") or prof.get("username"),
            "first_name": tg_user.get("first_name") or prof.get("first_name"),
            "last_name": tg_user.get("last_name") or prof.get("last_name"),
            "photo_url": photo_url, "bio": prof.get("bio"),
            "phone": prof.get("phone"),
            "is_premium": bool(tg_user.get("is_premium") or prof.get("is_premium")),
        },
        "is_premium": bool(tg_user.get("is_premium") or prof.get("is_premium")),
        "role": ctx.get("role"),
        "is_admin": bool(ctx.get("is_admin")),
        "is_owner": bool(ctx.get("is_owner")),
        **_miniapp_self_state(uid),
        "subscription": {
            "active": bool(sub and sub.get("status") == "active"),
            "days_left": _calc_days_left(sub) if sub else 0,
            "plan": sub.get("plan") if sub else None,
        },
        "wallet_balance": balance,
        "n_selfbots": n_bots,
        "ui_lang": _miniapp_api().get_ui_lang(_miniapp_db_path(), uid),
        "connection_mode": _miniapp_api().get_connection_mode(
            _miniapp_db_path(), uid),
    }


class MiniappThemeRequest(BaseModel):
    theme: dict = {}


class MiniappTicketCreateRequest(BaseModel):
    subject: str = ""
    message: str = ""
    photo_base64: str = ""
    photo_name: str = ""


class MiniappTicketReplyRequest(BaseModel):
    text: str = ""
    photo_base64: str = ""
    photo_name: str = ""
    # پاسخ روی همان پیام مشخص کاربر در همین تیکت (نخ گفتگو)
    reply_to_message_id: Optional[int] = None


class MiniappRedeemRequest(BaseModel):
    code: str = ""


class MiniappNotificationDeleteRequest(BaseModel):
    key: str = ""
    keys: Optional[List[str]] = None
    all: bool = False


class MiniappRedeemCreateRequest(BaseModel):
    code: str = ""
    title: str = ""
    plan: str = ""
    duration_days: int = 30
    max_uses: int = 1
    per_user_limit: int = 1
    expires_in_days: int = 0
    show_in_bell: bool = True
    announce_text: str = ""
    send_to_bot: bool = False


class MiniappRedeemUpdateRequest(BaseModel):
    title: Optional[str] = None
    plan: Optional[str] = None
    duration_days: Optional[int] = None
    max_uses: Optional[int] = None
    per_user_limit: Optional[int] = None
    announce_text: Optional[str] = None
    expires_in_days: Optional[int] = None
    is_active: Optional[bool] = None
    show_in_bell: Optional[bool] = None


class MiniappKeywordRequest(BaseModel):
    keywords: Optional[List[str]] = None
    keyword: Optional[str] = None


class MiniappPriceAlertRequest(BaseModel):
    symbol: str = ""
    target_usd: float = 0
    direction: str = "above"  # above | below


class MiniappPriceAlertDeleteRequest(BaseModel):
    id: int = 0


class MiniappFavoriteRequest(BaseModel):
    symbol: str = ""


class MiniappSendRequest(BaseModel):
    text: str
    format: Optional[str] = None  # bold|italic|underline|strikethrough|monospace|spoiler|quote


class SelfLoginPhoneRequest(BaseModel):
    phone: str
    country_iso: Optional[str] = None
    country_dial: Optional[str] = None
    national: Optional[str] = None
    confirm_replace: bool = False


class SelfLoginCodeRequest(BaseModel):
    code: Optional[str] = None
    password: Optional[str] = None  # 2FA password, only when needed


# HTML wrappers for the Mini App message-format toolbar (plan §11).
# The raw text is HTML-escaped first, then wrapped — no user HTML
# passes through.
_MINIAPP_FORMAT_TAGS = {
    "bold": ("<b>", "</b>"),
    "italic": ("<i>", "</i>"),
    "underline": ("<u>", "</u>"),
    "strikethrough": ("<s>", "</s>"),
    "strike": ("<s>", "</s>"),
    "monospace": ("<code>", "</code>"),
    "mono": ("<code>", "</code>"),
    "spoiler": ("<tg-spoiler>", "</tg-spoiler>"),
    "quote": ("<blockquote>", "</blockquote>"),
}


@app.get("/api/miniapp/me")
async def miniapp_me(request: Request):
    """Mini App identity: user, role, is_admin, self login state,
    subscription, wallet balance."""
    ctx = _miniapp_auth(request)
    return _miniapp_me_payload(ctx["user_id"], ctx)


class MiniappUiLangRequest(BaseModel):
    lang: str = "fa"


@app.get("/api/miniapp/ui-lang")
async def miniapp_ui_lang_get(request: Request):
    """Shared UI language (Mini App + bot panel read the same row)."""
    ctx = _miniapp_auth(request)
    return {"lang": _miniapp_api().get_ui_lang(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/ui-lang")
async def miniapp_ui_lang_set(req: MiniappUiLangRequest, request: Request):
    """Save the shared UI language; the bot panel picks it up too."""
    ctx = _miniapp_auth(request)
    lang = _miniapp_api().set_ui_lang(
        _miniapp_db_path(), ctx["user_id"], req.lang)
    return {"lang": lang}


@app.get("/api/miniapp/help")
async def miniapp_help(request: Request, q: str = ""):
    """Full guide (plan §21): all 66 features, categorized, with dot
    command and example each. Same source of truth as cianet/help_text.py
    (the Mini App also embeds this list in help_data.js as an offline
    fallback, so the guide renders even when the backend is unreachable)."""
    _ctx = _miniapp_auth(request)
    from cianet.help_text import (build_help_sections, command_features,
                                  search_help)
    items = search_help(q)
    slim = [{k: i.get(k) for k in
             ("key", "title_fa", "category", "dot_command", "usage_fa", "example")}
            for i in items]
    sections = [{"category": s["category"], "items": [
        {k: i.get(k) for k in
         ("key", "title_fa", "category", "dot_command", "usage_fa", "example")}
        for i in s["items"]]} for s in build_help_sections()]
    return {"count": len(slim), "total": len(command_features()),
            "sections": sections, "items": slim}


def _miniapp_live_bot(uid: int):
    """Live SelfBot instance for one of the user's selfbots.

    Same lookup as _miniapp_live_client, but returns the SelfBot
    object (entry.bot) so Mini App actions can flip real selfbot
    state — e.g. the clock on/off button (plan §3, user request
    2026-12-11). Raises 404 (no selfbot) or 503 (not connected)."""
    m = _main()
    cfg = m.load_config()
    mine = m.accounts_of_user(cfg, uid)
    if not mine:
        raise HTTPException(404, "هیچ سلف‌باتی برای شما ثبت نشده است")
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        try:
            if not m.account_belongs_to(acc, tag, uid):
                continue
        except Exception:
            continue
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        if entry is None:
            continue
        bot = getattr(entry, "bot", None)
        client = getattr(bot, "client", None) if bot is not None else None
        if client is None:
            continue
        try:
            connected = client.is_connected()
        except Exception:
            connected = False
        if not connected:
            continue
        return tag, acc, bot
    raise HTTPException(
        503, "سلف‌بات شما در حال حاضر متصل نیست — صبر کن یا از پنل /start بزن")


class ClockSettingsRequest(BaseModel):
    """Partial clock-settings update from the Mini App.

    Every field is optional so each control (name/bio switch, base
    choice, 12/24 choice, digit font, separator, date, base name/bio)
    saves independently without clobbering the others."""
    enabled: bool | None = None
    bio_enabled: bool | None = None
    base: str | None = None
    hour12: bool | None = None
    font: str | None = None
    separator: str | None = None
    show_date: bool | None = None
    base_name: str | None = None
    base_bio: str | None = None


# Backwards-compatible alias (older clients sent only {enabled}).
ClockToggleRequest = ClockSettingsRequest


def _clock_payload(bot) -> dict:
    m = _main()
    if hasattr(bot, "clock_settings"):
        data = dict(bot.clock_settings())
    else:  # very old live bot object during a rolling restart
        data = {"clock_on": bool(getattr(bot, "time_enabled", False)),
                "bio_clock_on": bool(getattr(bot, "bio_enabled", False)),
                "base": "tehran", "base_label": "ایران — تهران",
                "timezone": "Asia/Tehran", "hour12": False,
                "font": getattr(bot, "current_font", "bold"),
                "separator": ":", "show_date": False,
                "base_name": getattr(bot, "base_name", "") or "",
                "base_bio": getattr(bot, "base_bio", "") or "",
                "preview": ""}
    data["self_logged_in"] = True
    data["bases"] = [
        {"key": key, "label": info["label_fa"], "timezone": info["tz"]}
        for key, info in m.CLOCK_BASES.items()]
    data["fonts"] = [
        {"key": key, "label": m.FONT_FA.get(key, key),
         "sample": m.apply_font("12:34", key)}
        for key in m.FONT_CHOICES]
    data["separators"] = list(m.CLOCK_SEPARATORS)
    return data


def _miniapp_account_tag(uid: int):
    """(tag, acc) of the user's registered self account, or (None, None).
    Same config the bot service reads — one shared state."""
    m = _main()
    cfg = m.load_config()
    for tag, acc in m.accounts_of_user(cfg, uid).items():
        if isinstance(acc, dict):
            try:
                if m.account_belongs_to(acc, tag, uid):
                    return tag, acc
            except Exception:
                continue
    return None, None


def _clock_state_payload(uid: int) -> dict:
    """Clock settings from the shared bot_states store (the exact state
    the selfbot loads/syncs), for when panel and selfbot are separate
    services and no live bot object exists in this process."""
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    st = {}
    if tag:
        try:
            st = m.get_all_state(tag) or {}
        except Exception:
            st = {}
    base = m.normalize_clock_base(st.get("clock_base", "tehran"))
    return {
        "self_logged_in": bool(tag),
        "clock_on": bool(st.get("time_enabled", False)),
        "bio_clock_on": bool(st.get("bio_enabled", False)),
        "base": base, "base_label": m.CLOCK_BASES[base]["label_fa"],
        "timezone": m.CLOCK_BASES[base]["tz"],
        "hour12": bool(st.get("clock_hour12", False)),
        "font": st.get("current_font", "bold"),
        "separator": st.get("clock_separator", ":"),
        "show_date": bool(st.get("clock_show_date", False)),
        "base_name": st.get("base_name", "") or "",
        "base_bio": st.get("base_bio", "") or "",
        "preview": "",
        "bases": [{"key": k, "label": v["label_fa"], "timezone": v["tz"]}
                  for k, v in m.CLOCK_BASES.items()],
        "fonts": [{"key": k, "label": m.FONT_FA.get(k, k),
                   "sample": m.apply_font("12:34", k)}
                  for k in m.FONT_CHOICES],
        "separators": list(m.CLOCK_SEPARATORS),
    }


@app.get("/api/miniapp/clock")
async def miniapp_clock_get(request: Request):
    """Full clock settings: name/bio on-off, Afghanistan/Iran base,
    12/24-hour choice, digit font, separator and date — the same
    persisted state the dot commands flip."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    try:
        _tag, _acc, bot = _miniapp_live_bot(uid)
    except HTTPException:
        # Separate services: read the shared persisted state instead of
        # pretending the self is not activated.
        if _miniapp_self_logged_in(uid):
            return _clock_state_payload(uid)
        m = _main()
        return {"self_logged_in": False, "clock_on": False,
                "bio_clock_on": False, "base": "tehran",
                "base_label": "ایران — تهران", "timezone": "Asia/Tehran",
                "hour12": False, "font": "bold", "separator": ":",
                "show_date": False, "base_name": "", "base_bio": "",
                "preview": "",
                "bases": [{"key": k, "label": v["label_fa"],
                           "timezone": v["tz"]}
                          for k, v in m.CLOCK_BASES.items()],
                "fonts": [{"key": k, "label": m.FONT_FA.get(k, k),
                           "sample": m.apply_font("12:34", k)}
                          for k in m.FONT_CHOICES],
                "separators": list(m.CLOCK_SEPARATORS)}
    # bot_states is the shared truth (dot command / bot panel write
    # it directly; the live bot syncs from it within seconds). Overlay
    # it on the live payload so a just-flipped panel/dot toggle is
    # not shown stale in the Mini App.
    payload = _clock_payload(bot)
    try:
        _m = _main()
        _raw = _m.get_all_state(_tag) or {}
        _shared = _clock_state_payload(uid)
        for _raw_key, _k in (("time_enabled", "clock_on"),
                             ("bio_enabled", "bio_clock_on"),
                             ("clock_base", "base"),
                             ("clock_hour12", "hour12"),
                             ("current_font", "font"),
                             ("clock_separator", "separator"),
                             ("clock_show_date", "show_date")):
            if _raw.get(_raw_key) is not None and _k in _shared:
                payload[_k] = _shared[_k]
        if _raw.get("clock_base") is not None:
            payload["base_label"] = _shared["base_label"]
            payload["timezone"] = _shared["timezone"]
    except Exception:
        pass
    return payload


@app.post("/api/miniapp/clock")
async def miniapp_clock_set(request: Request, body: ClockSettingsRequest):
    """Save any subset of clock settings to the REAL selfbot.

    Base is an explicit Afghanistan (Kabul) / Iran (Tehran) choice —
    never a toggle. Turning a clock on still requires the selfbot
    itself to be on (409); changing base/font/format while it runs
    refreshes name/bio immediately."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    m = _main()
    try:
        _tag, _acc, bot = _miniapp_live_bot(uid)
    except HTTPException:
        # Separate services: persist into the shared bot_states store;
        # the running selfbot syncs it within seconds (presence loop),
        # exactly like a dot command. No fake success without an account.
        tag, _acc2 = _miniapp_account_tag(uid)
        if not tag:
            raise HTTPException(
                503, "سلفی برای شما فعال نشده است — اول شماره را بفرست و فعالش کن")
        if body.font is not None and body.font not in m.FONT_CHOICES:
            raise HTTPException(400, "فونت ساعت نامعتبر است")
        if body.separator is not None and body.separator not in m.CLOCK_SEPARATORS:
            raise HTTPException(400, "جداکننده ساعت نامعتبر است")
        writes = {}
        if body.base is not None:
            writes["clock_base"] = m.normalize_clock_base(body.base)
        if body.hour12 is not None:
            writes["clock_hour12"] = bool(body.hour12)
        if body.font is not None:
            writes["current_font"] = body.font
        if body.separator is not None:
            writes["clock_separator"] = body.separator
        if body.show_date is not None:
            writes["clock_show_date"] = bool(body.show_date)
        if body.base_name is not None:
            writes["base_name"] = body.base_name.strip()[:64]
        if body.base_bio is not None:
            writes["base_bio"] = body.base_bio.strip()[:70]
        if body.bio_enabled is not None:
            writes["bio_enabled"] = bool(body.bio_enabled)
        if body.enabled is not None:
            writes["time_enabled"] = bool(body.enabled)
        for k, v in writes.items():
            m.set_state(tag, k, v)
        return _clock_state_payload(uid)
    turning_on = bool(body.enabled) or bool(body.bio_enabled)
    if turning_on and not getattr(bot, "enabled", False):
        raise HTTPException(
            409, "سلف‌بات خاموش است — اول سلف را روشن کن")
    persist = {}
    if body.base is not None:
        bot.clock_base = m.normalize_clock_base(body.base)
        persist["clock_base"] = bot.clock_base
    if body.hour12 is not None:
        bot.clock_hour12 = bool(body.hour12)
        persist["clock_hour12"] = bot.clock_hour12
    if body.font is not None:
        if body.font not in m.FONT_CHOICES:
            raise HTTPException(400, "فونت ساعت نامعتبر است")
        bot.current_font = body.font
        persist["current_font"] = body.font
    if body.separator is not None:
        if body.separator not in m.CLOCK_SEPARATORS:
            raise HTTPException(400, "جداکننده ساعت نامعتبر است")
        bot.clock_separator = body.separator
        persist["clock_separator"] = body.separator
    if body.show_date is not None:
        bot.clock_show_date = bool(body.show_date)
        persist["clock_show_date"] = bot.clock_show_date
    if body.base_name is not None:
        bot.base_name = body.base_name.strip()[:64]
        persist["base_name"] = bot.base_name
    if body.base_bio is not None:
        bot.base_bio = body.base_bio.strip()[:70]
        persist["base_bio"] = bot.base_bio
    if persist:
        bot._persist(**persist)
    if body.bio_enabled is not None:
        if body.bio_enabled and not getattr(bot, "bio_enabled", False):
            if not (getattr(bot, "base_bio", "") or ""):
                try:
                    from telethon.tl.functions.users import GetFullUserRequest
                    full = await bot.client(GetFullUserRequest(bot.my_id))
                    bot.base_bio = full.full_user.about or ""
                    bot._persist(base_bio=bot.base_bio)
                except Exception:
                    pass
            bot.bio_enabled = True
            bot._persist(bio_enabled=True, base_bio=bot.base_bio)
            await bot._start_bio_loop()
        elif not body.bio_enabled and getattr(bot, "bio_enabled", False):
            bot.bio_enabled = False
            await bot._stop_bio_loop()
            try:
                await bot._set_bio(bot.base_bio)
            except Exception:
                pass
            bot._persist(bio_enabled=False)
    if body.enabled is not None:
        if body.enabled:
            bot.time_enabled = True
            await bot._start_time_loops()
            bot._persist(time_enabled=True)
        else:
            bot.time_enabled = False
            await bot._stop_time_loops()
            await bot._set_profile(bot.base_name, "")
            bot._persist(time_enabled=False)
    elif persist and hasattr(bot, "refresh_clock"):
        # Base/font/format/name/bio changed while a clock is running:
        # repaint immediately instead of waiting for the next minute.
        await bot.refresh_clock()
        if body.base_name is not None and not getattr(bot, "time_enabled", False):
            await bot._set_profile(bot.base_name, "")
        if body.base_bio is not None and not getattr(bot, "bio_enabled", False):
            try:
                await bot._set_bio(bot.base_bio)
            except Exception:
                pass
    return _clock_payload(bot)


@app.get("/api/miniapp/accounts")
async def miniapp_accounts(request: Request):
    """Selfbot accounts of the Mini App user (same shape as
    /api/user/accounts)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    m = _main()
    cfg = m.load_config()
    mine = m.accounts_of_user(cfg, uid)
    items = []
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        state, note = "unknown", ""
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        if entry is not None:
            try:
                me = getattr(entry.bot, "my_id", None)
                if me:
                    state = "ready"
                    note = f"متصل — {me}"
                else:
                    state = "starting"
                    note = "در حال راه‌اندازی..."
            except Exception:
                state = "unknown"
        else:
            if acc.get("disabled"):
                state = "stopped"
                note = "متوقف"
            else:
                state = "pending"
                note = "در انتظار"
        items.append({
            "tag": tag,
            "tg_user_id": acc.get("tg_user_id"),
            "name": acc.get("first_name") or acc.get("name") or "—",
            "phone": (acc.get("phone") or "")[:6] + "…",
            "state": state,
            "note": note,
            "disabled": bool(acc.get("disabled")),
        })
    return {"items": items, "count": len(items)}


@app.get("/api/miniapp/wallet")
async def miniapp_wallet(request: Request):
    """Wallet balance + last 10 transactions (mirrors /api/user/wallet)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    m = _main()
    balance = m.get_wallet_balance(uid)
    txs = m.list_wallet_transactions(uid, limit=20)
    return {
        "balance": balance,
        "transactions": [
            {
                "id": t["id"],
                "amount": int(t["amount"]),
                "balance_after": int(t["balance_after"]),
                "type": t["type"],
                "reason": t.get("reason") or t.get("ref") or "",
                "created_at": t["created_at"],
            }
            for t in txs
        ],
    }


@app.get("/api/miniapp/orders")
async def miniapp_orders(request: Request):
    """User orders (mirrors /api/user/orders)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    m = _main()
    orders = m.list_user_orders(uid, limit=50)
    return {
        "orders": [
            {
                "id": o["id"],
                "order_no": o["order_no"],
                "plan": o["plan"],
                "amount_toman": int(o["amount_toman"]),
                "original_amount_toman": int(o.get("original_amount_toman") or o["amount_toman"]),
                "amount_usdt": float(o["amount_usdt"]),
                "discount_code": o.get("discount_code"),
                "discount_percent": int(o.get("discount_percent") or 0),
                "status": o["status"],
                "pay_method": o.get("pay_method"),
                "created_at": o["created_at"],
                "expires_at": o.get("expires_at"),
                "paid_at": o.get("paid_at"),
            }
            for o in orders
        ]
    }


# ─── Mini App: crypto-only payments + admin pricing/wallets ─────────
# پرداخت اشتراک فقط با تتر است. قیمت‌ها و کیف پول‌ها همان وضعیت مشترک
# دیتابیس ربات‌اند؛ تغییر ادمین از مینی‌اپ یا پنل ربات، فوری روی
# فاکتورهای جدید هر دو اعمال می‌شود. فقط آدرس دریافت ذخیره می‌شود —
# هرگز کلید خصوصی/seed.

def _crypto():
    from cianet import crypto_payments as _cp
    return _cp


async def _miniapp_plan_base_usdt(plan: str, price_toman: int):
    cp = _crypto()
    base = cp.plan_base_usdt(_miniapp_db_path(), plan, None)
    if base:
        return float(base)
    m = _main()
    rate = None
    try:
        rate = await asyncio.wait_for(m._get_usd_toman_rate(), timeout=5.0)
    except Exception:
        rate = None
    if not rate or rate <= 0:
        try:
            rate = float(m.get_setting("usdt_toman_rate", "0") or 0)
        except Exception:
            rate = 0.0
    if not rate or rate <= 0:
        rate = getattr(m, "USDT_TOMAN_FALLBACK", 60000)
    return round(price_toman / rate * 1.01, 2)


@app.get("/api/miniapp/plans")
async def miniapp_plans(request: Request):
    """پلن‌ها + شبکه‌های فعال برای خرید کریپتویی."""
    _miniapp_auth(request)
    cp = _crypto()
    items = [i for i in cp.list_priced_items(_miniapp_db_path())
             if i["kind"] in ("plan", "dedicated_bot") and not i.get("derived")]
    return {"ok": True, "plans": items,
            "wallets": cp.list_wallets(_miniapp_db_path(), only_enabled=True),
            "networks": list(cp.NETWORKS),
            "network_labels": cp.NETWORK_LABELS_FA}


class MiniappCryptoInvoiceRequest(BaseModel):
    plan: str
    network: str


@app.post("/api/miniapp/crypto/invoice")
async def miniapp_crypto_invoice(req: MiniappCryptoInvoiceRequest,
                                 request: Request):
    """ساخت فاکتور کریپتویی: مبلغ دقیق یکتا + آدرس + شبکه + انقضا."""
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    cp = _crypto()
    m = _main()
    items = {i["plan"]: i for i in cp.list_priced_items(_miniapp_db_path())
             if i.get("plan")}
    item = items.get(req.plan)
    if not item:
        raise HTTPException(400, "پلن نامعتبر است.")
    base = await _miniapp_plan_base_usdt(req.plan, int(item["price_toman"]))
    order = m.create_order(uid, req.plan, int(item["price_toman"]), base)
    if not isinstance(order, dict) or "id" not in order:
        raise HTTPException(400, "ساخت سفارش انجام نشد.")
    # مبلغ پایه سفارش (بدون سنت امنیتی قدیمی) مبنای فاکتور کریپتوست؛
    # اگر قیمت ادمین عوض شده باشد سفارش تازه با قیمت تازه ساخته شده.
    try:
        salt = float(order.get("amount_salt") or 0)
    except (TypeError, ValueError):
        salt = 0.0
    order_base = max(0.0, float(order.get("amount_usdt") or base) - salt)
    try:
        inv = cp.create_invoice(
            _miniapp_db_path(), uid, req.plan, req.network, order_base,
            duration_days=int(item.get("duration_days") or 0),
            order_id=order["id"])
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "invoice": inv, "order_no": order.get("order_no")}


@app.get("/api/miniapp/crypto/invoices")
async def miniapp_crypto_invoices(request: Request):
    ctx = _miniapp_auth(request)
    cp = _crypto()
    cp.expire_stale_invoices(_miniapp_db_path())
    return {"ok": True,
            "invoices": cp.list_invoices(_miniapp_db_path(),
                                         user_id=int(ctx["user_id"]), limit=20)}


@app.post("/api/miniapp/crypto/invoices/{invoice_id}/check")
async def miniapp_crypto_check(invoice_id: int, request: Request):
    ctx = _miniapp_auth(request)
    cp = _crypto()
    inv = cp.get_invoice(_miniapp_db_path(), invoice_id)
    if not inv or inv["user_id"] != int(ctx["user_id"]):
        raise HTTPException(404, "فاکتور کریپتویی پیدا نشد.")
    if inv["status"] == "pending":
        m = _main()
        res = await asyncio.to_thread(
            cp.check_pending_invoices, _miniapp_db_path(), None,
            getattr(m, "ADMIN_ID", None) or getattr(m, "OWNER_ID", None))
        await _miniapp_crypto_post_paid(res.get("paid") or [])
        inv = cp.get_invoice(_miniapp_db_path(), invoice_id)
    return {"ok": True, "invoice": inv}


@app.post("/api/miniapp/crypto/invoices/{invoice_id}/cancel")
async def miniapp_crypto_cancel(invoice_id: int, request: Request):
    ctx = _miniapp_auth(request)
    cp = _crypto()
    ok = cp.cancel_invoice(_miniapp_db_path(), invoice_id,
                           user_id=int(ctx["user_id"]))
    return {"ok": ok}


async def _miniapp_crypto_post_paid(paid_list):
    """اقدام بعد از پرداخت: رزوم سلف/گروهی/ربات اختصاصی اگر ربات در
    همین پروسه باشد؛ وگرنه اعلان‌ها در صف می‌مانند و ربات تحویل می‌دهد
    و اشتراک از قبل در DB فعال شده است."""
    m = _main()
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    for res in paid_list:
        try:
            if res.get("order_id"):
                m.maybe_fulfill_group_order(order_id=res["order_id"])
        except Exception:
            pass
        if bot_ref is not None:
            try:
                await bot_ref._crypto_post_paid(res)
                await bot_ref._drain_crypto_notifications()
            except Exception:
                pass


@app.get("/api/miniapp/admin/crypto/wallets")
async def miniapp_admin_crypto_wallets(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    return {"ok": True, "wallets": cp.list_wallets(_miniapp_db_path()),
            "networks": list(cp.NETWORKS),
            "network_labels": cp.NETWORK_LABELS_FA,
            "note": "فقط آدرس دریافت را وارد کن — هرگز کلید خصوصی یا seed را وارد نکن."}


class MiniappCryptoWalletRequest(BaseModel):
    network: str
    address: str
    enabled: bool = True


@app.post("/api/miniapp/admin/crypto/wallets")
async def miniapp_admin_crypto_wallet_set(req: MiniappCryptoWalletRequest,
                                          request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    try:
        wallet = cp.set_wallet(_miniapp_db_path(), req.network, req.address,
                               actor_id=int(ctx["user_id"]), is_admin=True,
                               enabled=req.enabled)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "wallet": wallet,
            "wallets": cp.list_wallets(_miniapp_db_path())}


@app.post("/api/miniapp/admin/crypto/wallets/delete")
async def miniapp_admin_crypto_wallet_delete(req: MiniappCryptoWalletRequest,
                                             request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    try:
        ok = cp.delete_wallet(_miniapp_db_path(), req.network,
                              actor_id=int(ctx["user_id"]), is_admin=True)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": ok, "wallets": cp.list_wallets(_miniapp_db_path())}


@app.get("/api/miniapp/admin/crypto/invoices")
async def miniapp_admin_crypto_invoices(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    cp.expire_stale_invoices(_miniapp_db_path())
    return {"ok": True,
            "pending": cp.list_invoices(_miniapp_db_path(), status="pending",
                                        limit=50),
            "recent": cp.list_invoices(_miniapp_db_path(), limit=20)}


@app.post("/api/miniapp/admin/crypto/invoices/{invoice_id}/confirm")
async def miniapp_admin_crypto_confirm(invoice_id: int, request: Request):
    """تایید دستی فاکتور کریپتویی توسط ادمین (fallback)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    res = cp.confirm_invoice(_miniapp_db_path(), invoice_id,
                             confirmed_by="manual",
                             admin_id=int(ctx["user_id"]), is_admin=True)
    if not res.get("ok"):
        raise HTTPException(400, "تایید نشد: %s" % res.get("error"))
    await _miniapp_crypto_post_paid([res])
    return {"ok": True, "invoice": res["invoice"]}


@app.post("/api/miniapp/admin/crypto/invoices/{invoice_id}/cancel")
async def miniapp_admin_crypto_cancel(invoice_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    return {"ok": cp.cancel_invoice(_miniapp_db_path(), invoice_id,
                                    is_admin=True)}


@app.get("/api/miniapp/admin/pricing")
async def miniapp_admin_pricing(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    return {"ok": True,
            "items": _crypto().list_priced_items(_miniapp_db_path())}


class MiniappPricingRequest(BaseModel):
    key: str
    price_toman: Optional[int] = None
    price_usdt: Optional[str] = None
    duration_days: Optional[int] = None
    percent: Optional[int] = None


@app.post("/api/miniapp/admin/pricing")
async def miniapp_admin_pricing_set(req: MiniappPricingRequest,
                                    request: Request):
    """تغییر قیمت هر آیتم — فقط ادمین، فوری روی فاکتورهای جدید."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    try:
        item = cp.set_price(_miniapp_db_path(), req.key,
                            price_toman=req.price_toman,
                            price_usdt=req.price_usdt,
                            duration_days=req.duration_days,
                            percent=req.percent,
                            actor_id=int(ctx["user_id"]), is_admin=True)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item,
            "items": cp.list_priced_items(_miniapp_db_path())}


# ─── Mini App admin parity: users/finance/broadcast/settings ────────
# همان مدیریت پنل ربات، روی همان دیتابیس مشترک؛ همه فقط ادمین (بک‌اند).

@app.get("/api/miniapp/admin/users/{user_id}")
async def miniapp_admin_user_detail(user_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    cp = _crypto()
    u = m.get_user(user_id) or {"user_id": user_id}
    try:
        profile = _miniapp_api().get_tg_profile(_miniapp_db_path(), user_id) or {}
    except Exception:
        profile = {}
    sub = m.get_active_subscription(user_id)
    try:
        _info = _miniapp_api().admin_self_info(
            m.load_config(), _miniapp_db_path())
    except Exception:
        _info = {}
    _f = _admin_self_fields(user_id, _info)
    if _f["self_active"] and (not _f["login_phone"]
                              or not (profile.get("username")
                                      or u.get("username"))
                              or not profile.get("bio")):
        await _admin_backfill_profile(int(user_id))
        try:
            _info = _miniapp_api().admin_self_info(
                m.load_config(), _miniapp_db_path())
            _f = _admin_self_fields(user_id, _info)
            profile = _miniapp_api().get_tg_profile(
                _miniapp_db_path(), user_id) or profile
        except Exception:
            pass
    profile = dict(profile or {})
    profile["username"] = profile.get("username") or u.get("username")
    profile["first_name"] = profile.get("first_name") or u.get("first_name")
    profile.setdefault("bio", None)
    profile.setdefault("photo_url", u.get("photo_url"))
    try:
        with m._conn() as c:
            _tickets = [dict(r) for r in c.execute(
                "SELECT id, status, unit, created_at FROM tickets"
                " WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                (int(user_id),)).fetchall()]
    except Exception:
        _tickets = []
    _role = m.get_role(user_id, m.OWNER_ID)
    return {"ok": True, "user": u, "profile": profile,
            **_f,
            "login_at_text": _miniapp_api().format_login_at(_f["login_at"]),
            "role": _role, "role_fa": _ROLE_FA.get(
                str(_role).lower(), "کاربر"),
            "tickets": _tickets,
            "blocked": bool(m.is_user_blocked(user_id)),
            "subscription": sub,
            "wallet_balance": m.get_wallet_balance(user_id),
            "wallet_transactions": m.list_wallet_transactions(user_id, limit=20),
            "orders": m.list_user_orders(user_id, limit=20),
            "crypto_invoices": cp.list_invoices(_miniapp_db_path(),
                                                user_id=user_id, limit=20)}


@app.post("/api/miniapp/admin/users/{user_id}/ban")
async def miniapp_admin_user_ban(user_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    res = m.block_saas_user(user_id, int(ctx["user_id"]))
    if not res.get("ok"):
        raise HTTPException(400, "بلاک انجام نشد: %s" % res.get("error"))
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    if bot_ref is not None:
        try:
            await bot_ref._stop_and_disable_user_selfbots(user_id)
        except Exception:
            pass
    return {"ok": True, "blocked": True}


@app.post("/api/miniapp/admin/users/{user_id}/unban")
async def miniapp_admin_user_unban(user_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    res = m.unblock_saas_user(user_id, int(ctx["user_id"]))
    if not res.get("ok"):
        raise HTTPException(400, "رفع بلاک انجام نشد: %s" % res.get("error"))
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    if bot_ref is not None:
        try:
            await bot_ref._resume_user_selfbots(user_id)
        except Exception:
            pass
    return {"ok": True, "blocked": False}


class MiniappAdminSubscriptionRequest(BaseModel):
    action: str  # grant | extend | revoke
    plan: Optional[str] = None
    days: Optional[int] = None


@app.post("/api/miniapp/admin/users/{user_id}/subscription")
async def miniapp_admin_user_subscription(
        user_id: int, req: MiniappAdminSubscriptionRequest, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    if req.action == "revoke":
        return {"ok": bool(m.set_active_subscription_expired(user_id)),
                "subscription": m.get_active_subscription(user_id)}
    if req.action not in ("grant", "extend"):
        raise HTTPException(400, "action نامعتبر است.")
    days = int(req.days or 30)
    if not (1 <= days <= 3650):
        raise HTTPException(400, "مدت باید ۱ تا ۳۶۵۰ روز باشد.")
    plan = (req.plan or "").strip() or "دستی (ادمین)"
    m.create_subscription(user_id, plan, days)
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    if bot_ref is not None:
        try:
            await bot_ref._resume_user_selfbots(user_id)
        except Exception:
            pass
    return {"ok": True, "subscription": m.get_active_subscription(user_id)}


class MiniappAdminWalletRequest(BaseModel):
    action: str  # credit | debit
    amount: int
    reason: Optional[str] = None


@app.post("/api/miniapp/admin/users/{user_id}/wallet")
async def miniapp_admin_user_wallet(user_id: int,
                                    req: MiniappAdminWalletRequest,
                                    request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    if req.action == "credit":
        res = m.wallet_credit(user_id, int(req.amount), int(ctx["user_id"]),
                              reason=req.reason or "miniapp admin")
    elif req.action == "debit":
        res = m.wallet_debit(user_id, int(req.amount), int(ctx["user_id"]),
                             reason=req.reason or "miniapp admin")
    else:
        raise HTTPException(400, "action نامعتبر است.")
    if not res.get("ok"):
        raise HTTPException(400, "انجام نشد: %s" % res.get("error"))
    return {"ok": True, "balance": res.get("balance")}


class MiniappAdminMessageRequest(BaseModel):
    text: str


@app.post("/api/miniapp/admin/users/{user_id}/message")
async def miniapp_admin_user_message(
        user_id: int, req: MiniappAdminMessageRequest, request: Request):
    """پیام مستقیم ادمین به کاربر از ربات (صف مشترک، تحویل با ربات)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    text = (req.text or "").strip()
    if not text or len(text) > 4000:
        raise HTTPException(400, "متن پیام باید 1 تا 4000 کاراکتر باشد.")
    if not _queue_bot_dm(user_id, "📩 پیام پشتیبانی:\n" + text):
        raise HTTPException(500, "صف ارسال پیام در دسترس نیست.")
    return {"ok": True, "queued": True}


@app.post("/api/miniapp/admin/users/{user_id}/request-relogin")
async def miniapp_admin_user_request_relogin(user_id: int,
                                             request: Request):
    """از کاربر بخواه سلف را دوباره فعال کند (شماره/سشن ثبت شود)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    ok = _queue_bot_dm(
        user_id,
        "🔐 لطفاً سلف خود را دوباره از ربات اصلی فعال کن تا سشن و "
        "شماره‌ی لاگینت ثبت شود.")
    if not ok:
        raise HTTPException(500, "صف ارسال پیام در دسترس نیست.")
    return {"ok": True, "queued": True}


@app.post("/api/miniapp/admin/users/{user_id}/force-deactivate")
async def miniapp_admin_user_force_deactivate(user_id: int,
                                              request: Request):
    """قطع اجباری سلف کاربر: حالت رسمی + disabled همه اکانت‌هایش +
    توقف runtime + قطع سشن زنده اگر در همین پروسه باشد."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    cfg = m.load_config()
    tags = []
    for tag, acc in cfg.items():
        if not isinstance(acc, dict) or acc.get("type") == "bot":
            continue
        ids = set()
        for k in ("tg_user_id", "user_id", "owner_user_id"):
            try:
                ids.add(int(acc.get(k)))
            except (TypeError, ValueError):
                pass
        if int(user_id) in ids:
            acc["disabled"] = True
            acc["disabled_reason"] = "admin_force_deactivate"
            tags.append(tag)
    if tags:
        m.save_config(cfg)
    try:
        _miniapp_api().set_connection_mode(
            _miniapp_db_path(), int(user_id), "official")
    except Exception:
        pass
    terminated = False
    try:
        _tag, _acc, _client = _miniapp_live_client(int(user_id))
        from cianet.session_mode import terminate_self_sessions as _term
        await _term(_client)
        terminated = True
    except Exception:
        pass
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    if bot_ref is not None:
        try:
            await bot_ref._stop_and_disable_user_selfbots(user_id)
        except Exception:
            pass
    return {"ok": True, "tags": tags, "session_terminated": terminated,
            "note": "سلف کاربر قطع شد؛ برای فعال‌سازی دوباره باید از "
                    "ربات اصلی وارد شود."}


@app.get("/api/miniapp/admin/finance/orders")
async def miniapp_admin_finance_orders(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    return {"ok": True, "orders": m.list_recent_orders(50),
            "pending_payments": m.list_pending_payments()}


@app.post("/api/miniapp/admin/finance/payments/{pay_id}/approve")
async def miniapp_admin_payment_approve(pay_id: int, request: Request):
    """تایید دستی پرداخت قدیمی (سابقه مالی) — مثل پنل ربات."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    res = m.approve_card_payment_atomic(pay_id, int(ctx["user_id"]))
    if not res.get("applied"):
        raise HTTPException(400, "این پرداخت قبلاً بررسی شده یا معتبر نیست.")
    return {"ok": True, "result": res}


@app.post("/api/miniapp/admin/finance/payments/{pay_id}/reject")
async def miniapp_admin_payment_reject(pay_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    ok = m.review_payment_atomic(pay_id, approve=False,
                                 reviewed_by=int(ctx["user_id"]))
    return {"ok": bool(ok)}


class MiniappBroadcastRequest(BaseModel):
    text: str = ""
    # قالب‌های مستقل: quote/spoiler/italic/bold/underline/strikethrough/monospace
    formats: List[str] = []
    photo_base64: str = ""
    photo_name: str = ""


class MiniappBroadcastDeleteRequest(BaseModel):
    ids: List[int] = []
    all: bool = False


@app.post("/api/miniapp/admin/broadcast")
async def miniapp_admin_broadcast(req: MiniappBroadcastRequest,
                                  request: Request):
    """پیام همگانی قالب‌دار/عکس‌دار: در صف ربات + فوراً در اعلان‌ها."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    photo = _save_broadcast_photo(req.photo_base64, req.photo_name)
    try:
        item = cp.queue_broadcast(
            _miniapp_db_path(), req.text, actor_id=int(ctx["user_id"]),
            is_admin=True, formats=req.formats or [],
            photo_path=photo.get("photo_path"),
            photo_mime=photo.get("photo_mime"))
    except Exception as e:
        _remove_broadcast_photo_file(photo.get("photo_path"))
        raise HTTPException(400, str(e))
    return {"ok": True, "broadcast": item,
            "note": "در صف ارسال ربات قرار گرفت."}


@app.get("/api/miniapp/admin/broadcasts")
async def miniapp_admin_broadcasts(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    return {"ok": True, "broadcasts": _crypto().list_broadcasts(
        _miniapp_db_path(), limit=50)}


@app.post("/api/miniapp/admin/broadcasts/delete")
async def miniapp_admin_broadcasts_delete(
        req: MiniappBroadcastDeleteRequest, request: Request):
    """حذف تاریخچه‌ی همگانی (انتخابی/همه) — از اعلان کاربران هم می‌رود."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    res = _crypto().delete_broadcasts(
        _miniapp_db_path(), ids=req.ids or [], all=bool(req.all),
        is_admin=True)
    for rel in res.get("photo_paths") or []:
        _remove_broadcast_photo_file(rel)
    return {"ok": True, "deleted": res.get("deleted", 0)}


@app.get("/api/miniapp/broadcasts/{broadcast_id}/photo")
async def miniapp_broadcast_photo(broadcast_id: int, request: Request):
    """عکس پیام همگانی — فقط کاربر واردشده (هویت تلگرام)."""
    _miniapp_auth(request)
    item = _crypto().get_broadcast(_miniapp_db_path(), broadcast_id)
    if not item or not item.get("photo_path"):
        raise HTTPException(404, "عکس پیدا نشد")
    root = (Path(DATA_DIR) / "broadcast_photos").resolve()
    path = (Path(DATA_DIR) / item["photo_path"]).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "عکس پیدا نشد")
    from fastapi.responses import FileResponse
    return FileResponse(str(path),
                        media_type=item.get("photo_mime") or "image/jpeg")


@app.get("/api/miniapp/admin/settings")
async def miniapp_admin_settings(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    return {"ok": True,
            "trial_enabled": bool(m.trial_enabled()),
            "trial_days": int(m.trial_days()),
            "group_sub_enabled": bool(m.group_sub_enabled()),
            "group_discount_percent": int(m.group_sub_discount_percent()),
            "required_chats": m.get_required_chats(),
            "discounts": m.list_discount_codes(50),
            "licenses": m.list_licenses(50)}


class MiniappAdminSettingsRequest(BaseModel):
    trial_enabled: Optional[bool] = None
    trial_days: Optional[int] = None
    group_sub_enabled: Optional[bool] = None
    group_discount_percent: Optional[int] = None
    required_chat_add: Optional[str] = None
    required_chat_remove: Optional[str] = None


@app.post("/api/miniapp/admin/settings")
async def miniapp_admin_settings_set(req: MiniappAdminSettingsRequest,
                                     request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    actor = int(ctx["user_id"])
    if req.trial_enabled is not None:
        m.set_setting(m.TRIAL_SETTING_KEY, "1" if req.trial_enabled else "0",
                      actor_id=actor)
    if req.trial_days is not None:
        if not (1 <= int(req.trial_days) <= 30):
            raise HTTPException(400, "روزهای آزمایشی باید ۱ تا ۳۰ باشد.")
        m.set_setting(m.TRIAL_DAYS_SETTING, str(int(req.trial_days)),
                      actor_id=actor)
    if req.group_sub_enabled is not None:
        m.set_setting(m.GROUP_SUB_SETTING_KEY,
                      "1" if req.group_sub_enabled else "0", actor_id=actor)
    if req.group_discount_percent is not None:
        if not (0 <= int(req.group_discount_percent) <= 50):
            raise HTTPException(400, "درصد تخفیف دسته‌جمعی باید ۰ تا ۵۰ باشد.")
        m.set_setting(m.GROUP_DISCOUNT_SETTING_KEY,
                      str(int(req.group_discount_percent)), actor_id=actor)
    if req.required_chat_add:
        uname = req.required_chat_add.strip().lstrip("@")
        chats = m.get_required_chats()
        if uname and all(c.get("u") != uname for c in chats):
            chats.append({"u": uname, "t": uname, "l": ""})
            try:
                m.set_required_chats(chats)
            except Exception as e:
                raise HTTPException(400, str(e))
    if req.required_chat_remove:
        uname = req.required_chat_remove.strip().lstrip("@")
        m.set_required_chats(
            [c for c in m.get_required_chats() if c.get("u") != uname])
    return await miniapp_admin_settings(request)


class MiniappDiscountRequest(BaseModel):
    percent: Optional[int] = None
    max_uses: Optional[int] = None
    toggle_code: Optional[str] = None


@app.post("/api/miniapp/admin/discounts")
async def miniapp_admin_discounts(req: MiniappDiscountRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    if req.toggle_code:
        res = m.toggle_discount_code(req.toggle_code, int(ctx["user_id"]))
    else:
        res = m.create_discount_code(int(req.percent or 0),
                                     int(ctx["user_id"]),
                                     max_uses=int(req.max_uses or 1))
    if res.get("error"):
        raise HTTPException(400, "انجام نشد: %s" % res["error"])
    return {"ok": True, "result": res, "discounts": m.list_discount_codes(50)}


class MiniappLicenseRequest(BaseModel):
    license_type: str = "account"
    duration_days: int = 30
    max_uses: int = 1


@app.post("/api/miniapp/admin/licenses")
async def miniapp_admin_licenses(req: MiniappLicenseRequest,
                                 request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    res = m.create_license(req.license_type, int(req.duration_days),
                           int(ctx["user_id"]), max_uses=int(req.max_uses))
    if res.get("error"):
        raise HTTPException(400, "ساخت لایسنس نشد: %s" % res["error"])
    return {"ok": True, "license": res, "licenses": m.list_licenses(50)}


@app.get("/api/miniapp/chats")
async def miniapp_chats(request: Request, limit: int = 50):
    """Recent chats of the user's live selfbot."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    _tag, _acc, client = _miniapp_live_client(uid)
    limit = max(1, min(int(limit), 200))
    chats = []
    try:
        async for dialog in client.iter_dialogs(limit=limit):
            entity = dialog.entity
            chat_type = "private"
            if hasattr(entity, "megagroup") and entity.megagroup:
                chat_type = "channel"
            elif hasattr(entity, "broadcast") and entity.broadcast:
                chat_type = "channel"
            elif hasattr(entity, "is_group") and entity.is_group:
                chat_type = "group"
            name = getattr(entity, "title", None) or getattr(entity, "first_name", "?")
            chats.append({
                "id": dialog.id,
                "name": name,
                "username": getattr(entity, "username", None),
                "type": chat_type,
                "last_message_date": dialog.date.isoformat() if dialog.date else None,
                "unread": dialog.unread_count or 0,
            })
    except Exception as e:
        print(f"❌ [miniapp chats] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در گرفتن چت‌ها — با پشتیبانی تماس بگیرید.")
    return {"chats": chats, "count": len(chats)}


@app.get("/api/miniapp/chats/{chat_id}/messages")
async def miniapp_chat_messages(chat_id: int, request: Request, limit: int = 50):
    """Messages of one chat (oldest first)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    _tag, _acc, client = _miniapp_live_client(uid)
    limit = max(1, min(int(limit), 200))
    messages = []
    try:
        entity = await client.get_entity(chat_id)
        async for msg in client.iter_messages(entity, limit=limit):
            sender_name = "?"
            if msg.sender:
                sender_name = getattr(msg.sender, "first_name", None) or getattr(msg.sender, "title", None) or "?"
            messages.append({
                "id": msg.id,
                "text": msg.text or "",
                "date": msg.date.isoformat() if msg.date else None,
                "sender_id": msg.sender_id,
                "sender_name": sender_name,
                "out": bool(msg.out),
            })
    except Exception as e:
        print(f"❌ [miniapp messages] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در دریافت پیام‌ها — با پشتیبانی تماس بگیرید.")
    messages.reverse()
    return {"chat_id": chat_id, "messages": messages}


@app.post("/api/miniapp/chats/{chat_id}/send")
async def miniapp_send_message(chat_id: int, req: MiniappSendRequest, request: Request):
    """Send a message via the user's live selfbot.

    Optional ``format`` wraps the (HTML-escaped) text in one Telegram
    HTML tag: bold / italic / underline / strikethrough / monospace /
    spoiler / quote (plan §11).
    """
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    _tag, _acc, client = _miniapp_live_client(uid)
    if not req.text or not req.text.strip():
        raise HTTPException(400, "متن پیام خالی است")
    import html as _html
    text = _html.escape(req.text)
    parse_mode = None
    # §32: no explicit format → the user's global persistent mode applies.
    _api = _miniapp_api()
    _effective = ([req.format] if req.format
                  else _api.get_format_modes(_miniapp_db_path(), uid))
    if _effective:
        if req.format and not _api.normalize_format_mode(req.format):
            raise HTTPException(400, "قالب نامعتبر است")
        # req.text already escaped above; wrap_format_html escapes, so
        # pass the raw text to avoid double-escaping.
        text = _api.wrap_format_html(req.text, _effective)
        parse_mode = "HTML"
    try:
        entity = await client.get_entity(chat_id)
        result = await client.send_message(entity, text, parse_mode=parse_mode)
        return {"ok": True, "message_id": result.id,
                "date": result.date.isoformat() if result.date else None}
    except Exception as e:
        print(f"❌ [miniapp send] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در ارسال پیام — با پشتیبانی تماس بگیرید.")


@app.get("/api/miniapp/market")
async def miniapp_market(request: Request):
    """Crypto market snapshot: shared ~1s server cache +
    single-flight upstream fetch (safe for 1s frontend polling),
    CoinGecko with Binance fallback, sparkline per coin.
    Fails soft — never crashes the panel."""
    _ctx = _miniapp_auth(request)
    return await asyncio.to_thread(_miniapp_api().fetch_market)


@app.get("/api/miniapp/weather")
async def miniapp_weather(request: Request, lat: float = None,
                          lon: float = None, name: str = "",
                          region: str = "", country: str = ""):
    """Weather (plan §31): Kabul + Tehran by default; with lat/lon
    (user location with permission, or a searched city) that place's
    weather + 5-day forecast."""
    _ctx = _miniapp_auth(request)
    if lat is not None and lon is not None:
        return await asyncio.to_thread(
            _miniapp_api().fetch_weather_at, lat, lon, name, region, country)
    return await asyncio.to_thread(_miniapp_api().fetch_weather)


@app.get("/api/miniapp/weather/search")
async def miniapp_weather_search(request: Request, q: str = ""):
    """City search for the weather page (Open-Meteo geocoding)."""
    _ctx = _miniapp_auth(request)
    results = await asyncio.to_thread(_miniapp_api().search_cities, q)
    return {"ok": True, "results": results,
            "error_fa": (None if results or len((q or "").strip()) < 2
                         else "🔎 شهری با این نام پیدا نشد؛ "
                              "اسم شهر را درست بنویس.")}


@app.get("/api/miniapp/hafez")
async def miniapp_hafez(request: Request):
    """فال حافظ: فقط API کاربر (hafez-dxle.onrender.com/all،
    لیست کش‌شده سمت سرور؛ هر بار فال تصادفی متفاوت).

    خروجی موفق {ok: True, title, ghazal_no, verses: [],
    interpretation, summary, image_base64} و خطا
    {ok: False, error, verses: []} است؛ هیچ منبع جایگزین یا
    غزل محلی وجود ندارد. عکس بنر فقط در مینی‌اپ است.
    """
    _ctx = _miniapp_auth(request)
    from cianet.hafez import fal_image_bytes, fetch_fal
    fal = await asyncio.to_thread(fetch_fal)
    if not fal.get("ok"):
        fal["image_base64"] = ""
        return fal
    try:
        import base64 as _b64
        img = await asyncio.to_thread(fal_image_bytes, fal)
        fal["image_base64"] = _b64.b64encode(img).decode()
    except Exception:
        fal["image_base64"] = ""
    return fal


@app.get("/api/miniapp/free-sub")
async def miniapp_free_sub(request: Request):
    """کانفینگ ساب رایگان: دو لینک اشتراک رایگان برای همه کاربران
    (پیش‌فرض مالک؛ ادمین از پنل ادمین عوضشان می‌کند)."""
    _ctx = _miniapp_auth(request)
    from cianet.free_sub import free_sub_payload
    return free_sub_payload(_miniapp_db_path())


class MiniappFreeSubRequest(BaseModel):
    link1: str
    link2: str


@app.post("/api/miniapp/admin/free-sub")
async def miniapp_admin_free_sub_set(req: MiniappFreeSubRequest,
                                     request: Request):
    """ادمین لینک‌های ساب رایگان را بدون تغییر سورس عوض می‌کند."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    from cianet.free_sub import set_free_sub_links
    try:
        links = set_free_sub_links(_miniapp_db_path(), req.link1, req.link2)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "links": links}


@app.get("/api/miniapp/converter")
async def miniapp_converter(request: Request):
    """Currency converter snapshot (plan §31): USD/AFN/Toman rates +
    every coin, for USD<->AFN<->IRT<->crypto conversion."""
    _ctx = _miniapp_auth(request)
    return await asyncio.to_thread(_miniapp_api().fetch_converter)


@app.get("/api/miniapp/convert")
async def miniapp_convert(request: Request, amount: float = 1,
                          from_code: str = "USD", to_code: str = "AFN"):
    """Convert one amount between USD/AFN/IRT/crypto (plan §31)."""
    _ctx = _miniapp_auth(request)
    snap = await asyncio.to_thread(_miniapp_api().fetch_converter)
    result = _miniapp_api().convert_amount(
        amount, from_code, to_code, snap.get("unit_usd") or {})
    if result is None:
        raise HTTPException(400, "ارز یا مبلغ معتبر نیست")
    return {"ok": True, "amount": amount,
            "from": str(from_code).upper(), "to": str(to_code).upper(),
            "result": result, "usd_toman": snap.get("usd_toman"),
            "usd_afn": snap.get("usd_afn"),
            "afn_toman": snap.get("afn_toman")}


class MiniappFormatModeRequest(BaseModel):
    mode: Optional[str] = None  # legacy single mode; null clears all
    modes: Optional[list] = None  # independent switches (preferred)
    toggle: Optional[str] = None  # toggle one format independently


@app.get("/api/miniapp/format-mode")
async def miniapp_format_mode_get(request: Request):
    """Independent global format switches (plan §32): each of the seven
    formats has its own on/off and applies to all outgoing selfbot
    messages in groups/channels/PV until turned off."""
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    modes = api.get_format_modes(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "modes": modes,
            "mode": modes[0] if modes else None,
            "modes_fa": [api.FORMAT_MODE_FA[m] for m in modes]}


@app.post("/api/miniapp/format-mode")
async def miniapp_format_mode_set(req: MiniappFormatModeRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    db = _miniapp_db_path()
    if req.toggle is not None:
        if not api.normalize_format_mode(req.toggle):
            raise HTTPException(400, "قالب نامعتبر است")
        modes = api.toggle_format_mode(db, ctx["user_id"], req.toggle)
    elif req.modes is not None:
        modes = api.set_format_modes(db, ctx["user_id"], req.modes)
    else:
        if req.mode and not api.normalize_format_mode(req.mode):
            raise HTTPException(400, "قالب نامعتبر است")
        api.set_format_mode(db, ctx["user_id"], req.mode)
        modes = api.get_format_modes(db, ctx["user_id"])
    return {"ok": True, "modes": modes,
            "mode": modes[0] if modes else None,
            "modes_fa": [api.FORMAT_MODE_FA[m] for m in modes]}


class MiniappTranslateRequest(BaseModel):
    enabled: Optional[bool] = None
    out_lang: Optional[str] = None
    reply_lang: Optional[str] = None


@app.get("/api/miniapp/translate-settings")
async def miniapp_translate_get(request: Request, q: str = ""):
    """Auto-translate + reply-translate settings (shared state with the
    panel button and dot commands) and the searchable language list."""
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    from cianet.phase2 import search_translate_langs
    settings = api.get_translate_settings(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, **settings,
            "languages": search_translate_langs(q)}


@app.post("/api/miniapp/translate-settings")
async def miniapp_translate_set(req: MiniappTranslateRequest,
                                request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        settings = api.set_translate_settings(
            _miniapp_db_path(), ctx["user_id"], enabled=req.enabled,
            out_lang=req.out_lang, reply_lang=req.reply_lang)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True, **settings}


class MiniappCopyRequest(BaseModel):
    link: str


@app.get("/api/miniapp/copy")
async def miniapp_copy_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _miniapp_api().list_copy_requests(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/copy")
async def miniapp_copy_enqueue(req: MiniappCopyRequest, request: Request):
    """Queue a content-copy request; the user's own selfbot executes
    it (only content that account can already open) and the copy is
    delivered to the user's bot PV."""
    ctx = _miniapp_auth(request)
    try:
        item = _miniapp_api().enqueue_copy_request(
            _miniapp_db_path(), ctx["user_id"], req.link)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ سلف خودت کپی را به پیوی ربات می‌فرستد."}


class MiniappMusicRequest(BaseModel):
    kind: str = "search"        # search | suggest
    query: str = ""


@app.get("/api/miniapp/music")
async def miniapp_music_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _miniapp_api().list_music_requests(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/music")
async def miniapp_music_enqueue(req: MiniappMusicRequest,
                                request: Request):
    """جستجو موزیک / پیشنهاد آهنگ داخل مینی‌اپ (ᵛ¹ˑ⁶): همان بک‌اند
    دستورهای .جستجو آهنگ و .پیشنهاد آهنگ؛ سلف خود کاربر اجرا می‌کند،
    پیشرفت با MB همین‌جا دیده می‌شود و آهنگ به پیوی ربات کمکی می‌رود."""
    ctx = _miniapp_auth(request)
    try:
        item = _miniapp_api().enqueue_music_request(
            _miniapp_db_path(), ctx["user_id"], req.kind, req.query)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ آهنگ به پیوی ربات کمکی می‌آید."}


class MiniappDeleteMyRequest(BaseModel):
    chat_ref: str            # numeric id or @username of group/private
    count: Optional[object] = None  # None/"all" = all own; else 1..1000


@app.get("/api/miniapp/delete-my")
async def miniapp_delete_my_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _miniapp_api().list_delete_requests(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/delete-my")
async def miniapp_delete_my_enqueue(req: MiniappDeleteMyRequest,
                                    request: Request):
    """Queue a delete-my-messages request from the Mini App's
    dedicated section: numeric id or @username of a group/private
    chat + how many of the user's OWN messages to delete (default:
    all). The user's own selfbot executes it batched within Telegram
    limits; progress/result come back through the list endpoint."""
    ctx = _miniapp_auth(request)
    try:
        item = _miniapp_api().enqueue_delete_request(
            _miniapp_db_path(), ctx["user_id"], req.chat_ref, req.count)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ سلف خودت فقط پیام‌های خودت را "
                       "در آن چت حذف می‌کند."}


class MiniappCleanupRequest(BaseModel):
    action: str                      # scan | run
    scan_id: Optional[int] = None    # run: اسکن تاییدشده


@app.get("/api/miniapp/deleted-cleanup")
async def miniapp_deleted_cleanup_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _miniapp_api().list_cleanup_requests(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/deleted-cleanup")
async def miniapp_deleted_cleanup_enqueue(req: MiniappCleanupRequest,
                                          request: Request):
    """Deleted-account cleanup: scan first (count + preview list),
    delete only after the user confirms that exact preview."""
    ctx = _miniapp_auth(request)
    try:
        item = _miniapp_api().enqueue_cleanup_request(
            _miniapp_db_path(), ctx["user_id"], req.action, req.scan_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item,
            "note_fa": ("اسکن ثبت شد؛ سلف خودت حساب‌های حذف‌شده را "
                        "پیدا می‌کند." if req.action == "scan" else
                        "حذف ثبت شد؛ فقط همان فهرست تاییدشده پاک "
                        "می‌شود. حذف برگشت ندارد.")}


class MiniappInactiveCleanupRequest(BaseModel):
    kind: str                        # channel | group | all
    action: str                      # scan | run
    scan_id: Optional[int] = None    # run: اسکن تاییدشده
    days: Optional[int] = 60         # قدیمی؛ پیش‌فرض ۲ ماه
    months: Optional[int] = None     # بازه دلخواه ۱ تا ۲۴ ماه
    selected_ids: Optional[List[int]] = None  # run: فقط انتخاب‌شده‌ها


@app.get("/api/miniapp/inactive-cleanup")
async def miniapp_inactive_cleanup_list(request: Request,
                                        kind: Optional[str] = None):
    ctx = _miniapp_auth(request)
    try:
        items = _miniapp_api().list_inactive_requests(
            _miniapp_db_path(), ctx["user_id"], kind=kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "items": items}


@app.post("/api/miniapp/inactive-cleanup")
async def miniapp_inactive_cleanup_enqueue(
        req: MiniappInactiveCleanupRequest, request: Request):
    """Inactive channel/group cleanup (default 2 months): scan first
    (preview with last activity), leave only after the user confirms
    that exact preview. Irreversible."""
    ctx = _miniapp_auth(request)
    try:
        item = _miniapp_api().enqueue_inactive_request(
            _miniapp_db_path(), ctx["user_id"], req.kind, req.action,
            req.scan_id, req.days, months=req.months,
            selected_ids=req.selected_ids)
    except ValueError as e:
        raise HTTPException(400, str(e))
    noun = {"channel": "کانال", "group": "گروه"}.get(
        req.kind, "گروه و کانال")
    return {"ok": True, "item": item,
            "note_fa": (f"اسکن ثبت شد؛ سلف خودت {noun}های بی‌فعالیت "
                        "را پیدا می‌کند." if req.action == "scan" else
                        f"خروج ثبت شد؛ فقط از همان فهرست تاییدشده "
                        f"{noun}ها خارج می‌شوی. برگشت ندارد.")}


class MiniappTrackerRequest(BaseModel):
    enabled: bool


class MiniappTrackerDeleteRequest(BaseModel):
    ids: Optional[List[int]] = None


@app.get("/api/miniapp/tracker")
async def miniapp_tracker_get(request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    enabled = api.get_tracker_enabled(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "enabled": bool(enabled),
            "log": api.list_tracker_log(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/tracker")
async def miniapp_tracker_set(req: MiniappTrackerRequest, request: Request):
    ctx = _miniapp_auth(request)
    enabled = _miniapp_api().set_tracker_enabled(
        _miniapp_db_path(), ctx["user_id"], req.enabled)
    return {"ok": True, "enabled": enabled}


@app.post("/api/miniapp/tracker/delete")
async def miniapp_tracker_delete(req: MiniappTrackerDeleteRequest,
                                 request: Request):
    ctx = _miniapp_auth(request)
    deleted = _miniapp_api().delete_tracker_log_ids(
        _miniapp_db_path(), ctx["user_id"], req.ids or [])
    return {"ok": True, "deleted": deleted}


@app.post("/api/miniapp/tracker/clear")
async def miniapp_tracker_clear(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_api().clear_tracker_log(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "log": []}


# ─── تاگل‌های ساده‌ی سلف: تیک خودکار، سکوت، محافظت ورود ──────────
# همان bot_states به‌ازای tag که دستور نقطه‌دار و پنل ربات می‌نویسند؛
# سلف زنده (حتی در سرویس جدا) هر ۵ ثانیه از همان‌جا همگام می‌شود.
_SELF_FEATURE_KEYS = ("auto_read_pv", "auto_read_group",
                      "auto_read_channel", "silence_all",
                      "login_code_guard")


class MiniappSelfFeaturesRequest(BaseModel):
    auto_read_pv: Optional[bool] = None
    auto_read_group: Optional[bool] = None
    auto_read_channel: Optional[bool] = None
    silence_all: Optional[bool] = None
    login_code_guard: Optional[bool] = None


def _self_features_payload(uid: int) -> dict:
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    st = {}
    if tag:
        try:
            st = m.get_all_state(tag) or {}
        except Exception:
            st = {}
    # bot_states ملاک مشترک است (دکمه پنل/دستور نقطه‌دار مستقیم
    # همان را می‌نویسند و سلف زنده ظرف چند ثانیه همگام می‌شود)؛
    # مقدار نمونه‌ی زنده فقط وقتی کلید در state نیست خوانده می‌شود،
    # وگرنه تاگل تازه‌ی پنل در مینی‌اپ کهنه دیده می‌شد.
    try:
        _t, _a, bot = _miniapp_live_bot(uid)
        for k in _SELF_FEATURE_KEYS:
            if st.get(k) is None:
                st[k] = bool(getattr(bot, k, False))
    except Exception:
        pass
    return {"ok": True, "self_logged_in": bool(tag),
            "enabled": bool(st.get("enabled", False)),
            **{k: bool(st.get(k, False)) for k in _SELF_FEATURE_KEYS}}


@app.get("/api/miniapp/self-features")
async def miniapp_self_features_get(request: Request):
    ctx = _miniapp_auth(request)
    return _self_features_payload(int(ctx["user_id"]))


@app.post("/api/miniapp/self-features")
async def miniapp_self_features_set(req: MiniappSelfFeaturesRequest,
                                    request: Request):
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    if not tag:
        raise HTTPException(
            503, "سلفی برای شما فعال نشده است — اول شماره را بفرست و فعالش کن")
    writes = {k: bool(getattr(req, k)) for k in _SELF_FEATURE_KEYS
              if getattr(req, k) is not None}
    for k, v in writes.items():
        m.set_state(tag, k, v)
    try:
        _t, _a, bot = _miniapp_live_bot(uid)
        for k, v in writes.items():
            setattr(bot, k, v)
    except Exception:
        pass  # سرویس جدا: سلف ظرف چند ثانیه از bot_states همگام می‌شود
    return _self_features_payload(uid)


class MiniappTabchiRequest(BaseModel):
    enabled: Optional[bool] = None
    interval: Optional[int] = None


def _tabchi_payload(uid: int) -> dict:
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    st = {}
    if tag:
        try:
            st = m.get_all_state(tag) or {}
        except Exception:
            st = {}
    has = bool(st.get("tabchi_chat") and (
        st.get("tabchi_text") or st.get("tabchi_media")))
    return {"ok": True, "self_logged_in": bool(tag),
            "enabled": bool(st.get("tabchi_running")),
            "interval": int(st.get("tabchi_interval") or 5),
            "has_message": has,
            "chat_id": st.get("tabchi_chat"),
            "preview": str(st.get("tabchi_text") or "")[:80],
            "sent_count": int(st.get("tabchi_sent_count") or 0),
            "next_run_at": st.get("tabchi_next_run_at")}


@app.get("/api/miniapp/tabchi")
async def miniapp_tabchi_get(request: Request):
    ctx = _miniapp_auth(request)
    return _tabchi_payload(int(ctx["user_id"]))


@app.post("/api/miniapp/tabchi")
async def miniapp_tabchi_set(req: MiniappTabchiRequest,
                             request: Request):
    import time as _time
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    if not tag:
        raise HTTPException(
            503, "سلفی برای شما فعال نشده است")
    st = m.get_all_state(tag) or {}
    if req.interval is not None:
        interval = int(req.interval)
        if interval < 5 or interval > 1440:
            raise HTTPException(
                400, "فاصله تبچی باید بین 5 تا 1440 دقیقه باشد")
        m.set_state(tag, "tabchi_interval", interval)
        if st.get("tabchi_running"):
            m.set_state(tag, "tabchi_next_run_at",
                        _time.time() + interval * 60)
    if req.enabled is not None:
        if req.enabled and not (st.get("tabchi_chat") and (
                st.get("tabchi_text") or st.get("tabchi_media"))):
            raise HTTPException(
                400, "اول روی پیام ریپلای بزن و «.انتخاب تبچی 10» "
                     "را بفرست")
        m.set_state(tag, "tabchi_running", bool(req.enabled))
        if req.enabled:
            m.set_state(tag, "tabchi_next_run_at", _time.time())
    return _tabchi_payload(uid)


class MiniappPresenceRequest(BaseModel):
    mode: str  # online | offline | normal (mutually exclusive)


@app.get("/api/miniapp/presence")
async def miniapp_presence_get(request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    mode = api.get_presence_mode(_miniapp_db_path(), ctx["user_id"]) or "offline"
    return {"ok": True, "mode": mode, "mode_fa": api.PRESENCE_MODE_FA[mode]}


@app.post("/api/miniapp/presence")
async def miniapp_presence_set(req: MiniappPresenceRequest, request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        mode = api.set_presence_mode(
            _miniapp_db_path(), ctx["user_id"], req.mode)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "mode": mode, "mode_fa": api.PRESENCE_MODE_FA[mode],
            "note_fa": "سلف حداکثر تا چند ثانیه دیگر وضعیت را اعمال می‌کند."}


class MiniappReplyTextRequest(BaseModel):
    kind: str  # enemy | friend
    text: str


class MiniappReplyTextDeleteRequest(BaseModel):
    kind: str
    id: int


class MiniappReplyTextEditRequest(BaseModel):
    kind: str
    id: int
    text: str


@app.get("/api/miniapp/reply-texts")
async def miniapp_reply_texts_list(request: Request, kind: str = ""):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        if kind:
            items = api.list_reply_texts(
                _miniapp_db_path(), ctx["user_id"], kind)
            return {"ok": True, "kind": kind, "items": items}
        return {"ok": True,
                "enemy": api.list_reply_texts(
                    _miniapp_db_path(), ctx["user_id"], "enemy"),
                "friend": api.list_reply_texts(
                    _miniapp_db_path(), ctx["user_id"], "friend")}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/miniapp/reply-texts/edit")
async def miniapp_reply_texts_edit(req: MiniappReplyTextEditRequest,
                                   request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        item = api.edit_reply_text(
            _miniapp_db_path(), ctx["user_id"], req.kind, req.text,
            text_id=req.id)
        items = api.list_reply_texts(
            _miniapp_db_path(), ctx["user_id"], req.kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item, "items": items}


@app.post("/api/miniapp/reply-texts")
async def miniapp_reply_texts_add(req: MiniappReplyTextRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        item = api.add_reply_text(
            _miniapp_db_path(), ctx["user_id"], req.kind, req.text)
        items = api.list_reply_texts(
            _miniapp_db_path(), ctx["user_id"], req.kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "item": item, "items": items}


@app.post("/api/miniapp/reply-texts/delete")
async def miniapp_reply_texts_delete(req: MiniappReplyTextDeleteRequest,
                                     request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        deleted = api.delete_reply_text(
            _miniapp_db_path(), ctx["user_id"], req.kind, text_id=req.id)
        items = api.list_reply_texts(
            _miniapp_db_path(), ctx["user_id"], req.kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "deleted": deleted, "items": items}


# ─── شش قابلیت تازه (cianet/user_features.py) ─────────────────────
# پاسخ کلمه‌ای، پیام زمان‌بندی، ذخیره استوری/عکس پروفایل، آمار گروه،
# بکاپ تنظیمات و پاسخ آفلاین. آیدی کاربر فقط از _miniapp_auth
# (initData تلگرام) می‌آید و هرگز از بدنه‌ی درخواست خوانده نمی‌شود؛
# همان state مشترک پنل ربات و دستور نقطه‌دار است.
_user_features_mod = None


def _user_features():
    global _user_features_mod
    if _user_features_mod is None:
        from cianet import user_features as _uf
        _user_features_mod = _uf
    return _user_features_mod


def _uf_call(fn, *args, **kwargs):
    try:
        return fn(_miniapp_db_path(), *args, **kwargs)
    except ValueError as e:
        raise HTTPException(400, str(e))


class MiniappKwRuleRequest(BaseModel):
    keyword: str
    reply: str


class MiniappKwToggleRequest(BaseModel):
    enabled: Optional[bool] = None
    rule_id: Optional[int] = None
    active: Optional[bool] = None


@app.get("/api/miniapp/kw-reply")
async def miniapp_kw_reply_list(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    return {"ok": True,
            "enabled": uf.kw_get_settings(
                _miniapp_db_path(), ctx["user_id"])["enabled"],
            "items": uf.kw_list_rules(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/kw-reply")
async def miniapp_kw_reply_add(req: MiniappKwRuleRequest,
                               request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.kw_add_rule, ctx["user_id"], req.keyword, req.reply)
    return {"ok": True, "item": item,
            "items": uf.kw_list_rules(_miniapp_db_path(), ctx["user_id"])}


class MiniappKwEditRequest(BaseModel):
    id: int
    reply: str
    keyword: Optional[str] = None


@app.post("/api/miniapp/kw-reply/edit")
async def miniapp_kw_reply_edit(req: MiniappKwEditRequest, request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.kw_edit_rule, ctx["user_id"], req.reply,
                    rule_id=req.id, keyword=req.keyword)
    return {"ok": True, "item": item,
            "items": uf.kw_list_rules(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/kw-reply/toggle")
async def miniapp_kw_reply_toggle(req: MiniappKwToggleRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    if req.rule_id is not None and req.active is not None:
        uf.kw_set_rule_active(_miniapp_db_path(), ctx["user_id"],
                              req.rule_id, req.active)
    elif req.enabled is not None:
        uf.kw_set_enabled(_miniapp_db_path(), ctx["user_id"], req.enabled)
    return {"ok": True,
            "enabled": uf.kw_get_settings(
                _miniapp_db_path(), ctx["user_id"])["enabled"],
            "items": uf.kw_list_rules(_miniapp_db_path(), ctx["user_id"])}


class MiniappIdRequest(BaseModel):
    id: int


@app.post("/api/miniapp/kw-reply/delete")
async def miniapp_kw_reply_delete(req: MiniappIdRequest, request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    deleted = uf.kw_delete_rule(_miniapp_db_path(), ctx["user_id"],
                                rule_id=req.id)
    return {"ok": True, "deleted": deleted,
            "items": uf.kw_list_rules(_miniapp_db_path(), ctx["user_id"])}


class MiniappScheduleRequest(BaseModel):
    chat_ref: str
    text: str
    date: str                 # YYYY-MM-DD (local, chosen timezone)
    time: Optional[str] = None  # HH:MM
    timezone: str = "tehran"  # kabul | tehran


@app.get("/api/miniapp/scheduled")
async def miniapp_scheduled_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _user_features().schedule_list(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/scheduled")
async def miniapp_scheduled_add(req: MiniappScheduleRequest,
                                request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.schedule_add, ctx["user_id"], req.chat_ref,
                    req.text, req.date, req.time, req.timezone)
    return {"ok": True, "item": item,
            "items": uf.schedule_list(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/scheduled/cancel")
async def miniapp_scheduled_cancel(req: MiniappIdRequest,
                                   request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    cancelled = uf.schedule_cancel(_miniapp_db_path(), ctx["user_id"],
                                   req.id)
    return {"ok": True, "cancelled": cancelled,
            "items": uf.schedule_list(_miniapp_db_path(), ctx["user_id"])}


class MiniappStorySaveRequest(BaseModel):
    target_ref: str
    want: str = "both"  # both | story | profile


@app.get("/api/miniapp/story-save")
async def miniapp_story_save_list(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    return {"ok": True,
            "requests": uf.story_list_requests(
                _miniapp_db_path(), ctx["user_id"]),
            "items": uf.story_list_items(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/story-save")
async def miniapp_story_save_enqueue(req: MiniappStorySaveRequest,
                                     request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.story_enqueue, ctx["user_id"], req.target_ref,
                    req.want)
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ سلف خودت فایل‌ها را به پیوی "
                       "ربات می‌فرستد و این‌جا هم قابل دیدن‌اند."}


@app.get("/api/miniapp/story-save/file/{item_id}")
async def miniapp_story_save_file(item_id: int, request: Request):
    """سرو فایل ذخیره‌شده فقط برای مالکش (احراز initData)."""
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = uf.story_get_item(_miniapp_db_path(), ctx["user_id"], item_id)
    if not item or not item.get("file_path"):
        raise HTTPException(404, "فایل پیدا نشد")
    path = Path(item["file_path"])
    # مسیر باید داخل پوشه‌ی ذخیره‌ی همین کاربر باشد
    try:
        allowed_root = (Path(DATA_DIR) / "downloads" / "story_saves"
                        / str(ctx["user_id"])).resolve()
        resolved = path.resolve()
    except Exception:
        raise HTTPException(404, "فایل پیدا نشد")
    if allowed_root not in resolved.parents or not resolved.is_file():
        raise HTTPException(404, "فایل پیدا نشد")
    from fastapi.responses import FileResponse
    return FileResponse(str(resolved))


class MiniappGroupStatsRequest(BaseModel):
    # فرانت قدیمی/کش‌شده {chat: ...} می‌فرستاد و 422 می‌گرفت؛ هر دو
    # کلید قبول است تا هیچ‌وقت خطای خام اعتبارسنجی به کاربر نرسد.
    chat_ref: Optional[str] = None
    chat: Optional[str] = None
    days: int = 7


@app.get("/api/miniapp/group-stats")
async def miniapp_group_stats_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _user_features().gstats_list(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/group-stats")
async def miniapp_group_stats_enqueue(req: MiniappGroupStatsRequest,
                                      request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    chat_ref = (req.chat_ref or req.chat or "").strip()
    if not chat_ref:
        raise HTTPException(
            400, "لینک گروه، @یوزرنیم یا آیدی عددی گروه را وارد کن")
    item = _uf_call(uf.gstats_enqueue, ctx["user_id"], chat_ref,
                    req.days)
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ سلف خودت پیام‌های گروه را "
                       "می‌شمارد و نتیجه این‌جا می‌آید."}


class MiniappGroupAdminsRequest(BaseModel):
    chat_ref: str


@app.get("/api/miniapp/group-admins")
async def miniapp_group_admins_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _user_features().gadm_list(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/group-admins")
async def miniapp_group_admins_enqueue(req: MiniappGroupAdminsRequest,
                                       request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.gadm_enqueue, ctx["user_id"], req.chat_ref)
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ مالک اول و بعد ادمین‌های گروه "
                       "داخل پیوی ربات ارسال می‌شود و نتیجه این‌جا هم "
                       "می‌آید."}


def _chat_export_page(token: str):
    from cianet.chat_export import resolve_export_link
    path = resolve_export_link(_miniapp_db_path(), token)
    if not path:
        raise HTTPException(
            404, "لینک خروجی چت پیدا نشد یا منقضی شده است")
    from fastapi.responses import FileResponse
    return FileResponse(
        path, media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "private, no-store",
                 "X-Robots-Tag": "noindex, nofollow",
                 "Referrer-Policy": "no-referrer"})


def _chat_export_media(token: str, msg_id: int, dl: int = 0):
    """رسانه‌ی ذخیره‌شده‌ی یک پیامِ همان لینک خروجی.

    FileResponse خودش Range را پشتیبانی می‌کند (جلو/عقب ویدیو و
    ویس). dl=1 یعنی دانلود با اسم فایل، وگرنه نمایش/پخش در صفحه.
    """
    from cianet.chat_export import resolve_export_media
    media_root = str(Path(DATA_DIR) / "tracker_media" / "archive")
    info = resolve_export_media(
        _miniapp_db_path(), token, msg_id, media_root=media_root)
    if not info:
        raise HTTPException(404, "رسانه پیدا نشد یا منقضی شده است")
    from fastapi.responses import FileResponse
    return FileResponse(
        info["path"], media_type=info["mime"],
        filename=info["file_name"] if dl else None,
        content_disposition_type="attachment" if dl else "inline",
        headers={"Cache-Control": "private, no-store",
                 "X-Robots-Tag": "noindex, nofollow",
                 "Referrer-Policy": "no-referrer",
                 "X-Content-Type-Options": "nosniff"})


@app.get("/chat-export/{token}")
async def chat_export_link_page(token: str):
    """صفحه‌ی خروجی چت با لینک بلند قدیمی (۳۰ روزه، سازگاری عقب).

    بدون لاگین است چون خود توکن راز است؛ فقط هش توکن در DB است.
    هرکس لینک را داشته باشد صفحه را می‌بیند."""
    return _chat_export_page(token)


@app.get("/chat-export/{token}/media/{msg_id}")
async def chat_export_link_media(token: str, msg_id: int, dl: int = 0):
    return _chat_export_media(token, msg_id, dl)


@app.get("/e/{code}")
async def chat_export_short_page(code: str):
    """صفحه‌ی خروجی چت با لینک کوتاه ‎/e/<code>‎ (۸ نویسه، ۳۰ روزه)."""
    return _chat_export_page(code)


@app.get("/e/{code}/media/{msg_id}")
async def chat_export_short_media(code: str, msg_id: int, dl: int = 0):
    return _chat_export_media(code, msg_id, dl)


class MiniappChatIdRequest(BaseModel):
    chat_ref: str


@app.get("/api/miniapp/chat-id")
async def miniapp_chat_id_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"ok": True, "items": _user_features().chat_id_list(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/chat-id")
async def miniapp_chat_id_enqueue(req: MiniappChatIdRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.chat_id_enqueue, ctx["user_id"], req.chat_ref)
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ آیدی عددی کامل گروه/کانال و "
                       "مالک (اگر تلگرام نشان بدهد) این‌جا و داخل "
                       "پیوی ربات می‌آید."}


class MiniappBackupSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    # Legacy Mini App key for the same toggle; accepted as an alias
    # so an older cached frontend cannot silently no-op the switch.
    auto: Optional[bool] = None
    interval_hours: Optional[int] = None


@app.get("/api/miniapp/settings-backup")
async def miniapp_settings_backup_list(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    _settings = uf.backup_get_settings(
        _miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "settings": _settings,
            "enabled": _settings["enabled"],
            "auto": _settings["enabled"],
            "items": uf.list_settings_backups(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/settings-backup")
async def miniapp_settings_backup_now(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.create_settings_backup, ctx["user_id"], "manual")
    return {"ok": True, "item": item,
            "settings": uf.backup_get_settings(
                _miniapp_db_path(), ctx["user_id"]),
            "items": uf.list_settings_backups(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/settings-backup/settings")
async def miniapp_settings_backup_settings(
        req: MiniappBackupSettingsRequest, request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    _enabled = req.enabled if req.enabled is not None else req.auto
    settings = _uf_call(uf.backup_set_settings, ctx["user_id"],
                        _enabled, req.interval_hours)
    return {"ok": True, "settings": settings,
            "enabled": settings["enabled"],
            "auto": settings["enabled"]}


@app.post("/api/miniapp/settings-backup/restore")
async def miniapp_settings_backup_restore(req: MiniappIdRequest,
                                          request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    summary = _uf_call(uf.restore_settings_backup, ctx["user_id"], req.id)
    return {"ok": True, "summary": summary,
            "items": uf.list_settings_backups(
                _miniapp_db_path(), ctx["user_id"])}


class MiniappOfflineSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    cooldown_hours: Optional[float] = None
    idle_minutes: Optional[int] = None


class MiniappOfflineTextRequest(BaseModel):
    text: str


@app.get("/api/miniapp/offline-reply")
async def miniapp_offline_reply_get(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    settings = uf.offline_get_settings(
        _miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "settings": settings,
            "enabled": settings["enabled"],
            "items": uf.offline_list_texts(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/offline-reply/settings")
async def miniapp_offline_reply_settings(
        req: MiniappOfflineSettingsRequest, request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    settings = _uf_call(uf.offline_set_settings, ctx["user_id"],
                        req.enabled, req.cooldown_hours, req.idle_minutes)
    return {"ok": True, "settings": settings,
            "items": uf.offline_list_texts(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/offline-reply/texts")
async def miniapp_offline_reply_add_text(
        req: MiniappOfflineTextRequest, request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.offline_add_text, ctx["user_id"], req.text)
    return {"ok": True, "item": item,
            "items": uf.offline_list_texts(
                _miniapp_db_path(), ctx["user_id"])}


class MiniappOfflineEditRequest(BaseModel):
    id: int
    text: str


@app.post("/api/miniapp/offline-reply/texts/edit")
async def miniapp_offline_reply_edit_text(req: MiniappOfflineEditRequest,
                                          request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    item = _uf_call(uf.offline_edit_text, ctx["user_id"], req.text,
                    text_id=req.id)
    return {"ok": True, "item": item,
            "items": uf.offline_list_texts(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/offline-reply/texts/delete")
async def miniapp_offline_reply_delete_text(req: MiniappIdRequest,
                                            request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    deleted = uf.offline_delete_text(_miniapp_db_path(), ctx["user_id"],
                                     text_id=req.id)
    return {"ok": True, "deleted": deleted,
            "items": uf.offline_list_texts(
                _miniapp_db_path(), ctx["user_id"])}


@app.get("/api/miniapp/ip-test")
async def miniapp_ip_test(request: Request):
    """Clean-IP test (plan §31): geo info + clean verdict for the
    requesting user's own IP (trusted-proxy aware client IP)."""
    _ctx = _miniapp_auth(request)
    return _miniapp_api().fetch_ip_info(_get_client_ip(request))


@app.get("/api/miniapp/speedtest/ping")
async def miniapp_speedtest_ping(request: Request):
    """Tiny ping target for the Mini App speed test."""
    _ctx = _miniapp_auth(request)
    return {"ok": True, "ts": int(time.time() * 1000)}


@app.get("/api/miniapp/speedtest/download")
async def miniapp_speedtest_download(request: Request,
                                     bytes: int = 10000000):
    """Incompressible payload so the Mini App can measure the user's
    real download speed against this server (capped)."""
    _ctx = _miniapp_auth(request)
    import os as _os
    from fastapi.responses import StreamingResponse as _SR
    total = max(100_000, min(int(bytes or 0), 50_000_000))

    def _gen():
        left = total
        while left > 0:
            chunk = _os.urandom(min(262144, left))
            left -= len(chunk)
            yield chunk
    return _SR(_gen(), media_type="application/octet-stream",
               headers={"Content-Length": str(total),
                        "Cache-Control": "no-store"})


@app.post("/api/miniapp/speedtest/upload")
async def miniapp_speedtest_upload(request: Request):
    """Sink for the Mini App upload measurement (capped)."""
    _ctx = _miniapp_auth(request)
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > 50_000_000:
            break
    return {"ok": True, "bytes": total}


@app.get("/api/miniapp/fiat")
async def miniapp_fiat(request: Request):
    """Fiat currency rates with Toman prices (30-min cache)."""
    _ctx = _miniapp_auth(request)
    return await asyncio.to_thread(_miniapp_api().fetch_fiat)


@app.get("/api/miniapp/price-alerts")
async def miniapp_price_alerts_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"alerts": _miniapp_api().list_price_alerts(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/price-alerts")
async def miniapp_price_alerts_add(req: MiniappPriceAlertRequest, request: Request):
    ctx = _miniapp_auth(request)
    try:
        alert = _miniapp_api().add_price_alert(
            _miniapp_db_path(), ctx["user_id"],
            req.symbol, req.target_usd, req.direction)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "alert": alert,
            "alerts": _miniapp_api().list_price_alerts(
                _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/price-alerts/delete")
async def miniapp_price_alerts_delete(req: MiniappPriceAlertDeleteRequest,
                                      request: Request):
    ctx = _miniapp_auth(request)
    alerts = _miniapp_api().delete_price_alert(
        _miniapp_db_path(), ctx["user_id"], req.id)
    return {"ok": True, "alerts": alerts}


@app.get("/api/miniapp/favorites")
async def miniapp_favorites_list(request: Request):
    ctx = _miniapp_auth(request)
    return {"favorites": _miniapp_api().list_favorites(
        _miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/favorites")
async def miniapp_favorites_toggle(req: MiniappFavoriteRequest, request: Request):
    ctx = _miniapp_auth(request)
    try:
        favorites = _miniapp_api().toggle_favorite(
            _miniapp_db_path(), ctx["user_id"], req.symbol)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "favorites": favorites}


@app.get("/api/miniapp/profile/{user_id}")
async def miniapp_profile(user_id: int, request: Request):
    """Telegram profile card (plan §5): stored profile + live lookup
    via the user's selfbot when available. ``phone`` is returned only
    when Telegram itself exposes it; otherwise null (a hidden number
    cannot be obtained)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    db_path = _miniapp_db_path()
    profile = _miniapp_api().get_tg_profile(db_path, user_id) or {}
    source = "db" if profile else "none"
    live = False
    try:
        _tag, _acc, client = _miniapp_live_client(uid)
        entity = await client.get_entity(user_id)
        live = True
        source = "live"
        _bio = None
        try:
            from telethon.tl.functions.users import GetFullUserRequest
            _full = await client(GetFullUserRequest(user_id))
            _bio = getattr(getattr(_full, "full_user", None),
                           "about", None)
        except Exception:
            pass
        user_dict = {
            "id": getattr(entity, "id", user_id),
            "username": getattr(entity, "username", None),
            "first_name": getattr(entity, "first_name", None),
            "last_name": getattr(entity, "last_name", None),
            "bio": _bio,
            # Telethon only fills .phone when Telegram exposes it.
            "phone": getattr(entity, "phone", None),
            "is_premium": bool(getattr(entity, "premium", False)),
            "photo_file_id": None,
        }
        synced = _miniapp_api().upsert_tg_profile(db_path, user_dict)
        if synced:
            profile = synced
    except HTTPException:
        pass  # no live selfbot — fall back to the stored profile
    except Exception as e:
        print(f"❌ [miniapp profile] live lookup error: {type(e).__name__}: {e}")
    return {
        "user_id": int(user_id),
        "username": profile.get("username"),
        "first_name": profile.get("first_name"),
        "last_name": profile.get("last_name"),
        "bio": profile.get("bio"),
        "phone": profile.get("phone"),  # None when hidden / unknown
        "is_premium": bool(profile.get("is_premium")),
        "photo_file_id": profile.get("photo_file_id"),
        "last_seen": profile.get("last_seen"),
        "live": live,
        "source": source,
    }


@app.get("/api/miniapp/theme")
async def miniapp_theme_get(request: Request):
    """Per-user Mini App theme settings (plan §2)."""
    ctx = _miniapp_auth(request)
    return {"theme": _miniapp_api().get_theme(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/theme")
async def miniapp_theme_set(req: MiniappThemeRequest, request: Request):
    """Save Mini App theme / button design — ADMIN ONLY (plan §31).

    Only the admin (ADMIN_ID env) may change button colors/texts in
    the Mini App; normal users cannot save theme changes at all.
    Enforced here on the backend, not just by hiding the UI."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    saved = _miniapp_api().save_theme(_miniapp_db_path(), ctx["user_id"], req.theme or {})
    return {"ok": True, "theme": saved}


@app.get("/api/miniapp/theme/bot")
async def miniapp_bot_theme_get(request: Request):
    """Bot button theme + ALL-buttons registry — admin only.

    The editor lists every bot button (main/helper/admin/reseller/
    reporter/nav) grouped by section; the bot applies saved overrides
    on the next menu render without any source change."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    from cianet.button_registry import registry_payload
    return {"theme": _miniapp_api().get_bot_theme(_miniapp_db_path()),
            "registry": registry_payload()}


@app.post("/api/miniapp/theme/bot")
async def miniapp_bot_theme_set(req: MiniappThemeRequest, request: Request):
    """Save the bot button theme — admin only. The bot reads it on the
    next menu render, so button text/icon/color change without any
    source change. No Telegram ID is hardcoded; admin is the ADMIN_ID."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    from cianet.button_registry import sanitize_buttons
    theme = dict(req.theme or {})
    theme["buttons"] = sanitize_buttons(theme.get("buttons"))
    saved = _miniapp_api().save_bot_theme(_miniapp_db_path(), theme)
    return {"ok": True, "theme": saved}


@app.get("/api/miniapp/keyword-alerts")
async def miniapp_keyword_alerts_list(request: Request):
    """List the user's keyword alerts (plan §16)."""
    ctx = _miniapp_auth(request)
    return {"keywords": _miniapp_api().list_keyword_alerts(_miniapp_db_path(), ctx["user_id"])}


@app.post("/api/miniapp/keyword-alerts")
async def miniapp_keyword_alerts_add(req: MiniappKeywordRequest, request: Request):
    """Store keyword alerts for the user (plan §16)."""
    ctx = _miniapp_auth(request)
    keywords = list(req.keywords or [])
    if req.keyword:
        keywords.append(req.keyword)
    if not keywords:
        raise HTTPException(400, "حداقل یک کلمه کلیدی لازم است")
    if len(keywords) > 50:
        raise HTTPException(400, "حداکثر ۵۰ کلمه کلیدی")
    saved = _miniapp_api().add_keyword_alerts(_miniapp_db_path(), ctx["user_id"], keywords)
    return {"ok": True, "keywords": saved}


@app.delete("/api/miniapp/keyword-alerts")
async def miniapp_keyword_alerts_delete(request: Request, keyword: str):
    """Delete one keyword alert."""
    ctx = _miniapp_auth(request)
    saved = _miniapp_api().delete_keyword_alert(_miniapp_db_path(), ctx["user_id"], keyword)
    return {"ok": True, "keywords": saved}


def _admin_dashboard_payload() -> dict:
    """Admin dashboard counts from the SaaS DB + self-account config.

    Replaces the removed old-panel /api/dashboard handler (calling it
    raised NameError and 500'd the admin overview/stats endpoints).
    Every count is best-effort: a missing table reads as 0, never 500.
    """
    def _count(sql, args=()):
        try:
            with sqlite3.connect(_miniapp_db_path()) as conn:
                row = conn.execute(sql, args).fetchone()
                return int(row[0] or 0) if row else 0
        except Exception:
            return 0

    accounts_total = 0
    try:
        cfg = _main().load_config()
        accounts_total = sum(1 for acc in cfg.values()
                             if isinstance(acc, dict))
    except Exception:
        accounts_total = _count(
            "SELECT COUNT(DISTINCT user_id) FROM subscriptions "
            "WHERE status='active'")
    return {
        "users": {
            "total": _count("SELECT COUNT(*) FROM users"),
            "blocked": _count(
                "SELECT COUNT(*) FROM users WHERE is_blocked=1"),
        },
        "accounts": {"total": accounts_total},
        "finance": {
            "mrr_toman": _count(
                "SELECT COALESCE(SUM(amount),0) FROM payments "
                "WHERE status='approved'"),
            "transactions": _count("SELECT COUNT(*) FROM payments"),
        },
        "tickets": {
            "open": _count(
                "SELECT COUNT(*) FROM tickets "
                "WHERE status NOT IN ('closed','resolved')"),
            "total": _count("SELECT COUNT(*) FROM tickets"),
        },
    }


@app.get("/api/miniapp/admin/overview")
async def miniapp_admin_overview(request: Request):
    """Admin dashboard counts (admin only)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    return {"ok": True, **_admin_dashboard_payload()}


# ─── Mini App: routes the frontend calls that were missing ──────────
# (integration fix after the frontend/backend split: the Mini App calls
# these paths, so they must exist on the server too.)

class MiniappSendBodyRequest(BaseModel):
    chat_id: int
    text: str
    format: Optional[str] = None


@app.post("/api/miniapp/chats/send")
async def miniapp_send_message_body(req: MiniappSendBodyRequest, request: Request):
    """Body-form of the chat send (frontend posts {chat_id, text,
    format} without a path id). Same logic as /chats/{id}/send."""
    return await miniapp_send_message(
        req.chat_id, MiniappSendRequest(text=req.text, format=req.format), request)


class MiniappSelfToggleRequest(BaseModel):
    enabled: bool


@app.post("/api/miniapp/self-toggle")
async def miniapp_self_toggle(req: MiniappSelfToggleRequest, request: Request):
    """Turn the user's selfbot on/off (plan §1). Uses the running
    SelfBot instance when present; otherwise 503 (not faked)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    if req.enabled and _miniapp_api().get_connection_mode(
            _miniapp_db_path(), uid) == "official":
        raise HTTPException(
            409, "حالت API رسمی فعال است و سشن سلف قطع شده — برای روشن "
                 "شدن سلف، دوباره با شماره لاگین کن (فعال‌سازی سلف).")
    m = _main()
    cfg = m.load_config()
    mine = m.accounts_of_user(cfg, uid)
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        if entry is None:
            continue
        bot = getattr(entry, "bot", None)
        if bot is None:
            continue
        try:
            if req.enabled:
                bot.enabled = True
                bot._persist(enabled=True)
            else:
                await bot._power_off_full()
                bot._persist(enabled=False)
        except Exception as e:
            print(f"❌ [miniapp self-toggle] error: {type(e).__name__}: {e}")
            raise HTTPException(500, "تغییر وضعیت سلف انجام نشد")
        return {"ok": True, "enabled": bool(req.enabled), "tag": tag}
    # Account exists in config but no live runtime in this process
    # (panel and selfbot are separate services): only shared state
    # is written here. The selfbot service owns the runtime — its
    # presence loop applies the enabled flag within seconds, and
    # its config watcher starts a stopped runtime. Starting a
    # second runtime in the panel process collided on the session
    # file when the selfbot service restarted.
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        try:
            if not m.account_belongs_to(acc, tag, uid):
                continue
        except Exception:
            continue
        try:
            setter = getattr(m, "set_state", None)
            if callable(setter):
                setter(tag, "enabled", bool(req.enabled))
        except Exception:
            pass
        if req.enabled:
            # A stopped runtime is (re)started by the selfbot
            # service watcher when the entry changes; touch
            # activated_at so that change is visible cross-process.
            try:
                cfg2 = m.load_config()
                if isinstance(cfg2.get(tag), dict):
                    cfg2[tag]["disabled"] = False
                    cfg2[tag].pop("disabled_reason", None)
                    cfg2[tag]["activated_at"] = int(time.time())
                    m.save_config(cfg2)
            except Exception:
                pass
            return {"ok": True, "enabled": True, "tag": tag,
                    "self_started": "starting"}
        return {"ok": True, "enabled": False, "tag": tag}
    raise HTTPException(503, "سلفی برای شما فعال نشده است — اول شماره را بفرست و فعالش کن")


class MiniappProfileRequest(BaseModel):
    first_name: Optional[str] = None
    bio: Optional[str] = None


@app.post("/api/miniapp/profile")
async def miniapp_profile_update(req: MiniappProfileRequest, request: Request):
    """Save the user's display name / bio (plan §13): stored in
    tg_user_profiles and, when a live selfbot exists, applied to the
    Telegram profile too."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    db_path = _miniapp_db_path()
    # Only fields actually sent are written; bio="" clears the bio
    # (on the real Telegram account too), a missing field is untouched.
    _profile = {"id": uid}
    _edit = {}
    if req.first_name is not None:
        _profile["first_name"] = req.first_name.strip() or None
        if req.first_name.strip():
            _edit["first_name"] = req.first_name.strip()
    if req.bio is not None:
        _profile["bio"] = req.bio.strip()
        _edit["about"] = req.bio.strip()
    _miniapp_api().upsert_tg_profile(db_path, _profile)
    _applied = False
    if _edit:
        try:
            _tag, _acc, client = _miniapp_live_client(uid)
            await client.edit_profile(**_edit)
            _applied = True
        except Exception:
            pass  # stored; live edit is best-effort (self may be off)
    return {"ok": True, "applied_to_telegram": _applied}


class MiniappConnectionModeRequest(BaseModel):
    mode: str  # "official" | "unofficial"


@app.get("/api/miniapp/connection-mode")
async def miniapp_connection_mode_get(request: Request):
    """Current shared connection mode (Mini App / panel / dot command
    all read the same row)."""
    ctx = _miniapp_auth(request)
    mode = _miniapp_api().get_connection_mode(
        _miniapp_db_path(), int(ctx["user_id"]))
    return {"ok": True, "mode": mode,
            "self_logged_in": _miniapp_self_logged_in(int(ctx["user_id"]))}


@app.post("/api/miniapp/connection-mode")
async def miniapp_connection_mode(req: MiniappConnectionModeRequest, request: Request):
    """Connection mode (plan §14). The choice is stored per user.
    Unofficial = Telethon selfbot stays connected (Telegram shows its
    own unofficial-client warning). Official = only the official Bot
    API remains: the selfbot session has to be terminated (via the
    accounts page) before Telegram clears its flag — the flag timing
    is Telegram's decision, so this endpoint never claims the warning
    is gone instantly."""
    ctx = _miniapp_auth(request)
    mode = str(req.mode or "").strip().lower()
    if mode not in ("official", "unofficial"):
        raise HTTPException(400, "mode باید official یا unofficial باشد")
    try:
        # Shared row: bot panel, dot command and the selfbot service
        # (separate process) all read this same mode. In official mode
        # the selfbot service logs its own session out within seconds
        # even when this panel process has no live client.
        _miniapp_api().set_connection_mode(
            _miniapp_db_path(), int(ctx["user_id"]), mode)
    except Exception as e:
        print(f"❌ [miniapp connection-mode] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "ذخیره نوع اتصال انجام نشد")
    # UPGRADE_PLAN §14 (فاز ۲) — حالت رسمی یعنی قطع واقعی سشن سلف:
    # وقتی کاربر "official" را انتخاب می‌کند، سشن زنده سلف‌باتش
    # terminate می‌شود و فقط Bot API می‌ماند. زمان پاک شدن هشدار
    # تلگرام دست تلگرام است و فوری تضمین نمی‌شود. اگر سلف‌باتی متصل
    # نباشد، همان پاسخ قبلی برمی‌گردد (قطع دستی از صفحه اکانت‌ها).
    _terminated = False
    _term_note = ""
    if mode == "official":
        try:
            _tag, _acc, _client = _miniapp_live_client(int(ctx["user_id"]))
            from cianet.session_mode import terminate_self_sessions as _term
            _term_note = await _term(_client)
            _terminated = True
            _stop = getattr(_main(), "ensure_stopped", None)
            if callable(_stop):
                try:
                    asyncio.create_task(_stop(_tag, "official_mode.miniapp"))
                except Exception:
                    pass
        except HTTPException:
            _term_note = ("سشن سلف توسط سرویس سلف‌بات ظرف چند ثانیه "
                          "قطع می‌شود؛ زمان پاک شدن هشدار دست تلگرام است.")
        except Exception as _e:
            print(f"⚠️ [miniapp connection-mode] terminate failed: {type(_e).__name__}: {_e}")
            _term_note = "قطع سشن انجام نشد؛ از صفحه اکانت‌ها قطعش کن."
    return {
        "ok": True,
        "mode": mode,
        "session_terminated": _terminated,
        "session_termination_required": False,
        "session_termination_queued": mode == "official" and not _terminated,
        "note": (_term_note or
                 ("حالت رسمی ثبت شد؛ سشن سلف قطع می‌شود و فقط ربات "
                   "رسمی با Bot API می‌ماند. زمان پاک شدن هشدار "
                   "کلاینت غیررسمی دست تلگرام است و فوری تضمین نمی‌شود.")
                 if mode == "official" else
                 ("حالت غیررسمی ثبت شد؛ سلف با Telethon وصل می‌ماند و "
                  "تلگرام خودش هشدار کلاینت غیررسمی را نشان می‌دهد."
                  if _miniapp_self_logged_in(int(ctx["user_id"])) else
                  "حالت غیررسمی ثبت شد؛ برای وصل شدن سلف، آن را دوباره "
                  "با شماره فعال کن تا هشدار غیررسمی تلگرام برگردد.")),
    }


@app.get("/api/miniapp/sessions")
async def miniapp_sessions(request: Request):
    """Live selfbot sessions of the current user (plan §9/§14).

    Uses cianet.session_mode.list_self_sessions on the live client;
    when no selfbot is connected, returns an empty list with a note.
    """
    ctx = _miniapp_auth(request)
    try:
        _tag, _acc, _client = _miniapp_live_client(int(ctx["user_id"]))
    except HTTPException:
        return {"ok": True, "items": [], "note": "سلف‌بات متصل نیست"}
    try:
        from cianet.session_mode import list_self_sessions as _lss
        items = await _lss(_client)
    except Exception:
        items = []
    return {"ok": True, "items": items or []}


# ─── Mini App Phase 2 routes (UPGRADE_PLAN §9/§12/§16/§19) ───
def _register_miniapp_phase2_routes():
    """Wire cianet/miniapp_phase2.py PHASE2_ROUTES into FastAPI.

    Handlers are sync functions (db_path, user_id, body) -> dict and
    raise ValueError with a Persian message on bad input. Auth comes
    from _miniapp_auth (401); admin routes additionally require
    _miniapp_require_admin (403).
    """
    try:
        from cianet import miniapp_phase2 as _p2api
        from cianet import phase2 as _p2svc
        try:
            _p2svc.ensure_phase2_tables(_miniapp_db_path())
        except Exception as _e:
            print(f"⚠️ [miniapp p2] ensure tables failed: {type(_e).__name__}: {_e}")
    except Exception as _e:
        # Loud, not silent: without this module all /api/miniapp/p2/*
        # routes 404. Full traceback so the server log shows the cause.
        import traceback as _tb
        print(f"❌ [miniapp p2] module not available: "
              f"{type(_e).__name__}: {_e}")
        _tb.print_exc()
        return
    for _rt in _p2api.PHASE2_ROUTES:
        def _make_handler(_route=_rt):
            async def _h(request: Request):
                ctx = _miniapp_auth(request)
                if _route.get("admin"):
                    _miniapp_require_admin(ctx)
                _body = {}
                try:
                    _body = await request.json()
                except Exception:
                    _body = {}
                if not isinstance(_body, dict):
                    _body = {}
                # GET handlers (e.g. group-settings?chat_id=-100…)
                # receive their parameters as query string; without
                # this the Mini App could never load the saved
                # anti-spam/anti-link state a dot command wrote.
                try:
                    for _qk, _qv in request.query_params.items():
                        _body.setdefault(_qk, _qv)
                except Exception:
                    pass
                try:
                    return _route["handler"](_miniapp_db_path(), int(ctx["user_id"]), _body)
                except ValueError as _ve:
                    raise HTTPException(400, str(_ve))
                except Exception as _e:
                    print(f"❌ [miniapp p2 {_route['path']}] {type(_e).__name__}: {_e}")
                    raise HTTPException(500, "خطای سرور")
            return _h
        app.add_api_route(_rt["path"], _make_handler(), methods=[_rt["method"]])


_register_miniapp_phase2_routes()


@app.get("/api/miniapp/admin/stats")
async def miniapp_admin_stats(request: Request):
    """Admin stats in the flat shape the Mini App expects."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    payload = _admin_dashboard_payload()
    return {
        "users": payload.get("users", {}).get("total", 0),
        "accounts": payload.get("accounts", {}).get("total", 0),
        "revenue": payload.get("finance", {}).get("mrr_toman", 0),
        "open_tickets": payload.get("tickets", {}).get("open", 0),
    }



class MiniappAdminActionRequest(BaseModel):
    action: str = ""
    days: int = 30
    user_id: int = 0
    scope_type: str = ""
    scope_id: str = ""
    name: str = ""
    file_base64: str = ""
    password: str = ""
    confirm: bool = False


def _miniapp_bot_public(b: dict) -> dict:
    """Dedicated-bot row for Mini App — token/bot_dir never leave server."""
    m = _main()
    pid = b.get("pid") or 0
    try:
        alive = bool(m._dedicated_bot_process_alive(pid)) if pid else False
    except Exception:
        alive = False
    return {"id": b.get("id"), "owner_id": b.get("owner_id"),
            "reseller_id": b.get("reseller_id"), "status": b.get("status"),
            "alive": alive, "expire_date": b.get("expire_date"),
            "created_at": b.get("created_at")}


@app.get("/api/miniapp/admin/bots")
async def miniapp_admin_bots(request: Request):
    """Dedicated bots list — same list as bot admin tools (no tokens)."""
    ctx = _miniapp_auth(request); _miniapp_require_admin(ctx)
    m = _main()
    try:
        m.reap_dedicated_children()
    except Exception:
        pass
    bots = [_miniapp_bot_public(b) for b in m.list_dedicated_bots(limit=100)]
    return {"ok": True, "bots": bots, "count": len(bots)}


@app.post("/api/miniapp/admin/bots/{bot_id}/action")
async def miniapp_admin_bot_action(bot_id: int, req: MiniappAdminActionRequest,
                                   request: Request):
    """Toggle/extend/revoke/delete/health — bot-admin parity, admin+owner."""
    ctx = _miniapp_auth(request); _miniapp_require_admin(ctx)
    m = _main(); b = m.get_dedicated_bot(bot_id)
    if not b:
        raise HTTPException(404, "ربات اختصاصی پیدا نشد")
    action = (req.action or "").strip().lower()
    actor = int(ctx["user_id"])
    if action == "health":
        return {"ok": True, "bot": _miniapp_bot_public(b)}
    if action == "extend":
        days = max(1, min(3650, int(req.days or 30)))
        from datetime import datetime, timedelta, timezone
        base = datetime.now(timezone.utc)
        try:
            cur = m._parse_date(b["expire_date"]) if b.get("expire_date") else None
            if cur and cur > base:
                base = cur
        except Exception:
            pass
        exp = m._format_date(base + timedelta(days=days))
        m.update_dedicated_bot_status(bot_id, b["status"], expire_date=exp)
        m.log_action(actor, "dedicated_bot_extended", f"bot#{bot_id} +{days}d miniapp")
        return {"ok": True, "bot": _miniapp_bot_public(m.get_dedicated_bot(bot_id))}
    if action in ("toggle", "revoke", "delete"):
        pid = b.get("pid") or 0
        try:
            alive = bool(m._dedicated_bot_process_alive(pid)) if pid else False
        except Exception:
            alive = False
        if action == "toggle" and b["status"] == "active" and alive:
            await m._stop_process_by_pid(pid)
            m.update_dedicated_bot_status(bot_id, "stopped")
        elif action == "toggle":
            if b["status"] not in ("stopped", "active"):
                raise HTTPException(400, "این وضعیت اجازه اجرا نمی‌دهد")
            bot_dir = await asyncio.to_thread(
                m._spawn_dedicated_bot, bot_id, b["owner_id"], b["token"])
            new_pid = m._read_pidfile(bot_dir)
            m.update_dedicated_bot_status(bot_id, "active", bot_dir=bot_dir, pid=new_pid)
        elif action == "revoke":
            if alive:
                await m._stop_process_by_pid(pid)
            m.update_dedicated_bot_status(bot_id, "revoked")
            try:
                m.revoke_capability(b["owner_id"], m.CAP_ACCOUNT_SECURITY,
                    scope_type=m.SCOPE_DEDICATED_BOT, scope_id=str(bot_id),
                    revoked_by=actor)
            except Exception:
                pass
        else:  # delete: only exact dedicated_bots/<id> dir
            if alive:
                await m._stop_process_by_pid(pid)
            expected = os.path.join(m._project_dir(), "dedicated_bots", str(bot_id))
            bot_dir = b.get("bot_dir")
            if bot_dir and os.path.abspath(bot_dir) == expected and os.path.isdir(bot_dir):
                shutil.rmtree(bot_dir, ignore_errors=True)
            m.update_dedicated_bot_status(bot_id, "deleted")
            try:
                m.revoke_capability(b["owner_id"], m.CAP_ACCOUNT_SECURITY,
                    scope_type=m.SCOPE_DEDICATED_BOT, scope_id=str(bot_id),
                    revoked_by=actor)
            except Exception:
                pass
        m.log_action(actor, f"dedicated_bot_{action}", f"bot#{bot_id} miniapp")
        return {"ok": True, "bot": _miniapp_bot_public(m.get_dedicated_bot(bot_id))}
    raise HTTPException(400, "اقدام نامعتبر است")


@app.get("/api/miniapp/admin/update")
async def miniapp_admin_update(request: Request):
    """Update/version — OWNER only, same info as bot owner_update."""
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    info = {}
    try:
        import cianet_updater as _upd
        info = await asyncio.to_thread(_upd.get_version_info)
    except Exception as e:
        info = {"error": f"{type(e).__name__}: {e}"}
    try:
        _install, _vdir, versions = _miniapp_rollback_candidates()
    except Exception:
        versions = []
    return {"ok": True, "version": "CiaNet Self ᵛ¹ˑ⁶", "info": info,
            "repo": info.get("repo"), "branch": info.get("branch"),
            "update_available": info.get("update_available"),
            "error": info.get("error"),
            "auto_update": os.environ.get("CIANET_AUTO_UPDATE", "0") == "1",
            "rollback_versions": versions}


@app.post("/api/miniapp/admin/update")
async def miniapp_admin_update_action(req: MiniappAdminActionRequest,
                                      request: Request):
    """Check / auto-update toggle / apply — OWNER only (bot parity)."""
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    action = (req.action or "").strip().lower()
    if action == "check":
        return await miniapp_admin_update(request)
    if action == "auto_toggle":
        new = "0" if os.environ.get("CIANET_AUTO_UPDATE", "0") == "1" else "1"
        os.environ["CIANET_AUTO_UPDATE"] = new
        # Persist like bot toggle: env file next to project / /etc.
        for cand in ("/etc/cianet.env", "/etc/selfbot.env",
                     str(_PROJECT_DIR / ".env")):
            if os.path.exists(cand):
                try:
                    txt = Path(cand).read_text(encoding="utf-8")
                    if re.search(r"^CIANET_AUTO_UPDATE=", txt, re.M):
                        txt = re.sub(r"^CIANET_AUTO_UPDATE=.*$",
                                     f"CIANET_AUTO_UPDATE={new}", txt, flags=re.M)
                    else:
                        txt = txt.rstrip() + f"\nCIANET_AUTO_UPDATE={new}\n"
                    Path(cand).write_text(txt, encoding="utf-8")
                except Exception:
                    pass
                break
        return {"ok": True, "auto_update": new == "1"}
    if action == "rollback":
        if not req.confirm:
            raise HTTPException(400, "برای rollback تایید لازم است")
        return await _miniapp_rollback_apply(
            (req.name or "").strip(), int(ctx["user_id"]))
    if action == "apply":
        if not req.confirm:
            raise HTTPException(400, "برای اعمال آپدیت تایید لازم است")
        try:
            import cianet_updater as _upd
            ok, msg = await asyncio.to_thread(_upd.apply_update)
        except Exception as e:
            ok, msg = False, f"{type(e).__name__}: {e}"
        return {"ok": bool(ok), "message": str(msg)}
    raise HTTPException(400, "اقدام نامعتبر است")


@app.get("/api/miniapp/admin/capabilities")
async def miniapp_admin_capabilities(request: Request):
    """Sensitive permissions list — OWNER only (bot cap_list parity)."""
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    m = _main()
    grants = m.list_capability_grants(m.CAP_ACCOUNT_SECURITY, active_only=True)
    return {"ok": True, "grants": grants,
            "scopes": [{"value": m.SCOPE_RESELLER, "label": "مشتریانِ خودم"},
                       {"value": m.SCOPE_DEDICATED_BOT,
                        "label": "فقط این ربات اختصاصی"},
                       {"value": m.SCOPE_ACCOUNT, "label": "فقط این اکانت"}]}


@app.post("/api/miniapp/admin/capabilities")
async def miniapp_admin_capability_action(req: MiniappAdminActionRequest,
                                          request: Request):
    """Grant/revoke sensitive permission — OWNER only, immediate effect."""
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    m = _main(); actor = int(ctx["user_id"])
    action = (req.action or "").strip().lower()
    uid = int(req.user_id or 0)
    if uid <= 0:
        raise HTTPException(400, "آیدی عددی کاربر را وارد کن")
    scope = (req.scope_type or m.SCOPE_RESELLER).strip()
    if scope not in (m.SCOPE_RESELLER, m.SCOPE_DEDICATED_BOT, m.SCOPE_ACCOUNT):
        raise HTTPException(400, "دامنه نامعتبر است")
    scope_id = (req.scope_id or "").strip() or (str(uid) if scope == m.SCOPE_RESELLER else None)
    if scope != m.SCOPE_RESELLER and not scope_id:
        raise HTTPException(400, "شناسه دامنه را وارد کن")
    if action == "grant":
        if not req.confirm:
            raise HTTPException(400, "برای اعطای مجوز حساس تایید لازم است")
        gid = m.grant_capability(uid, m.CAP_ACCOUNT_SECURITY, scope, scope_id,
                                 granted_by=actor)
        m.log_action(actor, "capability_granted",
                     f"to={uid} scope={scope} miniapp")
        return {"ok": True, "id": gid}
    if action == "revoke":
        n = m.revoke_capability(uid, m.CAP_ACCOUNT_SECURITY, scope_type=scope,
                                scope_id=scope_id, revoked_by=actor)
        m.log_action(actor, "capability_revoked",
                     f"from={uid} scope={scope} rows={n} miniapp")
        return {"ok": True, "revoked": n}
    raise HTTPException(400, "اقدام نامعتبر است")


@app.post("/api/miniapp/admin/backup/restore")
async def miniapp_admin_backup_restore(req: MiniappAdminActionRequest,
                                       request: Request):
    """Backup restore from uploaded ZIP/CNB1 — OWNER only (bot parity).

    Requires explicit confirm; encrypted CNB1 needs its password; the
    runtime-safe async restore validates and emergency-backs-up first.
    """
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    if not req.confirm:
        raise HTTPException(400, "برای بازیابی بکاپ تایید لازم است")
    import base64 as _b64, tempfile as _tf
    try:
        raw = _b64.b64decode(req.file_base64 or "", validate=True)
    except Exception:
        raise HTTPException(400, "فایل بکاپ نامعتبر است")
    if not raw or len(raw) > 200 * 1024 * 1024:
        raise HTTPException(400, "فایل بکاپ خالی یا خیلی بزرگ است")
    m = _main(); tmp = dec = None
    try:
        fd, tmp = _tf.mkstemp(prefix="miniapp_restore_", suffix=".zip")
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        path = tmp
        if raw[:4] == b"CNB1":
            if not req.password:
                raise HTTPException(400, "رمز فایل بکاپ رمزگذاری‌شده را وارد کن")
            dec = m._decrypt_cnb1_to_temp(tmp, req.password)
            if not dec:
                raise HTTPException(400, "رمز بکاپ درست نیست یا فایل خراب است")
            path = dec
        ok, msg = m.validate_backup_zip(path)
        if not ok:
            raise HTTPException(400, "بکاپ معتبر نیست: " + str(msg))
        ok, msg = await m.restore_backup_from_zip_async(path)
        if not ok:
            raise HTTPException(400, "بازیابی انجام نشد: " + str(msg))
        m.log_action(int(ctx["user_id"]), "backup_restored", "miniapp")
        return {"ok": True, "message": "بازیابی انجام شد؛ برای اعمال کامل سرویس‌ها را ری‌استارت کن"}
    finally:
        for pth in (tmp, dec):
            if pth:
                try:
                    os.remove(pth)
                except Exception:
                    pass


_admin_phone_backfill_at = {}


async def _admin_backfill_profile(uid: int) -> None:
    """پروفایل + شماره لاگین کاربر را از سلف زنده خودش پر کن.

    username/bio/photo از get_me + GetFullUserRequest می‌آید (bio روی
    entity معمولی نیست) و در tg_user_profiles ذخیره می‌شود؛ شماره فقط
    از حساب خود کاربر. Rate-limited؛ best-effort؛ فقط مسیرهای ادمین.
    کد ورود/سشن هرگز خوانده یا برگردانده نمی‌شود."""
    import time as _t
    now = _t.time()
    if now - _admin_phone_backfill_at.get(uid, 0) < 600:
        return
    _admin_phone_backfill_at[uid] = now
    try:
        tag, acc, client = _miniapp_live_client(uid)
        me = await client.get_me()
        bio = None
        try:
            from telethon.tl.functions.users import GetFullUserRequest
            full = await client(GetFullUserRequest(uid))
            bio = getattr(getattr(full, "full_user", None), "about", None)
            users = getattr(full, "users", None) or []
            if users and getattr(users[0], "username", None):
                me = users[0]
        except Exception:
            pass
        try:
            _miniapp_api().upsert_tg_profile(_miniapp_db_path(), {
                "id": uid,
                "username": getattr(me, "username", None),
                "first_name": getattr(me, "first_name", None),
                "last_name": getattr(me, "last_name", None),
                "bio": bio,
                "phone": getattr(me, "phone", None),
                "is_premium": bool(getattr(me, "premium", False)),
            })
        except Exception:
            pass
        phone = getattr(me, "phone", None)
        if not phone:
            return
        from cianet.self_login import normalize_phone, record_activation
        phone = normalize_phone(phone) or phone
        record_activation(_miniapp_db_path(),
                          [uid, getattr(me, "id", None)], tag, phone=phone)
        m = _main()
        cfg = m.load_config()
        if isinstance(cfg.get(tag), dict) and cfg[tag].get("phone") != phone:
            cfg[tag]["phone"] = phone
            m.save_config(cfg)
    except Exception:
        pass


async def _admin_backfill_login_phone(uid: int) -> None:
    await _admin_backfill_profile(uid)


_ROLE_FA = {"owner": "مالک", "admin": "ادمین", "reseller": "نماینده",
            "user": "کاربر"}


def _admin_self_fields(uid, info):
    """وضعیت سلف + دلیل نبود شماره (به‌جای «مخفی» گنگ)."""
    e = (info or {}).get(int(uid)) or {}
    active = bool(e.get("self_active"))
    disabled = bool(e.get("disabled"))
    phone = e.get("login_phone")
    if not active:
        status, reason = "فعال نشده", "سلف فعال نشده است"
    elif disabled:
        status = "سشن قطع است"
        reason = None if phone else "سشن قطع است — ورود دوباره لازم است"
    else:
        status = "فعال"
        reason = None if phone else "شماره ثبت نشده — با اتصال سلف ثبت می‌شود"
    return {"login_phone": phone, "login_at": e.get("login_at"),
            "self_active": active, "self_disabled": disabled,
            "session_status": status, "phone_missing_reason": reason}


@app.get("/api/miniapp/admin/users")
async def miniapp_admin_users(request: Request):
    """Admin registered-users list (plan §24): every registered user with
    profile, subscription and wallet balance. login_phone is the
    number the user activated their self with (config + durable
    activation record, backfilled from their own session account);
    admin-only. Missing numbers carry a clear reason, never «مخفی»."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    try:
        _miniapp_api().ensure_tg_user_profiles_table(_miniapp_db_path())
    except Exception:
        pass
    items = []
    try:
        _self_info = _miniapp_api().admin_self_info(
            m.load_config(), _miniapp_db_path())
    except Exception:
        _self_info = {}
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT u.user_id, u.username, u.first_name, u.created_at, "
                "p.username AS profile_username, p.first_name AS profile_first_name, "
                "p.last_name, p.bio, p.phone, p.is_premium, p.photo_file_id, p.photo_url "
                "FROM users u LEFT JOIN tg_user_profiles p "
                "ON p.user_id = u.user_id "
                "ORDER BY u.created_at DESC LIMIT 1000").fetchall()
    except Exception:
        rows = []
    # بک‌فیل زنده برای فعال‌هایی که شماره‌شان ثبت نشده (سقف 20 نفر).
    _missing = [int(r["user_id"]) for r in rows
                if (_self_info.get(int(r["user_id"])) or {}).get(
                    "self_active")
                and not (_self_info.get(int(r["user_id"])) or {}).get(
                    "login_phone")][:20]
    for _uid in _missing:
        await _admin_backfill_login_phone(_uid)
    if _missing:
        try:
            _self_info = _miniapp_api().admin_self_info(
                m.load_config(), _miniapp_db_path())
        except Exception:
            pass
    for r in rows:
        uid = int(r["user_id"])
        try:
            sub = m.get_active_subscription(uid)
            sub_txt = "فعال" if sub and sub.get("status") == "active" else "غیرفعال"
        except Exception:
            sub_txt = ""
        try:
            wallet = m.get_wallet_balance(uid)
        except Exception:
            wallet = 0
        items.append({
            "user_id": uid,
            "username": r["username"] or r["profile_username"],
            "first_name": r["first_name"] or r["profile_first_name"],
            "last_name": r["last_name"],
            "bio": r["bio"],
            "phone": r["phone"],
            # شماره‌ی لاگین سلف + تاریخ لاگین (فقط ادمین می‌بیند)
            **_admin_self_fields(uid, _self_info),
            "login_at_text": _miniapp_api().format_login_at(
                (_self_info.get(uid) or {}).get("login_at")),
            "is_premium": bool(r["is_premium"]),
            "photo_file_id": r["photo_file_id"],
            "photo_url": r["photo_url"],
            "subscription": sub_txt,
            "wallet_balance": wallet,
            "created_at": r["created_at"],
        })
    return {"users": items, "count": len(items)}


@app.get("/api/miniapp/admin/accounts")
async def miniapp_admin_accounts(request: Request):
    """Admin selfbot-account list (flat shape for the Mini App)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    cfg = m.load_config()
    items = [_miniapp_admin_account_item(m, tag, acc)
             for tag, acc in cfg.items() if isinstance(acc, dict)]
    return {"accounts": items, "count": len(items)}


class MiniappAdminAccountActionRequest(BaseModel):
    action: str = ""          # toggle_feature | enable | disable
    feature: str = ""
    value: Optional[bool] = None


@app.post("/api/miniapp/admin/accounts/{tag}/action")
async def miniapp_admin_account_action(
        tag: str, req: MiniappAdminAccountActionRequest,
        request: Request):
    """Bot account-panel parity: per-account feature toggles and
    enable/disable. Writes the SAME bot_states keys the dot commands,
    helper panel and selfbot sync use; presence/tracker also mirror
    into their shared per-user tables so Mini App/panel/dot agree."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    cfg = m.load_config()
    acc = cfg.get(tag)
    if not isinstance(acc, dict):
        raise HTTPException(404, "اکانت پیدا نشد")
    action = (req.action or "").strip().lower()
    actor = int(ctx["user_id"])
    if action in ("enable", "disable"):
        acc["disabled"] = action == "disable"
        m.save_config(cfg)
        if action == "disable":
            m.set_state(tag, "enabled", False)
        m.log_action(actor, f"admin_account_{action}",
                     f"tag={tag} miniapp")
        return {"ok": True, "tag": tag, "disabled": bool(acc["disabled"])}
    if action != "toggle_feature":
        raise HTTPException(400, "اقدام نامعتبر است")
    feature = (req.feature or "").strip()
    if feature not in {k for k, _l in m.FEATURE_LABELS}:
        raise HTTPException(400, "قابلیت نامعتبر است")
    try:
        st = m.get_all_state(tag) or {}
    except Exception:
        st = {}
    value = (not bool(st.get(feature, False))) if req.value is None \
        else bool(req.value)
    m.set_state(tag, feature, value)
    ids = {int(x) for x in (acc.get("owner_user_id"),
                            acc.get("tg_user_id")) if x}
    api = _miniapp_api()
    if feature == "online_enabled":
        mode = "online" if value else "normal"
        m.set_state(tag, "presence_mode", mode)
        for _id in ids:
            try:
                api.set_presence_mode(_miniapp_db_path(), _id, mode)
            except Exception:
                pass
    if feature == "tracker_enabled":
        for _id in ids:
            try:
                api.set_tracker_enabled(_miniapp_db_path(), _id, value)
            except Exception:
                pass
    entry = getattr(m, "ACCOUNTS", {}).get(tag)
    bot = getattr(entry, "bot", None) if entry is not None else None
    if bot is not None and hasattr(bot, feature):
        try:
            setattr(bot, feature, value)
        except Exception:
            pass
    m.log_action(actor, "admin_account_toggle",
                 f"tag={tag} {feature}={value} miniapp")
    return {"ok": True, "tag": tag, "feature": feature, "value": value}


@app.get("/api/miniapp/admin/roles")
async def miniapp_admin_roles(request: Request):
    """Roles + reseller applications — OWNER only (bot parity:
    owner_manage_roles / license_access_admins|resellers /
    reseller_applications are OWNER-gated in the bot)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_owner(ctx)
    m = _main()
    entries = m.list_admins_and_resellers()
    return {"ok": True,
            "admins": [e for e in entries if e.get("role") == m.ROLE_ADMIN],
            "resellers": [e for e in entries
                          if e.get("role") == m.ROLE_RESELLER],
            "applications": m.list_pending_reseller_applications()}


class MiniappAdminRoleActionRequest(BaseModel):
    action: str = ""  # remove_role | approve_reseller | reject_reseller
    user_id: int = 0


@app.post("/api/miniapp/admin/roles")
async def miniapp_admin_role_action(req: MiniappAdminRoleActionRequest,
                                    request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_owner(ctx)
    m = _main()
    actor = int(ctx["user_id"])
    uid = int(req.user_id or 0)
    if uid <= 0:
        raise HTTPException(400, "آیدی عددی کاربر را وارد کن")
    action = (req.action or "").strip().lower()
    if action == "remove_role":
        if uid == actor:
            raise HTTPException(400, "نقش خودت را نمی‌توانی حذف کنی")
        m.remove_admin_or_reseller(uid, removed_by=actor)
    elif action == "approve_reseller":
        m.add_admin_or_reseller(uid, m.ROLE_RESELLER, added_by=actor)
        m._update_reseller_application(uid, "approved", decided_by=actor)
        m.log_action(actor, "reseller_approve",
                     f"applicant={uid} miniapp")
    elif action == "reject_reseller":
        m._update_reseller_application(uid, "rejected", decided_by=actor)
        m.log_action(actor, "reseller_reject",
                     f"applicant={uid} miniapp")
    else:
        raise HTTPException(400, "اقدام نامعتبر است")
    return await miniapp_admin_roles(request)


@app.get("/api/miniapp/admin/reporter")
async def miniapp_admin_reporter(request: Request):
    """Reporter owner settings/stats — OWNER only, same settings rows
    the bot owner page flips (kill-switch, multi-account, caps)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_owner(ctx)
    m = _main()
    return {"ok": True, "enabled": bool(m.reporter_enabled()),
            "multi_account": bool(m.reporter_multi_account()),
            "daily_cap": int(m.reporter_daily_cap()),
            "dup_hours": int(m.reporter_dup_hours()),
            "stats": m.reporter_stats()}


class MiniappAdminReporterRequest(BaseModel):
    enabled: Optional[bool] = None
    multi_account: Optional[bool] = None
    daily_cap: Optional[int] = None
    dup_hours: Optional[int] = None


@app.post("/api/miniapp/admin/reporter")
async def miniapp_admin_reporter_set(req: MiniappAdminReporterRequest,
                                     request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_owner(ctx)
    m = _main()
    actor = int(ctx["user_id"])
    if req.enabled is not None:
        m.set_setting(m.REPORTER_ENABLED_SETTING,
                      "1" if req.enabled else "0", actor_id=actor)
    if req.multi_account is not None:
        m.set_setting(m.REPORTER_MULTI_SETTING,
                      "1" if req.multi_account else "0", actor_id=actor)
    if req.daily_cap is not None:
        if not (m.REPORTER_CAP_MIN <= int(req.daily_cap)
                <= m.REPORTER_CAP_MAX):
            raise HTTPException(400, "سقف روزانه خارج از بازه مجاز است")
        m.set_setting(m.REPORTER_CAP_SETTING, str(int(req.daily_cap)),
                      actor_id=actor)
    if req.dup_hours is not None:
        if not (m.REPORTER_DUP_MIN <= int(req.dup_hours)
                <= m.REPORTER_DUP_MAX):
            raise HTTPException(400, "فاصله گزارش مجدد خارج از بازه مجاز است")
        m.set_setting(m.REPORTER_DUP_SETTING, str(int(req.dup_hours)),
                      actor_id=actor)
    return await miniapp_admin_reporter(request)


class MiniappAdminLicenseActionRequest(BaseModel):
    action: str = ""  # deactivate | delete
    code: str = ""


@app.post("/api/miniapp/admin/licenses/action")
async def miniapp_admin_license_action(
        req: MiniappAdminLicenseActionRequest, request: Request):
    """License deactivate/delete — bot lic_deactivate:/lic_delete_go:
    parity (admin+owner, same core functions)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    code = (req.code or "").strip()
    if not code or not m.get_license(code):
        raise HTTPException(404, "لایسنس پیدا نشد")
    action = (req.action or "").strip().lower()
    if action == "deactivate":
        changed = m.deactivate_license(code, actor_id=int(ctx["user_id"]))
    elif action == "delete":
        changed = m.delete_license(code, actor_id=int(ctx["user_id"]))
    else:
        raise HTTPException(400, "اقدام نامعتبر است")
    return {"ok": True, "changed": bool(changed),
            "licenses": m.list_licenses(50)}


@app.get("/api/miniapp/admin/finance")
async def miniapp_admin_finance(request: Request):
    """Admin finance summary (flat shape for the Mini App)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    try:
        with m._conn() as c:
            rev = c.execute(
                "SELECT COALESCE(SUM(amount),0) FROM payments "
                "WHERE status='approved'").fetchone()[0]
            cnt = c.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    except Exception:
        rev, cnt = 0, 0
    return {"revenue": rev, "transactions": cnt}


def _ticket_identity(uid) -> dict:
    """نام/یوزرنیم/عکس صاحب تیکت از users + tg_user_profiles.

    آیدی عددی همیشه هست؛ نام از پروفایل تلگرام یا رکورد کاربر، و اگر
    هیچ‌کدام نبود «کاربر» — هرگز نام نمونه ساخته نمی‌شود."""
    uid = int(uid or 0)
    info = {"user_id": uid, "name": "کاربر", "username": "",
            "photo_url": ""}
    try:
        _miniapp_api().ensure_tg_user_profiles_table(_miniapp_db_path())
    except Exception:
        pass
    try:
        with _main()._conn() as c:
            u = c.execute(
                "SELECT username, first_name FROM users WHERE user_id = ?",
                (uid,)).fetchone()
            prof = None
            try:
                prof = c.execute(
                    "SELECT first_name, last_name, username, photo_url "
                    "FROM tg_user_profiles WHERE user_id = ?",
                    (uid,)).fetchone()
            except Exception:
                prof = None
    except Exception:
        return info
    def _g(row, key):
        try:
            return (row[key] or "") if row else ""
        except Exception:
            return ""
    name = " ".join(x for x in (_g(prof, "first_name"),
                                _g(prof, "last_name")) if x).strip()
    info["name"] = name or _g(u, "first_name") or "کاربر"
    info["username"] = _g(prof, "username") or _g(u, "username")
    info["photo_url"] = _g(prof, "photo_url")
    return info


def _queue_bot_dm(recipient_id, text, role="user", photo_path=None,
                  photo_mime=None) -> bool:
    """پیام ربات به یک کاربر مشخص از صف مشترک؛ پروسه ربات تحویل می‌دهد.

    برای پاسخ تیکت ادمین از مینی‌اپ: پاسخ فقط به صاحب همان تیکت
    می‌رسد، نه همگانی و نه کاربر دیگر. photo_path (نسبی زیر DATA_DIR)
    یعنی عکس تیکت هم با ربات تحویل می‌شود و متن کپشن آن است."""
    if not recipient_id or (not (text or "").strip() and not photo_path):
        return False
    try:
        from cianet import crypto_payments as _cp
        _cp.ensure_crypto_tables(_miniapp_db_path())
        from datetime import datetime as _dt, timezone as _tz
        now = _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(_miniapp_db_path()) as conn:
            conn.execute(
                "INSERT INTO crypto_notifications (invoice_id, "
                "recipient_role, recipient_id, text, status, created_at, "
                "photo_path, photo_mime) "
                "VALUES (NULL, ?, ?, ?, 'queued', ?, ?, ?)",
                (role, int(recipient_id),
                 (text or "")[:1024 if photo_path else 4000], now,
                 photo_path, photo_mime))
            conn.commit()
        return True
    except Exception:
        return False


def _admin_notify_ids() -> list:
    ids = []
    try:
        _m = _main()
        for row in _m.list_admins_and_resellers():
            if row.get("role") == getattr(_m, "ROLE_ADMIN", "admin"):
                ids.append(int(row["user_id"]))
    except Exception:
        pass
    for cand in (_miniapp_admin_ids(_main()) or []):
        if int(cand) not in ids:
            ids.append(int(cand))
    return ids


@app.get("/api/miniapp/admin/tickets")
async def miniapp_admin_tickets(request: Request, status: str = "open"):
    """Admin ticket list: each ticket with its user's name + numeric ID,
    username, last message and who spoke last — admin picks any user
    and replies to that exact user. status=open|closed|all."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    status = status if status in ("open", "closed", "all") else "open"
    where = "" if status == "all" else "WHERE t.status = ?"
    args = () if status == "all" else (status,)
    m = _main()
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT t.id, t.user_id, t.status, t.unit, t.created_at, "
                "(SELECT text FROM ticket_messages WHERE ticket_id = t.id "
                " ORDER BY id DESC LIMIT 1) AS last_msg, "
                "(SELECT sender_role FROM ticket_messages "
                " WHERE ticket_id = t.id ORDER BY id DESC LIMIT 1) "
                " AS last_role, "
                "(SELECT COUNT(*) FROM ticket_messages "
                " WHERE ticket_id = t.id) AS msg_count "
                f"FROM tickets t {where} "
                "ORDER BY t.id DESC LIMIT 100", args).fetchall()
    except Exception:
        rows = []
    out = []
    for r in rows:
        ident = _ticket_identity(r["user_id"])
        out.append({
            "id": r["id"], "user": r["user_id"], "user_id": r["user_id"],
            "name": ident["name"], "username": ident["username"],
            "photo_url": ident["photo_url"],
            "title": r["unit"] or f"تیکت #{r['id']}",
            "status": r["status"], "created_at": r["created_at"],
            "last": r["last_msg"] or "", "last_role": r["last_role"] or "",
            "msg_count": r["msg_count"] or 0,
            "needs_reply": (r["status"] == "open"
                            and r["last_role"] == "user"),
        })
    return {"tickets": out}


# ─── Mini App tickets (plan §24) ─────────────────────────────────────
# User tickets: create (subject + message), list own, thread + reply.
# Admin can open any ticket and reply from the admin panel. Phone is
# never involved here; ticket identity is the Telegram user id only.

@app.get("/api/miniapp/tickets")
async def miniapp_tickets_list(request: Request):
    """Own tickets of the Mini App user (newest first)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    m = _main()
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT t.id, t.user_id, t.status, t.unit, t.created_at, "
                "(SELECT text FROM ticket_messages WHERE ticket_id = t.id "
                " ORDER BY id DESC LIMIT 1) AS last_msg "
                "FROM tickets t WHERE t.user_id = ? "
                "ORDER BY t.created_at DESC LIMIT 50", (uid,)).fetchall()
    except Exception:
        rows = []
    return {"tickets": [
        {"id": r["id"], "user": r["user_id"],
         "title": r["unit"] or f"تیکت #{r['id']}", "status": r["status"],
         "last": r["last_msg"], "created_at": r["created_at"]}
        for r in rows]}


@app.post("/api/miniapp/tickets")
async def miniapp_tickets_create(req: MiniappTicketCreateRequest, request: Request):
    """Create a ticket from the Mini App (subject + first message)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    subject = (req.subject or "").strip()[:200]
    message = (req.message or "").strip()
    if not subject or (not message and not (req.photo_base64 or "").strip()):
        raise HTTPException(400, "موضوع و پیام یا عکس تیکت لازم است")
    core = _core()
    tid = core.create_ticket(uid)
    try:
        with _main()._conn() as c:
            c.execute("UPDATE tickets SET unit = ? WHERE id = ?", (subject, tid))
    except Exception:
        pass
    photo = _save_ticket_photo(tid, req.photo_base64, req.photo_name)
    core.add_ticket_message(tid, "user", uid, message, **photo)
    ident = _ticket_identity(uid)
    _uname = f" (@{ident['username']})" if ident["username"] else ""
    for _aid in _admin_notify_ids():
        _queue_bot_dm(
            _aid,
            f"📨 **تیکت جدید #{tid}**\n"
            f"👤 {ident['name']}{_uname}\n"
            f"🆔 آیدی عددی: `{uid}`\n"
            f"📌 موضوع: {subject}\n\n{message or '📷 عکس'}"
            "\n\n↩️ روی همین پیام ریپلای بزن تا جوابت به همین کاربر بره، "
            "یا از پنل ادمین مینی‌اپ تیکتش رو انتخاب کن.",
            role="admin", photo_path=photo.get("photo_path"),
            photo_mime=photo.get("photo_mime"))
    return {"ok": True, "id": tid}


@app.get("/api/miniapp/tickets/{ticket_id}")
async def miniapp_ticket_detail(ticket_id: int, request: Request):
    """One ticket + its message thread (owner or admin)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    core = _core()
    t = core.get_ticket(ticket_id)
    if not t:
        raise HTTPException(404, "تیکت پیدا نشد")
    if not ctx.get("is_admin") and int(t["user_id"]) != uid:
        raise HTTPException(403, "این تیکت مال شما نیست")
    msgs = core.list_ticket_messages(ticket_id)
    ident = _ticket_identity(t["user_id"])
    for _m in msgs:
        # کاربر و ادمین هر دو عکس را می‌بینند؛ مسیر داخلی فایل لو نمی‌رود
        _m["has_photo"] = bool(_m.get("photo_path"))
        _m["photo_url"] = (
            f"/api/miniapp/tickets/{int(ticket_id)}/photo/{int(_m['id'])}"
            if _m["has_photo"] else None)
        _m.pop("photo_path", None)
        _m["sender_name"] = ("پشتیبانی" if _m.get("sender_role") == "admin"
                             else ident["name"])
    return {"ticket": t, "messages": msgs, "user": ident}


@app.post("/api/miniapp/tickets/{ticket_id}/reply")
async def miniapp_ticket_reply(ticket_id: int, req: MiniappTicketReplyRequest, request: Request):
    """Reply in a ticket thread (user as 'user', admin as 'admin').

    Admin reply goes to that exact ticket's user only: stored in the
    thread (optionally replying to one specific user message) and
    delivered by the bot to the same user with the quoted message.
    User reply notifies admins with the user's name + numeric ID."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    text = (req.text or "").strip()
    if not text and not (req.photo_base64 or "").strip():
        raise HTTPException(400, "متن یا عکس پاسخ لازم است")
    core = _core()
    t = core.get_ticket(ticket_id)
    if not t:
        raise HTTPException(404, "تیکت پیدا نشد")
    if not ctx.get("is_admin") and int(t["user_id"]) != uid:
        raise HTTPException(403, "این تیکت مال شما نیست")
    if t.get("status") != "open":
        raise HTTPException(400, "این تیکت بسته شده است")
    role = "admin" if ctx.get("is_admin") else "user"
    quoted = ""
    if req.reply_to_message_id:
        for _m in core.list_ticket_messages(ticket_id):
            if int(_m["id"]) == int(req.reply_to_message_id):
                quoted = (_m.get("text") or "📷 عکس")[:300]
                break
        if not quoted:
            raise HTTPException(400, "پیام موردنظر در این تیکت نیست")
    photo = _save_ticket_photo(ticket_id, req.photo_base64, req.photo_name)
    mid = core.add_ticket_message(
        ticket_id, role, uid, text,
        reply_to_message_id=req.reply_to_message_id, **photo)
    ident = _ticket_identity(t["user_id"])
    notified = None
    if role == "admin":
        body = f"📨 **پاسخ پشتیبانی — تیکت #{ticket_id}**\n"
        if quoted:
            body += f"\n> {quoted}\n"
        body += f"\n{text or '📷 عکس در مینی‌اپ'}"
        if _queue_bot_dm(int(t["user_id"]), body, role="user",
                         photo_path=photo.get("photo_path"),
                         photo_mime=photo.get("photo_mime")):
            notified = int(t["user_id"])
    else:
        _uname = f" (@{ident['username']})" if ident["username"] else ""
        for _aid in _admin_notify_ids():
            _queue_bot_dm(
                _aid,
                f"📨 **پیام جدید در تیکت #{ticket_id}**\n"
                f"👤 {ident['name']}{_uname}\n"
                f"🆔 آیدی عددی: `{t['user_id']}`\n\n{text or '📷 عکس'}"
                "\n\n↩️ روی همین پیام ریپلای بزن تا جوابت به همین "
                "کاربر بره.",
                role="admin", photo_path=photo.get("photo_path"),
                photo_mime=photo.get("photo_mime"))
    return {"ok": True, "message_id": mid, "notified_user_id": notified,
            "user": ident}


@app.post("/api/miniapp/tickets/{ticket_id}/close")
async def miniapp_ticket_close(ticket_id: int, request: Request):
    """Close a ticket — admin only (from the Mini App admin panel)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    core = _core()
    t = core.get_ticket(ticket_id)
    if not t:
        raise HTTPException(404, "تیکت پیدا نشد")
    core.close_ticket(ticket_id)
    _queue_bot_dm(
        int(t["user_id"]),
        f"✅ تیکت #{ticket_id} توسط پشتیبانی بسته شد.\n\n"
        "اگر باز هم سوالی داشتی، از مینی‌اپ یا ربات تیکت جدیدی باز کن.",
        role="user")
    return {"ok": True}


# ─── عکس تیکت/همگانی + کد ردیم + زنگوله‌ی اعلان (ᵛ¹ˑ⁶) ─────────────
_TICKET_PHOTO_MAX = 8 * 1024 * 1024


def _save_miniapp_photo(rel_dir, photo_base64, photo_name=""):
    """ذخیره‌ی عکس base64 مینی‌اپ زیر DATA_DIR/<rel_dir>؛ فقط تصویر
    واقعی (magic bytes)، حداکثر ۸MB. مسیر برگشتی نسبی زیر DATA_DIR
    است تا جابه‌جایی سرور آن را نشکند و ربات همان را بخواند."""
    raw = (photo_base64 or "").strip()
    if not raw:
        return {}
    if "," in raw and raw[:30].lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    import base64 as _b64
    try:
        data = _b64.b64decode(raw, validate=True)
    except Exception:
        raise HTTPException(400, "عکس معتبر نیست")
    if not data or len(data) > _TICKET_PHOTO_MAX:
        raise HTTPException(400, "حجم عکس باید کمتر از ۸ مگابایت باشد")
    from cianet.broadcast_format import sniff_image
    sniffed = sniff_image(data)
    if sniffed is None:
        raise HTTPException(400, "فقط عکس (JPG/PNG/WEBP/GIF) قبول می‌شود")
    ext, mime = sniffed
    rel_dir = Path(rel_dir)
    abs_dir = Path(DATA_DIR) / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{secrets.token_hex(12)}.{ext}"
    (abs_dir / fname).write_bytes(data)
    safe_name = re.sub(r"[^\w.\- ]+", "_",
                       str(photo_name or fname))[:80] or fname
    return {"photo_path": str(rel_dir / fname),
            "photo_name": safe_name, "photo_mime": mime}


def _save_ticket_photo(ticket_id, photo_base64, photo_name=""):
    """عکس تیکت — kwargs آماده برای core.add_ticket_message."""
    return _save_miniapp_photo(
        Path("ticket_photos") / str(int(ticket_id)),
        photo_base64, photo_name)


def _save_broadcast_photo(photo_base64, photo_name=""):
    """عکس پیام همگانی زیر DATA_DIR/broadcast_photos (ربات هم می‌خواند)."""
    return _save_miniapp_photo("broadcast_photos", photo_base64, photo_name)


def _remove_broadcast_photo_file(rel_path):
    """حذف best-effort فایل عکس همگانی، با گارد traversal."""
    if not rel_path:
        return
    try:
        root = (Path(DATA_DIR) / "broadcast_photos").resolve()
        path = (Path(DATA_DIR) / str(rel_path)).resolve()
        if root in path.parents and path.is_file():
            path.unlink()
    except Exception:
        pass


@app.get("/api/miniapp/tickets/{ticket_id}/photo/{message_id}")
async def miniapp_ticket_photo(ticket_id: int, message_id: int,
                               request: Request):
    """عکس یک پیام تیکت — فقط صاحب تیکت یا ادمین."""
    ctx = _miniapp_auth(request)
    core = _core()
    t = core.get_ticket(ticket_id)
    if not t:
        raise HTTPException(404, "تیکت پیدا نشد")
    if not ctx.get("is_admin") and int(t["user_id"]) != ctx["user_id"]:
        raise HTTPException(403, "این تیکت مال شما نیست")
    msgs = [m for m in core.list_ticket_messages(ticket_id)
            if int(m["id"]) == int(message_id)]
    if not msgs or not msgs[0].get("photo_path"):
        raise HTTPException(404, "عکس پیدا نشد")
    root = (Path(DATA_DIR) / "ticket_photos").resolve()
    path = (Path(DATA_DIR) / msgs[0]["photo_path"]).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "عکس پیدا نشد")
    from fastapi.responses import FileResponse
    return FileResponse(str(path),
                        media_type=msgs[0].get("photo_mime") or "image/jpeg")


def _redeem_mod():
    from cianet import redeem as _rd
    return _rd


def _notif_state_tables(conn):
    """جدول‌های وضعیت اعلان هر کاربر: خوانده‌شده (per-item) + حذف‌شده."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS miniapp_notification_read "
        "(user_id INTEGER, notif_key TEXT, read_at TEXT, "
        "PRIMARY KEY(user_id, notif_key))")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS miniapp_notification_dismissed "
        "(user_id INTEGER, notif_key TEXT, dismissed_at TEXT, "
        "PRIMARY KEY(user_id, notif_key))")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS miniapp_settings "
        "(user_id INTEGER, key TEXT, value TEXT, "
        "PRIMARY KEY(user_id, key))")


@app.get("/api/miniapp/notifications")
async def miniapp_notifications(request: Request):
    """زنگوله‌ی بالای مینی‌اپ: پیام‌های همگانی + کدهای هدیه + پاسخ‌های
    پشتیبانی + هشدار انقضای اشتراک؛ جدیدترین اول.

    پیام همگانی همان لحظه‌ی صف‌شدن دیده می‌شود (منتظر تحویل ربات
    نمی‌ماند). هر آیتم read دارد؛ منبع حقیقت جدول per-item
    miniapp_notification_read است و bell_seen_at قدیمی فقط برای
    آیتم‌های قبل از آن سازگاری نگه داشته می‌شود. unread = تعداد
    خوانده‌نشده‌های حذف‌نشده (نشان زنگوله، همگانی را هم می‌شمارد).
    """
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    rd = _redeem_mod()
    codes = rd.available_codes(_miniapp_db_path(), uid)
    items = [{
        "kind": "redeem", "id": c["id"], "key": f"redeem:{c['id']}",
        "code": c["code"],
        "title": c["title"], "plan": c["plan"],
        "duration_days": c["duration_days"], "remaining": c["remaining"],
        "expires_at": c["expires_at"], "created_at": c["created_at"],
        "text": c.get("announce_text") or "",
        "can_redeem": c.get("can_redeem", True),
        "used_recently": bool(c.get("used_recently")),
    } for c in codes]
    broadcast_items = []
    try:
        for b in _crypto().list_broadcasts(_miniapp_db_path(), limit=30):
            broadcast_items.append({
                "kind": "broadcast", "id": b["id"],
                "key": f"broadcast:{b['id']}",
                "title": "پیام همگانی",
                "text": b.get("text") or "",
                "formats": b.get("formats") or [],
                "has_photo": bool(b.get("has_photo")),
                "photo_url": b.get("photo_url"),
                "status": b.get("status"),
                "created_at": b.get("created_at") or "",
            })
    except Exception:
        broadcast_items = []
    ticket_items = []
    try:
        with _main()._conn() as c:
            rows = c.execute(
                "SELECT m.id, m.ticket_id, m.text, m.photo_path, "
                "m.created_at FROM ticket_messages m "
                "JOIN tickets t ON t.id=m.ticket_id "
                "WHERE t.user_id=? AND m.sender_role='admin' "
                "ORDER BY m.id DESC LIMIT 20", (uid,)).fetchall()
        for r in rows:
            ticket_items.append({
                "kind": "ticket_reply", "id": r["id"],
                "key": f"ticket:{r['id']}",
                "ticket_id": r["ticket_id"],
                "title": f"پاسخ پشتیبانی در تیکت #{r['ticket_id']}",
                "text": (r["text"] or ("📷 عکس" if r["photo_path"] else ""))[:200],
                "has_photo": bool(r["photo_path"]),
                "photo_url": (
                    f"/api/miniapp/tickets/{r['ticket_id']}/photo/{r['id']}"
                    if r["photo_path"] else None),
                "created_at": r["created_at"],
            })
    except Exception:
        ticket_items = []
    wallet_items = []
    try:
        for t in _main().list_wallet_transactions(uid, limit=20):
            amt = int(t.get("amount") or 0)
            bal = int(t.get("balance_after") or 0)
            sign = "+" if amt > 0 else ""
            wallet_items.append({
                "kind": "wallet", "id": t["id"],
                "key": f"wallet:{t['id']}",
                "title": ("➕ حسابت شارژ شد" if amt > 0
                          else "➖ از حسابت کسر شد"),
                "text": (f"مبلغ: {sign}{amt:,} تومان\n"
                         f"موجودی جدید: {bal:,} تومان"
                         + (f"\nدلیل: {t.get('reason') or t.get('ref')}"
                            if (t.get("reason") or t.get("ref"))
                            else "")
                         + f"\nشماره تراکنش: {t['id']}"),
                "amount": amt, "balance_after": bal,
                "created_at": t.get("created_at") or "",
            })
    except Exception:
        wallet_items = []
    sub_warn = None
    try:
        sub = _main().get_active_subscription(uid)
        if sub:
            days = _calc_days_left(sub)
            if days is not None and 0 <= days <= 3:
                sub_warn = {"kind": "subscription", "id": 0,
                            "key": "subscription:expiry",
                            "title": "اشتراکت رو به اتمام است",
                            "text": f"فقط {days} روز از اشتراکت مانده — "
                                    "از کیف پول تمدید کن یا کد هدیه بزن.",
                            "created_at": ""}
    except Exception:
        sub_warn = None
    all_items = (broadcast_items + items + ticket_items
                 + wallet_items
                 + ([sub_warn] if sub_warn else []))
    read_keys, gone, seen = set(), set(), ""
    try:
        with sqlite3.connect(_miniapp_db_path()) as conn:
            _notif_state_tables(conn)
            read_keys = {r[0] for r in conn.execute(
                "SELECT notif_key FROM miniapp_notification_read "
                "WHERE user_id=?", (uid,))}
            gone = {r[0] for r in conn.execute(
                "SELECT notif_key FROM miniapp_notification_dismissed "
                "WHERE user_id=?", (uid,))}
            row = conn.execute(
                "SELECT value FROM miniapp_settings "
                "WHERE user_id=? AND key='bell_seen_at'", (uid,)).fetchone()
            seen = row[0] if row else ""
            conn.commit()
    except Exception:
        pass
    all_items = [i for i in all_items if i.get("key") not in gone]
    items = [i for i in items if i.get("key") not in gone]
    for i in all_items:
        created = str(i.get("created_at") or "")
        i["read"] = bool(
            i.get("key") in read_keys
            or (seen and created and created <= seen))
    # جدیدترین اول؛ بی‌تاریخ‌ها (هشدار اشتراک) آخر، ترتیب داخلی پایدار
    all_items.sort(key=lambda i: str(i.get("created_at") or ""),
                   reverse=True)
    unread = sum(1 for i in all_items if not i["read"])
    return {"ok": True, "items": all_items, "unread": unread,
            "redeem_codes": items}


class MiniappNotificationSeenRequest(BaseModel):
    keys: List[str] = []


@app.post("/api/miniapp/notifications/seen")
async def miniapp_notifications_seen(request: Request):
    """علامت خوانده‌شده per-item و پایدار؛ keys خالی = همه‌ی فعلی‌ها.

    بدنه اختیاری است (سازگاری با فراخوان قدیمی بدون بدنه). آیتم
    خوانده‌شده در لیست می‌ماند ولی دیگر نشان/هشدار نمی‌سازد و با
    بستن/بازکردن مینی‌اپ برنمی‌گردد.
    """
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    keys = []
    try:
        body = await request.json()
    except Exception:
        body = None
    if isinstance(body, dict):
        keys = [str(k)[:80] for k in (body.get("keys") or [])
                if str(k).strip()]
    if not keys:
        current = await miniapp_notifications(request)
        keys = [i["key"] for i in current.get("items") or []
                if i.get("key")]
    from datetime import datetime as _dt, timezone as _tz
    now = _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(_miniapp_db_path()) as conn:
        _notif_state_tables(conn)
        conn.executemany(
            "INSERT OR REPLACE INTO miniapp_notification_read "
            "(user_id, notif_key, read_at) VALUES (?, ?, ?)",
            [(uid, k, now) for k in keys])
        # bell_seen_at قدیمی دیگر نوشته نمی‌شود: منبع حقیقت per-item
        # است و نوشتنش همگانیِ همان ثانیه‌ی بعد را اشتباهی خوانده می‌کرد.
        conn.commit()
    return {"ok": True, "marked": len(keys)}


@app.post("/api/miniapp/notifications/delete")
async def miniapp_notifications_delete(
        req: MiniappNotificationDeleteRequest, request: Request):
    """حذف اعلان از زنگوله‌ی خود کاربر: تکی، چندتایی یا همه."""
    ctx = _miniapp_auth(request)
    from datetime import datetime as _dt, timezone as _tz
    keys = [str(k)[:80] for k in (req.keys or []) if str(k).strip()]
    if req.key.strip():
        keys.append(req.key.strip()[:80])
    if req.all and not keys:
        current = await miniapp_notifications(request)
        keys = [i["key"] for i in current.get("items") or []
                if i.get("key")]
    now = _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(_miniapp_db_path()) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS miniapp_notification_dismissed "
            "(user_id INTEGER, notif_key TEXT, dismissed_at TEXT, "
            "PRIMARY KEY(user_id, notif_key))")
        conn.executemany(
            "INSERT OR REPLACE INTO miniapp_notification_dismissed "
            "(user_id, notif_key, dismissed_at) VALUES (?, ?, ?)",
            [(int(ctx["user_id"]), k, now) for k in keys])
        conn.commit()
    return {"ok": True, "deleted": len(keys)}


@app.get("/api/miniapp/redeem")
async def miniapp_redeem_available(request: Request):
    ctx = _miniapp_auth(request)
    rd = _redeem_mod()
    return {"ok": True,
            "codes": rd.available_codes(_miniapp_db_path(),
                                        int(ctx["user_id"])),
            "history": rd.user_history(_miniapp_db_path(),
                                       int(ctx["user_id"]))}


@app.post("/api/miniapp/redeem")
async def miniapp_redeem_use(req: MiniappRedeemRequest, request: Request):
    ctx = _miniapp_auth(request)
    rd = _redeem_mod()
    user = ctx.get("user") or {}
    res = rd.redeem(_miniapp_db_path(), req.code, int(ctx["user_id"]),
                    username=user.get("username"))
    if not res.get("ok"):
        raise HTTPException(400, res.get("message") or "کد معتبر نیست")
    return res


class MiniappLicenseActivateRequest(BaseModel):
    code: str = ""


@app.post("/api/miniapp/license/activate")
async def miniapp_license_activate(req: MiniappLicenseActivateRequest,
                                   request: Request):
    """User license activation — main-bot «فعال‌سازی با لایسنس» parity.
    Deliberately NOT activation-gated (like redeem): an inactive user
    activates a license first, then logs the self in. Same core
    transaction the bot wizard uses, so state is one shared truth."""
    ctx = _miniapp_auth(request)
    code = (req.code or "").strip()
    if not code:
        raise HTTPException(400, "کد لایسنس را وارد کن")
    user = ctx.get("user") or {}
    res = _main().activate_license(code, int(ctx["user_id"]),
                                   username=user.get("username"))
    if not res.get("ok"):
        msgs = {"invalid": "لایسنس پیدا نشد",
                "inactive": "این لایسنس غیرفعال است",
                "used": "این لایسنس قبلاً استفاده شده",
                "owner": "مالک سیستم به لایسنس نیاز ندارد",
                "self_link": "لایسنس خودت را نمی‌توانی روی خودت فعال کنی",
                "reseller_limit": "سقف مشتری نماینده پر است"}
        raise HTTPException(400, msgs.get(res.get("error"),
                                          "فعال‌سازی لایسنس نشد"))
    return {"ok": True, "license": res}


class MiniappTabchiRequest(BaseModel):
    enabled: Optional[bool] = None
    interval: Optional[int] = None


def _tabchi_payload(uid: int) -> dict:
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    st = {}
    if tag:
        try:
            st = m.get_all_state(tag) or {}
        except Exception:
            st = {}
    return {"ok": True, "self_logged_in": bool(tag),
            "enabled": bool(st.get("tabchi_running", False)),
            "interval": int(st.get("tabchi_interval") or 5),
            "has_message": bool(st.get("tabchi_chat")
                                and (st.get("tabchi_text")
                                     or st.get("tabchi_media")))}


@app.get("/api/miniapp/tabchi")
async def miniapp_tabchi_get(request: Request):
    """Tabchi state from shared bot_states (dot/panel/Mini App one)."""
    ctx = _miniapp_auth(request)
    return _tabchi_payload(int(ctx["user_id"]))


@app.post("/api/miniapp/tabchi")
async def miniapp_tabchi_set(req: MiniappTabchiRequest,
                             request: Request):
    """Tabchi on/off + interval — same tabchi_running/tabchi_interval
    keys the dot commands persist; the running selfbot syncs them
    within seconds. Turning on needs a message already selected by
    reply (`.انتخاب تبچی`) — never faked."""
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    m = _main()
    tag, _acc = _miniapp_account_tag(uid)
    if not tag:
        raise HTTPException(
            503, "سلفی برای شما فعال نشده است — اول شماره را بفرست و فعالش کن")
    if req.interval is not None:
        if not (5 <= int(req.interval) <= 1440):
            raise HTTPException(400, "فاصله تبچی باید ۵ تا ۱۴۴۰ دقیقه باشد")
        m.set_state(tag, "tabchi_interval", int(req.interval))
    if req.enabled is not None:
        if req.enabled and not _tabchi_payload(uid)["has_message"]:
            raise HTTPException(
                409, "اول روی پیام موردنظر ریپلای بزن و «.انتخاب تبچی 10» را بفرست")
        m.set_state(tag, "tabchi_running", bool(req.enabled))
    return _tabchi_payload(uid)


@app.get("/api/miniapp/admin/redeem")
async def miniapp_admin_redeem_list(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    return {"ok": True, "codes": rd.list_codes(_miniapp_db_path()),
            "stats": rd.stats(_miniapp_db_path())}


@app.post("/api/miniapp/admin/redeem")
async def miniapp_admin_redeem_create(req: MiniappRedeemCreateRequest,
                                      request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    try:
        item = rd.create_code(
            _miniapp_db_path(), created_by=int(ctx["user_id"]),
            is_admin=True, duration_days=req.duration_days,
            max_uses=req.max_uses, per_user_limit=req.per_user_limit,
            plan=req.plan or None, title=req.title or None,
            code=req.code or None,
            expires_in_days=req.expires_in_days or None,
            show_in_bell=req.show_in_bell,
            announce_text=req.announce_text or None)
        sent = False
        if req.send_to_bot:
            rd.queue_bot_announcement(
                _miniapp_db_path(), item["id"],
                actor_id=int(ctx["user_id"]), is_admin=True)
            sent = True
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "code": item, "sent_to_bot": sent}


@app.post("/api/miniapp/admin/redeem/{code_id}")
async def miniapp_admin_redeem_update(code_id: int,
                                      req: MiniappRedeemUpdateRequest,
                                      request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    try:
        fields = {k: v for k, v in req.model_dump().items()
                  if v is not None and k not in ("is_active", "show_in_bell")}
        item = None
        if fields:
            item = rd.update_code(_miniapp_db_path(), code_id,
                                  is_admin=True, **fields)
        if req.is_active is not None:
            item = rd.set_active(_miniapp_db_path(), code_id,
                                 req.is_active, is_admin=True)
        if req.show_in_bell is not None:
            item = rd.set_show_in_bell(_miniapp_db_path(), code_id,
                                       req.show_in_bell, is_admin=True)
        if item is None:
            item = rd.get_code(_miniapp_db_path(), code_id=code_id)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "code": item}


@app.post("/api/miniapp/admin/redeem/{code_id}/toggle")
async def miniapp_admin_redeem_toggle(code_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    try:
        return {"ok": True, "code": _redeem_mod().toggle_code(
            _miniapp_db_path(), code_id, is_admin=True)}
    except (ValueError, PermissionError) as e:
        raise HTTPException(400, str(e))


@app.post("/api/miniapp/admin/redeem/{code_id}/bell")
async def miniapp_admin_redeem_bell(code_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    cur = rd.get_code(_miniapp_db_path(), code_id=code_id)
    if not cur:
        raise HTTPException(404, "کد ردیم پیدا نشد.")
    return {"ok": True, "code": rd.set_show_in_bell(
        _miniapp_db_path(), code_id, not cur["show_in_bell"], is_admin=True)}


@app.post("/api/miniapp/admin/redeem/{code_id}/announce")
async def miniapp_admin_redeem_announce(code_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    try:
        rd.queue_bot_announcement(_miniapp_db_path(), code_id,
                                  actor_id=int(ctx["user_id"]),
                                  is_admin=True)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "note": "کد برای همه کاربران از ربات ارسال می‌شود."}


@app.post("/api/miniapp/admin/redeem/{code_id}/delete")
async def miniapp_admin_redeem_delete(code_id: int, request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    rd = _redeem_mod()
    try:
        return rd.delete_code(_miniapp_db_path(), code_id, is_admin=True)
    except PermissionError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


# ─── Mini App self-login (plan §10) ──────────────────────────────────
# Staged Telethon login with the SAME rules as the bot wizard
# (cianet/bots/admin.py + cianet/self_login.py): shared phone
# validation, exactly-5-digit code, 2FA only when Telegram asks
# (SessionPasswordNeeded), duplicate phone/account handling with an
# explicit replace confirmation, final tag + config entry, then
# mark_activated (unofficial mode + enabled=True).
#
# Shared state, one runtime owner: this panel process only writes
# config.json / saas.db / bot_data.db. It does NOT start a SelfBot
# here — the selfbot service's config watcher starts the runtime
# within seconds, exactly like a bot login. (Starting it in the
# panel died with the panel and collided with the selfbot service
# on restart: two clients on one session file.)
#
# The login code / 2FA password are NEVER logged and live only in
# the in-memory pending dict; pending entries expire after 15
# minutes. The bot wizard's 2FA auto-reset request is deliberately
# NOT done here (account-security action, out of scope).
_miniapp_login_pending: Dict[int, dict] = {}
_miniapp_login_locks: Dict[int, asyncio.Lock] = {}
_MINIAPP_LOGIN_TTL_SEC = 15 * 60
_MINIAPP_LOGIN_MAX_RESENDS = 3
_MINIAPP_LOGIN_MAX_CODE_ERRORS = 3


def _miniapp_login_lock(uid: int) -> asyncio.Lock:
    return _miniapp_login_locks.setdefault(int(uid), asyncio.Lock())


def _miniapp_mask_phone(phone: str) -> str:
    p = (phone or "").strip()
    return (p[:6] + "…") if len(p) > 6 else "…"


def _miniapp_remove_session_files(tag: str) -> None:
    try:
        m = _main()
        cfg = m.load_config()
        if tag in cfg:
            return
        remover = getattr(m, "_remove_session_files", None)
        if callable(remover):
            remover(tag)
            return
        sessions_dir = getattr(m, "SESSIONS_DIR", "")
        for ext in ("", "-wal", "-shm"):
            path = os.path.join(sessions_dir, f"{tag}.session{ext}")
            if os.path.exists(path):
                os.remove(path)
    except Exception:
        pass


async def _miniapp_close_pending(uid: int, remove_files: bool = False,
                                 keep_resend_count: bool = False) -> None:
    pend = _miniapp_login_pending.pop(uid, None)
    if not pend:
        return
    client = pend.get("temp_client")
    if client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass
    if remove_files and pend.get("tag"):
        _miniapp_remove_session_files(pend["tag"])
    if keep_resend_count:
        # Tombstone: burning the code (3 wrong tries / expiry) must
        # not reset the resend cap, or the cap is trivially bypassed
        # by failing on purpose and starting over.
        _miniapp_login_pending[uid] = {
            "state": "resend_needed",
            "phone": pend.get("phone"),
            "resends": pend.get("resends", 0),
            "created_at": pend.get("created_at", time.time()),
        }


async def _miniapp_finish_login(uid: int, pend: dict) -> dict:
    """Finalize a successful sign-in: replace old entries for the
    same phone/account, write the shared config entry, mark
    activated. The selfbot service watcher starts the runtime."""
    from cianet import self_login as _sl
    m = _main()
    temp_client = pend["temp_client"]
    tag = pend["tag"]
    phone = pend["phone"]
    try:
        me = await temp_client.get_me()
        await temp_client.disconnect()
        try:
            temp_client.session.save()
        except Exception:
            pass
        try:
            chmod_private = getattr(m, "_chmod_private", None)
            if callable(chmod_private):
                chmod_private(os.path.join(
                    getattr(m, "SESSIONS_DIR"), f"{tag}.session"))
        except Exception:
            pass
        try:
            temp_client.session.close()
        except Exception:
            pass
    except Exception as e:
        print(f"❌ [miniapp self-login] finalize error: {type(e).__name__}")
        _miniapp_remove_session_files(tag)
        raise HTTPException(502, "نهایی‌کردن ورود ناموفق بود — دوباره تلاش کن")
    # Reload right before writing: config.json is shared with the
    # bot service, a stale copy would drop its concurrent changes.
    cfg = m.load_config()
    if getattr(m, "config_state", lambda: "valid")() == "invalid":
        _miniapp_remove_session_files(tag)
        raise HTTPException(
            503, "فایل تنظیمات سرور خراب است — با پشتیبانی تماس بگیر")
    try:
        api_id, api_hash = m._first_account_creds(cfg, mode="unofficial")
    except Exception:
        _miniapp_remove_session_files(tag)
        raise HTTPException(
            503, "api_id/api_hash پایه در دسترس نیست — با پشتیبانی تماس بگیر")
    # Same phone / same Telegram account already activated: replace
    # it (bot wizard parity) instead of running two selfbots on one
    # account. Only the owner's own entries are touched.
    replaced_tags = []
    for old_tag, old_acc in _sl.existing_accounts(
            cfg, phone=phone, tg_user_id=me.id):
        if old_tag != tag and _sl.is_owned_by(old_acc, uid):
            replaced_tags.append(old_tag)
            cfg.pop(old_tag, None)
    final_tag = _sl.make_final_tag(
        getattr(me, "first_name", None), getattr(me, "username", None),
        me.id, cfg, reserved=getattr(m, "RESERVED_TAGS", ()))
    if final_tag != tag:
        sessions_dir = getattr(m, "SESSIONS_DIR")
        for ext in ("", "-wal", "-shm"):
            src = os.path.join(sessions_dir, f"{tag}.session{ext}")
            dst = os.path.join(sessions_dir, f"{final_tag}.session{ext}")
            if os.path.exists(src):
                os.replace(src, dst)
    cfg[final_tag] = _sl.activation_entry(
        api_id, api_hash, phone, me.id, uid, "subscription")
    if m.save_config(cfg) is False:
        _miniapp_remove_session_files(final_tag)
        raise HTTPException(
            503, "ذخیره فعال‌سازی انجام نشد — با پشتیبانی تماس بگیر")
    for old_tag in replaced_tags:
        if old_tag != final_tag:
            _miniapp_remove_session_files(old_tag)
    _sl.mark_activated(_miniapp_db_path(), uid, final_tag,
                       set_state=getattr(m, "set_state", None),
                       tg_user_id=me.id,
                       phone=getattr(me, "phone", None) or phone)
    return {
        "ok": True,
        "tag": final_tag,
        "tg_user_id": me.id,
        "first_name": getattr(me, "first_name", None),
        "username": getattr(me, "username", None),
        "self_started": "starting",
        "connection_mode": "unofficial",
        "note": "سلف فعال شد و در سرویس سلف‌بات در حال روشن‌شدن است",
    }


@app.post("/api/miniapp/self-login/phone")
async def miniapp_self_login_phone(req: SelfLoginPhoneRequest,
                                   request: Request):
    """Activation is main-bot only (2026-12-13): the Mini App never
    asks for a phone number or login code."""
    _ctx = _miniapp_auth(request)
    raise HTTPException(
        403, "فعال‌سازی سلف فقط داخل ربات اصلی @CiaNet_Self_bot "
             "انجام می‌شود؛ مینی‌اپ شماره و کد ورود نمی‌گیرد.")


async def _miniapp_self_login_phone_locked(req, ctx, uid):
    # Same gate as the bot login button: a plain user needs an active
    # subscription/license before first self activation (admins
    # exempt; re-login of an existing own account exempt — e.g.
    # after official mode terminated the session).
    if not ctx.get("is_admin") and not _miniapp_self_state(
            uid)["self_has_account"]:
        try:
            _sub = _main().get_active_subscription(uid)
        except Exception:
            _sub = None
        if not _sub:
            raise HTTPException(
                403, "برای فعال‌سازی سلف اول باید اشتراک فعال داشته باشی "
                     "(از ربات اشتراک بخر یا لایسنس فعال کن، بعد برگرد).")
    # شماره اشتباه همین‌جا رد می‌شود و به مرحله کد نمی‌رود. وقتی
    # کشور و شماره ملی جدا فرستاده شوند، اعتبارسنجی دقیق همان کشور
    # است (مثل ویزارد ربات)؛ وگرنه شماره کامل بین‌المللی چک می‌شود.
    if req.country_dial and req.national:
        from cianet.phone_validation import validate_national as _vn
        _ok, phone, _perr = _vn(req.country_iso, req.country_dial,
                                req.national)
    else:
        from cianet.phone_validation import validate_phone as _vp
        _ok, phone, _perr = _vp(req.phone, iso=req.country_iso)
    if not _ok:
        raise HTTPException(400, _perr)
    m = _main()
    cfg = m.load_config()
    if getattr(m, "config_state", lambda: "valid")() == "invalid":
        raise HTTPException(
            503, "فایل تنظیمات سرور خراب است — با پشتیبانی تماس بگیر")
    # Duplicate handling, bot-wizard parity: another user's account
    # on this number is never duplicated or touched; the owner's
    # own live self needs an explicit replace confirmation (its
    # login guard would otherwise expire the fresh code).
    from cianet import self_login as _sl
    own_existing = []
    for old_tag, old_acc in _sl.existing_accounts(cfg, phone=phone):
        if _sl.is_owned_by(old_acc, uid):
            own_existing.append((old_tag, old_acc))
        else:
            raise HTTPException(
                409, "این شماره قبلاً برای یک سلف دیگر فعال شده است — "
                     "با پشتیبانی تماس بگیر.")
    mode = _miniapp_api().get_connection_mode(_miniapp_db_path(), uid)
    live_existing = [(t, a) for t, a in own_existing
                     if not a.get("disabled") and mode != "official"]
    if live_existing and not req.confirm_replace:
        return JSONResponse(status_code=409, content={
            "ok": False, "error": "replace_required",
            "detail": "این شماره قبلاً لاگین شده و سلفش فعال است. "
                      "سلف قبلی حذف و از نو لاگین شود؟"})
    now = time.time()
    old = _miniapp_login_pending.get(uid)
    resends = 0
    if old:
        if now - old.get("created_at", 0) < _MINIAPP_LOGIN_TTL_SEC:
            resends = old.get("resends", 0)
            if resends >= _MINIAPP_LOGIN_MAX_RESENDS:
                raise HTTPException(
                    429, "سقف ارسال مجدد کد پر شده — چند دقیقه بعد دوباره تلاش کن")
            resends += 1
        await _miniapp_close_pending(uid, remove_files=True)
    if live_existing:
        # Stop the old runtime BEFORE sending the code (login-guard
        # deadlock in the bot wizard): mark disabled in shared
        # config; the selfbot watcher stops it and acks in
        # bot_data. Wait briefly for that ack; if the selfbot
        # service is down there is no live runtime to fight.
        cfg = m.load_config()
        for old_tag, _acc in live_existing:
            if isinstance(cfg.get(old_tag), dict):
                cfg[old_tag]["disabled"] = True
                cfg[old_tag]["disabled_reason"] = "replace_login"
        m.save_config(cfg)
        deadline = time.time() + 12
        while time.time() < deadline:
            acked = True
            for old_tag, _acc in live_existing:
                try:
                    stopped_at = m.get_all_state(old_tag).get(
                        "runtime_stopped_at") or 0
                except Exception:
                    stopped_at = 0
                if stopped_at < now:
                    acked = False
            if acked:
                break
            await asyncio.sleep(0.5)
    try:
        api_id, api_hash = m._first_account_creds(m.load_config(), mode="unofficial")
    except Exception:
        raise HTTPException(
            503, "api_id/api_hash پایه در دسترس نیست — با پشتیبانی تماس بگیر")
    try:
        from telethon import TelegramClient, errors as _tg_errors
    except Exception:
        raise HTTPException(503, "Telethon در دسترس نیست")
    tag = f"miniapp_{uid}_{secrets.token_hex(4)}"
    sessions_dir = getattr(m, "SESSIONS_DIR", None) or str(
        _PROJECT_DIR / "data" / "sessions")
    try:
        os.makedirs(sessions_dir, exist_ok=True)
    except Exception:
        pass
    temp_client = TelegramClient(
        os.path.join(sessions_dir, tag), api_id, api_hash)
    send_errors = [
        (_tg_errors.PhoneNumberInvalidError, 400,
         "❌ این شماره معتبر نیست — شماره موبایل درست را با کد "
         "کشور وارد کن و دوباره بفرست."),
        (_tg_errors.PhoneNumberBannedError, 400,
         "این شماره توسط تلگرام مسدود شده است"),
        (_tg_errors.PhoneNumberUnoccupiedError, 400,
         "این شماره هنوز در تلگرام ثبت‌نام نشده است — اول در اپ "
         "تلگرام اکانت بساز"),
        (_tg_errors.AuthKeyError, 503,
         "api_id/api_hash معتبر نیست — با پشتیبانی تماس بگیر"),
    ]
    try:
        await asyncio.wait_for(temp_client.connect(), timeout=30)
        sent = await asyncio.wait_for(
            temp_client.send_code_request(phone), timeout=30)
    except Exception as e:
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        # The temp session file must not survive a failed send
        # (it can hold an auth key); the old code only cleaned the
        # *previous* pending entry, leaking this one.
        _miniapp_remove_session_files(tag)
        if isinstance(e, _tg_errors.FloodWaitError):
            raise HTTPException(
                429, f"تلگرام موقتاً محدود کرده — {e.seconds} ثانیه "
                     "صبر کن و دوباره تلاش کن")
        for exc_type, status_code, detail in send_errors:
            if isinstance(e, exc_type):
                raise HTTPException(status_code, detail)
        print(f"❌ [miniapp self-login] send_code error: {type(e).__name__}")
        raise HTTPException(502, "ارسال کد ناموفق بود — دوباره تلاش کن")
    _miniapp_login_pending[uid] = {
        "temp_client": temp_client,
        "phone_code_hash": sent.phone_code_hash,
        "phone": phone,
        "tag": tag,
        "state": "code",
        "created_at": now,
        "resends": resends,
        "code_errors": 0,
        "password_errors": 0,
    }
    return {"ok": True, "phone_masked": _miniapp_mask_phone(phone),
            "needs_code": True, "resends": resends}


@app.post("/api/miniapp/self-login/code")
async def miniapp_self_login_code(req: SelfLoginCodeRequest,
                                  request: Request):
    """Step 2: submit the login code (spaces stripped, e.g. "12 345")
    and, when needed, the 2FA password. The code/password are never
    logged. 2FA is asked only when Telegram demands it."""
    _ctx = _miniapp_auth(request)
    raise HTTPException(
        403, "فعال‌سازی سلف فقط داخل ربات اصلی @CiaNet_Self_bot "
             "انجام می‌شود؛ مینی‌اپ شماره و کد ورود نمی‌گیرد.")


async def _miniapp_self_login_code_locked(req, uid):
    from cianet import self_login as _sl
    pend = _miniapp_login_pending.get(uid)
    if (not pend or pend.get("state") == "resend_needed"
            or time.time() - pend.get("created_at", 0)
            > _MINIAPP_LOGIN_TTL_SEC):
        if pend and pend.get("state") != "resend_needed":
            await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(400, "لاگین منقضی شده — دوباره شماره را بفرست")
    try:
        from telethon import errors as _tg_errors
    except Exception:
        raise HTTPException(503, "Telethon در دسترس نیست")
    temp_client = pend["temp_client"]
    state = pend.get("state", "code")
    password = req.password or ""
    code = _sl.normalize_login_code(req.code) if req.code else None
    try:
        if state == "password" or (password and not req.code):
            if not password:
                raise HTTPException(400, "رمز دو مرحله‌ای لازم است")
            await asyncio.wait_for(
                temp_client.sign_in(password=password), timeout=30)
        else:
            if not req.code:
                raise HTTPException(400, "کد ورود لازم است")
            if code is None:
                raise HTTPException(
                    400, "کد تلگرام دقیقاً ۵ رقمی است — مثل 12 345")
            await asyncio.wait_for(
                temp_client.sign_in(
                    phone=pend["phone"], code=code,
                    phone_code_hash=pend["phone_code_hash"]),
                timeout=30)
    except HTTPException:
        raise
    except _tg_errors.SessionPasswordNeededError:
        pend["state"] = "password"
        return {"ok": False, "error": "password_needed", "need_2fa": True,
                "password_needed": True, "need_password": True,
                "detail": "این اکانت رمز دو مرحله‌ای (2FA) دارد — رمز را بفرست"}
    except _tg_errors.PhoneCodeInvalidError:
        pend["code_errors"] = pend.get("code_errors", 0) + 1
        if pend["code_errors"] >= _MINIAPP_LOGIN_MAX_CODE_ERRORS:
            if pend.get("resends", 0) >= _MINIAPP_LOGIN_MAX_RESENDS:
                await _miniapp_close_pending(uid, remove_files=True)
                raise HTTPException(
                    400, "چند بار کد اشتباه بود و سقف ارسال تازه هم پر شد — "
                         "چند دقیقه بعد دوباره از اول شروع کن")
            await _miniapp_close_pending(
                uid, remove_files=True, keep_resend_count=True)
            return {"ok": False, "error": "code_invalid_resend_needed",
                    "detail": "۳ بار کد اشتباه بود — کد تازه لازم است؛ "
                              "دوباره شماره را بفرست"}
        return {"ok": False, "error": "code_invalid",
                "detail": "کد اشتباه است — دوباره بفرست"}
    except _tg_errors.PhoneCodeExpiredError:
        await _miniapp_close_pending(
            uid, remove_files=True, keep_resend_count=True)
        raise HTTPException(400, "کد منقضی شده — دوباره شماره را بفرست")
    except _tg_errors.PasswordHashInvalidError:
        pend["password_errors"] = pend.get("password_errors", 0) + 1
        if pend["password_errors"] >= _sl.MAX_PASSWORD_ERRORS:
            await _miniapp_close_pending(uid, remove_files=True)
            raise HTTPException(
                400, "چند بار رمز دو مرحله‌ای اشتباه بود — لاگین لغو "
                     "شد، چند دقیقه بعد دوباره تلاش کن")
        return {"ok": False, "error": "password_invalid",
                "detail": "رمز دو مرحله‌ای اشتباه است — دوباره بفرست"}
    except _tg_errors.FloodWaitError as e:
        # Keep the pending login: flood-wait is transient, the same
        # code/hash may still work after the wait.
        raise HTTPException(
            429, f"تلگرام موقتاً محدود کرده — {e.seconds} ثانیه صبر کن")
    except Exception as e:
        print(f"❌ [miniapp self-login] sign_in error: {type(e).__name__}")
        await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(502, "ورود ناموفق بود — دوباره تلاش کن")
    try:
        result = await _miniapp_finish_login(uid, pend)
    finally:
        _miniapp_login_pending.pop(uid, None)
    return result


@app.post("/api/miniapp/self-login/cancel")
async def miniapp_self_login_cancel(request: Request):
    """Cancel a pending Mini App self-login (temp client disconnected,
    temp session files removed)."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    async with _miniapp_login_lock(uid):
        await _miniapp_close_pending(uid, remove_files=True)
    return {"ok": True, "cancelled": True}


# ─── Mini App static frontend (web_static/miniapp/) ─────────────────
# مدیریت
# فقط داخل مینی‌اپ (بخش ادمین، ورود با هویت تلگرام و بدون رمز) و ربات
# ادمین است. مسیرهای قدیمی /app و /u و ریشه به مینی‌اپ ریدایرکت
# می‌شوند.
_WEB_STATIC_DIR = _PROJECT_DIR / "web_static"
_MINIAPP_STATIC_DIR = _WEB_STATIC_DIR / "miniapp"


def _miniapp_redirect():
    return JSONResponse(
        status_code=307,
        headers={"Location": "/miniapp/"},
        content={"redirect": "/miniapp/"},
    )


@app.api_route("/", methods=["GET", "HEAD"])
async def root_redirect():
    return _miniapp_redirect()


@app.get("/miniapp")
async def miniapp_no_slash_redirect():
    # بدون اسلش پایانی، مسیرهای نسبی CSS/JS خراب می‌شوند؛ همیشه با
    # اسلش سرو شود.
    return _miniapp_redirect()


@app.get("/app")
@app.get("/app/{_path:path}")
@app.get("/u")
@app.get("/u/{_path:path}")
@app.get("/login")
@app.get("/dashboard")
@app.get("/admin")
@app.get("/panel")
@app.get("/index.html")
async def old_path_redirect(_path: str = ""):
    return _miniapp_redirect()


# مسیرهای API قدیمی دیگر پاسخ نمی‌دهند؛ تنها
# /api/miniapp/* (ورود با هویت تلگرام، بدون رمز) و /api/health زنده‌اند.
_OLD_API_PREFIXES = (
    "/api/auth", "/api/dashboard", "/api/users", "/api/accounts",
    "/api/finance", "/api/tickets", "/api/audit-log", "/api/version",
    "/api/settings", "/api/tools", "/api/user", "/api/analytics",
    "/api/payment",
)


@app.middleware("http")
async def _miniapp_no_cache(request: Request, call_next):
    # ریشه‌ی «آب‌وهوا/بازار قدیمی» زنده: وب‌ویو تلگرام index/app.js
    # را کش می‌کرد و بعد از آپدیت سرور، مینی‌اپ قدیمی می‌ماند.
    # فایل‌های مینی‌اپ هرگز کش نمی‌شوند تا همیشه نسخه‌ی تازه بیاید.
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/miniapp"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.middleware("http")
async def _old_api_blocker(request: Request, call_next):
    path = request.url.path
    if path.startswith(_OLD_API_PREFIXES):
        return JSONResponse(
            status_code=410,
            content={"detail": "این مسیر قدیمی حذف شده است — فقط مینی‌اپ"},
        )
    return await call_next(request)


if _MINIAPP_STATIC_DIR.exists() and _MINIAPP_STATIC_DIR.is_dir():
    app.mount("/miniapp", StaticFiles(directory=str(_MINIAPP_STATIC_DIR), html=True), name="miniapp_static")



# ══════════════════════════════════════════════════════════════════
# Parity pass 2 (2026-12-12): reporter user flow, admin per-account
# (proxy / name-font / send-message / sessions-2FA / delete / orphan
# owner), rollback apply, hourly self-backup group, group-subscription
# purchase, own dedicated-bot management, reseller dashboard.
# Live-account work goes through shared-DB queues executed by the
# account's own SelfBot (cianet/miniapp_api.py) — never fake success.
# ══════════════════════════════════════════════════════════════════

class MiniappReporterRequest(BaseModel):
    target_type: str = "channel"
    target: str = ""
    category: str = "scam"
    # Template aliases: reason = scam/fake or Persian label; note is
    # free text kept only for the user's own record, never sent.
    reason: str = ""
    note: str = ""
    scope: str = "peer"
    confirm: bool = False


def _reporter_enabled(m) -> bool:
    try:
        from cianet.bots.reporter import REPORTER_ENABLED
        return bool(REPORTER_ENABLED) and bool(m.reporter_enabled())
    except Exception:
        return bool(m.reporter_enabled())


@app.get("/api/miniapp/reporter")
async def miniapp_reporter(request: Request):
    """Reporter home: quota, history, queued bursts (bot parity)."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"])
    api = _miniapp_api()
    return {"ok": True, "enabled": _reporter_enabled(m),
            "multi_account": bool(m.reporter_multi_account()),
            "daily_cap": int(m.reporter_daily_cap()),
            "quota_left": int(m.reporter_quota_left(uid)),
            "dup_hours": int(m.reporter_dup_hours()),
            "history": m.list_reporter_logs(uid, limit=10),
            "requests": api.list_reporter_requests(
                _miniapp_db_path(), uid, limit=10)}


@app.post("/api/miniapp/reporter")
async def miniapp_reporter_create(req: MiniappReporterRequest,
                                  request: Request):
    """Queue one reporter burst — same gates as the bot confirm page:
    enabled, quota left, exactly one valid target, explicit confirm.
    The burst fires the whole remaining daily quota (bot semantics)."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"])
    if not req.confirm:
        raise HTTPException(400, "برای ارسال گزارش تایید لازم است")
    if not _reporter_enabled(m):
        raise HTTPException(403, "ریپورتر توسط مدیریت غیرفعال شده است")
    if int(m.reporter_quota_left(uid)) <= 0:
        raise HTTPException(400, "سهمیه گزارش امروز تمام شده است")
    raw = (req.target or "").strip()
    if re.search(r"(?:t|telegram)\.me/(?:joinchat|\+)", raw, re.I):
        raise HTTPException(
            400, "لینک دعوت پشتیبانی نمی‌شود — یوزرنیم عمومی یا "
                 "آیدی عددی هدف را بفرست")
    try:
        from cianet.bots.reporter import (extract_reporter_targets,
                                          _TARGET_OK_RE)
        targets = extract_reporter_targets(raw)
        if len(targets) != 1 or not _TARGET_OK_RE.fullmatch(targets[0]):
            raise HTTPException(
                400, "هدف معتبر نیست — فقط یک @یوزرنیم، لینک یا "
                     "آیدی عددی بفرست")
    except HTTPException:
        raise
    except Exception:
        pass
    _category = (req.category or "").strip().lower()
    _reason = (req.reason or "").strip().lower()
    if _reason:
        _category = {"scam": "scam", "fake": "fake",
                     "کلاهبرداری": "scam", "جعلی": "fake"}.get(
                         _reason, _category)
    try:
        row = _miniapp_api().enqueue_reporter_request(
            _miniapp_db_path(), uid, req.target_type, raw,
            _category, req.scope)
    except ValueError as e:
        raise HTTPException(409, str(e))
    m.log_action(uid, "reporter_miniapp_queued",
                 f"target={raw[:80]} cat={_category}")
    return {"ok": True, "request": row,
            "message": "درخواست گزارش ثبت شد — سلف آن را اجرا می‌کند؛ "
                       "نتیجه همین‌جا نمایش داده می‌شود."}


class MiniappReporterStopRequest(BaseModel):
    id: int = 0


@app.post("/api/miniapp/reporter/stop")
async def miniapp_reporter_stop(req: MiniappReporterStopRequest,
                                request: Request):
    ctx = _miniapp_auth(request)
    row = _miniapp_api().request_reporter_stop(
        _miniapp_db_path(), int(ctx["user_id"]), req.id or None)
    if not row:
        raise HTTPException(404, "گزارش در حال اجرایی پیدا نشد")
    return {"ok": True, "request": row}


# ─── Admin per-account ────────────────────────────────────────────

def _miniapp_admin_account_item(m, tag, acc):
    entry = getattr(m, "ACCOUNTS", {}).get(tag)
    bot = getattr(entry, "bot", None) if entry is not None else None
    status = "ready" if bot is not None and getattr(bot, "my_id", None) \
        else ("stopped" if acc.get("disabled") else "pending")
    try:
        st = m.get_all_state(tag) or {}
    except Exception:
        st = {}
    proxy = acc.get("proxy") if isinstance(acc.get("proxy"), dict) else None
    fonts = []
    try:
        for f in m.FONT_CHOICES:
            fonts.append({"value": f,
                          "label": (getattr(m, "FONT_FA", {}) or {}).get(f, f),
                          "sample": m.apply_font("12:34", f)})
    except Exception:
        fonts = []
    return {
        "tag": tag,
        "user_id": acc.get("tg_user_id"),
        "owner_user_id": acc.get("owner_user_id"),
        "orphan": bool(m.account_is_orphan(acc, tag)),
        "phone": (acc.get("phone") or "")[:6] + "…",
        "status": status,
        "disabled": bool(acc.get("disabled")),
        "features": {k: bool(st.get(k, False))
                     for k, _label in m.FEATURE_LABELS},
        "feature_labels": [{"key": k, "label": label}
                           for k, label in m.FEATURE_LABELS],
        # Proxy password/username never leave the server.
        "proxy": ({"proxy_type": proxy.get("proxy_type"),
                   "addr": proxy.get("addr"),
                   "port": proxy.get("port"),
                   "has_auth": bool(proxy.get("username"))}
                  if proxy else None),
        "base_name": (getattr(bot, "base_name", None)
                      or st.get("base_name") or ""),
        "current_font": (getattr(bot, "current_font", None)
                         or st.get("current_font") or "bold"),
        "fonts": fonts,
    }


@app.get("/api/miniapp/admin/accounts/{tag}")
async def miniapp_admin_account_detail(tag: str, request: Request):
    ctx = _miniapp_auth(request); _miniapp_require_admin(ctx)
    m = _main(); cfg = m.load_config(); acc = cfg.get(tag)
    if not isinstance(acc, dict):
        raise HTTPException(404, "اکانت پیدا نشد")
    return {"ok": True, "account": _miniapp_admin_account_item(m, tag, acc)}


class MiniappAdminAccountOpRequest(BaseModel):
    action: str = ""
    confirm: bool = False
    antiban_confirm: bool = False
    # proxy
    proxy_type: str = ""
    addr: str = ""
    port: int = 0
    username: str = ""
    password: str = ""
    # appearance
    base_name: str = ""
    font: str = ""
    # send-message
    target: str = ""
    text: str = ""
    # sessions
    hashes: List[str] = []
    # 2FA (never logged / never stored plaintext)
    old_password: str = ""
    new_password: str = ""
    hint: str = ""
    email: str = ""
    # orphan assign
    owner: str = ""


_ADMIN_QUEUE_ACTIONS = (
    "send_message", "sessions_list", "sessions_kill", "sessions_wipe",
    "tfa_status", "tfa_change", "tfa_remove", "tfa_email",
    "tfa_reset", "tfa_reset_cancel")
_ADMIN_SENSITIVE_ACTIONS = tuple(
    a for a in _ADMIN_QUEUE_ACTIONS if a != "send_message")
_ADMIN_ANTIBAN_ACTIONS = ("sessions_kill", "sessions_wipe", "tfa_reset")


@app.post("/api/miniapp/admin/accounts/{tag}/op")
async def miniapp_admin_account_op(tag: str,
                                   req: MiniappAdminAccountOpRequest,
                                   request: Request):
    """Admin per-account operations (bot account-panel parity).

    Direct shared-state writes: proxy (config; watcher restarts the
    running account), name/font (bot_states; selfbot syncs live),
    orphan owner (config), delete-account (journal + config removal;
    watcher/startup recovery finishes). Live-account actions
    (send-message, sessions, 2FA) are queued for that tag's SelfBot
    and polled via /requests/{id}. Sessions/2FA keep the bot's
    central capability gate — ADMIN role alone is not enough.
    """
    ctx = _miniapp_auth(request); _miniapp_require_admin(ctx)
    m = _main(); actor = int(ctx["user_id"])
    cfg = m.load_config(); acc = cfg.get(tag)
    if not isinstance(acc, dict):
        raise HTTPException(404, "اکانت پیدا نشد")
    action = (req.action or "").strip().lower()
    api = _miniapp_api()

    if action == "set_proxy":
        ptype = (req.proxy_type or "").strip().lower()
        addr = (req.addr or "").strip()
        port = int(req.port or 0)
        if ptype not in ("socks5", "socks4", "http"):
            raise HTTPException(400, "نوع پروکسی نامعتبر است")
        if not addr or not (1 <= port <= 65535):
            raise HTTPException(400, "آدرس و پورت پروکسی را درست وارد کن")
        if not m._is_safe_proxy_host(addr):
            raise HTTPException(
                400, "آدرس پروکسی امن نیست (لوکال/خصوصی مسدود است)")
        proxy = {"proxy_type": ptype, "addr": addr, "port": port,
                 "rdns": True}
        if (req.username or "").strip():
            proxy["username"] = req.username.strip()
            proxy["password"] = req.password or ""
        acc["proxy"] = proxy
        m.save_config(cfg)
        m.log_action(actor, "admin_account_proxy_set",
                     f"tag={tag} {ptype}://{addr}:{port} miniapp")
        return {"ok": True,
                "message": "پروکسی ذخیره شد — اکانت در حال اجرا با "
                           "پروکسی جدید ری‌استارت می‌شود؛ اگر خاموش "
                           "است در استارت بعدی اعمال می‌شود.",
                "account": _miniapp_admin_account_item(m, tag, acc)}

    if action == "remove_proxy":
        if not req.confirm:
            raise HTTPException(400, "برای حذف پروکسی تایید لازم است")
        acc.pop("proxy", None)
        m.save_config(cfg)
        m.log_action(actor, "admin_account_proxy_removed",
                     f"tag={tag} miniapp")
        return {"ok": True,
                "message": "پروکسی حذف شد — اکانت در حال اجرا بدون "
                           "پروکسی ری‌استارت می‌شود.",
                "account": _miniapp_admin_account_item(m, tag, acc)}

    if action == "set_name":
        name = re.sub(r"^(\[\d{2}:\d{2}\]\s*|\d{2}:\d{2}\s*)+", "",
                      req.base_name or "")
        name = name.replace("[", "").replace("]", "").strip()
        if not name:
            raise HTTPException(400, "اسم پایه را وارد کن")
        name = name[:int(getattr(m, "MAX_BASE_NAME_LEN", 64))]
        m.set_state(tag, "base_name", name)
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        bot = getattr(entry, "bot", None) if entry is not None else None
        if bot is not None:
            try:
                bot.base_name = name
            except Exception:
                pass
        m.log_action(actor, "admin_account_name_set",
                     f"tag={tag} miniapp")
        return {"ok": True, "base_name": name,
                "message": "اسم پایه ذخیره شد — سلف آن را زنده اعمال "
                           "می‌کند (با تایم/بیو روشن روی پروفایل می‌نشیند)."}

    if action == "set_font":
        font = (req.font or "").strip()
        if font not in list(m.FONT_CHOICES):
            raise HTTPException(400, "فونت نامعتبر است")
        m.set_state(tag, "current_font", font)
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        bot = getattr(entry, "bot", None) if entry is not None else None
        if bot is not None:
            try:
                bot.current_font = font
            except Exception:
                pass
        m.log_action(actor, "admin_account_font_set",
                     f"tag={tag} font={font} miniapp")
        return {"ok": True, "current_font": font,
                "message": "فونت ساعت ذخیره شد — سلف آن را زنده اعمال می‌کند."}

    if action == "assign_owner":
        if not m.account_is_orphan(acc, tag):
            raise HTTPException(400, "این سلف بدون مالک نیست")
        q = (req.owner or "").strip().lstrip("@")
        if not q:
            raise HTTPException(400, "آیدی عددی یا یوزرنیم مالک را وارد کن")
        if q.isdigit():
            target = int(q); user = m.get_user(target)
        else:
            matches = m.search_users(q) or []
            if not matches:
                raise HTTPException(
                    404, "کاربری با این یوزرنیم پیدا نشد — آیدی عددی "
                         "را بفرست یا اول از او بخواه ربات را استارت کند")
            if len(matches) > 1:
                raise HTTPException(
                    400, "چند کاربر با این یوزرنیم هست — آیدی عددی دقیق "
                         "را وارد کن: " + "، ".join(
                             str(x.get("user_id")) for x in matches[:8]))
            user = matches[0]; target = int(user["user_id"])
        if not user:
            m.upsert_user(target)
        acc["owner_user_id"] = target
        m.save_config(cfg)
        m.log_action(actor, "orphan_assign",
                     f"tag={tag} → user={target} miniapp")
        return {"ok": True, "owner_user_id": target,
                "message": "مالک تعیین شد — همه قابلیت‌های سلف برای "
                           "آن کاربر فعال است.",
                "account": _miniapp_admin_account_item(m, tag, acc)}

    if action == "delete_account":
        if not req.confirm:
            raise HTTPException(400, "برای حذف اکانت تایید لازم است")
        journal = m._load_account_delete_journal()
        journal[tag] = "DELETE_PENDING"
        m._save_account_delete_journal(journal)
        cfg.pop(tag, None)
        m.save_config(cfg)
        # If the runtime lives in this process, finish inline exactly
        # like the bot; otherwise the selfbot watcher stops it and
        # completes the journal (session files + state), and startup
        # recovery is the backstop. Report honestly which happened.
        completed = False
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        if entry is None:
            try:
                if m._remove_session_files(tag):
                    m.clear_state(tag)
                    journal = m._load_account_delete_journal()
                    journal.pop(tag, None)
                    m._save_account_delete_journal(journal)
                    completed = True
            except Exception:
                completed = False
        m.log_action(actor, "admin_account_delete",
                     f"tag={tag} completed={completed} miniapp")
        return {"ok": True, "completed": completed,
                "message": ("اکانت کامل حذف شد." if completed else
                            "حذف ثبت شد — سلف در حال توقف است و حذف "
                            "فایل سشن توسط سرویس سلف‌بات کامل می‌شود.")}

    if action in _ADMIN_QUEUE_ACTIONS:
        if action in _ADMIN_SENSITIVE_ACTIONS:
            allowed, _reason = m.authorize_sensitive_account_action(
                actor, tag)
            if not allowed:
                raise HTTPException(
                    403, "نشست‌ها و رمز دو مرحله‌ای فقط برای مالک "
                         "سیستم یا کاربر دارای مجوز امنیت اکانت است — "
                         "نقش ادمین به‌تنهایی کافی نیست.")
        if action in ("sessions_kill", "sessions_wipe", "tfa_change",
                      "tfa_remove", "tfa_reset") and not req.confirm:
            raise HTTPException(400, "برای این عملیات تایید لازم است")
        if action in _ADMIN_ANTIBAN_ACTIONS \
                and not req.antiban_confirm \
                and not m.is_owner_bypass(actor) \
                and m.is_dangerous_account(dict(acc, tag=tag)):
            raise HTTPException(
                409, "این اکانت محافظت Anti-Ban دارد (شماره غیرایرانی "
                     "یا نامشخص) — تایید اضافه لازم است.")
        payload, secret = {}, None
        if action == "send_message":
            target = (req.target or "").strip()
            text = req.text or ""
            if not target or not text.strip():
                raise HTTPException(400, "مقصد و متن پیام را وارد کن")
            if len(text) > 4096:
                raise HTTPException(400, "متن پیام خیلی بلند است")
            payload = {"target": target, "text": text}
        elif action == "sessions_kill":
            hashes = [str(h) for h in (req.hashes or []) if str(h).strip()]
            if not hashes:
                raise HTTPException(400, "نشستی انتخاب نشده است")
            payload = {"hashes": hashes[:50]}
        elif action == "tfa_change":
            if not req.old_password or not req.new_password:
                raise HTTPException(
                    400, "رمز فعلی و رمز جدید را وارد کن")
            secret = {"old_password": req.old_password,
                      "new_password": req.new_password,
                      "hint": (req.hint or "")[:64]}
        elif action == "tfa_remove":
            if not req.old_password:
                raise HTTPException(400, "رمز فعلی را وارد کن")
            secret = {"old_password": req.old_password}
        elif action == "tfa_email":
            if not req.old_password or "@" not in (req.email or ""):
                raise HTTPException(
                    400, "رمز فعلی و ایمیل جدید معتبر را وارد کن")
            secret = {"old_password": req.old_password,
                      "email": req.email.strip()}
        try:
            row = api.enqueue_admin_account_request(
                _miniapp_db_path(), tag, actor, action, payload=payload,
                secret=secret,
                antiban_confirmed=bool(req.antiban_confirm))
        except ValueError as e:
            raise HTTPException(503, str(e))
        m.log_action(actor, f"admin_account_{action}",
                     f"tag={tag} req={row['id']} miniapp")
        return {"ok": True, "request": row,
                "message": "درخواست ثبت شد — سلف همین اکانت آن را "
                           "اجرا می‌کند."}
    raise HTTPException(400, "اقدام نامعتبر است")


@app.get("/api/miniapp/admin/accounts/{tag}/requests/{request_id}")
async def miniapp_admin_account_request(tag: str, request_id: int,
                                        request: Request):
    ctx = _miniapp_auth(request); _miniapp_require_admin(ctx)
    row = _miniapp_api().get_admin_account_request(
        _miniapp_db_path(), request_id)
    if not row or row.get("tag") != tag:
        raise HTTPException(404, "درخواست پیدا نشد")
    if row.get("actor_id") != int(ctx["user_id"]) \
            and not ctx.get("is_owner"):
        raise HTTPException(403, "این درخواست برای کاربر دیگری است")
    return {"ok": True, "request": row}


# ─── Hourly self-backup group (owner only) ────────────────────────

class MiniappSelfBackupRequest(BaseModel):
    action: str = ""          # check | set | toggle | clear
    group_id: str = ""
    enabled: Optional[bool] = None
    confirm: bool = False


def _bot_api_call(token: str, method: str, params: dict):
    """Telegram Bot API call; token only ever goes to api.telegram.org
    and is never logged/returned. Returns result dict or None."""
    import urllib.request as _ur
    try:
        body = json.dumps(params).encode("utf-8")
        req = _ur.Request(
            "https://api.telegram.org/bot%s/%s" % (token, method),
            data=body, headers={"Content-Type": "application/json"})
        with _ur.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("result") if data.get("ok") else None
    except Exception:
        return None


def _admin_bot_token(m) -> str:
    for val in (getattr(m, "ADMIN_BOT_TOKEN", ""),
                os.environ.get("ADMIN_BOT_TOKEN", ""),
                getattr(m, "HELPER_BOT_TOKEN", ""),
                os.environ.get("HELPER_BOT_TOKEN", "")):
        val = (val or "").strip()
        if val:
            return val
    return ""


@app.get("/api/miniapp/admin/self-backup")
async def miniapp_admin_self_backup(request: Request):
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    m = _main()
    group = m.self_backup_group()
    return {"ok": True, "group_id": group,
            "enabled": bool(group) and bool(m.self_backup_enabled()),
            "on": bool(m.self_backup_enabled())}


@app.post("/api/miniapp/admin/self-backup")
async def miniapp_admin_self_backup_set(req: MiniappSelfBackupRequest,
                                        request: Request):
    """Hourly encrypted session-backup group — same settings keys and
    live-resolve-before-save rule as the bot wizard. Forward-from-group
    is impossible in a Mini App, so the numeric group ID is entered
    and verified with getChat (bot must be a member)."""
    ctx = _miniapp_auth(request); _miniapp_require_owner(ctx)
    m = _main(); actor = int(ctx["user_id"])
    action = (req.action or "").strip().lower()
    if action in ("check", "set"):
        raw = (req.group_id or "").replace(" ", "").strip()
        if not re.fullmatch(r"-\d{5,19}", raw):
            raise HTTPException(
                400, "آیدی عددی گروه را وارد کن (مثل -1001234567890)")
        token = _admin_bot_token(m)
        if not token:
            raise HTTPException(
                503, "توکن ربات در سرویس پنل در دسترس نیست — گروه "
                     "را از ربات تنظیم کن")
        chat = await asyncio.to_thread(
            _bot_api_call, token, "getChat", {"chat_id": int(raw)})
        if not chat:
            raise HTTPException(
                400, "گروه پیدا نشد — ربات باید عضو گروه باشد؛ ربات "
                     "را اضافه کن، یک پیام در گروه بفرست و دوباره تلاش کن")
        title = chat.get("title") or raw
        if action == "check":
            return {"ok": True, "group_id": int(raw), "title": title}
        if not req.confirm:
            raise HTTPException(400, "برای ذخیره گروه تایید لازم است")
        m.set_setting(m.SELF_BACKUP_GROUP_SETTING, raw, actor_id=actor)
        m.set_setting(m.SELF_BACKUP_ENABLED_SETTING, "1", actor_id=actor)
        m.log_action(actor, "self_backup_group_set",
                     f"group={raw} miniapp")
        return {"ok": True, "group_id": int(raw), "title": title,
                "enabled": True,
                "message": "گروه بکاپ ساعتی ذخیره و روشن شد."}
    if action == "toggle":
        if not m.self_backup_group():
            raise HTTPException(400, "اول گروه بکاپ را تنظیم کن")
        new = bool(req.enabled) if req.enabled is not None \
            else not m.self_backup_enabled()
        m.set_setting(m.SELF_BACKUP_ENABLED_SETTING,
                      "1" if new else "0", actor_id=actor)
        m.log_action(actor, "self_backup_toggled",
                     f"enabled={new} miniapp")
        return await miniapp_admin_self_backup(request)
    if action == "clear":
        if not req.confirm:
            raise HTTPException(400, "برای حذف گروه بکاپ تایید لازم است")
        m.set_setting(m.SELF_BACKUP_GROUP_SETTING, "", actor_id=actor)
        m.set_setting(m.SELF_BACKUP_ENABLED_SETTING, "0", actor_id=actor)
        m.log_action(actor, "self_backup_cleared", "miniapp")
        return await miniapp_admin_self_backup(request)
    raise HTTPException(400, "اقدام نامعتبر است")


# ─── Rollback apply (owner only, inside admin/update) ─────────────

def _miniapp_rollback_candidates():
    install = Path(os.environ.get("CIANET_INSTALL_DIR") or _PROJECT_DIR)
    vdir = install / "versions"
    out = []
    if vdir.is_dir():
        for pat, kind in (("main.py.pre-*", "بکاپ"),
                          ("v*.py", "نسخه قدیمی")):
            for f in sorted(vdir.glob(pat), reverse=True):
                if f.is_file() and not f.name.endswith(".commit"):
                    out.append({"name": f.name, "kind": kind,
                                "size": f.stat().st_size})
        stable = vdir / "stable"
        if stable.is_dir():
            for f in sorted(stable.glob("*.py"), reverse=True):
                if f.is_file():
                    out.append({"name": "stable/" + f.name,
                                "kind": "stable",
                                "size": f.stat().st_size})
    return install, vdir, out[:40]


async def _miniapp_rollback_apply(name: str, actor: int):
    """Bot _owner_rollback_go parity: traversal guard, .commit sidecar
    git checkout of the whole tree, legacy AST-checked main.py copy,
    pre-rollback backup, mark_rolled_back, honest restart report."""
    import ast as _ast
    import subprocess as _sp
    install, vdir, _cands = _miniapp_rollback_candidates()
    main_py = install / "main.py"
    stable_ok = False
    if name.startswith("stable/") and name.count("/") == 1:
        sub = name[len("stable/"):]
        stable_ok = bool(sub) and "\\" not in sub \
            and sub not in (".", "..")
    if not name or name in (".", "..") or name.endswith(".commit") \
            or (("/" in name or "\\" in name) and not stable_ok):
        raise HTTPException(400, "نام نسخه نامعتبر است")
    src = vdir / name
    if not src.is_file():
        src = vdir / "stable" / name
    try:
        resolved, vres = src.resolve(), vdir.resolve()
        inside = resolved != vres and vres in resolved.parents
    except Exception:
        inside = False
    if not src.is_file() or not inside:
        raise HTTPException(404, "نسخه پیدا نشد")
    if not main_py.is_file():
        raise HTTPException(400, "main.py در مسیر نصب پیدا نشد")
    vdir.mkdir(parents=True, exist_ok=True)
    backup_name = "main.py.pre-rollback.%d" % int(time.time())
    backup_path = vdir / backup_name
    sidecar = vdir / (name + ".commit")
    used_git = False
    if sidecar.is_file():
        commit = sidecar.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9a-f]{7,40}", commit or ""):
            raise HTTPException(
                400, "سایدکار کامیت این نسخه خراب است — rollback ممکن نیست")
        shutil.copy2(main_py, backup_path)
        cur = await asyncio.to_thread(
            _sp.run, ["git", "rev-parse", "HEAD"], cwd=str(install),
            capture_output=True, text=True, timeout=5)
        if cur.returncode == 0 and cur.stdout.strip():
            try:
                (vdir / (backup_name + ".commit")).write_text(
                    cur.stdout.strip(), encoding="utf-8")
            except Exception:
                pass
        co = await asyncio.to_thread(
            _sp.run, ["git", "checkout", commit, "--", "."],
            cwd=str(install), capture_output=True, text=True, timeout=30)
        if co.returncode != 0:
            raise HTTPException(
                400, "بازیابی نسخه با گیت ناموفق بود: "
                     + (co.stderr or "")[:200])
        used_git = True
        for root, dirs, _files in os.walk(install):
            if "__pycache__" in dirs:
                dirs.remove("__pycache__")
                shutil.rmtree(os.path.join(root, "__pycache__"),
                              ignore_errors=True)
    else:
        try:
            _ast.parse(src.read_text(encoding="utf-8"))
        except Exception as e:
            raise HTTPException(
                400, "فایل نسخه انتخابی معتبر نیست: %s" % e)
        shutil.copy2(main_py, backup_path)
        try:
            shutil.copy2(src, main_py)
        except Exception as e:
            try:
                shutil.copy2(backup_path, main_py)
            except Exception:
                pass
            raise HTTPException(
                400, "جایگزینی ناموفق بود و main.py برگردانده شد: %s" % e)
    try:
        import cianet_updater as _upd
        _upd.mark_rolled_back()
    except Exception:
        pass
    # Restart: selfbot + panel services. Report honestly — the file
    # rollback already happened even if systemctl is unavailable.
    restart = {"attempted": True, "ok": False, "message": ""}
    services = []
    env_svc = os.environ.get("CIANET_SERVICE_NAME", "").strip()
    if env_svc:
        services.append(env_svc)
    for cand in ("selfbot", "cianet-panel", "cianet"):
        if cand not in services:
            services.append(cand)
    restarted = []
    for svc in services:
        done = False
        for cmd in (["sudo", "-n", "systemctl", "restart", svc],
                    ["systemctl", "restart", svc]):
            try:
                r = await asyncio.to_thread(
                    _sp.run, cmd, capture_output=True, text=True,
                    timeout=20)
                if r.returncode == 0:
                    done = True
                    break
            except Exception:
                continue
        if done:
            restarted.append(svc)
            if svc in ("selfbot", "cianet") and env_svc:
                break
    restart["ok"] = bool(restarted)
    restart["services"] = restarted
    restart["message"] = (
        "سرویس‌ها ری‌استارت شدند: " + "، ".join(restarted)
        if restarted else
        "فایل‌ها برگشتند ولی ری‌استارت خودکار انجام نشد — دستی اجرا کن: "
        "sudo systemctl restart selfbot cianet-panel")
    _main().log_action(actor, "version_rollback",
                       f"name={name} git={used_git} miniapp")
    return {"ok": True, "backup_name": backup_name,
            "used_git": used_git, "restart": restart,
            "message": "Rollback انجام شد. " + restart["message"]}


# ─── Group-subscription purchase ──────────────────────────────────

def _group_sub_gate(m, ctx, uid):
    """Same gate as bot _group_sub_gate_ok."""
    if not m.group_sub_enabled():
        return "خرید اشتراک گروهی توسط مدیریت غیرفعال شده است"
    role = str(ctx.get("role") or "").upper()
    if role in (m.ROLE_OWNER, m.ROLE_ADMIN) or ctx.get("is_admin"):
        return "اشتراک گروهی برای مالک/ادمین نیست"
    sub = m.get_active_subscription(uid)
    if sub and sub.get("status") == "active":
        return "اشتراک فعال داری — اشتراک گروهی برای کاربر بدون اشتراک است"
    return ""


@app.get("/api/miniapp/group-sub")
async def miniapp_group_sub(request: Request):
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"]); cp = _crypto()
    discount = int(m.group_sub_discount_percent())
    plans = []
    for row in m.list_pricing():
        name = row.get("plan") or ""
        if m.is_group_plan(name) or name == m.DEDICATED_BOT_PLAN:
            continue
        totals = {}
        for seats in m.GROUP_SEATS_CHOICES:
            total = int(round(int(row["price_toman"]) * seats
                              * (100 - discount) / 100 / 1000.0)) * 1000
            totals[str(seats)] = max(1000, total)
        plans.append({"plan": name,
                      "price_toman": int(row["price_toman"]),
                      "duration_days": int(row["duration_days"]),
                      "totals": totals})
    reason = _group_sub_gate(m, ctx, uid)
    return {"ok": True, "enabled": bool(m.group_sub_enabled()),
            "eligible": not reason, "reason": reason,
            "discount_percent": discount,
            "seats": list(m.GROUP_SEATS_CHOICES), "plans": plans,
            "wallets": cp.list_wallets(_miniapp_db_path(),
                                       only_enabled=True),
            "networks": list(cp.NETWORKS),
            "network_labels": cp.NETWORK_LABELS_FA}


class MiniappGroupSubInvoiceRequest(BaseModel):
    base_plan: str = ""
    seats: int = 2
    network: str = ""


@app.post("/api/miniapp/group-sub/invoice")
async def miniapp_group_sub_invoice(req: MiniappGroupSubInvoiceRequest,
                                    request: Request):
    """Group plan registration + order + crypto invoice (bot parity).
    After payment maybe_fulfill_group_order issues member licenses."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"]); cp = _crypto()
    reason = _group_sub_gate(m, ctx, uid)
    if reason:
        raise HTTPException(403, reason)
    if int(req.seats) not in tuple(m.GROUP_SEATS_CHOICES):
        raise HTTPException(400, "تعداد نفرات نامعتبر است")
    base = None
    for row in m.list_pricing():
        if row.get("plan") == req.base_plan \
                and not m.is_group_plan(row["plan"]) \
                and row["plan"] != m.DEDICATED_BOT_PLAN:
            base = row
            break
    if not base:
        raise HTTPException(400, "پلن پایه نامعتبر است")
    group = m.register_group_plan(base, int(req.seats))
    base_usdt = await _miniapp_plan_base_usdt(
        group["plan"], int(group["price_toman"]))
    order = m.create_order(uid, group["plan"],
                           int(group["price_toman"]), base_usdt)
    if not isinstance(order, dict) or "id" not in order:
        raise HTTPException(400, "ساخت سفارش انجام نشد")
    try:
        salt = float(order.get("amount_salt") or 0)
    except (TypeError, ValueError):
        salt = 0.0
    order_base = max(0.0, float(order.get("amount_usdt") or base_usdt)
                     - salt)
    try:
        inv = cp.create_invoice(
            _miniapp_db_path(), uid, group["plan"], req.network,
            order_base, duration_days=int(group["duration_days"]),
            order_id=order["id"])
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "invoice": inv, "group_plan": group,
            "order_no": order.get("order_no")}


# ─── User's own dedicated bot ─────────────────────────────────────

def _my_dedicated_bots(m, uid):
    return [b for b in m.list_dedicated_bots(limit=200)
            if int(b.get("owner_id") or 0) == uid
            or int(b.get("reseller_id") or 0) == uid]


@app.get("/api/miniapp/dedicated-bot")
async def miniapp_dedicated_bot(request: Request):
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"]); cp = _crypto()
    try:
        m.reap_dedicated_children()
    except Exception:
        pass
    bots = [_miniapp_bot_public(b) for b in _my_dedicated_bots(m, uid)]
    return {"ok": True, "bots": bots,
            "price_toman": int(m.dedicated_bot_price()),
            "days": int(m.get_setting("dedicated_bot_days", "30") or 30),
            "wallets": cp.list_wallets(_miniapp_db_path(),
                                       only_enabled=True),
            "networks": list(cp.NETWORKS),
            "network_labels": cp.NETWORK_LABELS_FA}


class MiniappDedicatedCreateRequest(BaseModel):
    token: str = ""
    owner_id: int = 0
    network: str = ""


@app.post("/api/miniapp/dedicated-bot")
async def miniapp_dedicated_bot_create(req: MiniappDedicatedCreateRequest,
                                       request: Request):
    """Create own dedicated-bot request + crypto invoice (bot wizard
    parity). Token is live-validated with Telegram getMe, stored only
    in the dedicated_bots row (as the bot does), never returned/logged.
    Activation happens on payment via the existing post-paid flow."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"]); cp = _crypto()
    token = (req.token or "").strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{30,}", token):
        raise HTTPException(
            400, "قالب توکن ربات درست نیست — توکن BotFather را بفرست")
    owner_id = int(req.owner_id or 0) or uid
    me = await asyncio.to_thread(_bot_api_call, token, "getMe", {})
    if not me:
        raise HTTPException(
            400, "توکن ربات معتبر نیست یا تلگرام آن را تایید نکرد")
    bot_id = m.create_dedicated_bot(uid, owner_id, token)
    price = int(m.dedicated_bot_price())
    base_usdt = await _miniapp_plan_base_usdt(m.DEDICATED_BOT_PLAN, price)
    order = m.create_order(uid, m.DEDICATED_BOT_PLAN, price, base_usdt)
    if not isinstance(order, dict) or "id" not in order:
        raise HTTPException(
            400, "درخواست ربات ثبت شد ولی ساخت سفارش انجام نشد — "
                 "با پشتیبانی در تماس باش")
    try:
        salt = float(order.get("amount_salt") or 0)
    except (TypeError, ValueError):
        salt = 0.0
    order_base = max(0.0, float(order.get("amount_usdt") or base_usdt)
                     - salt)
    try:
        inv = cp.create_invoice(
            _miniapp_db_path(), uid, m.DEDICATED_BOT_PLAN, req.network,
            order_base,
            duration_days=int(m.get_setting("dedicated_bot_days", "30")
                              or 30),
            order_id=order["id"])
    except Exception as e:
        raise HTTPException(400, str(e))
    m.log_action(uid, "dedicated_bot_requested",
                 f"bot#{bot_id} owner={owner_id} miniapp")
    return {"ok": True,
            "bot": _miniapp_bot_public(m.get_dedicated_bot(bot_id)),
            "bot_username": me.get("username"),
            "invoice": inv, "order_no": order.get("order_no")}


class MiniappDedicatedActionRequest(BaseModel):
    action: str = ""          # toggle | health
    confirm: bool = False


@app.post("/api/miniapp/dedicated-bot/{bot_id}/action")
async def miniapp_dedicated_bot_action(
        bot_id: int, req: MiniappDedicatedActionRequest,
        request: Request):
    """Own-bot toggle/health only. Extend/revoke/delete stay admin
    (bot parity — no free renewal path exists in the bot either)."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"])
    b = m.get_dedicated_bot(bot_id)
    if not b or (int(b.get("owner_id") or 0) != uid
                 and int(b.get("reseller_id") or 0) != uid):
        raise HTTPException(404, "ربات اختصاصی تو پیدا نشد")
    action = (req.action or "").strip().lower()
    if action == "health":
        return {"ok": True, "bot": _miniapp_bot_public(b)}
    if action != "toggle":
        raise HTTPException(400, "اقدام نامعتبر است")
    if not req.confirm:
        raise HTTPException(400, "برای روشن/خاموش کردن تایید لازم است")
    pid = b.get("pid") or 0
    try:
        alive = bool(m._dedicated_bot_process_alive(pid)) if pid else False
    except Exception:
        alive = False
    if b["status"] == "active" and alive:
        await m._stop_process_by_pid(pid)
        m.update_dedicated_bot_status(bot_id, "stopped")
    elif b["status"] in ("stopped", "active"):
        bot_dir = await asyncio.to_thread(
            m._spawn_dedicated_bot, bot_id, b["owner_id"], b["token"])
        new_pid = m._read_pidfile(bot_dir)
        m.update_dedicated_bot_status(bot_id, "active",
                                      bot_dir=bot_dir, pid=new_pid)
    else:
        raise HTTPException(
            400, "این ربات در وضعیت «%s» است و روشن نمی‌شود — "
                 "اول پرداخت/فعال‌سازی را کامل کن" % b["status"])
    m.log_action(uid, "dedicated_bot_toggle_own",
                 f"bot#{bot_id} miniapp")
    return {"ok": True,
            "bot": _miniapp_bot_public(m.get_dedicated_bot(bot_id))}


# ─── Reseller dashboard ───────────────────────────────────────────

def _reseller_gate(m, ctx):
    role = str(ctx.get("role") or "").upper()
    if role in (m.ROLE_RESELLER, m.ROLE_OWNER, m.ROLE_ADMIN) \
            or ctx.get("is_admin"):
        return role
    raise HTTPException(403, "داشبورد نمایندگی فقط برای نماینده‌هاست")


@app.get("/api/miniapp/reseller-dashboard")
async def miniapp_reseller_dashboard(request: Request):
    """Customers + subscription status + own licenses (bot dashboard
    parity). Customers are strictly list_users_for_reseller(uid)."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"])
    role = _reseller_gate(m, ctx)
    customers = []
    active = 0
    for u in m.list_users_for_reseller(uid):
        cuid = int(u["user_id"])
        sub = m.get_active_subscription(cuid)
        is_active = bool(sub and sub.get("status") == "active")
        active += 1 if is_active else 0
        customers.append({
            "user_id": cuid, "username": u.get("username"),
            "first_name": u.get("first_name"),
            "created_at": u.get("created_at"),
            "subscription_active": is_active,
            "expire_date": (sub or {}).get("expire_date"),
            "plan": (sub or {}).get("plan")})
    licenses = m.list_licenses(50, created_by=uid)
    return {"ok": True, "role": role, "customers": customers,
            "customers_count": len(customers),
            "active_subscriptions": active,
            "licenses": licenses}


class MiniappResellerLicenseRequest(BaseModel):
    duration_days: int = 30
    max_uses: int = 1
    count: int = 1
    confirm: bool = False


@app.post("/api/miniapp/reseller-dashboard/licenses")
async def miniapp_reseller_license_create(
        req: MiniappResellerLicenseRequest, request: Request):
    """License creation through the core matrix — reseller gets
    account licenses only (forced here and re-checked in core)."""
    ctx = _miniapp_auth(request)
    m = _main(); uid = int(ctx["user_id"])
    _reseller_gate(m, ctx)
    if not req.confirm:
        raise HTTPException(400, "برای ساخت لایسنس تایید لازم است")
    days = int(req.duration_days or 0)
    uses = int(req.max_uses or 1)
    count = max(1, min(50, int(req.count or 1)))
    if days <= 0 or days > 3650:
        raise HTTPException(400, "مدت لایسنس (روز) نامعتبر است")
    if uses < 1 or uses > 1000:
        raise HTTPException(400, "تعداد استفاده نامعتبر است")
    if count == 1:
        out = m.create_license(m.LICENSE_TYPE_ACCOUNT, days, uid,
                               max_uses=uses)
        if not out or out.get("error"):
            raise HTTPException(
                403, "ساخت لایسنس مجاز نیست (%s)"
                     % (out or {}).get("error", "نامشخص"))
        created = [out]
    else:
        out = m.create_license_batch(m.LICENSE_TYPE_ACCOUNT, days, uid,
                                     count, max_uses=uses)
        if not out or out.get("error"):
            raise HTTPException(
                403, "ساخت لایسنس مجاز نیست (%s)"
                     % (out or {}).get("error", "نامشخص"))
        created = out.get("licenses") or []
    return {"ok": True, "created": created,
            "licenses": m.list_licenses(50, created_by=uid)}



@app.get("/{_path:path}")
async def unknown_path_redirect(_path: str):
    # هر مسیر ناشناخته‌ی مرورگری به مینی‌اپ می‌رود.
    if _path.startswith("api/"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    return _miniapp_redirect()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "web_panel:app",
        host="127.0.0.1",
        port=8000,
        log_level="info",
        reload=False,
    )
