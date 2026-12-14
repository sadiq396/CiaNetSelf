"""
web_panel.py — CiaNet Self Web Panel Backend (FastAPI)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Backend API برای پنل وبِ CiaNet Self. از main.py توابع utility رو import می‌کنه
(load_config, save_config, get_user, list_users, get_active_subscription, ...)
و یه API REST روی port 8000 فراهم می‌کنه.

نقاط پایانی (Endpoints):
  POST   /api/auth/login          — ورود با username/password
  POST   /api/auth/logout         — خروج
  GET    /api/auth/me             — کاربر فعلی

  GET    /api/dashboard           — آمار کلی
  GET    /api/users               — لیست کاربران (با فیلتر/صفحه‌بندی)
  GET    /api/users/{id}          — جزئیات یک کاربر
  PATCH  /api/users/{id}          — ویرایش کاربر (role, reseller_id, ...)
  DELETE /api/users/{id}          — حذف کامل کاربر
  POST   /api/users/{id}/extend   — تمدید اشتراک

  GET    /api/accounts            — لیست سلف‌بات‌ها (همه)
  GET    /api/accounts/{tag}       — جزئیات یک سلف‌بات
  POST   /api/accounts/{tag}/enable
  POST   /api/accounts/{tag}/disable
  DELETE /api/accounts/{tag}       — حذف
  PATCH  /api/accounts/{tag}/proxy — تنظیم پروکسی

  GET    /api/finance/payments    — لیست پرداخت‌ها
  POST   /api/finance/payments/{id}/approve
  POST   /api/finance/payments/{id}/reject
  GET    /api/finance/stats       — MRR / revenue chart

  GET    /api/tickets             — لیست تیکت‌ها
  GET    /api/tickets/{id}        — جزئیات + تاریخچه
  POST   /api/tickets/{id}/reply  — پاسخ

  GET    /api/audit-log           — جدول logs (با فیلتر)
  GET    /api/version             — اطلاعات نسخه
  POST   /api/version/apply-update
  GET    /api/version/rollback-list
  POST   /api/version/rollback

  GET    /api/settings            — تنظیمات سیستم
  PATCH  /api/settings            — ویرایش

  GET    /api/tools/api-creds     — همه‌ی api_id/api_hash ها
  POST   /api/tools/api-creds     — افزودن api_id/hash جدید
  POST   /api/tools/api-creds/rotate — rotate api_id روی همه‌ی اکانت‌ها

Auth:
  همه‌ی endpoint‌ها نیاز به session cookie دارن. ورود با
  PANEL_ADMIN_USER / PANEL_ADMIN_PASS_HASH env var‌ها.
  password hash با bcrypt (passlib) hash می‌شه.

CORS:
  برای localhost:3000 (Next.js dev) و production domain فعال است.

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
PANEL_ADMIN_USER = os.environ.get("PANEL_ADMIN_USER", "Admin").strip()
# bcrypt hash. برای تولید: python3 -c "from passlib.hash import bcrypt; print(bcrypt.hash('secret'))"
# در صورت تنظیم‌نبودن، خطا در startup لاگ می‌شه ولی پنل همچنان بالا میاد
# (با empty-hash می‌شه لاگین به‌صورت disabled).
PANEL_ADMIN_PASS_HASH = os.environ.get("PANEL_ADMIN_PASS_HASH", "").strip()
# v2.12.31 (DEBUG-1 LOW-3): SESSION_SECRET قبلاً dead code بود — تعریف
# می‌شد ولی هیچ‌جا استفاده نمی‌شد (cookie‌ها opaque token، نه signed).
# حالا: اگر در آینده‌ی دور cookie signing خواستیم، موجود است ولی
# warning نمی‌دهد (به‌جای رها کردن dead code misleading).
# با docstring روشن که در حال حاضر استفاده نمی‌شود.
SESSION_SECRET = os.environ.get("PANEL_SESSION_SECRET", "") or secrets.token_hex(32)
# NOTE: SESSION_SECRET is reserved for future cookie signing. As of v2.12.31,
# cookie auth uses opaque tokens stored in _sessions dict (server-side), so
# SESSION_SECRET is NOT used — but reserved for HMAC-signed cookies in future.
SESSION_TTL_SEC = 8 * 3600  # 8 hours
# v2.23.6 (AUDIT-43 43-d#11): Secure cookie با env قابل تنظیم — قبلاً
# hardcoded True با کامنتِ خلافش («در production روی True»)؛ دیپلویِ
# HTTP-only بدونِ TLS-terminator اصلاً نمی‌توانست لاگین کند (مرورگر
# کوکیِ Secure را روی http خاموش می‌اندازد).
_COOKIE_SECURE = os.environ.get("PANEL_COOKIE_SECURE", "1").strip() != "0"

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


# ─── Session store (in-memory) ───────────────────────────────────────
# در production به‌تر است در Redis ذخیره بشه ولی برای single-instance اون
# پنل کافیه. در صورت restart، session‌ها expire می‌شن (کاربر دوباره login کنه).
_sessions: Dict[str, float] = {}  # token -> created_at

# v2.13.0 (DEBUG-2 CSRF): per-session CSRF tokens for double-submit cookie pattern.
# جلسات جدید (بعد از پچ) هم در _sessions و هم در این dict هستند. legacy
# session‌ها (قبل از پچ) فقط در _sessions هستند — v2.14.2 (BUG-11w/§13.3):
# require_csrf برایشان 403 برمی‌گرداند (چون cianet_csrf_token cookie ندارند).
_sessions_with_csrf: Dict[str, dict] = {}  # token -> {"created_at": float, "csrf": str}


def _create_session() -> str:
    # v2.23.5 (AUDIT-43 43-d#4): session همیشه با CSRF ساخته می‌شود — قبلاً
    # فقط در _sessions می‌نوشت و auth_login جداگانه در _sessions_with_csrf
    # می‌گذاشت؛ هر فراخوانِ آیندهٔ _create_session بدونِ آن بخشِ دوم، شاخهٔ
    # legacy را «مسلح» می‌کرد (توکن معتبر بدونِ csrf → str(None) با هدرِ
    # literal «None» پاس می‌شد). حالا هر دو store اتمیک پر می‌شوند.
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    _sessions[token] = time.time()
    _sessions_with_csrf[token] = {"created_at": time.time(), "csrf": csrf_token}
    return token


def _valid_session(request: Request) -> bool:
    token = request.cookies.get("cianet_panel_session")
    if not token:
        return False
    created = _sessions.get(token)
    if not created:
        return False
    if time.time() - created > SESSION_TTL_SEC:
        _sessions.pop(token, None)
        return False
    return True


def _valid_session_with_csrf(request: Request) -> tuple:
    """Returns (valid: bool, csrf_token: str or None).

    v2.13.0 (DEBUG-2 CSRF): برای state-changing endpoints که نیاز به CSRF
    validation دارند. هم در _sessions_with_csrf (جلسات جدید با CSRF) و هم
    در _sessions (legacy session‌های بدون CSRF) رو چک می‌کنه تا backward-compat
    حفظ بشه. اگه session جدید بود، csrf token ذخیره‌شده برمی‌گرده. اگه legacy
    بود، None برمی‌گرده و require_csrf با 403 رد می‌کنه (§13.3 — v2.14.2).
    """
    token = request.cookies.get("cianet_panel_session")
    if not token:
        return False, None
    # Check CSRF-enabled session store first (new sessions after patch)
    sess = _sessions_with_csrf.get(token)
    if sess:
        if time.time() - sess["created_at"] > SESSION_TTL_SEC:
            _sessions_with_csrf.pop(token, None)
            _sessions.pop(token, None)
            return False, None
        return True, sess.get("csrf")
    # v2.23.5 (AUDIT-43 43-d#4): شاخهٔ legacy حذف شد — قبلاً توکنِ فقط-در
    # _sessions به‌صورتِ (True, None) قبول می‌شد و require_csrf با هدرِ
    # literal «None» + هر cookie ای عبور می‌کرد (fail-open اثبات‌شدهٔ ممیزی؛
    # امروز غیرقابل‌دسترس چون auth_login هر دو store را می‌نویسد ولی
    # یک caller آیندهٔ _create_session کافی بود). حالا چنین توکنی
    # fail-closed رد می‌شود: هر session معتبر باید csrf داشته باشد.
    _sessions.pop(token, None)  # بقایای legacy — پاک و رد
    return False, None


def _invalidate_session(request: Request) -> None:
    token = request.cookies.get("cianet_panel_session")
    if token:
        _sessions.pop(token, None)
        # v2.13.0 (DEBUG-2 CSRF): also drop the CSRF-enabled session entry
        _sessions_with_csrf.pop(token, None)


# ─── License-based user auth (separate from admin) ─────────────
# برای GitHub Pages site: کاربر با کد لایسنس لاگین می‌کنه (نه یوزر/پسورد).
# این session جداست از admin session تا تداخل نداشته باشند.
_user_sessions: Dict[str, dict] = {}  # token -> {user_id, created_at}
USER_SESSION_TTL_SEC = 24 * 3600  # 24 hours

def _create_user_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    _user_sessions[token] = {"user_id": user_id, "created_at": time.time()}
    return token


def _get_user_id_from_session(request: Request) -> Optional[int]:
    token = request.cookies.get("cianet_user_session")
    if not token:
        return None
    s = _user_sessions.get(token)
    if not s or time.time() - s["created_at"] > USER_SESSION_TTL_SEC:
        return None
    uid = s["user_id"]
    # v2.23.5 (AUDIT-43 43-d#7): بلاک‌شدنِ کاربر در طولِ session بلافاصله
    # اعمال می‌شود — قبلاً is_blocked فقط موقعِ لاگین چک می‌شد و کاربرِ
    # بلاک‌شده تا ۲۴ ساعت (TTL) به پنلِ کاربری (کیف پول/پرداخت/سشنِ زنده)
    # دسترسی داشت. این یک SELECT ارزان روی PK است (core.is_user_blocked).
    try:
        from cianet.core import is_user_blocked
        if is_user_blocked(uid):
            _user_sessions.pop(token, None)
            return None
    except Exception:
        pass  # خطای لحظه‌ای DB نباید session را بیاندازد (fail-open نرم)
    return uid

def _invalidate_user_session(request: Request) -> None:
    token = request.cookies.get("cianet_user_session")
    if token:
        _user_sessions.pop(token, None)

def require_user_auth(request: Request) -> int:
    """Returns user_id if authenticated, else raises 401."""
    uid = _get_user_id_from_session(request)
    if uid is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized — user login required",
        )
    return uid


# v2.14.2 (BUG-11w / §13.2): CSRF برای session کاربر — الگوی double-submit
# مثل require_csrf ادمین، ولی برای cianet_user_session و cookieی
# cianet_user_csrf_token (نام cookie با فرانت‌اند هماهنگ شده — تغییر نده).
# - فقط POST/PATCH/DELETEهای /api/user/* (به‌جز login/logout) این dependency
#   را دارند؛ GETها طبق §13.2 CSRF ندارند.
# - token هنگام لاگین موفق در _user_sessions[token]["csrf"] ذخیره می‌شود
#   و به‌عنوان cookie غیر-HttpOnly ست می‌شود تا JS در X-CSRF-Token بفرستد.
def require_user_csrf(request: Request, x_csrf_token: Optional[str] = _Header(None)):
    """Returns True اگر user session + CSRF double-submit معتبر باشد.

    Semantics (§13.3):
      - session معتبر نیست → 401
      - session هست ولی cookieی cianet_user_csrf_token نیست → 403 (force re-login)
      - cookie هست ولی header X-CSRF-Token مفقود/نامعتبر → 403
    """
    uid = _get_user_id_from_session(request)
    if uid is None:
        # هیچ session معتبری نیست → 401 (§13.3)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized — user login required",
        )
    token = request.cookies.get("cianet_user_session")
    expected_csrf = (_user_sessions.get(token) or {}).get("csrf")
    csrf_cookie = request.cookies.get("cianet_user_csrf_token")
    if not csrf_cookie or not expected_csrf:
        # session هست ولی CSRF cookie نیست → 403 (force re-login) (§13.3)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing — refresh the page",
        )
    # v2.14.2 (P2-10 / §20.11): مقایسه‌ی توکن CSRF هم constant-time باشد.
    if not x_csrf_token or not hmac.compare_digest(str(x_csrf_token), str(expected_csrf)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token invalid — refresh the page",
        )
    return True


def require_auth(request: Request):
    if not _valid_session(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized — login required",
        )


# v2.13.0 (DEBUG-2 CSRF): double-submit cookie CSRF protection.
# - یک CSRF token به‌عنوان cookie (httponly=False تا JS بخواند) set می‌شه.
# - همان token در سرور در _sessions_with_csrf ذخیره می‌شه.
# - state-changing endpoints (POST/PATCH/DELETE) باید X-CSRF-Token header
#   ارسال کنند که باید با cookie match کنه.
# - GET endpoints نیازی به CSRF ندارن (طبق spec).
# - v2.14.2 (BUG-11w / §13.3): session cookie هست ولی CSRF cookie نیست →
#   403 (force re-login). legacy bypass (عبور بدون چک CSRF) حذف شد.
def require_csrf(request: Request, x_csrf_token: Optional[str] = _Header(None)):
    valid, expected_csrf = _valid_session_with_csrf(request)
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized — login required",
        )
    # v2.14.2 (BUG-11w / §13.3 + §20.16): اگه cianet_csrf_token cookie
    # وجود نداره (legacy session قبل از پچ)، 403 برگردون (force re-login).
    # قبلاً fail-open bypass بود که با policy «require_csrf no bypass»
    # (v2.14.0 changelog) ناسازگار بود.
    csrf_cookie = request.cookies.get("cianet_csrf_token")
    if not csrf_cookie:
        # Session cookie هست ولی CSRF cookie نیست → 403 (force re-login)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing — refresh the page",
        )
    # v2.14.2 (P2-10 / §20.11): مقایسه‌ی توکن CSRF هم constant-time باشد.
    if not x_csrf_token or not hmac.compare_digest(str(x_csrf_token), str(expected_csrf)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token invalid — refresh the page",
        )
    return True


def _persist_rate_limit_db(key: str, now_ts: float, window_sec: float = 900.0) -> int:
    try:
        m = _main()
        with m._conn_immediate() as c:
            c.execute("CREATE TABLE IF NOT EXISTS login_rate_limits (k TEXT, ts REAL)")
            c.execute("DELETE FROM login_rate_limits WHERE ts < ?", (now_ts - window_sec,))
            c.execute("INSERT INTO login_rate_limits (k, ts) VALUES (?, ?)", (key, now_ts))
            return int(c.execute("SELECT COUNT(*) FROM login_rate_limits WHERE k = ?", (key,)).fetchone()[0])
    except Exception:
        return 0


def _count_rate_limit_db(key: str, now_ts: float, window_sec: float = 300.0) -> int:
    """F-03: شمارش فقط-خواندنی شکست‌های لاگین در DB (بدون INSERT) — برای
    چکِ آغاز تلاش، تا ثبتِ هر تلاش موفق/ناموفق در DB نیفتد."""
    try:
        m = _main()
        with m._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS login_rate_limits (k TEXT, ts REAL)")
            return int(c.execute(
                "SELECT COUNT(*) FROM login_rate_limits WHERE k = ? AND ts > ?",
                (key, now_ts - window_sec),
            ).fetchone()[0])
    except Exception:
        return 0


# ─── Password verification (bcrypt) ──────────────────────────────────
def _verify_password(plain: str, hashed: str) -> bool:
    """
    Verify password against hash. Supports:
      - bcrypt (default): $2b$... hash format from passlib
      - sha256 fallback: "sha256:hexdigest" format from install_panel.sh
        when passlib/bcrypt C extension fails to install
    """
    if not hashed:
        return False
    if hashed.startswith("sha256:"):
        return False
    # default: bcrypt
    try:
        from passlib.hash import bcrypt
        return bcrypt.verify(plain, hashed)
    except Exception:
        return False


# ─── Pydantic models ──────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class UserUpdate(BaseModel):
    role: Optional[str] = None
    reseller_id: Optional[int] = None
    reseller_max_users: Optional[int] = None
    is_active: Optional[bool] = None


class ExtendRequest(BaseModel):
    days: int
    plan: Optional[str] = None


class ProxyUpdate(BaseModel):
    proxy_type: Optional[str] = None  # "socks5" | "http" | "mtproto" | None
    proxy_host: Optional[str] = None
    proxy_port: Optional[int] = None
    proxy_user: Optional[str] = None
    proxy_pass: Optional[str] = None
    # برای mtproto:
    proxy_secret: Optional[str] = None


class ApiCredAdd(BaseModel):
    api_id: int
    api_hash: str
    label: Optional[str] = None


class TicketReply(BaseModel):
    text: str


class SettingsUpdate(BaseModel):
    maintenance_mode: Optional[bool] = None
    channel_username: Optional[str] = None
    wallet_address_usdt: Optional[str] = None
    min_commit_hash: Optional[str] = None


# ─── v2.8.0: License auth + wallet request models ─────────────
class LicenseLoginRequest(BaseModel):
    license_code: str

class WalletCreditRequest(BaseModel):
    amount: int
    reason: Optional[str] = ""

class WalletDebitRequest(BaseModel):
    amount: int
    reason: Optional[str] = ""

class WalletPayRequest(BaseModel):
    amount: int
    ref: Optional[str] = ""


# ─── FastAPI app ─────────────────────────────────────────────────────
app = FastAPI(
    title="CiaNet Self Web Panel API",
    description="Backend REST API for the CiaNet Self selfbot management panel",
    version="1.1.0",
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
    print(f"🌐 CiaNet Self Web Panel API on http://127.0.0.1:8000", flush=True)
    print(f"   PANEL_ADMIN_USER={PANEL_ADMIN_USER!r}", flush=True)
    if not PANEL_ADMIN_PASS_HASH:
        print("   ⚠️  PANEL_ADMIN_PASS_HASH not set — login disabled!", flush=True)
        print("   Run: python3 -c \"from passlib.hash import bcrypt; print(bcrypt.hash('yourpass'))\"",
              flush=True)
    elif PANEL_ADMIN_PASS_HASH.startswith("sha256:"):
        # F-02: هش sha256 دیگر پشتیبانی نمی‌شود — بدون این هشدار، ادمینِ
        # نصب‌های قدیمی بی‌پیام از لاگین رد می‌شد.
        print("   ⛔ PANEL_ADMIN_PASS_HASH از نوع sha256 است و دیگر پشتیبانی نمی‌شود!", flush=True)
        print("   پسورد پنل را با bcrypt بازتولید کنید (install_panel.sh جدید) و در env جایگزین کنید.", flush=True)
    print(f"   CORS origins: {ALLOWED_ORIGINS}", flush=True)
    print(f"   Data dir: {DATA_DIR}", flush=True)
    # Price-alert checker (Mini App market): every 3 minutes compare
    # open alerts with the cached market snapshot and notify the user
    # through the main bot. Fully guarded — a failure here must never
    # affect the panel.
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


def _check_login_rate_limit(ip: str, bucket: str = "login") -> tuple:
    """F-03: شمارش شکست‌های لاگین (در-memory + DB-persisted).

    v2.23.6 (AUDIT-43 43-d#12): bucket جدا برای ادمین و کاربر — قبلاً هر دو
    از یک کلید «login:{ip}» استفاده می‌کردند: ۵ شکستِ لاگینِ کاربرِ عادی
    (لایسنس) از یک NAT/اداره، لاگینِ ادمینِ همان IP را هم ۱۵ دقیقه قفل
    می‌کرد (cross-user lockout).
    """
    now = time.time()
    _key = f"{bucket}:{ip}"  # v2.23.6: کلیدِ ترکیبی — حافظهٔ درون‌بازی هم
    #                          bucket-aware است (نه فقط DB)، وگرنه ۵ شکستِ
    #                          کاربر همان IP باز هم ادمین را می‌بست.
    # Check if blocked
    block_until = _login_blocks.get(_key)
    if block_until and now < block_until:
        return False, int(block_until - now)
    if block_until and now >= block_until:
        _login_blocks.pop(_key, None)
        _login_failures.pop(_key, None)
    # Check recent failures
    failures = _login_failures.get(_key, [])
    failures = [t for t in failures if now - t < _LOGIN_FAIL_WINDOW]
    _login_failures[_key] = failures
    if len(failures) >= _LOGIN_FAIL_THRESHOLD:
        _login_blocks[_key] = now + _LOGIN_BLOCK_DURATION
        return False, _LOGIN_BLOCK_DURATION
    # F-03: شمارش DB-persisted — ری‌استارت پنل شمارنده‌های brute-force را
    # صفر نمی‌کند؛ در-memory و DB با هم (max) ارزیابی می‌شوند.
    db_n = _count_rate_limit_db(f"{bucket}:{ip}", now, window_sec=_LOGIN_FAIL_WINDOW)
    if db_n >= _LOGIN_FAIL_THRESHOLD:
        _login_blocks[_key] = now + _LOGIN_BLOCK_DURATION
        return False, _LOGIN_BLOCK_DURATION
    return True, 0


def _record_login_failure(ip: str, bucket: str = "login"):
    now = time.time()
    _key = f"{bucket}:{ip}"
    failures = _login_failures.get(_key, [])
    failures.append(now)
    _login_failures[_key] = failures
    # F-03: ثبت پایدار شکست در DB (پنجرهٔ همان _LOGIN_FAIL_WINDOW)
    try:
        _persist_rate_limit_db(f"{bucket}:{ip}", now, window_sec=_LOGIN_FAIL_WINDOW)
    except Exception:
        pass


# v2.14.2 (BUG-27w): session storeها + login-failure dictها قبلاً هیچ‌وقت
# پاک نمی‌شدند و برای همیشه رشد می‌کردند (memory DoS). این sweep فقط
# entryهای منقضی‌شده (بر اساس همان TTLهایی که validation استفاده می‌کند)
# حذف می‌کند — رفتار sessionهای زنده هیچ تغییری نمی‌کند.
def _sweep_expired_sessions() -> None:
    now = time.time()
    # admin sessionها (legacy store + CSRF-enabled store)
    for tok in [t for t, ts in _sessions.items() if now - ts > SESSION_TTL_SEC]:
        _sessions.pop(tok, None)
    for tok in [t for t, s in _sessions_with_csrf.items()
                if now - s["created_at"] > SESSION_TTL_SEC]:
        _sessions_with_csrf.pop(tok, None)
    # user sessionها
    for tok in [t for t, s in _user_sessions.items()
                if now - s["created_at"] > USER_SESSION_TTL_SEC]:
        _user_sessions.pop(tok, None)
    # login failureها/blockهای منقضی (خارج از پنجره/مدت دیگر اثر ندارند)
    for ip in [ip for ip, ts_list in _login_failures.items()
               if not ts_list or all(now - t >= _LOGIN_FAIL_WINDOW for t in ts_list)]:
        _login_failures.pop(ip, None)
    for ip in [ip for ip, until in _login_blocks.items() if now >= until]:
        _login_blocks.pop(ip, None)


_session_sweep_count = 0
_SESSION_SWEEP_EVERY = 50  # هر ۵۰ تلاش لاگین یک‌بار sweep اجرا شود


def _maybe_sweep_sessions() -> None:
    """Sweep فرصت‌طلبانه — counter-gated تا روی hot path سنگین نباشد (BUG-27w)."""
    global _session_sweep_count
    _session_sweep_count += 1
    if _session_sweep_count >= _SESSION_SWEEP_EVERY:
        _session_sweep_count = 0
        _sweep_expired_sessions()


@app.post("/api/auth/login")
async def auth_login(req: LoginRequest, request: Request, response: Response):
    if not PANEL_ADMIN_PASS_HASH:
        raise HTTPException(503, "Login disabled — set PANEL_ADMIN_PASS_HASH env var")
    # v2.14.2 (BUG-27w): sweep فرصت‌طلبانه‌ی entryهای منقضی هر N لاگین
    _maybe_sweep_sessions()
    # v2.12.31 (DEBUG-1 MEDIUM-5): rate-limiting
    client_ip = _get_client_ip(request)
    allowed, retry_after = _check_login_rate_limit(client_ip, bucket="admin-login")
    if not allowed:
        raise HTTPException(429, f"Too many failed attempts. Try again in {retry_after//60} min.")
    # PATCH (v2.1.5): case-insensitive و trim — قبلاً «Admin» و «admin»
    # متفاوت محسوب می‌شدند و کاربر گیج می‌شد.
    if (req.username or "").strip().lower() != PANEL_ADMIN_USER.strip().lower():
        _record_login_failure(client_ip, bucket="admin-login")
        raise HTTPException(401, "Invalid credentials")
    if not _verify_password(req.password, PANEL_ADMIN_PASS_HASH):
        _record_login_failure(client_ip, bucket="admin-login")
        raise HTTPException(401, "Invalid credentials")
    # Clear failures on successful login
    _login_failures.pop(f"admin-login:{client_ip}", None)  # v2.23.6: bucket-keyed
    _login_blocks.pop(f"admin-login:{client_ip}", None)
    token = _create_session()
    # v2.13.0 (DEBUG-2 CSRF): generate CSRF token, store in _sessions_with_csrf,
    # set as separate non-HttpOnly cookie so JS can read and include in
    # X-CSRF-Token header on state-changing requests (double-submit pattern).
    csrf_token = secrets.token_urlsafe(32)
    _sessions_with_csrf[token] = {"created_at": time.time(), "csrf": csrf_token}
    response.set_cookie(
        key="cianet_panel_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SEC,
        secure=_COOKIE_SECURE,  # v2.23.6: PANEL_COOKIE_SECURE (پیش‌فرض روشن)
    )
    response.set_cookie(
        key="cianet_csrf_token",
        value=csrf_token,
        httponly=False,  # JS must read this to include in X-CSRF-Token header
        samesite="lax",
        max_age=SESSION_TTL_SEC,
        secure=_COOKIE_SECURE,
    )
    return {"ok": True, "user": {"username": req.username, "role": "OWNER"}}


@app.post("/api/auth/logout")
async def auth_logout(request: Request, response: Response, _: None = Depends(require_csrf)):
    _invalidate_session(request)
    response.delete_cookie("cianet_panel_session")
    # v2.13.0 (DEBUG-2 CSRF): also drop the CSRF cookie
    response.delete_cookie("cianet_csrf_token")
    return {"ok": True}


@app.get("/api/auth/me")
async def auth_me(request: Request):
    if not _valid_session(request):
        raise HTTPException(401, "Not authenticated")
    return {"user": {"username": PANEL_ADMIN_USER, "role": "OWNER"}}


# ─── Dashboard ───────────────────────────────────────────────────────
@app.get("/api/dashboard")
async def dashboard(request: Request, _: None = Depends(require_auth)):
    m = _main()
    cfg = m.load_config()
    total_accounts = len(cfg)
    enabled_accounts = sum(1 for a in cfg.values() if isinstance(a, dict) and not a.get("disabled"))
    running_accounts = len(m.ACCOUNTS)  # accounts actually running
    # users in DB
    try:
        with m._conn() as c:
            total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            active_subs = c.execute(
                "SELECT COUNT(*) FROM subscriptions WHERE status='active'"
            ).fetchone()[0]
            expired_subs = c.execute(
                "SELECT COUNT(*) FROM subscriptions WHERE status='expired'"
            ).fetchone()[0]
            open_tickets = c.execute(
                "SELECT COUNT(*) FROM tickets WHERE status='open'"
            ).fetchone()[0]
            # PATCH (TEST-G9-ANALYTICS FIX-A): جدولِ saas.db واقعاً `payments`
            # است (نه `purchases` که فقط تو bot_data.db وجود داره). ستون‌ها:
            #   payments (amount, status, reviewed_at, created_at)
            # قبلاً `purchases.approved_at` استفاده می‌شد که در saas.db وجود
            # نداشت → هر بار `/api/dashboard` با OperationalError: no such
            # table: purchases می‌افتاد و کل داشبورد از کار می‌افتاد.
            # MRR rough estimate: sum از همه‌ی payments با status='approved'
            mrr_row = c.execute(
                "SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='approved'"
            ).fetchone()
            mrr = mrr_row[0] if mrr_row else 0
            # revenue 30d
            rev_30d = c.execute(
                "SELECT COALESCE(SUM(amount),0) FROM payments "
                "WHERE status='approved' AND (reviewed_at IS NOT NULL AND reviewed_at >= date('now','-30 days'))"
            ).fetchone()[0]
            # 30-day chart (simple daily revenue)
            daily_rev = c.execute(
                "SELECT date(reviewed_at) as d, SUM(amount) as v FROM payments "
                "WHERE status='approved' AND reviewed_at IS NOT NULL "
                "AND reviewed_at >= date('now','-30 days') "
                "GROUP BY date(reviewed_at) ORDER BY d"
            ).fetchall()
    except sqlite3.OperationalError as e:
        # PATCH (TEST-G9-ANALYTICS FIX-A): don't leak DB schema to client
        print(f"❌ [dashboard] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")
    except Exception as e:
        print(f"❌ [dashboard] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای سمت سرور — با پشتیبانی تماس بگیرید.")

    return {
        "accounts": {
            "total": total_accounts,
            "enabled": enabled_accounts,
            "running": running_accounts,
            "stopped": total_accounts - enabled_accounts,
        },
        "users": {"total": total_users},
        "subscriptions": {"active": active_subs, "expired": expired_subs},
        "tickets": {"open": open_tickets},
        "finance": {
            "mrr_toman": mrr,
            "revenue_30d_toman": rev_30d,
            "daily_revenue": [{"date": r["d"], "amount": r["v"]} for r in (daily_rev or [])],
        },
        "version": {
            "local_commit": _get_local_commit(),
            "remote_commit": _get_remote_commit(),
            "build": m.BUILD_VERSION if hasattr(m, "BUILD_VERSION") else "CiaNet Self 𝒗₁.₁",
            "update_source_configured": _has_configured_update_source(),
        },
    }


# ─── Users endpoints ─────────────────────────────────────────────────
@app.get("/api/users")
async def users_list(
    request: Request,
    q: str = "",
    role: str = "",
    page: int = 1,
    page_size: int = 50,
    _: None = Depends(require_auth),
):
    m = _main()
    # PATCH (v2.14.2 BUG-28w): clamp pagination params — page_size نامحدود
    # می‌توانست کل جدول را یک‌جا برگرداند (DoS). محدوده‌ی مجاز: [1, 200].
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    offset = (max(1, page) - 1) * page_size
    where = []
    params = []
    if q:
        try:
            uid_int = int(q)
            where.append("(user_id = ? OR username LIKE ? OR first_name LIKE ?)")
            params.extend([uid_int, f"%{q}%", f"%{q}%"])
        except ValueError:
            where.append("(username LIKE ? OR first_name LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])
    if role:
        where.append("user_id IN (SELECT user_id FROM admins WHERE role=?)")
        params.append(role)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    try:
        with m._conn() as c:
            total = c.execute(f"SELECT COUNT(*) FROM users {where_clause}", params).fetchone()[0]
            rows = c.execute(
                f"SELECT * FROM users {where_clause} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                params + [page_size, offset],
            ).fetchall()
            # join با admins برای role
            # v2.23.8 (AUDIT-47 51-a#4): r_dict های غنی‌شده قبلاً ساخته می‌شدند
            # ولی خروجی [dict(r) for r in rows] دوباره Row خام را برمی‌گرداند —
            # یعنی role/plan/sub_status/expire_date هرگز به ادمین نمی‌رسید و
            # همهٔ کاربران «USER بدون پلن» دیده می‌شدند.
            items = []
            for r in rows:
                ar = c.execute(
                    "SELECT role, reseller_max_users FROM admins WHERE user_id=?",
                    (r["user_id"],),
                ).fetchone()
                r_dict = dict(r)
                r_dict["role"] = ar["role"] if ar else "USER"
                r_dict["reseller_max_users"] = ar["reseller_max_users"] if ar else None
                # sub info
                sub = c.execute(
                    "SELECT plan, status, expire_date FROM subscriptions "
                    "WHERE user_id=? ORDER BY id DESC LIMIT 1",
                    (r["user_id"],),
                ).fetchone()
                r_dict["plan"] = sub["plan"] if sub else None
                r_dict["sub_status"] = sub["status"] if sub else None
                r_dict["expire_date"] = sub["expire_date"] if sub else None
                items.append(r_dict)
            return {
                "items": items,
                "total": total,
                "page": page,
                "page_size": page_size,
            }
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.get("/api/users/{user_id}")
async def user_detail(user_id: int, request: Request, _: None = Depends(require_auth)):
    m = _main()
    try:
        with m._conn() as c:
            row = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
            if not row:
                raise HTTPException(404, "User not found")
            r = dict(row)
            ar = c.execute(
                "SELECT role, added_by, reseller_max_users, created_at FROM admins WHERE user_id=?",
                (user_id,),
            ).fetchone()
            r["role"] = ar["role"] if ar else "USER"
            r["reseller_max_users"] = ar["reseller_max_users"] if ar else None
            subs = c.execute(
                "SELECT * FROM subscriptions WHERE user_id=? ORDER BY id DESC",
                (user_id,),
            ).fetchall()
            r["subscriptions"] = [dict(s) for s in subs]
            # user's accounts
            cfg = m.load_config()
            r["accounts"] = [
                {"tag": tag, **acc}
                for tag, acc in cfg.items()
                if isinstance(acc, dict) and acc.get("owner_user_id") == user_id
            ]
            return r
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.patch("/api/users/{user_id}")
async def user_update(user_id: int, update: UserUpdate, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    try:
        with m._conn() as c:
            existing = c.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone()
            if not existing:
                raise HTTPException(404, "User not found")
            if update.role:
                if update.role not in ("ADMIN", "RESELLER", "USER"):
                    raise HTTPException(400, "Invalid role")
                if update.role == "USER":
                    c.execute("DELETE FROM admins WHERE user_id=?", (user_id,))
                else:
                    c.execute(
                        "INSERT OR REPLACE INTO admins (user_id, role, added_by, reseller_max_users, created_at) "
                        "VALUES (?, ?, ?, ?, datetime('now'))",
                        (user_id, update.role, m.ADMIN_ID, update.reseller_max_users or 0),
                    )
            if update.reseller_id is not None:
                c.execute("UPDATE users SET reseller_id=? WHERE user_id=?", (update.reseller_id, user_id))
            c.commit()
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.delete("/api/users/{user_id}")
async def user_delete(user_id: int, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    if user_id == m.ADMIN_ID:
        raise HTTPException(400, "Cannot delete OWNER")
    try:
        # v2.23.8 (AUDIT-47 51-a#3): نسخهٔ دستی قبلی DELETE FROM purchases داشت —
        # جدولی که فقط در bot_data.db وجود دارد نه saas.db → هر حذف کاربر از
        # پنل با OperationalError → rollback → 500 شکست می‌خورد. حالا همان
        # تابعِ اتمیکِ مسیر ربات (PRECHECK → تراکنش واحد → bot_data → config)
        # استفاده می‌شود؛ سیاستِ اکانت‌های سلف نیز one‌شده با ربات است (یتیم
        # عمدی برای مدیریت OWNER، نه حذف سشن).
        ok = await _core().delete_user_completely_async(user_id)
        if not ok:
            raise HTTPException(400, "حذف کاربر ناموفق بود (کاربر وجود ندارد یا OWNER است)")
        return {"ok": True, "mode": "complete"}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.post("/api/users/{user_id}/extend")
async def user_extend(user_id: int, req: ExtendRequest, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    if req.days <= 0 or req.days > 3650:
        raise HTTPException(400, "days must be 1-3650")
    try:
        with m._conn() as c:
            # آخرین اشتراک فعال/منقضی‌شده رو extension کن، یا یکی بساز
            # PATCH (v2.1.5): status رو هم SELECT کن تا در شرط استفاده بشه
            sub = c.execute(
                "SELECT id, expire_date, plan, status FROM subscriptions "
                "WHERE user_id=? ORDER BY id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            from datetime import datetime, timedelta
            if sub and sub["status"] == "active":
                # extend از expire_date فعلی
                try:
                    base = datetime.fromisoformat(sub["expire_date"])
                except Exception:
                    base = datetime.now()
                new_expire = base + timedelta(days=req.days)
                c.execute(
                    "UPDATE subscriptions SET expire_date=? WHERE id=?",
                    (new_expire.isoformat(), sub["id"]),
                )
            else:
                # ساب جدید
                new_expire = datetime.now() + timedelta(days=req.days)
                # اگه sub بود ولی status != active، plan قبلی رو نگه دار
                plan_name = "basic"
                if sub and sub["plan"]:
                    plan_name = sub["plan"]
                if req.plan:
                    plan_name = req.plan
                # v2.23.3 (AUDIT-45/MED-2 — ②): ستونِ created_at NOT NULL
                # بدون default است و همهٔ INSERTهای core.py آن را می‌دهند —
                # قبلاً این INSERT ستون را نداشت و هر extendِ کاربرِ بدونِ
                # اشتراکِ فعال (None یا expired) با «NOT NULL constraint
                # failed» به ۵۰۰ منجر می‌شد — یعنی دقیقاً همان کاربرانی
                # که تمدید برایشان معنای «ساخت اشتراک جدید» داشت.
                c.execute(
                    "INSERT INTO subscriptions (user_id, plan, start_date, expire_date, status, created_at) "
                    "VALUES (?, ?, ?, ?, 'active', ?)",
                    (user_id, plan_name,
                     datetime.now().isoformat(), new_expire.isoformat(),
                     m._now()),
                )
            c.commit()
        # v2.12.31 (DEBUG-1 LOW-AUDIT): audit log برای extend subscription
        try:
            with m._conn() as c:
                c.execute(
                    "INSERT INTO logs (actor_id, action, details, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (m.ADMIN_ID, "subscription_extended_web",
                     f"user={user_id} days={req.days} plan={req.plan or 'inherit'}",
                     m._now()),
                )
        except Exception:
            pass
        return {"ok": True, "new_expire": new_expire.isoformat()}
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


# ─── Accounts (selfbots) endpoints ───────────────────────────────────
@app.get("/api/accounts")
async def accounts_list(
    request: Request,
    q: str = "",
    page: int = 1,
    page_size: int = 50,
    _: None = Depends(require_auth),
):
    m = _main()
    # PATCH (v2.14.2 BUG-28w): clamp pagination params [1, 200]
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    cfg = m.load_config()
    items = []
    for tag, acc in cfg.items():
        if not isinstance(acc, dict):
            continue
        if q:
            q_l = q.lower()
            if q_l not in tag.lower() and q_l not in (acc.get("phone") or "").lower():
                continue
        entry = m.ACCOUNTS.get(tag)
        is_running = entry is not None
        items.append({
            "tag": tag,
            "phone": acc.get("phone"),
            "type": acc.get("type", "user"),
            "owner_user_id": acc.get("owner_user_id"),
            "disabled": bool(acc.get("disabled")),
            "disabled_reason": acc.get("disabled_reason"),
            "proxy_set": bool(acc.get("proxy")),
            "provision_source": acc.get("provision_source"),
            "running": is_running,
            "runtime_status": m.BOT_STATUS.get(tag, "stopped") if is_running else "stopped",
        })
    total = len(items)
    # pagination
    offset = (max(1, page) - 1) * page_size
    paged = items[offset:offset+page_size]
    return {"items": paged, "total": total, "page": page, "page_size": page_size}


@app.get("/api/accounts/{tag}")
async def account_detail(tag: str, request: Request, _: None = Depends(require_auth)):
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    acc = cfg[tag]
    entry = m.ACCOUNTS.get(tag)
    return {
        "tag": tag,
        "acc": acc,
        "running": entry is not None,
        "runtime_status": m.BOT_STATUS.get(tag, "stopped") if entry else "stopped",
        "ban_count": getattr(entry.bot, "ban_count", 0) if entry and hasattr(entry, "bot") else 0,
        "fatal_auth_error": getattr(entry.bot, "_fatal_auth_error", False) if entry and hasattr(entry, "bot") else False,
    }


@app.post("/api/accounts/{tag}/enable")
async def account_enable(tag: str, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    if not cfg[tag].get("disabled"):
        return {"ok": True, "message": "Already enabled"}
    cfg[tag]["disabled"] = False
    cfg[tag].pop("disabled_reason", None)
    m.save_config(cfg)
    # schedule runtime start (async) — اما چون sync، فقط flag رو ست می‌کنیم
    # سرویس خودش در next restart یا تله‌گرام callback اکانت رو start می‌کنه
    # v2.14.2 (P2-10 / §20.7): قبلاً loop.create_task خامِ fire-and-forget بود —
    # بدون ارجاعِ قوی، GC می‌توانست استارتِ اکانت را وسط کار جمع کند و خطا
    # بی‌صدا می‌شد. حالا m._spawn_bg (ارجاع قوی در main._BG_TASKS + لاگ خطا)
    # مطابق الگوی مستند §10.4/§20.7.
    try:
        m._spawn_bg(
            m.ensure_started(tag, cfg[tag], caller="web_panel.enable"),
            "web_panel.enable",
        )
    except Exception:
        pass
    return {"ok": True}


@app.post("/api/accounts/{tag}/disable")
async def account_disable(tag: str, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    cfg[tag]["disabled"] = True
    cfg[tag]["disabled_reason"] = "manual_web_panel"
    m.save_config(cfg)
    # v2.14.2 (P2-10 / §20.7): مثل enable بالا — _spawn_bg به‌جای
    # loop.create_task خام fire-and-forget (GC-safe + لاگ خطا).
    try:
        m._spawn_bg(
            m.ensure_stopped(tag, "web_panel.disable"),
            "web_panel.disable",
        )
    except Exception:
        pass
    return {"ok": True}


# v2.12.31 (DEBUG-1 MEDIUM-3): login_guard OFF endpoint — recovery path
# برای OWNER self-lockout. قبلاً اگر OWNER خودش login_guard را روی اکانت
# خودش روشن می‌کرد و بعد گوشی‌اش رو گم می‌کرد، هیچ راه recovery از داخل
# ربات نبود (login_guard هر کد ورود را invalidate می‌کرد). حالا: OWNER
# می‌تواند از پنل وب (با PANEL_ADMIN_PASS_HASH) login_guard را خاموش کند.
@app.post("/api/accounts/{tag}/login_guard")
async def account_login_guard(tag: str, request: Request, _: None = Depends(require_csrf)):
    """Toggle login_guard on/off via web panel.

    Body: {"enabled": false}  → disable login_guard
    Body: {"enabled": true}   → enable login_guard

    این endpoint برای recovery از lockout طراحی شده — وقتی OWNER در
    اکانت تلگرام خودش login_guard را روشن کرده ولی دسترسی‌اش رو از دست داده.
    """
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    # v2.23.9 (AUDIT-47 51-a#8): بدنهٔ خراب/ناقص → 400 نه 500 (الگوی
    # toggle_auto_renew).
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "بدنهٔ درخواست باید JSON معتبر باشد")
    enabled = bool(body.get("enabled", False))
    cfg[tag]["login_code_guard"] = enabled
    m.save_config(cfg)
    # Log to audit
    try:
        with m._conn() as c:
            c.execute(
                "INSERT INTO logs (actor_id, action, details, created_at) "
                "VALUES (?, ?, ?, ?)",
                (m.ADMIN_ID, "login_guard_toggled_web",
                 f"tag={tag} state={'on' if enabled else 'off'}",
                 m._now()),
            )
    except Exception:
        pass
    return {"ok": True, "tag": tag, "login_code_guard": enabled}


@app.delete("/api/accounts/{tag}")
async def account_delete(tag: str, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    # stop runtime first
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            await loop.run_in_executor(
                None,
                lambda: asyncio.run(m.ensure_stopped(tag, "web_panel.delete"))
            )
    except Exception:
        pass
    cfg.pop(tag, None)
    m.save_config(cfg)
    # remove session files
    for suffix in ("", "-journal", "-shm", "-wal"):
        p = os.path.join(m.SESSIONS_DIR, f"{tag}.session{suffix}")
        try:
            os.remove(p)
        except OSError:
            pass
    return {"ok": True}


@app.patch("/api/accounts/{tag}/proxy")
async def account_proxy_update(tag: str, update: ProxyUpdate, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "Account not found")
    if update.proxy_type is None:
        cfg[tag].pop("proxy", None)
    else:
        # v2.23.3 (AUDIT-45/MED-2 — ③): فرمتِ نوشتنی باید دقیقاً همان
        # اسکیمای Telethon (python-socks) باشد که ویزاردِ پروکسیِ پنلِ
        # تلگرام می‌نویسد (admin.py _finish_proxy) و self.py مستقیم به
        # TelegramClient(proxy=...) پاس می‌دهد. قبلاً این اندپوینت
        # کلیدهای type/host/user/pass می‌نوشت — telethon کلیدهای
        # proxy_type/addr/username/password را می‌فهمد، پس پروکسیِ ست‌شده
        # از وب به‌صورتِ خاموش کار نمی‌کرد. secret فقط برای mtproto.
        ptype = (update.proxy_type or "").strip().lower()
        if ptype not in ("socks5", "socks4", "http", "mtproto"):
            raise HTTPException(400, "نوع پروکسی نامعتبر است (socks5/socks4/http/mtproto)")
        proxy_cfg: Dict[str, Any] = {
            "proxy_type": ptype,
            "rdns": True,
        }
        if update.proxy_host:
            if not m._is_safe_proxy_host(update.proxy_host):
                raise HTTPException(400, "آدرس پروکسی نامعتبر است (SSRF محافظت‌شده)")
            proxy_cfg["addr"] = update.proxy_host
        if update.proxy_port:
            # v2.23.9 (AUDIT-47 51-a#9): بازهٔ ۱-۶۵۵۳۵ — قبلاً منفی/صفر/
            # بزرگ‌تر از ۶۵۵۳۵ در config نوشته می‌شد و telethon موقعِ connect
            # با خطای گیج‌کننده شکست می‌خورد (گارد SSRF فقط روی host بود).
            _port = int(update.proxy_port)
            if not (1 <= _port <= 65535):
                raise HTTPException(400, "پورت پروکسی باید بین ۱ و ۶۵۵۳۵ باشد")
            proxy_cfg["port"] = _port
        if ptype == "mtproto":
            if not update.proxy_secret:
                raise HTTPException(400, "پروکسی mtproto به secret نیاز دارد")
            proxy_cfg["secret"] = update.proxy_secret
        else:
            if update.proxy_user:
                proxy_cfg["username"] = update.proxy_user
                proxy_cfg["password"] = update.proxy_pass or ""
        cfg[tag]["proxy"] = proxy_cfg
    m.save_config(cfg)
    return {"ok": True}


# ─── Finance endpoints ───────────────────────────────────────────────
@app.get("/api/finance/payments")
async def finance_payments(
    request: Request,
    status_filter: str = "",
    page: int = 1,
    page_size: int = 50,
    _: None = Depends(require_auth),
):
    m = _main()
    where = []
    params = []
    if status_filter:
        where.append("status=?")
        params.append(status_filter)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    # PATCH (v2.14.2 BUG-28w): clamp pagination params [1, 200]
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    offset = (max(1, page) - 1) * page_size
    try:
        with m._conn() as c:
            # v2.23.8 (AUDIT-47 51-a#2): جدولِ واقعی saas.db `payments` است
            # (نه `purchases` که فقط در bot_data.db ساخته می‌شود) — TEST-G9
            # داشبورد/stats را اصلاح کرد ولی این سه اندپوینت جا ماندند و همیشه
            # ۵۰۰ می‌دادند. ستون‌ها با alias به همان شکلِ فرانت‌اند برمی‌گردند
            # (plan→plan_id · reviewed_at→approved_at).
            total = c.execute(
                f"SELECT COUNT(*) FROM payments {where_clause}", params
            ).fetchone()[0]
            rows = c.execute(
                f"SELECT id, user_id, plan AS plan_id, amount, receipt_ref, "
                f"status, reviewed_by, created_at, reviewed_at AS approved_at "
                f"FROM payments {where_clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [page_size, offset],
            ).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "page": page, "page_size": page_size}
    except Exception as e:
        # v2.14.2 (BUG-23w / §20.5): اگر جدول purchases وجود نداشت، قبلاً
        # متنِ استثنا (str(e)) به کلاینت برمی‌گشت — حالا فقط لاگ سرور-side
        # + پیام عمومی فارسی (خطای schema دیتابیس لو نره).
        print(f"❌ [finance_payments] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.post("/api/finance/payments/{pay_id}/approve")
async def finance_approve(pay_id: int, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    try:
        # v2.23.8 (AUDIT-47 51-a#2): همان تابعِ اتمیکِ مسیر ربات — تاییدِ وب
        # حالا اثر تجاری کامل دارد (payment→approved + اشتراک فعال + فاکتور
        # →paid در یک تراکنش) و idempotent است؛ قبلاً UPDATE purchases روی
        # جدولِ ناموجود = ۵۰۰.
        res = _core().approve_card_payment_atomic(pay_id, m.ADMIN_ID)
        if res["user_id"] is None:
            raise HTTPException(404, "Payment not found")
        return {"ok": True, "applied": bool(res["applied"])}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.post("/api/finance/payments/{pay_id}/reject")
async def finance_reject(pay_id: int, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    try:
        # v2.23.8 (AUDIT-47 51-a#2): review_payment_atomic — اتمیک + فاکتورِ
        # متصل در reject همان‌جا cancelled می‌شود (وگرنه expiry_loop هر ۷ روز
        # «در صف بررسی» پیام می‌داد)؛ قبلاً UPDATE purchases = ۵۰۰.
        ok = _core().review_payment_atomic(pay_id, approve=False, reviewed_by=m.ADMIN_ID)
        if not ok:
            # یا پرداخت نیست یا از قبل بررسی شده — برای UX همان 404 مسیر قبل
            with m._conn() as c:
                exists = c.execute(
                    "SELECT 1 FROM payments WHERE id=?", (pay_id,)).fetchone()
            if not exists:
                raise HTTPException(404, "Payment not found")
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.get("/api/finance/stats")
async def finance_stats(request: Request, _: None = Depends(require_auth)):
    m = _main()
    try:
        with m._conn() as c:
            # PATCH (TEST-G9-ANALYTICS FIX-B): جدولِ واقعیِ saas.db `payments`
            # است (نه `purchases` که فقط تو bot_data.db هست). ستونِ تاریخِ
            # تایید `reviewed_at` نام دارد (نه `approved_at`). قبلاً هر فراخوانی
            # با OperationalError: no such table: purchases می‌افتاد.
            mrr = c.execute(
                "SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='approved'"
            ).fetchone()[0]
            rev_30d = c.execute(
                "SELECT COALESCE(SUM(amount),0) FROM payments "
                "WHERE status='approved' AND reviewed_at IS NOT NULL "
                "AND reviewed_at >= date('now','-30 days')"
            ).fetchone()[0]
            daily = c.execute(
                "SELECT date(reviewed_at) as d, SUM(amount) as v FROM payments "
                "WHERE status='approved' AND reviewed_at IS NOT NULL "
                "AND reviewed_at >= date('now','-30 days') "
                "GROUP BY date(reviewed_at) ORDER BY d"
            ).fetchall()
            return {
                "mrr_total_toman": mrr,
                "revenue_30d_toman": rev_30d,
                "daily": [{"date": r["d"], "amount": r["v"]} for r in daily],
            }
    except sqlite3.OperationalError as e:
        # PATCH (TEST-G9-ANALYTICS FIX-B): don't leak DB schema to client
        print(f"❌ [finance_stats] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")
    except Exception as e:
        print(f"❌ [finance_stats] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای سمت سرور — با پشتیبانی تماس بگیرید.")


# ─── Tickets ─────────────────────────────────────────────────────────
@app.get("/api/tickets")
async def tickets_list(
    request: Request,
    status_filter: str = "open",
    page: int = 1,
    page_size: int = 50,
    _: None = Depends(require_auth),
):
    m = _main()
    where = []
    params = []
    if status_filter:
        where.append("status=?")
        params.append(status_filter)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    # PATCH (v2.14.2 BUG-28w): clamp pagination params [1, 200]
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 200))
    offset = (max(1, page) - 1) * page_size
    try:
        with m._conn() as c:
            total = c.execute(
                f"SELECT COUNT(*) FROM tickets {where_clause}", params
            ).fetchone()[0]
            rows = c.execute(
                f"SELECT * FROM tickets {where_clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [page_size, offset],
            ).fetchall()
            return {"items": [dict(r) for r in rows], "total": total, "page": page, "page_size": page_size}
    except Exception as e:
        # v2.14.2 (BUG-23w / §20.5): str(e) به کلاینت برنمی‌گشت — فقط لاگ
        # سرور-side + پیام عمومی فارسی.
        print(f"❌ [tickets_list] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.get("/api/tickets/{ticket_id}")
async def ticket_detail(ticket_id: int, request: Request, _: None = Depends(require_auth)):
    m = _main()
    try:
        with m._conn() as c:
            t = c.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
            if not t:
                raise HTTPException(404, "Ticket not found")
            msgs = c.execute(
                "SELECT * FROM ticket_messages WHERE ticket_id=? ORDER BY id",
                (ticket_id,),
            ).fetchall()
            return {"ticket": dict(t), "messages": [dict(m_) for m_ in msgs]}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


@app.post("/api/tickets/{ticket_id}/reply")
async def ticket_reply(ticket_id: int, reply: TicketReply, request: Request, _: None = Depends(require_csrf)):
    m = _main()
    try:
        with m._conn() as c:
            t = c.execute("SELECT 1 FROM tickets WHERE id=?", (ticket_id,)).fetchone()
            if not t:
                raise HTTPException(404, "Ticket not found")
            # PATCH (v2.1.5): ticket_messages schema:
            #   (ticket_id, sender_role, sender_id, text, created_at)
            # قبلاً body و sent_at استفاده می‌شد که وجود ندارن.
            c.execute(
                "INSERT INTO ticket_messages (ticket_id, sender_role, sender_id, text, created_at) "
                "VALUES (?, 'admin', ?, ?, datetime('now'))",
                (ticket_id, m.ADMIN_ID, reply.text),
            )
            # PATCH (v2.1.5): tickets status enum: open/closed (نه answered)
            c.execute("UPDATE tickets SET status='closed' WHERE id=?", (ticket_id,))
            c.commit()
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details (DB schema,
        # file paths, stack traces) to client — log server-side only.
        print(f"❌ [endpoint] DB error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


# ─── Audit log ────────────────────────────────────────────────────────
@app.get("/api/audit-log")
async def audit_log(
    request: Request,
    actor_id: int = 0,
    action: str = "",
    page: int = 1,
    page_size: int = 100,
    _: None = Depends(require_auth),
):
    m = _main()
    # PATCH (TEST-G9-ANALYTICS FIX-C): clamp page_size to prevent DoS
    # (a client could pass page_size=10_000_000 to dump all rows at once).
    page_size = max(1, min(int(page_size), 500))
    page = max(1, int(page))
    where = []
    params = []
    if actor_id:
        where.append("actor_id=?")
        params.append(actor_id)
    if action:
        where.append("action LIKE ?")
        params.append(f"%{action}%")
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""
    offset = (page - 1) * page_size
    try:
        with m._conn() as c:
            # جدول logs وجود نداشت → table info
            try:
                total = c.execute(
                    f"SELECT COUNT(*) FROM logs {where_clause}", params
                ).fetchone()[0]
                rows = c.execute(
                    f"SELECT * FROM logs {where_clause} ORDER BY id DESC LIMIT ? OFFSET ?",
                    params + [page_size, offset],
                ).fetchall()
                return {"items": [dict(r) for r in rows], "total": total,
                        "page": page, "page_size": page_size}
            except sqlite3.OperationalError as e:
                # PATCH (TEST-G9-ANALYTICS FIX-C): log server-side, generic msg
                print(f"❌ [audit_log] OperationalError: {e}")
                return {"items": [], "total": 0, "page": page, "page_size": page_size,
                        "error": "logs table not found"}
    except Exception as e:
        print(f"❌ [audit_log] error: {type(e).__name__}: {e}")
        # PATCH (TEST-G9-ANALYTICS FIX-C): don't leak DB details to client
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")


# ─── Version management ──────────────────────────────────────────────
def _get_local_commit() -> str:
    try:
        import subprocess
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(_PROJECT_DIR),
            capture_output=True, text=True, timeout=5,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _get_remote_commit() -> str:
    """Remoteها فقط وقتی خوانده شوند که مخزن اختصاصی صریحاً تنظیم شده باشد.

    بسته ZIP در نصب پیش‌فرض .git ندارد؛ در این حالت نباید origin قدیمی یا
    هر remote ناشناخته‌ای fetch شود. به‌روزرسانی این انتشار از ZIP انجام می‌شود.
    """
    remote_url = os.environ.get("CIANET_UPDATE_REMOTE", "").strip()
    if not remote_url:
        return ""
    branch = os.environ.get("CIANET_BRANCH", "main").strip() or "main"
    try:
        import subprocess
        origin = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=str(_PROJECT_DIR),
            capture_output=True, text=True, timeout=5,
        )
        # از fetch کردن origin ناشناس یا باقی‌مانده از نصب دیگر جلوگیری کن.
        if origin.returncode != 0 or origin.stdout.strip() != remote_url:
            return ""
        fetched = subprocess.run(
            ["git", "fetch", "origin", branch, "--quiet"],
            cwd=str(_PROJECT_DIR), capture_output=True, text=True, timeout=15,
        )
        if fetched.returncode != 0:
            return ""
        r = subprocess.run(
            ["git", "rev-parse", f"origin/{branch}"], cwd=str(_PROJECT_DIR),
            capture_output=True, text=True, timeout=5,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _has_configured_update_source() -> bool:
    """True only when a configured remote matches this checkout's origin."""
    remote_url = os.environ.get("CIANET_UPDATE_REMOTE", "").strip()
    if not remote_url:
        return False
    try:
        import subprocess
        r = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=str(_PROJECT_DIR),
            capture_output=True, text=True, timeout=5,
        )
        return r.returncode == 0 and r.stdout.strip() == remote_url
    except Exception:
        return False


def _collect_git_version_info() -> tuple:
    """v2.23.2 (AUDIT-45/④ — MED): کلِ پرس‌وجویِ git نسخه به‌صورتِ یک
    کارِ همگامِ یکپارچه — برای اجرا با asyncio.to_thread از روترِ async.

    سه فراخوانیِ ساب‌پروسسِ sync (از جمله git fetch با timeout=15s)
    قبلاً مستقیم روی event-loop اجرا می‌شدند؛ در حالتِ embed (پنلِ وب در
    همان پروسهٔ سلف‌بات) هر بازدیدِ صفحهٔ نسخه، کلِ ربات را تا ~۲۰ ثانیه
    فریز می‌کرد — همان مشکلی که AUDIT-36 H7 در check_for_update آپدیتر
    رفع کرده بود ولی این اندپوینت جا مانده بود."""
    local = _get_local_commit()
    remote = _get_remote_commit()
    pending = []
    if local and remote and local != remote:
        try:
            import subprocess
            branch = os.environ.get("CIANET_BRANCH", "main").strip() or "main"
            r = subprocess.run(
                ["git", "log", "--oneline", f"{local}..origin/{branch}"],
                cwd=str(_PROJECT_DIR), capture_output=True, text=True, timeout=5,
            )
            pending = [l for l in r.stdout.strip().split("\n") if l]
        except Exception:
            pass
    return local, remote, pending


@app.get("/api/version")
async def version_info(request: Request, _: None = Depends(require_auth)):
    # v2.23.2 (AUDIT-45/④): gitها در thread جدا — event-loop (و کلِ ربات
    # در حالتِ embed) دیگر روی کندی/قطعیِ شبکه فریز نمی‌شود.
    local, remote, pending = await asyncio.to_thread(_collect_git_version_info)
    # rollback candidates
    rollback_files = []
    versions_dir = _PROJECT_DIR / "versions"
    if versions_dir.exists():
        # v2.23.8 (AUDIT-47 51-f#1): سایدکارهای .commit (SHA خام) از لیست
        # حذف شدند — انتخابشان main.py را با SHA جایگزین می‌کرد → NameError
        # → crash-loop سرویس.
        for f in sorted(versions_dir.glob("main.py.pre-*"), reverse=True)[:10]:
            if f.name.endswith(".commit"):
                continue
            rollback_files.append(f.name)
        for f in sorted(versions_dir.glob("v*.py"), reverse=True)[:10]:
            rollback_files.append(f.name)
    update_source_configured = _has_configured_update_source()
    main_module = _main()
    return {
        "local_commit": local,
        "remote_commit": remote,
        "pending_commits": pending,
        "is_up_to_date": bool(update_source_configured and local and remote and local == remote),
        "update_source_configured": update_source_configured,
        "build_version": getattr(main_module, "BUILD_VERSION", "CiaNet Self 𝒗₁.₁"),
        "update_method": "git" if update_source_configured else "zip",
        "rollback_files": rollback_files,
    }


@app.post("/api/version/apply-update")
async def version_apply(request: Request, _: None = Depends(require_csrf)):
    # این endpoint از cianet_updater.apply_update استفاده می‌کنه
    # و در thread executor اجرا می‌شه تا event loop block نشه
    try:
        from cianet_updater import apply_update
        import functools
        # v2.14.2 (P2-9 FLOW-5 / §14.1 step-7): main_loop پاس شود تا هوکِ
        # restart از run_coroutine_threadsafe به‌صورت graceful اجرا شود —
        # قبلاً این مسیر main_loop را پاس نمی‌داد (wiring مرده) و اکانت‌ها
        # با SIGTERM کشته می‌شدند.
        loop = asyncio.get_running_loop()
        success, msg = await loop.run_in_executor(
            None, functools.partial(apply_update, main_loop=loop))
        if success:
            return {"ok": True, "message": msg, "note": "Service will restart automatically"}
        else:
            return {"ok": False, "message": msg}
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details to client.
        print(f"❌ [endpoint] Update failed: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در به‌روزرسانی — با پشتیبانی تماس بگیرید.")


def _detect_restart_service() -> str:
    """نامِ سرویسِ systemd برای restart — v2.23.3 (AUDIT-45/MED-2 — ④).

    الگوی cianet_updater (v2.5.0 CRITICAL FIX):
      ۱) env var CIANET_SERVICE_NAME (اگه تنظیم شده)
      ۲) وگرنه auto-detect با `systemctl is-enabled` روی cianet → selfbot
         (install_service.sh سرویس «selfbot.service» می‌سازد)
      ۳) وگرنه هیچ‌کدام نبود، «cianet» به‌عنوان fallback
    """
    svc = os.environ.get("CIANET_SERVICE_NAME", "").strip()
    if svc:
        return svc
    import subprocess
    for cand in ("cianet", "selfbot"):
        try:
            r = subprocess.run(
                ["systemctl", "is-enabled", cand],
                capture_output=True, text=True, timeout=3,
            )
            if r.returncode == 0:
                return cand
        except Exception:
            continue
    return "cianet"


@app.post("/api/version/rollback")
async def version_rollback(request: Request, body: dict, _: None = Depends(require_csrf)):
    """Body: {"filename": "main.py.pre-rollback.1727..."}"""
    filename = body.get("filename")
    if not filename:
        raise HTTPException(400, "filename required")
    # security: filename نباید path traversal داشته باشه
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(400, "Invalid filename")
    # v2.23.8 (AUDIT-47 51-f#1): سایدکار .commit هیچ‌وقت قابل rollback نیست —
    # محتوایش SHA خام است و در مسیر legacy از AST هم عبور می‌کند.
    if filename.endswith(".commit"):
        raise HTTPException(400, "Invalid filename")
    main_py = _PROJECT_DIR / "main.py"
    versions_dir = _PROJECT_DIR / "versions"
    src = versions_dir / filename
    if not src.is_file():
        raise HTTPException(404, f"Version file not found: {filename}")
    # v2.23.5 (AUDIT-43 43-d#8): rollback از placebo به واقعی — بعد از
    # تفکیکِ v2.16، main.py یک shim است و تعویضِ تنها آن هیچ کدی را
    # برنمی‌گرداند. بکاپ‌های تازه سایدکارِ <name>.commit دارند (HEAD لحظهٔ
    # بکاپ — cianet_updater._backup_main_py): اگر سایدکار هست، کلِ درختِ
    # tracked پروژه با «git checkout <commit> -- .» به همان لحظه برمی‌گردد
    # (main.py + cianet/ + web_panel.py + cianet_updater.py). بکاپ‌های
    # legacyِ بدونِ سایدکار همان مسیرِ قدیمیِ تعویضِ main.py را می‌گیرند.
    sidecar = versions_dir / (filename + ".commit")
    if sidecar.is_file():
        commit = sidecar.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9a-f]{7,40}", commit or ""):
            # v2.23.9 (AUDIT-47 51-a#10): پیام دقیق — فایل سالم است، محتوای
            # sidecar (hash کامیت) نامعتبر است؛ «Invalid filename» گمراه‌کننده بود.
            raise HTTPException(400, "سایدکارِ کامیت این نسخه خراب است (hash نامعتبر) — rollback ممکن نیست")
        import subprocess as _sp
        # v2.23.7 (AUDIT-46 #1): بکاپِ pre-rollback باید قبل از checkout
        # گرفته شود — قبلاً بعد از checkout نوشته می‌شد و محتوایش کدِ
        # رول‌بک‌شده بود نه وضعیتِ قبل؛ اگر نوشتن sidecar شکست می‌خورد
        # (rev-parse ناموفق)، «واگردانیِ» آن بکاپ از مسیرِ legacy دقیقاً
        # همان کدِ قدیمی را دوباره اعمال می‌کرد (undo عملاً no-op).
        import time as _time
        ts = int(_time.time())
        backup = versions_dir / f"main.py.pre-rollback.{ts}"
        shutil.copy2(main_py, backup)
        _cur = _sp.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(_PROJECT_DIR), capture_output=True, text=True, timeout=5,
        )
        if _cur.returncode == 0:
            try:
                (versions_dir / (backup.name + ".commit")).write_text(
                    _cur.stdout.strip(), encoding="utf-8")
            except Exception:
                pass
        _co = _sp.run(
            ["git", "checkout", commit, "--", "."],
            cwd=str(_PROJECT_DIR), capture_output=True, text=True, timeout=30,
        )
        if _co.returncode != 0:
            print(f"❌ [version_rollback] git checkout failed: {_co.stderr[:300]}")
            raise HTTPException(500, "خطا در بازیابی نسخه — با پشتیبانی تماس بگیرید.")
        # پاکسازی __pycache__ تا کدِ قدیمیِ کش‌شده اجرا نشود
        # (v2.23.7: shutil/os از سطح ماژول — import محلیِ «as _sh» قبلاً
        # فقط _sh را bind می‌کرد و shutil.copy2 بالاتر UnboundLocalError می‌داد)
        for _pc_root, _pc_dirs, _pc_files in os.walk(_PROJECT_DIR):
            if "__pycache__" in _pc_dirs:
                _pc_dirs.remove("__pycache__")
                try:
                    shutil.rmtree(os.path.join(_pc_root, "__pycache__"))
                except Exception:
                    pass
    else:
        try:
            import ast as _ast
            _ast.parse(src.read_text(encoding="utf-8"))
        except Exception:
            raise HTTPException(400, "فایل نسخه نامعتبر است (AST parse failed)")
        # backup current
        # (v2.23.7: import محلیِ shutil حذف شد — همین اسمِ محلی بود که
        # «shutil» را برای کل تابع local می‌کرد و شاخهٔ sidecar را می‌شکست)
        ts = int(time.time())
        backup = versions_dir / f"main.py.pre-rollback.{ts}"
        shutil.copy2(main_py, backup)
        # replace
        shutil.copy2(src, main_py)
    # restart
    # v2.23.3 (AUDIT-45/MED-2 — ④): قبلاً hardcoded «cianet» بود؛
    # install_service.sh سرویسِ «selfbot.service» می‌سازد و env file هم
    # CIANET_SERVICE_NAME را ست نمی‌کند — پس systemctl restart cianet
    # بی‌صدا شکست می‌خورد: فایل rollback می‌شد ولی پروسهٔ قدیمی به
    # اجرایِ ادامهٔ نسخهٔ قبل می‌داد تا ری‌استارتِ دستی. حالا همان
    # الگوی cianet_updater (v2.5.0 CRITICAL FIX): env → auto-detect
    # (is-enabled روی cianet/selfbot) → fallback؛ و سه مرحلهٔ اجرا:
    # sudo -n systemctl (non-root + sudoers) → plain systemctl (polkit)
    # → SIGTERM به خودِ پروسه (systemd با Restart=always دوباره
    # می‌سازدش — پنل و بات هر دو داخلِ همین سرویس‌اند).
    try:
        import subprocess
        _svc = _detect_restart_service()
        _is_root = hasattr(os, "geteuid") and os.geteuid() == 0
        _restarted = False
        if not _is_root:
            try:
                _rc = subprocess.run(
                    ["sudo", "-n", "systemctl", "restart", _svc],
                    capture_output=True, text=True, timeout=10,
                )
                if _rc.returncode == 0:
                    _restarted = True
            except Exception:
                pass
        if not _restarted:
            try:
                _rc = subprocess.run(
                    ["systemctl", "restart", _svc],
                    capture_output=True, text=True, timeout=10,
                )
                if _rc.returncode == 0:
                    _restarted = True
            except Exception:
                pass
        if not _restarted:
            # مرحلهٔ آخر: SIGTERM — systemd سرویس را دوباره می‌سازد
            import signal as _signal
            os.kill(os.getpid(), _signal.SIGTERM)
            return {"ok": True, "backup": backup.name,
                    "message": "Rollback applied — restarting via SIGTERM"}
        return {"ok": True, "backup": backup.name, "message": "Rollback applied, restarting"}
    except Exception as e:
        # v2.14.2 (BUG-23w / §20.5): جزئیات خطای systemctl/مسیر فایل به
        # کلاینت نشت نکنه — پیام عمومی فارسی؛ جزئیات فقط در لاگ سرور.
        print(f"❌ [version_rollback] restart failed: {type(e).__name__}: {e}")
        return {"ok": True, "warning": "راه‌اندازی مجدد دستی لازم است — با پشتیبانی تماس بگیرید.", "backup": backup.name}


# ─── Settings ─────────────────────────────────────────────────────────
@app.get("/api/settings")
async def settings_get(request: Request, _: None = Depends(require_auth)):
    return {
        # v2.22.2 (AUDIT-40 — فیکس placebo): قبلاً از namespace شیمِ main.py
        # خوانده می‌شد — یک کپیِ لحظه‌ی import که هیچ‌وقت تغییر نمی‌کرد و
        # گیتِ واقعی (cianet.core._MAINTENANCE_MODE در ensure_started)
        # آن را نمی‌دید. حالا مستقیم از ماژولِ زنده‌ی cianet.core خوانده
        # می‌شود (uvicorn در همان پروسه/همان module-instance اجرا می‌شود).
        "maintenance_mode": bool(getattr(_core(), "_MAINTENANCE_MODE", False)),
        "channel_username": os.environ.get("CIANET_CHANNEL", ""),
        "wallet_address_usdt": os.environ.get("CIANET_WALLET_USDT", ""),
        "min_commit_hash": os.environ.get("CIANET_MIN_COMMIT", ""),
        "panel_user": PANEL_ADMIN_USER,
        "owner_id": _main().ADMIN_ID,
        "owner_ids": list(_main().OWNER_IDS) if hasattr(_main(), 'OWNER_IDS') else [_main().ADMIN_ID],
    }


@app.patch("/api/settings")
async def settings_update(update: SettingsUpdate, request: Request, _: None = Depends(require_csrf)):
    if update.maintenance_mode is not None:
        # v2.22.2 (AUDIT-40 — فیکس placebo): نوشتن روی شیمِ main.py هیچ
        # اثری روی گیتِ واقعی نداشت (گیت، global خودِ cianet.core را
        # می‌خواند). حالا مستقیم روی همان ماژول نوشته می‌شود — یعنی
        # سوییچ واقعاً استارتِ سلف‌بات‌های جدید را می‌بندد/باز می‌کند
        # (ensure_started در core.py همین global را چک می‌کند).
        _core()._MAINTENANCE_MODE = bool(update.maintenance_mode)
        print(f"🟡 [web_panel] maintenance_mode → {update.maintenance_mode} "
              f"(روی cianet.core اعمال شد)")
    # برای env-based settings، نمی‌تونیم در runtime عوض کنیم — این فقط read-only نمایش می‌ده
    return {
        "ok": True,
        "note": "Env-based settings require server restart to take effect",
        "applied": {"maintenance_mode": update.maintenance_mode},
    }


# ─── Tools: api_id / api_hash ────────────────────────────────────────
@app.get("/api/tools/api-creds")
async def tools_api_creds(request: Request, _: None = Depends(require_auth)):
    m = _main()
    cfg = m.load_config()
    seen = {}
    for tag, acc in cfg.items():
        if not isinstance(acc, dict):
            continue
        api_id = acc.get("api_id")
        api_hash = acc.get("api_hash")
        if api_id and api_hash:
            key = (api_id, api_hash)
            if key not in seen:
                seen[key] = {"api_id": api_id, "api_hash": (str(api_hash)[:4] + "****") if api_hash else None, "used_by": []}
            seen[key]["used_by"].append(tag)
    return {"items": list(seen.values())}


@app.post("/api/tools/api-creds")
async def tools_api_creds_add(cred: ApiCredAdd, request: Request, _: None = Depends(require_csrf)):
    """Add a new api_id/api_hash pair — applied to newly-added accounts going forward."""
    # در حال حاضر، api_id/api_hash به‌صورت per-account در config.json ذخیره می‌شه.
    # این endpoint فقط در یک جدول جدا ذخیره می‌کنه برای استفاده‌ی آینده.
    # در v1.1 می‌تونیم api_id pool رو پیاده‌سازی کنیم.
    try:
        creds_file = _PROJECT_DIR / "data" / "api_creds.json"
        creds_file.parent.mkdir(parents=True, exist_ok=True)
        existing = []
        if creds_file.exists():
            existing = json.loads(creds_file.read_text() or "[]")
        existing.append({
            "api_id": cred.api_id,
            "api_hash": cred.api_hash,
            "label": cred.label,
            "added_at": int(time.time()),
        })
        creds_file.write_text(json.dumps(existing, indent=2))
        # v2.12.31 (DEBUG-1 HIGH-4): chmod 0600 — قبلاً بدون chmod بود و روی
        # default umask 022 با mode 0644 روی دیسک ذخیره می‌شد. این فایل شامل
        # api_id + api_hash در plaintext است که هر کسی روی همون VPS بتونه
        # بخونه، می‌تونه با Telegram API لاگین کنه. حالا: همیشه chmod 0600.
        try:
            os.chmod(creds_file, 0o600)
        except OSError:
            pass  # best-effort
        return {"ok": True, "total": len(existing)}
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details to client.
        print(f"❌ [endpoint] Save failed: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در ذخیره‌سازی — با پشتیبانی تماس بگیرید.")


@app.post("/api/tools/api-creds/rotate")
async def tools_api_creds_rotate(request: Request, _: None = Depends(require_csrf)):
    """Rotate api_id/api_hash on ALL accounts to the next one in the pool."""
    creds_file = _PROJECT_DIR / "data" / "api_creds.json"
    if not creds_file.exists():
        raise HTTPException(400, "No api creds pool — add one first via POST /api/tools/api-creds")
    pool = json.loads(creds_file.read_text() or "[]")
    if len(pool) < 2:
        raise HTTPException(400, "Need at least 2 creds in pool to rotate")
    m = _main()
    cfg = m.load_config()
    rotated = 0
    for tag, acc in cfg.items():
        if not isinstance(acc, dict):
            continue
        # انتخاب pool[i % len(pool)] بر اساس hash tag
        # v2.23.9 (AUDIT-47 51-a#12): import ماژول-سطحی (خط ۶۳) — import
        # داخل حلقه دقیقاً همان الگوی سایه‌اندازی است که طبق درس AUDIT-46 #3
        # rollback را دو نسخه کشت.
        idx = int(hashlib.md5(tag.encode()).hexdigest(), 16) % len(pool)
        new = pool[idx]
        if acc.get("api_id") != new["api_id"]:
            acc["api_id"] = new["api_id"]
            acc["api_hash"] = new["api_hash"]
            rotated += 1
    m.save_config(cfg)
    return {"ok": True, "rotated_count": rotated, "pool_size": len(pool)}


# ─── User License-Auth API (for GitHub Pages site) ────────────────
# این endpoint‌ها با cookie جدا (cianet_user_session) کار می‌کنند
# تا با session ادمین تداخل نداشته باشند. کاربر با کد لایسنس لاگین
# می‌کند — فقط لایسنس‌های فعال‌شده (که user_id دارند) پذیرفته می‌شوند.

@app.post("/api/user/login")
async def user_license_login(req: LicenseLoginRequest, request: Request, response: Response):
    """ورود با کد لایسنس — فقط لایسنس‌های فعال‌شده قابل‌استفاده.

    اگر لایسنس قبلاً فعال‌شده (در جدول subscriptions با status='active'
    یا 'expired')، user_id صاحب‌اش پیدا می‌شود و session ساخته می‌شود.
    اگر لایسنس هنوز فعال‌نشده (used_count=0) یا منقضی شده/is_active=0،
    ورود رد می‌شود.

    v2.14.2 (BUG-12w / §13.4): rate-limiting مثل admin login — ۵ تلاش
    ناموفق از هر IP در پنجره → ۱۵ دقیقه block. فقط روی همین endpoint
    (طبق §4.4 هیچ endpoint دیگری rate-limit ندارد).
    """
    m = _main()
    # v2.14.2 (BUG-27w): sweep فرصت‌طلبانه‌ی entryهای منقضی هر N لاگین
    _maybe_sweep_sessions()
    # v2.14.2 (BUG-12w): rate-limiting — همان machinery ادمین (share شده)
    client_ip = _get_client_ip(request)
    allowed, retry_after = _check_login_rate_limit(client_ip, bucket="user-login")
    if not allowed:
        raise HTTPException(429, f"Too many failed attempts. Try again in {retry_after//60} min.")
    code = (req.license_code or "").strip().upper()
    if not code:
        raise HTTPException(400, "کد لایسنس خالی است")
    with m._conn() as c:
        lic = c.execute("SELECT * FROM licenses WHERE code = ?", (code,)).fetchone()
        if lic is None:
            _record_login_failure(client_ip, bucket="user-login")
            raise HTTPException(404, "چنین لایسنسی وجود ندارد")
        lic = dict(lic)
        if not lic.get("is_active"):
            _record_login_failure(client_ip, bucket="user-login")
            raise HTTPException(403, "این لایسنس غیرفعال است")
        if lic.get("used_count", 0) < 1:
            _record_login_failure(client_ip, bucket="user-login")
            raise HTTPException(403, "این لایسنس هنوز فعال نشده — اول در ربات /start بزن و فعالش کن")
        # user_id از طریق subscriptions پیدا می‌شود (آخرین اشتراکِ ساخته‌شده با این license_id)
        sub = c.execute(
            "SELECT user_id FROM subscriptions WHERE license_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (lic["id"],),
        ).fetchone()
        if sub is None:
            _record_login_failure(client_ip, bucket="user-login")
            raise HTTPException(403, "این لایسنس فعال شده ولی کاربرش پیدا نشد — با پشتیبانی تماس بگیر")
        user_id = int(sub["user_id"])
    # v2.14.2 (BUG-12w): ورود موفق — failureهای این IP پاک شوند (مثل admin login)
    _login_failures.pop(f"user-login:{client_ip}", None)  # v2.23.6: bucket-keyed
    _login_blocks.pop(f"user-login:{client_ip}", None)
    token = _create_user_session(user_id)
    # v2.14.2 (BUG-11w / §13.2): CSRF token برای session کاربر — الگوی
    # double-submit مثل admin login: در session dict ذخیره می‌شود و
    # به‌عنوان cookie غیر-HttpOnly ست می‌شود تا JS بتواند آن را در headerی
    # X-CSRF-Token برای state-changing endpointها بفرستد.
    user_csrf_token = secrets.token_urlsafe(32)
    _user_sessions[token]["csrf"] = user_csrf_token
    response.set_cookie(
        key="cianet_user_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=USER_SESSION_TTL_SEC,
        secure=_COOKIE_SECURE,  # v2.23.6: PANEL_COOKIE_SECURE (پیش‌فرض روشن)
    )
    response.set_cookie(
        key="cianet_user_csrf_token",
        value=user_csrf_token,
        httponly=False,  # JS باید بخواندش تا در X-CSRF-Token بفرستد
        samesite="lax",
        max_age=USER_SESSION_TTL_SEC,
        secure=_COOKIE_SECURE,
    )
    return {"ok": True, "user_id": user_id}


@app.post("/api/user/logout")
async def user_logout(request: Request, response: Response, _: None = Depends(require_user_csrf)):
    _invalidate_user_session(request)
    response.delete_cookie("cianet_user_session")
    # v2.14.2 (BUG-11w): CSRF cookie کاربر هم پاک شود
    response.delete_cookie("cianet_user_csrf_token")
    return {"ok": True}


@app.get("/api/user/me")
async def user_me(request: Request):
    """اطلاعات کاربر فعلی — موجودی، اشتراک فعال، تعداد سلف‌بات‌ها."""
    uid = require_user_auth(request)
    m = _main()
    u = m.get_user(uid)
    if not u:
        raise HTTPException(404, "کاربر پیدا نشد")
    balance = m.get_wallet_balance(uid)
    # v2.9.4: استفاده از get_active_subscription (module-level) — قبلاً
    # m.SaaSBot._user_sub_status_static فراخوانی می‌شد که وجود نداشت
    # و همیشه {"active": False} برمی‌گردوند.
    sub = m.get_active_subscription(uid)
    cfg = m.load_config()
    n_bots = len(m.accounts_of_user(cfg, uid))
    return {
        "user_id": uid,
        "username": u.get("username"),
        "first_name": u.get("first_name"),
        "role": m.get_role(uid, m.OWNER_ID),
        "wallet_balance": balance,
        "subscription": {
            "active": bool(sub and sub.get("status") == "active"),
            "days_left": _calc_days_left(sub) if sub else 0,
            "plan": sub.get("plan") if sub else None,
        },
        "n_selfbots": n_bots,
    }


@app.get("/api/user/wallet")
async def user_wallet(request: Request):
    """موجودی + ۱۰ تراکنش آخر کاربر."""
    uid = require_user_auth(request)
    m = _main()
    balance = m.get_wallet_balance(uid)
    txs = m.list_wallet_transactions(uid, limit=10)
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


@app.get("/api/user/wallet/transactions")
async def user_wallet_transactions(request: Request, limit: int = 50):
    """تاریخچه‌ی کامل‌تر — تا ۱۰۰ تراکنش آخر."""
    uid = require_user_auth(request)
    # PATCH (v2.14.2 BUG-28w): clamp کامل limit — قبلاً فقط سقف بالا بود؛
    # limit صفر/منفی در SQLite یعنی «بدون محدودیت» (DoS). سقف ۱۰۰ طبق
    # docstring همین endpoint حفظ شد.
    limit = max(1, min(int(limit), 100))
    m = _main()
    txs = m.list_wallet_transactions(uid, limit=limit)
    return {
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


@app.post("/api/user/pay-from-wallet")
async def user_pay_from_wallet(req: WalletPayRequest, request: Request,
                              _: None = Depends(require_user_csrf)):
    """پرداخت از کیف پول — برای تکمیل سفارش.

    این endpoint پول را از کیف پول کاربر کم می‌کند و در audit log ثبت
    می‌کند، ولی سفارش را خودش تأیید نمی‌کند (owner باید بعد از webhook
    سفارش را به‌صورت دستی تأیید کند). در نسخه‌ی بعدی می‌توان آن را به
    یک webhook داخلی وصل کرد که سفارش را همزمان تأیید کند.
    """
    uid = require_user_auth(request)
    raise HTTPException(400, "پرداخت فقط با ارز دیجیتال (تتر) انجام می‌شود.")
    m = _main()
    if req.amount <= 0:
        raise HTTPException(400, "مبلغ باید مثبت باشد")
    r = m.wallet_pay_from_balance(uid, req.amount, ref=req.ref or "")
    if r.get("ok"):
        return {"ok": True, "balance": r["balance"], "tx_id": r["tx_id"]}
    err_map = {
        "insufficient_balance": (400, f"موجودی کافی نیست — موجودی فعلی: {r.get('balance', 0)} Toman"),
        "user_not_found": (404, "کاربر پیدا نشد"),
        "invalid_amount": (400, "مبلغ نامعتبر"),
    }
    code, msg = err_map.get(r.get("error"), (500, "خطای ناشناخته"))
    raise HTTPException(code, msg)


# ─── Admin wallet endpoints (added to admin API) ─────────────────

# v2.9.0: User orders API
@app.get("/api/user/orders")
async def user_list_orders(request: Request):
    """لیست سفارش‌های کاربر (با تخفیف + وضعیت)."""
    uid = require_user_auth(request)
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

@app.post("/api/user/orders/{order_id}/pay-wallet")
async def user_pay_order_with_wallet(order_id: int, request: Request,
                                     _: None = Depends(require_user_csrf)):
    """پرداخت فاکتور از موجودی کیف پول — خودکار تأیید می‌شه."""
    uid = require_user_auth(request)
    raise HTTPException(400, "پرداخت فقط با ارز دیجیتال (تتر) انجام می‌شود.")
    m = _main()
    # v2.23.1 (AUDIT-43 #3 — MONEY): قبلاً این اندپوینت نسخه‌ی غیراتمیکِ
    # خودش را داشت: debit کیف پول در یک تراکنش، UPDATE سفارش در تراکنشی
    # دیگر — دابل‌کلیک = دو برداشت (با پراب همزمانی اثبات شد)، رقابت با
    # expiry-sweeper یا شکستِ ساخت اشتراک = پول کم‌شده بدون سرویس و بدون
    # بازگشت، و فاکتورِ «ربات اختصاصی» اشتراکِ الکیِ ۳۰روزه می‌ساخت.
    # حالا همان تابعِ اتمیکِ مسیرِ ربات (pay_order_wallet_atomic) استفاده
    # می‌شود: کلِ عملیات در یک تراکنشِ واحدِ BEGIN IMMEDIATE.
    pay_result = m.pay_order_wallet_atomic(uid, order_id)
    if not pay_result.get("ok"):
        err = pay_result.get("error")
        if err == "order_not_found":
            raise HTTPException(404, "فاکتور پیدا نشد")
        if err == "user_not_found":
            raise HTTPException(404, "کاربر پیدا نشد")
        if err == "insufficient_balance":
            raise HTTPException(400, f"موجودی کافی نیست — موجودی: {pay_result.get('balance', 0)} Toman")
        raise HTTPException(400, "این فاکتور قابل پرداخت نیست")
    # v2.23.1: اقداماتِ پس از پرداخت — همسان با مسیرِ ربات
    # (_pay_order_from_wallet): پلنِ «ربات اختصاصی» اشتراک نمی‌سازد و
    # درخواستِ در انتظار فعال می‌شود؛ در غیر این صورت سلف‌بات‌هایِ
    # کاربر (که شاید موقعِ انقضا متوقف شده‌اند) از سر گرفته می‌شوند.
    bot_ref = getattr(m, "_SAAS_BOT_REF", None)
    if bot_ref is not None:
        try:
            if pay_result.get("plan") == m.DEDICATED_BOT_PLAN:
                # دیک سینتتیک: payment_id نال‌پذیر است (COALESCE) — این
                # پرداختِ کیف‌پولی ردیفِ payments ندارد.
                await bot_ref._activate_dedicated_bot({"id": None, "user_id": uid})
            else:
                await bot_ref._resume_user_selfbots(uid)
        except Exception as _pe:
            print(f"⚠️ [pay-wallet] post-pay action failed: {_pe}")
    return {"ok": True, "balance": pay_result["balance"],
            "subscription_days": pay_result.get("days"),
            "plan": pay_result.get("plan")}

# v2.9.0: Reseller dashboard
@app.get("/api/user/reseller-dashboard")
async def user_reseller_dashboard(request: Request):
    """داشبورد RESELLER: لیست مشتری‌ها + آمار فروش."""
    uid = require_user_auth(request)
    m = _main()
    role = m.get_role(uid, m.OWNER_ID)
    if role != m.ROLE_RESELLER:
        raise HTTPException(403, "فقط نماینده‌ها")
    # لیست مشتری‌های این نماینده
    customers = m.list_users_for_reseller(uid)
    # آمار فروش: تعداد اشتراک‌های فعال + کل درآمد (تقریبی)
    n_active = 0
    total_revenue = 0
    for c in customers:
        # v2.9.4: استفاده از get_active_subscription به‌جای متد ناموجود
        _sub = m.get_active_subscription(c["user_id"])
        if _sub and _sub.get("status") == "active":
            n_active += 1
        # درآمد تقریبی = مجموع پرداخت‌های تایید شده از این کاربر
        try:
            with m._conn() as conn:
                row = conn.execute(
                    "SELECT COALESCE(SUM(amount_toman), 0) AS rev FROM orders WHERE user_id = ? AND status = 'paid'",
                    (c["user_id"],),
                ).fetchone()
                if row:
                    total_revenue += int(row["rev"])
        except Exception:
            pass
    return {
        "customers": customers,
        "stats": {
            "total_customers": len(customers),
            "active_subscriptions": n_active,
            "total_revenue_toman": total_revenue,
        }
    }

@app.get("/api/users/{user_id}/wallet")
async def admin_get_user_wallet(user_id: int, request: Request, _: None = Depends(require_auth)):
    """موجودی + ۲۰ تراکنش آخر یک کاربر — فقط برای ادمین."""
    m = _main()
    u = m.get_user(user_id)
    if not u:
        raise HTTPException(404, "کاربر پیدا نشد")
    balance = m.get_wallet_balance(user_id)
    txs = m.list_wallet_transactions(user_id, limit=20)
    return {
        "user_id": user_id,
        "username": u.get("username"),
        "balance": balance,
        "transactions": [
            {
                "id": t["id"],
                "amount": int(t["amount"]),
                "balance_after": int(t["balance_after"]),
                "type": t["type"],
                "reason": t.get("reason") or t.get("ref") or "",
                "created_by": t.get("created_by"),
                "created_at": t["created_at"],
            }
            for t in txs
        ],
    }


@app.post("/api/users/{user_id}/wallet/credit")
async def admin_credit_user_wallet(user_id: int, req: WalletCreditRequest,
                                  request: Request, _: None = Depends(require_csrf)):
    """شارژ کیف پول کاربر — فقط OWNER/ADMIN.

    توجه: این endpoint از session ادمین استفاده می‌کند، ولی نقش
    سازنده در main.py از DB خوانده می‌شود تا اعتماد به claim سمت
    کلاینت کافی نباشد. اگر session ادمین معتبر باشد ولی نقش او در
    DB تغییر کرده باشد (مثلاً از ADMIN به RESELLER)، این endpoint
    permission_denied برمی‌گرداند.
    """
    m = _main()
    # actor_id را از session می‌گیریم — ولی نقش را از DB می‌خوانیم.
    # session ادمین همیشه OWNER است در حال حاضر (single-admin panel).
    # در آینده‌ی multi-admin، باید actor_id واقعی از session استخراج شود.
    actor_id = m.OWNER_ID  # single-admin فرض می‌شود
    r = m.wallet_credit(user_id, req.amount, actor_id, reason=req.reason or "")
    if r.get("ok"):
        return {"ok": True, "balance": r["balance"], "tx_id": r["tx_id"]}
    err_map = {
        "permission_denied": (403, "شما مجاز به این عمل نیستید"),
        "user_not_found": (404, "کاربر پیدا نشد"),
        "invalid_amount": (400, "مبلغ نامعتبر"),
    }
    code, msg = err_map.get(r.get("error"), (500, "خطای ناشناخته"))
    raise HTTPException(code, msg)


@app.post("/api/users/{user_id}/wallet/debit")
async def admin_debit_user_wallet(user_id: int, req: WalletDebitRequest,
                                  request: Request, _: None = Depends(require_csrf)):
    """کسر از کیف پول کاربر — فقط OWNER/ADMIN."""
    m = _main()
    actor_id = m.OWNER_ID
    r = m.wallet_debit(user_id, req.amount, actor_id, reason=req.reason or "")
    if r.get("ok"):
        return {"ok": True, "balance": r["balance"], "tx_id": r["tx_id"]}
    err_map = {
        "permission_denied": (403, "شما مجاز به این عمل نیستید"),
        "user_not_found": (404, "کاربر پیدا نشد"),
        "invalid_amount": (400, "مبلغ نامعتبر"),
        "insufficient_balance": (400, f"موجودی کاربر کافی نیست — موجودی فعلی: {r.get('balance', 0)} Toman"),
    }
    code, msg = err_map.get(r.get("error"), (500, "خطای ناشناخته"))
    raise HTTPException(code, msg)


# ─── Health check (public) ───────────────────────────────────────────
@app.get("/api/health")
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

@app.get("/api/analytics/overview")
async def analytics_overview(request: Request, _: None = Depends(require_auth)):
    """آمار کلی — MRR، ARPU، نرخ churn، رشد."""
    m = _main()
    with m._conn() as c:
        # MRR: مجموع پرداخت‌های تاییدشده در ۳۰ روز اخیر
        mrr_row = c.execute(
            "SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status='paid' "
            "AND paid_at >= date('now','-30 days')"
        ).fetchone()
        mrr = int(mrr_row[0]) if mrr_row else 0
        # تعداد کل کاربران
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        # اشتراک‌های فعال
        active_subs = c.execute(
            "SELECT COUNT(*) FROM subscriptions WHERE status='active'"
        ).fetchone()[0]
        # اشتراک‌های منقضی شده در ۳۰ روز اخیر
        expired_30d = c.execute(
            "SELECT COUNT(*) FROM subscriptions WHERE status='expired' "
            "AND (expire_date IS NOT NULL AND expire_date >= date('now','-30 days'))"
        ).fetchone()[0]
        # کل درآمد (همه‌ی زمان‌ها)
        total_revenue = c.execute(
            "SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status='paid'"
        ).fetchone()[0]
        # تعداد سفارش‌های ۳۰ روز اخیر
        orders_30d = c.execute(
            "SELECT COUNT(*) FROM orders WHERE created_at >= date('now','-30 days')"
        ).fetchone()[0]
    arpu = (mrr / active_subs) if active_subs > 0 else 0
    churn_rate = (expired_30d / total_users * 100) if total_users > 0 else 0
    return {
        "mrr_toman": mrr,
        "total_revenue_toman": total_revenue,
        "total_users": total_users,
        "active_subscriptions": active_subs,
        "expired_30d": expired_30d,
        "orders_30d": orders_30d,
        "arpu_toman": int(arpu),
        "churn_rate_percent": round(churn_rate, 2),
    }

@app.get("/api/analytics/daily-revenue")
async def analytics_daily_revenue(request: Request, _: None = Depends(require_auth)):
    """درآمد روزانه ۳۰ روز اخیر — برای نمودار."""
    m = _main()
    with m._conn() as c:
        rows = c.execute(
            "SELECT date(paid_at) AS day, SUM(amount_toman) AS rev, COUNT(*) AS cnt "
            "FROM orders WHERE status='paid' AND paid_at >= date('now','-30 days') "
            "GROUP BY date(paid_at) ORDER BY day"
        ).fetchall()
    return {
        "labels": [r[0] for r in rows],
        "revenue": [int(r[1] or 0) for r in rows],
        "orders": [int(r[2] or 0) for r in rows],
    }

@app.get("/api/analytics/subscription-stats")
async def analytics_sub_stats(request: Request, _: None = Depends(require_auth)):
    """تفکیک اشتراک‌ها."""
    m = _main()
    with m._conn() as c:
        active = c.execute("SELECT COUNT(*) FROM subscriptions WHERE status='active'").fetchone()[0]
        expired = c.execute("SELECT COUNT(*) FROM subscriptions WHERE status='expired'").fetchone()[0]
        pending = c.execute("SELECT COUNT(*) FROM subscriptions WHERE status='pending'").fetchone()[0]
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    nosub = max(0, total_users - active - expired - pending)
    return {
        "active": active,
        "expired": expired,
        "pending": pending,
        "no_subscription": nosub,
        "total_users": total_users,
    }

@app.get("/api/analytics/audit-log")
async def analytics_audit_log(request: Request, limit: int = 100, offset: int = 0,
                              action: str = None, _: None = Depends(require_auth)):
    """لاگ فعالیت‌ها با فیلتر و صفحه‌بندی."""
    m = _main()
    # PATCH (TEST-G9-ANALYTICS FIX-D): clamp limit/offset to prevent DoS
    # (negative limit would mean "no limit" in SQLite — return ALL rows).
    limit = max(1, min(int(limit), 500))
    offset = max(0, int(offset))
    try:
        with m._conn() as c:
            # PATCH (TEST-G9-ANALYTICS FIX-D): use `action LIKE ?` (substring
            # match) for consistency with `/api/audit-log` (which uses LIKE).
            # Previously `action = ?` meant exact match — a UI typo or partial
            # action name returned 0 results, surprising the user.
            if action:
                rows = c.execute(
                    "SELECT * FROM logs WHERE action LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?",
                    (f"%{action}%", limit, offset)
                ).fetchall()
                total = c.execute("SELECT COUNT(*) FROM logs WHERE action LIKE ?",
                                  (f"%{action}%",)).fetchone()[0]
            else:
                rows = c.execute(
                    "SELECT * FROM logs ORDER BY id DESC LIMIT ? OFFSET ?",
                    (limit, offset)
                ).fetchall()
                total = c.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
    except sqlite3.OperationalError as e:
        # PATCH (TEST-G9-ANALYTICS FIX-D): defensive like `/api/audit-log`
        print(f"❌ [analytics_audit_log] OperationalError: {e}")
        return {"logs": [], "total": 0, "limit": limit, "offset": offset,
                "error": "logs table not found"}
    except Exception as e:
        print(f"❌ [analytics_audit_log] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")
    return {
        "logs": [
            {
                "id": r["id"],
                "actor_id": r["actor_id"],
                "action": r["action"],
                "details": r["details"],
                "created_at": r["created_at"],
            }
            for r in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }

@app.get("/api/analytics/export")
async def analytics_export(request: Request, format: str = "csv",
                           _: None = Depends(require_auth)):
    """خروجی CSV یا JSON از درآمد.

    PATCH (TEST-G9-ANALYTICS FIX-E): قبلاً فقط CSV خروجی می‌داد. حالا
    پارامتر `format=csv|json` رو هم پشتیبانی می‌کنه. JSON شامل overview
    stats هم هست (MRR, total_users, active_subscriptions, daily_revenue)
    تا با توضیحات task «Export CSV/JSON of stats» هماهنگ باشه.
    """
    import csv, io
    import json as _json
    from fastapi.responses import StreamingResponse, JSONResponse
    m = _main()
    fmt = (format or "csv").strip().lower()
    if fmt not in ("csv", "json"):
        raise HTTPException(400, "format باید csv یا json باشد.")
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT order_no, user_id, plan, amount_toman, amount_usdt, status, "
                "discount_code, discount_percent, pay_method, created_at, paid_at "
                "FROM orders ORDER BY id DESC LIMIT 10000"
            ).fetchall()
            # PATCH (TEST-G9-ANALYTICS FIX-E): also gather overview stats for JSON
            if fmt == "json":
                mrr_row = c.execute(
                    "SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status='paid' "
                    "AND paid_at >= date('now','-30 days')"
                ).fetchone()
                total_revenue = c.execute(
                    "SELECT COALESCE(SUM(amount_toman),0) FROM orders WHERE status='paid'"
                ).fetchone()[0]
                total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                active_subs = c.execute(
                    "SELECT COUNT(*) FROM subscriptions WHERE status='active'"
                ).fetchone()[0]
                daily_rev = c.execute(
                    "SELECT date(paid_at) AS day, SUM(amount_toman) AS rev, COUNT(*) AS cnt "
                    "FROM orders WHERE status='paid' AND paid_at >= date('now','-30 days') "
                    "GROUP BY date(paid_at) ORDER BY day"
                ).fetchall()
    except sqlite3.OperationalError as e:
        print(f"❌ [analytics_export] OperationalError: {e}")
        raise HTTPException(500, "خطای پایگاه داده — با پشتیبانی تماس بگیرید.")
    except Exception as e:
        print(f"❌ [analytics_export] error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطای سمت سرور — با پشتیبانی تماس بگیرید.")

    orders = [dict(r) for r in rows]

    if fmt == "json":
        payload = {
            "generated_at": time.time(),
            "overview": {
                "mrr_30d_toman": int(mrr_row[0] if mrr_row else 0),
                "total_revenue_toman": int(total_revenue),
                "total_users": total_users,
                "active_subscriptions": active_subs,
                "daily_revenue": [
                    {"day": r["day"], "revenue": int(r["rev"] or 0), "orders": int(r["cnt"] or 0)}
                    for r in daily_rev
                ],
            },
            "orders": orders,
        }
        return JSONResponse(
            payload,
            headers={"Content-Disposition": "attachment; filename=cianet_stats.json"},
        )

    # CSV path (default)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["order_no", "user_id", "plan", "amount_toman", "amount_usdt",
                     "status", "discount_code", "discount_percent", "pay_method",
                     "created_at", "paid_at"])
    for r in orders:
        safe_row = []
        for val in r.values():
            s = str(val) if val is not None else ""
            if s.startswith(("=", "+", "-", "@")):
                s = "'" + s
            safe_row.append(s)
        writer.writerow(safe_row)
    output.seek(0)
    # v2.10.0: UTF-8 BOM برای Excel (Persian text درست نشون داده بشه)
    csv_data = "\ufeff" + output.getvalue()
    return StreamingResponse(
        iter([csv_data]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=cianet_orders.csv"}
    )

# ─── End Phase 3 ────────────────────────────────────────────────────────


# ─── v2.9.8: Phase 4 — Iranian payment gateway (Zarinpal) ──────────────

def _safe_gateway_error(err: str, endpoint: str) -> str:
    """v2.14.2 (BUG-23w sweep / §17.3): errorهای درگاه پرداخت ممکن است متنِ
    استثنا یا پاسخِ خام API را داشته باشند (مثل «zarinpal_request_failed:
    ...» یا «zarinpal_error: {...}» که از main.py می‌آیند). اینها نباید به
    کلاینت برسند — جزئیات فقط در لاگ سرور، پیام عمومی فارسی به کلاینت."""
    if err and any(k in err for k in ("request_failed", "zarinpal_error:", "zibal_error:")):
        print(f"❌ [{endpoint}] gateway error: {err}")
        return "خطا در ارتباط با درگاه پرداخت — با پشتیبانی تماس بگیرید."
    return err


@app.post("/api/payment/zarinpal/create/{order_id}")
async def zarinpal_create_payment(order_id: int, request: Request,
                                 _: None = Depends(require_user_csrf)):
    """غیرفعال: پرداخت فقط کریپتویی است."""
    uid = require_user_auth(request)
    raise HTTPException(400, "پرداخت فقط با ارز دیجیتال (تتر) انجام می‌شود.")
    m = _main()
    order = m.get_order(order_id)
    if not order or order["user_id"] != uid:
        raise HTTPException(404, "فاکتور پیدا نشد")
    if order["status"] != "pending":
        raise HTTPException(400, "این فاکتور قابل پرداخت نیست")
    # v2.10.0: اگه PANEL_URL ست شده، از اون استفاده کن (برای reverse proxy)
    import os as _os
    panel_url = (_os.environ.get("PANEL_URL") or "").strip().rstrip("/")
    if panel_url:
        callback_url = f"{panel_url}/api/payment/zarinpal/callback"
    else:
        callback_url = str(request.url_for("zarinpal_callback"))
    result = await asyncio.to_thread(m.create_zarinpal_payment, order_id, callback_url)
    # v2.23.9 (AUDIT-47 51-b#3): توابع درگاه sync اند (urlopen با timeout=15)
    # و پنلِ embed روی همان event loopِ بات اجرا می‌شود — فراخوانیِ مستقیم
    # کلِ بات را تا ۱۵ ثانیه فریز می‌کرد (همان کلاسِ Task 45).
    if result.get("ok"):
        return {"ok": True, "url": result["url"]}
    # v2.14.2 (BUG-23w): جزئیات استثنا/پاسخ خام درگاه به detail نچکه
    raise HTTPException(400, _safe_gateway_error(result.get("error", "zarinpal_failed"), "zarinpal_create"))

# v2.12.9 (QA-USER): صفحات فارسی HTML به‌جای JSON خام برای کاربرِ غیرتکنیکال.
# قبل از این patch، کاربر بعد از پرداخت Zarinpal/Zibal یه صفحه‌ی سفید با
# JSON خام می‌دید — حالا یه صفحه‌ی حرفه‌ای فارسی می‌بینه و توی تلگرام هم
# تایید می‌گیره.
# v2.12.10 (QA2-EXPERT/QA2-DEBUG UX2): ref_id و reason با html.escape
# پوشانده می‌شن تا اگه Zarinpal/Zibal رشته‌ی حاوی HTML کاراکتر برگردوند،
# صفحه XSS نشه. None هم به‌جای نمایش «None»، «-» نشون داده می‌شه.
from starlette.responses import HTMLResponse as _HTMLResponse
import html as _html_module

def _safe_ref(ref_id) -> str:
    """v2.12.10: ref_id رو به‌صورت امن برای HTML escape کن."""
    if ref_id is None:
        return "-"
    return _html_module.escape(str(ref_id), quote=True)

def _safe_reason(reason) -> str:
    """v2.12.10: reason رو به‌صورت امن برای HTML escape کن."""
    if reason is None:
        return ""
    return _html_module.escape(str(reason), quote=True)

def _payment_success_html(ref_id: str) -> _HTMLResponse:
    _ref = _safe_ref(ref_id)
    return _HTMLResponse(f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>پرداخت موفق — CiaNet Self</title>
<style>
body {{ font-family: 'Vazirmatn', Tahoma, sans-serif; background: #f0f4f8;
  display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }}
.card {{ background: white; padding: 40px; border-radius: 16px; max-width: 420px;
  text-align: center; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }}
.ok {{ width: 80px; height: 80px; background: #10b981; border-radius: 50%;
  margin: 0 auto 20px; display: flex; align-items: center; justify-content: center;
  color: white; font-size: 48px; font-weight: bold; }}
h1 {{ color: #10b981; margin: 0 0 12px; font-size: 24px; }}
p {{ color: #475569; line-height: 1.7; margin: 8px 0; }}
.ref {{ background: #f1f5f9; padding: 12px; border-radius: 8px; font-family: monospace;
  font-size: 14px; color: #1e293b; margin: 16px 0; direction: ltr; }}
.note {{ color: #64748b; font-size: 13px; margin-top: 20px; }}
</style></head><body><div class="card">
<div class="ok">✓</div>
<h1>پرداخت شما با موفقیت ثبت شد</h1>
<p>اشتراک شما فعال شد.</p>
<div class="ref">کد پیگیری: {_ref}</div>
<p class="note">می‌توانید این صفحه را ببندید و به ربات تلگرام برگردید.<br>
پیام تایید نیز برای شما در تلگرام ارسال شد.</p>
</div></body></html>""")

def _payment_failed_html(reason: str) -> _HTMLResponse:
    _r = _safe_reason(reason)
    return _HTMLResponse(f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>پرداخت ناموفق — CiaNet Self</title>
<style>
body {{ font-family: 'Vazirmatn', Tahoma, sans-serif; background: #f0f4f8;
  display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }}
.card {{ background: white; padding: 40px; border-radius: 16px; max-width: 420px;
  text-align: center; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }}
.x {{ width: 80px; height: 80px; background: #ef4444; border-radius: 50%;
  margin: 0 auto 20px; display: flex; align-items: center; justify-content: center;
  color: white; font-size: 48px; font-weight: bold; }}
h1 {{ color: #ef4444; margin: 0 0 12px; font-size: 24px; }}
p {{ color: #475569; line-height: 1.7; margin: 8px 0; }}
.reason {{ background: #fef2f2; padding: 12px; border-radius: 8px; color: #991b1b;
  margin: 16px 0; }}
.note {{ color: #64748b; font-size: 13px; margin-top: 20px; }}
</style></head><body><div class="card">
<div class="x">✕</div>
<h1>پرداخت ناموفق</h1>
<div class="reason">{_r}</div>
<p class="note">اگر مبلغ از حسابتان کسر شده، در سریع‌ترین زمان ممکن بازمی‌گردد.<br>
در صورت نیاز با پشتیبانی در تلگرام تماس بگیرید.</p>
</div></body></html>""", status_code=400)

def _payment_already_processed_html() -> _HTMLResponse:
    return _HTMLResponse("""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>پرداخت قبلاً ثبت شده — CiaNet Self</title>
<style>
body { font-family: 'Vazirmatn', Tahoma, sans-serif; background: #f0f4f8;
  display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }
.card { background: white; padding: 40px; border-radius: 16px; max-width: 420px;
  text-align: center; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
.i { width: 80px; height: 80px; background: #3b82f6; border-radius: 50%;
  margin: 0 auto 20px; display: flex; align-items: center; justify-content: center;
  color: white; font-size: 48px; font-weight: bold; }
h1 { color: #3b82f6; margin: 0 0 12px; font-size: 24px; }
p { color: #475569; line-height: 1.7; }
</style></head><body><div class="card">
<div class="i">i</div>
<h1>این پرداخت قبلاً ثبت شده</h1>
<p>لازم نیست دوباره پرداخت کنید.<br>اشتراک شما از قبل فعال است.</p>
</div></body></html>""")


def _payment_overpay_credited_html(amount_toman: int, ref_id: str) -> _HTMLResponse:
    """v2.23.2 (AUDIT-45/②): پرداختِ دوم روی فاکتورِ تسویه‌شده — مبلغ به
    کیف پول کاربر واریز شده (نه گم‌شده)."""
    try:
        amt = f"{amount_toman:,}".replace(",", "،")
    except Exception:
        amt = str(amount_toman)
    return _HTMLResponse(f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>پرداخت به کیف پول شما واریز شد — CiaNet Self</title>
<style>
body {{ font-family: 'Vazirmatn', Tahoma, sans-serif; background: #f0f4f8;
  display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }}
.card {{ background: white; padding: 40px; border-radius: 16px; max-width: 460px;
  text-align: center; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }}
.i {{ width: 80px; height: 80px; background: #16a34a; border-radius: 50%;
  margin: 0 auto 20px; display: flex; align-items: center; justify-content: center;
  color: white; font-size: 44px; font-weight: bold; }}
h1 {{ color: #16a34a; margin: 0 0 12px; font-size: 22px; }}
p {{ color: #475569; line-height: 1.8; }}
.code {{ direction: ltr; font-family: monospace; background: #f1f5f9;
  border-radius: 8px; padding: 4px 10px; display: inline-block; }}
</style></head><body><div class="card">
<div class="i">✓</div>
<h1>پرداخت شما به کیف پول واریز شد</h1>
<p>این فاکتور قبلاً پرداخت شده بود، ولی پرداخت دوم شما دریافت شد.<br>
مبلغ <b>{amt} تومان</b> به کیف پول حساب شما اضافه شد و برای
تمدید یا خرید بعدی قابل استفاده است.<br>
<span class="code">{_html_module.escape(str(ref_id or "-"))}</span></p>
</div></body></html>""")

@app.get("/api/payment/zarinpal/callback")
async def zarinpal_callback(request: Request, Authority: str = "", Status: str = ""):
    """callback Zarinpal بعد از پرداخت."""
    m = _main()
    if Status != "OK":
        # v2.12.9 (QA-USER): صفحه‌ی فارسی HTML به‌جای JSON خام
        return _payment_failed_html("پرداخت لغو شد یا ناموفق بود.")
    # پیدا کردن سفارش با authority
    with m._conn() as c:
        row = c.execute("SELECT * FROM orders WHERE txid = ?", (Authority,)).fetchone()
    if not row:
        return _payment_failed_html("سفارش پیدا نشد. لطفاً با پشتیبانی تماس بگیرید.")
    order = dict(row)
    amount = int(order["amount_toman"])
    verify_result = await asyncio.to_thread(m.verify_zarinpal_payment, Authority, amount)
    # v2.23.9 (AUDIT-47 51-b#3): verify هم sync است — to_thread مثل create.
    if verify_result.get("ok"):
        # v2.10.0: idempotent — WHERE status='pending' برای جلوگیری از double-callback
        with m._conn_immediate() as c:
            cur = c.execute(
                "UPDATE orders SET status = 'paid', pay_method = 'zarinpal', paid_at = ? "
                "WHERE id = ? AND status = 'pending'",
                (m._now(), order["id"]),
            )
            if cur.rowcount == 0:
                # v2.23.2 (AUDIT-45/② — MED): پولِ کاربر در درگاه قبض
                # (verify موفق) شده ولی فاکتور دیگر pending نیست — قبلاً
                # فقط صفحهٔ «قبلاً پرداخت شده» می‌داد و پول هیچ‌جا واریز
                # نمی‌شد (capture-but-never-credited). حالا مبلغ اتمیک به
                # کیف پول کاربر واریز می‌شود (idempotent روی authority)
                # تا برای تمدید/خرید بعدی قابل مصرف باشد.
                _cred = m.credit_gateway_capture(
                    int(order["user_id"]), amount, "zarinpal",
                    tx_ref=str(Authority or ""),
                )
                if _cred.get("ok"):
                    try:
                        await m._notify_user_async(int(order["user_id"]),
                            f"💳 این فاکتور قبلاً پرداخت شده بود، ولی پرداخت دوم شما از درگاه دریافت شد.\n\n"
                            f"💰 {m.fa_digits(amount)} تومان به کیف پول شما واریز شد "
                            f"(کد پیگیری: {verify_result.get('ref_id', '-')}).\n"
                            f"موجودی برای تمدید/خرید بعدی قابل استفاده است.")
                    except Exception as _e:
                        print(f"⚠️ [zarinpal_callback] overpay notify failed: {_e}", flush=True)
                    return _payment_overpay_credited_html(
                        amount, str(verify_result.get("ref_id", "-")))
                return _payment_already_processed_html()
        plan_name = order["plan"]
        pricing = m.get_pricing(plan_name)
        days = int(pricing["duration_days"] or 30) if pricing else 30
        if plan_name == getattr(m, "DEDICATED_BOT_PLAN", "ربات اختصاصی"):
            m.log_action(order["user_id"], "dedicated_bot_paid_gateway", f"order={order['id']}")
        else:
            # v2.23.9 (AUDIT-47 51-a#6): تحویلِ جبران‌پذیر — فاکتور بالای این
            # نقطه paid/کامیت شده؛ اگر create_subscription شکست بخورد قبلاً
            # کاربر بعد از کسرِ پول ۵۰۰ می‌دید و فاکتورِ paid بدونِ اشتراک
            # می‌ماند. حالا مبلغ با همان tx_ref درگاه به کیف پول واریز می‌شود
            # (credit_gateway_capture روی ref اتمیک است؛ re-callback هم‌زمان
            # با این مسیر دوباره واریز نمی‌کند — همان ref).
            try:
                m.create_subscription(order["user_id"], plan_name, days)
            except Exception as _se:
                print(f"⚠️ [zarinpal_callback] create_subscription failed: {_se}", flush=True)
                _cred = m.credit_gateway_capture(
                    int(order["user_id"]), amount, "zarinpal",
                    tx_ref=str(Authority or ""),
                )
                try:
                    await m._notify_user_async(int(order["user_id"]),
                        "✅ پرداخت شما دریافت شد ولی فعال‌سازیِ خودکارِ اشتراک موقتاً ناموفق بود.\n\n"
                        f"💰 {m.fa_digits(amount)} تومان به کیف پول شما واریز شد "
                        f"(کد پیگیری: {verify_result.get('ref_id', '-')}) — می‌توانید همین "
                        "مبلغ را برای فعال‌سازی/تمدید از کیف پول خرج کنید. از دردسر "
                        "واقع‌آمده پوزش می‌خواهیم.")
                except Exception as _ne:
                    print(f"⚠️ [zarinpal_callback] subfail notify failed: {_ne}", flush=True)
                return _payment_success_html(verify_result.get("ref_id", "-"))
        # v2.17.0: اگر فاکتورِ دسته‌جمعی بود، لایسنس‌های اعضا را بساز/بفرست
        try:
            m.maybe_fulfill_group_order(order_id=order["id"])
        except Exception as _ge:
            print(f"⚠️ [zarinpal_callback] group fulfill failed: {_ge}")
        # v2.12.9 (QA-USER): تاییدِ تلگرامیِ فارسی به کاربر
        try:
            plan_label = pricing.get("label") if pricing else plan_name
            await m._notify_user_async(int(order["user_id"]),
                f"✅ پرداخت شما با موفقیت ثبت شد!\n\n"
                f"🧾 پلن: {plan_label or plan_name}\n"
                f"📅 مدت: {days} روز\n"
                f"💳 روش: Zarinpal\n"
                f"🔢 کد پیگیری: {verify_result.get('ref_id', '-')}\n\n"
                f"اشتراک شما فعال شد. لطفاً در ربات دوباره /start بزنید.")
        except Exception as _e:
            print(f"⚠️ [zarinpal_callback] notify user failed: {_e}", flush=True)
        return _payment_success_html(verify_result.get("ref_id", "-"))
    # v2.14.2 (BUG-23w): متن استثنای verify به صفحه‌ی HTML کاربر نچکه
    return _payment_failed_html(_safe_gateway_error(verify_result.get("error", "verify_failed"), "zarinpal_callback"))

@app.post("/api/user/auto-renew")
async def toggle_auto_renew(request: Request, _: None = Depends(require_user_csrf)):
    """فعال/غیرفعال‌کردن تمدید خودکار از کیف پول.
    v2.12.10: این endpoint فقط فلگ auto_renew_enabled رو toggle می‌کنه —
    خودِ تمدید در _expiry_loopِ ربات (ساعتی) انجام می‌شه. قبلاً این endpoint
    همون لحظه auto_renew_subscription رو صدا می‌زد که یعنی کاربر با فعال‌کردن،
    بلافاصله پول می‌داد و یه اشتراک جدید می‌ساخت — یعنی toggle واقعاً
    "buy now" بود. حالا درست شده.
    """
    uid = require_user_auth(request)
    m = _main()
    try:
        req = await request.json()
    except Exception:
        req = {}
    enable = bool(req.get("enable", True))
    if enable:
        raise HTTPException(400, "تمدید خودکار از موجودی کیف پول غیرفعال است — پرداخت فقط با تتر (کریپتو) انجام می‌شود.")
    ok = m.set_auto_renew_enabled(uid, enable)
    enabled = m.get_auto_renew_enabled(uid)
    return {
        "ok": ok,
        "auto_renew_enabled": enabled,
        "message": (
            "تمدید خودکار فعال شد" if enabled
            else "تمدید خودکار غیرفعال شد"
        ),
    }

@app.get("/api/user/auto-renew")
async def get_auto_renew(request: Request):
    """v2.12.10: گرفتن وضعیت auto-renewal."""
    uid = require_user_auth(request)
    m = _main()
    return {"auto_renew_enabled": m.get_auto_renew_enabled(uid)}

# ─── End Phase 4 ────────────────────────────────────────────────────────


# ─── v2.9.9: Phase 5 — Scheduling + Auto-reply + Affiliate ──────────────

@app.get("/api/user/scheduled-messages")
async def list_sched_msgs(request: Request):
    """لیست پیام‌های زمان‌بندی‌شده‌ی کاربر."""
    uid = require_user_auth(request)
    m = _main()
    msgs = m.list_scheduled_messages(uid)
    return {"messages": msgs}

@app.post("/api/user/scheduled-messages")
async def create_sched_msg(request: Request, _: None = Depends(require_user_csrf)):
    """ساخت پیام زمان‌بندی‌شده."""
    from pydantic import BaseModel
    uid = require_user_auth(request)
    m = _main()
    # v2.23.9 (AUDIT-47 51-a#8): بدنهٔ خراب/ناقص → 400 نه 500 (الگوی
    # toggle_auto_renew) — این اندپوینت‌ها با curl قابل فراخوانی‌اند.
    try:
        req = await request.json()
    except Exception:
        raise HTTPException(400, "بدنهٔ درخواست باید JSON معتبر باشد")
    missing = [k for k in ("tag", "chat_id", "text", "scheduled_at") if k not in req]
    if missing:
        raise HTTPException(400, f"فیلدهای الزام در بدنه نیست: {missing}")
    # v2.14.2 (BUG-2w): مالکیت tag قبل از create چک شود — قبلاً req["tag"]
    # بدون هیچ چکی به create_scheduled_message پاس می‌شد و هر دارنده‌ی
    # لایسنس می‌توانست از سلف‌بات دیگران پیام زمان‌بندی‌شده بسازد
    # (cross-tenant impersonation). الگوی چک مثل live-session (user_start_live_session).
    cfg = m.load_config()
    acc = cfg.get(req["tag"])
    if not acc:
        raise HTTPException(404, "اکانت پیدا نشد")
    # v2.14.2 (P2-1 flag / §20.1): OWNER طبق قوانین هرگز بلاک نمی‌شود —
    # درست مثل چکِ داخل main.create_scheduled_message/create_auto_reply.
    if not (m.account_belongs_to(acc, req["tag"], uid) or m.is_owner_bypass(uid)):
        raise HTTPException(403, "این اکانت متعلق به شما نیست")
    result = m.create_scheduled_message(uid, req["tag"], req["chat_id"],
                                          req["text"], req["scheduled_at"])
    return result

@app.delete("/api/user/scheduled-messages/{msg_id}")
async def delete_sched_msg(msg_id: int, request: Request, _: None = Depends(require_user_csrf)):
    """حذف پیام زمان‌بندی‌شده."""
    uid = require_user_auth(request)
    m = _main()
    ok = m.delete_scheduled_message(msg_id, uid)
    return {"ok": ok}

@app.get("/api/user/auto-replies")
async def list_auto_replies_api(request: Request):
    """لیست auto-replies."""
    uid = require_user_auth(request)
    m = _main()
    return {"replies": m.list_auto_replies(uid)}

@app.post("/api/user/auto-replies")
async def create_auto_reply_api(request: Request, _: None = Depends(require_user_csrf)):
    """ساخت auto-reply."""
    uid = require_user_auth(request)
    m = _main()
    # v2.23.9 (AUDIT-47 51-a#8): بدنهٔ خراب/ناقص → 400 نه 500.
    try:
        req = await request.json()
    except Exception:
        raise HTTPException(400, "بدنهٔ درخواست باید JSON معتبر باشد")
    missing = [k for k in ("tag", "keyword", "reply") if k not in req]
    if missing:
        raise HTTPException(400, f"فیلدهای الزام در بدنه نیست: {missing}")
    # v2.14.2 (BUG-2w): مالکیت tag قبل از create چک شود — مثل scheduled-messages.
    cfg = m.load_config()
    acc = cfg.get(req["tag"])
    if not acc:
        raise HTTPException(404, "اکانت پیدا نشد")
    # v2.14.2 (P2-1 flag / §20.1): OWNER طبق قوانین هرگز بلاک نمی‌شود —
    # درست مثل چکِ داخل main.create_scheduled_message/create_auto_reply.
    if not (m.account_belongs_to(acc, req["tag"], uid) or m.is_owner_bypass(uid)):
        raise HTTPException(403, "این اکانت متعلق به شما نیست")
    return m.create_auto_reply(uid, req["tag"], req["keyword"], req["reply"])

@app.delete("/api/user/auto-replies/{reply_id}")
async def delete_auto_reply_api(reply_id: int, request: Request, _: None = Depends(require_user_csrf)):
    """حذف auto-reply."""
    uid = require_user_auth(request)
    m = _main()
    ok = m.delete_auto_reply(reply_id, uid)
    return {"ok": ok}

@app.get("/api/user/affiliate/stats")
async def affiliate_stats_api(request: Request):
    """آمار affiliate کاربر."""
    uid = require_user_auth(request)
    m = _main()
    return m.affiliate_stats(uid)

@app.get("/api/user/affiliate/commissions")
async def affiliate_commissions_api(request: Request):
    """لیست کمیسیون‌های affiliate."""
    uid = require_user_auth(request)
    m = _main()
    return {"commissions": m.list_affiliate_commissions(uid)}

# ─── End Phase 5 ────────────────────────────────────────────────────────


# v2.10.2: Zibal gateway
@app.post("/api/payment/zibal/create/{order_id}")
async def zibal_create_payment(order_id: int, request: Request,
                               _: None = Depends(require_user_csrf)):
    uid = require_user_auth(request)
    raise HTTPException(400, "پرداخت فقط با ارز دیجیتال (تتر) انجام می‌شود.")
    m = _main()
    order = m.get_order(order_id)
    if not order or order["user_id"] != uid:
        raise HTTPException(404, "فاکتور پیدا نشد")
    if order["status"] != "pending":
        raise HTTPException(400, "قابل پرداخت نیست")
    import os as _os
    panel_url = (_os.environ.get("PANEL_URL") or "").strip().rstrip("/")
    cb = f"{panel_url}/api/payment/zibal/callback" if panel_url else str(request.url_for("zibal_callback"))
    result = await asyncio.to_thread(m.create_zibal_payment, order_id, cb)
    # v2.23.9 (AUDIT-47 51-b#3): مثل زرین‌پال — شبکهٔ blocking خارج از loop.
    if result.get("ok"):
        return {"ok": True, "url": result["url"]}
    # v2.14.2 (BUG-23w): جزئیات استثنا/پاسخ خام درگاه به detail نچکه
    raise HTTPException(400, _safe_gateway_error(result.get("error", "zibal_failed"), "zibal_create"))

@app.get("/api/payment/zibal/callback")
async def zibal_callback(request: Request, trackId: str = "", status: str = ""):
    m = _main()
    if status not in ("1", "100"):
        # v2.12.9 (QA-USER): صفحه‌ی فارسی HTML به‌جای JSON خام
        return _payment_failed_html("پرداخت لغو شد یا ناموفق بود.")
    with m._conn() as c:
        row = c.execute("SELECT * FROM orders WHERE txid = ?", (trackId,)).fetchone()
    if not row:
        return _payment_failed_html("سفارش پیدا نشد. لطفاً با پشتیبانی تماس بگیرید.")
    order = dict(row)
    amount = int(order["amount_toman"])
    verify_result = await asyncio.to_thread(m.verify_zibal_payment, trackId, amount)
    # v2.23.9 (AUDIT-47 51-b#3): مثل زرین‌پال — شبکهٔ blocking خارج از loop.
    if verify_result.get("ok"):
        with m._conn_immediate() as c:
            cur = c.execute(
                "UPDATE orders SET status = 'paid', pay_method = 'zibal', paid_at = ? "
                "WHERE id = ? AND status = 'pending'",
                (m._now(), order["id"]),
            )
            if cur.rowcount == 0:
                # v2.23.2 (AUDIT-45/② — MED): همان فیکس زرین‌پال — پولِ
                # قبض‌شده در درگاه نباید گم شود؛ به کیف پول واریز می‌شود.
                _cred = m.credit_gateway_capture(
                    int(order["user_id"]), amount, "zibal",
                    tx_ref=str(trackId or ""),
                )
                if _cred.get("ok"):
                    try:
                        await m._notify_user_async(int(order["user_id"]),
                            f"💳 این فاکتور قبلاً پرداخت شده بود، ولی پرداخت دوم شما از درگاه دریافت شد.\n\n"
                            f"💰 {m.fa_digits(amount)} تومان به کیف پول شما واریز شد "
                            f"(کد پیگیری: {verify_result.get('ref_id', '-')}).\n"
                            f"موجودی برای تمدید/خرید بعدی قابل استفاده است.")
                    except Exception as _e:
                        print(f"⚠️ [zibal_callback] overpay notify failed: {_e}", flush=True)
                    return _payment_overpay_credited_html(
                        amount, str(verify_result.get("ref_id", "-")))
                return _payment_already_processed_html()
        plan_name = order["plan"]
        pricing = m.get_pricing(plan_name)
        days = int(pricing["duration_days"] or 30) if pricing else 30
        if plan_name == getattr(m, "DEDICATED_BOT_PLAN", "ربات اختصاصی"):
            m.log_action(order["user_id"], "dedicated_bot_paid_gateway", f"order={order['id']}")
        else:
            # v2.23.9 (AUDIT-47 51-a#6): تحویلِ جبران‌پذیر — همان فیکسِ
            # زرین‌پال؛ tx_ref همان trackId است تا re-callback دوباره واریز
            # نکند (credit_gateway_capture روی ref اتمیک است).
            try:
                m.create_subscription(order["user_id"], plan_name, days)
            except Exception as _se:
                print(f"⚠️ [zibal_callback] create_subscription failed: {_se}", flush=True)
                _cred = m.credit_gateway_capture(
                    int(order["user_id"]), amount, "zibal",
                    tx_ref=str(trackId or ""),
                )
                try:
                    await m._notify_user_async(int(order["user_id"]),
                        "✅ پرداخت شما دریافت شد ولی فعال‌سازیِ خودکارِ اشتراک موقتاً ناموفق بود.\n\n"
                        f"💰 {m.fa_digits(amount)} تومان به کیف پول شما واریز شد "
                        f"(کد پیگیری: {verify_result.get('ref_id', '-')}) — می‌توانید همین "
                        "مبلغ را برای فعال‌سازی/تمدید از کیف پول خرج کنید. از دردسر "
                        "واقع‌آمده پوزش می‌خواهیم.")
                except Exception as _ne:
                    print(f"⚠️ [zibal_callback] subfail notify failed: {_ne}", flush=True)
                return _payment_success_html(verify_result.get("ref_id", "-"))
        # v2.17.0: اگر فاکتورِ دسته‌جمعی بود، لایسنس‌های اعضا را بساز/بفرست
        try:
            m.maybe_fulfill_group_order(order_id=order["id"])
        except Exception as _ge:
            print(f"⚠️ [zibal_callback] group fulfill failed: {_ge}")
        # v2.12.9 (QA-USER): تاییدِ تلگرامیِ فارسی به کاربر
        try:
            plan_label = pricing.get("label") if pricing else plan_name
            await m._notify_user_async(int(order["user_id"]),
                f"✅ پرداخت شما با موفقیت ثبت شد!\n\n"
                f"🧾 پلن: {plan_label or plan_name}\n"
                f"📅 مدت: {days} روز\n"
                f"💳 روش: Zibal\n"
                f"🔢 کد پیگیری: {verify_result.get('ref_id', '-')}\n\n"
                f"اشتراک شما فعال شد. لطفاً در ربات دوباره /start بزنید.")
        except Exception as _e:
            print(f"⚠️ [zibal_callback] notify user failed: {_e}", flush=True)
        return _payment_success_html(verify_result.get("ref_id", "-"))
    # v2.14.2 (BUG-23w): متن استثنای verify به صفحه‌ی HTML کاربر نچکه
    return _payment_failed_html(_safe_gateway_error(verify_result.get("error", "verify_failed"), "zibal_callback"))

# ─── v2.8.5: Account Settings + Chat API ─────────────────────────────
# این endpoint‌ها به Telethon client زنده نیاز دارند — فقط وقتی کار می‌کنند
# که web_panel در همین پروسه‌ی selfbot اجرا شود (embed mode).

class AccountSettingsUpdate(BaseModel):
    phone: Optional[str] = None
    api_id: Optional[int] = None
    api_hash: Optional[str] = None
    proxy: Optional[dict] = None
    disabled: Optional[bool] = None

class SendMessageRequest(BaseModel):
    text: str

def _get_live_client(request: Request, tag: str = None):
    """گرفتن Telethon client زنده برای tag فعال (یا tag داده‌شده)."""
    uid = require_user_auth(request)
    token = request.cookies.get("cianet_user_session")
    if not token or token not in _user_sessions:
        raise HTTPException(401, "Session نامعتبر")
    s = _user_sessions[token]
    active_tag = tag or s.get("active_tag")
    if not active_tag:
        raise HTTPException(400, "هیچ اکانتی در live session انتخاب نشده — اول /api/user/live-session را POST کن")
    m = _main()
    cfg = m.load_config()
    acc = cfg.get(active_tag)
    if not acc:
        raise HTTPException(404, "اکانت پیدا نشد")
    if not m.account_belongs_to(acc, active_tag, uid):
        raise HTTPException(403, "این اکانت متعلق به شما نیست")
    entry = getattr(m, "ACCOUNTS", {}).get(active_tag)
    if entry is None:
        raise HTTPException(503, "اکانت در حال حاضر متصل نیست — صبر کن یا /start بزن")
    # v2.23.8 (AUDIT-47 51-a#1): الگوی درست entry.bot.client است (همان admin.py
    # و core.py) — قبلاً getattr(entry,"client") روی RunningAccount وجود ندارد
    # و به SelfBot-wrapper می‌افتاد که is_connected ندارد → هر ۵ اندپوینتِ
    # live-session از v2.8.5 همیشه ۵۰۳ می‌داد.
    bot = getattr(entry, "bot", None)
    client = getattr(bot, "client", None) if bot is not None else None
    # v2.23.8: is_connected متد است نه صفت — getattr بدونِ فراخوانی همیشه
    # truthy بود و کلاینتِ قطع‌شده را «وصل» می‌داد؛ فراخوانی با fallback.
    if client is None or not getattr(client, "is_connected", lambda: False)():
        raise HTTPException(503, "اکانت هنوز وصل نشده — صبر کن")
    return uid, active_tag, acc, client

@app.get("/api/user/account/settings")
async def user_get_account_settings(request: Request):
    """نمایش تنظیمات اکانت فعال در live session."""
    uid, tag, acc, client = _get_live_client(request)
    # اطلاعات از config.json + اطلاعات زنده از Telethon
    info = {
        "tag": tag,
        "phone": acc.get("phone"),
        "proxy": ({k: v for k, v in (acc.get("proxy") or {}).items() if k not in ("password", "pass", "secret")} if isinstance(acc.get("proxy"), dict) else None),
        "disabled": bool(acc.get("disabled")),
        "tg_user_id": acc.get("tg_user_id"),
        "tg_username": acc.get("tg_username"),
    }
    # اطلاعات زنده از Telethon
    try:
        me = await client.get_me()
        info["live_name"] = getattr(me, "first_name", None)
        info["live_last_name"] = getattr(me, "last_name", None)
        info["live_username"] = getattr(me, "username", None)
        info["live_phone"] = getattr(me, "phone", None)
        info["live_photo"] = bool(getattr(me, "photo", None))
    except Exception as e:
        # v2.14.2 (BUG-23w / §20.5): استثنای Telethon (ممکن است شامل شماره‌ی
        # تلفن/entity باشد) به کلاینت نشت نکند — فقط لاگ سرور + پیام عمومی.
        print(f"❌ [user_get_account_settings] live info error: {type(e).__name__}: {e}")
        info["live_error"] = "خطا در دریافت اطلاعات زنده — با پشتیبانی تماس بگیرید."
    return info

@app.patch("/api/user/account/settings")
async def user_update_account_settings(req: AccountSettingsUpdate, request: Request,
                                       _: None = Depends(require_user_csrf)):
    """به‌روزرسانی تنظیمات اکانت فعال در live session."""
    uid, tag, acc, client = _get_live_client(request)
    m = _main()
    cfg = m.load_config()
    if tag not in cfg:
        raise HTTPException(404, "اکانت در config نیست")
    changes = []
    if req.phone is not None:
        cfg[tag]["phone"] = req.phone
        changes.append("phone")
    if req.api_id is not None:
        cfg[tag]["api_id"] = req.api_id
        changes.append("api_id")
    if req.api_hash is not None:
        cfg[tag]["api_hash"] = req.api_hash
        changes.append("api_hash")
    if req.proxy is not None:
        # اعتبارسنجی فرمت پروکسی
        p = req.proxy
        if not isinstance(p, dict):
            raise HTTPException(400, "proxy باید dict باشد")
        # v2.23.9 (AUDIT-47 51-a#5): dict خالی یعنی «حذف پروکسی» — قبلاً
        # گزینهٔ «بدون پروکسی» فرانت‌اند null می‌فرستاد و req.proxy is None
        # یعنی شاخه اصلاً اجرا نمی‌شد (عمل بی‌اثر).
        if not p:
            if "proxy" in cfg[tag]:
                cfg[tag].pop("proxy", None)
                changes.append("proxy")
        else:
            # v2.23.9 (AUDIT-47 51-a#5): secret (mtproto) هم کلیدِ مجاز است و
            # ورودی با موجود merge می‌شود — قبلاً کل dict جایگزین می‌شد و چون GET
            # رمز/secret را استریپ می‌کند (ضد-نشت M-16)، فرانت‌اند مقدار خالی
            # می‌فرستاد → رمزِ ذخیره‌شده بی‌صدا پاک می‌شد؛ پروکسی mtproto هم به
            # socks5 بازنویسی می‌شد.
            valid_keys = {"proxy_type", "addr", "port", "rdns", "username", "password", "secret"}
            invalid = set(p.keys()) - valid_keys
            if invalid:
                raise HTTPException(400, f"کلیدهای نامعتبر در proxy: {invalid}. کلیدهای مجاز: {valid_keys}")
            if p.get("addr") and not m._is_safe_proxy_host(str(p.get("addr"))):
                raise HTTPException(400, "آدرس پروکسی نامعتبر است (IP داخلی/محلی مجاز نیست)")
            _pt = str(p.get("proxy_type") or "").strip().lower()
            if _pt and _pt not in ("socks5", "socks4", "http", "mtproto"):
                raise HTTPException(400, "نوع پروکسی نامعتبر است (socks5/socks4/http/mtproto)")
            if p.get("port") is not None:
                # v2.23.9 (AUDIT-47 51-a#9): بازهٔ ۱-۶۵۵۳۵ — مثل مسیر ادمین.
                try:
                    _port = int(p["port"])
                except (TypeError, ValueError):
                    raise HTTPException(400, "پورت پروکسی باید عدد باشد")
                if not (1 <= _port <= 65535):
                    raise HTTPException(400, "پورت پروکسی باید بین ۱ و ۶۵۵۳۵ باشد")
            existing_proxy = cfg[tag].get("proxy") if isinstance(cfg[tag].get("proxy"), dict) else {}
            merged = dict(existing_proxy)
            for _k, _v in p.items():
                if _k in ("password", "secret"):
                    # خالی/None یعنی «تغییر ندادم» (GET استریپ می‌کند؛ فرانت‌اند
                    # هرگز echo-back ندارد) — مقدارِ موجود حفظ می‌شود.
                    if isinstance(_v, str) and _v.strip():
                        merged[_k] = _v
                else:
                    merged[_k] = _v
            cfg[tag]["proxy"] = merged
            changes.append("proxy")
    if req.disabled is not None:
        cfg[tag]["disabled"] = req.disabled
        changes.append("disabled")
    if not changes:
        return {"ok": True, "changes": []}
    m.save_config(cfg)
    return {"ok": True, "changes": changes, "note": "برای اعمال تغییرات proxy/api_id، restart سرویس لازم است"}

@app.get("/api/user/chats")
async def user_list_chats(request: Request, limit: int = 50):
    """لیست چت‌های اخیر اکانت فعال."""
    uid, tag, acc, client = _get_live_client(request)
    # PATCH (v2.14.2 BUG-28w): clamp limit [1, 200]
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
            username = getattr(entity, "username", None)
            chats.append({
                "id": dialog.id,
                "name": name,
                "username": username,
                "type": chat_type,
                "last_message_date": dialog.date.isoformat() if dialog.date else None,
                "unread": dialog.unread_count or 0,
            })
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details to client.
        print(f"❌ [endpoint] Get chats error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در گرفتن چت‌ها — با پشتیبانی تماس بگیرید.")
    return {"chats": chats, "count": len(chats)}

@app.get("/api/user/chats/{chat_id}/messages")
async def user_get_messages(chat_id: int, request: Request, limit: int = 50):
    """پیام‌های یک چت."""
    uid, tag, acc, client = _get_live_client(request)
    # PATCH (v2.14.2 BUG-28w): clamp limit [1, 200]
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
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details to client.
        print(f"❌ [endpoint] Get messages error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در دریافت پیام‌ها — با پشتیبانی تماس بگیرید.")
    # برعکس کن — قدیمی‌ها اول
    messages.reverse()
    return {"chat_id": chat_id, "messages": messages}

@app.post("/api/user/chats/{chat_id}/send")
async def user_send_message(chat_id: int, req: SendMessageRequest, request: Request,
                            _: None = Depends(require_user_csrf)):
    """ارسال پیام به یک چت."""
    uid, tag, acc, client = _get_live_client(request)
    if not req.text or not req.text.strip():
        raise HTTPException(400, "متن پیام خالی است")
    try:
        entity = await client.get_entity(chat_id)
        result = await client.send_message(entity, req.text)
        return {"ok": True, "message_id": result.id, "date": result.date.isoformat() if result.date else None}
    except Exception as e:
        # v2.13.0 (DEBUG-2 EXC-LEAK): don't leak exception details to client.
        print(f"❌ [endpoint] Send message error: {type(e).__name__}: {e}")
        raise HTTPException(500, "خطا در ارسال پیام — با پشتیبانی تماس بگیرید.")


# ─── v2.8.4: Live Session API — user picks a selfbot & enters "control mode" ───
# کاربر بعد از لاگین با لایسنس، اکانت‌های self خودش رو می‌بینه. روی هر کدام
# بزنه تا وارد «حالت کنترل» بشه — بدون نیاز به کد تلگرام یا لایسنس دوباره.
# این یه session موقت می‌سازه که فقط برای همون اکانت اجرا می‌شه.

class LiveSessionRequest(BaseModel):
    tag: str  # selfbot tag (e.g. "8102")

@app.get("/api/user/accounts")
async def user_list_accounts(request: Request):
    """لیست اکانت‌های self کاربر (همون لیستی که در پنل ادمین تلگرام می‌بینه)."""
    uid = require_user_auth(request)
    m = _main()
    cfg = m.load_config()
    mine = m.accounts_of_user(cfg, uid)
    items = []
    for tag, acc in mine.items():
        if not isinstance(acc, dict):
            continue
        state, note = "unknown", ""
        # وضعیت اکانت از ACCOUNTS runtime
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
            "phone": (acc.get("phone") or "")[:6] + "…",  # ماسک شده
            "state": state,
            "note": note,
            "disabled": bool(acc.get("disabled")),
        })
    return {"items": items, "count": len(items)}

@app.post("/api/user/live-session")
async def user_start_live_session(req: LiveSessionRequest, request: Request,
                                  _: None = Depends(require_user_csrf)):
    """شروع live session — کاربر اکانت خودش رو انتخاب می‌کنه و وارد می‌شه."""
    uid = require_user_auth(request)
    m = _main()
    cfg = m.load_config()
    acc = cfg.get(req.tag)
    if not acc:
        raise HTTPException(404, "اکانت پیدا نشد")
    if not m.account_belongs_to(acc, req.tag, uid):
        raise HTTPException(403, "این اکانت متعلق به شما نیست")
    # session فعلی رو update کن تا tag رو هم نگه داره
    token = request.cookies.get("cianet_user_session")
    if not token or token not in _user_sessions:
        raise HTTPException(401, "Session نامعتبر")
    _user_sessions[token]["active_tag"] = req.tag
    _user_sessions[token]["live_started_at"] = time.time()
    return {"ok": True, "tag": req.tag}

@app.get("/api/user/live-session")
async def user_get_live_session(request: Request):
    """اطلاعات اکانت فعال در live session."""
    uid = require_user_auth(request)
    token = request.cookies.get("cianet_user_session")
    if not token or token not in _user_sessions:
        raise HTTPException(401, "Session نامعتبر")
    s = _user_sessions[token]
    if "active_tag" not in s:
        raise HTTPException(404, "هیچ اکانتی در live session انتخاب نشده")
    tag = s["active_tag"]
    m = _main()
    cfg = m.load_config()
    acc = cfg.get(tag)
    if not acc:
        raise HTTPException(404, "اکانت پیدا نشد")
    return {
        "tag": tag,
        "tg_user_id": acc.get("tg_user_id"),
        "name": acc.get("first_name") or acc.get("name") or "—",
        "username": acc.get("username"),
        "phone": (acc.get("phone") or "")[:6] + "…",
        "disabled": bool(acc.get("disabled")),
        "live_started_at": s.get("live_started_at", 0),
    }

@app.post("/api/user/live-session/stop")
async def user_stop_live_session(request: Request, _: None = Depends(require_user_csrf)):
    """خروج از live session (ولی لاگین باقی می‌مونه)."""
    uid = require_user_auth(request)
    token = request.cookies.get("cianet_user_session")
    if token and token in _user_sessions:
        _user_sessions[token].pop("active_tag", None)
        _user_sessions[token].pop("live_started_at", None)
    return {"ok": True}

# ══════════════════════════════════════════════════════════════════
# Mini App API — /api/miniapp/* (CiaNet Self v2, plan §1/§5/§6/§10/§14/§16)
# Backend only. Auth: Telegram initData (header X-Telegram-Init-Data,
# validated against the existing ADMIN_BOT_TOKEN value from core —
# never hardcoded, never a new env name), falling back to the existing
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


def _miniapp_auth(request: Request) -> dict:
    """Validate the Mini App caller.

    Order: (1) X-Telegram-Init-Data header, (2) existing user session
    cookie (cianet_user_session), (3) existing admin session cookie.
    Returns {"user_id", "user", "role", "is_admin", "auth_via"}.
    Raises 401 when none of the three authenticates.
    """
    m = _main()
    init_data = request.headers.get("x-telegram-init-data") or ""
    if init_data:
        bot_token = getattr(m, "ADMIN_BOT_TOKEN", "") or ""
        user = _miniapp_api().validate_init_data(init_data, bot_token)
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
        admin_id = getattr(m, "ADMIN_ID", 0) or 0
        is_admin = role in ("admin", "owner", "OWNER", "ADMIN") or (admin_id and uid == admin_id)
        return {"user_id": uid, "user": user, "role": role,
                "is_admin": bool(is_admin), "auth_via": "init_data"}
    uid = _get_user_id_from_session(request)
    if uid is not None:
        try:
            u = m.get_user(uid) or {}
        except Exception:
            u = {}
        user = {"id": uid, "username": u.get("username"),
                "first_name": u.get("first_name")}
        role = m.get_role(uid, m.OWNER_ID)
        admin_id = getattr(m, "ADMIN_ID", 0) or 0
        is_admin = role in ("admin", "owner", "OWNER", "ADMIN") or (admin_id and uid == admin_id)
        return {"user_id": uid, "user": user, "role": role,
                "is_admin": bool(is_admin), "auth_via": "user_session"}
    if _valid_session(request):
        admin_id = getattr(m, "ADMIN_ID", 0) or getattr(m, "OWNER_ID", 0)
        uid = int(admin_id) if admin_id else 0
        return {"user_id": uid, "user": {"id": uid, "first_name": "Admin"},
                "role": "OWNER", "is_admin": True, "auth_via": "admin_session"}
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Mini App auth required — initData یا session لازم است",
    )


def _miniapp_require_admin(ctx: dict) -> None:
    if not ctx.get("is_admin"):
        raise HTTPException(403, "فقط ادمین")


def _miniapp_live_client(uid: int):
    """Live Telethon client for one of the user's selfbots.

    Same pattern as _get_live_client, but keyed by the Mini App
    identity (initData/session) instead of the live-session cookie.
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
             "self_running": False}
    try:
        m = _main()
        cfg = m.load_config()
        mine = m.accounts_of_user(cfg, uid)
        for tag, acc in mine.items():
            if not isinstance(acc, dict):
                continue
            try:
                if not m.account_belongs_to(acc, tag, uid):
                    continue
            except Exception:
                continue
            state["self_has_account"] = True
            state["self_logged_in"] = True
            entry = getattr(m, "ACCOUNTS", {}).get(tag)
            bot = getattr(entry, "bot", None) if entry is not None else None
            if bot is not None and getattr(bot, "my_id", None):
                state["self_running"] = True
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
    return {
        "user_id": uid,
        "username": u.get("username") or tg_user.get("username"),
        "first_name": u.get("first_name") or tg_user.get("first_name"),
        "last_name": tg_user.get("last_name"),
        "is_premium": bool(tg_user.get("is_premium")),
        "role": ctx.get("role"),
        "is_admin": bool(ctx.get("is_admin")),
        **_miniapp_self_state(uid),
        "subscription": {
            "active": bool(sub and sub.get("status") == "active"),
            "days_left": _calc_days_left(sub) if sub else 0,
            "plan": sub.get("plan") if sub else None,
        },
        "wallet_balance": balance,
        "n_selfbots": n_bots,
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


class MiniappRedeemRequest(BaseModel):
    code: str = ""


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


@app.get("/api/miniapp/help")
async def miniapp_help(request: Request, q: str = ""):
    """Full guide (plan §21): all 66 features, categorized, with dot
    command and example each. Same source of truth as cianet/help_text.py
    (the Mini App also embeds this list in help_data.js as an offline
    fallback, so the guide renders even when the backend is unreachable)."""
    _ctx = _miniapp_auth(request)
    from cianet.help_text import FEATURES, build_help_sections, search_help
    items = search_help(q) if (q or "").strip() else list(FEATURES)
    return {"count": len(items), "total": len(FEATURES),
            "sections": build_help_sections(), "items": items}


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
    return _clock_payload(bot)


@app.post("/api/miniapp/clock")
async def miniapp_clock_set(request: Request, body: ClockSettingsRequest):
    """Save any subset of clock settings to the REAL selfbot.

    Base is an explicit Afghanistan (Kabul) / Iran (Tehran) choice —
    never a toggle. Turning a clock on still requires the selfbot
    itself to be on (409); changing base/font/format while it runs
    refreshes name/bio immediately."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    _tag, _acc, bot = _miniapp_live_bot(uid)
    m = _main()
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
    txs = m.list_wallet_transactions(uid, limit=10)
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
    return {"ok": True, "user": u, "profile": profile,
            "role": m.get_role(user_id, m.OWNER_ID),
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
    text: str


@app.post("/api/miniapp/admin/broadcast")
async def miniapp_admin_broadcast(req: MiniappBroadcastRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    cp = _crypto()
    try:
        item = cp.queue_broadcast(_miniapp_db_path(), req.text,
                                  actor_id=int(ctx["user_id"]), is_admin=True)
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "broadcast": item,
            "note": "در صف ارسال ربات قرار گرفت."}


@app.get("/api/miniapp/admin/broadcasts")
async def miniapp_admin_broadcasts(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    return {"ok": True, "broadcasts": _crypto().list_broadcasts(_miniapp_db_path())}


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
    _effective_format = req.format or _miniapp_api().get_format_mode(
        _miniapp_db_path(), uid)
    if _effective_format:
        tags = _MINIAPP_FORMAT_TAGS.get(
            str(_effective_format).strip().lower())
        if not tags:
            raise HTTPException(400, "قالب نامعتبر است")
        text = f"{tags[0]}{text}{tags[1]}"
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
    """Crypto market snapshot (plan §6): CoinGecko with 60s cache and
    Binance fallback. Fails soft — never crashes the panel."""
    _ctx = _miniapp_auth(request)
    return _miniapp_api().fetch_market()


@app.get("/api/miniapp/weather")
async def miniapp_weather(request: Request, lat: float = None,
                          lon: float = None, name: str = ""):
    """Weather (plan §31): Kabul + Tehran by default; with lat/lon
    (user location with permission, or a searched city) that place's
    weather + 5-day forecast."""
    _ctx = _miniapp_auth(request)
    if lat is not None and lon is not None:
        return _miniapp_api().fetch_weather_at(lat, lon, name)
    return _miniapp_api().fetch_weather()


@app.get("/api/miniapp/weather/search")
async def miniapp_weather_search(request: Request, q: str = ""):
    """City search for the weather page (Open-Meteo geocoding)."""
    _ctx = _miniapp_auth(request)
    return {"ok": True, "results": _miniapp_api().search_cities(q)}


@app.get("/api/miniapp/converter")
async def miniapp_converter(request: Request):
    """Currency converter snapshot (plan §31): USD/AFN/Toman rates +
    every coin, for USD<->AFN<->IRT<->crypto conversion."""
    _ctx = _miniapp_auth(request)
    return _miniapp_api().fetch_converter()


@app.get("/api/miniapp/convert")
async def miniapp_convert(request: Request, amount: float = 1,
                          from_code: str = "USD", to_code: str = "AFN"):
    """Convert one amount between USD/AFN/IRT/crypto (plan §31)."""
    _ctx = _miniapp_auth(request)
    snap = _miniapp_api().fetch_converter()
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
    mode: Optional[str] = None  # bold|italic|underline|strike|mono|quote|spoiler|null=off


@app.get("/api/miniapp/format-mode")
async def miniapp_format_mode_get(request: Request):
    """Global persistent message-format mode (plan §32): applies to all
    outgoing selfbot messages in groups/channels/PV until turned off."""
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    mode = api.get_format_mode(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "mode": mode,
            "mode_fa": api.FORMAT_MODE_FA.get(mode) if mode else None}


@app.post("/api/miniapp/format-mode")
async def miniapp_format_mode_set(req: MiniappFormatModeRequest,
                                  request: Request):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    if req.mode and not api.normalize_format_mode(req.mode):
        raise HTTPException(400, "قالب نامعتبر است")
    mode = api.set_format_mode(_miniapp_db_path(), ctx["user_id"], req.mode)
    return {"ok": True, "mode": mode,
            "mode_fa": api.FORMAT_MODE_FA.get(mode) if mode else None}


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


class MiniappTrackerRequest(BaseModel):
    enabled: bool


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


@app.post("/api/miniapp/tracker/clear")
async def miniapp_tracker_clear(request: Request):
    ctx = _miniapp_auth(request)
    _miniapp_api().clear_tracker_log(_miniapp_db_path(), ctx["user_id"])
    return {"ok": True, "log": []}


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


@app.get("/api/miniapp/reply-texts")
async def miniapp_reply_texts_list(request: Request, kind: str = "enemy"):
    ctx = _miniapp_auth(request)
    api = _miniapp_api()
    try:
        items = api.list_reply_texts(_miniapp_db_path(), ctx["user_id"], kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "kind": kind, "items": items}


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
    chat_ref: str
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
    item = _uf_call(uf.gstats_enqueue, ctx["user_id"], req.chat_ref,
                    req.days)
    return {"ok": True, "item": item,
            "note_fa": "درخواست ثبت شد؛ سلف خودت پیام‌های گروه را "
                       "می‌شمارد و نتیجه این‌جا می‌آید."}


class MiniappBackupSettingsRequest(BaseModel):
    enabled: Optional[bool] = None
    interval_hours: Optional[int] = None


@app.get("/api/miniapp/settings-backup")
async def miniapp_settings_backup_list(request: Request):
    ctx = _miniapp_auth(request)
    uf = _user_features()
    return {"ok": True,
            "settings": uf.backup_get_settings(
                _miniapp_db_path(), ctx["user_id"]),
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
    settings = _uf_call(uf.backup_set_settings, ctx["user_id"],
                        req.enabled, req.interval_hours)
    return {"ok": True, "settings": settings}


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
    return {"ok": True,
            "settings": uf.offline_get_settings(
                _miniapp_db_path(), ctx["user_id"]),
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


@app.get("/api/miniapp/fiat")
async def miniapp_fiat(request: Request):
    """Fiat currency rates with Toman prices (30-min cache)."""
    _ctx = _miniapp_auth(request)
    return _miniapp_api().fetch_fiat()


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
        user_dict = {
            "id": getattr(entity, "id", user_id),
            "username": getattr(entity, "username", None),
            "first_name": getattr(entity, "first_name", None),
            "last_name": getattr(entity, "last_name", None),
            "bio": getattr(entity, "about", None),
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
    """Bot button theme (plan §24): the design the admin saved in the
    Theme Studio button editor. Read by the bot when building menus."""
    _miniapp_auth(request)
    return {"theme": _miniapp_api().get_bot_theme(_miniapp_db_path())}


@app.post("/api/miniapp/theme/bot")
async def miniapp_bot_theme_set(req: MiniappThemeRequest, request: Request):
    """Save the bot button theme — admin only. The bot reads it on the
    next menu render, so button text/icon/color change without any
    source change. No Telegram ID is hardcoded; admin is the ADMIN_ID."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    saved = _miniapp_api().save_bot_theme(_miniapp_db_path(), req.theme or {})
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


@app.get("/api/miniapp/admin/overview")
async def miniapp_admin_overview(request: Request):
    """Admin dashboard counts (admin only) — reuses /api/dashboard."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    payload = await dashboard(request)
    return {"ok": True, **payload}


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
    # (panel and selfbot are separate services): turning ON starts it
    # in the background and persists enabled=True so the selfbot
    # service also resumes it; turning OFF just persists enabled=False.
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
            ensure_started = getattr(m, "ensure_started", None)
            if callable(ensure_started):
                async def _start_bg(_tag=tag, _acc=dict(acc)):
                    try:
                        await ensure_started(
                            _tag, _acc, caller="miniapp self-toggle",
                            wait_seconds=40)
                    except Exception as e:
                        print(f"⚠️ [miniapp self-toggle] start failed: "
                              f"{type(e).__name__}")
                try:
                    asyncio.create_task(_start_bg())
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
    _miniapp_api().upsert_tg_profile(db_path, {
        "id": uid,
        "first_name": (req.first_name or "").strip() or None,
        "bio": (req.bio or "").strip() or None,
    })
    try:
        _tag, _acc, client = _miniapp_live_client(uid)
        await client.edit_profile(
            first_name=(req.first_name or "").strip() or None,
            about=(req.bio or "").strip() or None,
        )
    except Exception:
        pass  # stored profile is the source of truth; live edit is best-effort
    return {"ok": True}


class MiniappConnectionModeRequest(BaseModel):
    mode: str  # "official" | "unofficial"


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
        with sqlite3.connect(_miniapp_db_path()) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS miniapp_settings "
                "(user_id INTEGER, key TEXT, value TEXT, "
                "PRIMARY KEY(user_id, key))")
            conn.execute(
                "INSERT INTO miniapp_settings (user_id, key, value) "
                "VALUES (?, 'connection_mode', ?) "
                "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value",
                (int(ctx["user_id"]), mode))
            conn.commit()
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
        except HTTPException:
            _term_note = "سلف‌بات متصل نبود؛ اگر سشنی هست از صفحه اکانت‌ها قطعش کن."
        except Exception as _e:
            print(f"⚠️ [miniapp connection-mode] terminate failed: {type(_e).__name__}: {_e}")
            _term_note = "قطع سشن انجام نشد؛ از صفحه اکانت‌ها قطعش کن."
    return {
        "ok": True,
        "mode": mode,
        "session_terminated": _terminated,
        "session_termination_required": mode == "official" and not _terminated,
        "note": (_term_note or
                 ("برای حالت رسمی، سشن سلف باید از صفحه اکانت‌ها قطع شود؛ "
                  "زمان پاک شدن هشدار تلگرام دست تلگرام است.")
                 if mode == "official" else "سلف با Telethon وصل می‌ماند."),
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
        print(f"⚠️ [miniapp p2] module not available: {type(_e).__name__}: {_e}")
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
    payload = await dashboard(request)
    return {
        "users": payload.get("users", {}).get("total", 0),
        "accounts": payload.get("accounts", {}).get("total", 0),
        "revenue": payload.get("finance", {}).get("mrr_toman", 0),
        "open_tickets": payload.get("tickets", {}).get("open", 0),
    }


@app.get("/api/miniapp/admin/users")
async def miniapp_admin_users(request: Request):
    """Admin registered-users list (plan §24): every registered user with
    profile (photo/bio/phone from tg_user_profiles), subscription and
    wallet balance. Phone is returned ONLY when Telegram itself provided
    it (stored in tg_user_profiles.phone); otherwise None and the Mini
    App shows «مخفی». A hidden number is never looked up or fabricated."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    try:
        _miniapp_api().ensure_tg_user_profiles_table(_miniapp_db_path())
    except Exception:
        pass
    items = []
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT u.user_id, u.username, u.first_name, u.created_at, "
                "p.last_name, p.bio, p.phone, p.is_premium, p.photo_file_id "
                "FROM users u LEFT JOIN tg_user_profiles p "
                "ON p.user_id = u.user_id "
                "ORDER BY u.created_at DESC LIMIT 100").fetchall()
    except Exception:
        rows = []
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
            "username": r["username"],
            "first_name": r["first_name"],
            "last_name": r["last_name"],
            "bio": r["bio"],
            "phone": r["phone"],  # None -> «مخفی» در مینی‌اپ
            "is_premium": bool(r["is_premium"]),
            "photo_file_id": r["photo_file_id"],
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
    items = []
    for tag, acc in cfg.items():
        if not isinstance(acc, dict):
            continue
        entry = getattr(m, "ACCOUNTS", {}).get(tag)
        status = "ready" if entry is not None and getattr(getattr(entry, "bot", None), "my_id", None) else (
            "stopped" if acc.get("disabled") else "pending")
        items.append({
            "tag": tag,
            "user_id": acc.get("tg_user_id"),
            "phone": (acc.get("phone") or "")[:6] + "…",
            "status": status,
        })
    return {"accounts": items, "count": len(items)}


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


@app.get("/api/miniapp/admin/tickets")
async def miniapp_admin_tickets(request: Request):
    """Admin open-ticket list (flat shape for the Mini App)."""
    ctx = _miniapp_auth(request)
    _miniapp_require_admin(ctx)
    m = _main()
    try:
        with m._conn() as c:
            rows = c.execute(
                "SELECT id, user_id, status, unit FROM tickets "
                "WHERE status='open' ORDER BY created_at DESC LIMIT 50").fetchall()
    except Exception:
        rows = []
    return {"tickets": [
        {"id": r["id"], "user": r["user_id"],
         "title": r["unit"] or f"تیکت #{r['id']}", "status": r["status"]}
        for r in rows]}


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
    for _m in msgs:
        _m["has_photo"] = bool(_m.get("photo_path"))
        _m.pop("photo_path", None)
    return {"ticket": t, "messages": msgs}


@app.post("/api/miniapp/tickets/{ticket_id}/reply")
async def miniapp_ticket_reply(ticket_id: int, req: MiniappTicketReplyRequest, request: Request):
    """Reply in a ticket thread (user as 'user', admin as 'admin')."""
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
    photo = _save_ticket_photo(ticket_id, req.photo_base64, req.photo_name)
    core.add_ticket_message(ticket_id, role, uid, text, **photo)
    return {"ok": True}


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
    return {"ok": True}


# ─── عکس تیکت + کد ردیم + زنگوله‌ی اعلان (𝒗₁.₁) ─────────────────────
_TICKET_PHOTO_MAX = 8 * 1024 * 1024
_TICKET_PHOTO_TYPES = (
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
)


def _save_ticket_photo(ticket_id, photo_base64, photo_name=""):
    """ذخیره‌ی عکس تیکت از base64 مینی‌اپ؛ فقط تصویر واقعی، حداکثر ۸MB.

    خروجی kwargs آماده برای core.add_ticket_message است. مسیر ذخیره‌شده
    نسبی زیر DATA_DIR است تا جابه‌جایی سرور آن را نشکند.
    """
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
    ext = mime = None
    for magic, e, m in _TICKET_PHOTO_TYPES:
        if data.startswith(magic):
            ext, mime = e, m
            break
    if ext is None and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext, mime = "webp", "image/webp"
    if ext is None:
        raise HTTPException(400, "فقط عکس (JPG/PNG/WEBP/GIF) قبول می‌شود")
    rel_dir = Path("ticket_photos") / str(int(ticket_id))
    abs_dir = Path(DATA_DIR) / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{secrets.token_hex(12)}.{ext}"
    (abs_dir / fname).write_bytes(data)
    safe_name = re.sub(r"[^\w.\- ]+", "_",
                       str(photo_name or fname))[:80] or fname
    return {"photo_path": str(rel_dir / fname),
            "photo_name": safe_name, "photo_mime": mime}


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


@app.get("/api/miniapp/notifications")
async def miniapp_notifications(request: Request):
    """زنگوله‌ی بالای مینی‌اپ: کدهای هدیه‌ی قابل استفاده + پاسخ‌های
    تازه‌ی پشتیبانی + هشدار نزدیک‌شدن انقضای اشتراک."""
    ctx = _miniapp_auth(request)
    uid = int(ctx["user_id"])
    rd = _redeem_mod()
    codes = rd.available_codes(_miniapp_db_path(), uid)
    items = [{
        "kind": "redeem", "id": c["id"], "code": c["code"],
        "title": c["title"], "plan": c["plan"],
        "duration_days": c["duration_days"], "remaining": c["remaining"],
        "expires_at": c["expires_at"], "created_at": c["created_at"],
        "text": c.get("announce_text") or "",
    } for c in codes]
    seen = ""
    try:
        with sqlite3.connect(_miniapp_db_path()) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS miniapp_settings "
                "(user_id INTEGER, key TEXT, value TEXT, "
                "PRIMARY KEY(user_id, key))")
            row = conn.execute(
                "SELECT value FROM miniapp_settings "
                "WHERE user_id=? AND key='bell_seen_at'", (uid,)).fetchone()
            seen = row[0] if row else ""
    except Exception:
        seen = ""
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
                "ticket_id": r["ticket_id"],
                "title": f"پاسخ پشتیبانی در تیکت #{r['ticket_id']}",
                "text": (r["text"] or ("📷 عکس" if r["photo_path"] else ""))[:200],
                "created_at": r["created_at"],
            })
    except Exception:
        ticket_items = []
    sub_warn = None
    try:
        sub = _main().get_active_subscription(uid)
        if sub:
            days = _calc_days_left(sub)
            if days is not None and 0 <= days <= 3:
                sub_warn = {"kind": "subscription", "id": 0,
                            "title": "اشتراکت رو به اتمام است",
                            "text": f"فقط {days} روز از اشتراکت مانده — "
                                    "از کیف پول تمدید کن یا کد هدیه بزن.",
                            "created_at": ""}
    except Exception:
        sub_warn = None
    all_items = items + ticket_items + ([sub_warn] if sub_warn else [])
    unread = sum(1 for i in all_items
                 if not seen or str(i.get("created_at") or "") > seen)
    if sub_warn:
        unread = max(unread, 1)
    return {"ok": True, "items": all_items, "unread": unread,
            "redeem_codes": items}


@app.post("/api/miniapp/notifications/seen")
async def miniapp_notifications_seen(request: Request):
    ctx = _miniapp_auth(request)
    from datetime import datetime as _dt, timezone as _tz
    now = _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with sqlite3.connect(_miniapp_db_path()) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS miniapp_settings "
                "(user_id INTEGER, key TEXT, value TEXT, "
                "PRIMARY KEY(user_id, key))")
            conn.execute(
                "INSERT INTO miniapp_settings (user_id, key, value) "
                "VALUES (?, 'bell_seen_at', ?) "
                "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value",
                (int(ctx["user_id"]), now))
            conn.commit()
    except Exception:
        pass
    return {"ok": True}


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
# Staged Telethon login, mirroring the AdminBot add-account wizard
# (cianet/bots/admin.py: _do_send_code / WIZ_CODE / WIZ_PASSWORD /
# _finish_add_account): temp TelegramClient from _first_account_creds,
# send_code_request -> sign_in(code, phone_code_hash) -> 2FA password
# when needed -> final tag + config entry + background ensure_started.
# The login code / 2FA password are NEVER logged and live only in the
# in-memory pending dict (phone_code_hash + temp client); pending
# entries expire after 15 minutes. The 2FA auto-reset request that the
# bot wizard performs is deliberately NOT done here (account-security
# action, out of scope for the Mini App login).
_miniapp_login_pending: Dict[int, dict] = {}
_MINIAPP_LOGIN_TTL_SEC = 15 * 60
_MINIAPP_LOGIN_MAX_RESENDS = 3
_MINIAPP_LOGIN_MAX_CODE_ERRORS = 3


def _miniapp_mask_phone(phone: str) -> str:
    p = (phone or "").strip()
    return (p[:6] + "…") if len(p) > 6 else "…"


async def _miniapp_close_pending(uid: int, remove_files: bool = False) -> None:
    pend = _miniapp_login_pending.pop(uid, None)
    if not pend:
        return
    client = pend.get("temp_client")
    if client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass
    if remove_files:
        tag = pend.get("tag")
        if tag:
            try:
                m = _main()
                cfg = m.load_config()
                if tag not in cfg:
                    remover = getattr(m, "_remove_session_files", None)
                    if callable(remover):
                        remover(tag)
            except Exception:
                pass


async def _miniapp_finish_login(uid: int, pend: dict) -> dict:
    """Finalize a successful sign-in: final tag + config entry +
    background selfbot start. Mirrors _finish_add_account (minus the
    bot-wizard UI and the 2FA auto-reset)."""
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
                chmod_private(os.path.join(getattr(m, "SESSIONS_DIR"), f"{tag}.session"))
        except Exception:
            pass
        try:
            temp_client.session.close()
        except Exception:
            pass
    except Exception as e:
        print(f"❌ [miniapp self-login] finalize error: {type(e).__name__}: {e}")
        raise HTTPException(502, "نهایی‌کردن ورود ناموفق بود — دوباره تلاش کن")
    cfg = m.load_config()
    try:
        api_id, api_hash = m._first_account_creds(cfg)
    except Exception:
        raise HTTPException(503, "api_id/api_hash پایه در دسترس نیست — با پشتیبانی تماس بگیر")
    base = re.sub(r"[^A-Za-z0-9_\-]", "",
                  (getattr(me, "first_name", None) or getattr(me, "username", None) or ""))[:16] or "user"
    final_tag = f"{base}_{me.id}"
    while final_tag in cfg:
        final_tag = f"{base}_{me.id}_{secrets.token_hex(2)}"
    if final_tag != tag:
        sessions_dir = getattr(m, "SESSIONS_DIR")
        for ext in ("", "-wal", "-shm"):
            src = os.path.join(sessions_dir, f"{tag}.session{ext}")
            dst = os.path.join(sessions_dir, f"{final_tag}.session{ext}")
            if os.path.exists(src):
                os.replace(src, dst)
    cfg[final_tag] = {
        "type": "user",
        "api_id": api_id,
        "api_hash": api_hash,
        "phone": phone,
        "user_id": me.id,
        "owner_user_id": uid,
        "provision_source": "subscription",
    }
    m.save_config(cfg)
    # Background start (non-blocking): the bot wizard waits up to 40s,
    # an HTTP request must not. Status is visible via /api/miniapp/accounts.
    ensure_started = getattr(m, "ensure_started", None)
    if callable(ensure_started):
        async def _start_bg():
            try:
                ready, _st = await ensure_started(
                    final_tag, cfg[final_tag],
                    caller="miniapp self-login", wait_seconds=40)
                print(f"ℹ️ [miniapp self-login] ensure_started tag={final_tag} ready={ready}")
            except Exception as e:
                print(f"⚠️ [miniapp self-login] background start failed: {type(e).__name__}")
        try:
            asyncio.create_task(_start_bg())
        except Exception:
            pass
    return {
        "ok": True,
        "tag": final_tag,
        "tg_user_id": me.id,
        "first_name": getattr(me, "first_name", None),
        "username": getattr(me, "username", None),
        "self_started": "starting",
        "note": "سلف در پس‌زمینه در حال روشن‌شدن است — وضعیت را از /api/miniapp/accounts ببین",
    }


@app.post("/api/miniapp/self-login/phone")
async def miniapp_self_login_phone(req: SelfLoginPhoneRequest, request: Request):
    """Step 1: send the Telegram login code to the phone number."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    # Same gate as the bot login button: a plain user needs an active
    # subscription/license before self activation (admins exempt; a
    # user who already has an account may re-login). Without this the
    # Mini App was a paywall bypass around the bot flow.
    if not ctx.get("is_admin") and not _miniapp_self_logged_in(uid):
        try:
            _sub = _main().get_active_subscription(uid)
        except Exception:
            _sub = None
        if not _sub:
            raise HTTPException(
                403, "برای فعال‌سازی سلف اول باید اشتراک فعال داشته باشی "
                     "(از ربات اشتراک بخر یا لایسنس فعال کن، بعد برگرد).")
    phone = (req.phone or "").strip().translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    phone = re.sub(r"[\s\-()]", "", phone)
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
        raise HTTPException(
            400, "شماره باید با + و کد کشور باشد — همه کشورها پشتیبانی "
                 "می‌شوند (مثل +93 افغانستان، +98 ایران، +49 آلمان)")
    now = time.time()
    old = _miniapp_login_pending.get(uid)
    resends = 0
    if old:
        if now - old.get("created_at", 0) < _MINIAPP_LOGIN_TTL_SEC:
            resends = old.get("resends", 0)
            if resends >= _MINIAPP_LOGIN_MAX_RESENDS:
                raise HTTPException(429, "سقف ارسال مجدد کد پر شده — چند دقیقه بعد دوباره تلاش کن")
            resends += 1
        await _miniapp_close_pending(uid, remove_files=True)
    m = _main()
    try:
        api_id, api_hash = m._first_account_creds(m.load_config())
    except Exception:
        raise HTTPException(503, "api_id/api_hash پایه در دسترس نیست — با پشتیبانی تماس بگیر")
    try:
        from telethon import TelegramClient, errors as _tg_errors
    except Exception:
        raise HTTPException(503, "Telethon در دسترس نیست")
    tag = f"miniapp_{uid}_{secrets.token_hex(4)}"
    sessions_dir = getattr(m, "SESSIONS_DIR", None) or str(_PROJECT_DIR / "data" / "sessions")
    try:
        os.makedirs(sessions_dir, exist_ok=True)
    except Exception:
        pass
    temp_client = TelegramClient(os.path.join(sessions_dir, tag), api_id, api_hash)
    try:
        await asyncio.wait_for(temp_client.connect(), timeout=30)
        sent = await asyncio.wait_for(temp_client.send_code_request(phone), timeout=30)
    except _tg_errors.PhoneNumberBannedError:
        await _miniapp_close_pending(uid, remove_files=True)
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        raise HTTPException(400, "این شماره توسط تلگرام مسدود شده است")
    except _tg_errors.PhoneNumberUnoccupiedError:
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(400, "این شماره هنوز در تلگرام ثبت‌نام نشده است — اول در اپ تلگرام اکانت بساز")
    except _tg_errors.AuthKeyError:
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(503, "api_id/api_hash معتبر نیست — با پشتیبانی تماس بگیر")
    except Exception as e:
        print(f"❌ [miniapp self-login] send_code error: {type(e).__name__}")
        try:
            await temp_client.disconnect()
        except Exception:
            pass
        await _miniapp_close_pending(uid, remove_files=True)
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
    }
    return {"ok": True, "phone_masked": _miniapp_mask_phone(phone),
            "needs_code": True, "resends": resends}


@app.post("/api/miniapp/self-login/code")
async def miniapp_self_login_code(req: SelfLoginCodeRequest, request: Request):
    """Step 2: submit the login code (spaces stripped, e.g. "12 345")
    and, when needed, the 2FA password. The code/password are never
    logged."""
    ctx = _miniapp_auth(request)
    uid = ctx["user_id"]
    pend = _miniapp_login_pending.get(uid)
    if not pend or time.time() - pend.get("created_at", 0) > _MINIAPP_LOGIN_TTL_SEC:
        if pend:
            await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(400, "لاگین منقضی شده — دوباره شماره را بفرست")
    try:
        from telethon import errors as _tg_errors
    except Exception:
        raise HTTPException(503, "Telethon در دسترس نیست")
    temp_client = pend["temp_client"]
    state = pend.get("state", "code")
    password = (req.password or "").strip() or None
    code = re.sub(r"\D", "", req.code or "") if req.code else ""
    try:
        if state == "password" or (password and not code):
            if not password:
                raise HTTPException(400, "رمز دو مرحله‌ای لازم است")
            await asyncio.wait_for(temp_client.sign_in(password=password), timeout=30)
        else:
            if not code:
                raise HTTPException(400, "کد ورود لازم است")
            await asyncio.wait_for(
                temp_client.sign_in(phone=pend["phone"], code=code,
                                    phone_code_hash=pend["phone_code_hash"]),
                timeout=30)
    except HTTPException:
        raise
    except _tg_errors.SessionPasswordNeededError:
        pend["state"] = "password"
        return {"ok": False, "error": "password_needed", "need_2fa": True,
                "detail": "این اکانت رمز دو مرحله‌ای (2FA) دارد — رمز را بفرست"}
    except _tg_errors.PhoneCodeInvalidError:
        pend["code_errors"] = pend.get("code_errors", 0) + 1
        if pend["code_errors"] >= _MINIAPP_LOGIN_MAX_CODE_ERRORS:
            if pend.get("resends", 0) >= _MINIAPP_LOGIN_MAX_RESENDS:
                await _miniapp_close_pending(uid, remove_files=True)
                raise HTTPException(400, "چند بار کد اشتباه بود و سقف ارسال تازه هم پر شد — چند دقیقه بعد دوباره از اول شروع کن")
            await _miniapp_close_pending(uid, remove_files=True)
            return {"ok": False, "error": "code_invalid_resend_needed",
                    "detail": "۳ بار کد اشتباه بود — کد تازه لازم است؛ دوباره شماره را بفرست"}
        return {"ok": False, "error": "code_invalid",
                "detail": "کد اشتباه است — دوباره بفرست"}
    except _tg_errors.PhoneCodeExpiredError:
        await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(400, "کد منقضی شده — دوباره شماره را بفرست")
    except _tg_errors.PasswordHashInvalidError:
        return {"ok": False, "error": "password_invalid",
                "detail": "رمز دو مرحله‌ای اشتباه است — دوباره بفرست"}
    except Exception as e:
        print(f"❌ [miniapp self-login] sign_in error: {type(e).__name__}")
        await _miniapp_close_pending(uid, remove_files=True)
        raise HTTPException(502, "ورود ناموفق بود — دوباره تلاش کن")
    result = await _miniapp_finish_login(uid, pend)
    _miniapp_login_pending.pop(uid, None)
    return result


@app.post("/api/miniapp/self-login/cancel")
async def miniapp_self_login_cancel(request: Request):
    """Cancel a pending Mini App self-login (temp client disconnected,
    temp session files removed)."""
    ctx = _miniapp_auth(request)
    await _miniapp_close_pending(ctx["user_id"], remove_files=True)
    return {"ok": True, "cancelled": True}


# ─── Static frontend (web_static/) ──────────────────────────────────
# PATCH (v2.1.5): یک frontend استاتیک ساده‌تر با vanilla JS که نیاز به
# npm build نداره. اگر `web_static/` وجود داشته باشد، mount می‌شه.
# قبلاً فقط Next.js روی port 3000 نیاز بود — حالا هر دو کار می‌کنن.
#
# PATCH (v2.8.3): پنل کاربر به‌جای GitHub Pages از همین سرور سرو می‌شه
# تا CORS لازم نباشه. صفحات کاربر در web_static/u/ هستن و از /app/u/
# قابل دسترسی هستن. به‌علاوه یه alias کوتاه‌تر /u/ هم اضافه شد.
_WEB_STATIC_DIR = _PROJECT_DIR / "web_static"
if _WEB_STATIC_DIR.exists() and _WEB_STATIC_DIR.is_dir():
    # mount روی /app/* — صفحات HTML در web_static/ (ادمین + کاربر)
    app.mount("/app", StaticFiles(directory=str(_WEB_STATIC_DIR), html=True), name="web_static")
    # alias کوتاه‌تر برای پنل کاربر: /u/login.html و غیره
    _USER_STATIC_DIR = _WEB_STATIC_DIR / "u"
    if _USER_STATIC_DIR.exists() and _USER_STATIC_DIR.is_dir():
        app.mount("/u", StaticFiles(directory=str(_USER_STATIC_DIR), html=True), name="user_static")
    # Mini App (v2 — plan §1): فرانت‌اند مینی‌اپ در web_static/miniapp/
    # روی همین دامنه سرو می‌شود: https://cianet-self.duckdns.org/miniapp/
    _MINIAPP_STATIC_DIR = _WEB_STATIC_DIR / "miniapp"
    if _MINIAPP_STATIC_DIR.exists() and _MINIAPP_STATIC_DIR.is_dir():
        app.mount("/miniapp", StaticFiles(directory=str(_MINIAPP_STATIC_DIR), html=True), name="miniapp_static")

    # Root redirect:
    #   - اگه admin session هست → /app/dashboard.html (پنل ادمین)
    #   - در غیر این صورت → /app/u/login.html (پنل کاربر — ورود با لایسنس)
    @app.get("/")
    async def root_redirect(request: Request):
        if _valid_session(request):
            return JSONResponse(
                status_code=307,
                headers={"Location": "/app/dashboard.html"},
                content={"redirect": "/app/dashboard.html"},
            )
        return JSONResponse(
            status_code=307,
            headers={"Location": "/app/u/login.html"},
            content={"redirect": "/app/u/login.html"},
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "web_panel:app",
        host="127.0.0.1",
        port=8000,
        log_level="info",
        reload=False,
    )
