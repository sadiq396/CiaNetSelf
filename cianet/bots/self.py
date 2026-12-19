"""SelfBot — سلف‌بات تلگرام (مدیریت سشن، ارسال، ترکر).

این فایل به‌صورت مکانیکی از main.py تک‌فایلی تفکیک شده است (v2.16.0).
بدنه‌ی کلاس‌ها بایت‌به‌بایت همان main.py است؛ فقط هدرِ import تولید شده.
"""

# stdlib / third-party — همان importهای اصلی main.py
from telethon.tl.functions.contacts import BlockRequest
from telethon.tl.functions.account import DeclinePasswordResetRequest
from telethon.tl.functions.account import GetAuthorizationsRequest
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.functions.account import GetPasswordRequest
from telethon.tl.functions.updates import GetStateRequest
from telethon.tl.types import InputMediaDice
from typing import Optional
from telethon.tl.types import PeerUser
from telethon.tl.functions.account import ResetAuthorizationRequest
from telethon.tl.functions.auth import ResetAuthorizationsRequest
from telethon.tl.types.account import ResetPasswordFailedWait
from telethon.tl.types.account import ResetPasswordOk
from telethon.tl.functions.account import ResetPasswordRequest
from telethon.tl.types.account import ResetPasswordRequestedWait
from telethon import TelegramClient
from telethon.tl.functions.contacts import UnblockRequest
from telethon.tl.functions.account import UpdateProfileRequest
from telethon.tl.functions.account import UpdateStatusRequest
from telethon.tl.functions.photos import UploadProfilePhotoRequest
import asyncio
import io
import contextvars
from datetime import datetime
from telethon import errors
from telethon import events
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import time
from datetime import timezone

from cianet.progress_bar import (
    AnimatedProgress, ProgressThrottle, format_bytes_mb, percent_of,
    progress_bar,
    progress_text,
)


def find_ffmpeg():
    """مسیر ffmpeg یا None (تبدیل فیلم/عکس به دایره به آن نیاز دارد).

    ترتیب: متغیر محیطی CIANET_FFMPEG/FFMPEG_PATH (اینستالر ویندوز آن را
    ست می‌کند)، PATH سیستم، و مسیرهای شناخته‌شده‌ی اینستالر روی ویندوز
    (C:\\cianet\\ffmpeg\\... شامل زیرپوشه‌ی زیپ استاتیک). روی لینوکس
    همان shutil.which کافی است.
    """
    for _env in ("CIANET_FFMPEG", "FFMPEG_PATH"):
        _path = os.environ.get(_env)
        if _path and os.path.isfile(_path):
            return _path
    _found = shutil.which("ffmpeg")
    if _found:
        return _found
    _candidates = [
        r"C:\cianet\ffmpeg\bin\ffmpeg.exe",
        r"C:\cianet\ffmpeg\ffmpeg.exe",
        r"C:\cianet\ffmpeg.exe",
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "..", "..", "ffmpeg", "bin", "ffmpeg.exe"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "..", "..", "ffmpeg", "ffmpeg.exe"),
    ]
    for _path in _candidates:
        if os.path.isfile(_path):
            return _path
    # زیپ استاتیک (gyan/BtbN) داخل C:\cianet\ffmpeg زیرپوشه دارد:
    # ffmpeg-...-essentials_build\bin\ffmpeg.exe
    for _root in (r"C:\cianet\ffmpeg",):
        if os.path.isdir(_root):
            for _dirpath, _dirnames, _filenames in os.walk(_root):
                if "ffmpeg.exe" in _filenames:
                    return os.path.join(_dirpath, "ffmpeg.exe")
                if _dirpath.count(os.sep) - _root.count(os.sep) >= 3:
                    _dirnames[:] = []
    return None


_FFMPEG_MISSING_FA = (
    "❌ ffmpeg روی سرور پیدا نشد؛ تبدیل فیلم به دایره بدون آن نمی‌شود. "
    "اینستالر ویندوز (install-windows.ps1) را دوباره اجرا کن تا خودش "
    "ffmpeg را نصب کند، بعد دوباره امتحان کن.")

# ─── سقف زمانی سخت خروجی چت + تبدیل به دایره (گیر ۹۰٪) ─────────
# نوار AnimatedProgress عمداً تا ۹۰ بالا می‌رود و ۱۰۰ فقط با پایان
# واقعی کار می‌آید؛ پس هر مرحله‌ای که timeout نداشته باشد روی
# سرور ضعیف (ویندوز ۱ گیگ) برای همیشه «۹۰٪» دیده می‌شود. قانون:
# هر دانلود/خواندن تاریخچه/ffmpeg/ارسال سقف زمانی خودش را دارد و
# پایان همیشه یا ۱۰۰٪ است یا خطای فارسی واضح — هرگز گیر روی ۹۰.
_EXPORT_GROUP_LIMIT = 50          # خروجی گروه: تازه‌ترین ۵۰ پیام
_EXPORT_RESOLVE_TIMEOUT = 20      # get_entity + اسکن دیالوگ‌ها
_EXPORT_PROFILE_TIMEOUT = 8       # بیو/عکس پروفایل/مشخصات خودی
_EXPORT_HISTORY_TIMEOUT_PV = 45   # پیوی: همه‌ی پیام‌ها، با مهلت
_EXPORT_HISTORY_TIMEOUT_GROUP = 20
_EXPORT_MEDIA_TOTAL_TIMEOUT = 45  # مجموع دانلود رسانه‌ی خروجی
_EXPORT_MEDIA_FILE_TIMEOUT = 10   # هر رسانه جدا
_EXPORT_MEDIA_MAX_DOWNLOADS = 25
_EXPORT_MEDIA_BUDGET_BYTES = 24 * 1024 * 1024
_EXPORT_MEDIA_MAX_FILE_BYTES = 8 * 1024 * 1024
_EXPORT_BULK_TIMEOUT = 45         # ذخیره‌ی تاریخچه در آرشیو
_EXPORT_LINK_TIMEOUT = 45         # ساخت HTML + لینک
_EXPORT_DELIVER_TIMEOUT = 25      # تحویل لینک به پیوی ربات کمکی
_CONVERT_DOWNLOAD_TIMEOUT = 45
_CONVERT_FFMPEG_TIMEOUT = 45      # فیلم → دایره
_CONVERT_FFMPEG_PHOTO_TIMEOUT = 20
_CONVERT_SEND_TIMEOUT = 45
_CONVERT_MAX_VIDEO_BYTES = 100 * 1024 * 1024


def _export_is_group(chat_id, entity=None) -> bool:
    """گروه/کانال؟ chat_id منفی یا entity دارای عنوان (نه آدم)."""
    try:
        if int(chat_id) < 0:
            return True
    except (TypeError, ValueError):
        pass
    if entity is not None and getattr(entity, "title", None) \
            and not getattr(entity, "first_name", None):
        return True
    return False


async def _collect_with_deadline(aiter, timeout):
    """جمع‌کردن async iterator با مهلت سخت؛ (آیتم‌ها, کامل‌شد؟).

    مهلت که تمام شود همان‌چه تا آن لحظه آمده برمی‌گردد (تاریخچه‌ی
    ناقص ولی خروجی ساخته می‌شود) به‌جای گیرکردن نامحدود روی ۹۰٪.
    """
    items = []
    deadline = time.monotonic() + float(timeout)
    iterator = aiter.__aiter__()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return items, False
        try:
            item = await asyncio.wait_for(
                iterator.__anext__(), timeout=remaining)
        except StopAsyncIteration:
            return items, True
        except (asyncio.TimeoutError, TimeoutError):
            return items, False
        except Exception:
            # قطع اتصال/فlood وسط خواندن: همان‌چه آمده نگه داشته
            # می‌شود تا خروجی از آن ساخته شود، نه از صفر.
            return items, False
        items.append(item)


async def _run_ffmpeg(argv, timeout):
    """اجرای ffmpeg با کشتن واقعی پروسه هنگام timeout.

    asyncio subprocess است تا با تمام‌شدن مهلت خودِ ffmpeg کشته
    شود (نه اینکه ترد/پروسه در پس‌زمینه روی سرور ۱ گیگ بماند و
    تبدیل بعدی را هم خفه کند). برمی‌گرداند: (returncode, stderr).
    timeout یعنی TimeoutError.
    """
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE)
    except NotImplementedError:
        # لوپ سلکتور ویندوز subprocess ناهمگام ندارد؛ subprocess.run
        # با timeout خودش پروسه را می‌کشد و ترد تمام می‌شود.
        try:
            done = await asyncio.to_thread(
                subprocess.run, argv, capture_output=True,
                timeout=float(timeout))
        except subprocess.TimeoutExpired:
            raise TimeoutError("ffmpeg timeout") from None
        return done.returncode, done.stderr or b""
    try:
        _out, err = await asyncio.wait_for(
            proc.communicate(), timeout=float(timeout))
    except BaseException:
        # timeout یا کنسل: ffmpeg نباید زنده بماند.
        try:
            proc.kill()
        except Exception:
            pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except Exception:
            pass
        raise
    return proc.returncode, err or b""


def _circle_film_argv(ffmpeg, src, out):
    """آرگومان ffmpeg فیلم→دایره، سبک برای سرور ۱ گیگ/۱ هسته.

    ۴۸۰×۴۸۰ (نه ۶۴۰)، ultrafast، crf 28، ۲۴ فریم، یک ترد و سقف
    ۶۰ ثانیه: روی EPYC تک‌هسته چند برابر سریع‌تر از تنظیم قبلی.
    """
    return [ffmpeg, "-nostdin", "-loglevel", "error", "-y",
            "-i", src, "-t", "60",
            "-vf", "crop=min(iw\\,ih):min(iw\\,ih),scale=480:480,setsar=1",
            "-r", "24", "-threads", "1",
            "-c:v", "libx264", "-preset", "ultrafast",
            "-crf", "28", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "64k",
            "-movflags", "+faststart", out]

# پیشوند دستورهای سلف‌بات (UPGRADE_PLAN §3): همه‌ی دستورها با «.» هم کار
# می‌کنند (مثل `.پنل`)؛ شکل بدون نقطه دستور نیست و کار نمی‌کند. پیشوند از
# همین‌جا قابل تغییر است؛ فقط یک کاراکترِ اولِ پیام برداشته می‌شود.
COMMAND_PREFIX = "."
# گونه‌های نقطه که هم‌ارز «.» پذیرفته می‌شوند: نقطه‌ی تمام‌عرض (U+FF0E) و
# one dot leader (U+2024). نقطه‌ی عربی/فارسیِ جداکننده‌ی اعشار («٫») عمداً
# نیست تا عددهایی مثل «٫۵» دست نخورند.
_DOT_PREFIX_CHARS = (".", "．", "․")

# v2.23.9 (AUDIT-47 51-e#3): bypassِ گیتِ دایس با ContextVar — نه پرچمِ نمونه‌ای
# که در کلِ پنجرهٔ gather همهٔ ارسال‌های دیگرِ همان اکانت را از گیت رد می‌کرد؛
# ContextVar فقط روی task-treeِ دایس (فرزندانِ gather) اعمال می‌شود.
_DICE_GATE_BYPASS = contextvars.ContextVar("cianet_dice_gate_bypass", default=False)


def _strip_command_prefix(text: str):
    """یک پیشوندِ نقطه‌ی تکی را از ابتدای متن دستور برمی‌دارد.

    برمی‌گرداند: (متنِ بدونِ پیشوند، آیا نقطه‌دار بود).
    فقط یک کاراکتر برداشته می‌شود؛ «..پنل» به «.پنل» تبدیل می‌شود و دستور
    شناخته نمی‌شود (عمداً — تا «...» و جمله‌های عادیِ نقطه‌دار دستور نشوند).
    """
    if text and text[0] in _DOT_PREFIX_CHARS:
        return text[1:].strip(), True
    return text, False


# قالب‌بندی پیام (UPGRADE_PLAN §11): کلمه‌ی اولِ دستور → تگِ HTML تلگرام.
# «خط‌خورده» با نیم‌فاصله (U+200C) و بدونِ آن هر دو پذیرفته می‌شوند.
_FORMAT_CMDS = {
    "بولد": "b", "bold": "b",
    "کج": "i", "ایتالیک": "i", "italic": "i",
    "زیرخط": "u", "underline": "u",
    "خط‌خورده": "s", "خطخورده": "s", "strikethrough": "s",
    "مونو": "code", "کد": "code", "mono": "code", "code": "code",
    "نقل‌قول": "blockquote", "نقلقول": "blockquote", "quote": "blockquote",
    "اسپویلر": "tg-spoiler", "spoiler": "tg-spoiler",
}

# هسته‌ی مشترک — ثابت‌ها/توابع مشترک
from cianet.core import (
    ACCOUNTS,
    BUILD_VERSION,
    DEBUG,
    DOWNLOADS_DIR,
    ENEMY_REPLIES,
    FLOOD_RECOVER_GRACE,
    CLOCK_BASES,
    CLOCK_SEPARATORS,
    FONT_FA,
    HELPER_ORDER,
    HELPER_TOPICS_FA,
    MAX_BASE_NAME_LEN,
    MAX_BULK_DELETE,
    OUT_COOLDOWN_SEC,
    OUT_DAILY_MAX,
    SESSIONS_DIR,
    TELEGRAM_SERVICE_ID,
    TRACKER_MEDIA_DIR,
    WARMUP_DURATION_SEC,
    WARMUP_RATE_MULTIPLIER,
    WARN_NOTIFY_THRESHOLD,
    _DICE_MAP,
    _DICE_SAFETY_CEILING,
    parse_dice_target,
    parse_price_command,
    _FONT_DIGITS,
    _IRAN_TZ,
    _PRICE_MAP,
    _bot_db,
    is_stale_replay_event,
    claim_processed_message,
    _checkpoint_and_clean_session,
    _chmod_private,
    _fetch_crypto_price,
    _fetch_gold_iran,
    _fmt_dt_local,
    _fmt_price,
    _fmt_vol,
    _friendly_error,
    _is_fatal_auth_error,
    _is_permanent_ban_error,
    _owner_notify_async,
    _session_file_for,
    _set_bot_status,
    _spawn_bg,
    apply_font,
    clock_now,
    format_clock_time,
    authorize_sensitive_account_action,
    check_session_health,
    fa_digits,
    fetch_fiat_rates,
    find_auto_reply,
    get_all_state,
    get_coin_logo_bytes,
    render_price_card_bytes,
    fetch_price_candles,
    format_price_caption,
    format_price_caption_html,
    increment_broadcast_daily_count,
    iran_now,
    jalali_date,
    normalize_clock_base,
    load_config,
    save_config,
    set_state,
)

# v2.23.0 (AUDIT-40): ماژول resource فقط روی یونیکس/لینوکس موجود است؛
# قبلاً از طریقِ re-exportِ cianet.core (که حذف شد) می‌آمد — حالا مستقیم
# با همان گاردِ سازگاریِ ویندوز ایمپورت می‌شود.
try:
    import resource
except ImportError:
    resource = None

# کلاس‌های هم‌خانواده / توابعِ جابه‌جا‌شده
from cianet.bots.saas import _deliver_file_via_bot, _deliver_via_bot


class SelfBot:
    def __init__(self, tag: str, cfg: dict):
        self.tag = tag
        self.cfg = cfg
        self.client = None

        self.enabled = False
        self.time_enabled = False
        self.online_enabled = False
        # حالت حضور: online=همیشه آنلاین، offline=همیشه آفلاین (پیش‌فرض
        # قبلی)، normal=بدون اجبار. دو حالت اول متقابلاً انحصاری‌اند و
        # وضعیت مشترکشان در DB است (مینی‌اپ/پنل/دستور).
        self.presence_mode = "offline"
        self._presence_sync_at = 0.0

        self.auto_read_pv = False
        self.auto_read_group = False
        self.auto_read_channel = False

        self.silence_all = False
        self.silence_pv: dict = {}

        self.tabchi_enabled = False
        self.tabchi_task = None
        self.tabchi_chat = None
        self.tabchi_text = ""
        self.tabchi_media = None
        self.tabchi_interval = 5
        self.tabchi_next_run_at = None

        self.base_name = ""
        self.current_font = "bold"
        # تنظیمات ساعت سلف — مبنا انتخاب واضح افغانستان/ایران است،
        # نه سوییچ؛ همه از مینی‌اپ/دستور نقطه‌دار قابل ویرایش و ماندگارند.
        self.clock_base = "tehran"
        self.clock_hour12 = False
        self.clock_separator = ":"
        self.clock_show_date = False

        self.bio_enabled = False
        self.base_bio = ""
        self.bio_task = None

        self.name_task = None
        self.online_task = None
        self.watchdog_task = None
        self._memory_log_task = None
        # v2.12.28 (HUNT-2 #1): broadcast task reference — برای cancel
        # در هنگام shutdown/reconnect. قبلاً task فقط در _BG_TASKS بود
        # و هیچ‌کس cancelش نمی‌کرد → restart وسط broadcast = user stuck.
        self._broadcast_task = None
        # BUG #6/#7: تسک‌های دایس و ری‌استارتِ معلق متعلق به همین نمونه‌اند و
        # در shutdownِ واقعی نمونه cancel می‌شوند.
        self._dice_task = None
        self._restart_task = None

        self._fatal_auth_error = False
        # PATCH (v2.0.10 ANTI-BAN): per-account ban counter — وقتی یک
        # اکانت ۳ بار در ۳۰ روز به خطای fatal-auth می‌خوره، خودکار
        # disabled می‌شه و OWNER notify می‌شه. این سیاست، اکانت‌های
        # مشکل‌دار رو از استمرار در retry و ریسکِ بیشتر به اشتراکِ
        # api_id محافظت می‌کنه.
        self.ban_count = 0
        self.ban_first_seen = 0.0
        self._BAN_THRESHOLD = 3
        self._BAN_WINDOW_SEC = 30 * 24 * 3600  # 30 days

        self.enemies: dict = {}
        self.tracker_enabled = True
        # وضعیت مشترک ردیاب (مینی‌اپ/پنل/دستور) در DB است؛ این مهر زمانی
        # کشِ خواندن آن است تا به‌ازای هر پیام DB خوانده نشود.
        self._tracker_sync_at = 0.0
        self._copy_queue_task = None
        # پاسخ آفلاین: آخرین فعالیت دستی خود کاربر + رجیستری پیام‌های
        # خودکاری که خود سلف فرستاده تا فعالیت کاربر حساب نشوند.
        self._last_own_activity = time.time()
        self._auto_sent = []  # [(ts, chat_id, text)]
        self._uf_backup_check_at = 0.0
        self._reply_lists_cache = (0.0, set(), set(), [], [])
        self._msg_cache: dict = {}
        self._deleted_by_sender: dict = {}  # sender_id -> [entry+media]
        self._chat_order: dict = {}
        self._msg_chat_index: dict = {}
        self._chat_last_activity: dict = {}
        self._MAX_CACHE_PER_CHAT = 120  # light: سرور ۱ گیگ
        self._MAX_TRACKED_CHATS = 25  # light
        self._MAX_MEDIA_CACHE_BYTES = 4 * 1024 * 1024  # light
        # سقفِ *مجموعِ* مدیای نگه‌داشته‌شده در RAM برای همین اکانت.
        #
        # چرا لازم است: _MAX_MEDIA_CACHE_BYTES فقط اندازه‌ی «یک» مدیا را
        # محدود می‌کند. بدون سقفِ مجموع، بدترین حالت ۵۰ چت × ۳۰۰ پیام ×
        # ۸MB است — یعنی ده‌ها گیگابایت. چون چند SelfBot در یک پروسه اجرا
        # می‌شوند، چند کاربر که پشت‌سرهم عکس/ویدیوی چندمگابایتی بفرستند
        # کافی است تا پروسه OOM شود و همه‌ی اکانت‌ها با هم بیفتند.
        self._MAX_TOTAL_MEDIA_BYTES = 24 * 1024 * 1024  # light: قبلاً ۹۶MB برای هر اکانت
        # محدودیتِ نرخِ پاسخ خودکار به «دشمن»: {(chat_id, sender_id):
        # (آخرین پاسخ، تعداد در پنجره، شروعِ پنجره)}
        self._enemy_rate: dict = {}
        # {chat_id: bool} — آیا طرفِ مقابلِ این پیوی ربات است؟ یک بار
        # تشخیص داده می‌شود و بعد به‌ازای هر پیام دوباره resolve نمی‌شود.
        self._bot_chat_cache: dict = {}
        # شمارنده‌ی زنده‌ی مجموع بایت‌های مدیای کش‌شده.
        self._media_bytes = 0

        self.started = time.time()
        self.my_id = None
        # پنجره‌ی «دریافتِ کدِ لاگین» — timestampِ انقضا. صفر یعنی خلعِ سلاح.
        self._login_code_armed_until = 0.0
        # آیدیِ کسی که آخرین بار درخواستِ کد داده (مقصدِ اولِ تحویل)
        self._login_code_requester = None
        # v2.12.24 (USER-REQUEST): محافظتِ ورود — وقتی روشن باشه، هر کد
        # ورودی که از 777000 بیاد، خودکار با send_code_request منقضی می‌شه.
        # این یعنی حتی اگه هکر شماره داشته باشه و کد بگیره، کد فوراً نامعتبر
        # می‌شه. cooldown ۶۰ ثانیه برای جلوگیری از infinite loop.
        self.login_code_guard = False
        self._login_guard_last_invalidate = 0.0
        self._handlers_registered = False
        self._reconnecting = False
        # v2.9.1: state fields for ban protection + rate limiting
        self._flood_until = 0.0       # until this ts, all outbound blocked
        self._out_today = 0          # daily outbound counter
        self._out_window_start = 0.0  # when daily window started
        self._out_last_ts = 0.0       # last outbound timestamp
        self._warn_count = 0          # warnings received from 777000
        self._warmup_until = 0.0      # until this ts, reduced cadence
        self._account_age = 0.0       # seconds since account creation

        # وضعیت runtime واقعی (starting/connecting/ready/reconnecting/error/
        # auth_failed/stopped) — مبنای نمایش «فعال/در حال اتصال/خطا» در UI.
        # در ACCOUNTS بودن دیگر به‌تنهایی معیار «فعال» نیست.
        self.runtime_status = "stopped"

    def _set_status(self, status: str) -> None:
        """وضعیت runtime را هم روی خودِ شیء و هم در رجیستری سراسری ثبت می‌کند
        تا UI (که فقط ACCOUNTS را می‌بیند) بتواند وضعیتِ اتصالِ در جریان را
        هم نشان دهد."""
        self.runtime_status = status
        _set_bot_status(self.tag, status)

    async def _on_fatal_auth(self, error_msg: str, exc: BaseException = None) -> None:
        """
        PATCH (v2.0.10): وقتی یک خطای احراز هویتِ غیرقابل‌بازیابی رخ می‌دهد:
        ۱. ban counter رو increment می‌کنه.
        ۲. اگه در ۳۰ روز ۳ بار رخ داده، اکانت رو در config.json disabled می‌کنه.
        ۳. OWNER رو notify می‌کنه.

        این سیاست از retry بی‌نهایتِ اکانت‌های مشک‌دار جلوگیری می‌کنه و
        ریسکِ ban شدنِ api_id مشترک رو کاهش می‌ده.

        v2.12.9 (QA-DEBUG C6 / AUDIT-10-G B3): قبلاً threshold سه-strike بود،
        ولی ban_count فقط در همون نمونه‌ی in-memory شمرده می‌شد و run_bot
        بعد از اولین fatal-auth از حلقه می‌برک (line 24181). یعنی
        threshold سه هرگز محقق نمی‌شد و auto-disable عملاً dead-code بود.
        حالا همون اولین خطا رو disabled می‌کنه — چون fatal-auth واقعاً
        non-recoverable هست و retry فقط ریسکِ api_id رو بیشتر می‌کنه.

        v2.12.10 (QA2-EXPERT/QA2-DEBUG C6): v2.12.9 روی همه‌ی fatal-auth
        ها (حتی AuthKeyError که می‌تونه transient باشه) DISABLE دائمی
        می‌کرد. این خیلی تهاجمی بود: یه hiccup موقت از تلگرام می‌تونست
        همه‌ی اکانت‌های روی یه api_id مشترک رو همزمان disable کنه. حالا
        تفکیک می‌کنیم:
          • PERMANENT_BAN (UserDeactivated/UserDeactivatedBan/AuthUnregistered/
            PhoneNumberBanned): DISABLE دائمی + stop. (بن واقعی)
          • SESSION_EXPIRED (AuthKeyError/AuthKeyDuplicated/Unauthorized):
            فقط stop + notify OWNER، بدون DISABLE. (ممکنه transient باشه)
        OWNER می‌تونه دستی re-login کنه یا صبر کنه تلگرام به‌حال بیاد.

        v2.12.11 (QA3-QUICK BUG#1): v2.12.10 از substring matching روی
        error_msg استفاده می‌کرد ولی str(UserDeactivatedError) شامل
        "UserDeactivated" نیست — پس هیچ‌وقت permanent تشخیص داده نمی‌شد.
        حالا پارامتر exc اضافه شده و از isinstance واقعی استفاده می‌کنه.
        """
        try:
            import time as _time
            now = _time.time()
            # reset counter اگه پنجره‌ی ۳۰ روز گذشته
            if self.ban_first_seen and (now - self.ban_first_seen > self._BAN_WINDOW_SEC):
                self.ban_count = 0
                self.ban_first_seen = 0.0
            if not self.ban_first_seen:
                self.ban_first_seen = now
            self.ban_count += 1

            # v2.12.11: تشخیص نوع خطا بر اساس isinstance (نه substring).
            # اگه exc عبور داده شده باشه، از helper استفاده می‌کنیم. اگه نه
            # (callers قدیمی)، fallback به substring matching (که imperfect
            # ولی بهتر از nothing).
            _is_permanent = False
            if exc is not None:
                _is_permanent = _is_permanent_ban_error(exc)
            else:
                _msg_lower = (error_msg or "").lower()
                _is_permanent = any(_w in _msg_lower for _w in (
                    "userdeactivated", "userdeactivatedban",
                    "authunregistered", "phonenumberbanned",
                    "user deactivated", "phone number banned",
                    "phone_number_banned",
                ))

            # notify OWNER
            short_err = error_msg[:200] if error_msg else "unknown"
            notify_text = (
                f"🛑 اکانت «{self.tag}» به خطای احراز هویت خورد.\n\n"
                f"⚠️ خطا: `{short_err}`\n"
                f"📊 تعداد در ۳۰ روز اخیر: {self.ban_count}\n"
            )
            if _is_permanent:
                notify_text += (
                    f"\n🔒 اکانت دائماً disabled شد — این خطا non-recoverable "
                    f"است (بن واقعی) و retry فایده نداره."
                )
            else:
                notify_text += (
                    f"\n⏸️ اکانت موقتاً stop شد (بدون DISABLE). این خطا ممکنه "
                    f"transient باشه (مثلاً سشن از دستگاه دیگه logout شده). "
                    f"در restart بعدی خودکار retry می‌شه. اگه دوباره تکرار شد، "
                    f"می‌تونی دستی re-login کنی."
                )
            try:
                await _owner_notify_async(notify_text)
            except Exception:
                pass

            # v2.12.10: فقط برای permanent ban ها، اکانت رو disabled کن.
            # برای session-expired، صبر کن تا restart بعدی.
            if _is_permanent:
                try:
                    cfg = load_config()
                    if self.tag in cfg and isinstance(cfg[self.tag], dict):
                        if not cfg[self.tag].get("disabled"):
                            cfg[self.tag]["disabled"] = True
                            cfg[self.tag]["disabled_reason"] = "auto_ban_counter"
                            save_config(cfg)
                            print(f"✅ [{self.tag}] اکانت disabled شد (permanent ban)")
                except Exception as e:
                    print(f"⚠️ [{self.tag}] خطا در disable خودکار اکانت: {e}")
        except Exception as e:
            # هرگز نباید این تابع exception بده — بهترین تلاش
            print(f"⚠️ [{self.tag}] خطا در _on_fatal_auth: {e}")

    def _persist(self, **kwargs) -> None:
        for key, value in kwargs.items():
            set_state(self.tag, key, value)

    def _persist_identity(self, me) -> None:
        """
        هویتِ اکانتِ تلگرامی که این سلف روی آن لاگین است را در config
        می‌نویسد (tg_user_id / tg_username).

        فقط وقتی می‌نویسد که چیزی عوض شده باشد — تا هر استارت یک نوشتنِ
        بی‌مورد روی دیسک نباشد.
        """
        cfg = load_config()
        acc = cfg.get(self.tag)
        if not isinstance(acc, dict):
            return
        uid = int(getattr(me, "id", 0) or 0)
        uname = getattr(me, "username", None)
        if not uid:
            return
        changed = False
        # بک‌فیل شماره‌ی لاگین از خود حساب سشن: کاربرانی که قبلاً
        # فعال شده‌اند و شماره‌شان در config نیست، با اولین اتصال
        # سلف شماره‌شان ثبت می‌شود تا ادمین «مخفی» نبیند.
        _phone = getattr(me, "phone", None)
        if _phone:
            from cianet.self_login import normalize_phone as _np
            _phone = _np(_phone) or _phone
            if acc.get("phone") != _phone:
                acc["phone"] = _phone
                changed = True
        if acc.get("tg_user_id") != uid:
            acc["tg_user_id"] = uid
            changed = True
        if uname and acc.get("tg_username") != uname:
            acc["tg_username"] = uname
            changed = True
        if changed:
            save_config(cfg)
        # Durable shared activation record: a running self proves
        # activation to the Mini App service (separate process) even
        # if its config view is stale. Owner + account id both.
        try:
            from cianet.core import DB_PATH as _db
            from cianet.self_login import record_activation
            record_activation(_db, self._owner_ids() + [uid], self.tag,
                              phone=getattr(me, 'phone', None)
                              or acc.get('phone'))
        except Exception:
            pass

    def _persist_enemies(self) -> None:
        set_state(self.tag, "enemies", json.dumps(self.enemies))

    def _is_silenced(self, chat_id: int, is_private: bool) -> bool:
        """
        بررسی متمرکز اینکه آیا یک چت پیوی خاص فعلاً «سکوت‌شده» است یا نه —
        هم توسط سکوت سراسری (silence_all) و هم سکوت تک‌چت (silence_pv).

        این تابع مشترک توسط _on_incoming (که پیام را واقعاً حذف می‌کند) و
        _cache_message (که پیام را برای ردیاب کش می‌کند) استفاده می‌شود.
        قبلاً فقط _on_incoming این چک را داشت — یعنی حتی وقتی کاربر صراحتاً
        یک چت را «سکوت» کرده بود، _cache_message همچنان آن پیام‌ها را در کش
        ردیاب ذخیره می‌کرد. اگر بعداً طرف مقابل همان پیام را ادیت/حذف می‌کرد،
        ردیاب یک گزارش کامل برای پیامی می‌ساخت که از دید کاربر اصلاً وجود
        نداشت. این تابع آن ناهماهنگی را حذف می‌کند.
        """
        if not is_private:
            return False
        return self.silence_all or (chat_id in self.silence_pv)

    async def start(self, interactive=False):
        self._set_status("starting")
        session_path = os.path.join(SESSIONS_DIR, self.tag)

        # ─── بررسی سلامت سشن قبل از هر چیز ───────────────────────────────
        # اگر سشن فقط‌خواندنی باشد (مثلاً بعد از Restore/کپی با owner یا
        # mode اشتباه)، Telethon connect می‌شود ولی هر write به
        # «attempt to write a readonly database» می‌خورد و اکانت مدام قطع/
        # وصل می‌شود — در حالی که «فعال» نشان داده می‌شود. این‌جا قبل از
        # ساخت کلاینت، سلامت چک می‌شود؛ اگر مالک همان user باشد mode امن
        # به 0600 اصلاح می‌شود (خود-ترمیمی)، وگرنه خطای واضح با مسیر (بدون
        # secret) داده می‌شود و READY اعلام نمی‌شود.
        health = check_session_health(self.tag)
        if not health["ok"]:
            print(f"❌ [SESSION][{self.tag}][CHECK] {health['error']}")
            raise Exception(
                f"اکانت {self.tag}: سشن قابل نوشتن نیست — {health['error']} "
                f"[SESSION][CHECK]"
            )
        print(f"✅ [SESSION][{self.tag}][CHECK] سشن سالم است (path: {health['path']})")

        # ─── مدیریت sidecar های واقعی سشن ────────────────────────────────
        # فایلِ سشنِ واقعی تلتلون {tag}.session است و sidecar هایش
        # {tag}.session-journal / -wal / -shm هستند (نه {tag}-journal و... که
        # قبلاً به‌اشتباه حذف می‌شدند و هرگز وجود نداشتند). فایل سشنِ معتبر
        # هرگز حذف نمی‌شود و WAL/SHM هرگز کورکورانه (بعد از یک probe فقط‌خواندنی)
        # پاک نمی‌شوند — پروبِ read-only تضمین نمی‌کند WAL داده‌ی لازم ندارد.
        # تنها سازوکارِ مجاز، تابعِ مرکزیِ موجود _checkpoint_and_clean_session
        # است: اول WAL را با checkpointِ تاییدشده (busy==0) در فایل جمع می‌کند و
        # فقط بعد از موفقیتِ واقعی، -wal/-shm/-journal را پاک می‌کند. اگر سشن
        # قفل/در حالِ استفاده باشد (پروسه‌ی دیگری همان تگ را اجرا می‌کند)،
        # checkpoint ناقص می‌ماند و sidecar ها دست‌نخورده می‌مانند — بررسی‌های
        # مالکیتِ Runtimeِ موجود تصمیم می‌گیرند که استارت ادامه یابد یا نه.
        session_file = session_path + ".session"
        if os.path.exists(session_file) or any(
                os.path.exists(session_file + ext)
                for ext in ("-wal", "-shm", "-journal")):
            if not _checkpoint_and_clean_session(session_file):
                # شکستِ تمیزکاری: sidecar ها دست‌نخورده می‌مانند (این تابع در
                # حالتِ خطا هرگز حذف نمی‌کند). سشنِ معتبر خراب نمی‌شود و هیچ
                # حذفی کورکورانه انجام نشده است؛ اگر علت استفاده‌ی هم‌زمان توسط
                # پروسه‌ی دیگری باشد، بررسی‌های مالکیتِ Runtimeِ موجود تعیین
                # می‌کنند که استارت ادامه یابد یا نه.
                print(
                    f"⚠️ [{self.tag}] تمیزکاری sidecar های کهنه‌ی سشن ناموفق "
                    f"بود — آن‌ها دست‌نخورده باقی ماندند (checkpoint ناقص یا "
                    f"حذف ناموفق)."
                )

        api_id = self.cfg.get("api_id", 0)
        api_hash = self.cfg.get("api_hash", "")

        # پروکسی کاملاً اختیاری است — فقط اگر کاربر در config.json برای این
        # اکانت یک کلید "proxy" گذاشته باشد فعال می‌شود.
        # فرمت دقیق (تأییدشده از سورس خود Telethon):
        #   "proxy": {"proxy_type": "socks5", "addr": "1.2.3.4", "port": 1080,
        #             "username": "user", "password": "pass", "rdns": true}
        proxy_cfg = self.cfg.get("proxy")
        # v2.23.3 (AUDIT-45/MED-2 — ③): پنلِ وبِ قدیمی اسکیمای ناسازگار
        # (type/host/user/pass) می‌نوشت که telethon نمی‌فهمید — پروکسیِ
        # ست‌شده از وب به‌صورتِ خاموش کار نمی‌کرد. اینجا در لحظهٔ مصرف،
        # آن را به اسکیمای telethon ترجمه می‌کنیم تا کانفیگ‌های legacyِ
        # روی نصب‌های موجود هم بدونِ دست‌کاریِ دستیِ config.json شفا
        # پیدا کنند. نوشتنِ جدید از وب (v2.23.3) مستقیم اسکیمای درست
        # را می‌نویسد، پس این ترجمه فقط برای دادهٔ قدیمی است.
        if isinstance(proxy_cfg, dict) and "proxy_type" not in proxy_cfg:
            _legacy_type = str(proxy_cfg.get("type") or "").strip().lower()
            if _legacy_type:
                _healed = {
                    "proxy_type": _legacy_type,
                    "addr": proxy_cfg.get("host"),
                    "port": proxy_cfg.get("port"),
                    "rdns": True,
                }
                if proxy_cfg.get("user"):
                    _healed["username"] = proxy_cfg.get("user")
                    _healed["password"] = proxy_cfg.get("pass") or ""
                if proxy_cfg.get("secret"):
                    _healed["secret"] = proxy_cfg.get("secret")
                proxy_cfg = _healed

        self.client = TelegramClient(
            session_path,
            api_id,
            api_hash,
            connection_retries=3,
            retry_delay=2,
            # sequential_updates=False: هر آپدیت ورودی یک تسک جداگانه می‌گیرد —
            # یک هندلرِ کند یا گیرکرده دیگر بقیه‌ی پیام‌ها را مسدود نمی‌کند.
            sequential_updates=False,
            # آستانه‌ی پایین (۱۰ ثانیه به‌جای ۶۰) عمدی است: با آستانه‌ی بالا،
            # تلتون خودش FloodWaitهای زیر ۶۰ ثانیه را با یک await داخلی در
            # هسته‌ی کتابخانه می‌بلعد که کل event loop را بلاک می‌کند.
            flood_sleep_threshold=10,
            proxy=proxy_cfg,
            **__import__("cianet.client_identity",
                         fromlist=["self_client_kwargs"])
            .self_client_kwargs(),
        )
        self._set_status("connecting")

        # باگ «اکانت ناگهان آنلاین می‌شود»: وقتی ردیاب روشن بود و اکانت باید
        # آفلاین دیده شود (online_enabled خاموش)، هر پیام خروجی (مثلاً گزارش
        # ادیت/حذف ردیاب که به Saved Messages فرستاده می‌شود) وضعیت حضور را
        # به «آنلاین» تغییر می‌دهد — و چون حلقه‌ی حضور در حالت آفلاین هر ۱۸۰
        # ثانیه یک‌بار offline=True می‌فرستد، اکانت تا ۳ دقیقه آنلاین دیده
        # می‌شد. این wrapper همه‌ی send_message/send_file را طوری می‌پیچد که
        # اگر اکانت باید آفلاین باشد، بلافاصله بعد از هر ارسال دوباره وضعیت
        # آفلاین صریح اعلام شود (نه اینکه منتظر تیک بعدی حلقه بماند).
        self._install_offline_preserving_sends()

        try:
            await asyncio.wait_for(self.client.connect(), timeout=30)
        except asyncio.TimeoutError:
            print(f"❌ [{self.tag}] تایم‌اوت ۳۰ثانیه‌ای در اتصال — احتمالاً فایروال/NAT هاست کانکشن را بی‌سروصدا drop کرده")
            raise
        except Exception as e:
            print(f"❌ [{self.tag}] خطا در اتصال به سرورهای تلگرام: {e}")
            raise

        if not self.client.is_connected():
            raise Exception(f"اکانت {self.tag}: اتصال برقرار نشد.")

        self._try_enable_tcp_keepalive()

        is_bot_acc = self.cfg.get("type") == "bot"

        try:
            if interactive and not await self.client.is_user_authorized():
                print(f"🔐 اکانت {self.tag} نیاز به لاگین دارد.")
                if is_bot_acc:
                    await self.client.start(bot_token=self.cfg.get("token"))
                else:
                    await self.client.start(phone=self.cfg.get("phone"))
            elif not await self.client.is_user_authorized():
                raise Exception(
                    f"اکانت {self.tag} احراز هویت نشده. "
                    f"یک‌بار interactive اجرا کنید: python main.py {self.tag}"
                )
            else:
                await asyncio.wait_for(self.client.start(), timeout=45)
        except asyncio.TimeoutError:
            print(f"❌ [{self.tag}] تایم‌اوت ۴۵ثانیه‌ای در client.start() غیرتعاملی")
            raise
        except Exception as e:
            print(f"❌ [{self.tag}] خطا در لاگین: {e}")
            raise

        try:
            me = await asyncio.wait_for(self.client.get_me(), timeout=30)
        except asyncio.TimeoutError:
            print(f"❌ [{self.tag}] تایم‌اوت ۳۰ثانیه‌ای در get_me() — کانکشن احتمالاً نیمه‌مرده بود")
            raise
        self.my_id = me.id
        self.base_name = self._clean_name(
            me.first_name or me.username or "User"
        )
        # v2.9.1: warm-up logic — اگه اکانت تازه ساخته شده، ۳۰ دقیقه
        # با نرخ کاهش‌یافته فعالیت کنه تا تلگرام مشکوک نشه.
        # v2.9.2: از _bot_db استفاده می‌کنیم (bot_data.db) چون self_accounts
        # اونجاست، نه تو saas.db.
        import time as _t
        try:
            with _bot_db() as _c:
                _r = _c.execute(
                    "SELECT created_at FROM self_accounts WHERE tag = ?", (self.tag,)
                ).fetchone()
            if _r and _r[0]:
                from datetime import datetime
                try:
                    # created_at ممکنه TIMESTAMP یا ISO string باشه
                    _raw = _r[0]
                    if isinstance(_raw, str):
                        _created = datetime.fromisoformat(_raw.replace("Z", ""))
                    else:
                        _created = _raw  # datetime object
                    _age = (_t.time() - _created.timestamp())
                    self._account_age = max(0, _age)
                    if _age < WARMUP_DURATION_SEC:
                        self._warmup_until = _t.time() + (WARMUP_DURATION_SEC - _age)
                        print(f"🔥 [{self.tag}] warm-up فعال — {int(WARMUP_DURATION_SEC - _age)}s باقی‌مانده")
                except Exception:
                    pass
        except Exception as _e:
            print(f"⚠️ [{self.tag}] warm-up check failed: {_e}")
        # ثبتِ **هویتِ واقعیِ اکانتِ تلگرام** در config.
        #
        # چرا حیاتی است: تا پیش از این، تنها پیوندِ یک سلف با یک کاربر،
        # فیلدِ owner_user_id بود که فقط در مسیرِ «افزودن از داخل پنل» پر
        # می‌شد. سلفی که دستی/از ترمینال لاگین شده بود این فیلد را نداشت،
        # پس در «سلف من»ِ صاحبش دیده نمی‌شد — با اینکه سلف دقیقاً روی
        # همان اکانت بود.
        #
        # با ذخیره‌ی tg_user_id، پیوند از روی *هویتِ اکانت* برقرار می‌شود
        # نه از روی نحوه‌ی ساخته‌شدنش؛ یعنی لاگینِ دستی، لایسنسی و ترمینالی
        # دقیقاً یکسان رفتار می‌کنند.
        try:
            self._persist_identity(me)
        except Exception as e:
            print(f"⚠️ [{self.tag}] ثبت هویت اکانت ناموفق: {type(e).__name__}")

        print(f"✅ {self.base_name} ({self.tag}) متصل شد. [نوع: {'bot' if is_bot_acc else 'user'}] [build: {BUILD_VERSION}]")
        print(f"✅ [SESSION][{self.tag}][CONNECT] اتصال برقرار شد")

        restored = await self._load_persisted_state()
        if restored:
            print(f"♻️ [{self.tag}] {restored} تنظیم بازیابی شد.")

        # حلقه‌ی حضور (presence) باید همیشه، صرف‌نظر از مقدار online_enabled،
        # اجرا شود — چون هم مسئول نگه‌داشتن اکانت «آنلاین» است، هم مسئول
        # نگه‌داشتن صریحِ اکانت در حالت «آفلاین» (پیش‌فرض) است.
        await self._start_presence_loop()

        if is_bot_acc:
            print(f"⚠️ [{self.tag}] اکانت بات است، برخی دستورات کار نمی‌کنند.")

        if not self._handlers_registered:
            @self.client.on(events.NewMessage(outgoing=True))
            async def cmd_h(e):
                # فعالیت دستی کاربر (نه پیام خودکار سلف) برای پاسخ
                # آفلاین ثبت می‌شود؛ پیام دستی به یک نفر cooldown
                # پاسخ آفلاین او را هم پاک می‌کند.
                try:
                    _txt = (e.raw_text or "").strip()
                    if _txt and not self._is_auto_sent(e.chat_id, _txt):
                        self._last_own_activity = time.time()
                        if getattr(e, "is_private", False) and e.chat_id:
                            from cianet.core import DB_PATH as _uf_db0
                            from cianet import user_features as _uf0
                            for _uid0 in self._owner_ids():
                                _uf0.offline_clear_hit(
                                    _uf_db0, _uid0, e.chat_id)
                except Exception:
                    pass
                await self._safe_handler("cmd_h", self._handle, e, e.raw_text.strip() if e.raw_text else "")

            @self.client.on(events.NewMessage(incoming=True))
            async def in_h(e):
                await self._safe_handler("in_h", self._on_incoming, e)

            @self.client.on(events.NewMessage(incoming=True))
            async def cache_in_h(e):
                # گروه هم کش می‌شود (فقط متن) تا لاگ ادیت گروه نسخه قبلی را داشته باشد
                await self._safe_handler("cache_in_h", self._cache_message, e.message, e.chat_id)

            @self.client.on(events.NewMessage(outgoing=True))  # گروه هم: برای تشخیص ریپلای به پیام خود کاربر
            async def cache_out_h(e):
                await self._safe_handler("cache_out_h", self._cache_message, e.message, e.chat_id)

            @self.client.on(events.MessageEdited())
            async def edit_h(e):
                await self._safe_handler("edit_h", self._on_edited, e)

            # توجه: MessageDeleted نمی‌تواند با func=lambda e: e.is_private فیلتر
            # شود چون تلگرام معمولاً برای حذف در پیوی chat_id را در خود event
            # نمی‌فرستد. فیلتر واقعی داخل _on_deleted با کمک ایندکس msg_id
            # انجام می‌شود.
            @self.client.on(events.MessageDeleted())
            async def del_h(e):
                # گیت اینجا نیست: وضعیت ردیاب ممکن است از مینی‌اپ/پنل
                # تازه روشن شده باشد؛ _on_deleted اول وضعیت مشترک DB
                # را همگام می‌کند و بعد تصمیم می‌گیرد.
                await self._safe_handler("del_h", self._on_deleted, e)

            # ─── خروجی HTML چت (آیتم ۷، 2026-12-17) ─────────────
            # حذف تاریخچه/چت دوطرفه در تلگرام هندلر سطح‌بالای
            # تلتون ندارد؛ آپدیت خام UpdateDeleteHistory تنها
            # سیگنال آن است (حذف از دستگاه دیگر یا حذف دوطرفه‌ی
            # طرف مقابل، اگر تلگرام آن را به این سشن برساند).
            # اگر تلتون/تلگرام آن را نرساند، دستور .خروجی چت مسیر
            # دستی همان خروجی است.
            try:
                # روی تلتون زنده (1.46) ایمپورت UpdateDeleteHistory
                # از telethon.tl.types خطا می‌داد و هندلر اصلاً ثبت
                # نمی‌شد؛ فیلتر بر اساس نام کلاس آپدیت، بدون ایمپورت.
                @self.client.on(events.Raw(
                    func=lambda u: type(u).__name__
                    == "UpdateDeleteHistory"))
                async def del_hist_h(update):
                    await self._safe_handler(
                        "del_hist_h", self._on_delete_history, update)
            except Exception as _e:
                print(f"⚠️ [{self.tag}] هندلر حذف تاریخچه ثبت نشد: {_e}")

            self._handlers_registered = True

        # صف «کپی محتوا»: درخواست‌های مینی‌اپ/پنل در DB مشترک ثبت
        # می‌شوند و همین سلف (با اکانت خود کاربر) اجراشان می‌کند.
        if self._copy_queue_task is None or self._copy_queue_task.done():
            self._copy_queue_task = asyncio.create_task(
                self._copy_queue_loop())

        # v2.9.1: handler for Telegram service messages (sender 777000)
        # این‌ها warning هستند: "Account 2FA Reset"، "Your account was deleted" و...
        @self.client.on(events.NewMessage(from_users=TELEGRAM_SERVICE_ID))
        async def _on_service_warning(event):
            try:
                # v2.23.9 (AUDIT-47 51-e#9): پنجرهٔ ۲۴ساعته + اعلان فقط لحظهٔ رد
                # شدن از آستانه — قبلاً شمارنده هرگز ریست نمی‌شد و بعد از پیامِ
                # دومِ 777000 (شامل کدهای لاگین)، هر پیامِ بعدی یک نوتیف جدا به
                # OWNER می‌رفت (متنش شامل کد لاگین بود).
                _now_ts_warn = time.time()
                if _now_ts_warn - getattr(self, "_warn_window_start", 0.0) > 24 * 3600:
                    self._warn_window_start = _now_ts_warn
                    self._warn_count = 0
                    self._warn_notified = False
                self._warn_count += 1
                text = event.raw_text or ""
                print(f"⚠️ [{self.tag}] هشدار تلگرام: {text[:100]}")
                if self._warn_count >= WARN_NOTIFY_THRESHOLD and not getattr(self, "_warn_notified", False):
                    self._warn_notified = True
                    # v2.9.4: اگه _owner_notify_async موجود نبود، فقط print کن
                    try:
                        await _owner_notify_async(
                            f"⚠️ [{self.tag}] {self._warn_count} هشدار از تلگرام\n"
                            f"آخرین: {text[:200]}"
                        )
                    except NameError:
                        print(f"⚠️ [{self.tag}] {self._warn_count} هشدار از تلگرام: {text[:100]}")
                    except Exception:
                        pass
                # اگه warning حاوی "deleted" یا "banned" بود، account رو disable کن
                _low = text.lower()
                # v2.12.10 (QA2-EXPERT/QA2-DEBUG C5): v2.12.9 از substring
                # matching استفاده می‌کرد که false-positive می‌داد: «حذف نشد»
                # با «حذف» match می‌شد، «not deleted» با «deleted» match می‌شد.
                # حالا به‌جای substring، phrase-level matching می‌کنیم با
                # exclusion صریحِ negationها. کلماتِ مثبت (حذف شده/has been
                # deleted) فعال می‌شن، negationها (حذف نشد/not deleted) نه.
                _CRITICAL_WARN_PHRASES_EN = (
                    "account has been deleted",
                    "your account was deleted",
                    "is deleted",
                    "account is banned",
                    "account has been banned",
                    "account has been terminated",
                    "your account has been terminated",
                    "violated telegram's terms",
                    "account was deactivated",
                    "account has been frozen",
                    "session was terminated",
                )
                _CRITICAL_WARN_PHRASES_FA = (
                    "حساب شما حذف شده",
                    "اکانت شما حذف شده",
                    "حساب شما حذف گردید",
                    "حساب شما حذف خواهد شد",
                    "حساب شما مسدود شد",
                    "اکانت شما مسدود شد",
                    "حساب شما محدود شد",
                    "حساب شما غیرفعال شد",
                    "حساب شما بسته شد",
                    "حساب شما نقض",
                    "حساب شما خلاف",
                    "از تلگرام حذف",
                    "از تلگرام خارج",
                )
                _NEGATION_HINTS = (
                    "حذف نشد", "حذف نشده", "حذف نخواهد شد",
                    "حذف شده نیست", "حذف شده اند نیست",  # v2.12.25 (DEEP-10-LOGIC #10)
                    "مسدود نیست", "محدود نیست", "غیرفعال نیست",
                    "بسته نشده", "بسته نیست",
                    "not deleted", "wasn't deleted", "was not deleted",
                    "not banned", "isn't banned", "is not banned",
                    "not terminated", "isn't terminated",
                    "تماس با پشتیبانی",  # support contact info — always benign
                )
                # اول چک کن negation هست — اگه هست، یقین false-positive است
                if (any(_n in _low for _n in _NEGATION_HINTS)
                        or any(_n in text for _n in _NEGATION_HINTS)):
                    print(f"⚠️ [{self.tag}] warning با negation شناسایی شد — ignored: {text[:80]}")
                elif (any(_p in _low for _p in _CRITICAL_WARN_PHRASES_EN)
                        or any(_p in text for _p in _CRITICAL_WARN_PHRASES_FA)):
                    print(f"⛔ [{self.tag}] warning بحرانی — غیرفعال‌سازی خودکار")
                    # v2.9.4: self.sb در SelfBot تعریف نشده — از
                    # module-level load_config/save_config استفاده می‌کنیم
                    try:
                        cfg = load_config()
                        if self.tag in cfg and isinstance(cfg[self.tag], dict):
                            cfg[self.tag]["disabled"] = True
                            cfg[self.tag]["disabled_reason"] = "telegram_warning"
                            save_config(cfg)
                            print(f"✅ [{self.tag}] اکانت غیرفعال شد (telegram_warning)")
                    except Exception as _e:
                        print(f"⚠️ [{self.tag}] disable failed: {_e}")
                    # v2.12.9 (QA-DEBUG C5/B2): قبلاً فقط disabled=True ست می‌شد
                    # ولی نمونه‌ی در حال اجرا به کار ادامه می‌داد تا restart بعدی.
                    # حالا مستقیم self.stop() رو صدا می‌زنیم تا همون لحظه قطع بشه
                    # و ریسکِ تشدیدِ ban کاهش پیدا کنه.
                    try:
                        await self.stop()
                        print(f"🛑 [{self.tag}] نمونه‌ی زنده متوقف شد (telegram_warning)")
                    except Exception as _e:
                        print(f"⚠️ [{self.tag}] stop after warning failed: {_e}")
            except Exception as _e:
                print(f"⚠️ [{self.tag}] service warning handler error: {_e}")

        if self.watchdog_task and not self.watchdog_task.done():
            self.watchdog_task.cancel()
            await asyncio.gather(self.watchdog_task, return_exceptions=True)
        self.watchdog_task = asyncio.create_task(self._watchdog_loop())

        if self._memory_log_task is None:
            self._memory_log_task = asyncio.create_task(self._memory_log_loop())

        # ─── بررسی نهایی سلامت (READY فقط بعد از همه‌ی این‌ها) ────────────
        # قبل از اعلام «آماده»، مطمئن می‌شویم کلاینت واقعاً وصل و احراز
        # هویت‌شده است، هندلرها ثبت شده‌اند و واچ‌داگ زنده است. اگر هرکدام
        # ناقص باشد، start با خطای واضح شکست می‌خورد تا run_bot retry کند و
        # هیچ‌جا «فعال»ِ دروغین نشان داده نشود.
        if not self.client or not self.client.is_connected():
            raise Exception(
                f"اکانت {self.tag}: پس از استارت، اتصال برقرار نیست [READY-CHECK]"
            )
        try:
            if not await asyncio.wait_for(self.client.is_user_authorized(), timeout=20):
                raise Exception(
                    f"اکانت {self.tag}: سشن احراز هویت نشده است [READY-CHECK]"
                )
        except asyncio.TimeoutError:
            raise Exception(
                f"اکانت {self.tag}: تایم‌اوت در بررسی احراز هویت [READY-CHECK]"
            )
        if not self._handlers_registered:
            raise Exception(
                f"اکانت {self.tag}: هندلرهای پیام ثبت نشده‌اند [HANDLER_REGISTER]"
            )
        if not (self.watchdog_task and not self.watchdog_task.done()):
            raise Exception(
                f"اکانت {self.tag}: واچ‌داگ اجرا نشده است [READY-CHECK]"
            )

        self.started = time.time()
        self._set_status("ready")
        print(f"✅ [SESSION][{self.tag}][READY] اکانت آماده است")
        return self.client

    def _try_enable_tcp_keepalive(self) -> None:
        """
        تلاش best-effort برای فعال‌سازی TCP keepalive روی سوکت خام زیرِ کانکشن
        تلتون. مسیر دسترسی به سوکت خام جزئیات پیاده‌سازی داخلی و مستندنشده‌ی
        Telethon است — به همین دلیل این تابع کاملاً در try/except پیچیده شده
        و شکست آن هرگز نباید جلوی اجرای بقیه‌ی برنامه را بگیرد.
        """
        try:
            import socket as _socket
            sender = getattr(self.client, "_sender", None)
            conn = getattr(sender, "_connection", None) if sender else None
            writer = getattr(conn, "_writer", None) if conn else None
            transport = writer.transport if writer is not None else None
            sock = transport.get_extra_info("socket") if transport is not None else None
            if sock is None:
                return
            sock.setsockopt(_socket.SOL_SOCKET, _socket.SO_KEEPALIVE, 1)
            if hasattr(_socket, "TCP_KEEPIDLE"):
                sock.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_KEEPIDLE, 30)
            if hasattr(_socket, "TCP_KEEPINTVL"):
                sock.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_KEEPINTVL, 10)
            if hasattr(_socket, "TCP_KEEPCNT"):
                sock.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_KEEPCNT, 3)
            print(f"🔌 [{self.tag}] TCP keepalive روی سوکت فعال شد")
        except Exception as e:
            print(f"ℹ️ [{self.tag}] فعال‌سازی TCP keepalive ممکن نشد (بی‌اهمیت): {e}")

    async def _watchdog_loop(self):
        """
        هر ۹۰ ثانیه یک درخواست سبک (GetStateRequest) با timeout مشخص
        می‌فرستیم. اگر پاسخ در بازه‌ی زمانی معقول نرسد، یعنی کانکشن مرده
        است — کلاینت را به‌زور قطع می‌کنیم تا مسیر reconnect استاندارد فعال
        شود.
        """
        while True:
            try:
                await asyncio.sleep(90)
                if not self.client or not self.client.is_connected():
                    continue
                try:
                    await asyncio.wait_for(
                        self.client(GetStateRequest()), timeout=20
                    )
                except asyncio.TimeoutError:
                    print(f"🩺 [{self.tag}] Watchdog: کانکشن پاسخ نداد (تایم‌اوت) — قطع اجباری برای reconnect")
                    try:
                        await self.client.disconnect()
                    except Exception:
                        pass
                except errors.FloodWaitError as _fe:
                    # v2.9.1: ثبت flood_until برای coordination
                    import time as _t
                    self._flood_until = _t.time() + (_fe.seconds or 30) + FLOOD_RECOVER_GRACE
                    print(f"⏳ [{self.tag}] FloodWait {_fe.seconds}s در watchdog — flood_until ست شد")
                except Exception as e:
                    print(f"🩺 [{self.tag}] Watchdog: خطا در چک سلامت کانکشن ({e}) — قطع اجباری برای reconnect")
                    try:
                        await self.client.disconnect()
                    except Exception:
                        pass
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در watchdog_loop (ادامه می‌دهد): {e}")
                await asyncio.sleep(10)

    async def _stop_watchdog(self):
        if self.watchdog_task:
            self.watchdog_task.cancel()
            await asyncio.gather(self.watchdog_task, return_exceptions=True)
            self.watchdog_task = None

    async def _memory_log_loop(self):
        while True:
            try:
                await asyncio.sleep(600)  # هر ۱۰ دقیقه
                if resource is not None:
                    try:
                        maxrss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
                        print(f"📊 [{self.tag}] مصرف اوج حافظه‌ی کل پروسه تا این لحظه: {maxrss_mb:.1f}MB")
                    except Exception:
                        pass
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در memory_log_loop (ادامه می‌دهد): {e}")
                await asyncio.sleep(10)

    async def _load_persisted_state(self) -> int:
        state = get_all_state(self.tag)
        if not state:
            return 0

        self.enabled = state.get("enabled", self.enabled)
        # v2.12.23 (QA10-UX-LONG BUG#1): قبلاً در v2.12.5 هاردکد False
        # بود که persisted True رو override می‌کرد. این یعنی بعد از هر
        # restart، time کاربر خاموش می‌شد و باید دوباره `.تایم روشن` می‌زد.
        # حالا persisted state رو احترام می‌ذاریم (مثل bio_enabled در خط
        # بعدی).
        self.time_enabled = state.get("time_enabled", self.time_enabled)
        self.online_enabled = state.get("online_enabled", self.online_enabled)
        _pm = state.get("presence_mode")
        self.presence_mode = _pm if _pm in ("online", "offline", "normal") \
            else ("online" if self.online_enabled else "offline")
        self.online_enabled = self.presence_mode == "online"
        self.auto_read_pv = state.get("auto_read_pv", self.auto_read_pv)
        self.auto_read_group = state.get("auto_read_group", self.auto_read_group)
        self.auto_read_channel = state.get("auto_read_channel", self.auto_read_channel)
        self.silence_all = state.get("silence_all", self.silence_all)
        silence_pv_raw = state.get("silence_pv")
        if silence_pv_raw:
            try:
                parsed = json.loads(silence_pv_raw) if isinstance(silence_pv_raw, str) else silence_pv_raw
                self.silence_pv = {int(k): True for k in parsed} if isinstance(parsed, dict) else {}
            except Exception:
                self.silence_pv = {}
        self.current_font = state.get("current_font", self.current_font)
        if self.current_font not in _FONT_DIGITS and self.current_font != "normal":
            self.current_font = "bold"
        self.clock_base = normalize_clock_base(state.get("clock_base", self.clock_base))
        self.clock_hour12 = bool(state.get("clock_hour12", self.clock_hour12))
        _sep = state.get("clock_separator", self.clock_separator)
        self.clock_separator = _sep if _sep in CLOCK_SEPARATORS else ":"
        self.clock_show_date = bool(state.get("clock_show_date", self.clock_show_date))
        self.base_name = (state.get("base_name", self.base_name) or "")[:MAX_BASE_NAME_LEN]
        self.bio_enabled = state.get("bio_enabled", self.bio_enabled)
        self.base_bio = state.get("base_bio", self.base_bio)
        # v2.12.24: load login code guard
        self.login_code_guard = state.get("login_code_guard", False)

        self.tabchi_chat = state.get("tabchi_chat", self.tabchi_chat)
        self.tabchi_text = state.get("tabchi_text", self.tabchi_text)
        self.tabchi_media = state.get("tabchi_media", self.tabchi_media)
        self.tabchi_interval = state.get("tabchi_interval", self.tabchi_interval)
        tabchi_running = state.get("tabchi_running", False)
        raw_next_run = state.get("tabchi_next_run_at")
        try:
            self.tabchi_next_run_at = float(raw_next_run) if raw_next_run is not None else None
        except (TypeError, ValueError):
            self.tabchi_next_run_at = None

        self.tracker_enabled = state.get("tracker_enabled", self.tracker_enabled)

        enemies_raw = state.get("enemies")
        if enemies_raw:
            try:
                parsed = json.loads(enemies_raw) if isinstance(enemies_raw, str) else enemies_raw
                self.enemies = {int(k): list(v) for k, v in parsed.items()}
            except (json.JSONDecodeError, ValueError, TypeError):
                self.enemies = {}

        if self.time_enabled:
            await self._start_time_loops()
        if self.bio_enabled:
            await self._start_bio_loop()
        # توجه: حلقه‌ی حضور (presence) اینجا شرطی استارت نمی‌شود — باید
        # صرف‌نظر از online_enabled همیشه اجرا شود. استارت آن در start()
        # به‌طور غیرشرطی انجام می‌شود.

        can_resume_tabchi = self.tabchi_chat and (
            self.tabchi_text or (self.tabchi_media and os.path.exists(self.tabchi_media))
        )
        if tabchi_running and can_resume_tabchi:
            self.tabchi_enabled = True
            await self._start_tabchi()
        elif tabchi_running:
            print(f"⚠️ [{self.tag}] تبچی: قابل بازیابی نبود (چت/متن/رسانه‌ی معتبر موجود نیست) — در DB غیرفعال شد")
            set_state(self.tag, "tabchi_running", False)
            try:
                await asyncio.wait_for(
                    self.client.send_message(
                        "me",
                        "⚠️ تبچی پس از این اتصال دوباره فعال نشد، چون چت/متن/رسانه‌ی "
                        "ذخیره‌شده دیگر معتبر نیست (مثلاً فایل رسانه از دیسک پاک شده). "
                        "لطفاً دوباره با «انتخاب تبچی» تنظیمش کنید."
                    ),
                    timeout=15,
                )
            except Exception:
                pass

        return len(state)

    def _clean_name(self, name: str) -> str:
        name = re.sub(r'^(\[\d{2}:\d{2}\]\s*|\d{2}:\d{2}\s*)+', '', name)
        cleaned = name.replace("[", "").replace("]", "").strip() or "User"
        return cleaned[:MAX_BASE_NAME_LEN]

    def _uptime(self) -> str:
        up = int(time.time() - self.started)
        h, r = divmod(up, 3600)
        m, s = divmod(r, 60)
        return f"{h}h {m}m {s}s"

    async def _bg_request(self, request, timeout: int = 20, label: str = "پس‌زمینه"):
        """
        یک لایه‌ی محافظتی مرکزی برای *همه‌ی* درخواست‌هایی که از حلقه‌های
        پس‌زمینه (name_loop/bio_loop/presence_loop) فرستاده می‌شوند —
        جاهایی که هیچ کاربری منتظر پاسخ فوری نیست، پس بی‌سروصدا رد شدن از
        یک درخواست ناموفق (به‌جای اسپم‌کردن لاگ) کاملاً قابل قبول است.

        قبلاً هر کدام از _set_profile/_set_bio/_presence_loop جداگانه یک
        چک is_connected() + یک except ConnectionError + یک except Exception
        با فیلتر رشته‌ی "disconnected" داشتند — سه پیاده‌سازی تقریباً یکسان
        و پراکنده که نگه‌داری‌شان سخت بود و هر جای جدیدی که این الگو لازم
        می‌شد (یا هر تغییر بعدی) به‌راحتی ممکن بود یکی را از قلم بیندازد و
        دوباره باعث اسپم "Cannot send requests while disconnected" در لاگ
        شود. این تابع همان منطق را یک‌بار و مرکزی پیاده می‌کند.

        پارامتر label فقط برای شناسایی منبع خطا در لاگ استفاده می‌شود (مثلاً
        "نام" یا "بیو")، چون خودِ این تابع مشترک بین چند صدازننده است.

        بازمی‌گرداند: نتیجه‌ی درخواست در صورت موفقیت، یا None اگر به هر
        دلیل (قطعی، تایم‌اوت، یا هر خطای دیگر) ناموفق بود.
        """
        if not self.client or not self.client.is_connected():
            return None
        try:
            self._api_calls_today = getattr(self, "_api_calls_today", 0) + 1
            return await asyncio.wait_for(self.client(request), timeout=timeout)
        except errors.FloodWaitError as e:
            # v2.9.1: ثبت flood_until
            import time as _t
            self._flood_until = _t.time() + (e.seconds or 30) + FLOOD_RECOVER_GRACE
            print(f"⏳ [{self.tag}] FloodWait {e.seconds}s در bg_request — flood_until ست شد")
            await asyncio.sleep(e.seconds + 2)
            return None
        except asyncio.CancelledError:
            raise
        except (errors.AuthKeyError, errors.AuthKeyDuplicatedError):
            # این خطا باید به صدازننده برسد — صدازننده‌هایی مثل presence_loop
            # با دیدن این خطا کامل خارج می‌شوند (اکانت دیگر معتبر نیست)،
            # پس نباید اینجا بلعیده شود مثل بقیه‌ی خطاهای موقتی.
            raise
        except (ConnectionError, asyncio.TimeoutError):
            # کانکشن قطع بود یا در همان لحظه قطع شد — بی‌سروصدا رد شو.
            # منتظر ماندن با یک sleep کوتاه اینجا لازم نیست چون صدازننده
            # (حلقه‌ی name/bio/presence) خودش قبل از تلاش بعدی می‌خوابد.
            return None
        except Exception as e:
            # هر خطای دیگری که رشته‌اش صراحتاً نشان‌دهنده‌ی قطعی است هم
            # بی‌سروصدا رد می‌شود؛ فقط خطاهای واقعاً غیرمنتظره لاگ می‌شوند.
            msg = str(e).lower()
            if "disconnected" in msg or "not connected" in msg:
                return None
            print(f"⚠️ [{self.tag}] خطا در {label}: {e}")
            return None

    @staticmethod
    def _parse_tg_link(link: str):
        # scheme اختیاری (کاربر معمولاً بدونِ https می‌فرستد)، و هر چیزی بعد
        # از شماره‌ی پیام (؟single، ؟comment=…) نادیده گرفته می‌شود.
        # v2.19.4 (AUDIT-36 L6): دامنه‌ی telegram.me هم پشتیبانی می‌شود و در
        # پیامِ داخلِ تاپیک (t.me/g/5/9 → msg=9) آخرین id ملاک است، نه idِ
        # ریشه‌ی تاپیک — قبلاً پیامِ اشتباه یا «پیدا نشد» می‌داد.
        from cianet import miniapp_api as _ma
        return _ma.parse_tg_link(link)

    # سقفِ کلِ عملیات کپی (ثانیه) و سقفِ حجمِ فایل. جدا از پوششِ ۹۰ ثانیه‌ی
    # _safe_handler، چون کپی می‌تواند مشروعاً چند دقیقه طول بکشد — ولی نه
    # ساعت‌ها.
    COPY_TIMEOUT = 300
    COPY_MAX_BYTES = 2 * 1024 * 1024 * 1024      # ۲ گیگابایت (سقفِ خودِ تلگرام)

    async def _do_broadcast(self, event, reply_msg, target_type: str) -> None:
        """
        v2.12.18: بدنه‌ی واقعیِ broadcast. خارج از پوششِ ۹۰ ثانیه‌ی
        _safe_handler اجرا می‌شه (با _spawn_bg صدا زده شده) تا بتونه
        ۱۰۰۰ تا ارسال رو در ۳۰+ دقیقه انجام بده.

        v2.12.20: skip _gate_outbound (daily cap) — فقط FloodWait رعایت می‌شه.
        v2.12.23: CancelledError handler (restart mid-broadcast no longer stuck).
        v2.12.23: noforwards check — رد کردن پیام‌های محافظت‌شده.

        anti-ban features:
        - delay تصادفی ۱-۳ ثانیه بین هر ارسال
        - FloodWait handling با _flood_until coordination
        - skip self/bot/non-matching dialogs

        گزارش نهایی به event.edit ارسال می‌شه.
        """
        sent_ok = 0
        sent_fail = 0
        skipped = 0
        import time as _t
        import random as _random

        # v2.12.23 (QA10-STRESS BUG#7): CancelledError handler.
        # اگه restart وسط broadcast بشه، task cancel می‌شه. بدون این handler،
        # کاربر روی «📨 شروع ارسال...» گیر می‌کرد. حالا یه پیام نهایی
        # فرستاده می‌شه (به‌حداکثر توان) تا کاربر بدونه چی شده.
        try:
            # v2.12.23 (QA10-TELEGRAM): noforwards check — اگه پیام
            # محافظت‌شده (noforwards) باشه، تلگرام اجازه فوروارد نمی‌ده.
            if getattr(reply_msg, 'noforwards', False):
                try:
                    await event.edit(
                        "❌ این پیام محافظت‌شده است و امکان فوروارد ندارد.\n"
                        "از یه پیام دیگه استفاده کن."
                    )
                except Exception:
                    pass
                return

            try:
                dialogs = await self.client.get_dialogs(limit=1000)
            except Exception as _e:
                try:
                    await event.edit(f"❌ خطا در گرفتن لیست: {_e}")
                except Exception:
                    pass
                return

            # v2.12.23 (QA10-STRESS BUG#3): اگه بیش از ۱۰۰۰ چت داشته باشه،
            # به کاربر اطلاع بده که فقط ۱۰۰۰ تای اول ارسال می‌شه.
            _total_dialogs = len(dialogs)
            if _total_dialogs >= 1000:
                try:
                    await event.edit(
                        f"⚠️ توجه: بیش از ۱۰۰۰ چت داری. فقط ۱۰۰۰ تای اول ارسال می‌شه.\n"
                        f"⏳ ادامه ارسال..."
                    )
                except Exception:
                    pass

            for d in dialogs:
                # فیلتر کردن بر اساس نوع
                if target_type == "pv":
                    if not d.is_user:
                        skipped += 1
                        continue
                    if d.entity and getattr(d.entity, "is_self", False):
                        skipped += 1
                        continue
                    if d.entity and getattr(d.entity, "bot", False):
                        skipped += 1
                        continue
                else:  # group
                    if not (d.is_group or d.is_megagroup):
                        skipped += 1
                        continue

                # v2.12.20: broadcast نباید از _gate_outbound استفاده کنه.
                # فقط FloodWait رو رعایت می‌کنه (نه daily cap).

                # چک کن FloodWait recovery فعال نیست
                import time as _t_chk
                if self._flood_until and _t_chk.time() < self._flood_until:
                    skipped += 1
                    continue

                _bcast_owner_key = str(self.cfg.get("owner_user_id") or self.cfg.get("tg_user_id") or self.tag)
                if not increment_broadcast_daily_count(_bcast_owner_key, 1, cap=OUT_DAILY_MAX):
                    skipped += 1
                    try:
                        await event.edit(
                            f"⚠️ سقف ارسال روزانه ({OUT_DAILY_MAX} پیام در روز) پر شد.\n"
                            f"✅ موفق: {sent_ok} | ❌ ناموفق: {sent_fail} | ⏭ ردشده: {skipped}"
                        )
                    except Exception:
                        pass
                    return
                # ارسال (forward)
                try:
                    await reply_msg.forward_to(d.id)
                    sent_ok += 1
                    # delay تصادفی ۱-۳ ثانیه برای anti-ban
                    _delay = 1.0 + _random.random() * 2.0
                    await asyncio.sleep(_delay)
                except errors.FloodWaitError as _fwe:
                    # صبر کن تا FloodWait تموم بشه
                    _wait_sec = (_fwe.seconds or 30) + 2
                    self._flood_until = _t.time() + _wait_sec
                    print(f"⏳ [broadcast:{self.tag}] FloodWait {_wait_sec}s "
                          f"(flood_until coordinated)")
                    await asyncio.sleep(_wait_sec)
                    # retry یک‌بار
                    try:
                        await reply_msg.forward_to(d.id)
                        sent_ok += 1
                    except Exception as _e:
                        sent_fail += 1
                        print(f"⚠️ [broadcast:{self.tag}] retry fail to {d.id}: "
                              f"{type(_e).__name__}")
                except Exception as _e:
                    sent_fail += 1
                    print(f"⚠️ [broadcast:{self.tag}] send fail to {d.id}: "
                          f"{type(_e).__name__}: {str(_e)[:80]}")
                    continue

        except asyncio.CancelledError:
            # v2.12.23 (QA10-STRESS BUG#7): restart وسط broadcast.
            # به کاربر اطلاع بده که ارسال ناقص مونده.
            _total = sent_ok + sent_fail + skipped
            print(f"⚠️ [broadcast:{self.tag}] CANCELLED — sent={sent_ok}, "
                  f"fail={sent_fail}, skipped={skipped}")
            try:
                await self.client.send_message(
                    "me",
                    f"⚠️ ارسال به {'پیوی' if target_type == 'pv' else 'گروه'}‌ها "
                    f"ناقص متوقف شد (restart).\n\n"
                    f"📊 آمار تا لحظه توقف:\n"
                    f"• ✅ موفق: {fa_digits(sent_ok)}\n"
                    f"• ❌ ناموفق: {fa_digits(sent_fail)}\n"
                    f"• ⏭ رد شده: {fa_digits(skipped)}\n"
                    f"• 📋 مجموع: {fa_digits(_total)}\n\n"
                    f"برای ادامه، دوباره `.ارسال به پیوی` رو بزن."
                )
            except Exception:
                pass
            raise  # propagate cancellation
        except Exception as _e:
            # هر خطای غیرمنتظره دیگه
            print(f"❌ [broadcast:{self.tag}] unexpected error: {type(_e).__name__}: {_e}")
            try:
                await event.edit(
                    f"❌ خطای غیرمنتظره در ارسال: {_e}\n\n"
                    f"📊 آمار تا لحظه خطا:\n"
                    f"• ✅ موفق: {fa_digits(sent_ok)}\n"
                    f"• ❌ ناموفق: {fa_digits(sent_fail)}\n"
                    f"• ⏭ رد شده: {fa_digits(skipped)}"
                )
            except Exception:
                pass

        # گزارشِ نهایی
        _total = sent_ok + sent_fail + skipped
        try:
            await event.edit(
                f"✅ ارسال به {'پیوی' if target_type == 'pv' else 'گروه'}‌ها تمام شد!\n\n"
                f"📊 آمار:\n"
                f"• ✅ موفق: {fa_digits(sent_ok)}\n"
                f"• ❌ ناموفق: {fa_digits(sent_fail)}\n"
                f"• ⏭ رد شده: {fa_digits(skipped)}\n"
                f"• 📋 مجموع: {fa_digits(_total)}"
            )
        except Exception as _e:
            # اگه event.edit fail شد (مثلاً پیام پاک شده)، از send_message استفاده کن
            print(f"⚠️ [broadcast:{self.tag}] final report edit failed: "
                  f"{type(_e).__name__}")
            try:
                await self.client.send_message(
                    "me",
                    f"✅ ارسال به {'پیوی' if target_type == 'pv' else 'گروه'}‌ها "
                    f"تمام شد!\n\n"
                    f"📊 آمار:\n"
                    f"• ✅ موفق: {fa_digits(sent_ok)}\n"
                    f"• ❌ ناموفق: {fa_digits(sent_fail)}\n"
                    f"• ⏭ رد شده: {fa_digits(skipped)}\n"
                    f"• 📋 مجموع: {fa_digits(_total)}"
                )
            except Exception:
                pass

    # ─── مالک، تحویل به پیوی ربات، وضعیت مشترک ردیاب ─────────────
    def _owner_ids(self):
        """همه‌ی آیدی‌هایی که ممکن است مالک این سلف باشند.

        owner_user_id از config تازه خوانده می‌شود (کش ۳۰ ثانیه‌ای) تا
        تعیین مالکِ سلفِ بدون مالک در حین اجرا هم صف‌های مینی‌اپ را
        برای مالک جدید باز کند، بدون ری‌استارت."""
        cfg = dict(self.cfg) if isinstance(self.cfg, dict) else {}
        try:
            if time.time() - getattr(self, "_cfg_owner_at", 0) >= 30:
                self._cfg_owner_at = time.time()
                from cianet.core import load_config as _lc
                fresh = (_lc() or {}).get(self.tag)
                if isinstance(fresh, dict):
                    self._cfg_owner_fresh = {
                        k: fresh.get(k)
                        for k in ("owner_user_id", "tg_user_id")}
            cfg.update(getattr(self, "_cfg_owner_fresh", {}) or {})
        except Exception:
            pass
        ids = []
        for v in (cfg.get("owner_user_id"), cfg.get("tg_user_id"),
                  self.my_id):
            try:
                v = int(v)
            except (TypeError, ValueError):
                continue
            if v and v not in ids:
                ids.append(v)
        return ids

    def _owner_uid(self):
        ids = self._owner_ids()
        return ids[0] if ids else None

    async def _deliver_to_bot_pv(self, text=None, file=None, caption=None,
                                 voice_note=False, progress_callback=None,
                                 via_helper=True, owner_id=None):
        """تحویل به پیوی ربات کاربر؛ اگر ربات در دسترس نبود، Saved
        Messages تا محتوا گم نشود. برچسب مقصد را برمی‌گرداند.

        via_helper=True (ادمین‌های گروه + نوتیف ردیاب، 2026-12-17):
        مقصد پیوی ربات کمکی است — همان ربات پنل — و اگر در دسترس
        نبود مستقیم Saved Messages؛ هرگز ربات اصلی."""
        owner = owner_id or self._owner_uid()
        if owner and via_helper:
            try:
                from cianet.bots.helper import HelperBot as _HB
                if await _HB.deliver_via_helper(
                        owner, text=text, file=file, caption=caption,
                        voice_note=voice_note,
                        progress_callback=progress_callback):
                    return "پیوی ربات کمکی"
            except Exception:
                pass
        elif owner:
            try:
                if file is not None:
                    if await _deliver_file_via_bot(
                            owner, file, caption=caption,
                            voice_note=voice_note,
                            progress_callback=progress_callback):
                        return "پیوی ربات"
                elif text and await _deliver_via_bot(owner, text):
                    return "پیوی ربات"
            except Exception:
                pass
        # مسیر جایگزین: Saved Messages خود اکانت — همان نقل‌قول برجسته
        from cianet.miniapp_api import markdown_to_blockquote_html
        if file is not None:
            try:
                sent = await self.client.send_file(
                    "me", file,
                    caption=(markdown_to_blockquote_html(caption)
                             if caption else None),
                    parse_mode="html" if caption else None,
                    voice_note=bool(voice_note),
                    progress_callback=progress_callback)
            except Exception:
                sent = await self.client.send_file(
                    "me", file, caption=caption or None,
                    voice_note=bool(voice_note),
                    progress_callback=progress_callback)
        else:
            try:
                sent = await self.client.send_message(
                    "me", markdown_to_blockquote_html(text or ""),
                    parse_mode="html")
            except Exception:
                sent = await self.client.send_message("me", text or "")
        return "Saved Messages" if sent is not None else None

    def _sync_tracker_setting(self, force=False):
        """وضعیت ردیاب را با DB مشترک (مینی‌اپ/پنل/دستور) همگام می‌کند.

        خواندن DB حداکثر هر ۵ ثانیه است. اگر در DB هنوز چیزی ثبت نشده
        ولی وضعیت قدیمیِ همین اکانت روشن است، یک بار به DB مهاجرت
        می‌کند تا مینی‌اپ هم همان را ببیند.
        """
        now = time.time()
        if not force and now - getattr(self, "_tracker_sync_at", 0.0) < 5:
            return self.tracker_enabled
        self._tracker_sync_at = now
        owner = self._owner_uid()
        if not owner:
            return self.tracker_enabled
        try:
            from cianet.core import DB_PATH as _db
            from cianet import miniapp_api as _ma
            shared = _ma.get_tracker_enabled(_db, owner)
            if shared is None:
                # نصب تازه (مثل ویندوز): ردیاب مثل نسخه اول پیش‌فرض روشن
                # است؛ خاموش‌کردن صریح کاربر در DB می‌ماند و محترم است.
                self.tracker_enabled = True
                _ma.set_tracker_enabled(_db, owner, True)
                return self.tracker_enabled
            if shared != self.tracker_enabled:
                self.tracker_enabled = shared
                self._persist(tracker_enabled=shared)
                if not shared:
                    self._clear_tracker_cache()
        except Exception:
            pass
        return self.tracker_enabled

    def _set_tracker_enabled(self, enabled):
        """روشن/خاموش ردیاب در هر سه جا: همین اکانت + DB مشترک."""
        self.tracker_enabled = bool(enabled)
        self._tracker_sync_at = time.time()
        self._persist(tracker_enabled=self.tracker_enabled)
        owner = self._owner_uid()
        if owner:
            try:
                from cianet.core import DB_PATH as _db
                from cianet import miniapp_api as _ma
                _ma.set_tracker_enabled(_db, owner, self.tracker_enabled)
            except Exception:
                pass
        if not self.tracker_enabled:
            self._clear_tracker_cache()
        return self.tracker_enabled

    def _sync_presence_mode(self, force=False):
        """حالت حضور را با DB مشترک همگام می‌کند (حداکثر هر ۵ ثانیه)."""
        now = time.time()
        if not force and now - getattr(self, "_presence_sync_at", 0.0) < 5:
            return self.presence_mode
        self._presence_sync_at = now
        owners = self._owner_ids()
        if not owners:
            return self.presence_mode
        try:
            from cianet.core import DB_PATH as _db
            from cianet import miniapp_api as _ma
            # مینی‌اپ/پنل با آیدی فرستنده می‌نویسند که ممکن است آیدی
            # اکانت تلگرام باشد نه owner اول — همه آیدی‌های این سلف خوانده می‌شود
            shared = _ma.get_presence_mode_for_ids(_db, owners)
            if shared is None:
                for _o in owners:
                    _ma.set_presence_mode(_db, _o, self.presence_mode)
            elif shared != self.presence_mode:
                self.presence_mode = shared
                self.online_enabled = shared == "online"
                self._persist(presence_mode=shared,
                              online_enabled=self.online_enabled)
        except Exception:
            pass
        return self.presence_mode

    async def _set_presence_mode(self, mode, apply_now=True):
        """تنظیم حالت حضور در هر سه جا + اعمال فوری روی تلگرام.

        online: وضعیت آنلاین اعلام می‌شود و حلقه‌ی حضور هر ~۵۰ ثانیه
        تکرارش می‌کند تا حتی وقتی کاربر آفلاین است آنلاین دیده شود.
        offline: وضعیت آفلاین صریح اعلام و دوره‌ای تکرار می‌شود تا
        حتی وقتی آنلاین است آفلاین دیده شود. normal: اجباری نیست.
        """
        if mode not in ("online", "offline", "normal"):
            raise ValueError(mode)
        self.presence_mode = mode
        self.online_enabled = mode == "online"
        self._presence_sync_at = time.time()
        self._persist(presence_mode=mode, online_enabled=self.online_enabled)
        for owner in self._owner_ids():
            try:
                from cianet.core import DB_PATH as _db
                from cianet import miniapp_api as _ma
                _ma.set_presence_mode(_db, owner, mode)
            except Exception:
                pass
        if apply_now and self.client and self.client.is_connected():
            try:
                # normal هم یک‌بار آنلاین اعلام می‌شود تا خاموش‌کردن
                # همیشه‌آفلاین واقعاً دیده شود؛ بعدش تلگرام تصمیم می‌گیرد
                await self.client(UpdateStatusRequest(
                    offline=(mode == "offline")))
            except Exception:
                pass
        return mode

    @staticmethod
    async def _edit_price_quote(event, text):
        """Fallback text price in a real highlighted quote block."""
        from cianet.miniapp_api import markdown_to_blockquote_html
        await event.edit(
            markdown_to_blockquote_html(text, expandable=False),
            parse_mode="html")

    async def _send_price_photo(self, event, title, rows, caption,
                                  logo_bytes=None, accent=(255, 45, 120),
                                  amount=None):
        """قیمت به‌صورت عکس کارت + کپشن در همان چت (گروه/پیوی).

        ادیت پیام متنی نمی‌تواند عکس بچسباند، پس عکس پیام جدید است و
        پیام دستور پاک می‌شود. False یعنی fallback متنی لازم است.
        """
        try:
            candles = []
            try:
                candles = await asyncio.wait_for(
                    fetch_price_candles(str(title)), timeout=10)
            except Exception:
                candles = []
            card = render_price_card_bytes(title, rows, logo_bytes, accent,
                                           candles=candles)
            # کپشن جدولی مونواسپیس با آمار ۲۴ ساعته (سقف/کف از کندل‌ها)
            caption = format_price_caption_html(
                title, rows, candles=candles, amount=amount)
            # No bare-logo photo: if the dark candlestick card cannot
            # be rendered, the caller falls back to the text price.
            if not card:
                return False
            data = card
            bio = io.BytesIO(data)
            bio.name = f"{str(title).lower().replace(' ', '-')}-price.png"
            _tok = _DICE_GATE_BYPASS.set(True)
            try:
                await self.client.send_file(event.chat_id, bio, caption=caption,
                                            parse_mode="html")
            finally:
                _DICE_GATE_BYPASS.reset(_tok)
            try:
                await event.delete()
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _reply_lists(self, force=False):
        """(enemy_ids, friend_ids, enemy_texts, friend_texts) از DB مشترک.

        کش ۱۵ ثانیه‌ای تا هر پیام ورودی کوئری نزند؛ ویرایش از مینی‌اپ/
        پنل/دستور حداکثر ۱۵ ثانیه بعد اثر می‌کند (دستور خودش force می‌کند).
        متن‌ها نوشته‌ی خود کاربرند؛ دشمن بدون متنِ کاربر از پاسخ‌های
        خنثی پیش‌فرض استفاده می‌کند و دوست فقط با متن کاربر جواب می‌گیرد.
        """
        now = time.time()
        ts, eids, fids, etexts, ftexts = getattr(
            self, "_reply_lists_cache", (0.0, set(), set(), [], []))
        if not force and now - ts < 15:
            return eids, fids, etexts, ftexts
        try:
            from cianet.core import DB_PATH
            from cianet import miniapp_api as _ma
            from cianet import phase2 as _p2
            uid = self._owner_uid()
            # مهاجرت یک‌باره‌ی دشمن‌های قدیمی bot_states (به‌ازای چت) به
            # لیست مشترک enemies/p2_enemies؛ بعد از آن bot_states خالی
            # می‌شود تا حذف از مینی‌اپ/پنل واقعاً پاسخ را قطع کند.
            if uid and getattr(self, "enemies", None):
                _legacy = [int(_t) for _ids in list(self.enemies.values())
                           for _t in (_ids or [])]
                self.enemies = {}
                self._persist_enemies()
                for _tid in _legacy:
                    self._set_enemy_shared(_tid, True)
            eids = {int(e["enemy_id"]) for e in _p2.list_enemies(DB_PATH, uid)}
            fids = {int(f["friend_id"]) for f in _p2.list_friends(DB_PATH, uid)}
            etexts = [r["text"] for r in _ma.list_reply_texts(DB_PATH, uid, "enemy")]
            ftexts = [r["text"] for r in _ma.list_reply_texts(DB_PATH, uid, "friend")]
        except Exception:
            eids, fids, etexts, ftexts = set(), set(), [], []
        self._reply_lists_cache = (now, eids, fids, etexts, ftexts)
        return eids, fids, etexts, ftexts

    def _set_enemy_shared(self, target_id, on):
        """دشمن در لیست مشترک (enemies + آینه‌ی p2_enemies مینی‌اپ).

        قبلاً `.دشمن روشن` فقط در bot_states به‌ازای چت می‌نوشت و
        مینی‌اپ/پنل آن را نمی‌دیدند؛ حذف از مینی‌اپ هم پاسخ را قطع
        نمی‌کرد. حالا هر سه جا یک لیست را می‌خوانند/می‌نویسند.
        True یعنی وضعیت عوض شد."""
        uid = self._owner_uid()
        if not uid or not target_id:
            return False
        try:
            from cianet.core import DB_PATH as _db
            from cianet import phase2 as _p2
            from cianet import miniapp_phase2 as _mp2
            if on:
                changed = _p2.add_enemy(_db, uid, int(target_id))
                try:
                    _mp2.enemies_add(_db, uid,
                                     {"target_id": int(target_id)})
                except Exception:
                    pass
            else:
                changed = _p2.remove_enemy(_db, uid, int(target_id))
                try:
                    _mp2._mirror(
                        _db,
                        "DELETE FROM p2_enemies"
                        " WHERE user_id = ? AND target_id = ?",
                        (uid, int(target_id)))
                except Exception:
                    pass
            # نسخه‌ی قدیمی به‌ازای چت هم پاک شود تا دوباره زنده نشود.
            if getattr(self, "enemies", None):
                for _chat in list(self.enemies):
                    if int(target_id) in self.enemies.get(_chat, []):
                        self.enemies[_chat].remove(int(target_id))
                        if not self.enemies[_chat]:
                            self.enemies.pop(_chat, None)
                self._persist_enemies()
            self._reply_lists(force=True)
            return bool(changed)
        except Exception:
            return False

    def _tracker_log(self, kind, chat_id, sender_id, sender_name,
                     old_text="", new_text="", media_type=None,
                     sender_username="", chat_title="",
                     chat_username="", reply_to_me=False):
        """ثبت نسخه‌ی قبلی در لاگ مینی‌اپ — فقط ریپلای به خود کاربر."""
        if not reply_to_me:
            return
        owner = self._owner_uid()
        if not owner:
            return
        try:
            from cianet.core import DB_PATH as _db
            from cianet import miniapp_api as _ma
            _ma.add_tracker_log(
                _db, owner, kind, chat_id=chat_id, sender_id=sender_id,
                sender_name=sender_name, old_text=old_text,
                new_text=new_text, media_type=media_type,
                sender_username=sender_username, chat_title=chat_title,
                chat_username=chat_username, reply_to_me=True)
        except Exception:
            pass

    async def _copy_queue_loop(self):
        """درخواست‌های کپی مینی‌اپ/پنل را از صف DB اجرا می‌کند."""
        while True:
            try:
                await asyncio.sleep(4)
                if not self.client or not self.client.is_connected():
                    continue
                self._sync_tracker_setting()
                from cianet.core import DB_PATH as _db
                from cianet import miniapp_api as _ma
                # شش قابلیت تازه: پیام زمان‌بندی سررسیدشده، صف ذخیره
                # استوری/عکس پروفایل، صف آمار گروه و بکاپ خودکار
                # تنظیمات — همه با اکانت خود کاربر و همان DB مشترک.
                await self._user_features_tick()
                await self._parity2_tick()
                # صف موزیک مینی‌اپ (جستجو/پیشنهاد آهنگ) — همان بک‌اند
                # دستورها، پیشرفت MB در مینی‌اپ، تحویل به پیوی کمکی.
                mreq = await asyncio.to_thread(
                    _ma.claim_next_music_request, _db, self._owner_ids())
                if mreq:
                    await self._run_music_request(mreq)
                    continue
                req = await asyncio.to_thread(
                    _ma.claim_next_copy_request, _db, self._owner_ids())
                if not req:
                    # صف «حذف پیام‌هام» مینی‌اپ/پنل هم همین‌جا اجرا
                    # می‌شود (بخش جدا: آیدی/یوزرنیم چت + تعداد/همه).
                    dreq = await asyncio.to_thread(
                        _ma.claim_next_delete_request, _db,
                        self._owner_ids())
                    if dreq:
                        await self._run_delete_request(dreq)
                        continue
                    # صف «پاکسازی حساب‌های حذف‌شده» مینی‌اپ/پنل:
                    # اسکن با پیش‌نمایش، حذف فقط بعد از تایید.
                    creq = await asyncio.to_thread(
                        _ma.claim_next_cleanup_request, _db,
                        self._owner_ids())
                    if creq:
                        await self._run_cleanup_request(creq)
                        continue
                    # صف «حذف کانال/گروه بی‌فعالیت» مینی‌اپ/پنل:
                    # اسکن با پیش‌نمایش آخرین فعالیت، خروج فقط
                    # بعد از تایید (پیش‌فرض ۲ ماه بی‌فعالیتی).
                    ireq = await asyncio.to_thread(
                        _ma.claim_next_inactive_request, _db,
                        self._owner_ids())
                    if ireq:
                        await self._run_inactive_request(ireq)
                    continue
                ch_ref, msg_id = _ma.parse_tg_link(req["link"])
                if not ch_ref:
                    await asyncio.to_thread(
                        _ma.finish_copy_request, _db, req["id"], False,
                        "لینک نامعتبر است")
                    continue
                await self._do_copy(None, ch_ref, msg_id,
                                    request_id=req["id"])
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] صف کپی: {type(e).__name__}: {e}")
                await asyncio.sleep(10)

    # ─── شش قابلیت تازه (user_features): اجرا با اکانت خود کاربر ───
    def _note_auto_sent(self, chat_id, text):
        """پیام خودکار سلف را ثبت می‌کند تا فعالیت کاربر حساب نشود."""
        try:
            now = time.time()
            self._auto_sent = [
                x for x in getattr(self, "_auto_sent", [])
                if now - x[0] < 120][-50:]
            self._auto_sent.append((now, chat_id, str(text or "").strip()))
        except Exception:
            pass

    def _is_auto_sent(self, chat_id, text):
        now = time.time()
        return any(
            now - ts < 120 and cid == chat_id and txt == text
            for ts, cid, txt in getattr(self, "_auto_sent", []))

    async def _resolve_ref_entity(self, ref):
        """@یوزرنیم یا آیدی عددی → entity تلگرام (با اکانت خود کاربر)."""
        ref = str(ref or "").strip()
        if re.fullmatch(r"-?\d+", ref):
            return await self.client.get_entity(int(ref))
        return await self.client.get_entity(ref)

    async def _user_features_tick(self):
        """یک چرخه‌ی صف‌های شش قابلیت تازه (از حلقه‌ی صف کپی صدا زده
        می‌شود؛ هر بخش best-effort و جدا از بقیه است)."""
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        owner_ids = self._owner_ids()
        if not owner_ids:
            return
        # ۲) پیام‌های زمان‌بندی‌شده‌ی سررسیدشده
        try:
            for _ in range(5):
                item = await asyncio.to_thread(
                    _uf.claim_due_scheduled, _db, owner_ids)
                if not item:
                    break
                await self._run_scheduled(item)
        except Exception as e:
            print(f"⚠️ [{self.tag}] پیام زمان‌بندی: {type(e).__name__}: {e}")
        # ۳) ذخیره استوری/عکس پروفایل
        try:
            req = await asyncio.to_thread(
                _uf.claim_next_story_request, _db, owner_ids)
            if req:
                await self._run_story_request(req)
        except Exception as e:
            print(f"⚠️ [{self.tag}] ذخیره استوری: {type(e).__name__}: {e}")
        # ۴) آمار گروه
        try:
            greq = await asyncio.to_thread(
                _uf.claim_next_gstats_request, _db, owner_ids)
            if greq:
                await self._run_gstats_request(greq)
        except Exception as e:
            print(f"⚠️ [{self.tag}] آمار گروه: {type(e).__name__}: {e}")
        # ۴ب) ادمین‌های گروه (مینی‌اپ/پنل/دستور با لینک)
        try:
            areq = await asyncio.to_thread(
                _uf.claim_next_gadm_request, _db, owner_ids)
            if areq:
                await self._run_gadm_request(areq)
            _cid_req = await asyncio.to_thread(
                _uf.claim_next_chat_id_request, _db, owner_ids)
            if _cid_req:
                await self._run_chat_id_request(_cid_req)
        except Exception as e:
            print(f"⚠️ [{self.tag}] ادمین‌های گروه: {type(e).__name__}: {e}")
        # ۵) بکاپ خودکار تنظیمات (حداکثر هر دقیقه چک می‌شود)
        try:
            if time.time() - getattr(self, "_uf_backup_check_at", 0) >= 60:
                self._uf_backup_check_at = time.time()
                for _uid in ([self.my_id] if self.my_id else owner_ids):
                    await asyncio.to_thread(
                        _uf.maybe_auto_backup, _db, _uid)
        except Exception as e:
            print(f"⚠️ [{self.tag}] بکاپ تنظیمات: {type(e).__name__}: {e}")

    # ─── Parity pass 2: صف ریپورتر + عملیات ادمین روی همین اکانت ───
    async def _parity2_tick(self):
        """Claim reporter/admin-account queue rows without blocking the
        copy loop (a reporter burst can run for minutes)."""
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        tasks = getattr(self, "_parity2_tasks", None)
        if tasks is None:
            tasks = self._parity2_tasks = set()
        # Reporter: only this account's owner requests, one at a time.
        try:
            if not getattr(self, "_reporter_miniapp_busy", False):
                req = await asyncio.to_thread(
                    _ma.claim_next_reporter_request, _db,
                    self._owner_ids())
                if not req:
                    # Bot parity: with multi-account on, the burst
                    # fires from running system accounts even when the
                    # requester's own self is off.
                    try:
                        from cianet.core import reporter_multi_account
                        if reporter_multi_account():
                            req = await asyncio.to_thread(
                                _ma.claim_any_reporter_request, _db)
                    except Exception:
                        pass
                if req:
                    self._reporter_miniapp_busy = True
                    t = asyncio.create_task(self._run_reporter_request(req))
                    tasks.add(t)
                    t.add_done_callback(tasks.discard)
        except Exception as e:
            print(f"⚠️ [{self.tag}] صف ریپورتر: {type(e).__name__}: {e}")
        # Admin per-account actions for THIS tag.
        try:
            for _ in range(3):
                areq = await asyncio.to_thread(
                    _ma.claim_next_admin_account_request, _db, self.tag)
                if not areq:
                    break
                t = asyncio.create_task(
                    self._run_admin_account_request(areq))
                tasks.add(t)
                t.add_done_callback(tasks.discard)
        except Exception as e:
            print(f"⚠️ [{self.tag}] صف ادمین اکانت: {type(e).__name__}: {e}")

    async def _run_reporter_request(self, req):
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        try:
            from cianet.bots.reporter import execute_reporter_burst
            out = await execute_reporter_burst(
                int(req["user_id"]), self.client, self.tag,
                req.get("target_type"), req.get("target"),
                req.get("category"), req.get("scope") or "peer",
                stop_check=lambda: _ma.reporter_stop_requested(
                    _db, req["id"]),
                progress_cb=lambda sent, failed, total:
                    _ma.update_reporter_progress(
                        _db, req["id"], sent, failed, total))
            await asyncio.to_thread(
                _ma.finish_reporter_request, _db, req["id"],
                out.get("status") or "failed", out.get("result") or "",
                out.get("sent") or 0, out.get("failed") or 0,
                out.get("total") or 0)
        except Exception as e:
            try:
                await asyncio.to_thread(
                    _ma.finish_reporter_request, _db, req["id"], "failed",
                    f"خطای داخلی: {type(e).__name__}")
            except Exception:
                pass
        finally:
            self._reporter_miniapp_busy = False

    async def _run_admin_account_request(self, req):
        """Execute one queued admin action on this account. Sessions/2FA
        re-check the central capability gate at execution time; the
        encrypted secret was already wiped from the DB at claim."""
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        action = req.get("action") or ""
        payload = req.get("payload") or {}
        actor = int(req.get("actor_id") or 0)
        ok, result = False, {}
        try:
            if action.startswith(("sessions_", "tfa_")):
                from cianet.core import (
                    authorize_sensitive_account_action,
                    is_dangerous_account, is_owner_bypass, load_config)
                allowed, reason = authorize_sensitive_account_action(
                    actor, self.tag)
                if not allowed:
                    raise PermissionError(
                        "دسترسی امنیت اکانت برای این کاربر مجاز نیست.")
                if action in ("sessions_kill", "sessions_wipe",
                              "tfa_reset") \
                        and not req.get("antiban_confirmed") \
                        and not is_owner_bypass(actor):
                    acc = (load_config() or {}).get(self.tag) or {}
                    acc = dict(acc, tag=self.tag)
                    if is_dangerous_account(acc):
                        raise PermissionError(
                            "این اکانت محافظت Anti-Ban دارد — تأیید "
                            "اضافه لازم است.")
            secret = {}
            if req.get("secret_enc"):
                secret = _ma.decrypt_queue_secret(req["secret_enc"]) or {}
                if not secret:
                    raise ValueError(
                        "اطلاعات رمزنگاری‌شده منقضی یا ناخوانا شد — "
                        "دوباره تلاش کن.")
            if action == "send_message":
                target = str(payload.get("target") or "").strip()
                text = str(payload.get("text") or "")
                if not target or not text.strip():
                    raise ValueError("مقصد یا متن پیام خالی است.")
                dest = "me" if target in ("me", "saved", "ذخیره‌ها") \
                    else (int(target) if re.fullmatch(r"-?\d+", target)
                          else target.lstrip("@"))
                msg = await asyncio.wait_for(
                    self.client.send_message(dest, text), timeout=20)
                ok, result = True, {
                    "message": "پیام ارسال شد.",
                    "message_id": getattr(msg, "id", None)}
            elif action == "sessions_list":
                sessions = await self.list_sessions()
                ok, result = True, {"sessions": [{
                    "hash": str(s["hash"]), "current": s["current"],
                    "device": s["device"], "platform": s["platform"],
                    "app": s["app"], "app_ver": s["app_ver"],
                    "country": s["country"],
                    "last": s["last"].isoformat()
                    if hasattr(s.get("last"), "isoformat") else None,
                } for s in sessions]}
            elif action == "sessions_kill":
                hashes = []
                for h in (payload.get("hashes") or [])[:50]:
                    try:
                        hashes.append(int(h))
                    except (TypeError, ValueError):
                        continue
                if not hashes:
                    raise ValueError("نشستی انتخاب نشده است.")
                current = {s["hash"] for s in await self.list_sessions()
                           if s.get("current")}
                killed, errors = 0, []
                for h in hashes:
                    if h in current:
                        errors.append("نشست فعلی سلف بسته نمی‌شود.")
                        continue
                    try:
                        await self.terminate_session(h)
                        killed += 1
                    except Exception as e:
                        errors.append(type(e).__name__)
                ok = killed > 0
                result = {"message": f"{killed} نشست بسته شد.",
                          "killed": killed, "errors": errors}
            elif action == "sessions_wipe":
                n = await self.terminate_other_sessions()
                ok, result = True, {
                    "message": ("همه نشست‌های دیگر بسته شدند."
                                if n < 0 else
                                f"{n} نشست دیگر بسته شد."),
                    "killed": n}
            elif action == "tfa_status":
                st = await self.get_2fa_status()
                ok = bool(st.get("ok"))
                result = {
                    "ok_read": ok,
                    "has_password": bool(st.get("has_password")),
                    "has_recovery": bool(st.get("has_recovery")),
                    "hint": st.get("hint") or "",
                    "email_pattern": st.get("email_pattern") or "",
                    "login_email_pattern":
                        st.get("login_email_pattern") or "",
                    "pending_reset_at": (
                        st["pending_reset_at"].isoformat()
                        if st.get("pending_reset_at") else None),
                    "pending_reset_date_local":
                        st.get("pending_reset_date_local"),
                    "message": ("" if ok else
                                "خواندن وضعیت رمز دو مرحله‌ای ناموفق "
                                "بود — این به معنی «بدون رمز» نیست."),
                }
            elif action in ("tfa_change", "tfa_remove"):
                out = await self.change_2fa_password(
                    str(secret.get("old_password") or ""),
                    str(secret.get("new_password") or "")
                    if action == "tfa_change" else "",
                    str(secret.get("hint") or ""))
                ok = bool(out.get("ok"))
                result = {"message": (
                    "رمز دو مرحله‌ای عوض شد."
                    if ok and action == "tfa_change" else
                    "رمز دو مرحله‌ای حذف شد." if ok else
                    "رمز فعلی اشتباه است."
                    if out.get("error") == "invalid_password" else
                    "این اکانت رمز دو مرحله‌ای ندارد."
                    if out.get("error") == "no_password" else
                    "عملیات ناموفق بود (%s)." % out.get("error"))}
            elif action == "tfa_email":
                out = await self.change_2fa_email(
                    str(secret.get("old_password") or ""),
                    str(secret.get("email") or ""))
                ok = bool(out.get("ok"))
                result = {"message": (
                    "کد تأیید به ایمیل جدید ارسال شد — تا تأیید کد، "
                    "ایمیل قبلی فعال می‌ماند."
                    if out.get("pending_email_confirm") else
                    "ایمیل بازیابی عوض شد." if ok else
                    "رمز فعلی اشتباه است."
                    if out.get("error") == "invalid_password" else
                    "عملیات ناموفق بود (%s)." % out.get("error")),
                    "pending_email_confirm":
                        bool(out.get("pending_email_confirm"))}
            elif action == "tfa_reset":
                out = await self.request_2fa_reset()
                state = out.get("state")
                at = out.get("at")
                ok = state in ("ok", "wait", "already")
                result = {"state": state,
                          "at": at.isoformat()
                          if hasattr(at, "isoformat") else None,
                          "message": {
                              "ok": "رمز دو مرحله‌ای همین حالا حذف شد.",
                              "wait": "درخواست بازنشانی ثبت شد — بعد از "
                                      "پایان انتظار دوباره همین را بزن.",
                              "already": "بازنشانی از قبل در جریان است.",
                              "toosoon": "هنوز زود است — بعداً دوباره "
                                         "تلاش کن.",
                          }.get(state, "درخواست بازنشانی ناموفق بود.")}
            elif action == "tfa_reset_cancel":
                done = await self.cancel_2fa_reset()
                ok, result = done, {"message": (
                    "درخواست بازنشانی لغو شد." if done else
                    "لغو بازنشانی ناموفق بود یا درخواستی در جریان نیست.")}
            else:
                raise ValueError("عملیات نامعتبر است.")
        except Exception as e:
            ok = False
            result = {"message": str(e)[:300] or type(e).__name__}
        try:
            await asyncio.to_thread(
                _ma.finish_admin_account_request, _db, req["id"], ok,
                result)
        except Exception:
            pass

    async def _run_scheduled(self, item):
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        ref = item["chat_ref"]
        target = int(ref) if re.fullmatch(r"-?\d+", str(ref)) else ref
        try:
            if isinstance(target, str):
                # یوزرنیم اول resolve می‌شود تا آیدی عددی چت برای
                # رجیستری پیام خودکار معلوم باشد و خطای چت نامعتبر
                # واضح ثبت شود.
                target = await asyncio.wait_for(
                    self._resolve_ref_entity(target), timeout=30)
            _note_chat = target if isinstance(target, int) else None
            if _note_chat is None:
                try:
                    from telethon import utils as _tl_utils
                    _note_chat = _tl_utils.get_peer_id(target)
                except Exception:
                    _note_chat = getattr(target, "id", None)
            self._note_auto_sent(_note_chat, item["text"])
            sent = await self.client.send_message(target, item["text"])
            if sent is None:
                # گیت ضدبن ارسال را رد کرد — کمی بعد دوباره تلاش شود
                if int(item.get("attempts") or 0) >= 10:
                    await asyncio.to_thread(
                        _uf.finish_scheduled, _db, item["id"], False,
                        "ارسال به‌خاطر محدودیت ضدبن انجام نشد")
                else:
                    await asyncio.to_thread(
                        _uf.requeue_scheduled, _db, item["id"], 120,
                        "محدودیت موقت ارسال؛ دوباره تلاش می‌شود")
                return
            await asyncio.to_thread(
                _uf.finish_scheduled, _db, item["id"], True,
                "پیام ارسال شد")
        except errors.FloodWaitError as _fwe:
            _wait = (_fwe.seconds or 30) + 2
            self._flood_until = time.time() + _wait
            await asyncio.to_thread(
                _uf.requeue_scheduled, _db, item["id"], _wait,
                "محدودیت موقت تلگرام (FloodWait)؛ دوباره تلاش می‌شود")
        except Exception as e:
            await asyncio.to_thread(
                _uf.finish_scheduled, _db, item["id"], False,
                "ارسال نشد: چت پیدا نشد یا اکانتت به آن دسترسی ندارد "
                f"({type(e).__name__})")

    async def _run_story_request(self, req):
        """ذخیره استوری + عکس‌های پروفایل — فقط محتوایی که اکانت خود
        کاربر می‌بیند؛ فایل به پیوی ربات می‌رود و در مینی‌اپ هم هست."""
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        uid = int(req["user_id"])
        ref = req["target_ref"]
        want = req.get("want") or "both"
        saved = 0
        notes = []
        try:
            entity = await asyncio.wait_for(
                self._resolve_ref_entity(ref), timeout=30)
        except Exception:
            _fail = (f"کاربر «{ref}» پیدا نشد یا اکانتت به او دسترسی "
                     "ندارد. یوزرنیم/آیدی را چک کن؛ فقط استوری‌ای "
                     "کپی می‌شود که اکانت خودت می‌بیند.")
            await asyncio.to_thread(
                _uf.finish_story_request, _db, req["id"], False, _fail)
            try:
                await self._deliver_to_bot_pv(
                    text=f"📸 **کپی استوری/وضعیت**\n❌ {_fail}")
            except Exception:
                pass
            return
        save_dir = os.path.join(DOWNLOADS_DIR, "story_saves", str(uid))
        os.makedirs(save_dir, mode=0o700, exist_ok=True)
        _chmod_private(save_dir, 0o700)

        async def _save_media(media, kind, caption):
            nonlocal saved
            if saved >= 20 or media is None:
                return
            path = os.path.join(
                save_dir,
                f"{kind}_{req['id']}_{saved + 1}_{secrets.token_hex(4)}")
            try:
                dl = await asyncio.wait_for(
                    self.client.download_media(media, file=path),
                    timeout=120)
            except Exception:
                dl = None
            if not dl or not os.path.exists(str(dl)):
                return
            path = str(dl)
            if os.path.getsize(path) > 50 * 1024 * 1024:
                try:
                    os.remove(path)
                except OSError:
                    pass
                notes.append("یک فایل بزرگ‌تر از ۵۰ مگابایت رد شد")
                return
            _chmod_private(path, 0o600)
            ext = os.path.splitext(path)[1].lower()
            media_type = ("video" if ext in (".mp4", ".mov", ".webm")
                          else "photo")
            await asyncio.to_thread(
                _uf.story_add_item, _db, uid, req["id"], ref, kind,
                path, caption, media_type)
            saved += 1
            try:
                await self._deliver_to_bot_pv(file=path, caption=caption)
            except Exception:
                pass

        if want in ("both", "story"):
            try:
                from telethon.tl.functions.stories import (
                    GetPeerStoriesRequest)
                result = await asyncio.wait_for(
                    self.client(GetPeerStoriesRequest(peer=entity)),
                    timeout=30)
                stories = []
                container = getattr(result, "stories", None)
                if container is not None:
                    stories = list(getattr(container, "stories", []) or [])
                for story in stories:
                    _cap = str(getattr(story, "caption", "") or "").strip()
                    await _save_media(
                        getattr(story, "media", None), "story",
                        f"📸 استوری/وضعیت {ref}"
                        + (f"\n{_cap[:800]}" if _cap else ""))
                if not stories:
                    notes.append(
                        "استوری فعالی که اکانتت ببیند برای این کاربر نیست")
            except Exception as e:
                notes.append(
                    "استوری‌ها خوانده نشدند (دسترسی نیست یا استوری "
                    f"ندارد): {type(e).__name__}")
        if want in ("both", "profile"):
            try:
                photos = await asyncio.wait_for(
                    self.client.get_profile_photos(entity, limit=10),
                    timeout=30)
                count_before = saved
                for photo in list(photos or []):
                    await _save_media(
                        photo, "profile", f"🖼 عکس پروفایل {ref}")
                if saved == count_before:
                    notes.append("عکس پروفایل قابل‌دسترسی نیست")
            except Exception as e:
                notes.append(
                    f"عکس‌های پروفایل خوانده نشدند: {type(e).__name__}")
        result_text = (
            f"{saved} فایل ذخیره شد و به پیوی ربات آمد؛ در مینی‌اپ هم "
            "قابل دیدن است." if saved else
            "چیزی ذخیره نشد. " + "؛ ".join(notes))
        if saved and notes:
            result_text += " (" + "؛ ".join(notes) + ")"
        await asyncio.to_thread(
            _uf.finish_story_request, _db, req["id"], saved > 0,
            result_text)
        try:
            await self._deliver_to_bot_pv(
                text=("📸 **کپی استوری/وضعیت**\n" if want == "story"
                      else "📸 **ذخیره استوری و عکس پروفایل**\n")
                + f"کاربر: {ref}\n{result_text}")
        except Exception:
            pass

    @staticmethod
    def _gstats_error_fa(e):
        """خطای تلگرام ← پیام فارسی واضح (نه اسم خام خطا به‌تنهایی)."""
        name = type(e).__name__
        if name in ("UsernameNotOccupiedError", "UsernameInvalidError",
                    "PeerIdInvalidError", "ValueError"):
            return ("❌ آمار گرفته نشد: این گروه پیدا نشد. لینک، "
                    "@یوزرنیم یا آیدی عددی گروه را دوباره چک کن.")
        if name in ("ChannelPrivateError", "ChatAdminRequiredError",
                    "UserNotParticipantError", "ChatForbiddenError",
                    "InviteHashExpiredError", "InviteHashInvalidError"):
            return ("❌ آمار گرفته نشد: اکانتت عضو این گروه نیست یا "
                    "گروه خصوصی است و به آن دسترسی نداری. اول با همان "
                    "اکانت عضو گروه شو، بعد دوباره آمار بگیر.")
        if name == "FloodWaitError":
            return ("❌ آمار گرفته نشد: تلگرام موقتاً محدودیت گذاشته؛ "
                    "چند دقیقه بعد دوباره تلاش کن.")
        return ("❌ آمار گرفته نشد: گروه پیدا نشد یا اکانتت عضو آن "
                f"نیست/به آن دسترسی ندارد ({name}).")

    async def _compute_gstats(self, chat_ref, days):
        """آمار گروه با اکانت خود کاربر: حداکثر ۳۰۰۰ پیام اخیرِ بازه."""
        from cianet import user_features as _uf
        entity = await asyncio.wait_for(
            self._resolve_ref_entity(chat_ref), timeout=30)
        if getattr(entity, "broadcast", False) and not getattr(
                entity, "megagroup", False):
            raise ValueError(
                "این یک کانال است، نه گروه؛ آمار اعضای فعال برای گروه است")
        if not (getattr(entity, "megagroup", False)
                or getattr(entity, "title", None)):
            raise ValueError(
                "این گروه نیست؛ لینک، @یوزرنیم یا آیدی عددی یک گروه "
                "را بده")
        title = (getattr(entity, "title", None)
                 or getattr(entity, "first_name", None) or str(chat_ref))
        since = time.time() - int(days) * 86400
        messages = []
        async for msg in self.client.iter_messages(entity, limit=3000):
            ts = msg.date.timestamp() if getattr(msg, "date", None) else None
            if ts is None:
                continue
            if ts < since:
                break
            sender = getattr(msg, "sender", None)
            name = ""
            if sender is not None:
                name = " ".join(
                    x for x in (getattr(sender, "first_name", None),
                                getattr(sender, "last_name", None)) if x)
                if not name and getattr(sender, "username", None):
                    name = "@" + sender.username
            messages.append({"sender_id": msg.sender_id,
                             "sender_name": name, "ts": ts})
        stats = _uf.compute_group_stats(messages, days=days)
        # اسم فعال‌ترین‌ها اگر از پیام نیامده، جدا resolve می‌شود
        for row in stats["ranking"]:
            if not row.get("name"):
                try:
                    ent = await asyncio.wait_for(
                        self.client.get_entity(row["sender_id"]),
                        timeout=10)
                    row["name"] = (
                        getattr(ent, "first_name", None)
                        or (("@" + ent.username)
                            if getattr(ent, "username", None) else ""))
                except Exception:
                    pass
        stats["chat_ref"] = str(chat_ref)
        stats["chat_title"] = title
        stats["chat_username"] = getattr(entity, "username", None) or ""
        stats["scanned"] = len(messages)
        # تعداد اعضا: از خود entity، وگرنه شمارش شرکت‌کننده‌ها
        members = getattr(entity, "participants_count", None)
        if members is None:
            try:
                total = await asyncio.wait_for(
                    self.client.get_participants(entity, limit=0),
                    timeout=20)
                members = getattr(total, "total", None)
            except Exception:
                members = None
        stats["members_count"] = (int(members)
                                  if members is not None else None)
        # ادمین‌ها اگر قابل‌دسترسی باشند (شکستش آمار را خراب نمی‌کند)
        try:
            stats["admins"] = await asyncio.wait_for(
                self._compute_group_admins(chat_ref), timeout=45)
        except Exception:
            stats["admins"] = None
        return stats

    async def _run_gstats_request(self, req):
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        try:
            stats = await asyncio.wait_for(
                self._compute_gstats(req["chat_ref"], req["days"]),
                timeout=120)
            await asyncio.to_thread(
                _uf.finish_gstats_request, _db, req["id"], True, stats,
                _uf.format_group_stats_fa(stats, stats.get("chat_title", "")))
        except ValueError as ve:
            await asyncio.to_thread(
                _uf.finish_gstats_request, _db, req["id"], False, None,
                str(ve))
        except Exception as e:
            await asyncio.to_thread(
                _uf.finish_gstats_request, _db, req["id"], False, None,
                self._gstats_error_fa(e))

    async def _compute_group_admins(self, chat_ref):
        """مالک + ادمین‌های گروه با اکانت خود کاربر.

        فقط گروهی که اکانت خودش می‌بیند/عضو آن است؛ کانال و پیوی
        صادقانه رد می‌شوند. مالک اول، بعد ادمین‌ها به ترتیب نام."""
        entity = await asyncio.wait_for(
            self._resolve_ref_entity(chat_ref), timeout=30)
        if getattr(entity, "broadcast", False) and not getattr(
                entity, "megagroup", False):
            raise ValueError(
                "این یک کانال است، نه گروه؛ ادمین‌های گروه فقط برای "
                "گروه است")
        if not (getattr(entity, "megagroup", False)
                or getattr(entity, "title", None)):
            raise ValueError(
                "این گروه نیست؛ لینک/@یوزرنیم یک گروه را بده")
        title = (getattr(entity, "title", None)
                 or getattr(entity, "first_name", None) or str(chat_ref))
        owner, admins, truncated = None, [], False
        # سوپرگروه: فیلتر ادمین‌ها؛ گروه معمولی: همه اعضا و چک نقش
        _filter = None
        if getattr(entity, "megagroup", False):
            try:
                from telethon.tl.types import ChannelParticipantsAdmins
                _filter = ChannelParticipantsAdmins()
            except Exception:
                _filter = None
        async for user in self.client.iter_participants(
                entity, filter=_filter, limit=1000):
            part = getattr(user, "participant", None)
            ptype = type(part).__name__ if part is not None else ""
            is_owner = "Creator" in ptype or bool(
                getattr(part, "creator", False))
            is_admin = is_owner or "Admin" in ptype or bool(
                getattr(part, "admin_rights", None))
            if not is_admin:
                continue
            name = " ".join(
                x for x in (getattr(user, "first_name", None),
                            getattr(user, "last_name", None)) if x)
            row = {"id": int(user.id), "name": name,
                   "username": getattr(user, "username", None) or ""}
            if is_owner and owner is None:
                owner = row
            elif not (owner and row["id"] == owner["id"]):
                if len(admins) >= 200:
                    truncated = True
                    break
                admins.append(row)
        admins.sort(key=lambda a: (a["name"] or a["username"]
                                   or str(a["id"])).lower())
        return {"chat_ref": str(chat_ref), "chat_title": title,
                "chat_username": getattr(entity, "username", None) or "",
                "owner": owner, "admins": admins,
                "truncated": truncated}

    async def _compute_chat_identity(self, chat_ref=None, entity=None):
        """آیدی عددی گروه/کانال + مالک اگر تلگرام نشان بدهد.

        marked_id همان آیدی کامل Bot API است (-100… برای
        سوپرگروه/کانال، -id برای گروه معمولی) و raw_id آیدی خام
        entity. مالک فقط از نقش Creator در فهرست ادمین‌ها یا
        entity.creator؛ اگر تلگرام نشان ندهد owner=None می‌ماند.
        """
        if entity is None:
            entity = await asyncio.wait_for(
                self._resolve_ref_entity(chat_ref), timeout=30)
        raw_id = int(getattr(entity, "id"))
        etype = type(entity).__name__
        is_channel = etype == "Channel" or bool(
            getattr(entity, "broadcast", False)
            or getattr(entity, "megagroup", False))
        is_user = etype == "User"
        if is_user:
            kind, kind_fa, marked = "user", "کاربر", raw_id
            title = " ".join(
                x for x in (getattr(entity, "first_name", None),
                            getattr(entity, "last_name", None)) if x)
        elif is_channel:
            if getattr(entity, "broadcast", False) and not getattr(
                    entity, "megagroup", False):
                kind, kind_fa = "channel", "کانال"
            else:
                kind, kind_fa = "supergroup", "سوپرگروه"
            marked = int(f"-100{raw_id}")
            title = getattr(entity, "title", None) or ""
        else:
            kind, kind_fa, marked = "group", "گروه", -raw_id
            title = getattr(entity, "title", None) or ""
        members = getattr(entity, "participants_count", None)
        if members is None and not is_user:
            try:
                total = await asyncio.wait_for(
                    self.client.get_participants(entity, limit=0),
                    timeout=15)
                members = getattr(total, "total", None)
            except Exception:
                members = None
        owner = None
        if not is_user:
            if getattr(entity, "creator", False):
                try:
                    me = await self.client.get_me()
                    owner = {
                        "id": int(me.id),
                        "name": " ".join(
                            x for x in (
                                getattr(me, "first_name", None),
                                getattr(me, "last_name", None)) if x),
                        "username": getattr(me, "username", None) or ""}
                except Exception:
                    owner = None
            if owner is None:
                _filter = None
                if is_channel:
                    try:
                        from telethon.tl.types import (
                            ChannelParticipantsAdmins)
                        _filter = ChannelParticipantsAdmins()
                    except Exception:
                        _filter = None
                try:
                    async for user in self.client.iter_participants(
                            entity, filter=_filter, limit=1000):
                        part = getattr(user, "participant", None)
                        ptype = (type(part).__name__
                                 if part is not None else "")
                        if ("Creator" in ptype or bool(
                                getattr(part, "creator", False))):
                            owner = {
                                "id": int(user.id),
                                "name": " ".join(
                                    x for x in (
                                        getattr(user, "first_name",
                                                None),
                                        getattr(user, "last_name",
                                                None)) if x),
                                "username": (
                                    getattr(user, "username", None)
                                    or "")}
                            break
                except Exception:
                    owner = None
        username = getattr(entity, "username", None) or ""
        return {"chat_ref": str(chat_ref or ""),
                "kind": kind, "kind_fa": kind_fa, "title": title,
                "username": username, "marked_id": marked,
                "raw_id": raw_id,
                "members_count": (int(members)
                                  if members is not None else None),
                "owner": owner,
                "link": (f"https://t.me/{username}" if username
                         else "")}

    async def _run_chat_id_request(self, req):
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        _owner = req.get("user_id") or self._owner_uid()
        _pmsg, _pedit = await self._helper_progress(
            _owner, "🪪 در حال گرفتن آیدی عددی گروه/کانال…")
        _prog = (AnimatedProgress(
            _pedit, "🪪 در حال گرفتن آیدی عددی گروه/کانال…",
            cap=90, interval=0.9, tau=2.5).start()
            if _pedit else None)
        _ok = False
        try:
            data = await asyncio.wait_for(
                self._compute_chat_identity(req["chat_ref"]),
                timeout=90)
            text = _uf.format_chat_identity_fa(data)
            _ok = True
            await asyncio.to_thread(
                _uf.finish_chat_id_request, _db, req["id"], True,
                data, text)
        except ValueError as ve:
            text = f"🪪 **آیدی عددی**\n❌ {ve}"
            await asyncio.to_thread(
                _uf.finish_chat_id_request, _db, req["id"], False,
                None, text)
        except Exception as e:
            text = ("🪪 **آیدی عددی**\n❌ گرفته نشد: گروه/کانال "
                    "پیدا نشد یا اکانتت به آن دسترسی ندارد "
                    f"({type(e).__name__}). لینک عمومی، @یوزرنیم "
                    "یا آیدی عددی را بده؛ لینک دعوت خصوصی بدون "
                    "عضویت باز نمی‌شود.")
            await asyncio.to_thread(
                _uf.finish_chat_id_request, _db, req["id"], False,
                None, text)
        try:
            if _prog is not None:
                await _prog.stop()
            _done = False
            if _pmsg is not None:
                from cianet.bots.helper import HelperBot as _HB
                _head = progress_text(
                    "✅ آیدی عددی گرفته شد" if _ok
                    else "❌ آیدی عددی گرفته نشد", 100)
                _done = await _HB.edit_via_helper(
                    _pmsg, _head + "\n\n" + text)
            if not _done:
                await self._deliver_to_bot_pv(
                    text=text, via_helper=True, owner_id=_owner)
        except Exception:
            pass

    async def _handle_chat_id_cmd(self, event, text):
        """`.آیدی عددی گروه` در همان گروه؛ با لینک/@یوزرنیم در هرجا.
        `.آیدی عددی کانال <لینک>` هم همین است. نتیجه کارت پرمیوم
        با آیدی کامل و خام و مالک (اگر تلگرام نشان بدهد)."""
        from cianet import user_features as _uf
        parts = text.lstrip(".").split()
        ref = ""
        # متن بدون نقطه می‌آید: آیدی عددی [گروه/کانال] [لینک]
        rest = parts[2:] if len(parts) > 1 and parts[1] == "عددی" else parts[1:]
        if rest and rest[0] in ("گروه", "کانال", "سوپرگروه"):
            rest = rest[1:]
        if rest:
            ref = rest[0].strip()
        _prog = self._wait_progress(
            event, "🪪 در حال گرفتن آیدی عددی گروه/کانال…")
        try:
            if ref:
                data = await asyncio.wait_for(
                    self._compute_chat_identity(ref), timeout=90)
            else:
                chat = await event.get_chat()
                if chat is None or type(chat).__name__ == "User":
                    await _prog.stop()
                    await event.edit(
                        "🪪 **آیدی عددی گروه/کانال**\n\n"
                        "داخل همان گروه/کانال بنویس:\n"
                        "`.آیدی عددی گروه`\n"
                        "یا با لینک در هرجا:\n"
                        "`.آیدی عددی گروه https://t.me/group`\n"
                        "`.آیدی عددی کانال https://t.me/channel`")
                    return
                data = await asyncio.wait_for(
                    self._compute_chat_identity(entity=chat),
                    timeout=90)
            out = _uf.format_chat_identity_fa(data)
        except ValueError as ve:
            out = f"🪪 **آیدی عددی**\n❌ {ve}"
        except Exception as e:
            out = ("🪪 **آیدی عددی**\n❌ گرفته نشد: گروه/کانال "
                   "پیدا نشد یا اکانتت به آن دسترسی ندارد "
                   f"({type(e).__name__}). لینک عمومی، @یوزرنیم "
                   "یا آیدی عددی را بده؛ لینک دعوت خصوصی بدون "
                   "عضویت باز نمی‌شود.")
        finally:
            try:
                await _prog.stop()
            except Exception:
                pass
        try:
            await event.edit(
                progress_text("✅ آیدی عددی گرفته شد", 100)
                + "\n\n" + out)
        except Exception:
            try:
                await event.reply(out)
            except Exception:
                pass

    async def _run_gadm_request(self, req):
        """درخواست مینی‌اپ/پنل/دستور با لینک: نوار پیشرفت پرمیوم
        0 تا 100 و نتیجه، هر دو داخل پیوی ربات کمکی (همان ربات
        پنل، نه ربات اصلی) — 2026-12-17."""
        from cianet.core import DB_PATH as _db
        from cianet import user_features as _uf
        _owner = req.get("user_id") or self._owner_uid()
        _prog_msg = None
        _prog = None
        try:
            from cianet.bots.helper import HelperBot as _HB
            from cianet.progress_bar import progress_text as _ptext
            _prog_msg = await _HB.send_via_helper(
                _owner, _ptext("👑 در حال گرفتن ادمین‌های گروه…", 0))

            async def _prog_edit(_t, _m=_prog_msg):
                await _HB.edit_via_helper(_m, _t)

            if _prog_msg is not None:
                _prog = AnimatedProgress(
                    _prog_edit, "👑 در حال گرفتن ادمین‌های گروه…",
                    cap=90, interval=0.9, tau=2.5).start()
        except Exception:
            _prog_msg = _prog = None
        _ok = False
        try:
            data = await asyncio.wait_for(
                self._compute_group_admins(req["chat_ref"]), timeout=90)
            text = _uf.format_group_admins_fa(data)
            _ok = True
            await asyncio.to_thread(
                _uf.finish_gadm_request, _db, req["id"], True, data, text)
        except ValueError as ve:
            text = f"👑 **ادمین‌های گروه**\n❌ {ve}"
            await asyncio.to_thread(
                _uf.finish_gadm_request, _db, req["id"], False, None, text)
        except Exception as e:
            text = ("👑 **ادمین‌های گروه**\n❌ گرفته نشد: گروه پیدا "
                    "نشد یا اکانتت به آن دسترسی ندارد/عضو آن نیست "
                    f"({type(e).__name__}). فقط گروهی که اکانت خودت "
                    "می‌بیند قابل بررسی است.")
            await asyncio.to_thread(
                _uf.finish_gadm_request, _db, req["id"], False, None, text)
        # نتیجه روی همان پیام پیشرفت در ربات کمکی: نوار 100٪ + لیست.
        # اگر ویرایش نشد (لیست خیلی بلند) یا ربات کمکی نبود، تحویل
        # via_helper (و در نبودش Saved Messages) — هرگز ربات اصلی.
        try:
            if _prog is not None:
                await _prog.stop()
            _done = False
            if _prog_msg is not None:
                from cianet.bots.helper import HelperBot as _HB2
                from cianet.progress_bar import progress_text as _pt2
                _head = _pt2(
                    "✅ ادمین‌های گروه گرفته شد" if _ok
                    else "❌ ادمین‌های گروه گرفته نشد", 100)
                _done = await _HB2.edit_via_helper(
                    _prog_msg, _head + "\n\n" + text)
                if not _done:
                    # لیست بلند جا نشد: نوار کامل بماند، لیست جدا
                    # در همان ربات کمکی بیاید.
                    await _HB2.edit_via_helper(_prog_msg, _head)
            if not _done:
                await self._deliver_to_bot_pv(
                    text=text, via_helper=True, owner_id=_owner)
        except Exception:
            pass

    @staticmethod
    def _wait_progress(event, title):
        """نوار پیشرفت 0 تا 100 برای انتظارهای شبکه‌ای (قیمت و…):
        کم‌کم تا 90 پر می‌شود، با رسیدن نتیجه 100 و با خطا ❌."""
        async def _edit(text):
            await asyncio.wait_for(event.edit(text), timeout=10)
        return AnimatedProgress(
            _edit, title, cap=90, interval=0.9, tau=2.5).start()

    @staticmethod
    def _scan_progress_pct(scanned):
        """درصد اسکن با کل نامعلوم: تا 90 بالا می‌رود، 100 فقط پایان."""
        import math as _math
        return round(90 * (1 - _math.exp(-max(0, int(scanned)) / 150.0)))

    async def _helper_progress(self, owner_id, title):
        """پیام پیشرفت در پیوی ربات کمکی؛ (msg, edit) یا (None, None)."""
        try:
            from cianet.bots.helper import HelperBot as _HB
            msg = await asyncio.wait_for(
                _HB.send_via_helper(owner_id, progress_text(title, 0)),
                timeout=15)
            if msg is None:
                return None, None
            async def _edit(text, _m=msg):
                await asyncio.wait_for(
                    _HB.edit_via_helper(_m, text), timeout=10)
            return msg, _edit
        except Exception:
            return None, None

    @staticmethod
    def _media_progress_callback(edit, title):
        """Telethon progress_callback(current, total) -> نوار ▰▱ زنده.

        ``edit`` یک callable ناهمگامِ (text) است (پیام وضعیت). ادیت‌ها
        throttle می‌شوند (~1.8 ثانیه یا هر ~5٪)؛ کلِ نامعلوم = نوار
        چرخان + مگابایت دانلودشده، بدون درصد ساختگی.
        """
        throttle = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
        tick = [0]

        def _callback(current, total):
            pct = percent_of(current, total)
            if not throttle.should_emit(pct):
                return
            tick[0] += 1
            if pct is None:
                text = progress_text(
                    title, None, tick=tick[0],
                    detail=format_bytes_mb(current))
            else:
                text = progress_text(
                    title, pct,
                    detail=(f"{format_bytes_mb(current)} / "
                            f"{format_bytes_mb(total)}"))
            try:
                asyncio.get_running_loop().create_task(edit(text))
            except RuntimeError:
                pass

        return _callback

    async def _handle_reply_copy(self, event) -> None:
        """`.کپی` با ریپلای روی هر پیام، هرجا (گروه/پیوی/کانال):
        همان پیام کپی و در پیوی ربات ارسال می‌شود. رسانه دانلود و
        دوباره آپلود می‌شود تا برچسب فوروارد نداشته باشد و رسانه‌ی
        تایم‌دار هم به‌صورت فایل بماند؛ متن/کپشن هم می‌آید. پیام
        دستور پاک می‌شود و خطا واضح در پیوی ربات گفته می‌شود."""
        async def _fail(msg):
            try:
                await self._deliver_to_bot_pv(
                    text="📥 کپی انجام نشد:\n" + msg)
            except Exception:
                pass

        async def _edit_status(text):
            # پیام دستور، پیام پیشرفت است و در پایان (finally) پاک
            # می‌شود؛ اگر ادیت ممکن نبود، کپی بدون نوار ادامه می‌دهد.
            try:
                await event.edit(text)
            except Exception:
                pass

        path = None
        try:
            try:
                msg = await event.get_reply_message()
            except Exception:
                msg = None
            if msg is None:
                await _fail("روی پیامی که می‌خواهی کپی شود ریپلای بزن "
                            "و بنویس: `.کپی`")
                return
            caption = (getattr(msg, "text", None) or "").strip()
            media = getattr(msg, "media", None)
            ttl = getattr(media, "ttl_seconds", None) if media else None
            if ttl:
                caption = (f"⏳ رسانه تایم‌دار ({ttl} ثانیه) — کپی شد"
                           + ("\n\n" + caption if caption else ""))
            if not media:
                if caption:
                    dest = await self._deliver_to_bot_pv(text=caption)
                    if not dest:
                        await _fail("محدودیت ارسال فعال است؛ کمی بعد "
                                    "دوباره بزن.")
                else:
                    await _fail("این پیام محتوایی برای کپی ندارد "
                                "(گیفت/پیام خدمتی قابل کپی نیست).")
                return
            size = getattr(getattr(msg, "file", None), "size", None)
            if size and size > self.COPY_MAX_BYTES:
                await _fail(f"حجم فایل ({size // (1024 * 1024)}MB) "
                            "بیش از حد مجاز است.")
                return
            base = os.path.join(
                DOWNLOADS_DIR,
                f"replycopy_{random.randint(100000, 9999999)}")
            path = base
            await _edit_status(progress_text(
                "📥 در حال دانلود…", 0 if size else None,
                detail=format_bytes_mb(0)))
            try:
                dl = await asyncio.wait_for(
                    msg.download_media(
                        file=base,
                        progress_callback=self._media_progress_callback(
                            _edit_status, "📥 در حال دانلود…")),
                    timeout=self.COPY_TIMEOUT)
                path = dl if isinstance(dl, str) else base
            except asyncio.TimeoutError:
                await _fail("دانلود بیش از حد طول کشید و لغو شد.")
                return
            except errors.FloodWaitError as fw:
                await _fail(f"محدودیت تلگرام؛ {fw.seconds} ثانیه صبر "
                            "کن و دوباره بزن.")
                return
            except Exception as e:
                low = str(e).lower()
                if "protected" in low or "noforwards" in low:
                    await _fail("این چت محتوای محافظت‌شده دارد و "
                                "تلگرام اجازه ذخیره نمی‌دهد.")
                else:
                    await _fail("این پیام قابل کپی نیست "
                                f"({type(e).__name__}).")
                return
            if dl:
                await _edit_status(progress_text(
                    "📤 در حال ارسال…", 0,
                    detail=format_bytes_mb(0)))
                dest = await self._deliver_to_bot_pv(
                    file=dl, caption=caption or None,
                    voice_note=bool(getattr(msg, "voice", None)),
                    progress_callback=self._media_progress_callback(
                        _edit_status, "📤 در حال ارسال…"))
                if not dest:
                    await _fail("محدودیت ارسال فعال است؛ کمی بعد "
                                "دوباره بزن.")
            elif caption:
                await self._deliver_to_bot_pv(text=caption)
            else:
                await _fail("این پیام قابل کپی نیست (گیفت/پیام "
                            "خدمتی را تلگرام به‌صورت فایل نمی‌دهد).")
        finally:
            try:
                await event.delete()
            except Exception:
                pass
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    async def _do_copy(self, event, ch_ref, msg_id, request_id=None) -> None:
        """
        دریافتِ یک پیام از روی لینک و کپیِ آن به پیوی ربات کاربر — با
        تایم‌اوت روی هر مرحله و پیامِ وضعیت که در هر نتیجه‌ای به‌روز می‌شود
        (موفقیت یا خطای واضح)، تا هرگز روی «در حال دریافت» گیر نکند.

        فقط محتوایی کپی می‌شود که اکانت خود کاربر به آن دسترسی دارد
        (عضو کانال خصوصی باشد و پیام را ببیند)؛ عکس/فیلم/ویس تایم‌دار
        هم مثل بقیه دانلود و به‌صورت کپی عادی فرستاده می‌شود. اگر
        تلگرام صریحاً رد کرد (محتوای محافظت‌شده)، پیام روشن داده
        می‌شود نه گیرِ بی‌پایان. event=None یعنی درخواست از صف
        مینی‌اپ/پنل آمده و نتیجه در DB ثبت می‌شود.
        """
        _final = {"ok": False, "msg": ""}

        async def _edit(txt):
            _final["msg"] = txt
            if txt.startswith("✅"):
                _final["ok"] = True
            if event is not None:
                try:
                    await event.edit(txt)
                except Exception:
                    pass

        async def _edit_progress(txt):
            # فقط نمایش زنده؛ نتیجه‌ی نهایی (_final) را دست نمی‌زند تا
            # ادیت دیررسِ پیشرفت، پیام موفقیت/خطا را خراب نکند.
            if event is not None:
                try:
                    await event.edit(txt)
                except Exception:
                    pass

        path = None
        try:
            # ۱) resolve کانال
            try:
                target = int(f"-100{ch_ref}") if ch_ref.isdigit() else ch_ref
                entity = await asyncio.wait_for(self.client.get_entity(target), timeout=20)
            except asyncio.TimeoutError:
                await _edit("❌ گرفتنِ کانال طول کشید — لینک یا اتصال را بررسی کن.")
                return
            except (ValueError, TypeError):
                await _edit(
                    "❌ این کانال شناخته نشد.\n"
                    "برای کانال‌های خصوصی (لینکِ `t.me/c/...`) باید اول خودت "
                    "عضوِ کانال باشی."
                )
                return
            except errors.FloodWaitError as fw:
                await _edit(f"⏳ تلگرام محدودیت گذاشته؛ {fw.seconds} ثانیه بعد دوباره امتحان کن.")
                return
            except Exception as e:
                await _edit(f"❌ کانال باز نشد: {type(e).__name__}")
                return

            # ۲) گرفتنِ پیام
            try:
                msg = await asyncio.wait_for(
                    self.client.get_messages(entity, ids=msg_id), timeout=25
                )
            except asyncio.TimeoutError:
                await _edit("❌ گرفتنِ پیام طول کشید.")
                return
            except errors.FloodWaitError as fw:
                await _edit(f"⏳ محدودیت تلگرام؛ {fw.seconds} ثانیه صبر کن.")
                return
            except Exception as e:
                await _edit(f"❌ پیام باز نشد: {type(e).__name__}")
                return
            if not msg:
                await _edit("❌ پیام پیدا نشد (شاید حذف شده یا عضوِ کانال نیستی).")
                return

            caption = msg.text or ""
            # رسانه‌ی تایم‌دار (عکس/فیلم/ویس با ttl) هم کپی می‌شود و
            # برچسبش روی کپی می‌آید تا معلوم باشد تایم‌دار بوده است.
            _ttl = getattr(msg.media, "ttl_seconds", None) if msg.media else None
            if _ttl:
                _kind = ("عکس" if getattr(msg, "photo", None) else
                         "ویس" if getattr(msg, "voice", None) else
                         "فیلم" if getattr(msg, "video", None) else "رسانه")
                _label = f"⏳ {_kind} تایم‌دار ({_ttl} ثانیه) — کپی شد"
                caption = (_label + ("\n\n" + caption if caption else ""))

            # ۳) پیامِ فقط‌متنی
            if not msg.media:
                if caption:
                    _dest = await self._deliver_to_bot_pv(text=caption)
                    if _dest:
                        await _edit(f"✅ متن کپی شد ← {_dest}")
                    else:
                        await _edit("🛡️ محدودیتِ ارسالِ ضدبن فعال است — کمی بعد دوباره بزن.")
                else:
                    await _edit("❌ این پیام محتوایی برای کپی ندارد.")
                return

            # ۴) سقفِ حجم
            size = getattr(getattr(msg, "file", None), "size", None)
            if size and size > self.COPY_MAX_BYTES:
                await _edit(f"❌ حجمِ فایل ({size // (1024 * 1024)}MB) بیش از حدِ مجاز است.")
                return
            await _edit_progress(progress_text(
                "📥 در حال دانلود…", 0 if size else None,
                detail=(f"0.0 MB / {format_bytes_mb(size)}" if size
                        else format_bytes_mb(0))))

            # ۵) دانلود با تایم‌اوتِ سخت
            base = os.path.join(DOWNLOADS_DIR, f"copy_{random.randint(100000, 9999999)}")
            # v2.23.9 (AUDIT-47 51-e#4): path از قبلِ دانلود روی base ست می‌شود —
            # رویِ تایم‌اوت/خطا، فایلِ نیمه‌دانلود (base یا base+پسوندِ telethon)
            # قبلاً در DOWNLOADS_DIR می‌ماند؛ finally حالا هر حالتی را پاک می‌کند.
            path = base
            try:
                dl = await asyncio.wait_for(
                    msg.download_media(
                        file=base,
                        progress_callback=self._media_progress_callback(
                            _edit_progress, "📥 در حال دانلود…")),
                    timeout=self.COPY_TIMEOUT
                )
                # مسیرِ واقعی (با پسوندی که telethon می‌افزاید) برای پاک‌سازی
                path = dl if isinstance(dl, str) else base
            except asyncio.TimeoutError:
                await _edit("❌ دانلود بیش از حد طول کشید و لغو شد.\n"
                            "(فایل خیلی بزرگ است یا اتصال کند)")
                return
            except errors.FloodWaitError as fw:
                await _edit(f"⏳ محدودیت تلگرام؛ {fw.seconds} ثانیه صبر کن و دوباره بزن.")
                return
            except Exception as e:
                low = str(e).lower()
                if "protected" in low or "noforwards" in low or "TAKEOUT" in str(e):
                    await _edit("❌ این کانال «محتوای محافظت‌شده» دارد و تلگرام "
                                "اجازه‌ی ذخیره‌ی این محتوا را نمی‌دهد.")
                else:
                    await _edit(f"❌ دانلود ناموفق: {type(e).__name__}")
                return

            # ۶) ارسال کپی به پیوی ربات (جایگزین: Saved Messages)
            if dl:
                await _edit_progress(progress_text(
                    "📤 در حال ارسال…", 0, detail=format_bytes_mb(0)))
                _dest = await self._deliver_to_bot_pv(
                    file=dl, caption=caption or None,
                    voice_note=bool(getattr(msg, "voice", None)),
                    progress_callback=self._media_progress_callback(
                        _edit_progress, "📤 در حال ارسال…"))
                if _dest is None:
                    # گیتِ ضدبن رد کرد — پیامِ موفقیتِ دروغ نده.
                    await _edit("🛡️ محدودیتِ ارسالِ ضدبن فعال است — کپی الان انجام نشد؛ کمی بعد دوباره بزن.")
                else:
                    await _edit(f"✅ کپی شد ← {_dest}")
            elif caption:
                _dest = await self._deliver_to_bot_pv(text=caption)
                if _dest is None:
                    await _edit("🛡️ محدودیتِ ارسالِ ضدبن فعال است — کمی بعد دوباره بزن.")
                else:
                    await _edit(f"✅ متن کپی شد ← {_dest}")
            else:
                await _edit("❌ چیزی برای کپی پیدا نشد.")

        except asyncio.CancelledError:
            await _edit("❌ کپی لغو شد.")
            raise
        except Exception as e:
            await _edit(f"❌ خطای غیرمنتظره: {type(e).__name__}")
        finally:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            if request_id is not None:
                try:
                    from cianet.core import DB_PATH as _db
                    from cianet import miniapp_api as _ma
                    await asyncio.to_thread(
                        _ma.finish_copy_request, _db, request_id,
                        _final["ok"], _final["msg"])
                except Exception:
                    pass
                if not _final["ok"] and _final["msg"]:
                    # خطا هم در پیوی ربات دیده شود، نه فقط در مینی‌اپ
                    try:
                        await self._deliver_to_bot_pv(
                            text="📥 کپی محتوا انجام نشد:\n"
                                 + _final["msg"])
                    except Exception:
                        pass

    @staticmethod
    def _entity_is_bot(entity) -> bool:
        """آیا این entity یک رباتِ تلگرام است؟ (User با پرچم bot)"""
        return bool(getattr(entity, "bot", False))

    async def _is_bot_chat(self, chat_id: int, event=None) -> bool:
        """
        آیا طرفِ مقابلِ این چتِ پیوی یک ربات است؟

        چرا بر اساس *چت* و نه *فرستنده‌ی پیام*: ردیاب هر دو سمتِ یک پیوی را
        کش می‌کند (cache_in_h و cache_out_h). اگر فقط فرستنده را چک کنیم،
        پیام‌های خودِ کاربر در چت با ربات همچنان ذخیره می‌شوند — یعنی نصفِ
        آن گفتگو ردیابی می‌شود. معیارِ درست این است: «این گفتگو با یک ربات
        است یا با یک آدم؟»

        ترتیبِ تشخیص از ارزان به گران، و نتیجه برای هر چت کش می‌شود تا
        به‌ازای هر پیام دوباره resolve نشود:
          ۱) کشِ همین تابع
          ۲) entityِ چت که telethon معمولاً روی خودِ رویداد دارد
          ۳) فرستنده (در پیویِ ورودی، فرستنده همان طرفِ مقابل است)
          ۴) get_entity (یک بار تماس شبکه؛ بعدش در کشِ telethon می‌ماند)

        اگر هیچ‌کدام جواب نداد، False برمی‌گردد (یعنی ردیابی می‌شود) —
        ازدست‌دادنِ پیامِ یک آدم بدتر از ذخیره‌ی پیامِ یک ربات است. ولی
        چون نتیجه‌ی نامطمئن کش نمی‌شود، دفعه‌ی بعد دوباره تلاش می‌کند.
        """
        cached = self._bot_chat_cache.get(chat_id)
        if cached is not None:
            return cached

        ent = None
        for src_obj, attr in ((event, "chat"), (event, "sender"),
                              (getattr(event, "message", None), "chat"),
                              (getattr(event, "message", None), "sender")):
            if src_obj is None:
                continue
            cand = getattr(src_obj, attr, None)
            if cand is not None:
                ent = cand
                break

        if ent is None:
            try:
                ent = await self.client.get_entity(chat_id)
            except Exception:
                return False      # نامطمئن — کش نکن، دفعه‌ی بعد دوباره

        result = self._entity_is_bot(ent)
        # سقفِ کش: یک عدد به‌ازای هر چتِ پیوی، با سقفِ سخت
        if len(self._bot_chat_cache) > 512:
            self._bot_chat_cache.clear()
        self._bot_chat_cache[chat_id] = result
        if result:
            # اگر قبلاً (پیش از این تشخیص) چیزی از این چت کش شده بود، آزادش کن
            self._evict_chat_from_cache(chat_id)
        return result

    async def _cache_message(self, message, chat_id: int) -> None:
        """
        پیام پیوی (ورودی یا خروجی) را در کش ردیاب ذخیره می‌کند: متن، فرستنده،
        زمان و در صورت وجود مدیا (فقط عکس/ویدیو/گیف/استیکر) را دانلود می‌کند.

        فیکس: اگر این چت فعلاً «سکوت‌شده» باشد (توسط silence_all یا
        silence_pv)، پیام اصلاً کش نمی‌شود. قبلاً این تابع هیچ چک سکوتی
        نداشت، یعنی پیام‌هایی که کاربر صراحتاً خواسته بود نادیده گرفته شوند
        همچنان وارد کش ردیاب می‌شدند و می‌توانستند بعداً گزارش نادرست
        ادیت/حذف بسازند.

        مدیا هرگز روی دیسک نوشته نمی‌شود — مستقیماً به‌صورت bytes در حافظه
        (RAM) نگه داشته می‌شود تا با trim شدن کش یا خاموش‌شدن ردیاب فوراً
        آزاد شود.
        """
        if not self._sync_tracker_setting():
            return
        _is_priv = bool(getattr(message, "is_private", False))
        if self._is_silenced(chat_id, is_private=_is_priv):
            return
        # سبک‌سازی (2026-12-18): پیام گروه/کانال فقط وقتی کش می‌شود که
        # پیام خود کاربر باشد یا ریپلای به او — ردیاب ادیت/حذف فقط
        # همان‌ها را لازم دارد. کش‌کردن همه پیام‌های گروه‌ها سرور
        # ۱ گیگی را خفه می‌کرد (پینگ ۲۵۹۰ms) و لاگ را پر می‌کرد.
        if not _is_priv and not getattr(message, "out", False):
            _rt = getattr(message, "reply_to_msg_id", None)
            _known = bool(_rt and (self._msg_cache.get(
                (chat_id, _rt)) or {}).get("out"))
            if not _known:
                return
        try:
            # چتِ ربات اصلاً کش نمی‌شود — نه پیام ربات، نه پیامِ خودِ
            # کاربر در آن چت. چون ایندکسِ msg_id هم پر نمی‌شود،
            # _on_deleted هم خودکار این چت را نادیده می‌گیرد.
            if _is_priv and await self._is_bot_chat(chat_id, message):
                return
            key = (chat_id, message.id)
            sender = message.sender
            sender_name = (
                getattr(sender, "first_name", None)
                or getattr(sender, "title", None)
                or getattr(sender, "username", None)
                or str(message.sender_id)
            )

            media_type = None
            if message.photo:
                media_type = "photo"
            elif getattr(message, "voice", None):
                media_type = "voice"
            elif getattr(message, "video_note", None):
                media_type = "video_note"
            elif message.video:
                media_type = "video"
            elif message.gif:
                media_type = "gif"
            elif message.sticker:
                media_type = "sticker"
            elif getattr(message, "audio", None):
                media_type = "audio"
            elif getattr(message, "document", None):
                # فایل/سند (بعد از ویس/ویدیو/استیکر که خودشان هم
                # document هستند) — برای آرشیو خروجی چت.
                media_type = "document"
            elif getattr(message, "contact", None):
                media_type = "contact"
            elif getattr(message, "geo", None) \
                    or getattr(message, "venue", None):
                media_type = "location"
            elif getattr(message, "poll", None):
                media_type = "poll"

            media_bytes = None
            media_mime = None
            media_ttl = None
            media_size = None
            media_file_name = getattr(
                getattr(message, "file", None), "name", None)
            if media_type and _is_priv and media_type not in (
                    "contact", "location", "poll"):
                # گروه: فقط متن (بدون دانلود مدیا)؛ مخاطب/موقعیت/
                # نظرسنجی فایل قابل دانلودی ندارند.
                # رسانه‌ی تایم‌دار هم کش می‌شود تا اگر حذف شد، نسخه‌ی
                # قبلی‌اش در لاگ مینی‌اپ و پیوی ربات بیاید.
                media_ttl = getattr(message.media, "ttl_seconds", None)
                reported_size = getattr(message.file, "size", None) if message.file else None
                media_size = reported_size
                media_mime = getattr(message.file, "mime_type", None) if message.file else None
                if reported_size and reported_size > self._MAX_MEDIA_CACHE_BYTES:
                    media_bytes = None
                else:
                    try:
                        media_bytes = await message.download_media(file=bytes)
                        if media_bytes and len(media_bytes) > self._MAX_MEDIA_CACHE_BYTES:
                            media_bytes = None
                    except Exception:
                        media_bytes = None
            elif media_type and media_type not in (
                    "contact", "location", "poll"):
                # گروه/کانال: رسانه دانلود نمی‌شود (سرور کوچک است)،
                # ولی نوع/حجمش در آرشیو می‌ماند تا جای‌نگهدار بیاید.
                media_size = (getattr(message.file, "size", None)
                              if getattr(message, "file", None)
                              else None)
                media_mime = (getattr(message.file, "mime_type", None)
                              if getattr(message, "file", None)
                              else None)
                media_ttl = getattr(
                    getattr(message, "media", None),
                    "ttl_seconds", None)

            _reply_to_me = bool(
                getattr(message, "reply_to_msg_id", None)
                and (self._msg_cache.get(
                    (chat_id, message.reply_to_msg_id)) or {}).get("out"))
            if getattr(message, "reply_to_msg_id", None) \
                    and not _reply_to_me and not message.out:
                # پیام خود کاربر در کش نیست (ری‌استارت/نصب تازه):
                # خود پیام ریپلای‌شده را از تلگرام بگیر تا ردیاب کار کند.
                try:
                    _replied_msg = await message.get_reply_message()
                except Exception:
                    _replied_msg = None
                if _replied_msg is not None and (
                        getattr(_replied_msg, "out", False)
                        or getattr(_replied_msg, "sender_id", None)
                        == self.my_id):
                    _reply_to_me = True
            # جایگزینیِ یک کلیدِ موجود (ادیتِ همان پیام) نباید بایت‌ها را
            # دوبار بشمارد — سهمِ قبلی اول کم می‌شود.
            self._forget_msg_bytes(key)
            self._msg_cache[key] = {
                "text": message.raw_text or "",
                "sender_id": message.sender_id,
                "sender_name": sender_name,
                "sender_username": getattr(sender, "username", None),
                "sender_is_bot": bool(getattr(sender, "bot", False)),
                "out": bool(message.out),
                "date": message.date,
                "media_bytes": media_bytes,
                "media_type": media_type,
                "media_mime": media_mime,
                "media_ttl": media_ttl,
                "media_size": media_size,
                "file_name": media_file_name,
                "chat_title": getattr(
                    getattr(message, "chat", None), "title", None),
                "chat_username": getattr(
                    getattr(message, "chat", None), "username", None),
                "is_private": _is_priv,
                "reply_to_msg_id": getattr(
                    message, "reply_to_msg_id", None),
                "reply_to_me": _reply_to_me,
            }
            if media_bytes:
                self._media_bytes += len(media_bytes)
            self._msg_chat_index.setdefault(message.id, set()).add(chat_id)

            order = self._chat_order.setdefault(chat_id, [])
            order.append(message.id)
            if len(order) > self._MAX_CACHE_PER_CHAT:
                self._drop_cached_msg(chat_id, order.pop(0))

            self._chat_last_activity[chat_id] = time.time()
            if len(self._chat_order) > self._MAX_TRACKED_CHATS:
                oldest_chat_id = min(self._chat_last_activity, key=self._chat_last_activity.get)
                if oldest_chat_id != chat_id:
                    self._evict_chat_from_cache(oldest_chat_id)

            # سقفِ مجموعِ مدیا: قدیمی‌ترین چت‌ها (بر اساس آخرین فعالیت) آزاد
            # می‌شوند تا زیر سقف برگردیم. چتِ فعلی هرگز قربانی نمی‌شود.
            self._enforce_media_budget(protect_chat_id=chat_id)
            # ─── آرشیو ماندگار خروجی چت (آیتم ۷) ─────────────────
            # همان پیام/رسانه‌ی کش‌شده روی دیسک هم می‌نشیند تا
            # بعد از حذف دوطرفه‌ی چت (یا ری‌استارت) خروجی HTML
            # ساخته شود. خطای آرشیو هرگز ردیاب را نمی‌شکند.
            if _is_priv and chat_id != TELEGRAM_SERVICE_ID:
                try:
                    await self._archive_message(
                        message, chat_id, media_type=media_type,
                        media_mime=media_mime, media_bytes=media_bytes,
                        media_size=media_size,
                        file_name=media_file_name,
                        sender_name=sender_name)
                except Exception as _ae:
                    print(f"⚠️ [{self.tag}] خطا در آرشیو چت: {_ae}")
        except Exception as e:
            _now = time.time()
            if _now - getattr(self, "_cache_err_log_at", 0) >= 300:
                self._cache_err_log_at = _now
                print(f"⚠️ [{self.tag}] خطا در کش پیام برای ردیاب: {e}")

    def _forget_msg_bytes(self, key) -> None:
        """سهمِ مدیای یک پیامِ کش‌شده را از شمارنده کم می‌کند."""
        prev = self._msg_cache.get(key)
        if prev:
            mb = prev.get("media_bytes")
            if mb:
                self._media_bytes = max(0, self._media_bytes - len(mb))

    def _drop_cached_msg(self, chat_id: int, mid: int) -> None:
        """حذفِ کاملِ یک پیام از کش (شامل به‌روزرسانیِ شمارنده و ایندکس)."""
        self._forget_msg_bytes((chat_id, mid))
        self._msg_cache.pop((chat_id, mid), None)
        idx_set = self._msg_chat_index.get(mid)
        if idx_set is not None:
            idx_set.discard(chat_id)
            if not idx_set:
                self._msg_chat_index.pop(mid, None)

    def _enforce_media_budget(self, protect_chat_id: int = None) -> None:
        """
        مجموعِ مدیای کش‌شده را زیر سقف نگه می‌دارد، در دو مرحله:

          ۱) چت‌های *دیگر* را از قدیمی‌ترین به جدیدترین (LRU) کامل آزاد کن.
          ۲) اگر هنوز بالای سقف بودیم، قدیمی‌ترین پیام‌های *همین* چت را هم
             یکی‌یکی بینداز — چون یک چت به‌تنهایی می‌تواند تا
             _MAX_CACHE_PER_CHAT × _MAX_MEDIA_CACHE_BYTES (۳۰۰ × ۸MB ≈
             ۲.۴GB) نگه دارد و اگر «چتِ فعلی» کاملاً مصون بماند، سقفِ
             مجموع اصلاً بندِ سختی نیست.

        protect_chat_id یعنی «این چت را کامل پاک نکن» نه «دست نزن» —
        همیشه دست‌کم جدیدترین پیامش باقی می‌ماند تا ردیاب بی‌فایده نشود.
        """
        cap = self._MAX_TOTAL_MEDIA_BYTES
        # مرحله‌ی ۱ — چت‌های دیگر
        guard = 0
        while self._media_bytes > cap and guard < self._MAX_TRACKED_CHATS + 1:
            guard += 1
            victims = [c for c in self._chat_last_activity if c != protect_chat_id]
            if not victims:
                break
            oldest = min(victims, key=lambda c: self._chat_last_activity.get(c, 0))
            if self._evict_chat_from_cache(oldest) == 0:
                # چتِ خالی — از حلقه‌ی بی‌پایان جلوگیری می‌کند
                self._chat_last_activity.pop(oldest, None)

        # مرحله‌ی ۲ — تراشیدنِ خودِ چتِ محافظت‌شده از قدیمی‌ترین پیام
        if self._media_bytes > cap and protect_chat_id is not None:
            order = self._chat_order.get(protect_chat_id) or []
            while self._media_bytes > cap and len(order) > 1:
                self._drop_cached_msg(protect_chat_id, order.pop(0))

    def _evict_chat_from_cache(self, chat_id: int) -> int:
        """
        تمام کش (پیام‌ها، مدیای RAM، ایندکس) مربوط به یک چت پیوی خاص را آزاد
        می‌کند. توسط سقف تعدادِ چت (_MAX_TRACKED_CHATS) و سقفِ مجموعِ مدیا
        (_enforce_media_budget) صدا زده می‌شود.

        بازمی‌گرداند: تعداد پیام‌هایی که آزاد شد.
        """
        ids = self._chat_order.pop(chat_id, [])
        for mid in ids:
            self._drop_cached_msg(chat_id, mid)
        self._chat_last_activity.pop(chat_id, None)
        return len(ids)

    async def _safe_handler(self, name: str, func, *args) -> None:
        """
        لایه‌ی محافظتی مشترک برای همه‌ی event handlerهای تلتون. هر Exception
        غیرمنتظره اینجا گرفته و لاگ می‌شود؛ یک باگ در پردازش یک پیام هرگز
        باعث از کار افتادن dispatcher اصلی یا قطع شدن کلاینت نمی‌شود.

        سقف زمانی کلی (۹۰ ثانیه): یک لایه‌ی محافظتی مکمل sequential_updates=False
        — اگر یک هندلر خاص برای همیشه معلق بماند، فقط آن یک تسک لغو می‌شود.
        """
        # گارد ضد ری‌پلی تاریخچه (2026-12-14): بعد از ری‌استارت/آپدیت،
        # تلتون آپدیت‌های قدیمی را دوباره می‌فرستد و دستورهای قبلی
        # (.کپی/.پنل/قیمت) دوباره اجرا و تاریخچه به پیوی ربات فوروارد
        # می‌شد. پیام قدیمی‌تر از پنجره اصلاً پردازش نمی‌شود و هر
        # دستور/پیام ورودی فقط یک بار (ماندگار در DB) اجرا می‌شود.
        if args and is_stale_replay_event(args[0]):
            return
        if name in ("cmd_h", "in_h") and args:
            _ev = args[0]
            if not claim_processed_message(
                    f"self:{self.tag}:{name}",
                    getattr(_ev, "chat_id", None),
                    getattr(_ev, "id", None)):
                return
        try:
            await asyncio.wait_for(func(*args), timeout=90)
        except asyncio.TimeoutError:
            print(f"⏱ [{self.tag}] هندلر {name} بیش از ۹۰ ثانیه طول کشید — لغو شد (بقیه‌ی اکانت سالم می‌ماند)")
        except asyncio.CancelledError:
            raise
        except errors.FloodWaitError as e:
            # v2.9.1: ثبت flood_until
            import time as _t
            self._flood_until = _t.time() + (e.seconds or 30) + FLOOD_RECOVER_GRACE
            print(f"⏳ [{self.tag}] FloodWait {e.seconds}s در {name} — flood_until ست شد")
        except Exception as e:
            if _is_fatal_auth_error(e):
                print(f"🛑 [{self.tag}] خطای احراز هویت غیرقابل‌بازیابی در هندلر {name}: {e}")
                self._fatal_auth_error = True
                # PATCH (v2.0.10): notify OWNER + increment ban counter
                # v2.12.11 (QA3-QUICK BUG#1): اگه str(e) عبور بدیم، substring
                # matching روی نام کلاس کار نمی‌کنه چون str(UserDeactivatedError)
                # شامل "UserDeactivated" نیست. حالا خودِ exc عبور می‌دیم تا
                # isinstance در helper ها واقعاً کار کنه.
                await self._on_fatal_auth(str(e), exc=e)
                return
            # لاگ تکراری هر پیام صفحه را پر می‌کرد: هر هندلر حداکثر
            # یک بار در ۵ دقیقه چاپ می‌شود.
            _now = time.time()
            _seen = getattr(self, "_err_log_at", None)
            if _seen is None:
                _seen = self._err_log_at = {}
            if _now - _seen.get(name, 0) >= 300:
                _seen[name] = _now
                print(f"⚠️ [{self.tag}] خطای کنترل‌نشده در هندلر {name}: {e}")
            if DEBUG:
                import traceback
                traceback.print_exc()

    # فاصله‌ی حداقلیِ دو پاسخِ خودکار به یک «دشمن» در یک چت (ثانیه)، و
    # سقفِ پاسخ در هر پنجره‌ی یک‌ساعته به همان نفر.
    _ENEMY_COOLDOWN = 8.0
    _ENEMY_HOURLY_CAP = 20
    # سقفِ تعدادِ کلیدهای (چت، فرستنده) که وضعیتِ نرخشان نگه داشته می‌شود
    _ENEMY_RATE_MAX = 500

    def _enemy_reply_allowed(self, chat_id: int, sender_id: int) -> bool:
        """
        آیا الان مجازیم به این «دشمن» پاسخ خودکار بدهیم؟

        چرا لازم است: قبلاً به *هر* پیامِ یک دشمن یک ریپلای فرستاده می‌شد.
        کسی که عمداً ۵۰ پیام پشت‌سرهم بفرستد، ۵۰ ریپلای می‌گرفت — یعنی
        خودِ کاربر تبدیل به اسپمر می‌شد و تلگرام با FloodWait سنگین و در
        بدترین حالت محدودیت/بنِ اکانت جواب می‌داد. یعنی یک نفرِ مزاحم
        می‌توانست اکانتِ قربانی را از کار بیندازد.

        دو لایه: cooldown کوتاه (ضدِ رگبار) + سقفِ ساعتی (ضدِ آزارِ کشدار).
        state در همین نمونه نگه داشته می‌شود و با restart پاک می‌شود —
        نیازی به persist ندارد چون صرفاً محافظِ نرخ است.
        """
        now = time.time()
        key = (chat_id, sender_id)
        last, count, window_start = self._enemy_rate.get(key, (0.0, 0, now))
        if now - window_start >= 3600:
            count, window_start = 0, now
        if now - last < self._ENEMY_COOLDOWN:
            return False
        if count >= self._ENEMY_HOURLY_CAP:
            # پنجره هنوز باز است و سقف پر شده — تا شروعِ پنجره‌ی بعدی ساکت
            return False
        # سقفِ سختِ اندازه‌ی dict. اول ورودی‌های کهنه (خارج از پنجره) را
        # می‌اندازیم؛ اگر باز هم بالای سقف بودیم، قدیمی‌ترین‌ها را بر اساس
        # زمانِ آخرین پاسخ حذف می‌کنیم.
        #
        # صرفِ پاک‌سازیِ زمان‌محور کافی نیست: اگر در مدت کوتاهی تعدادِ
        # زیادی «دشمن»ِ متمایز پیام بدهند، هیچ ورودی‌ای هنوز کهنه نشده و
        # dict بدونِ سقف رشد می‌کند.
        if len(self._enemy_rate) > self._ENEMY_RATE_MAX:
            cutoff = now - 3600
            for k, v in list(self._enemy_rate.items()):
                if v[0] < cutoff:
                    self._enemy_rate.pop(k, None)
            if len(self._enemy_rate) > self._ENEMY_RATE_MAX:
                for k in sorted(self._enemy_rate, key=lambda k: self._enemy_rate[k][0])[
                        : len(self._enemy_rate) - self._ENEMY_RATE_MAX]:
                    self._enemy_rate.pop(k, None)
        self._enemy_rate[key] = (now, count + 1, window_start)
        return True

    # ══════════════════════════════════════════════════════════════
    #  مدیریت نشست‌ها (دستگاه‌های لاگین‌شده) + دریافتِ کدِ لاگین
    # ══════════════════════════════════════════════════════════════
    #  دو قابلیتِ خودمدیریتیِ اکانت برای مالک:
    #    ۱) دیدن و بستنِ دستگاه‌های دیگرِ لاگین‌شده روی همین اکانت.
    #    ۲) «مسلح‌کردنِ» سلف برای یک پنجره‌ی کوتاه تا کدِ لاگینِ بعدی را —
    #       که تلگرام موقعِ ورود از دستگاه جدید می‌فرستد — بگیرد و فقط به
    #       *مالکِ ثبت‌شده‌ی همین اکانت* برساند.
    #
    #  نکته‌ی امنیتی (چرا مسلح‌کردن، نه همیشه‌روشن): فوروارد کردنِ خودکارِ
    #  کدِ لاگین، شماره‌یک روشِ سرقتِ اکانت است. برای همین این‌جا کد فقط در
    #  یک پنجره‌ی زمانیِ کوتاه (که خودِ مالک صریحاً باز می‌کند) و فقط به
    #  owner_user_idِ تاییدشده فرستاده می‌شود — به هیچ مقصدِ دیگری نه.

    TELEGRAM_SERVICE_ID = 777000        # فرستنده‌ی رسمیِ پیام‌های تلگرام
    LOGIN_CODE_ARM_SECONDS = 600        # پنجره‌ی مسلح‌بودن: ۱۰ دقیقه

    async def list_sessions(self) -> list:
        """
        فهرستِ نشست‌های فعالِ این اکانت. هر مورد شامل hash، نامِ دستگاه،
        اپ، آخرین فعالیت و اینکه آیا همین نشستِ سلف است (current).
        """
        res = await asyncio.wait_for(self.client(GetAuthorizationsRequest()), timeout=30)
        out = []
        for a in res.authorizations:
            out.append({
                "hash": a.hash,
                "current": bool(getattr(a, "current", False)),
                "device": getattr(a, "device_model", "") or "",
                "platform": getattr(a, "platform", "") or "",
                "app": getattr(a, "app_name", "") or "",
                "app_ver": getattr(a, "app_version", "") or "",
                "country": getattr(a, "country", "") or "",
                "last": getattr(a, "date_active", None),
            })
        return out

    async def terminate_session(self, session_hash: int) -> None:
        """یک دستگاهِ مشخص را (با hashِ نشستش) می‌بندد."""
        await asyncio.wait_for(
            self.client(ResetAuthorizationRequest(hash=session_hash)), timeout=20
        )

    # ══════════════════════════════════════════════════════════════
    #  رمز دو مرحله‌ای (2FA / cloud password)
    # ══════════════════════════════════════════════════════════════
    #  واقعیتِ مهم: رمز دو مرحله‌ایِ تلگرام با پروتکل SRP محافظت می‌شود.
    #  عوض‌کردن یا حذفِ آن — و همچنین عوض‌کردنِ ایمیلِ بازیابی — *بدونِ خودِ
    #  رمزِ فعلی غیرممکن است*، حتی از یک نشستِ فعال. این محدودیتِ کد نیست،
    #  طراحیِ رمزنگاریِ خودِ تلگرام است.
    #
    #  تنها راهِ قانونیِ حذفِ رمزِ ناشناخته، «بازنشانیِ رمز» است: یک درخواست
    #  که بعد از یک دوره‌ی انتظار (تا ۷ روز) رمز را کاملاً حذف می‌کند.

    async def get_2fa_status(self) -> dict:
        """
        وضعیتِ رمز دو مرحله‌ای اکانت را می‌خواند (بدون تغییر).

        **وضعیتِ دقیق، نه «دوحالته»** — این تابع روانیِ کلِ قابلیت است. قبلاً
        هر شکست در GetPasswordRequest (قطعیِ شبکه، منقضی‌شدنِ سشن، خطای API)
        نهایتاً در UI به «رمز دو مرحله‌ای فعال نیست» ترجمه می‌شد — که یک
        دروغِ خطرناک بود: کاربر باور می‌کرد اکانتش رمز ندارد، در حالی که
        ممکن بود رمزِ قوی داشته باشد و فقط خواندنِ وضعیت شکست خورده باشد.

        خروجی (همه‌ی حالت‌ها صریح است):
          ok: bool                    → آیا خواندن موفق بود؟ اگر False،
                                        بقیه‌ی فیلدها نامعتبرند و نباید
                                        به‌عنوان «بدون رمز» تفسیر شوند.
          error: str|None             → در صورتِ شکست، کدِ کوتاهِ خطا
                                        (فقط برای لاگ؛ هرگز به کاربر نمی‌رود).
          has_password: bool          → رمز فعال است؟
          has_recovery: bool          → ایمیلِ بازیابی ست شده؟
          hint: str                   → راهنمای رمز (اگر مالک گذاشته باشد)
          email_pattern: str          → الگوی ایمیلِ تاییدنشده
          login_email_pattern: str    → ایمیلِ ورودِ 2FA
          pending_reset_at: datetime|None  → پایانِ انتظارِ بازنشانیِ در جریان.
          pending_reset_date_local: str|None → همان، به‌صورتِ تاریخِ شمسی خوانا.
        """
        try:
            pw = await asyncio.wait_for(self.client(GetPasswordRequest()), timeout=25)
        except asyncio.TimeoutError:
            # قطعیِ شبکه/کندیِ سرور — این «بدون رمز» نیست.
            return self._2fa_err("timeout")
        except Exception as e:
            # هر خطای دیگر: AuthKeyError (سشنِ نامعتبر/منقضی)، RPCError،
            # ConnectionError و غیره. هیچ‌کدام به‌معنایِ «بدون رمز» نیستند.
            return self._2fa_err("api_error", e)
        # پاسخِ نامعتبر (هیچ کلاسی نباید اینجا باشد، ولی fail-safe):
        if pw is None:
            return self._2fa_err("empty_response")

        pending = getattr(pw, "pending_reset_date", None)
        if pending is not None and getattr(pending, "tzinfo", None) is None:
            try:
                pending = pending.replace(tzinfo=timezone.utc)
            except Exception:
                pending = None
        return {
            "ok": True,
            "error": None,
            "has_password": bool(getattr(pw, "has_password", False)),
            "has_recovery": bool(getattr(pw, "has_recovery", False)),
            "hint": getattr(pw, "hint", None) or "",
            "email_pattern": getattr(pw, "email_unconfirmed_pattern", None) or "",
            "login_email_pattern": getattr(pw, "login_email_pattern", None) or "",
            "pending_reset_at": pending,
            "pending_reset_date_local": _fmt_dt_local(pending) if pending else None,
        }

    @staticmethod
    def _2fa_err(code: str, e: Exception = None) -> dict:
        """ساختِ خروجیِ خطا برای get_2fa_status — بدون افشای جزئیات به کاربر."""
        safe_ident = ""
        if e is not None:
            # شناسه‌ی امنِ خطا: فقط کلاسِ تلگرامی/عمومی، بدون متنِ داخلی.
            safe_ident = type(e).__name__
        return {
            "ok": False,
            "error": code,
            "error_ident": safe_ident,
            "has_password": False,
            "has_recovery": False,
            "hint": "",
            "email_pattern": "",
            "login_email_pattern": "",
            "pending_reset_at": None,
            "pending_reset_date_local": None,
        }

    async def request_2fa_reset(self) -> dict:
        """
        درخواستِ بازنشانیِ رمز دو مرحله‌ای — تنها راهِ حذفِ رمزِ ناشناخته.

        نتیجه یکی از سه حالت است:
          {"state": "ok"}              → رمز همین حالا حذف شد (بدون انتظار).
          {"state": "wait", "at": dt}  → باید تا زمانِ dt صبر کنی؛ بعد از آن
                                          دوباره همین را بزن تا حذف شود.
          {"state": "already", "at": dt} → بازنشانی از قبل در جریان است.
        """
        try:
            res = await asyncio.wait_for(self.client(ResetPasswordRequest()), timeout=25)
        except Exception as e:
            # خطاهای رایج: PASSWORD_TOO_FRESH_X (رمز تازه ست شده)،
            # RESET_REQUEST_MISSING (چیزی برای بازنشانی نیست)
            msg = str(e)
            # v2.19.4 (AUDIT-36 L4): تشخیصِ زمانِ انتظار با isinstance +
            # فیلدِ seconds — نه با substringِ «FRESH» (نامِ خطا در str(e)
            # تلثون 1.45 نمی‌آید؛ فقط عدد می‌آید — هم‌خانواده‌ی باگِ v2.12.11).
            # حالا کاربر راهنمای «رمز به‌تازگی عوض شده؛ تا ~۲۴ ساعت اجازه
            # نمی‌دهد» را واقعاً می‌بیند.
            _pw_fresh_secs = getattr(e, "seconds", None)
            if _pw_fresh_secs:
                try:
                    secs = int(_pw_fresh_secs)
                except Exception:
                    secs = None
            else:
                m = re.search(r"(\d+)", msg)
                secs = int(m.group(1)) if m else None
            return {"state": "error", "error": type(e).__name__, "raw": msg[:120],
                    "fresh_seconds": secs}
        # تشخیص با isinstance روی تایپ‌های واقعیِ telethon — نه با نامِ
        # کلاس. (تطبیقِ رشته‌ای با هر تغییرِ نام در کتابخانه بی‌صدا می‌شکند.)
        if isinstance(res, ResetPasswordOk):
            return {"state": "ok"}
        # نامِ فیلد بین دو نوع فرق دارد:
        #   ResetPasswordRequestedWait → until_date  (انتظار شروع شد)
        #   ResetPasswordFailedWait    → retry_date  (هنوز زود است)
        at = getattr(res, "until_date", None) or getattr(res, "retry_date", None)
        if at is not None and getattr(at, "tzinfo", None) is None:
            try:
                at = at.replace(tzinfo=timezone.utc)
            except Exception:
                at = None
        if isinstance(res, ResetPasswordRequestedWait):
            state = "wait"        # انتظار شروع شد — تا until_date صبر کن
        elif isinstance(res, ResetPasswordFailedWait):
            state = "toosoon"     # هنوز نمی‌شود درخواست داد — retry_date
        else:
            state = "already"     # درخواستی از قبل در جریان است
        return {"state": state, "at": at}

    async def cancel_2fa_reset(self) -> bool:
        """لغوِ درخواستِ بازنشانی (اگر پشیمان شدی یا رمز را پیدا کردی)."""
        try:
            await asyncio.wait_for(self.client(DeclinePasswordResetRequest()), timeout=20)
            return True
        except Exception:
            return False

    # PATCH (v2.6.2): تغییر یا حذف رمز 2FA با دانستن رمز فعلی
    async def change_2fa_password(self, old_pass: str, new_pass: str = "", hint: str = "") -> dict:
        """
        تغییر یا حذف رمز دو مرحله‌ای با رمز فعلی.

        v2.19.4 (AUDIT-36 H2 — HIGH · بازنویسی کامل): پیاده‌سازیِ قبلی
        «compute_password_hash» را import می‌کرد که در telethon 1.45 وجود
        ندارد (ImportError از متد بیرون می‌پرید → «❌ خطا: ImportError») و
        PasswordInputSettings را با کیوردهای ناموجود (flags/new_hint/new_email)
        می‌ساخت (TypeError) — یعنی «تغییر/حذف رمز» ۱۰۰٪ مرده بود. حالا از
        client.edit_2fa خودِ تلثون استفاده می‌کنیم که تمامِ جریانِ درست را
        دارد (SRP + نوسازیِ salt با new_algo + digest) — هم‌ارزشِ مرجعِ
        telethon/client/auth.py.

        Args:
            old_pass: رمز فعلی (الزامی)
            new_pass: رمز جدید (خالی = حذف رمز)
            hint: راهنمای رمز جدید (اختیاری)

        Returns:
            {"ok": True, "action": "changed"|"removed"} یا {"ok": False, "error": "..."}
        """
        from telethon.tl.functions.account import GetPasswordRequest
        try:
            pw_info = await asyncio.wait_for(
                self.client(GetPasswordRequest()), timeout=25
            )
            if not pw_info or not pw_info.has_password:
                return {"ok": False, "error": "no_password"}

            # edit_2fa: تغییر (هر دو رمز) یا حذف (فقط رمز فعلی). SRP با
            # primeهای بزرگ کند است → timeout بلندتر از قبل.
            if new_pass:
                ok = await asyncio.wait_for(
                    self.client.edit_2fa(current_password=old_pass,
                                         new_password=new_pass,
                                         hint=hint or ""),
                    timeout=90,
                )
            else:
                ok = await asyncio.wait_for(
                    self.client.edit_2fa(current_password=old_pass),
                    timeout=90,
                )
            if ok:
                return {"ok": True, "action": "changed" if new_pass else "removed"}
            return {"ok": False, "error": "no_change"}

        except Exception as e:
            if 'PASSWORD_HASH_INVALID' in str(e).upper():
                return {"ok": False, "error": "invalid_password"}
            return {"ok": False, "error": type(e).__name__, "raw": str(e)[:120]}

    # PATCH (v2.6.2): تغییر یا حذف ایمیل بازیابی 2FA
    async def change_2fa_email(self, old_pass: str, new_email: str = "") -> dict:
        """
        تغییر ایمیل بازیابی 2FA.

        v2.19.4 (AUDIT-36 H3 — HIGH · بازنویسی کامل): پیاده‌سازیِ قبلی
        PasswordInputSettings را با کیوردهای ناموجود (flags/new_hint/new_email)
        می‌ساخت → TypeError قبل از هر درخواستی → «❌ خطا: TypeError» — مرده‌ی
        ۱۰۰٪. حالا الگوی رسمیِ edit_2fa تلثون: نوسازیِ salt (new_algo) +
        digest با همان رمزِ فعلی (رمز تغییر نمی‌کند؛ فقط ایمیل) + فیلدِ email
        با نامِ درست. سرور برای ایمیلِ جدید کد تأیید می‌فرستد
        (EmailUnconfirmedError) — تا تأیید، ایمیلِ قبلی فعّال می‌ماند؛ چون
        ویزاردِ فعلی مرحله‌ی کد ندارد، همین حالت را صادقانه برمی‌گردانیم.

        Args:
            old_pass: رمز فعلی (الزامی)
            new_email: ایمیل جدید (خالی پذیرفته نمی‌شود — حذفِ ایمیلِ بازیابی
            در API تلگرام جریانِ جدا و پیچیده‌تری دارد که عمداً وارد نشدیم)

        Returns:
            {"ok": True} یا {"ok": True, "pending_email_confirm": True,
            "code_length": N} یا {"ok": False, "error": "..."}
        """
        from telethon.tl.functions.account import (GetPasswordRequest,
                                                   UpdatePasswordSettingsRequest)
        from telethon.tl.types import account as _account_types
        from telethon.password import compute_check, compute_digest
        if not new_email:
            return {"ok": False, "error": "email_required",
                    "hint": "حذفِ ایمیل بازیابی پشتیبانی نمی‌شود — ایمیلِ جدید بفرست."}
        try:
            pwd = await asyncio.wait_for(
                self.client(GetPasswordRequest()), timeout=25
            )
            if not pwd or not pwd.has_password:
                return {"ok": False, "error": "no_password"}

            old_check = compute_check(pwd, old_pass)
            if old_check is None:
                return {"ok": False, "error": "invalid_password"}

            # الگوی edit_2fa (telethon/client/auth.py): salt تازه + digest با
            # همان رمز — سرور رمز را «به همان مقدار» دوباره ثبت می‌کند و
            # ایمیل را pending می‌کند.
            pwd.new_algo.salt1 += os.urandom(32)
            new_settings = _account_types.PasswordInputSettings(
                new_algo=pwd.new_algo,
                new_password_hash=compute_digest(pwd.new_algo, old_pass),
                hint=pwd.hint,
                email=new_email,
                new_secure_settings=None,
            )

            await asyncio.wait_for(
                self.client(UpdatePasswordSettingsRequest(
                    password=old_check,
                    new_settings=new_settings,
                )),
                timeout=60,
            )
            return {"ok": True}

        except Exception as e:
            _en = type(e).__name__
            if _en == "EmailUnconfirmedError":
                # کد به ایمیلِ جدید رفت؛ تا ConfirmPasswordEmail(code) زده
                # نشود، ایمیلِ قبلی فعّال است. مرحله‌ی کد در ویزاردِ پنل هنوز
                # وجود ندارد — وضعیت را شفاف برمی‌گردانیم تا UI درست بگوید.
                return {"ok": True, "pending_email_confirm": True,
                        "code_length": getattr(e, "code_length", None)}
            if 'PASSWORD_HASH_INVALID' in str(e).upper():
                return {"ok": False, "error": "invalid_password"}
            return {"ok": False, "error": _en, "raw": str(e)[:120]}

    @staticmethod
    def _fmt_dt_local(dt=None) -> str:
        """تاریخ و ساعتِ خوانا — برای زمان‌های تلگرام (مثل انتظارِ بازنشانی)."""
        return _fmt_dt_local(dt)

    @staticmethod
    def _rel_time(dt) -> str:
        """آخرین فعالیت به‌صورتِ نسبیِ فارسی: «الان»، «۵ دقیقه پیش»، «دیروز»…"""
        if dt is None:
            return "نامشخص"
        try:
            now = datetime.now(timezone.utc)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            sec = (now - dt).total_seconds()
        except Exception:
            return "نامشخص"
        if sec < 0:
            return "الان"
        if sec < 90:
            return "همین الان"
        if sec < 3600:
            return f"{int(sec // 60)} دقیقه پیش"
        if sec < 86400:
            return f"{int(sec // 3600)} ساعت پیش"
        d = int(sec // 86400)
        if d == 1:
            return "دیروز"
        if d < 30:
            return f"{d} روز پیش"
        try:
            return dt.strftime("%Y-%m-%d")
        except Exception:
            return "خیلی وقت پیش"

    async def terminate_other_sessions(self) -> int:
        """
        همه‌ی نشست‌های دیگر (به‌جز همین سلف) را می‌بندد.

        auth.ResetAuthorizations همه‌ی authorizationها را به‌جز نشستِ
        جاری باطل می‌کند — یعنی خودِ سلف روشن می‌ماند و بقیه‌ی دستگاه‌ها
        بیرون می‌افتند. تعدادِ بسته‌شده‌ها (تفاوتِ قبل و بعد) برگردانده
        می‌شود تا در UI گزارش شود.
        """
        try:
            before = len(await self.list_sessions())
        except Exception:
            before = None
        await asyncio.wait_for(self.client(ResetAuthorizationsRequest()), timeout=25)
        if before is None:
            return -1
        try:
            after = len(await self.list_sessions())
        except Exception:
            return before - 1 if before else 0
        return max(0, before - after)

    def arm_login_code(self, seconds: int = None, requester_id: int = None) -> None:
        """
        پنجره‌ی دریافتِ کدِ لاگین را باز می‌کند (خودش بعد از موفقیت یا
        انقضا بسته می‌شود).

        requester_id: کسی که دکمه را زده — کد به او می‌رسد، نه صرفاً به
        مالکِ ثبت‌شده‌ی اکانت.
        """
        self._login_code_armed_until = time.time() + (seconds or self.LOGIN_CODE_ARM_SECONDS)
        if requester_id:
            self._login_code_requester = int(requester_id)

    def _login_code_is_armed(self) -> bool:
        return time.time() < getattr(self, "_login_code_armed_until", 0.0)

    # واژه‌هایی که تلگرام در پیامِ کدِ ورود به‌کار می‌برد (چند زبان). پیامی
    # که هیچ‌کدام را نداشته باشد، پیامِ کد نیست — این جلوی برداشتنِ اشتباهِ
    # اعدادِ دیگر (شماره‌ی تراکنش، کدِ تخفیف، عددِ داخلِ خبر) را می‌گیرد.
    _CODE_HINTS = ("login code", "code:", "confirmation code", "verification code",
                   "کد ورود", "کد لاگین", "کد تایید", "کد تأیید", "رمز ورود")

    # الگوهای عددِ کد. کد ورود تلگرام دقیقاً ۵ رقمی است؛
    # گاهی ارقام با فاصله/خط‌تیره جدا می‌شوند.
    _CODE_PATTERNS = (
        r"(?:login\s+code|code|کد\s*(?:ورود|لاگین|تایید|تأیید)|رمز\s*ورود)"
        r"[^\d]{0,24}(\d(?:[\s\-‑–]?\d){4})(?!\s*[\-]?\s*\d)",
        r"\b(\d{5})\b",
    )

    @classmethod
    def _extract_login_code(cls, text: str):
        """
        استخراجِ کدِ ورود از متنِ پیامِ سرویسِ تلگرام.

        دو مرحله: اول الگویی که کد را کنارِ واژه‌ی «code/کد ورود» می‌بیند
        (مطمئن‌ترین)، بعد به‌عنوان آخرین راه یک عددِ ۵ رقمیِ مستقل — ولی
        فقط اگر متن یکی از نشانه‌های کد را داشته باشد، تا عددِ بی‌ربط برداشته
        نشود. جداکننده‌های احتمالی (فاصله/خط‌تیره) از کد پاک می‌شوند.
        """
        if not text:
            return None
        low = text.lower()
        has_hint = any(h in low for h in cls._CODE_HINTS)
        for i, pat in enumerate(cls._CODE_PATTERNS):
            if i == 1 and not has_hint:
                # الگوی عمومی فقط وقتی متن نشانه‌ی «کد» دارد
                continue
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                digits = re.sub(r"\D", "", m.group(1))
                if len(digits) == 5:
                    return digits
        return None

    # اعتبارِ تقریبیِ کدِ ورودِ تلگرام؛ بالاتر از این یعنی کد کهنه است.
    LOGIN_CODE_FRESH_SECONDS = 900      # ۱۵ دقیقه

    async def fetch_login_code(self, limit: int = 30) -> dict:
        """
        **جستجوی فعال**: چتِ سرویسِ تلگرام (۷۷۷۰۰۰) را می‌خواند و تازه‌ترین
        کدِ ورود را برمی‌گرداند — بدون نیاز به اینکه از قبل «مسلح» شده باشیم.

        این مسیرِ اصلیِ قابلیت است. گوش‌دادنِ زنده (arm) فقط مکمل است، چون
        اگر کد قبل از زدنِ دکمه رسیده باشد یا سلف آن لحظه در حالِ reconnect
        بوده باشد، رویداد از دست می‌رود — ولی پیام همیشه در تاریخچه هست.

        خروجی: {"ok": bool, "code": str|None, "age": int|None,
                 "fresh": bool, "error": str|None}
        """
        try:
            peer = await self._service_peer()
        except Exception as e:
            return {"ok": False, "code": None, "age": None, "fresh": False,
                    "error": f"دسترسی به چت سرویس تلگرام ممکن نشد ({type(e).__name__})"}
        try:
            msgs = await asyncio.wait_for(
                self.client.get_messages(peer, limit=limit), timeout=25
            )
        except asyncio.TimeoutError:
            return {"ok": False, "code": None, "age": None, "fresh": False,
                    "error": "خواندن چت سرویس تلگرام طول کشید"}
        except Exception as e:
            return {"ok": False, "code": None, "age": None, "fresh": False,
                    "error": f"خواندن پیام‌ها ناموفق ({type(e).__name__})"}

        now = datetime.now(timezone.utc)
        for m in (msgs or []):
            txt = getattr(m, "raw_text", None) or getattr(m, "message", None) or ""
            code = self._extract_login_code(txt)
            if not code:
                continue
            age = None
            try:
                d = getattr(m, "date", None)
                if d is not None:
                    if d.tzinfo is None:
                        d = d.replace(tzinfo=timezone.utc)
                    age = int((now - d).total_seconds())
            except Exception:
                age = None
            return {"ok": True, "code": code, "age": age,
                    "fresh": age is not None and age <= self.LOGIN_CODE_FRESH_SECONDS,
                    "error": None}
        return {"ok": False, "code": None, "age": None, "fresh": False,
                "error": "در پیام‌های اخیرِ تلگرام کدی پیدا نشد"}

    async def _service_peer(self):
        """
        peerِ چتِ سرویسِ تلگرام. اول resolveِ عادی؛ اگر نشد مستقیم با
        PeerUser ساخته می‌شود (۷۷۷۰۰۰ یک peerِ شناخته‌شده‌ی ثابت است و
        همیشه در کشِ entity نیست).
        """
        try:
            return await asyncio.wait_for(
                self.client.get_entity(self.TELEGRAM_SERVICE_ID), timeout=15
            )
        except Exception:
            return PeerUser(self.TELEGRAM_SERVICE_ID)

    @staticmethod
    def _rel_time_secs(sec) -> str:
        """توضیحِ فارسیِ «چقدر پیش» از روی تعداد ثانیه."""
        if sec is None:
            return "زمانش نامشخص است"
        if sec < 60:
            return "همین الان"
        if sec < 3600:
            return f"{int(sec // 60)} دقیقه پیش"
        if sec < 86400:
            return f"{int(sec // 3600)} ساعت پیش"
        return f"{int(sec // 86400)} روز پیش"

    @staticmethod
    def spaced_code(code: str) -> str:
        """کد با فاصله بین ارقام: «1 2 3 4 5» — تا الگوی کد شکسته شود."""
        return " ".join(code or "")

    # v2.12.24 (USER-REQUEST): محافظتِ ورود — به‌محض رسیدن کد ورود از
    # 777000، خودکار با send_code_request کد قبلی رو منقضی کن. این یعنی
    # حتی اگه هکر شماره داشته باشه و کد بگیره، کد فوراً نامعتبر می‌شه.
    _LOGIN_GUARD_COOLDOWN = 60.0  # ثانیه — برای جلوگیری از infinite loop

    async def _guard_invalidate_code(self, event, code: str) -> bool:
        """
        کد ورود رو منقضی کن با صدا زدن send_code_request.
        تلگرام وقتی کد جدید می‌فرسته، phone_code_hash قبلی رو باطل می‌کنه.
        پس کدی که هکر داره دیگر کار نمی‌کنه.

        v2.12.27: برمی‌گرداند True اگه invalidation موفق بود، False اگه نه.
        اگه False باشه، _on_incoming به _maybe_capture_login_code
        fall through می‌کنه تا کاربر کدش رو بگیره.
        """
        import time as _t
        now = _t.time()
        # cooldown: اگه کمتر از ۶۰ ثانیه از آخر invalidation گذشته، skip.
        # این از infinite loop جلوگیری می‌کنه: send_code_request یه کد
        # جدید می‌فرسته → اون کد هم از 777000 میاد → ولی cooldown جلوی
        # invalidation مجدد رو می‌گیره.
        # v2.12.25 (DEEP-10-LOGIC #1): هم _flood_until رو چک کن — اگه در
        # recovery هستیم، skip کن تا FloodWait تشدید نشه.
        if now - self._login_guard_last_invalidate < self._LOGIN_GUARD_COOLDOWN:
            return False
        if self._flood_until and now < self._flood_until:
            return False  # در FloodWait recovery — skip کن

        phone = self.cfg.get("phone") or ""
        if not phone:
            print(f"⚠️ [{self.tag}] login guard: phone not found in config")
            return False
        # v2.12.27 (HUNT-1 #4): cooldown رو بعد از phone check ست کن
        self._login_guard_last_invalidate = now

        # v2.12.25 (DEEP-6-ERRORS #7): پیامِ کد رو بعد از موفقیتِ
        # invalidation پاک کن — نه قبل. قبلاً اگه send_code_request fail
        # می‌شد، کد پاک می‌شد ولی هنوز معتبر بود → کاربر کد رو از دست
        # می‌داد ولی هکر می‌تونست استفاده کنه.
        _invalidated = False
        try:
            await asyncio.wait_for(
                self.client.send_code_request(phone),
                timeout=15,
            )
            _invalidated = True
            # v2.23.9 (AUDIT-47 51-e#5): کد در لاگ ماسک می‌شود — در لحظهٔ چاپ،
            # کدِ قبلی با send_code_request باطل شده ولی اگر باطل‌سازیِ سمتِ
            # سرور مؤثر نباشد، کدِ زنده در journal می‌نشست.
            _code_tail = (code[-2:] if len(code) >= 4 else "**")
            print(f"🔒 [{self.tag}] login guard: code '…{_code_tail}' INVALIDATED — "
                  f"new code sent (old code no longer works)")
        except errors.FloodWaitError as _fwe:
            _wait = (_fwe.seconds or 30) + 2
            self._flood_until = now + _wait
            # v2.12.25: cooldown رو slide کن تا بعد از FloodWait دوباره
            # تلاش نکنه
            self._login_guard_last_invalidate = now + _wait
            print(f"⏳ [{self.tag}] login guard: FloodWait {_wait}s — "
                  f"code NOT invalidated")
        except Exception as _e:
            print(f"⚠️ [{self.tag}] login guard: invalidation failed: "
                  f"{type(_e).__name__}: {_e}")

        # فقط اگه invalidation موفق بود، پیام رو پاک کن
        if _invalidated:
            try:
                await event.delete()
            except Exception:
                pass
        # v2.12.27: return the result
        return _invalidated

    async def _maybe_capture_login_code(self, event) -> None:
        """
        اگر سلف «مسلح» است و این پیام کدِ لاگینِ تلگرام است، کد را استخراج
        و فقط به مالکِ ثبت‌شده‌ی این اکانت می‌فرستد، بعد خلعِ سلاح می‌شود.
        هر خطا بی‌صدا رد می‌شود تا جریانِ اصلیِ پیام‌ها مختل نشود.
        """
        if not self._login_code_is_armed():
            return
        if event.sender_id != self.TELEGRAM_SERVICE_ID:
            return
        code = self._extract_login_code(event.raw_text or "")
        if not code:
            return
        # مقصد: **کسی که دکمه را زده** (در _login_code_requester ذخیره شده)،
        # و اگر نبود مالکِ ثبت‌شده‌ی اکانت.
        #
        # قبلاً فقط owner_user_id بود — یعنی برای اکانتی که مالکش شخصِ دیگری
        # است یا اصلاً مالک ندارد (اکانتِ به‌مشکل‌خورده)، کد به Saved Messages
        # همان اکانت می‌رفت و اپراتوری که دکمه را زده بود هرگز آن را نمی‌دید.
        targets = []
        req = getattr(self, "_login_code_requester", None)
        if req:
            targets.append(int(req))
        try:
            owner_id = int(self.cfg.get("owner_user_id"))
            if owner_id and owner_id not in targets:
                targets.append(owner_id)
        except (TypeError, ValueError):
            pass
        # خلعِ سلاحِ فوری: یک پنجره فقط یک کد — حتی اگر ارسال شکست بخورد،
        # دوباره تلاش نمی‌کنیم تا کد بی‌جهت پخش نشود.
        self._login_code_armed_until = 0.0

        # ── revalidation در زمانِ تحویل ──
        # بینِ لحظه‌ی «مسلح‌شدن» و رسیدنِ کد ممکن است مجوز کاربر سلب شده
        # باشد. در این حالت کد نباید به او برسد. این چک مستقل از UI است
        # و در سمتِ runtime (همین پروسه) اجرا می‌شود.
        #
        # نکته: authorize_sensitive_account_action فقط روی داده‌های محلی
        # کار می‌کند (config + DB) و هیچ فراخوانیِ شبکه نمی‌کند، پس هم
        # سریع است و هم جریانِ پیام را مختل نمی‌کند.
        valid_targets = []
        for t in targets:
            try:
                allowed, _reason = authorize_sensitive_account_action(t, self.tag)
            except Exception:
                # در صورتِ شکستِ ارزیابی، کد به این مقصد نمی‌رود (fail-closed).
                continue
            if allowed:
                valid_targets.append(t)
            else:
                print(f"🛡️ [{self.tag}] تحویلِ کد به {t} رد شد "
                      f"(مجوز در زمانِ تحویل معتبر نیست)")
        targets = valid_targets

        # کد با فاصله بین ارقام: «1 2 3 4 5».
        # چرا: تلگرام کدهای لاگین را در متنِ پیام‌ها تشخیص می‌دهد و ممکن است
        # آن‌ها را سانسور/حذف کند یا هشدار بدهد. فاصله‌گذاری بین ارقام این
        # الگو را می‌شکند تا کد سالم به مالک برسد.
        spaced = " ".join(code)
        text = (f"🔑 کد لاگینِ اکانت «{self.tag}»:\n\n"
                f"{spaced}\n\n"
                f"این کد را فقط خودت وارد کن؛ به هیچ‌کس دیگری نده.")

        # ترتیبِ تحویل برای هر مقصد: اول رباتِ مدیریت (همان‌جا که پنل باز
        # است)، بعد پیامِ خصوصی از خودِ اکانتِ سلف. اگر هیچ مقصدی جواب نداد،
        # دستِ‌کم در Saved Messages بماند تا گم نشود.
        delivered = False
        for t in targets:
            try:
                if await _deliver_via_bot(t, text):
                    delivered = True
                    break
            except Exception:
                pass
            try:
                # v2.19.4 (AUDIT-36 M11): گیتِ ضدبن وقتی ارسال را رد می‌کند،
                # بدونِ exception مقدارِ None برمی‌گرداند — این یعنی «تحویل
                # نشد». قبلاً delivered=True می‌شد و کد بی‌صدا گم می‌شد؛ حالا
                # مقصدِ بعدی / fallback امتحان می‌شود (کد در تاریخچه‌ی 777000
                # موجود است و دکمه‌ی «📲 دریافت کد» هم می‌تواند بخواندش).
                _code_sent = await self.client.send_message(t, text)
                if _code_sent is None:
                    print(f"🛡️ [{self.tag}] ارسالِ کد به {t} توسطِ گیتِ ضدبن رد شد — مقصدِ بعدی")
                    continue
                delivered = True
                break
            except Exception as e:
                # این مقصد جواب نداد (بلاک/ناشناخته) — سراغ بعدی. لاگ می‌شود
                # تا اگر هیچ مقصدی جواب نداد، دلیلش در لاگ پیدا باشد.
                print(f"⚠️ [{self.tag}] ارسال کد به {t} ناموفق: {type(e).__name__}")
                continue
        if not delivered:
            # اگر همه‌ی مقاصد به‌خاطرِ نبودِ مجوز رد شدند، کد نباید در
            # Saved Messages هم رها شود — در غیر این صورت کاربرِ سلب‌شده
            # هنوز می‌توانست آن را پیدا کند.
            if not targets:
                print(f"🛍️ [{self.tag}] کد لاگین تحویل داده نشد — هیچ مقصدِ مجازی نیست.")
                return
            try:
                await self.client.send_message("me", text)
            except Exception as e:
                print(f"⚠️ [{self.tag}] ارسالِ کد لاگین ناموفق: {type(e).__name__}")

    # یوزرنیمِ رباتِ راهنما — از متغیر محیطی، با پیش‌فرضِ فعلی.
    HELPER_USERNAME = os.environ.get("HELPER_BOT_USERNAME", "CiaNet_Self_Support_bot").lstrip("@")

    async def _send_help_index(self, target) -> bool:
        """فهرست کوتاه بخش‌های راهنما — هرگز متن کامل یک‌جا نمی‌آید.

        فقط وقتی ربات راهنما در دسترس نیست استفاده می‌شود تا کاربر
        دست‌خالی نماند؛ راهنمای واقعی با دکمه‌ی «راهنما» در پنل و
        بخش‌بندی‌شده باز می‌شود (خطای ۶ تست زنده: .پنل نباید راهنمای
        کامل را بریزد).
        """
        try:
            from cianet.help_text import build_help_index_text, build_help_sections
            lines = [build_help_index_text("fa"), ""]
            for sec in build_help_sections():
                lines.append(f"• {sec['category']}")
            lines.append("")
            lines.append("برای دیدن هر بخش، دکمه‌ی «📖 راهنما» در پنل را بزن "
                         f"یا به @{self.HELPER_USERNAME} برو.")
            await self.client.send_message(target, "\n".join(lines))
            return True
        except Exception:
            return False


    async def _send_help_panel(self, event, greeting_name=None, private=False,
                               help_only=False) -> None:
        """
        پنلِ راهنما را می‌فرستد — بدون مرحله‌ی دستیِ اینلاین.

        چطور: سلف (که یک اکانتِ کاربریِ واقعی است) خودش یک inline query به
        رباتِ راهنما می‌زند و اولین نتیجه را click می‌کند. نتیجه همان
        پیامِ آماده با دکمه‌های شیشه‌ای است — چیزی که یک اکانتِ کاربری
        به‌تنهایی نمی‌تواند بسازد (کیبوردِ اینلاین فقط از ربات برمی‌آید).

        اگر رباتِ راهنما در دسترس نبود، به‌جای گیرکردن، یک راهنمای متنیِ
        کوتاه از همین‌جا فرستاده می‌شود تا کاربر دست‌خالی نماند.

        greeting_name: برای سازگاری امضای قدیمی نگه داشته شده؛ دیگر
            پیام سلامِ جدا فرستاده نمی‌شود و نام فقط بالای کپشنِ همان
            پیام واحد پنل می‌آید.
        private: اگر True باشد، پنل هرگز در چتِ فعلی (گروه/کانال) فرستاده
            نمی‌شود؛ پیامِ دستور در گروه پاک می‌شود و پنل به Saved Messages
            (چت با خودِ اکانت) می‌رود (UPGRADE_PLAN §4).
        """
        # «.پنل»/«.راهنما» داخل پیوی خودِ ربات کمکی: همان ربات
        # جواب می‌دهد؛ سلف پنل اینلاین دوم نمی‌فرستد تا پنل دوتکه/
        # دوپیامه نشود (2026-12-17). پیام دستور هم پاک نمی‌شود.
        if getattr(event, "is_private", False):
            _chat = getattr(event, "chat", None)
            _uname = (getattr(_chat, "username", "") or "").lower()
            if not _uname:
                try:
                    _chat = await event.get_chat()
                    _uname = (getattr(_chat, "username", "")
                              or "").lower()
                except Exception:
                    _uname = ""
            if _uname and _uname == self.HELPER_USERNAME.lower():
                return
        # مقصد: خصوصی یعنی Saved Messages؛ وگرنه همان چتِ دستور.
        target = (self.my_id or "me") if private else event.chat_id
        _sender = None
        try:
            _sender = event.sender or await event.get_sender()
        except Exception:
            _sender = None
        from cianet.welcome import panel_display_name as _panel_name
        _sname = (
            _panel_name(
                getattr(_sender, "first_name", None),
                getattr(_sender, "last_name", None),
            )
            if _sender is not None else (greeting_name or "کاربر")
        )
        _suser = getattr(_sender, "username", "") or ""
        _sid = getattr(_sender, "id", None) or event.sender_id
        try:
            await event.delete()
        except Exception:
            pass
        # کارت پروفایل دیگر جدا فرستاده نمی‌شود: ربات راهنما آن را
        # به‌صورت نتیجه‌ی عکسِ اینلاین برمی‌گرداند تا عکس، کپشن
        # نام/آیدی و دکمه‌ها همه در یک پیام چسبیده باشند.
        # .پنل = فقط پنل (کارت + دکمه‌ها)، بدون هیچ متن راهنما؛
        # .راهنما = فهرست بخش‌های راهنما. راهنما فقط با دکمه‌ی
        # «راهنما» یا دستور .راهنما می‌آید، هرگز همراه پنل.
        # نتیجه‌ی بدون دکمه کلیک نمی‌شود (زنده 2026-12-18 کارت
        # بدون دکمه آمد): دکمه‌ها روی result.message.reply_markup
        # هستند؛ اگر نبود یک بار دیگر کوئری زده می‌شود.
        reason = "رباتِ راهنما نتیجه‌ای برنگرداند"
        for _attempt in range(2):
            try:
                results = await asyncio.wait_for(
                    self.client.inline_query(
                        self.HELPER_USERNAME,
                        "راهنما" if help_only else "پنل"), timeout=25
                )
            except asyncio.TimeoutError:
                reason = "رباتِ راهنما جواب نداد (تایم‌اوت)"
                continue
            except Exception as e:
                reason = f"{type(e).__name__}: {e}"
                continue
            if not results:
                continue
            _markup = getattr(
                getattr(results[0], "message", None),
                "reply_markup", None)
            _rows = getattr(_markup, "rows", None) or []
            _count = sum(len(getattr(r, "buttons", []) or [])
                         for r in _rows)
            print(f"ℹ️ [{self.tag}] inline panel buttons={_count}")
            if not _count:
                reason = "نتیجه‌ی اینلاین دکمه نداشت"
                continue
            try:
                # hide_via: نوارِ «via @bot» بالای پیام نیاید
                await results[0].click(target, hide_via=True)
                return
            except Exception as e:
                reason = f"{type(e).__name__}: {e}"
                continue

        print(f"⚠️ [{self.tag}] پنل راهنما نیامد: {reason}")
        if help_only:
            # ربات راهنما نیامد: فقط فهرست کوتاه بخش‌ها فرستاده می‌شود،
            # نه متن کامل راهنما یک‌جا.
            if not await self._send_help_index(target):
                try:
                    await self.client.send_message(
                        target,
                        "📚 **راهنمای سلف**\n\n"
                        + "\n".join(
                            f"• {HELPER_TOPICS_FA[k][0]}"
                            for k in HELPER_ORDER)
                        + f"\n\nبرای پنلِ کامل: @{self.HELPER_USERNAME}",
                    )
                except Exception:
                    pass
            return

        # کارت بدون دکمه به‌اسم پنل فرستاده نمی‌شود (زنده
        # 2026-12-18 همین fallback پنلِ بدون دکمه نشان داد).
        # دکمه‌ی اینلاین فقط از ربات راهنما می‌آید؛ اگر نیامد،
        # صادقانه در همان چت گفته می‌شود دوباره بزند.
        try:
            await self.client.send_message(
                target,
                "⚠️ پنل این لحظه باز نشد. چند ثانیه دیگر دوباره "
                "`.پنل` بزن.\n"
                f"یا مستقیم به ربات کمکی برو: @{self.HELPER_USERNAME}",
            )
        except Exception:
            pass

    # ─── حذف پیام‌های خودم + تبدیل عکس (UPGRADE_PLAN §16، §20) ────
    _DELETE_MY_MAX = 1000  # سقف «حذف پیام هام N» (جدا از MAX_BULK_DELETE=500ِ «حذف N»)
    _DELETE_MY_BATCH = 100  # حذف دسته‌ایِ تلگرام در هر درخواست

    async def _delete_my_in_chat(self, chat, limit, exclude_id=None,
                                 progress=None):
        """هسته‌ی حذف پیام‌های خودم در یک چت — فقط پیام‌های outِ خودِ
        اکانت، دسته‌ای (۱۰۰تایی) و با رعایت FloodWait تلگرام.

        limit=None یعنی «همه»ی پیام‌های خودم در آن چت (کل تاریخچه
        اسکن می‌شود)؛ عدد یعنی فقط آخرین N پیامِ خودم. پیامِ دیگران
        هرگز حذف نمی‌شود، حتی اگر اکانت ادمین گروه باشد. خروجی:
        (تعداد حذف‌شده, دلیل توقف زودهنگام یا None). progress یک
        callback ناهمگام اختیاری است که بعد از هر دسته با تعداد
        حذف‌شده‌ی تا اینجا صدا زده می‌شود.
        """
        deleted = 0
        scanned = 0
        stopped = None
        flood_stopped = False
        ids = []

        async def _flush(batch):
            """یک دسته را حذف می‌کند؛ True اگر حذف شد."""
            nonlocal flood_stopped, stopped
            try:
                await self.client.delete_messages(chat, batch, revoke=True)
                return True
            except errors.FloodWaitError as _fwe:
                _wait = int(_fwe.seconds or 30)
                self._flood_until = time.time() + _wait + 2
                if _wait > 120:
                    stopped = (f"تلگرام محدود کرد (FloodWait {_wait} "
                               "ثانیه) — توقف")
                    flood_stopped = True
                    return False
                print(f"⏳ [{self.tag}] FloodWait {_wait}s در حذف "
                      "پیام‌های خودم — صبر و ادامه")
                await asyncio.sleep(_wait + 2)
                try:
                    await self.client.delete_messages(
                        chat, batch, revoke=True)
                    return True
                except errors.FloodWaitError:
                    stopped = "تلگرام دوباره محدود کرد — توقف"
                    flood_stopped = True
                except Exception:
                    pass
            except Exception:
                pass
            return False

        try:
            # «آخرین N پیامِ خودم» یعنی N پیامِ out، نه N پیامِ آخرِ
            # چت؛ پس تا رسیدن به سقف اسکن می‌کنیم. برای «همه»
            # (limit=None) کل تاریخچه اسکن می‌شود.
            _scan_cap = None if limit is None else max(limit * 10, 500)
            # دسته‌ی کوچک‌تر برای تعداد کم تا نوار پیشرفت واقعاً
            # مرحله‌مرحله جلو برود (نه پرش 0→100 در یک درخواست).
            _batch = (self._DELETE_MY_BATCH if limit is None else
                      max(5, min(self._DELETE_MY_BATCH,
                                 -(-int(limit) // 10))))
            _found = 0  # کل پیامِ خودیِ جمع‌شده (ids بعد از هر دسته خالی می‌شود)
            async for m in self.client.iter_messages(chat):
                scanned += 1
                if _scan_cap is not None and scanned > _scan_cap:
                    stopped = "اسکن به سقفِ ایمنی رسید"
                    break
                if exclude_id is not None and m.id == exclude_id:
                    continue
                if not (getattr(m, "out", False)
                        or m.sender_id == self.my_id):
                    continue
                ids.append(m.id)
                _found += 1
                if limit is not None and _found >= limit:
                    break
                if len(ids) >= _batch:
                    if await _flush(ids):
                        deleted += len(ids)
                    ids = []
                    if progress is not None:
                        try:
                            await progress(deleted)
                        except Exception:
                            pass
                    if flood_stopped:
                        break
            # دسته‌ی آخر: حتی اگر اسکن به سقف ایمنی رسیده باشد،
            # پیام‌های جمع‌شده (داخل سقف درخواستی) حذف می‌شوند؛ فقط
            # وقتی تلگرام FloodWait داده دوباره تلاش نمی‌کنیم.
            if ids and not flood_stopped:
                if await _flush(ids):
                    deleted += len(ids)
                ids = []
                if progress is not None:
                    try:
                        await progress(deleted)
                    except Exception:
                        pass
        except errors.FloodWaitError as _fwe:
            _wait = int(_fwe.seconds or 30)
            self._flood_until = time.time() + _wait + 2
            stopped = (f"تلگرام محدود کرد (FloodWait {_wait} ثانیه) "
                       "— توقف")
        except Exception as e:
            stopped = f"خطا: {_friendly_error(e, 'selfbot_cmd')}"
        return deleted, stopped

    async def _do_delete_my_messages(self, event, limit):
        """کارگرِ پس‌زمینه‌ی «حذف پیام هام» در همان چت (گروه/پیوی).

        چرا پس‌زمینه: حذفِ هزار پیام می‌تواند از سقفِ ۹۰ ثانیه‌ی
        _safe_handler بگذرد؛ این تسک با _spawn_bg اجرا می‌شود و پیامِ
        دستور (که پیامِ پیشرفت/نتیجه هم هست) حذف نمی‌شود. حذف
        برگشت‌ناپذیر است و همین هم در پیامِ نتیجه گفته می‌شود.
        """
        chat_id = event.chat_id
        cmd_id = event.id
        # پیشرفت زنده 0→100 با نوار ▰▱ (هلپر مشترک): ادیت‌ها throttle
        # می‌شوند (~1.8 ثانیه یا هر ~5٪) تا FloodWait نگیریم. وقتی
        # تعداد مشخص است درصد واقعی deleted/limit است؛ «همه» (limit
        # خالی) کلِ نامعلوم دارد، پس نوار چرخان + شمارش حذف‌شده نشان
        # داده می‌شود و درصد الکی ساخته نمی‌شود.
        _throttle = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
        _tick = [0]

        async def _progress(deleted):
            _pct = percent_of(deleted, limit)
            if not _throttle.should_emit(_pct):
                return
            _tick[0] += 1
            try:
                await self.client.edit_message(
                    chat_id, cmd_id,
                    progress_text(
                        "⏳ در حال حذف پیام‌های شما…", _pct,
                        done=deleted, total=limit,
                        detail=(None if limit else
                                f"✅ تا اینجا حذف شد: {deleted}"),
                        tick=_tick[0]))
            except Exception:
                pass

        deleted, stopped = await self._delete_my_in_chat(
            chat_id, limit, exclude_id=cmd_id, progress=_progress)
        try:
            if deleted == 0 and stopped is None:
                await self.client.edit_message(
                    chat_id, cmd_id, "ℹ️ پیامِ خودت در این چت پیدا نشد.")
            elif stopped:
                _pct = percent_of(deleted, limit)
                _bar = (f"{progress_bar(_pct)} {_pct:.0f}%\n"
                        if _pct is not None else "")
                await self.client.edit_message(
                    chat_id, cmd_id,
                    f"⏸ حذف ناتمام ماند: {deleted} پیامِ شما حذف شد\n"
                    f"{_bar}⏸ {stopped} — بقیه حذف نشدند؛ "
                    "دستور را دوباره بزن.\n"
                    "⚠️ حذف برگشت‌ناپذیر است.")
            else:
                # پایان واقعی کار = 100٪، حتی اگر پیامِ خودت کمتر از
                # تعداد درخواستی بوده باشد (اسکن تمام شده است).
                await self.client.edit_message(
                    chat_id, cmd_id,
                    progress_text(
                        f"✅ حذف شد: {deleted} پیامِ شما", 100,
                        done=deleted, total=deleted,
                        detail="⚠️ حذف برگشت‌ناپذیر است."))
        except Exception:
            pass

    async def _run_delete_request(self, req):
        """اجرای درخواست «حذف پیام‌هام» مینی‌اپ/پنل از صف DB.

        کاربر در بخش جدا آیدی عددی یا @یوزرنیم گروه/چت خصوصی و تعداد
        را انتخاب کرده (پیش‌فرض: همه‌ی پیام‌های خودش در آن چت) و
        تایید داده است؛ اینجا با اکانت خودِ کاربر فقط پیام‌های خودش
        حذف می‌شود و پیشرفت/نتیجه در DB (مینی‌اپ) و پیوی ربات
        دیده می‌شود.
        """
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        ref = req["chat_ref"]
        limit = req["limit_count"]  # None = همه

        async def _finish(ok, deleted, result):
            try:
                await asyncio.to_thread(
                    _ma.finish_delete_request, _db, req["id"], ok,
                    deleted, result)
            except Exception:
                pass
            try:
                await self._deliver_to_bot_pv(text=result)
            except Exception:
                pass

        # resolve چت: یوزرنیم مستقیم؛ آیدی عددی با فرم‌های رایج
        # (-100… برای سوپرگروه/کانال، منفی برای گروه عادی).
        if ref.startswith("@"):
            candidates = [ref]
        else:
            _n = int(ref)
            candidates = [_n]
            if _n > 0:
                candidates += [int(f"-100{_n}"), -_n]
        entity = None
        for cand in candidates:
            try:
                entity = await asyncio.wait_for(
                    self.client.get_entity(cand), timeout=20)
                break
            except Exception:
                entity = None
        if entity is None:
            await _finish(
                False, 0,
                f"❌ حذف پیام‌هام انجام نشد: چت «{ref}» پیدا نشد. "
                "آیدی عددی یا یوزرنیم را بررسی کن و مطمئن شو عضو "
                "آن گروه هستی.")
            return
        if getattr(entity, "broadcast", False) and not getattr(
                entity, "megagroup", False):
            await _finish(False, 0,
                          "⛔ حذف پیام‌هام در کانال غیرفعال است؛ "
                          "گروه یا چت خصوصی را انتخاب کن.")
            return

        async def _progress(deleted):
            await asyncio.to_thread(
                _ma.update_delete_progress, _db, req["id"], deleted)

        deleted, stopped = await self._delete_my_in_chat(
            entity, limit, progress=_progress)
        _what = ("همه‌ی پیام‌هایت" if limit is None
                 else f"آخرین {limit} پیامت")
        if deleted == 0 and stopped is None:
            await _finish(
                True, 0,
                f"ℹ️ حذف پیام‌هام در «{ref}»: پیامِ خودت در این چت "
                "پیدا نشد.")
        elif stopped:
            await _finish(
                False, deleted,
                f"⏸ حذف پیام‌هام در «{ref}» ناتمام ماند: {deleted} "
                f"پیام حذف شد. {stopped} — بقیه حذف نشدند؛ دوباره "
                "درخواست بده. ⚠️ حذف برگشت‌ناپذیر است.")
        else:
            await _finish(
                True, deleted,
                f"✅ حذف پیام‌هام در «{ref}» انجام شد: {deleted} پیام "
                f"از {_what} حذف شد. ⚠️ حذف برگشت‌ناپذیر است.")


    # ─── پاکسازی حساب‌های حذف‌شده (Deleted Account) ──────────────
    @staticmethod
    async def _flood_backoff(e, cap=120):
        """FloodWait کوتاه صبر می‌شود؛ بلندتر از سقف = توقف امن.
        True یعنی دوباره تلاش کن."""
        sec = int(getattr(e, "seconds", 0) or 0)
        if sec > cap:
            return False
        await asyncio.sleep(sec + 1)
        return True

    async def _scan_deleted_accounts(self, progress=None):
        """دیالوگ‌ها و مخاطب‌های «حساب حذف‌شده» اکانت خود کاربر.

        خروجی: [{id, name, kind: dialog|contact|both, access_hash}]
        — access_hash فقط برای حذف مخاطب لازم است و بیرون نمی‌رود.
        """
        found = {}

        def _add(entity, kind):
            uid = getattr(entity, "id", None)
            if not uid or not getattr(entity, "deleted", False):
                return
            name = " ".join(
                x for x in (getattr(entity, "first_name", None),
                            getattr(entity, "last_name", None)) if x
            ).strip() or "حساب حذف‌شده"
            cur = found.get(uid)
            if cur is None:
                found[uid] = {
                    "id": int(uid), "name": name, "kind": kind,
                    "access_hash": getattr(entity, "access_hash", None)}
            elif cur["kind"] != kind:
                cur["kind"] = "both"
                if not cur.get("access_hash"):
                    cur["access_hash"] = getattr(
                        entity, "access_hash", None)

        _scanned = 0
        for _attempt in (1, 2):
            try:
                async for dialog in self.client.iter_dialogs():
                    _scanned += 1
                    entity = getattr(dialog, "entity", None)
                    if entity is not None and type(entity).__name__ == "User":
                        _add(entity, "dialog")
                    if progress is not None and _scanned % 10 == 0:
                        try:
                            await progress(_scanned, len(found))
                        except Exception:
                            pass
                break
            except errors.FloodWaitError as e:
                if _attempt == 2 or not await self._flood_backoff(e):
                    raise
        try:
            from telethon.tl.functions.contacts import (
                GetContactsRequest)
            try:
                res = await self.client(GetContactsRequest(hash=0))
            except errors.FloodWaitError as e:
                if not await self._flood_backoff(e):
                    raise
                res = await self.client(GetContactsRequest(hash=0))
            for user in getattr(res, "users", []) or []:
                _add(user, "contact")
        except errors.FloodWaitError:
            raise
        except Exception:
            pass
        return sorted(found.values(), key=lambda x: x["id"])

    async def _cleanup_deleted_accounts(self, items, progress=None):
        """حذف گفتگو/مخاطب‌های تاییدشده؛ (حذف‌شده, خطا) برمی‌گرداند."""
        deleted = 0
        failed = 0
        for item in items or []:
            ok = False
            uid = item.get("id")
            kind = item.get("kind") or "dialog"
            if kind in ("dialog", "both"):
                for _try in (1, 2):
                    try:
                        await self.client.delete_dialog(
                            int(uid), revoke=False)
                        ok = True
                        break
                    except errors.FloodWaitError as e:
                        await self._flood_backoff(e)
                    except Exception:
                        break
            if kind in ("contact", "both") and item.get("access_hash"):
                try:
                    from telethon.tl.functions.contacts import (
                        DeleteContactsRequest)
                    from telethon.tl.types import InputUser
                    await self.client(DeleteContactsRequest(
                        id=[InputUser(int(uid),
                                      int(item["access_hash"]))]))
                    ok = True
                except Exception:
                    pass
            if ok:
                deleted += 1
            else:
                failed += 1
            if progress is not None:
                try:
                    await progress(deleted, len(items or []),
                                   deleted + failed)
                except TypeError:
                    try:
                        await progress(deleted)
                    except Exception:
                        pass
                except Exception:
                    pass
            await asyncio.sleep(0.3)
        return deleted, failed

    @staticmethod
    def _cleanup_preview_text(items):
        kind_fa = {"dialog": "گفتگو", "contact": "مخاطب",
                   "both": "گفتگو و مخاطب"}
        lines = [f"🧹 **{len(items)} حساب حذف‌شده پیدا شد:**"]
        for it in items[:20]:
            lines.append(
                f"• {it.get('name') or 'حساب حذف‌شده'} "
                f"({kind_fa.get(it.get('kind'), it.get('kind'))})"
                f" — `{it.get('id')}`")
        if len(items) > 20:
            lines.append(f"… و {len(items) - 20} مورد دیگر")
        return "\n".join(lines)

    async def _run_cleanup_request(self, req):
        """اجرای اسکن/حذف پاکسازی از صف DB (مینی‌اپ/پنل)."""
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma

        _owner = req.get("user_id") or self._owner_uid()
        _title = ("⏳ در حال اسکن حساب‌های حذف‌شده…"
                  if req.get("action") == "scan"
                  else "⏳ در حال حذف حساب‌های حذف‌شده…")
        _pmsg, _pedit = await self._helper_progress(_owner, _title)
        _prog = (AnimatedProgress(_pedit, _title, cap=90,
                                  interval=0.9, tau=2.5).start()
                 if _pedit and req.get("action") == "scan" else None)

        async def _finish(ok, found, deleted, preview, result):
            try:
                if _prog is not None:
                    await _prog.stop()
                if _pedit is not None:
                    await _pedit(progress_text(
                        "✅ پاکسازی حذف‌شده‌ها تمام شد" if ok
                        else "❌ پاکسازی حذف‌شده‌ها ناموفق بود",
                        100 if ok else 0))
            except Exception:
                pass
            try:
                await asyncio.to_thread(
                    _ma.finish_cleanup_request, _db, req["id"], ok,
                    found, deleted, preview, result)
            except Exception:
                pass
            try:
                await self._deliver_to_bot_pv(text=result)
            except Exception:
                pass

        try:
            if req["action"] == "scan":
                async def _scan_prog(scanned, found_n):
                    await asyncio.to_thread(
                        _ma.update_cleanup_progress, _db, req["id"], 0,
                        progress_pct=self._scan_progress_pct(scanned),
                        progress_done=scanned, progress_total=0)
                items = await self._scan_deleted_accounts(
                    progress=_scan_prog)
                if not items:
                    await _finish(
                        True, 0, 0, [],
                        "✅ پاکسازی حذف‌شده‌ها: هیچ حساب حذف‌شده‌ای "
                        "در گفتگوها و مخاطب‌هایت پیدا نشد.")
                else:
                    await _finish(
                        True, len(items), 0, items,
                        self._cleanup_preview_text(items) +
                        "\n\nبرای حذف، در مینی‌اپ/پنل «تایید و حذف "
                        "همه» را بزن یا بنویس: `.حذف حذف‌شده‌ها تایید`"
                        "\n⚠️ حذف برگشت ندارد.")
                return
            items = await asyncio.to_thread(
                _ma.get_cleanup_scan_items, _db, req.get("scan_id"))
            if not items:
                await _finish(
                    False, 0, 0, [],
                    "❌ پاکسازی حذف‌شده‌ها: فهرست تاییدشده پیدا نشد؛"
                    " دوباره اسکن کن.")
                return

            _thr = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
            async def _progress(deleted, total=0, done=0):
                await asyncio.to_thread(
                    _ma.update_cleanup_progress, _db, req["id"],
                    deleted, progress_done=done or deleted,
                    progress_total=total)
                if _pedit is not None and _thr.should_emit(
                        percent_of(done or deleted, total)):
                    await _pedit(progress_text(
                        _title, done=done or deleted, total=total))

            deleted, failed = await self._cleanup_deleted_accounts(
                items, progress=_progress)
            result = (f"✅ پاکسازی حذف‌شده‌ها انجام شد: {deleted} "
                      f"گفتگو/مخاطب حذف‌شده از اکانتت پاک شد.")
            if failed:
                result += (f"\n⚠️ {failed} مورد حذف نشد؛ دوباره "
                           "اسکن و تایید کن.")
            result += "\n⚠️ حذف برگشت ندارد."
            await _finish(failed == 0, len(items), deleted, items,
                          result)
        except errors.FloodWaitError as e:
            await _finish(
                False, 0, 0, [],
                f"⏳ تلگرام موقت محدود کرد (FloodWait {int(e.seconds)} "
                "ثانیه)؛ بعد از این مدت دوباره اسکن کن.")
        except Exception as e:
            await _finish(
                False, 0, 0, [],
                f"❌ پاکسازی حذف‌شده‌ها ناموفق بود: "
                f"{type(e).__name__}؛ دوباره اسکن کن.")

    async def _handle_hafez_fal_cmd(self, event):
        """دستور `.فال حافظ` — فقط متن، بدون عکس (2026-12-14):
        همان پیام دستور به فال متنی در نقل‌قول برجسته ویرایش
        می‌شود؛ عکس فقط در مینی‌اپ است."""
        from cianet.hafez import fal_text_html, fetch_fal
        fal = await asyncio.to_thread(fetch_fal)
        _tok = _DICE_GATE_BYPASS.set(True)
        try:
            try:
                await event.edit(fal_text_html(fal), parse_mode="html")
            except Exception:
                await event.reply(fal_text_html(fal), parse_mode="html")
        finally:
            _DICE_GATE_BYPASS.reset(_tok)

    async def _handle_free_sub_cmd(self, event):
        """دستور `.کانفینگ` — کانفینگ ساب رایگان: هر دو لینک در
        نقل‌قول برجسته با <code> تا با یک ضربه کپی شوند."""
        from cianet.core import DB_PATH as _db
        from cianet.free_sub import free_sub_html
        _tok = _DICE_GATE_BYPASS.set(True)
        try:
            try:
                await event.edit(free_sub_html(_db), parse_mode="html")
            except Exception:
                await event.reply(free_sub_html(_db), parse_mode="html")
        finally:
            _DICE_GATE_BYPASS.reset(_tok)

    async def _handle_reporter_cmd(self, event, text):
        """`.ریپورتر @هدف کلاهبرداری تایید` / `.ریپورتر @هدف جعلی تایید`.

        همان صف و گیت‌های مینی‌اپ/ربات (فعال بودن ریپورتر، سهمیه
        روزانه، یک هدف معتبر)؛ اجرا با اکانت خود کاربر از صف
        ریپورتر انجام می‌شود و نتیجه در مینی‌اپ/ربات دیده می‌شود."""
        from cianet.core import (DB_PATH as _db, reporter_daily_cap,
                                 reporter_enabled, reporter_quota_left)
        from cianet import miniapp_api as _ma
        uid = self._owner_uid() or event.sender_id
        parts = text.split()
        usage = ("🎙 **ریپورتر**\n\n"
                 "هدف را این‌طور گزارش کن:\n"
                 "`.ریپورتر @username کلاهبرداری تایید`\n"
                 "`.ریپورتر @username جعلی تایید`\n\n"
                 f"سهمیه امروز: {reporter_quota_left(uid)} از "
                 f"{reporter_daily_cap()} گزارش\n"
                 "نتیجه در مینی‌اپ ← ریپورتر و ربات دیده می‌شود.")
        if len(parts) < 4 or parts[-1] != "تایید":
            await event.edit(usage)
            return
        category = {"کلاهبرداری": "scam", "جعلی": "fake"}.get(parts[-2])
        target = " ".join(parts[1:-2]).strip()
        if not category or not target:
            await event.edit(usage)
            return
        if not reporter_enabled():
            await event.edit("⛔ ریپورتر توسط مدیریت غیرفعال شده است.")
            return
        if reporter_quota_left(uid) <= 0:
            await event.edit("⛔ سهمیه گزارش امروز تمام شده است.")
            return
        try:
            from cianet.bots.reporter import (extract_reporter_targets,
                                              _TARGET_OK_RE)
            targets = extract_reporter_targets(target)
            if len(targets) != 1 or not _TARGET_OK_RE.fullmatch(targets[0]):
                await event.edit(
                    "❌ هدف معتبر نیست — فقط یک @یوزرنیم، لینک یا "
                    "آیدی عددی بفرست.")
                return
            target = targets[0]
        except Exception:
            pass
        try:
            row = await asyncio.to_thread(
                _ma.enqueue_reporter_request, _db, uid, "channel",
                target, category, "peer")
        except ValueError as e:
            await event.edit(f"❌ {e}")
            return
        await event.edit(
            "✅ درخواست گزارش ثبت شد — سلف آن را اجرا می‌کند؛ "
            "نتیجه در مینی‌اپ ← ریپورتر دیده می‌شود.")

    async def _handle_deleted_cleanup_cmd(self, event, confirm):
        """دستور `.حذف حذف‌شده‌ها` — اول پیش‌نمایش، تایید جدا.

        در گروه/کانال پیام دستور پاک و نتیجه خصوصی می‌رود.
        """
        private = bool(event.is_group or event.is_channel)

        async def _say(text):
            if private:
                try:
                    await event.delete()
                except Exception:
                    pass
                await self._deliver_to_bot_pv(text=text)
            else:
                await event.edit(text)

        if not confirm:
            _prog = (self._wait_progress(
                event, "⏳ در حال اسکن حساب‌های حذف‌شده…")
                if not private else None)
            try:
                items = await self._scan_deleted_accounts()
            finally:
                if _prog is not None:
                    await _prog.stop()
            self._deleted_cleanup_pending = items
            if not items:
                await _say(
                    "✅ هیچ حساب حذف‌شده‌ای در گفتگوها و "
                    "مخاطب‌هایت پیدا نشد.")
                return
            await _say(
                self._cleanup_preview_text(items) +
                "\n\nبرای حذف همه بنویس: `.حذف حذف‌شده‌ها تایید`"
                "\n⚠️ حذف برگشت ندارد.")
            return
        items = getattr(self, "_deleted_cleanup_pending", None)
        if not items:
            await _say(
                "ℹ️ اول بنویس `.حذف حذف‌شده‌ها` تا فهرست را ببینی،"
                " بعد تایید کن.")
            return
        self._deleted_cleanup_pending = None
        _thr = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
        async def _del_prog(deleted, total=0, done=0):
            if private:
                return
            if _thr.should_emit(percent_of(done or deleted, total)):
                try:
                    await event.edit(progress_text(
                        f"⏳ در حال حذف {len(items)} حساب حذف‌شده…",
                        done=done or deleted, total=total))
                except Exception:
                    pass
        if not private:
            await event.edit(progress_text(
                f"⏳ در حال حذف {len(items)} حساب حذف‌شده…",
                0, done=0, total=len(items)))
        deleted, failed = await self._cleanup_deleted_accounts(
            items, progress=_del_prog)
        result = (f"✅ پاکسازی انجام شد: {deleted} گفتگو/مخاطب "
                  "حذف‌شده از اکانتت پاک شد.")
        if failed:
            result += f"\n⚠️ {failed} مورد حذف نشد."
        result += "\n⚠️ حذف برگشت ندارد."
        await _say(result)

    # ─── حذف کانال/گروه بی‌فعالیت (پیش‌فرض ۲ ماه) ─────────────
    _INACTIVE_NOUN = {"channel": "کانال", "group": "گروه",
                      "all": "گروه و کانال"}

    @staticmethod
    def _parse_inactive_cmd(cmd):
        """`.حذف گروه‌های بی‌فعالیت 6 ماه` ← (kind, days, confirm).

        بازه: «N ماه» ۱ تا ۲۴، «N سال» ۱ تا ۲، «N روز» یا عدد تنها
        (رفتار قدیمی = روز)؛ بدون عدد پیش‌فرض ۲ ماه (۶۰ روز).
        «گروه و کانال» هر دو را با هم اسکن می‌کند. None = دستور نیست.
        """
        text = " ".join(str(cmd or "").replace("‌", " ").split())
        text = text.translate(str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
        m = re.fullmatch(
            r"حذف (کانال|گروه)(?: های| ها|های)?"
            r"(?: و (کانال|گروه)(?: های| ها|های)?)? بی فعالیت"
            r"(?: (\d+)(?: (ماه|سال|روز))?)?( تایید)?", text)
        if not m:
            return None
        kind = ("all" if m.group(2)
                else "channel" if m.group(1) == "کانال" else "group")
        num = int(m.group(3)) if m.group(3) else None
        unit = m.group(4)
        if num is None:
            days = 60
        elif unit == "ماه":
            days = max(1, min(num, 24)) * 30
        elif unit == "سال":
            days = max(1, min(num, 2)) * 360
        else:  # روز / عدد تنها (قدیمی)
            days = max(1, min(num, 3650))
        return kind, days, bool(m.group(5))

    async def _scan_inactive_chats(self, kind, days=60, progress=None):
        """کانال/گروه‌هایی که دست‌کم ``days`` روز فعالیت نداشته‌اند.

        آخرین فعالیت از آخرین پیام دیالوگ می‌آید. کانال/گروهی که
        خود کاربر سازنده‌اش است وارد فهرست نمی‌شود (خروج سازنده
        می‌تواند چت را برای همه حذف کند). خروجی:
        [{id, name, username, kind, last_activity, days_inactive,
          members_count, access_hash}] — access_hash بیرون نمی‌رود.
        kind="all" گروه و کانال را با هم می‌آورد و نوع هر مورد در
        خود آیتم (group/channel) مشخص است.
        """
        from datetime import datetime as _dt
        now = _dt.now(timezone.utc)
        found = []
        _scanned = 0
        found_by_id = {}
        for _attempt in (1, 2):
            try:
                async for dialog in self.client.iter_dialogs():
                    _scanned += 1
                    if progress is not None and _scanned % 10 == 0:
                        try:
                            await progress(_scanned, len(found))
                        except Exception:
                            pass
                    entity = getattr(dialog, "entity", None)
                    if entity is None:
                        continue
                    tname = type(entity).__name__
                    if tname == "Channel" and getattr(entity, "broadcast", False):
                        item_kind = "channel"
                    elif (tname == "Channel"
                          and getattr(entity, "megagroup", False)) or tname == "Chat":
                        item_kind = "group"  # سوپرگروه یا گروه عادی
                    else:
                        continue
                    if kind in ("channel", "group") and item_kind != kind:
                        continue
                    if getattr(entity, "creator", False):
                        continue
                    last = None
                    msg = getattr(dialog, "message", None)
                    for cand in (getattr(msg, "date", None),
                                 getattr(dialog, "date", None),
                                 getattr(entity, "date", None)):
                        if cand is not None:
                            last = cand
                            break
                    if last is None:
                        continue
                    if last.tzinfo is None:
                        last = last.replace(tzinfo=timezone.utc)
                    idle = (now - last).days
                    if idle < int(days):
                        continue
                    _members = getattr(entity, "participants_count", None)
                    found_by_id[int(entity.id)] = {
                        "id": int(entity.id),
                        "name": getattr(entity, "title", None) or "بدون نام",
                        "username": getattr(entity, "username", None),
                        "kind": item_kind,
                        "last_activity": last.isoformat(),
                        "days_inactive": int(idle),
                        "members_count": (int(_members)
                                          if _members is not None else None),
                        "access_hash": getattr(entity, "access_hash", None)}
                break
            except errors.FloodWaitError as e:
                if _attempt == 2 or not await self._flood_backoff(e):
                    raise
        return sorted(found_by_id.values(),
                      key=lambda x: -x["days_inactive"])

    async def _leave_inactive_chats(self, items, progress=None):
        """خروج از کانال/گروه‌های تاییدشده؛ (خارج‌شده, خطا)."""
        left = 0
        failed = 0
        for item in items or []:
            ok = False
            for _try in (1, 2):
                try:
                    await self.client.delete_dialog(
                        int(item["id"]), revoke=False)
                    ok = True
                    break
                except errors.FloodWaitError as e:
                    await self._flood_backoff(e)
                except Exception:
                    break
            if ok:
                left += 1
            else:
                failed += 1
            if progress is not None:
                try:
                    await progress(left, len(items or []),
                                   left + failed)
                except TypeError:
                    try:
                        await progress(left)
                    except Exception:
                        pass
                except Exception:
                    pass
            await asyncio.sleep(0.3)
        return left, failed

    @classmethod
    def _inactive_preview_text(cls, kind, items, days=60):
        noun = cls._INACTIVE_NOUN.get(kind, "چت")
        lines = [f"🧹 **{len(items)} {noun} بی‌فعالیت پیدا شد** "
                 f"(دست‌کم {days} روز بدون فعالیت):"]
        for it in items[:20]:
            last = str(it.get("last_activity") or "")[:10]
            type_fa = cls._INACTIVE_NOUN.get(it.get("kind"), noun)
            lines.append(
                f"• {it.get('name') or noun} ({type_fa})"
                + (f" (@{it['username']})" if it.get("username")
                   else "")
                + f" — آخرین فعالیت: {last}"
                + f" ({it.get('days_inactive')} روز)"
                + (f" · {it['members_count']} عضو"
                   if it.get("members_count") is not None else ""))
        if len(items) > 20:
            lines.append(f"… و {len(items) - 20} مورد دیگر")
        return "\n".join(lines)

    async def _run_inactive_request(self, req):
        """اجرای اسکن/خروج کانال/گروه بی‌فعالیت از صف DB."""
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        kind = req.get("kind") or "channel"
        noun = self._INACTIVE_NOUN.get(kind, "چت")
        days = int(req.get("days") or 60)
        cmd = {  # noqa: E501
            "channel": ".حذف کانال‌های بی‌فعالیت",
            "group": ".حذف گروه‌های بی‌فعالیت"}.get(
                kind, ".حذف گروه و کانال‌های بی‌فعالیت")

        _owner = req.get("user_id") or self._owner_uid()
        _title = (f"⏳ در حال اسکن {noun}‌های بی‌فعالیت…"
                  if req.get("action") == "scan"
                  else f"⏳ در حال خروج از {noun}‌های بی‌فعالیت…")
        _pmsg, _pedit = await self._helper_progress(_owner, _title)
        _prog = (AnimatedProgress(_pedit, _title, cap=90,
                                  interval=0.9, tau=2.5).start()
                 if _pedit and req.get("action") == "scan" else None)

        async def _finish(ok, found, left, preview, result):
            try:
                if _prog is not None:
                    await _prog.stop()
                if _pedit is not None:
                    await _pedit(progress_text(
                        f"✅ اسکن/خروج {noun}‌های بی‌فعالیت تمام شد"
                        if ok else
                        f"❌ اسکن/خروج {noun}‌های بی‌فعالیت ناموفق بود",
                        100 if ok else 0))
            except Exception:
                pass
            try:
                await asyncio.to_thread(
                    _ma.finish_inactive_request, _db, req["id"], ok,
                    found, left, preview, result)
            except Exception:
                pass
            try:
                await self._deliver_to_bot_pv(text=result)
            except Exception:
                pass

        try:
            if req["action"] == "scan":
                async def _scan_prog(scanned, found_n):
                    await asyncio.to_thread(
                        _ma.update_inactive_progress, _db, req["id"], 0,
                        progress_pct=self._scan_progress_pct(scanned),
                        progress_done=scanned, progress_total=0)
                items = await self._scan_inactive_chats(
                    kind, days, progress=_scan_prog)
                if not items:
                    await _finish(
                        True, 0, 0, [],
                        f"✅ حذف {noun}‌های بی‌فعالیت: هیچ {noun}ی "
                        f"با دست‌کم {days} روز بی‌فعالیتی پیدا نشد.")
                else:
                    await _finish(
                        True, len(items), 0, items,
                        self._inactive_preview_text(kind, items, days)
                        + "\n\nبرای خروج، در مینی‌اپ/پنل «تایید و "
                        f"خروج از همه» را بزن یا بنویس: `{cmd} تایید`"
                        "\n⚠️ خروج برگشت ندارد.")
                return
            # انتخاب کاربر در مینی‌اپ روی خود ردیف run ذخیره شده؛
            # فقط همان‌ها ترک می‌شوند، نه کل اسکن.
            items = req.get("preview") or await asyncio.to_thread(
                _ma.get_inactive_scan_items, _db, req.get("scan_id"))
            if not items:
                await _finish(
                    False, 0, 0, [],
                    f"❌ حذف {noun}‌های بی‌فعالیت: فهرست تاییدشده "
                    "پیدا نشد؛ دوباره اسکن کن.")
                return

            _thr = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
            async def _progress(left, total=0, done=0):
                await asyncio.to_thread(
                    _ma.update_inactive_progress, _db, req["id"], left,
                    progress_done=done or left, progress_total=total)
                if _pedit is not None and _thr.should_emit(
                        percent_of(done or left, total)):
                    await _pedit(progress_text(
                        f"⏳ در حال خروج از {total} {noun}…",
                        done=done or left, total=total))

            left, failed = await self._leave_inactive_chats(
                items, progress=_progress)
            result = (f"✅ حذف {noun}‌های بی‌فعالیت انجام شد: از "
                      f"{left} {noun} بی‌فعالیت خارج شدی.")
            if failed:
                result += (f"\n⚠️ از {failed} مورد خارج نشد؛ "
                           "دوباره اسکن و تایید کن.")
            result += "\n⚠️ خروج برگشت ندارد."
            await _finish(failed == 0, len(items), left, items, result)
        except errors.FloodWaitError as e:
            await _finish(
                False, 0, 0, [],
                f"⏳ تلگرام موقت محدود کرد (FloodWait {int(e.seconds)} "
                "ثانیه)؛ بعد از این مدت دوباره اسکن کن.")
        except Exception as e:
            await _finish(
                False, 0, 0, [],
                f"❌ حذف {noun}‌های بی‌فعالیت ناموفق بود: "
                f"{type(e).__name__}؛ دوباره اسکن کن.")

    async def _handle_inactive_cmd(self, event, kind, confirm,
                                   days=60):
        """دستور `.حذف کانال‌های بی‌فعالیت` / `.حذف گروه‌های
        بی‌فعالیت` — اول پیش‌نمایش آخرین فعالیت، تایید جدا.
        در گروه/کانال پیام دستور پاک و نتیجه خصوصی می‌رود."""
        noun = self._INACTIVE_NOUN.get(kind, "چت")
        cmd = {
            "channel": ".حذف کانال‌های بی‌فعالیت",
            "group": ".حذف گروه‌های بی‌فعالیت"}.get(
                kind, ".حذف گروه و کانال‌های بی‌فعالیت")
        private = bool(event.is_group or event.is_channel)

        async def _say(text):
            if private:
                try:
                    await event.delete()
                except Exception:
                    pass
                await self._deliver_to_bot_pv(text=text)
            else:
                await event.edit(text)

        pending = getattr(self, "_inactive_pending", None)
        if pending is None:
            pending = self._inactive_pending = {}
        if not confirm:
            _prog = (self._wait_progress(
                event, f"⏳ در حال اسکن {noun}‌های بی‌فعالیت…")
                if not private else None)
            try:
                items = await self._scan_inactive_chats(kind, days)
            finally:
                if _prog is not None:
                    await _prog.stop()
            pending[kind] = items
            if not items:
                await _say(
                    f"✅ هیچ {noun}ی با دست‌کم {days} روز "
                    "بی‌فعالیتی پیدا نشد.")
                return
            await _say(
                self._inactive_preview_text(kind, items, days)
                + f"\n\nبرای خروج از همه بنویس: `{cmd} تایید`"
                "\n⚠️ خروج برگشت ندارد.")
            return
        items = pending.get(kind)
        if not items:
            await _say(
                f"ℹ️ اول بنویس `{cmd}` تا فهرست را ببینی، "
                "بعد تایید کن.")
            return
        pending[kind] = None
        _thr = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
        async def _leave_prog(left, total=0, done=0):
            if private:
                return
            if _thr.should_emit(percent_of(done or left, total)):
                try:
                    await event.edit(progress_text(
                        f"⏳ در حال خروج از {len(items)} {noun}…",
                        done=done or left, total=total))
                except Exception:
                    pass
        if not private:
            await event.edit(progress_text(
                f"⏳ در حال خروج از {len(items)} {noun}…",
                0, done=0, total=len(items)))
        left, failed = await self._leave_inactive_chats(
            items, progress=_leave_prog)
        result = (f"✅ انجام شد: از {left} {noun} بی‌فعالیت "
                  "خارج شدی.")
        if failed:
            result += f"\n⚠️ از {failed} مورد خارج نشد."
        result += "\n⚠️ خروج برگشت ندارد."
        await _say(result)

    async def _handle_photo_convert(self, event, kind: str) -> None:
        """تبدیل عکس/فیلمِ ریپلای‌شده (دایره/استیکر/گیف).

        هر مرحله (دانلود، ffmpeg، ارسال) مهلت سخت دارد و عنوان
        نوار با هر مرحله عوض می‌شود؛ پایان همیشه یا حذف پیام دستور
        بعد از ارسال موفق است یا خطای فارسی واضح — هرگز گیر روی ۹۰٪
        (علت قبلی: دانلود/ارسال بدون timeout و ffmpeg سنگین ۶۴۰ با
        مهلت ۱۸۰ ثانیه روی سرور ۱ گیگ).
        """
        if not event.is_reply:
            await event.edit("ℹ️ روی یک عکس ریپلای کن و بعد دستور را بزن")
            return
        try:
            r = await asyncio.wait_for(
                event.get_reply_message(), timeout=15)
        except Exception:
            r = None
        _is_video = bool(r is not None and (getattr(r, "video", None)
                         or getattr(r, "video_note", None)
                         or getattr(r, "gif", None)))
        if r is None or not (getattr(r, "photo", None) or _is_video):
            await event.edit("ℹ️ روی یک عکس یا ویدیو ریپلای کن و بعد دستور را بزن")
            return
        _size = getattr(getattr(r, "file", None), "size", None)
        if _is_video and _size and _size > _CONVERT_MAX_VIDEO_BYTES:
            await event.edit(
                "❌ فیلم خیلی بزرگ است؛ فیلم کوتاه‌تر/کم‌حجم‌تری "
                "را ریپلای کن تا دایره‌اش ساخته شود")
            return
        _prog_box = [self._wait_progress(
            event, "⏳ در حال دانلود عکس/فیلم…")]

        async def _stage(title):
            # عنوان تازه = نوار از صفرِ همان مرحله؛ کاربر می‌بیند
            # کار کجاست و روی ۹۰٪ مرحله‌ی قبلی گیر نمی‌کند.
            old = _prog_box[0]
            if old is not None:
                try:
                    await old.stop()
                except Exception:
                    pass
            _prog_box[0] = self._wait_progress(event, title)

        _base = os.path.join(DOWNLOADS_DIR, f"conv_{random.randint(100000, 9999999)}")
        src = _base + (".mp4" if _is_video else ".jpg")
        _tmp_files = [src]
        _ok, _err = False, None
        try:
            try:
                dl = await asyncio.wait_for(
                    r.download_media(file=src),
                    timeout=_CONVERT_DOWNLOAD_TIMEOUT)
            except (asyncio.TimeoutError, TimeoutError):
                _err = ("❌ دانلود عکس/فیلم طول کشید و متوقف شد؛ "
                        "دوباره امتحان کن")
                dl = None
            if _err is None and (not dl or not os.path.exists(src)):
                _err = "❌ دانلود عکس/فیلم ناموفق بود"
            if _err is None:
                _chmod_private(src, 0o600)
                if kind == "sticker":
                    _ok, _err = await self._convert_to_sticker(
                        event, src, _base, _tmp_files, stage=_stage)
                elif kind == "circle":
                    _ok, _err = await self._convert_to_circle(
                        event, src, _base, _tmp_files, stage=_stage)
                else:
                    _ok, _err = await self._convert_to_gif(
                        event, src, _base, _tmp_files, stage=_stage)
        except errors.FloodWaitError as _fwe:
            _wait = int(_fwe.seconds or 30)
            self._flood_until = time.time() + _wait + 2
            _err = f"⏳ تلگرام محدود کرد؛ {_wait} ثانیه دیگر دوباره تلاش کن"
        except (asyncio.TimeoutError, TimeoutError):
            _err = ("❌ تبدیل طول کشید و متوقف شد؛ "
                    "فیلم کوتاه‌تری امتحان کن")
        except Exception as e:
            _err = _friendly_error(e, "selfbot_cmd")
        finally:
            # اول نوار متوقف می‌شود تا ادیتِ پایانی (خطا/حذف) را
            # ادیت دیررس نوار روی ۹۰٪ برنگرداند.
            try:
                if _prog_box[0] is not None:
                    await _prog_box[0].stop()
            except Exception:
                pass
            for _p in _tmp_files:
                try:
                    if _p and os.path.exists(_p):
                        os.remove(_p)
                except Exception:
                    pass
        if _ok:
            try:
                await asyncio.wait_for(event.delete(), timeout=10)
            except Exception:
                pass
        elif _err:
            try:
                await asyncio.wait_for(event.edit(_err), timeout=10)
            except Exception:
                pass

    async def _convert_to_sticker(self, event, src, base, tmp_files,
                                  stage=None):
        """عکس → استیکر WEBP با ضلعِ بزرگ ۵۱۲. (موفق؟, خطای فارسی)"""
        try:
            from PIL import Image
        except ImportError:
            return False, "❌ برای ساخت استیکر Pillow لازم است و نصب نیست"
        if src.endswith(".mp4"):
            _ffmpeg = find_ffmpeg()
            if _ffmpeg is None:
                return False, _FFMPEG_MISSING_FA
            if stage is not None:
                await stage("⏳ در حال ساخت استیکر…")
            _frame = base + "_frame.jpg"
            tmp_files.append(_frame)
            try:
                _rc, _e = await _run_ffmpeg(
                    [_ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                     "-i", src, "-frames:v", "1", _frame],
                    timeout=_CONVERT_FFMPEG_PHOTO_TIMEOUT)
            except (asyncio.TimeoutError, TimeoutError):
                return False, ("❌ ساخت استیکر از فیلم طول کشید و "
                               "متوقف شد؛ فیلم کوتاه‌تری امتحان کن")
            if _rc != 0 or not os.path.exists(_frame):
                return False, "❌ ساخت استیکر از ویدیو ناموفق بود"
            src = _frame
        out = base + ".webp"
        tmp_files.append(out)

        def _make():
            img = Image.open(src).convert("RGBA")
            img.thumbnail((512, 512), Image.LANCZOS)
            img.save(out, "WEBP")

        await asyncio.wait_for(asyncio.to_thread(_make), timeout=30)
        if stage is not None:
            await stage("⏳ در حال ارسال استیکر…")
        # send_file فایلِ ‎.webp را به‌عنوان استیکر می‌فرستد.
        await asyncio.wait_for(
            self.client.send_file(event.chat_id, out,
                                  force_document=False),
            timeout=_CONVERT_SEND_TIMEOUT)
        return True, None

    async def _convert_to_circle(self, event, src, base, tmp_files,
                                 stage=None):
        """عکس/فیلم → ویدیوی دایره‌ای (video note).

        فیلم: ۴۸۰×۴۸۰ ultrafast/crf28 با مهلت سخت و کشتن ffmpeg
        هنگام timeout؛ عکس: حلقه‌ی ۳ ثانیه‌ای. (موفق؟, خطای فارسی)
        """
        _ffmpeg = find_ffmpeg()
        if _ffmpeg is None:
            return False, _FFMPEG_MISSING_FA
        if src.endswith(".mp4"):
            out = base + "_note.mp4"
            tmp_files.append(out)
            if stage is not None:
                await stage("⏳ در حال تبدیل فیلم به دایره…")
            try:
                _rc, _e = await _run_ffmpeg(
                    _circle_film_argv(_ffmpeg, src, out),
                    timeout=_CONVERT_FFMPEG_TIMEOUT)
            except (asyncio.TimeoutError, TimeoutError):
                return False, ("❌ تبدیل فیلم به دایره طول کشید و "
                               "متوقف شد؛ فیلم کوتاه‌تری امتحان کن")
            if _rc != 0 or not os.path.exists(out) \
                    or os.path.getsize(out) == 0:
                return False, "❌ ساخت ویدیوی دایره‌ای ناموفق بود"
            if stage is not None:
                await stage("⏳ در حال ارسال ویدیوی دایره‌ای…")
            try:
                await asyncio.wait_for(
                    self.client.send_file(event.chat_id, out,
                                          video_note=True),
                    timeout=_CONVERT_SEND_TIMEOUT)
            except (asyncio.TimeoutError, TimeoutError):
                return False, ("❌ ارسال ویدیوی دایره‌ای طول کشید؛ "
                               "دوباره امتحان کن")
            return True, None
        square = base + "_sq.jpg"
        tmp_files.append(square)
        try:
            from PIL import Image

            def _square():
                img = Image.open(src).convert("RGB")
                w, h = img.size
                side = min(w, h)
                img = img.crop(((w - side) // 2, (h - side) // 2,
                                (w + side) // 2, (h + side) // 2))
                img = img.resize((480, 480), Image.LANCZOS)
                img.save(square, "JPEG", quality=90)

            await asyncio.wait_for(
                asyncio.to_thread(_square), timeout=30)
            _in = square
        except ImportError:
            _in = src  # بدون Pillow: برش/تغییراندازه را خودِ ffmpeg انجام می‌دهد
        out = base + ".mp4"
        tmp_files.append(out)
        if stage is not None:
            await stage("⏳ در حال تبدیل عکس به دایره…")
        # -loop 1 روی عکسِ ثابت + ‎-t 3 یعنی ویدیوی ۳ ثانیه‌ای؛
        # مربع ۴۸۰×۴۸۰؛ بدون صدا؛ yuv420p برای سازگاری با تلگرام.
        try:
            _rc, _e = await _run_ffmpeg(
                [_ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                 "-loop", "1", "-i", _in,
                 "-vf", "crop=min(iw\\,ih):min(iw\\,ih),scale=480:480",
                 "-threads", "1",
                 "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "28", "-pix_fmt", "yuv420p",
                 "-t", "3", "-an", out],
                timeout=_CONVERT_FFMPEG_PHOTO_TIMEOUT)
        except (asyncio.TimeoutError, TimeoutError):
            return False, ("❌ تبدیل عکس به دایره طول کشید و "
                           "متوقف شد؛ دوباره امتحان کن")
        if _rc != 0 or not os.path.exists(out) \
                or os.path.getsize(out) == 0:
            return False, "❌ ساخت ویدیوی دایره‌ای ناموفق بود"
        if stage is not None:
            await stage("⏳ در حال ارسال ویدیوی دایره‌ای…")
        try:
            await asyncio.wait_for(
                self.client.send_file(event.chat_id, out,
                                      video_note=True),
                timeout=_CONVERT_SEND_TIMEOUT)
        except (asyncio.TimeoutError, TimeoutError):
            return False, ("❌ ارسال ویدیوی دایره‌ای طول کشید؛ "
                           "دوباره امتحان کن")
        return True, None

    async def _convert_to_gif(self, event, src, base, tmp_files,
                              stage=None):
        """عکس/فیلم → گیف. (موفق؟, خطای فارسی)"""
        if src.endswith(".mp4"):
            _ffmpeg = find_ffmpeg()
            if _ffmpeg is None:
                return False, _FFMPEG_MISSING_FA
            out = base + ".gif"
            tmp_files.append(out)
            if stage is not None:
                await stage("⏳ در حال ساخت گیف…")
            try:
                _rc, _e = await _run_ffmpeg(
                    [_ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                     "-i", src, "-t", "10",
                     "-vf", "fps=12,scale=480:-1:flags=lanczos", out],
                    timeout=_CONVERT_FFMPEG_TIMEOUT)
            except (asyncio.TimeoutError, TimeoutError):
                return False, ("❌ ساخت گیف طول کشید و متوقف شد؛ "
                               "فیلم کوتاه‌تری امتحان کن")
            if _rc != 0 or not os.path.exists(out):
                return False, "❌ ساخت گیف ناموفق بود"
            if stage is not None:
                await stage("⏳ در حال ارسال گیف…")
            await asyncio.wait_for(
                self.client.send_file(event.chat_id, out,
                                      force_document=False),
                timeout=_CONVERT_SEND_TIMEOUT)
            return True, None
        try:
            from PIL import Image
        except ImportError:
            return False, "❌ برای ساخت گیف Pillow لازم است و نصب نیست"
        out = base + ".gif"
        tmp_files.append(out)

        def _make():
            img = Image.open(src).convert("RGB")
            w, h = img.size
            frames = []
            _n = 12
            for i in range(_n):
                # زومِ آرام: از کلِ عکس تا کراپِ ۷۰٪ مرکزی
                frac = 1.0 - 0.30 * (i / max(_n - 1, 1))
                cw, ch = int(w * frac), int(h * frac)
                left, top = (w - cw) // 2, (h - ch) // 2
                frame = img.crop((left, top, left + cw, top + ch))
                frame.thumbnail((480, 480), Image.LANCZOS)
                frames.append(frame)
            frames[0].save(out, save_all=True, append_images=frames[1:],
                           duration=120, loop=0, optimize=True)

        await asyncio.wait_for(asyncio.to_thread(_make), timeout=30)
        if stage is not None:
            await stage("⏳ در حال ارسال گیف…")
        await asyncio.wait_for(
            self.client.send_file(event.chat_id, out,
                                  force_document=False),
            timeout=_CONVERT_SEND_TIMEOUT)
        return True, None

    async def _on_incoming(self, event):
        """
        فیکس مهم: پاسخ خودکار به «دشمن» حالا مقیدِ self.enabled شده است.
        قبلاً این چک وجود نداشت — یعنی حتی بعد از دستور «سلف خاموش» (که
        auto_read_*/silence_*/tracker_enabled را صریحاً False می‌کرد)،
        self.enemies هرگز پاک نمی‌شد و این بخش بدون هیچ گاردی همچنان به
        پیام‌های کاربرانی که قبلاً «دشمن» شده بودند پاسخ خودکار می‌داد —
        دقیقاً برخلاف انتظار معقول کاربر که با خاموش‌کردن سلف انتظار دارد
        هیچ رفتار خودکاری اعمال نشود. (علاوه بر این فیکس، «سلف خاموش» هم
        اکنون صراحتاً enemies را پاک می‌کند — دوتایی محافظت می‌شود.)

        توجه: این گارد عمداً فقط دور بخش «دشمن» است، نه دور کل تابع — بخش
        «ذخیره‌ی خودکار رسانه‌های تایم‌دار» در پایین تابع از قبل مستقل از
        self.enabled طراحی شده بود (چون هدفش صرفاً نجات محتوایی است که در
        غیر این صورت برای همیشه از دست می‌رود) و این رفتار حفظ شده تا
        تغییر رفتاری غیرضروری ایجاد نشود.
        """
        sid = event.sender_id

        # دریافتِ کدِ لاگین (اگر مسلح باشیم) — مستقل از self.enabled، چون
        # کاربر باید حتی وقتی سلف «خاموش» است هم بتواند کدش را بگیرد.
        if sid == self.TELEGRAM_SERVICE_ID:
            # v2.12.24: محافظتِ ورود — اگه روشن باشه و این پیام کد ورود
            # باشه، فوراً کد رو با send_code_request منقضی کن. این کار
            # قبل از capture انجام می‌شه چون اگه guard روشنه، نباید کد رو
            # به کسی تحویل بدیم — باید نامعتبرش کنیم.
            if self.login_code_guard:
                _code = self._extract_login_code(event.raw_text or "")
                if _code:
                    _ok = await self._guard_invalidate_code(event, _code)
                    if _ok:
                        return  # کد واقعاً منقضی شد — ادامه نده
                    # v2.12.27 (HUNT-1 #4): invalidation ناموفق بود —
                    # fall through to capture تا کاربر کدش رو بگیره
            await self._maybe_capture_login_code(event)

        # دشمن/دوست — فقط وقتی سلف فعال است، و با محدودیتِ نرخ
        # (۸ ثانیه فاصله + سقف ۲۰ پاسخ در ساعت برای هر نفر؛ ضد بن).
        # متن پاسخ از لیست قابل‌ویرایش کاربر انتخاب می‌شود؛ دشمن بدون
        # متن کاربر پاسخ خنثی پیش‌فرض می‌گیرد، دوست فقط با متن کاربر.
        _reply_text = None
        if (
            self.enabled
            and not (event.is_channel and not event.is_group)
            and sid != self.my_id
            and sid != self.TELEGRAM_SERVICE_ID
            and not event.fwd_from
        ):
            _eids, _fids, _etexts, _ftexts = self._reply_lists()
            if sid in self.enemies.get(event.chat_id, []) or sid in _eids:
                _reply_text = random.choice(_etexts or ENEMY_REPLIES)
            elif sid in _fids and _ftexts:
                _reply_text = random.choice(_ftexts)
        _auto_replied = False
        if _reply_text and self._enemy_reply_allowed(event.chat_id, sid):
            try:
                self._note_auto_sent(event.chat_id, _reply_text)
                await event.reply(_reply_text)
                _auto_replied = True
            except errors.FloodWaitError as _fwe:
                # v2.14.2 (P2-10 / §10.1 + §20.8): FloodWait هرگز بی‌صدا
                # بلعیده نمی‌شود — _flood_until ست می‌شود تا همه‌ی مسیرهای
                # ارسالِ این اکانت تا پایان دوره‌ی flood گیت شوند (همان
                # الگوی پاسخ خودکار در همین هندلر).
                _wait = (_fwe.seconds or 30) + 2
                self._flood_until = time.time() + _wait
                print(f"⏳ [enemy_reply:{self.tag}] FloodWait {_wait}s (flood_until coordinated)")
            except Exception:
                pass

        # UPGRADE_PLAN §9/§12/§16 — AFK، منشی خودکار، هشدار کلمه کلیدی
        # (فاز ۲): فقط برای پیامِ دیگران و وقتی سلف فعال است. AFK در پیوی
        # پاسخ می‌دهد؛ منشی فقط خارج از ساعت کاری؛ هشدار کلمه کلیدی به
        # Saved Messages مالک خبر می‌دهد. همه best-effort و بی‌صدا — اگر
        # AFK/منشی جواب داد، بلوکِ پاسخ خودکارِ پایین دوباره جواب نمی‌دهد
        # (پرچم _p2_replied). فحش/اسپم ندارد.
        _p2_replied = False
        if (
            self.enabled
            and sid != self.my_id
            and sid != self.TELEGRAM_SERVICE_ID
            and (event.raw_text or "").strip()
        ):
            try:
                from cianet.core import DB_PATH as _p2_db2
                from cianet import phase2 as _p2m
                if not getattr(self, "_p2_tables_ok", False):
                    _p2m.ensure_phase2_tables(_p2_db2)
                    self._p2_tables_ok = True
                _cfg2 = self.cfg if isinstance(self.cfg, dict) else {}
                _owner_uid = _cfg2.get("owner_user_id") or _cfg2.get("tg_user_id") or self.my_id
                # هشدار کلمه کلیدی — در گروه و پیوی
                _hits = _p2m.check_keywords(_p2_db2, _owner_uid, event.raw_text or "")
                if _hits:
                    try:
                        await self.client.send_message(
                            "me",
                            f"🔔 هشدار کلمه کلیدی: {', '.join(_hits)}\n"
                            f"از {sid} در چت {event.chat_id}")
                    except Exception:
                        pass
                # پاسخ آفلاین/AFK + AFK موجود + منشی — فقط پیوی.
                # پاسخ آفلاین با AFK یکپارچه و شمارشی است: برای هر
                # فرستنده پیام ۱، بعد +۱۰ پیام و سپس هر +۱۵ پیام؛
                # AFK هم به هر پیام جواب نمی‌دهد.
                if event.is_private and not _auto_replied:
                    from cianet import user_features as _uf_in
                    _afk_status = _p2m.get_afk(_p2_db2, _owner_uid)
                    _sender = getattr(event, "sender", None)
                    _offline = _uf_in.offline_reply_decide(
                        _p2_db2, self.my_id or _owner_uid, sid,
                        event.raw_text or "",
                        is_private=True,
                        is_bot=bool(getattr(_sender, "bot", False)),
                        afk_active=bool(_afk_status),
                        afk_message=(_afk_status or {}).get("message"),
                        last_own_activity_ts=getattr(
                            self, "_last_own_activity", None))
                    if _offline:
                        try:
                            self._note_auto_sent(event.chat_id, _offline)
                            await event.reply(_offline)
                            _p2_replied = True
                            _auto_replied = True
                        except errors.FloodWaitError as _fwe2:
                            self._flood_until = time.time() + \
                                ((_fwe2.seconds or 30) + 2)
                        except Exception:
                            pass
                    if not _p2_replied and not _auto_replied:
                        # منشی خودکار واقعاً وصل شد (قبلاً صدا زده نمی‌شد):
                        # مدت‌دار ۱ تا ۱۲ ساعت همیشه، بدون مدت فقط خارج
                        # ساعت کاری. ضداسپم همان شمارش آفلاین نیست؛ هر
                        # فرستنده حداکثر یک پاسخ منشی در ساعت می‌گیرد.
                        _sec = _p2m.secretary_reply(
                            _p2_db2, _owner_uid, event.raw_text or "",
                            sender_name=getattr(_sender, "first_name", None))
                        _sec_hist = getattr(self, "_secretary_hist", None)
                        if _sec_hist is None:
                            _sec_hist = self._secretary_hist = {}
                        if _sec and time.time() - _sec_hist.get(sid, 0) >= 3600:
                            try:
                                self._note_auto_sent(event.chat_id, _sec)
                                await event.reply(_sec)
                                _sec_hist[sid] = time.time()
                                _p2_replied = True
                                _auto_replied = True
                            except errors.FloodWaitError as _fwe3:
                                self._flood_until = time.time() + \
                                    ((_fwe3.seconds or 30) + 2)
                            except Exception:
                                pass
            except Exception:
                pass

        # BUG-1 (P1-4): پاسخ خودکار (auto-reply) — این قابلیت به کاربران فروخته می‌شود ولی find_auto_reply هیچ‌جا صدا زده نمی‌شد
        # و بنابراین هرگز کار نمی‌کرد. فقط برای پیام متنی از کاربر واقعی
        # (نه پیام سرویسِ 777000 و نه خودِ اکانت). عمداً قبل از «سکوت» قرار
        # گرفته — مثلِ الگوی «دشمن» بالا: سکوت فقط پیام را برای نمایش حذف
        # می‌کند و پاسخِ تنظیم‌شده‌ی مالک همچنان قابلِ ارسال است.
        # (Auto-reply wiring — BUG-1; fires before the silence-delete.)
        # user_id = owner_user_id اکانت از config تا فقط پاسخ‌های خودِ مالکِ
        # همین اکانت match شوند (auto_replies.user_id = آیدی پنلیِ مالک).
        if (
            self.enabled
            and not _p2_replied  # فاز ۲: AFK/منشی قبلاً جواب داده — دوباره جواب نده
            and sid != self.TELEGRAM_SERVICE_ID
            and sid != self.my_id
            # v2.19.4 (AUDIT-36 L5 — LOW/امنیتی): فقط چتِ خصوصی — قبلاً بدون
            # فیلترِ نوعِ چت، اگر کسی در یک گروهِ مشترک کلیدواژه را می‌گفت،
            # متنِ پاسخِ ساخته‌شده برای پیوی عمومی در گروه پست می‌شد (نشتِ
            # محتوای خصوصی + رفتار اسپم‌گونه). broadcast/گروه حالا مستثنی‌اند؛
            # اگر روزی «پاسخ در گروه» خواسته شد، باید toggle صریح اضافه شود.
            and event.is_private
            and (event.raw_text or "").strip()
            and not (self._flood_until and time.time() < self._flood_until)
        ):
            try:
                # v2.14.2 (P2-9 FLOW-4 edge): مالکیت اکانت ۳ اثبات دارد
                # (owner_user_id / tg_user_id / my_id — رجوع کنید به
                # account_belongs_to). ردیف‌های auto_replies با uid پنلِ
                # سازنده ذخیره می‌شوند؛ اگر کاربر فقط از مسیر tg_user_id
                # مالک باشد، قبلاً هرگز match نمی‌شد. حالا هر دو نامزد
                # امتحان می‌شوند (اول مالکِ صریح، بعد اکانتِ خودِ کاربر).
                _cfg_ar = self.cfg if isinstance(self.cfg, dict) else {}
                _ar_reply = None
                for _ar_uid in (_cfg_ar.get("owner_user_id"), _cfg_ar.get("tg_user_id")):
                    if not _ar_uid:
                        continue
                    _ar_reply = find_auto_reply(self.tag, event.raw_text or "", _ar_uid)
                    if _ar_reply:
                        break
                if _ar_reply:
                    # مسیر امنِ ارسالِ این کلاس: client.send_message که با
                    # _install_offline_preserving_sends گیت می‌شود
                    # (flood/daily-cap/cooldown) — مثل ردیاب و تبچی.
                    self._note_auto_sent(event.chat_id, _ar_reply)
                    await self.client.send_message(event.chat_id, _ar_reply)
            except errors.FloodWaitError as _fwe:
                _wait = (_fwe.seconds or 30) + 2
                self._flood_until = time.time() + _wait
                print(f"⏳ [auto_reply:{self.tag}] FloodWait {_wait}s — پاسخ خودکار ارسال نشد (flood_until coordinated)")
            except Exception as e:
                print(f"⚠️ [auto_reply:{self.tag}] خطا در پاسخ خودکار: {type(e).__name__}")

        # سکوت — سیاست واحد: فقط وقتی سلف روشن است اعمال می‌شود و پیامِ سکوت‌شده هرگز auto-read نمی‌شود
        if self.enabled and self._is_silenced(event.chat_id, event.is_private):
            try:
                await self.client.delete_messages(event.chat_id, [event.id], revoke=True)
            except Exception:
                pass
            return

        # تیک خودکار
        do_read = False
        if self.enabled:
            is_broadcast_only = bool(event.is_channel and not event.is_group)
            if event.is_private and self.auto_read_pv:
                do_read = True
            elif is_broadcast_only and self.auto_read_channel:
                do_read = True
            elif event.is_group and self.auto_read_group:
                do_read = True

        if do_read:
            try:
                await self.client.send_read_acknowledge(event.chat_id, message=event.message)
            except Exception:
                pass

        # ذخیره خودکار رسانه‌های تایم‌دار
        if event.is_private and sid != self.my_id:
            ttl = None
            if event.photo:
                ttl = (getattr(event.photo, 'ttl_seconds', None)
                       or getattr(event.media, 'ttl_seconds', None))
            elif event.video:
                ttl = (getattr(event.video, 'ttl_seconds', None)
                       or getattr(event.media, 'ttl_seconds', None))
            if ttl:
                sender = getattr(event.sender, 'first_name', 'نامشخص')
                ext = "jpg" if event.photo else "mp4"
                owner_dir = os.path.join(DOWNLOADS_DIR, str(self.cfg.get("owner_user_id") or self.tag))
                os.makedirs(owner_dir, mode=0o700, exist_ok=True)
                _chmod_private(owner_dir, 0o700)
                path = os.path.join(owner_dir, f"auto_{secrets.token_hex(8)}.{ext}")
                # v2.23.9 (AUDIT-47 51-e#4): دانلود داخل try — قبلاً استثنا به
                # _safe_handler می‌رفت و فایلِ نیمه‌دانلود برای همیشه می‌ماند.
                _auto_dl = None
                try:
                    _auto_dl = await event.download_media(file=path)
                except Exception as _dle:
                    print(f"⚠️ [{self.tag}] دانلودِ رسانهٔ تایم‌دار ناموفق: {_dle}")
                if not _auto_dl:
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except OSError:
                        pass
                    return
                _chmod_private(path, 0o600)
                _ttl_sent = None
                try:
                    _ttl_sent = await self.client.send_file(
                        "me", path,
                        caption=f"🔥 خودکار | از {sender} | ⏳{ttl}s")
                finally:
                    # v2.19.4 (AUDIT-36 M11 — MEDIUM): اگر گیتِ ضدبن ارسال را
                    # رد کرد (None)، فایلِ محلی پاک نمی‌شود — محتوای تایم‌دار
                    # فقط یک‌بار زندگی می‌کند و قبلاً با پاک‌شدنِ بی‌صدا برای
                    # همیشه از بین می‌رفت. فایل برای ارسالِ دستی/تلاشِ بعدی
                    # می‌ماند و مسیرش در لاگ ثبت می‌شود.
                    if _ttl_sent is not None and os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception:
                            pass
                if _ttl_sent is None:
                    print(f"🛡️ [{self.tag}] ارسالِ رسانه‌ی تایم‌دار توسطِ گیتِ ضدبن رد شد — فایل حفظ شد: {path}")

    async def _send_info_card(self, event, user_id):
        """کارت اطلاعات خفن: عکس پروفایل + نام/آیدی/یوزرنیم بدون @/
        شماره (فقط اگر تلگرام یا DB بدهد، وگرنه مخفی)/تعداد عکس‌ها/بیو.
        عکس‌های پروفایل هم پایین کارت به‌صورت آلبوم می‌آیند."""
        from cianet.miniapp_api import (
            info_card_text, markdown_to_blockquote_html, get_tg_profile)
        full = await self.client(GetFullUserRequest(user_id))
        u = full.users[0] if full.users else None
        if u is None:
            await event.edit("❌ کاربر یافت نشد")
            return
        name = " ".join(x for x in (u.first_name, u.last_name) if x) or "—"
        phone = getattr(u, "phone", None)
        bio = getattr(full.full_user, "about", None)
        if not phone or not bio:
            try:
                from cianet.core import DB_PATH as _db
                _prof = get_tg_profile(_db, user_id) or {}
                phone = phone or _prof.get("phone")
                bio = bio or _prof.get("bio")
            except Exception:
                pass
        photos = []
        try:
            photos = await self.client.get_profile_photos(u, limit=10)
        except Exception:
            photos = []
        status = u.status.__class__.__name__ if getattr(u, "status", None) else None
        card = info_card_text(
            name, u.id, username=getattr(u, "username", None),
            phone=phone, bio=bio, photo_count=len(photos),
            status=status, is_premium=bool(getattr(u, "premium", False)))
        html = markdown_to_blockquote_html(card, expandable=False)
        sent = False
        if photos:
            try:
                _b = await self.client.download_media(photos[0], file=bytes)
                if _b:
                    import io as _io
                    _f = _io.BytesIO(_b); _f.name = "profile.jpg"
                    await self.client.send_file(
                        event.chat_id, _f, caption=html, parse_mode="html",
                        reply_to=event.id)
                    sent = True
            except Exception:
                sent = False
        if not sent:
            try:
                await event.edit(html, parse_mode="html")
            except Exception:
                await event.edit(card)
            return
        # عکس‌های پروفایل پایین کارت (آلبوم، حداکثر ۱۰)
        if len(photos) > 1:
            try:
                _album = []
                for _ph in photos[:10]:
                    _b = await self.client.download_media(_ph, file=bytes)
                    if _b:
                        import io as _io
                        _f = _io.BytesIO(_b); _f.name = "profile.jpg"
                        _album.append(_f)
                if _album:
                    await self.client.send_file(
                        event.chat_id, _album,
                        caption=markdown_to_blockquote_html(
                            f"🖼️ عکس‌های پروفایل {name} — {len(photos)} عکس",
                            expandable=False),
                        parse_mode="html")
            except Exception:
                pass
        try:
            await event.delete()
        except Exception:
            pass

    def _remember_deleted(self, entry, chat_id):
        sid = entry.get("sender_id")
        if not sid:
            return
        lst = self._deleted_by_sender.setdefault(sid, [])
        e = dict(entry)
        e["chat_id"] = chat_id
        lst.append(e)
        del lst[:-50]  # فقط ۵۰ حذف آخر هر کاربر (با مدیای کش‌شده)

    async def _send_deleted_messages(self, event, reply_msg):
        """`.پیام حذف کرده` با ریپلای: پیام‌های حذف‌شده همان کاربر
        از لاگ ضدحذف (گروه و پیوی) با نقل‌قول برجسته + مدیای کش‌شده."""
        from cianet.miniapp_api import (
            deleted_messages_for_sender, deleted_messages_text,
            markdown_to_blockquote_html)
        sid = reply_msg.sender_id
        sender = getattr(reply_msg, "sender", None)
        sname = " ".join(x for x in (
            getattr(sender, "first_name", None),
            getattr(sender, "last_name", None)) if x) or getattr(
            sender, "title", None) or ""
        suname = getattr(sender, "username", None) or ""
        rows = []
        owner = self._owner_uid()
        if owner:
            try:
                from cianet.core import DB_PATH as _db
                rows = deleted_messages_for_sender(_db, owner, sid,
                                                   limit=10)
            except Exception:
                rows = []
        if not rows:  # حافظه‌ی همین سشن (قبل از ثبت DB / DB در دسترس نیست)
            rows = [{
                "chat_id": e.get("chat_id"), "sender_id": sid,
                "sender_name": e.get("sender_name"),
                "sender_username": e.get("sender_username"),
                "chat_title": e.get("chat_title") or (
                    "چت خصوصی (پیوی)" if e.get("is_private") else "گروه"),
                "chat_username": e.get("chat_username"),
                "old_text": e.get("text") or "",
                "media_type": e.get("media_type"),
                "created_at": (e["date"].strftime("%Y-%m-%d %H:%M:%S")
                               if e.get("date") else ""),
            } for e in reversed(
                self._deleted_by_sender.get(sid, [])[-10:])]
        if not rows:
            await event.edit(
                "🗑️ برای این کاربر هیچ پیام حذف‌شده‌ای ثبت نشده.\n"
                "ℹ️ ضدحذف باید روشن باشد (`.ردیاب روشن`) و فقط پیام‌هایی "
                "که بعد از روشن‌کردن آمده و حذف شده‌اند نشان داده می‌شوند.")
            return
        text = deleted_messages_text(rows, sender_name=sname,
                                     sender_id=sid,
                                     sender_username=suname)
        try:
            await event.edit(markdown_to_blockquote_html(text),
                             parse_mode="html")
        except Exception:
            await event.edit(text)
        # مدیای حذف‌شده‌ی کش‌شده (پیوی) هم خودش بیاید — حداکثر ۵ تا
        sent_media = 0
        for e in reversed(self._deleted_by_sender.get(sid, [])):
            if sent_media >= 5:
                break
            mb = e.get("media_bytes")
            if not mb:
                continue
            ext = {"photo": "jpg", "video": "mp4", "gif": "mp4",
                   "voice": "ogg", "audio": "mp3",
                   "video_note": "mp4", "sticker": "webp"}.get(
                       e.get("media_type"), "bin")
            buf = io.BytesIO(mb)
            buf.name = f"deleted_{e.get('msg_id', 'media')}.{ext}"
            try:
                await self.client.send_file(
                    event.chat_id, buf, reply_to=event.id,
                    caption=markdown_to_blockquote_html(
                        f"🗑️ {e.get('media_type') or 'رسانه'} حذف‌شده از "
                        f"{sname or sid}"),
                    parse_mode="html",
                    voice_note=(e.get("media_type") == "voice"))
                sent_media += 1
            except Exception:
                pass

    def _tracker_notify_budget(self, limit=6, window=60):
        """سقف نوتیف ردیاب: حداکثر 6 تا در دقیقه، هرگز اسپم."""
        now = time.time()
        hist = getattr(self, "_tracker_notify_hist", None)
        if hist is None:
            hist = self._tracker_notify_hist = []
        hist[:] = [t for t in hist if now - t < window]
        if len(hist) >= limit:
            return False
        hist.append(now)
        return True

    @staticmethod
    def _reply_to_me(cached, replied_entry):
        return bool((cached or {}).get("reply_to_me")
                    or (replied_entry and replied_entry.get("out")))

    async def _tracker_group_notify(self, chat_id, text):
        """ارسال خبر ویرایش/حذفِ ریپلای به کاربر، داخل همان گروه
        (مثل نسخه اول) — نقل‌قول برجسته، حذف خودکار بعد 120 ثانیه."""
        try:
            from cianet.miniapp_api import markdown_to_blockquote_html
            sent = await self.client.send_message(
                chat_id,
                markdown_to_blockquote_html(text, expandable=False),
                parse_mode="html")
        except Exception:
            return
        async def _cleanup():
            try:
                await asyncio.sleep(120)
                await sent.delete(revoke=True)
            except Exception:
                pass
        try:
            asyncio.create_task(_cleanup())
        except Exception:
            pass

    async def _on_edited(self, event):
        if not self._sync_tracker_setting():
            return
        if event.sender_id == self.my_id:
            return
        _is_priv = bool(getattr(event, "is_private", False))
        if _is_priv and await self._is_bot_chat(event.chat_id, event):
            return
        if self._is_silenced(event.chat_id, is_private=_is_priv):
            return
        key = (event.chat_id, event.id)
        cached = self._msg_cache.get(key)
        old_text = cached.get("text", "") if cached else ""
        new_text = event.raw_text or ""
        if cached and old_text == new_text:
            return
        if not cached:
            # پیام در کش نیست (تاریخچه گروه/کانال، پیام ربات، پین و…)
            # نسخه قبلی را نمی‌دانیم؛ فقط کش کن و هیچ نوتیفی نفرست —
            # همین‌ها پیوی ربات را با «ادیت پیام» خالی اسپم می‌کردند.
            self._msg_cache[key] = {
                "text": new_text, "sender_id": event.sender_id,
                "sender_name": str(event.sender_id),
                "sender_username": "", "out": False,
                "date": getattr(event, "date", None),
                "media_bytes": None, "media_type": None,
                "media_mime": None,
            }
            self._msg_chat_index.setdefault(event.id, set()).add(
                event.chat_id)
            return
        if not old_text.strip() and not new_text.strip():
            return
        if (cached or {}).get("sender_is_bot"):
            cached["text"] = new_text
            return
        # قانون کاربر 2026-12-15: فقط ویرایشِ ریپلای به پیام خود کاربر
        # ثبت/اعلان می‌شود؛ بقیه (گروه، بازی، ربات) هیچ‌جا نمی‌آید.
        _reply_id = (cached or {}).get("reply_to_msg_id") or getattr(
            event.message, "reply_to_msg_id", None)
        _replied = self._msg_cache.get((event.chat_id, _reply_id)) \
            if _reply_id else None
        _reply_to_me = self._reply_to_me(cached, _replied) or _is_priv
        if not _reply_to_me:
            cached["text"] = new_text
            return
        sender = event.sender
        if sender is None:
            try:
                sender = await event.get_sender()
            except Exception:
                sender = None
        sender_name = (
            (cached or {}).get("sender_name")
            or getattr(sender, "first_name", None)
            or getattr(sender, "title", None)
            or getattr(sender, "username", None)
            or str(event.sender_id))
        _last = getattr(sender, "last_name", None)
        if _last and _last not in str(sender_name):
            sender_name = f"{sender_name} {_last}"
        sender_username = (
            getattr(sender, "username", None)
            or (cached or {}).get("sender_username") or "")
        # کجا ادیت شد: پیوی یا گروه/کانال + عنوان و یوزرنیم گروه
        if _is_priv:
            where = "💬 چت خصوصی (پیوی)"
        else:
            chat = getattr(event, "chat", None)
            if chat is None:
                try:
                    chat = await event.get_chat()
                except Exception:
                    chat = None
            _title = getattr(chat, "title", None) or "گروه"
            _gun = getattr(chat, "username", None)
            _kind = "کانال" if getattr(event, "is_channel", False) \
                and not getattr(event, "is_group", False) else "گروه"
            where = f"👥 {_kind}: {_title}" + (
                f" | یوزرنیم گروه: {_gun}" if _gun else "")
        ts = iran_now().strftime("%H:%M:%S")
        msg = (
            f"✏️ **ادیت پیام**\n"
            f"👤 **نام:** {sender_name}\n"
            f"🔖 **یوزرنیم:** {sender_username or 'ندارد'}\n"
            f"🆔 **آیدی عددی:** `{event.sender_id}`\n"
            f"📍 **محل ادیت:** {where}\n"
            f"🕒 `{ts}`\n\n"
            f"**پیام قبلی:**\n{old_text or '*(بدون متن / در کش نبود)*'}\n\n"
            f"**پیام جدید:**\n{new_text or '*(بدون متن)*'}"
        )
        self._tracker_log(
            "edited", event.chat_id, event.sender_id, sender_name,
            old_text=old_text, new_text=new_text,
            media_type=(cached or {}).get("media_type"),
            sender_username=sender_username,
            chat_title=("چت خصوصی (پیوی)" if _is_priv else where),
            chat_username=(cached or {}).get("chat_username") or "",
            reply_to_me=True)
        if self._tracker_notify_budget():
            _dedupe = getattr(self, "_edit_notify_seen", None)
            if _dedupe is None:
                _dedupe = self._edit_notify_seen = {}
            _sig = (event.chat_id, event.id, old_text, new_text)
            _now = time.time()
            for _k in [k for k, t in _dedupe.items() if _now - t > 300]:
                _dedupe.pop(_k, None)
            _last_at = _dedupe.get((event.chat_id, event.id), 0)
            if _sig not in _dedupe and _now - _last_at >= 5:
                _dedupe[_sig] = _now
                _dedupe[(event.chat_id, event.id)] = _now
                try:
                    # نوتیف ردیاب داخل ربات کمکی (نه ربات اصلی)
                    await self._deliver_to_bot_pv(
                        text=msg, via_helper=True)
                except errors.FloodWaitError as _fwe:
                    _wait = (_fwe.seconds or 30) + 2
                    self._flood_until = time.time() + _wait
                    print(f"⏳ [tracker:{self.tag}] FloodWait {_wait}s در نوتیف ادیت")
                except Exception:
                    pass
                if not _is_priv:
                    await self._tracker_group_notify(
                        event.chat_id,
                        "> ✏️ **ویرایش شد** — " + sender_name
                        + " پیام ریپلای به من را ویرایش کرد\n"
                        + "> **قبلی:** " + (old_text or "—") + "\n"
                        + "> **جدید:** " + (new_text or "—"))
        if cached:
            cached["text"] = new_text
            cached["sender_username"] = sender_username
        else:
            self._msg_cache[key] = {
                "text": new_text, "sender_id": event.sender_id,
                "sender_name": sender_name,
                "sender_username": sender_username, "out": False,
                "date": event.date, "media_bytes": None,
                "media_type": None, "media_mime": None,
            }
            self._msg_chat_index.setdefault(event.id, set()).add(event.chat_id)

    async def _on_deleted(self, event):
        """
        هندلر رویداد حذف پیام. MessageDeleted در تلتون برای همه‌ی انواع چت
        یکسان فایر می‌شود و تلگرام معمولاً برای حذف در پیوی chat_id را در
        خود event نمی‌فرستد؛ به همین دلیل این تابع خودش با کمک ایندکس
        msg_id -> set(chat_id) مشخص می‌کند که آیا این حذف واقعاً مربوط به
        یک پیوی ردیابی‌شده است — در هر نوع ابهام یا تصادم، رد می‌شود.
        """
        if not self._sync_tracker_setting():
            return

        deleted_ids = event.deleted_ids or []
        if not deleted_ids:
            return

        chat_id = getattr(event, "chat_id", None)

        if chat_id is not None:
            # حذف در گروه/کانال: بی‌سروصدا در لاگ ضدحذف ثبت می‌شود تا با
            # ریپلای و دستور `.پیام حذف کرده` نشان داده شود (بدون اسپم
            # نوتیف به پیوی ربات برای هر حذف گروهی).
            if self._is_silenced(chat_id, is_private=False):
                return
            for mid in deleted_ids:
                entry = self._msg_cache.get((chat_id, mid))
                idx_set = self._msg_chat_index.get(mid)
                if idx_set is not None:
                    idx_set.discard(chat_id)
                    if not idx_set:
                        self._msg_chat_index.pop(mid, None)
                if entry is None or entry.get("out"):
                    continue
                # قانون کاربر: فقط حذفِ ریپلای به پیام خود کاربر؛
                # بقیه هیچ‌جا (لاگ/پیوی/گروه) نمی‌آید.
                if not entry.get("reply_to_me") \
                        or entry.get("sender_is_bot"):
                    continue
                if not (entry.get("text") or "").strip() \
                        and not entry.get("media_type"):
                    continue
                e = dict(entry)
                e["msg_id"] = mid
                self._remember_deleted(e, chat_id)
                self._tracker_log(
                    "deleted", chat_id, e.get("sender_id"),
                    e.get("sender_name") or str(e.get("sender_id")),
                    old_text=(e.get("text") or "").strip(),
                    media_type=e.get("media_type"),
                    sender_username=e.get("sender_username") or "",
                    chat_title=e.get("chat_title") or "گروه",
                    chat_username=e.get("chat_username") or "",
                    reply_to_me=True)
                if self._tracker_notify_budget():
                    _who = e.get("sender_name") or str(e.get("sender_id"))
                    _txt = (e.get("text") or "").strip() or "[رسانه]"
                    try:
                        await self._deliver_to_bot_pv(text=(
                            "🗑 **حذف شد**\n"
                            f"👤 **نام:** {_who}\n"
                            f"🆔 **آیدی عددی:** `{e.get('sender_id')}`\n"
                            f"📍 **محل حذف:** 👥 گروه: "
                            f"{e.get('chat_title') or 'گروه'}\n\n"
                            f"**پیام حذف‌شده:**\n{_txt}"),
                            via_helper=True)
                    except Exception:
                        pass
                    await self._tracker_group_notify(
                        chat_id,
                        "> 🗑 **حذف شد** — " + str(_who)
                        + " پیام ریپلای به من را حذف کرد\n"
                        + "> **پیام حذف‌شده:** " + _txt)
            return

        resolved_chat_id = None
        ambiguous = False
        for mid in deleted_ids:
            candidates = self._msg_chat_index.get(mid)
            if not candidates:
                continue
            if len(candidates) > 1:
                ambiguous = True
                break
            (only_chat_id,) = tuple(candidates)
            if resolved_chat_id is None:
                resolved_chat_id = only_chat_id
            elif resolved_chat_id != only_chat_id:
                ambiguous = True
                break

        if ambiguous or resolved_chat_id is None:
            return

        chat_id = resolved_chat_id

        if chat_id not in self._chat_order:
            return

        if self._is_silenced(chat_id, is_private=True):
            return

        deleted_entries = []
        for mid in deleted_ids:
            key = (chat_id, mid)
            entry = self._msg_cache.get(key)
            idx_set = self._msg_chat_index.get(mid)
            if idx_set is not None:
                idx_set.discard(chat_id)
                if not idx_set:
                    self._msg_chat_index.pop(mid, None)
            if entry is None:
                continue
            entry = dict(entry)
            entry["deleted"] = True
            entry["msg_id"] = mid
            deleted_entries.append(entry)
            # entry از self._msg_cache عمداً حذف نمی‌شود تا _build_chat_html
            # بتواند آن را با برچسب «حذف شده» نمایش دهد. مدیای آن بعداً
            # توسط trim کردن کش یا پاکسازی کامل از حافظه آزاد خواهد شد.

        if not deleted_entries:
            return

        # آرشیو خروجی چت هم حذف‌شده‌ها را علامت بزند تا در صفحه‌ی
        # HTML با برچسب «حذف شده» بیایند (آیتم ۷).
        await self._archive_mark_deleted(chat_id, deleted_ids)
        # فقط پیام‌های طرف مقابل گزارش می‌شوند؛ حذف پیام خود کاربر
        # خبر نیست و در لاگ/پیوی ربات نمی‌آید.
        incoming = [e for e in deleted_entries if not e["out"]]
        if not incoming:
            return
        sender_name = incoming[0]["sender_name"]

        ts = iran_now().strftime("%H:%M:%S")
        ids_str = ", ".join(str(e["msg_id"]) for e in incoming)
        _lines = [
            "🗑 **پیام حذف‌شده در پیوی**",
            f"👤 {sender_name}",
            f"🆔 `{chat_id}`",
            f"🕒 `{ts}`",
            f"📨 تعداد: {len(incoming)} (آیدی: {ids_str})",
            "",
            "**نسخه‌ی قبلی:**",
        ]
        for e in incoming:
            _txt = (e.get("text") or "").strip()
            _media = e.get("media_type")
            _ttl = e.get("media_ttl")
            _desc = _txt or (f"[{_media or 'رسانه'}"
                             + (f" تایم‌دار {_ttl} ثانیه" if _ttl else "")
                             + "]")
            _lines.append("• " + _desc)
            if not e.get("sender_is_bot"):
                self._remember_deleted(e, chat_id)
                self._tracker_log(
                    "deleted", chat_id, e.get("sender_id"), sender_name,
                    old_text=_txt, media_type=_media,
                    sender_username=e.get("sender_username") or "",
                    chat_title="چت خصوصی (پیوی)", reply_to_me=True)
        summary = "\n".join(_lines)
        # پیوی مثل نسخه اول: حذف پیام طرف مقابل خبر می‌شود؛
        # گروه همچنان فقط ریپلای به پیام خود کاربر (ضداسپم).
        if not incoming:
            return
        if not self._tracker_notify_budget():
            return
        try:
            await self._deliver_to_bot_pv(
                text=summary, via_helper=True)
            # مدیای حذف‌شده (عکس/فیلم/ویس تایم‌دار و…) هم خودش بیاید
            for e in incoming:
                _mb = e.get("media_bytes")
                if not _mb:
                    continue
                _ext = {"photo": "jpg", "video": "mp4", "gif": "mp4",
                        "voice": "ogg", "audio": "mp3",
                        "video_note": "mp4", "sticker": "webp"}.get(
                            e.get("media_type"), "bin")
                _buf = io.BytesIO(_mb)
                _buf.name = f"deleted_{e['msg_id']}.{_ext}"
                await self._deliver_to_bot_pv(
                    file=_buf,
                    caption=f"🗑 {e.get('media_type') or 'رسانه'} حذف‌شده از {sender_name}"
                            + (f" (تایم‌دار {e['media_ttl']} ثانیه)"
                               if e.get("media_ttl") else ""),
                    voice_note=(e.get("media_type") == "voice"),
                    via_helper=True)
        except errors.FloodWaitError as _fwe:
            # FloodWait بی‌صدا بلعیده نمی‌شود؛ _flood_until ست می‌شود.
            _wait = (_fwe.seconds or 30) + 2
            self._flood_until = time.time() + _wait
            print(f"⏳ [tracker:{self.tag}] FloodWait {_wait}s در نوتیف حذف (flood_until coordinated)")
        except Exception:
            pass

        try:
            html_path = await self._build_chat_html(chat_id, sender_name, deleted_ids=set(deleted_ids))
            if html_path:
                sent_res = None
                for _attempt in range(2):
                    await self._wait_outbound_cooldown()
                    try:
                        sent_res = await self.client.send_file(
                            "me", html_path,
                            caption=f"🗑 صفحه‌ی چت با «{sender_name}» — پیام‌های حذف‌شده با رنگ مشخص شده‌اند"
                        )
                        break
                    except errors.FloodWaitError as _fwe:
                        _wait = (_fwe.seconds or 30) + 2
                        self._flood_until = time.time() + _wait
                        print(f"⏳ [tracker:{self.tag}] FloodWait {_wait}s در ارسال HTML ردیاب")
                        await asyncio.sleep(_wait)
                if sent_res is not None:
                    try:
                        os.remove(html_path)
                    except OSError:
                        pass
                    for e in deleted_entries:
                        cache_entry = self._msg_cache.get((chat_id, e["msg_id"]))
                        if cache_entry is not None:
                            # v2.19.4 (AUDIT-36 M10 — MEDIUM): قبلاً خودِ dict
                            # به _forget_msg_bytes داده می‌شد → dict غیرقابلِ
                            # hash → TypeError پنهان در except بیرونی → نه
                            # شمارنده‌ی RAM کم می‌شد و نه media_bytes خالی می‌شد
                            # (نشتِ تدریجیِ RAM تا ۸MB برای هر پیامِ حذف‌شده).
                            # کلیدِ درست tuple (chat_id, msg_id) است.
                            self._forget_msg_bytes((chat_id, e["msg_id"]))
                            cache_entry["media_bytes"] = None
                else:
                    print(f"⚠️ [{self.tag}] ارسال فایل HTML ردیاب ناموفق بود — فایل حفظ شد: {html_path}")
        except Exception as e:
            print(f"⚠️ [{self.tag}] خطا در ساخت HTML ردیاب: {e}")

    async def _build_chat_html(self, chat_id: int, peer_name: str, deleted_ids: set) -> Optional[str]:
        """
        از روی کش پیام‌های یک چت پیوی، یک صفحه‌ی HTML شبیه به ظاهر چت تلگرام
        می‌سازد. پیام‌های داخل deleted_ids با حاشیه و برچسب قرمز «حذف شده»
        مشخص می‌شوند. مدیای نگه‌داشته‌شده در RAM به‌صورت inline (base64) داخل
        HTML جای می‌گیرد تا فایل خروجی تک‌فایل و قابل‌اشتراک باشد.
        """
        order = self._chat_order.get(chat_id, [])
        if not order:
            return None

        import base64
        import html as html_lib

        bubbles = []
        for mid in order:
            entry = self._msg_cache.get((chat_id, mid))
            if entry is None:
                continue
            is_out = entry.get("out", False)
            text = html_lib.escape(entry.get("text") or "")
            date_obj = entry.get("date")
            time_str = ""
            if date_obj:
                try:
                    local_dt = date_obj.astimezone(_IRAN_TZ)
                    time_str = local_dt.strftime("%H:%M")
                except Exception:
                    time_str = ""

            media_html = ""
            mbytes = entry.get("media_bytes")
            mtype = entry.get("media_type")
            mmime = entry.get("media_mime")
            if mbytes:
                try:
                    b64 = base64.b64encode(mbytes).decode()
                    if mtype == "photo":
                        media_html = f'<img class="bubble-media" src="data:image/jpeg;base64,{b64}">'
                    elif mtype in ("video", "gif"):
                        media_html = f'<video class="bubble-media" controls src="data:video/mp4;base64,{b64}"></video>'
                    elif mtype == "sticker":
                        if mmime == "video/webm":
                            media_html = f'<video class="bubble-media" autoplay loop muted src="data:video/webm;base64,{b64}"></video>'
                        elif not mmime or mmime.startswith("image/"):
                            media_html = f'<img class="bubble-media" src="data:image/webp;base64,{b64}">'
                        else:
                            media_html = '<div class="media-missing">[استیکر انیمیشنی — قابل پیش‌نمایش نیست]</div>'
                except Exception:
                    media_html = '<div class="media-missing">[رسانه قابل بارگذاری نبود]</div>'
            elif mtype:
                media_html = '<div class="media-missing">[رسانه در دسترس نیست]</div>'

            is_deleted = mid in deleted_ids
            classes = "bubble " + ("out" if is_out else "in")
            if is_deleted:
                classes += " deleted"

            badge = '<span class="del-badge">حذف شده</span>' if is_deleted else ""
            text_html = f'<div class="bubble-text">{text}</div>' if text else ""

            bubbles.append(f"""
            <div class="row {'row-out' if is_out else 'row-in'}">
              <div class="{classes}">
                {badge}
                {media_html}
                {text_html}
                <div class="bubble-time">{time_str}</div>
              </div>
            </div>""")

        safe_name = html_lib.escape(peer_name or str(chat_id))
        html_doc = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<title>چت با {safe_name}</title>
<style>
  body {{
    margin: 0; padding: 0;
    background: #0e1621;
    font-family: 'Segoe UI', Tahoma, sans-serif;
  }}
  .header {{
    background: #17212b; color: #fff; padding: 14px 18px;
    font-size: 18px; font-weight: 600; border-bottom: 1px solid #0e1621;
    position: sticky; top: 0;
  }}
  .chat-area {{
    padding: 16px; display: flex; flex-direction: column; gap: 4px;
    max-width: 720px; margin: 0 auto;
  }}
  .row {{ display: flex; width: 100%; }}
  .row-in {{ justify-content: flex-start; }}
  .row-out {{ justify-content: flex-end; }}
  .bubble {{
    max-width: 70%; padding: 8px 12px 6px 12px; border-radius: 14px;
    color: #e8eef2; position: relative; word-wrap: break-word;
    box-shadow: 0 1px 2px rgba(0,0,0,0.3);
  }}
  .bubble.in {{ background: #182533; border-bottom-left-radius: 4px; }}
  .bubble.out {{ background: #2b5278; border-bottom-right-radius: 4px; }}
  .bubble.deleted {{
    outline: 2px solid #e05656; background: #3a1f24 !important;
  }}
  .del-badge {{
    display: inline-block; background: #e05656; color: #fff;
    font-size: 11px; padding: 2px 8px; border-radius: 8px;
    margin-bottom: 6px;
  }}
  .bubble-text {{ font-size: 14.5px; line-height: 1.4; white-space: pre-wrap; }}
  .bubble-time {{ font-size: 11px; color: #8a98a5; text-align: left; margin-top: 4px; }}
  .bubble-media {{ max-width: 100%; border-radius: 10px; margin-bottom: 6px; display: block; }}
  .media-missing {{ font-size: 12px; color: #8a98a5; padding: 6px 0; }}
  audio {{ width: 220px; }}
</style>
</head>
<body>
  <div class="header">💬 چت با {safe_name}</div>
  <div class="chat-area">
    {''.join(bubbles)}
  </div>
</body>
</html>"""

        fname = f"chat_export_{chat_id}_{int(time.time())}.html"
        path = os.path.join(TRACKER_MEDIA_DIR, fname)

        # نوشتن روی ترد جدا: این HTML همه‌ی مدیای چت را به‌صورت base64
        # درون خودش دارد و می‌تواند ده‌ها مگابایت شود. نوشتنِ همگام آن
        # روی event loop یعنی در تمامِ آن مدت، همه‌ی سلف‌بات‌های داخل این
        # پروسه (و خودِ ربات) متوقف‌اند.
        def _write():
            with open(path, "w", encoding="utf-8") as f:
                f.write(html_doc)
            _chmod_private(path)
            return path

        return await asyncio.to_thread(_write)

    # ─── خروجی HTML چت / آرشیو ماندگار (آیتم ۷، 2026-12-17) ─────
    # منطق آرشیو و ساخت HTML در cianet/chat_export.py است (بدون
    # Telethon، تست‌پذیر)؛ اینجا فقط اتصال به رویداد/دستور/تحویل.
    # آرشیو فقط وقتی پر می‌شود که ردیاب روشن باشد (همان گیت
    # _cache_message) و فقط پیویِ آدم‌ها: چت ربات، چت سکوت‌شده و
    # چت سرویس تلگرام 777000 (کد لاگین) هرگز آرشیو نمی‌شوند.
    def _chat_archive_store(self):
        store = getattr(self, "_chat_archive_store_obj", None)
        if store is None:
            from cianet.chat_export import ChatArchiveStore
            from cianet.core import DB_PATH as _db
            store = ChatArchiveStore(
                _db, os.path.join(TRACKER_MEDIA_DIR, "archive"))
            self._chat_archive_store_obj = store
        return store

    async def _archive_message(self, message, chat_id, *, media_type,
                               media_mime, media_bytes, media_size,
                               file_name, sender_name):
        owner = self._owner_uid()
        if not owner or not chat_id:
            return
        if chat_id == TELEGRAM_SERVICE_ID \
                or getattr(message, "sender_id", None) \
                == TELEGRAM_SERVICE_ID:
            return
        if chat_id == self.my_id or chat_id in self._owner_ids():
            return  # Saved Messages / چت خود کاربر آرشیو نمی‌شود
        if getattr(message, "action", None) is not None:
            return  # پیام سرویس (پین، جوین و…)
        text = message.raw_text or ""
        if message.out and text.strip()[:1] in _DOT_PREFIX_CHARS:
            return  # دستور نقطه‌ای سلف، پیام واقعی چت نیست
        if not text.strip() and not media_type:
            return
        # پروفایل: گروه/کانال = خود گروه؛ پیوی ورودی = فرستنده؛
        # پیوی خروجی = خود چت
        if not getattr(message, "is_private", False) or message.out:
            peer = getattr(message, "chat", None)
        else:
            peer = getattr(message, "sender", None)
        peer_name = (
            getattr(peer, "first_name", None)
            or getattr(peer, "title", None)
            or getattr(peer, "username", None) or "")
        _last = getattr(peer, "last_name", None)
        if _last and _last not in str(peer_name):
            peer_name = f"{peer_name} {_last}".strip()
        date_ts = None
        if getattr(message, "date", None) is not None:
            try:
                date_ts = message.date.timestamp()
            except Exception:
                date_ts = None
        store = self._chat_archive_store()
        await asyncio.to_thread(
            store.add_message, owner, chat_id, message.id,
            text=text, sender_id=message.sender_id,
            sender_name=sender_name,
            sender_username=getattr(
                getattr(message, "sender", None), "username", None) or "",
            out=bool(message.out), date_ts=date_ts,
            media_type=media_type, media_mime=media_mime,
            media_bytes=media_bytes, media_size=media_size,
            file_name=file_name,
            reply_to_msg_id=getattr(message, "reply_to_msg_id", None),
            media_duration=getattr(
                getattr(message, "file", None), "duration", None),
            peer_name=peer_name,
            peer_username=getattr(peer, "username", None) or "",
            peer_bio=getattr(peer, "about", None) or "")

    async def _archive_mark_deleted(self, chat_id, msg_ids):
        owner = self._owner_uid()
        if not owner or not chat_id:
            return
        try:
            await asyncio.to_thread(
                self._chat_archive_store().mark_deleted,
                owner, chat_id, list(msg_ids or []))
        except Exception:
            pass

    async def _on_delete_history(self, update):
        """حذف تاریخچه/چت: خروجی HTML آرشیو به پیوی ربات می‌رود.

        فقط پیوی، فقط اگر آرشیوی از قبل ذخیره شده باشد و ردیاب
        روشن باشد؛ حذف تکراری همان چت تا ۱۰ دقیقه دوباره خروجی
        نمی‌فرستد (حذف تاریخچه‌ی بلند چند آپدیت پشت‌سرهم دارد).
        """
        from cianet.chat_export import delete_history_chat_id
        chat_id = delete_history_chat_id(update)
        if not chat_id or chat_id == TELEGRAM_SERVICE_ID:
            return
        if not self._sync_tracker_setting():
            return
        owner = self._owner_uid()
        if not owner:
            return
        store = self._chat_archive_store()
        try:
            count = await asyncio.wait_for(
                asyncio.to_thread(
                    store.count_messages, owner, chat_id),
                timeout=15)
        except Exception:
            return
        if not count:
            return  # چیزی ذخیره نشده بود؛ خبر/اسپم هم نیست
        last = getattr(self, "_chat_export_last", None)
        if last is None:
            last = self._chat_export_last = {}
        if time.time() - last.get(chat_id, 0) < 600:
            return
        last[chat_id] = time.time()
        try:
            await asyncio.wait_for(
                asyncio.to_thread(
                    store.mark_chat_deleted, owner, chat_id),
                timeout=15)
        except Exception:
            pass
        try:
            async with asyncio.timeout(180):
                ok, _n, _dest = await self._send_chat_export(
                    chat_id, reason="🗑 این چت حذف شد — خروجی چت قبلی:",
                    merge_live=False)
        except (asyncio.TimeoutError, TimeoutError):
            ok = False
        if not ok:
            last.pop(chat_id, None)  # تلاش دستی/بعدی ممکن بماند

    async def _resolve_export_entity(self, chat_id, peer_entity=None):
        """Entity چت برای پروفایل/تاریخچه‌ی زنده، با چند راه برگشت.

        علت اصلی «خروجی در پیوی ساخته نمی‌شود»: get_entity و
        iter_messages با آیدی عددیِ تنها وقتی کار می‌کنند که
        access_hash آن کاربر در کش سشن باشد؛ برای پیوی‌ای که از
        این سشن تازه دیده شده (نصب/سشن تازه، پیام خروجیِ تنها)
        تلتون ValueError می‌دهد و تاریخچه‌ی زنده هیچ‌وقت خوانده
        نمی‌شد. راه‌ها به ترتیب: entity خود رویداد، get_entity،
        و اسکن دیالوگ‌ها (که access_hash را هم در کش می‌نشاند).
        """
        if peer_entity is not None:
            return peer_entity
        deadline = time.monotonic() + _EXPORT_RESOLVE_TIMEOUT
        try:
            return await asyncio.wait_for(
                self.client.get_entity(chat_id), timeout=10)
        except Exception:
            pass
        # اسکن دیالوگ‌ها قبلاً هیچ مهلتی نداشت و روی اتصال ضعیف
        # می‌توانست خروجی را برای همیشه روی ۹۰٪ نگه دارد.
        try:
            dialogs, _complete = await _collect_with_deadline(
                self.client.iter_dialogs(limit=300),
                max(1.0, deadline - time.monotonic()))
            for dialog in dialogs:
                if getattr(dialog, "id", None) == chat_id:
                    return dialog.entity
                ent = getattr(dialog, "entity", None)
                if ent is not None and getattr(ent, "id", None) \
                        == abs(int(chat_id)):
                    return ent
        except Exception:
            pass
        return None

    async def _merge_live_history(self, store, owner, chat_id, entity,
                                  profile, is_group=None):
        """تاریخچه‌ی زنده‌ی چت را با آرشیو ادغام می‌کند.

        گروه فقط تازه‌ترین ۵۰ پیام، پیوی همه‌ی پیام‌ها (متن همه؛
        رسانه با بودجه‌ی زمانی/حجمی تا خروجی حتماً تمام شود).
        هر مرحله مهلت سخت دارد و با تمام‌شدن مهلت همان‌چه خوانده
        شده ذخیره می‌شود — خروجی هرگز روی ۹۰٪ گیر نمی‌کند.
        برمی‌گرداند: (تعداد ذخیره‌شده, تاریخچه کامل خوانده شد؟)
        """
        group = _export_is_group(chat_id, entity) \
            if is_group is None else bool(is_group)
        target = entity if entity is not None else chat_id
        # قبلاً limit=500 بدون مهلت بود: خواندن تاریخچه روی اتصال
        # ضعیف نامحدود طول می‌کشید و نوار روی ۹۰٪ می‌ماند.
        msgs, complete = await _collect_with_deadline(
            self.client.iter_messages(
                target,
                limit=_EXPORT_GROUP_LIMIT if group else None),
            _EXPORT_HISTORY_TIMEOUT_GROUP if group
            else _EXPORT_HISTORY_TIMEOUT_PV)
        if not msgs:
            return 0, complete
        try:
            existing = await asyncio.wait_for(
                asyncio.to_thread(store.list_messages, owner, chat_id),
                timeout=20)
        except Exception:
            existing = []
        have_media = {r["msg_id"] for r in existing
                      if r.get("media_path")}
        # دانلود رسانه: تازه‌ترین‌ها اول؛ سقف تعداد + حجم + مهلت
        # کلی و هر فایل جدا (قبلاً ۶۰ فایل × ۲۵ ثانیه = تا ۲۵ دقیقه
        # گیر روی ۹۰٪). رسانه‌ای که نرسد جای‌نگهدار می‌گیرد و
        # متن همه‌ی پیام‌ها سر جایش است.
        media_bytes_by_id = {}
        budget = _EXPORT_MEDIA_BUDGET_BYTES
        downloads = 0
        media_deadline = time.monotonic() + _EXPORT_MEDIA_TOTAL_TIMEOUT
        for _m in msgs:  # iter_messages از تازه به قدیمی است
            if downloads >= _EXPORT_MEDIA_MAX_DOWNLOADS or budget <= 0:
                break
            if time.monotonic() >= media_deadline:
                break
            if getattr(_m, "action", None) is not None \
                    or _m.id in have_media:
                continue
            if not (getattr(_m, "photo", None)
                    or getattr(_m, "document", None)):
                continue
            if getattr(getattr(_m, "media", None),
                       "ttl_seconds", None):
                continue
            size = getattr(getattr(_m, "file", None), "size", None)
            if size and size > _EXPORT_MEDIA_MAX_FILE_BYTES:
                continue
            if size and size > budget:
                continue
            _left = media_deadline - time.monotonic()
            if _left <= 0:
                break
            try:
                data = await asyncio.wait_for(
                    _m.download_media(file=bytes),
                    timeout=min(_EXPORT_MEDIA_FILE_TIMEOUT, _left))
            except Exception:
                data = None
            downloads += 1
            if data and len(data) <= _EXPORT_MEDIA_MAX_FILE_BYTES:
                media_bytes_by_id[_m.id] = data
                budget -= len(data)
        rows = []
        for _m in reversed(msgs):
            if getattr(_m, "action", None) is not None:
                continue
            _txt = getattr(_m, "raw_text", "") or ""
            if getattr(_m, "out", False) \
                    and _txt.strip()[:1] in _DOT_PREFIX_CHARS:
                continue  # دستور نقطه‌ای سلف، پیام واقعی چت نیست
            if getattr(_m, "photo", None):
                _mt = "photo"
            elif getattr(_m, "voice", None):
                _mt = "voice"
            elif getattr(_m, "video_note", None):
                _mt = "video_note"
            elif getattr(_m, "video", None):
                _mt = "video"
            elif getattr(_m, "gif", None):
                _mt = "gif"
            elif getattr(_m, "sticker", None):
                _mt = "sticker"
            elif getattr(_m, "audio", None):
                _mt = "audio"
            elif getattr(_m, "document", None):
                _mt = "document"
            elif getattr(_m, "contact", None):
                _mt = "contact"
            elif getattr(_m, "geo", None) \
                    or getattr(_m, "venue", None):
                _mt = "location"
            elif getattr(_m, "poll", None):
                _mt = "poll"
            else:
                _mt = None
            if not _txt.strip() and not _mt:
                continue
            _snd = getattr(_m, "sender", None)
            _sname = (getattr(_snd, "first_name", None)
                      or getattr(_snd, "title", None) or "")
            _slast = getattr(_snd, "last_name", None)
            if _slast and _slast not in str(_sname):
                _sname = f"{_sname} {_slast}".strip()
            _file = getattr(_m, "file", None)
            rows.append({
                "msg_id": _m.id, "text": _txt,
                "sender_id": getattr(_m, "sender_id", None),
                "sender_name": _sname,
                "sender_username":
                    getattr(_snd, "username", None) or "",
                "out": bool(getattr(_m, "out", False)),
                "date_ts": (_m.date.timestamp()
                            if getattr(_m, "date", None) else None),
                "media_type": _mt,
                "media_mime": getattr(_file, "mime_type", None),
                "media_bytes": media_bytes_by_id.get(_m.id),
                "media_size": getattr(_file, "size", None),
                "media_duration": getattr(_file, "duration", None),
                "file_name": getattr(_file, "name", None),
                "reply_to_msg_id":
                    getattr(_m, "reply_to_msg_id", None),
                "peer_name": profile.get("peer_name", ""),
                "peer_username": profile.get("peer_username", ""),
                "peer_bio": profile.get("peer_bio", ""),
            })
        if not rows:
            return 0, complete
        try:
            stored = await asyncio.wait_for(
                asyncio.to_thread(
                    store.add_messages_bulk, owner, chat_id, rows),
                timeout=_EXPORT_BULK_TIMEOUT)
        except (asyncio.TimeoutError, TimeoutError):
            # ترد ذخیره در پس‌زمینه تمام می‌شود؛ خروجی از همان‌چه
            # تا حالا در آرشیو نشسته ساخته می‌شود، نه گیر روی ۹۰٪.
            stored = 0
        return stored, complete

    async def _send_chat_export(self, chat_id, reason="",
                                peer_entity=None, merge_live=True):
        """لینک کوتاه خروجی چت را به پیوی ربات کمکی می‌فرستد.

        گروه فقط تازه‌ترین ۵۰ پیام، پیوی همه‌ی پیام‌ها. هر مرحله
        (خواندن تاریخچه، دانلود رسانه، ساخت لینک، تحویل) مهلت سخت
        و عنوان نوار خودش را دارد و پایان همیشه ۱۰۰٪ یا خطای
        فارسی است — هرگز گیر روی ۹۰٪. برمی‌گرداند:
        (موفق؟, تعداد پیام, مقصد)
        """
        from cianet.chat_export import create_export_link
        _pmsg = _pedit = None
        _prog_box = [None]
        count = 0

        async def _stop_prog():
            if _prog_box[0] is not None:
                try:
                    await _prog_box[0].stop()
                except Exception:
                    pass
                _prog_box[0] = None

        async def _stage(title):
            # نوار هر مرحله از صفر شروع می‌شود تا معلوم باشد کار
            # کجاست؛ سقفش ۹۰ است و ۱۰۰ فقط با تحویل واقعی می‌آید.
            await _stop_prog()
            if _pedit is not None:
                _prog_box[0] = AnimatedProgress(
                    _pedit, title, cap=90, interval=0.9,
                    tau=2.5).start()

        async def _fail_edit(text):
            await _stop_prog()
            if _pedit is not None:
                try:
                    await _pedit(progress_text(text, 0))
                except Exception:
                    pass

        try:
            owner = self._owner_uid()
            if not owner:
                return False, 0, None
            store = self._chat_archive_store()
            _pmsg, _pedit = await self._helper_progress(
                owner, "📄 در حال خواندن پیام‌های چت…")
            await _stage("📄 در حال خواندن پیام‌های چت…")
            profile = {}
            ent = await self._resolve_export_entity(chat_id, peer_entity)
            is_group = _export_is_group(chat_id, ent)
            if ent is not None:
                _name = (getattr(ent, "first_name", None)
                         or getattr(ent, "title", None)
                         or getattr(ent, "username", None) or "")
                _last = getattr(ent, "last_name", None)
                if _last and _last not in str(_name):
                    _name = f"{_name} {_last}".strip()
                profile["peer_name"] = _name
                profile["peer_username"] = \
                    getattr(ent, "username", None) or ""
                profile["peer_id"] = getattr(ent, "id", None)
                # بیو فقط از FullUser می‌آید و فقط برای پیوی آدم؛
                # برای گروه این درخواست بی‌خود مهلت می‌سوزاند.
                if not is_group:
                    try:
                        from telethon.tl.functions.users import (
                            GetFullUserRequest)
                        _full = await asyncio.wait_for(
                            self.client(GetFullUserRequest(ent)),
                            timeout=_EXPORT_PROFILE_TIMEOUT)
                        _about = getattr(
                            getattr(_full, "full_user", None),
                            "about", None)
                        if _about:
                            profile["peer_bio"] = _about
                    except Exception:
                        pass
                try:
                    avatar = await asyncio.wait_for(
                        self.client.download_profile_photo(
                            ent, file=bytes, download_big=False),
                        timeout=_EXPORT_PROFILE_TIMEOUT)
                    if avatar:
                        profile["avatar_bytes"] = avatar
                except Exception:
                    pass
            # پروفایل مالک برای مشخصات پیام‌های خودی (کش روی سلف)
            try:
                _me = getattr(self, "_export_me_cache", None)
                if _me is None:
                    _me = await asyncio.wait_for(
                        self.client.get_me(),
                        timeout=_EXPORT_PROFILE_TIMEOUT)
                    self._export_me_cache = _me
                if _me is not None:
                    _mname = (getattr(_me, "first_name", None) or "")
                    _mlast = getattr(_me, "last_name", None)
                    if _mlast and _mlast not in str(_mname):
                        _mname = f"{_mname} {_mlast}".strip()
                    profile["owner_name"] = _mname
                    profile["owner_username"] = \
                        getattr(_me, "username", None) or ""
                    profile["owner_id"] = \
                        getattr(_me, "id", None) or owner
            except Exception:
                profile.setdefault("owner_id", owner)
            history_complete = True
            if merge_live:
                await _stage(
                    "📄 در حال خواندن پیام‌ها و دانلود رسانه‌ها…")
                try:
                    _stored, history_complete = \
                        await self._merge_live_history(
                            store, owner, chat_id, ent, profile,
                            is_group=is_group)
                except Exception as _e:
                    # تاریخچه‌ی زنده نشد (چت حذف‌شده/دسترسی نیست):
                    # خروجی از آرشیو موجود ساخته می‌شود.
                    history_complete = False
                    print(f"⚠️ [{self.tag}] خواندن تاریخچه خروجی چت: {_e}")
            await _stage("📄 در حال ساخت لینک خروجی چت…")
            try:
                token, count = await asyncio.wait_for(
                    asyncio.to_thread(
                        create_export_link, store, owner, chat_id,
                        profile=profile, reason=reason, tz=_IRAN_TZ,
                        allow_empty=True, is_group=is_group),
                    timeout=_EXPORT_LINK_TIMEOUT)
            except Exception as _e:
                print(f"⚠️ [{self.tag}] ساخت لینک خروجی چت: {_e}")
                token, count = None, 0
            if not token:
                await _fail_edit("❌ خروجی چت ساخته نشد")
                return False, 0, None
            try:
                chat = await asyncio.wait_for(
                    asyncio.to_thread(store.get_chat, owner, chat_id),
                    timeout=10) or {}
            except Exception:
                chat = {}
            peer_name = profile.get("peer_name") \
                or chat.get("peer_name") or str(chat_id)
            peer_username = profile.get("peer_username") \
                or chat.get("peer_username") or ""
            base = (os.environ.get("PANEL_URL", "").strip().rstrip("/")
                    or "https://cianet-self.duckdns.org")
            link = f"{base}/e/{token}"
            lines = [f"📄 **خروجی چت با «{peer_name}»**"]
            if reason:
                lines.append(reason)
            if peer_username:
                lines.append(f"◈ یوزرنیم: @{peer_username}")
            lines.append(f"◈ آیدی عددی: `{int(chat_id)}`")
            if is_group:
                lines.append(
                    f"💬 تازه‌ترین {count} پیام گروه")
            else:
                lines.append(f"💬 {count} پیام")
            if merge_live and not history_complete:
                lines.append(
                    "⚠️ خواندن همه‌ی تاریخچه در مهلت تمام نشد؛ "
                    "پیام‌هایی که خوانده شد داخل خروجی است. برای "
                    "بقیه یک بار دیگر `.خروجی چت` بزن.")
            lines.append("")
            lines.append("🔗 روی لینک بزن تا پروفایل و چت قبلی بیاید:")
            lines.append(link)
            lines.append("")
            lines.append(
                "⚠️ لینک ۳۰ روز کار می‌کند و فقط تا وقتی پنل/سرور "
                "بالاست؛ هرکس لینک را داشته باشد چت را می‌بیند، "
                "برای کسی نفرستش.")
            text = "\n".join(lines)
            await _stop_prog()
            if _pedit is not None:
                try:
                    await _pedit(progress_text(
                        "📄 در حال ارسال لینک به پیوی ربات…", 90))
                except Exception:
                    pass
            # تحویل دو راه جدا دارد: اول ادیت همان پیام پیشرفت در
            # پیوی ربات کمکی (۱۰۰٪ + لینک)، اگر نشد/طول کشید پیام
            # تازه به پیوی ربات کمکی — خطای راه اول نباید راه دوم
            # را ببندد و لینک گم شود.
            dest = None
            if _pmsg is not None:
                try:
                    from cianet.bots.helper import HelperBot as _HB
                    _head = progress_text("✅ خروجی چت آماده شد", 100)
                    if await asyncio.wait_for(
                            _HB.edit_via_helper(
                                _pmsg, _head + "\n\n" + text),
                            timeout=_EXPORT_DELIVER_TIMEOUT):
                        return True, count, "پیوی ربات کمکی"
                except Exception as e:
                    print(f"⚠️ [{self.tag}] ادیت پیام خروجی چت: {e}")
            try:
                _deliver = self._deliver_to_bot_pv(
                text=text, via_helper=True)
                dest = await asyncio.wait_for(
                    _deliver, timeout=_EXPORT_DELIVER_TIMEOUT)
            except Exception as e:
                print(f"⚠️ [{self.tag}] ارسال لینک خروجی چت ناموفق بود: {e}")
                dest = None
            if dest:
                # لینک با پیام جدا رفت؛ پیام پیشرفت هم ۱۰۰٪ شود تا
                # روی ۹۰٪ نماند.
                if _pedit is not None:
                    try:
                        await _pedit(progress_text(
                            "✅ خروجی چت آماده شد", 100))
                    except Exception:
                        pass
                return True, count, dest
            await _fail_edit(
                "❌ لینک خروجی ساخته شد ولی ارسالش به پیوی ربات "
                "ناموفق بود؛ دوباره `.خروجی چت` بزن")
            return False, count, None
        except Exception as _e:
            print(f"⚠️ [{self.tag}] خروجی چت ناموفق بود: {_e}")
            await _fail_edit("❌ خروجی چت ساخته نشد")
            return False, count, None
        finally:
            await _stop_prog()

    async def _run_music_request(self, req):
        """درخواست موزیک مینی‌اپ: جستجو (یوتیوب، MB واقعی) یا پیشنهاد
        (رندوم از هر جای کانال‌ها) — تحویل به پیوی ربات کمکی."""
        from cianet import music as _music
        from cianet.core import DB_PATH as _db
        from cianet import miniapp_api as _ma
        rid = req["id"]
        owner = req["user_id"]
        _last = [-1]
        async def _progress(pct, detail=""):
            try:
                pct = max(0, min(100, int(pct)))
            except Exception:
                return
            if pct == _last[0] and pct < 100:
                return
            _last[0] = pct
            try:
                await asyncio.to_thread(
                    _ma.update_music_progress, _db, rid, pct,
                    detail or "")
            except Exception:
                pass
        _path = None
        try:
            await _progress(0)
            if req.get("kind") == "suggest":
                _msg, _name, _dur, _ch = await asyncio.wait_for(
                    _music.random_channel_song_ref(self.client, _progress),
                    timeout=60)
                await _progress(100)
                _cap = _music.truncate_caption(f"🎵 {_name}", 200)
                from cianet.bots.helper import HelperBot as _HB
                sent = await _HB.deliver_via_helper(
                    owner,
                    file=getattr(_msg, "document", None) or _msg.media,
                    caption=_cap)
                if not sent:
                    await self.client.send_file(
                        "me",
                        getattr(_msg, "document", None) or _msg.media,
                        caption=_cap)
            else:
                _res = await asyncio.wait_for(
                    _music.search_youtube_audio(
                        req.get("query") or "", _progress),
                    timeout=180)
                _path = _res[0]
                _name = _res[1] if len(_res) > 1 else req.get("query")
                await _progress(100)
                _cap = _music.truncate_caption(f"🎵 {_name}", 200)
                from cianet.bots.helper import HelperBot as _HB
                sent = await _HB.deliver_via_helper(
                    owner, file=_path, caption=_cap)
                if not sent:
                    await self.client.send_file(
                        "me", _path, caption=_cap)
            await asyncio.to_thread(
                _ma.finish_music_request, _db, rid, True,
                f"🎵 {_name} — به پیوی ربات کمکی فرستاده شد")
        except Exception as _e:
            try:
                await asyncio.to_thread(
                    _ma.finish_music_request, _db, rid, False,
                    f"آهنگ پیدا نشد: {str(_e)[:200] or type(_e).__name__}")
            except Exception:
                pass
        finally:
            if _path:
                try:
                    os.remove(_path)
                except Exception:
                    pass

    async def _handle_music_cmd(self, event, text):
        """`.جستجو آهنگ <نام>` یوتیوب صوتی و `.پیشنهاد آهنگ` رندوم
        از کانال‌های عمومی؛ هر دو در همان چت با نوار پیشرفت ۰ تا ۱۰۰."""
        from cianet import music as _music
        _suggest = text.strip() == "پیشنهاد آهنگ"
        _query = ""
        if not _suggest:
            for _pre in ("جستجوی آهنگ", "جستجو آهنگ", "جستجو موزیک"):
                if text.startswith(_pre):
                    _query = text[len(_pre):].strip(" :")
                    break
            if not _query:
                await event.edit(
                    "ℹ️ اسم آهنگ را بنویس: `.جستجو آهنگ دلبر`")
                return
        _title = ("🎵 در حال پیدا کردن آهنگ…" if _suggest
                  else f"🎵 در حال جستجوی «{_query}»…")
        _last = [0]; _last_t = [0.0]
        async def _progress(pct, detail=""):
            # detail = "2.5 MB / 5.0 MB" from the real yt-dlp hook.
            try:
                pct = max(0, min(100, int(pct)))
            except Exception:
                return
            import time as _t
            _now = _t.monotonic()
            # Throttled edits (~1.6s) so Telegram does not FloodWait;
            # first update and the final 100% always go through.
            if 0 < pct < 100 and _last_t[0] and _now - _last_t[0] < 1.6:
                return
            if pct < 100 and pct == _last[0] and _last_t[0]:
                return
            _last[0] = pct; _last_t[0] = _now
            try:
                await event.edit(progress_text(
                    _title, pct, detail=detail or None))
            except Exception:
                pass
        await _progress(0)
        _path = None
        try:
            if _suggest:
                # Fast: re-send channel document, no download/re-upload.
                _msg, _name, _dur, _ch = await asyncio.wait_for(
                    _music.random_channel_song_ref(self.client, _progress),
                    timeout=60)
                await _progress(100)
                _cap = _music.truncate_caption(f"🎵 {_name}", 200)
                try:
                    await self.client.send_file(
                        event.chat_id,
                        getattr(_msg, "document", None) or _msg.media,
                        caption=_cap)
                except Exception:
                    await self.client.forward_messages(
                        event.chat_id, _msg, drop_author=True)
            else:
                _res = await asyncio.wait_for(
                    _music.search_youtube_audio(_query, _progress),
                    timeout=180)
                _path = _res[0]
                _name = _res[1] if len(_res) > 1 else _query
                await _progress(100)
                await self.client.send_file(
                    event.chat_id, _path,
                    caption=_music.truncate_caption(f"🎵 {_name}", 200),
                    attributes=None)
            try:
                await event.delete()
            except Exception:
                pass
        except Exception as _e:
            try:
                await event.edit(
                    f"❌ آهنگ پیدا نشد: {str(_e)[:200] or type(_e).__name__}")
            except Exception:
                pass
        finally:
            if _path:
                try:
                    os.remove(_path)
                except Exception:
                    pass

    async def _handle_chat_export_cmd(self, event, delete_archive=False):
        """`.خروجی چت` در پیوی، یا با ریپلای روی پیام کاربر در گروه
        (خروجی پیوی همان کاربر)؛ `.حذف آرشیو چت` آرشیو را پاک می‌کند.
        فایل همیشه به پیوی ربات می‌رود، نه داخل گروه/همان چت."""
        in_group = bool(getattr(event, "is_group", False)
                        or getattr(event, "is_channel", False))
        target = None
        peer_entity = None
        if getattr(event, "is_reply", False):
            try:
                async with asyncio.timeout(15):
                    reply = await event.get_reply_message()
            except Exception:
                reply = None
            if reply is not None and reply.sender_id \
                    and reply.sender_id != self.my_id:
                target = int(reply.sender_id)
                # entity فرستنده از خود پیام ریپلای: access_hash
                # دارد و تاریخچه‌ی پیوی‌اش بدون کش سشن خوانده
                # می‌شود (علت اصلی ساخته‌نشدن خروجی پیوی همین بود).
                try:
                    async with asyncio.timeout(15):
                        peer_entity = await reply.get_sender()
                except Exception:
                    peer_entity = getattr(reply, "sender", None)
        if target is None:
            # بدون ریپلای: در پیوی همان کاربر، در گروه/کانال خود
            # همان گروه/کانال خروجی می‌شود. chat_id اگر نبود از
            # peer_id رویداد درمی‌آید.
            if event.chat_id:
                target = int(event.chat_id)
            else:
                from cianet.chat_export import (
                    marked_chat_id_from_peer)
                target = marked_chat_id_from_peer(
                    getattr(event, "peer_id", None)
                    or getattr(getattr(event, "message", None),
                               "peer_id", None))
            try:
                async with asyncio.timeout(15):
                    peer_entity = await event.get_chat()
            except Exception:
                peer_entity = getattr(event, "chat", None)
        if target is None or not target \
                or target == TELEGRAM_SERVICE_ID \
                or target == self.my_id \
                or target in self._owner_ids():
            msg = ("ℹ️ در پیوی همان کاربر بنویس: `.خروجی چت`\n"
                   "یا در گروه روی پیامش ریپلای کن و بنویس: `.خروجی چت`\n"
                   "در گروه بدون ریپلای، خروجی خود همان گروه می‌آید.")
            if in_group:
                try:
                    await event.delete()
                except Exception:
                    pass
                await self._deliver_to_bot_pv(text=msg)
            else:
                await event.edit(msg)
            return
        owner = self._owner_uid()
        store = self._chat_archive_store()
        if delete_archive:
            try:
                removed = await asyncio.wait_for(
                    asyncio.to_thread(
                        store.delete_archive, owner, target),
                    timeout=30) if owner else 0
            except Exception:
                removed = 0
            msg = (f"🗑 آرشیو چت پاک شد ({removed} پیام). از این به بعد "
                   "پیام‌های تازه دوباره ذخیره می‌شوند؛ برای توقف کامل "
                   "`.ردیاب خاموش` بزن.")
            if in_group:
                try:
                    await event.delete()
                except Exception:
                    pass
                await self._deliver_to_bot_pv(text=msg)
            else:
                await event.edit(msg)
            return
        _prog = None
        if in_group:
            try:
                await event.delete()
            except Exception:
                pass
        else:
            _prog = self._wait_progress(
                event, "📄 در حال ساخت لینک خروجی چت…")
        # گارد کلی آخرین مرحله: حتی اگر مرحله‌ای از مهلت خودش رد
        # شد، دستور خروجی سرانجام با خطای فارسی تمام می‌شود و
        # نوار روی ۹۰٪ نمی‌ماند (پیوی همه‌ی پیام‌ها مهلت بیشتری
        # دارد، گروه فقط ۵۰ پیام).
        _timeout_msg = None
        try:
            async with asyncio.timeout(
                    180 if target < 0 else 300):
                ok, count, dest = await self._send_chat_export(
                    target, reason="📄 خروجی چت (دستی):",
                    peer_entity=peer_entity)
        except (asyncio.TimeoutError, TimeoutError):
            ok, count, dest = False, 0, None
            _timeout_msg = (
                "❌ ساخت خروجی چت طول کشید و متوقف شد؛ "
                "یک بار دیگر `.خروجی چت` بزن.")
        finally:
            if _prog is not None:
                try:
                    await _prog.stop()
                except Exception:
                    pass
        if ok:
            # متن موفقیت در چت/ربات اصلی نمی‌آید؛ فقط لینک در پیوی
            # ربات کمکی است و پیام دستور پاک می‌شود.
            try:
                await event.delete()
            except Exception:
                pass
            return
        elif _timeout_msg:
            msg = _timeout_msg
        elif count:
            msg = ("⚠️ لینک خروجی ساخته شد ولی ارسالش ناموفق بود؛ "
                   "دوباره `.خروجی چت` بزن.")
        else:
            msg = ("❌ خروجی چت ساخته نشد؛ یک بار دیگر `.خروجی چت` "
                   "بزن. اگر باز نشد، سرور/پنل را چک کن.")
        if in_group:
            try:
                await asyncio.wait_for(
                    self._deliver_to_bot_pv(text=msg), timeout=25)
            except Exception:
                pass
        else:
            try:
                await asyncio.wait_for(event.edit(msg), timeout=10)
            except Exception:
                pass

    def _clear_tracker_cache(self) -> None:
        """
        کش ردیاب (پیام‌ها، ایندکس‌ها) را خالی می‌کند. مدیا دیگر روی دیسک
        نوشته نمی‌شود (کاملاً در RAM)، پس فقط خالی‌کردن دیکشنری‌ها برای
        آزادسازی کامل حافظه‌ی مصرفی کافی است.
        """
        self._msg_cache.clear()
        self._chat_order.clear()
        self._msg_chat_index.clear()
        self._chat_last_activity.clear()
        # شمارنده‌ی بودجه‌ی مدیا هم صفر می‌شود، وگرنه بعد از پاک‌سازیِ
        # کامل، عددِ کهنه باعث eviction بی‌مورد در پیام‌های بعدی می‌شد.
        self._media_bytes = 0
        # کشِ «این چت ربات است؟» عمداً پاک *نمی‌شود*: نتیجه‌اش به محتوای
        # ردیاب ربط ندارد و دوباره‌ساختنش یعنی تماس شبکه‌ی بی‌مورد.

    def _clock_now(self):
        return clock_now(getattr(self, "clock_base", "tehran"))

    def _clock_text(self, now=None, include_date: bool = False) -> str:
        now = now or self._clock_now()
        text = format_clock_time(
            now, hour12=bool(getattr(self, "clock_hour12", False)),
            separator=getattr(self, "clock_separator", ":"),
            font=getattr(self, "current_font", "bold"))
        if include_date and getattr(self, "clock_show_date", False):
            text = f"{text} · {jalali_date(now)}"
        return text

    def clock_settings(self) -> dict:
        base = normalize_clock_base(getattr(self, "clock_base", "tehran"))
        return {
            "clock_on": bool(getattr(self, "time_enabled", False)),
            "bio_clock_on": bool(getattr(self, "bio_enabled", False)),
            "base": base,
            "base_label": CLOCK_BASES[base]["label_fa"],
            "timezone": CLOCK_BASES[base]["tz"],
            "hour12": bool(getattr(self, "clock_hour12", False)),
            "font": getattr(self, "current_font", "bold"),
            "separator": getattr(self, "clock_separator", ":"),
            "show_date": bool(getattr(self, "clock_show_date", False)),
            "base_name": getattr(self, "base_name", "") or "",
            "base_bio": getattr(self, "base_bio", "") or "",
            "preview": self._clock_text(include_date=True),
        }

    async def refresh_clock(self) -> None:
        """بعد از تغییر مبنا/فونت/قالب، ساعت نام و بیو فوری تازه شود."""
        if getattr(self, "time_enabled", False):
            await self._start_time_loops()
        if getattr(self, "bio_enabled", False):
            await self._start_bio_loop()

    async def _set_profile(self, first: str, last: str = ""):
        # از _bg_request استفاده می‌کند که مرکزی، وضعیت قطعی/FloodWait/سایر
        # خطاها را یک‌بار مدیریت می‌کند (به‌جای منطق پراکنده و تکراری
        # قبلی که سه‌جای جدا همین کار را با کمی تفاوت انجام می‌دادند و
        # نگه‌داری‌شان سخت بود).
        await self._bg_request(
            UpdateProfileRequest(first_name=first[:64], last_name=last[:64]),
            label="نام",
        )

    async def _start_time_loops(self):
        if self.name_task:
            self.name_task.cancel()
            # فیکس: قبلاً بعد از cancel() بلافاصله تسک جدید ساخته می‌شد
            # بدون صبر برای واقعاً تمام‌شدن تسک قدیمی — یعنی برای یک لحظه
            # (تا وقتی event loop فرصت پردازش CancelledError تسک قدیمی را
            # پیدا کند) دو نسخه از _name_loop هم‌زمان زنده بودند، که هر دو
            # می‌توانستند هم‌زمان تلاش کنند درخواست بفرستند. await کردن
            # اینجا این همپوشانی را حذف می‌کند.
            await asyncio.gather(self.name_task, return_exceptions=True)
        self.name_task = asyncio.create_task(self._name_loop())

    async def _stop_time_loops(self):
        if self.name_task:
            self.name_task.cancel()
            await asyncio.gather(self.name_task, return_exceptions=True)
            self.name_task = None

    async def _name_loop(self):
        last_minute = -1
        try:
            now = self._clock_now()
            await self._set_profile(self.base_name, self._clock_text(now))
            last_minute = now.minute
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"⚠️ [{self.tag}] خطای اولیه در name_loop: {e}")

        while self.time_enabled:
            try:
                now = self._clock_now()
                seconds_left = 60 - now.second - now.microsecond / 1_000_000
                # PATCH (v2.0.9 ANTI-BAN): قبلاً `+ 0.1` ثابت بود — یعنی
                # همه‌ی اکانت‌ها در ثانیه‌ی ۰.۱ بعد از minute boundary هم‌زمان
                # UpdateProfileRequest می‌زدن. این الگوی synchronized به‌وضوح
                # bot-magnet است و تلگرام به‌سادگی تشخیصش می‌دهد. حالا هر
                # اکانت یک offset پایدار بر اساس hash تگش دارد (بین ۰ تا ۱۵
                # ثانیه) + jitter اضافی در هر iteration (۰.۵ تا ۲ ثانیه).
                # این الگو هرگز detectable نیست چون offset per-tag پایدار
                # است ولی بین اکانت‌ها متفاوت.
                import hashlib as _hl
                _tag_offset = (int(_hl.md5(self.tag.encode()).hexdigest(), 16) % 1500) / 100.0  # 0-15s
                _iter_jitter = random.uniform(0.5, 2.0)
                await asyncio.sleep(max(0.1, seconds_left + _tag_offset + _iter_jitter))
                if not self.time_enabled:
                    break
                now = self._clock_now()
                if now.minute != last_minute:
                    last_minute = now.minute
                    await self._set_profile(self.base_name, self._clock_text(now))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در name_loop (نادیده گرفته شد، ادامه‌ می‌دهد): {e}")
                await asyncio.sleep(5)

    async def _set_bio(self, about: str):
        # از _bg_request استفاده می‌کند (نگاه کن به توضیح _set_profile).
        # تلگرام برای بیوی اکانت‌های معمولی (غیرپرمیوم) سقف ۷۰ کاراکتری دارد.
        await self._bg_request(
            UpdateProfileRequest(about=about[:70]),
            label="بیو",
        )

    async def _bio_loop(self):
        last_minute = -1
        try:
            now = self._clock_now()
            combined = f"{self.base_bio} {self._clock_text(now, include_date=True)}".strip()
            await self._set_bio(combined)
            last_minute = now.minute
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"⚠️ [{self.tag}] خطای اولیه در bio_loop: {e}")

        while self.bio_enabled:
            try:
                now = self._clock_now()
                seconds_left = 60 - now.second - now.microsecond / 1_000_000
                # PATCH (v2.0.9 ANTI-BAN): jitter + tag-based offset مثل
                # _name_loop — الگوی synchronized برای ۱۰۰+ اکانت خطرناک
                # است. offset بر اساس tag پایدار ولی بین اکانت‌ها متفاوت.
                import hashlib as _hl
                _tag_offset = (int(_hl.md5(("bio_" + self.tag).encode()).hexdigest(), 16) % 1500) / 100.0
                _iter_jitter = random.uniform(0.5, 2.0)
                await asyncio.sleep(max(0.1, seconds_left + _tag_offset + _iter_jitter))
                if not self.bio_enabled:
                    break
                now = self._clock_now()
                if now.minute != last_minute:
                    last_minute = now.minute
                    combined = f"{self.base_bio} {self._clock_text(now, include_date=True)}".strip()
                    await self._set_bio(combined)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در bio_loop (نادیده گرفته شد، ادامه می‌دهد): {e}")
                await asyncio.sleep(5)

    async def _start_bio_loop(self):
        if self.bio_task:
            self.bio_task.cancel()
            await asyncio.gather(self.bio_task, return_exceptions=True)
        self.bio_task = asyncio.create_task(self._bio_loop())

    async def _stop_bio_loop(self):
        if self.bio_task:
            self.bio_task.cancel()
            await asyncio.gather(self.bio_task, return_exceptions=True)
            self.bio_task = None

    async def _sync_clock_state(self):
        """Apply clock settings written by the Mini App / panel (separate
        service, shared bot_states) without a restart — one shared state
        with dot commands. Called from the always-running presence loop."""
        try:
            st = get_all_state(self.tag) or {}
        except Exception:
            return
        if not st:
            return
        changed = False
        if "clock_base" in st:
            v = normalize_clock_base(st.get("clock_base"))
            if v != getattr(self, "clock_base", None):
                self.clock_base = v; changed = True
        for key, attr, cast in (
                ("clock_hour12", "clock_hour12", bool),
                ("clock_show_date", "clock_show_date", bool),
                ("current_font", "current_font", str),
                ("clock_separator", "clock_separator", str),
                ("base_name", "base_name", str),
                ("base_bio", "base_bio", str)):
            if key in st and st[key] is not None:
                v = cast(st[key])
                if v != getattr(self, attr, None):
                    setattr(self, attr, v); changed = True
        want_time = st.get("time_enabled")
        if want_time is not None and bool(want_time) != bool(self.time_enabled):
            self.time_enabled = bool(want_time); changed = True
            if self.time_enabled:
                await self._start_time_loops()
            else:
                await self._stop_time_loops()
                try:
                    await self._set_profile(self.base_name, "")
                except Exception:
                    pass
        want_bio = st.get("bio_enabled")
        if want_bio is not None and bool(want_bio) != bool(self.bio_enabled):
            self.bio_enabled = bool(want_bio); changed = True
            if self.bio_enabled:
                await self._start_bio_loop()
            else:
                await self._stop_bio_loop()
                try:
                    await self._set_bio(self.base_bio)
                except Exception:
                    pass
        # بقیه‌ی تاگل‌های bot_states هم همین‌جا همگام می‌شوند تا تغییر
        # از مینی‌اپ/پنل (سرویس جدا) بدون ری‌استارت روی سلف زنده اعمال
        # شود — قبلاً فقط ساعت همگام بود و خاموش‌کردن سلف از مینی‌اپ
        # در حالت سرویس جدا تا ری‌استارت هیچ اثری نداشت.
        for _key in ("auto_read_pv", "auto_read_group",
                     "auto_read_channel", "silence_all",
                     "login_code_guard"):
            if _key in st and st[_key] is not None:
                _v = bool(st[_key])
                if _v != bool(getattr(self, _key, False)):
                    setattr(self, _key, _v); changed = True
        if st.get("tabchi_running") is False and self.tabchi_enabled:
            self.tabchi_enabled = False
            await self._pause_tabchi_task()
            changed = True
        elif st.get("tabchi_running") is True and not self.tabchi_enabled:
            # Mini App/panel turned tabchi on (shared bot_states):
            # reload the selected message and start, same as the dot
            # command — previously only turning OFF synced live.
            self.tabchi_chat = st.get("tabchi_chat", self.tabchi_chat)
            self.tabchi_text = st.get("tabchi_text", self.tabchi_text)
            self.tabchi_media = st.get("tabchi_media", self.tabchi_media)
            try:
                self.tabchi_interval = max(
                    5, min(1440, int(st.get("tabchi_interval")
                                     or self.tabchi_interval)))
            except (TypeError, ValueError):
                pass
            if self.enabled and self.tabchi_chat and (
                    self.tabchi_text or (self.tabchi_media
                                         and os.path.exists(
                                             self.tabchi_media))):
                self.tabchi_enabled = True
                await self._start_tabchi()
                changed = True
        want_enabled = st.get("enabled")
        if want_enabled is not None and bool(want_enabled) != bool(self.enabled):
            if want_enabled:
                self.enabled = True
            else:
                await self._power_off_full()
            changed = True
        if changed and (self.time_enabled or self.bio_enabled):
            try:
                await self.refresh_clock()
            except Exception:
                pass

    async def _presence_loop(self):
        """
        حلقه‌ی حضور — همیشه از لحظه‌ی اتصال اجرا می‌شود:
        - online (همیشه آنلاین): هر ~۵۰ ثانیه offline=False تا حتی
          وقتی کاربر آفلاین است، آنلاین دیده شود.
        - offline (همیشه آفلاین): دوره‌ای و صریح offline=True تا حتی
          وقتی آنلاین/متصل است، آفلاین دیده شود.
        - normal: هیچ وضعیت اجباری فرستاده نمی‌شود؛ تلگرام تصمیم می‌گیرد.

        تیک حلقه ۵ ثانیه است تا تغییر حالت از مینی‌اپ/پنل/دستور سریع
        اعمال شود، ولی خودِ آپدیت وضعیت فقط سر موعدش فرستاده می‌شود
        (با jitter ضدبن). تغییر حالت، موعد را صفر می‌کند تا وضعیت
        تازه بلافاصله اعلام شود.
        """
        _next_due = 0.0
        _last_mode = None
        while True:
            try:
                # Official API mode (§14): shared mode set from Mini
                # App / panel / dot command. This service owns the
                # live Telethon session, so it logs itself out here;
                # only the official Bot API remains. Telegram decides
                # when its unofficial-client warning clears.
                try:
                    from cianet.core import DB_PATH as _cm_db
                    from cianet import miniapp_api as _cm_ma
                    _cm_owner = self._owner_uid()
                    if _cm_owner and _cm_ma.get_connection_mode(
                            _cm_db, _cm_owner) == "official":
                        from cianet.session_mode import (
                            terminate_self_sessions as _cm_term)
                        await _cm_term(self.client)
                        # Session is terminated server-side; now stop
                        # the local runtime too instead of leaving a
                        # logged-out zombie that reconnect-loops.
                        try:
                            from cianet.core import (
                                ensure_stopped as _cm_stop)
                            asyncio.create_task(_cm_stop(
                                self.tag, "official_mode"))
                        except Exception:
                            pass
                        return
                except Exception:
                    pass
                # Shared enabled flag: Mini App / panel toggles write
                # bot_states from another process; _sync_clock_state
                # below applies it within seconds — turning OFF must
                # go through _power_off_full (stop clock/tabchi/
                # tracker/...), so do NOT pre-set self.enabled here:
                # that made want_enabled == enabled and the full
                # power-off never ran for panel/Mini App turn-offs.
                mode = self._sync_presence_mode()
                await self._sync_clock_state()
                if mode != _last_mode:
                    _prev_mode = _last_mode
                    _last_mode = mode
                    _next_due = 0.0
                    if mode == "normal" and _prev_mode == "offline":
                        await self._bg_request(
                            UpdateStatusRequest(offline=False),
                            label="حضور عادی")
                now = time.time()
                if mode in ("online", "offline") and now >= _next_due:
                    result = await self._bg_request(
                        UpdateStatusRequest(offline=(mode == "offline")),
                        label="حضور آنلاین" if mode == "online" else "حضور آفلاین",
                    )
                    if result is None and (
                            not self.client or not self.client.is_connected()):
                        _next_due = now + 5
                    elif mode == "online":
                        _next_due = now + 50 + random.uniform(-10, 10)
                    else:
                        _next_due = now + 180 + random.uniform(-20, 20)
                await asyncio.sleep(5)
            except (errors.AuthKeyError, errors.AuthKeyDuplicatedError):
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در presence_loop (ادامه می‌دهد): {e}")
                await asyncio.sleep(10)

    async def _preserve_offline(self) -> None:
        """
        اگر حالت حضور «همیشه آفلاین» باشد، بلافاصله وضعیت آفلاین را
        دوباره صریح اعلام می‌کند. بعد از هر پیام خروجی صدا زده می‌شود
        (از طریق wrapper در _install_offline_preserving_sends) تا
        پنجره‌ی «آنلاین دیده‌شدن» که تلگرام بعد از هر send ایجاد
        می‌کند، به چند میلی‌ثانیه محدود شود.
        """
        if self._sync_presence_mode() != "offline":
            return
        if not self.client or not self.client.is_connected():
            return
        try:
            await asyncio.wait_for(
                self.client(UpdateStatusRequest(offline=True)), timeout=15
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    async def _wait_outbound_cooldown(self) -> None:
        """انتظار هوشمند (warmup-aware) برای عبور از فاصله‌ی اجباری _gate_outbound قبل از ارسال فایل."""
        now = time.time()
        if self._flood_until and now < self._flood_until:
            await asyncio.sleep(max(0.0, self._flood_until - now) + 0.1)
            now = time.time()
        cd = OUT_COOLDOWN_SEC / (WARMUP_RATE_MULTIPLIER if now < self._warmup_until else 1.0)
        if self._out_last_ts and (now - self._out_last_ts) < cd:
            await asyncio.sleep(cd - (now - self._out_last_ts) + 0.05)

    def _gate_outbound(self) -> bool:
        """v2.9.1: قبل از هر send_message/file صدا زده می‌شه.
        برمی‌گردونه True اگه مجاز باشه، False اگه باید skip بشه.

        سه چک:
        ۱. flood_until: اگه در FloodWait recovery هستیم، همه‌چیز block
        ۲. daily cap: OUT_DAILY_MAX پیام در روز
        ۳. cooldown: OUT_COOLDOWN_SEC بین پیام‌ها
        (در warmup: نرخ‌ها با WARMUP_RATE_MULTIPLIER ضرب می‌شن)
        """
        import time as _t
        now = _t.time()
        # flood recovery
        if self._flood_until and now < self._flood_until:
            return False
        # daily window reset
        if not self._out_window_start or (now - self._out_window_start) > 86400:
            self._out_window_start = now
            self._out_today = 0
        # daily cap (reduced during warmup)
        cap = int(OUT_DAILY_MAX * (WARMUP_RATE_MULTIPLIER if now < self._warmup_until else 1.0))
        if self._out_today >= cap:
            return False
        # cooldown (longer during warmup)
        cd = OUT_COOLDOWN_SEC / (WARMUP_RATE_MULTIPLIER if now < self._warmup_until else 1.0)
        if self._out_last_ts and (now - self._out_last_ts) < cd:
            return False
        # all checks passed — update counters
        self._out_today += 1
        self._out_last_ts = now
        return True

    def _install_offline_preserving_sends(self) -> None:
        """
        send_message و send_file روی نمونه‌ی کلاینت را می‌پیچد تا بعد از هر
        ارسال، _preserve_offline اجرا شود. به‌جای پچ‌زدن تک‌تک محل‌های ارسال
        (ردیاب، پاسخ‌های خودکار، تبچی، دایس و...)، این یک نقطه‌ی مرکزی است
        که همه‌ی ارسال‌های *فعلی و آینده* را پوشش می‌دهد — و از یک‌بار نصب
        بودنش مطمئن می‌شود تا ری‌استارت/استارت مجدد اکانت، wrapper تکراری
        نسازد.

        نکته: این wrapper فقط فراخوانی‌های صریح client.send_message /
        client.send_file در کد خودِ پروژه را می‌گیرد (مسیرهای داخلی Telethon
        از متدهای دیگری استفاده می‌کنند) — که دقیقاً همان چیز موردنیاز است.
        """
        client = self.client
        if client is None or getattr(client, "_offline_wrap_installed", False):
            return
        orig_send_message = client.send_message
        orig_send_file = client.send_file

        async def _notify_ratelimit_drop(kind: str):
            now_ts = time.time()
            # v2.23.9 (AUDIT-47 51-e#6): نوشتنِ مرده حذف شد — _last_ratelimit_drop_ts
            # در کل کدبیس خوانده نمی‌شد (متغیرِ مؤثر _last_ratelimit_notif_ts است).
            print(
                f"⚠️ [ratelimit:{self.tag}] ارسال ({kind}) به دلیل محدودیت نرخ/ضدبن متوقف شد "
                f"(out_today={self._out_today}, flood_until={self._flood_until:.0f})"
            )
            last_notif = getattr(self, "_last_ratelimit_notif_ts", 0.0)
            if now_ts - last_notif >= 60.0:
                self._last_ratelimit_notif_ts = now_ts
                try:
                    await orig_send_message(
                        "me",
                        f"⚠️ [ضدبن/محدودیت نرخ] یک پیام خروجی ({kind}) به دلیل سقف ارسال یا فاصله‌ی ضدبن متوقف شد."
                    )
                except Exception:
                    pass

        async def wrapped_send_message(*args, **kwargs):
            # v2.23.5 (AUDIT-43 43-c#6): دایس از گیتِ outbound عبور می‌کند —
            # سه تلاشِ هر دور با gather هم‌زمان صدا زده می‌شوند و گیتِ
            # cooldown ۱ثانیه‌ای، تلاش‌های ۲و۳ را بی‌صدا می‌کشت (~۱ دایس به‌جای
            # ۳ در هر دور = بازی‌های ۳ برابر طولانی‌تر + AttributeError در
            # پاکسازیِ losers چون None نه Exception بود). دایس به «me» می‌رود
            # (Saved Messages) پس نرخ‌گیری واقعی روی دیگران اثر ندارد.
            # v2.23.9 (AUDIT-47 51-e#3): ContextVar به‌جای getattrِ پرچمِ نمونه.
            if not _DICE_GATE_BYPASS.get() and not self._gate_outbound():
                await _notify_ratelimit_drop("message")
                return None
            result = await orig_send_message(*args, **kwargs)
            await self._preserve_offline()
            return result

        async def wrapped_send_file(*args, **kwargs):
            # کارت قیمت دستور خود کاربر است؛ گیت ضدبن نباید آن را
            # بیندازد و هشدار اسپم بسازد (مثل دایس به Saved).
            if not _DICE_GATE_BYPASS.get() and not self._gate_outbound():
                await _notify_ratelimit_drop("file")
                return None
            result = await orig_send_file(*args, **kwargs)
            await self._preserve_offline()
            return result

        client.send_message = wrapped_send_message
        client.send_file = wrapped_send_file
        client._offline_wrap_installed = True

    async def _start_presence_loop(self):
        if self.online_task:
            self.online_task.cancel()
            # همان فیکس _start_time_loops/_start_bio_loop: صبر می‌کنیم تا
            # تسک قدیمی واقعاً تمام شود قبل از ساخت تسک جدید، تا برای یک
            # لحظه دو نسخه از _presence_loop هم‌زمان زنده نمانند.
            await asyncio.gather(self.online_task, return_exceptions=True)
        self.online_task = asyncio.create_task(self._presence_loop())

    async def _stop_presence_loop(self):
        if self.online_task:
            self.online_task.cancel()
            await asyncio.gather(self.online_task, return_exceptions=True)
            self.online_task = None

    async def _tabchi_loop(self):
        """
        از یک timestamp مطلق (self.tabchi_next_run_at) استفاده می‌شود که در
        DB هم persist می‌شود، به‌جای sleep(interval) از صفر در هر بار اجرا.
        این یعنی هر بار reconnect رخ می‌دهد (که این تسک را cancel و از نو
        می‌سازد)، از سرگیری فقط باقی‌مانده‌ی واقعی زمان را می‌خوابد، نه کل
        فاصله را از نو — وگرنه در قطعی‌های مکرر تبچی هرگز به مرحله‌ی واقعیِ
        ارسال نمی‌رسید.
        """
        while True:
            try:
                now = time.time()
                if self.tabchi_next_run_at is None:
                    self.tabchi_next_run_at = now + self.tabchi_interval * 60
                    self._persist(tabchi_next_run_at=self.tabchi_next_run_at)

                remaining = max(0.0, self.tabchi_next_run_at - now)
                if remaining > 0:
                    await asyncio.sleep(remaining)

                if not self.tabchi_chat:
                    await asyncio.sleep(5)
                    continue

                if self.tabchi_media and os.path.exists(self.tabchi_media):
                    await asyncio.wait_for(
                        self.client.send_file(
                            self.tabchi_chat,
                            self.tabchi_media,
                            caption=self.tabchi_text or None
                        ),
                        timeout=120,
                    )
                elif self.tabchi_text:
                    await asyncio.wait_for(
                        self.client.send_message(self.tabchi_chat, self.tabchi_text),
                        timeout=20,
                    )
                else:
                    print(f"⚠️ [{self.tag}] تبچی: نه متن و نه رسانه‌ی معتبر موجود است — این دور رد شد")

                # PATCH (v2.0.9 ANTI-BAN): قبلاً `interval * 60` ثابت بود
                # — دو reseller با همون interval دقیقاً هم‌زمان fire می‌کردن.
                # حالا jitter ±10% اضافه شده. jitter با _persist هم کار
                # می‌کنه چون فقط next_run_at رو جابجا می‌کنه، نه interval رو.
                _jitter = self.tabchi_interval * 60 * random.uniform(-0.1, 0.1)
                self.tabchi_next_run_at = time.time() + self.tabchi_interval * 60 + _jitter
                self._persist(tabchi_next_run_at=self.tabchi_next_run_at)
            except asyncio.CancelledError:
                raise
            except errors.FloodWaitError as e:
                import time as _t
                self._flood_until = _t.time() + (e.seconds or 30) + FLOOD_RECOVER_GRACE
                print(f"⏳ [{self.tag}] FloodWait {e.seconds}s در tabchi")
                await asyncio.sleep((e.seconds or 30) + 5)
                _jitter = self.tabchi_interval * 60 * random.uniform(-0.1, 0.1)
                self.tabchi_next_run_at = time.time() + self.tabchi_interval * 60 + _jitter
                self._persist(tabchi_next_run_at=self.tabchi_next_run_at)
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا در tabchi_loop (ادامه می‌دهد): {e}")
                await asyncio.sleep(5)

    async def _start_tabchi(self):
        if self.tabchi_task:
            # مهم: اول await واقعیِ تسک قبلی (تا کاملاً تمام شود)، بعد ساخت
            # تسک جدید — بدون await، لوپ تبچی قبلی هنوز در حال اجراست و دو
            # تسک هم‌زمانِ تبچی (تکرارِ ارسال) ممکن می‌شود.
            self.tabchi_task.cancel()
            await asyncio.gather(self.tabchi_task, return_exceptions=True)
            self.tabchi_task = None
        self.tabchi_task = asyncio.create_task(self._tabchi_loop())

    async def _pause_tabchi_task(self) -> None:
        """
        فقط تسکِ در حال اجرای تبچی را cancel می‌کند — بدون پاک‌کردن پیکربندی
        و بدون حذف فایل رسانه از دیسک. باید هنگام reconnect/ریستارت استفاده
        شود، جایی که هدف فقط رهاسازی موقت تسک قبل از ساخت client جدید است.

        تفاوت با _stop_tabchi(): آن تابع برای فرمان صریح «تبچی خاموش» است و
        عمداً همه‌چیز (از جمله فایل رسانه) را پاک می‌کند.
        """
        if self.tabchi_task:
            self.tabchi_task.cancel()
            await asyncio.gather(self.tabchi_task, return_exceptions=True)
            self.tabchi_task = None

    async def _stop_tabchi(self):
        """
        توقف کامل و مخرب تبچی — فقط برای فرمان صریح «تبچی خاموش» استفاده شود.
        فایل رسانه از دیسک حذف می‌شود و کل پیکربندی پاک می‌شود.
        """
        await self._pause_tabchi_task()
        if self.tabchi_media and os.path.exists(self.tabchi_media):
            try:
                os.remove(self.tabchi_media)
            except Exception:
                pass
        self.tabchi_media = None
        self.tabchi_text = ""
        self.tabchi_chat = None
        self.tabchi_enabled = False
        self.tabchi_next_run_at = None

    async def _power_off_full(self) -> None:
        """خاموش‌سازی کامل سلف‌بات و توقف همه‌ی حلقه‌ها و فلگ‌های پس‌زمینه."""
        was_bio_enabled = self.bio_enabled
        self.enabled = False
        self.time_enabled = False
        self.online_enabled = False
        self.bio_enabled = False
        self.auto_read_pv = False
        self.auto_read_group = False
        self.auto_read_channel = False
        self.silence_all = False
        self.silence_pv = {}
        self.enemies = {}
        self._persist_enemies()
        await self._stop_time_loops()
        # خاموش‌سازی کامل: حضور آفلاین صریح + ردیاب خاموش در هر سه جا
        await self._set_presence_mode("offline")
        self._set_tracker_enabled(False)
        await self._stop_bio_loop()
        await self._stop_tabchi()
        await self._set_profile(self.base_name, "")
        if was_bio_enabled:
            try:
                await self._set_bio(self.base_bio)
            except Exception:
                pass
        self._clear_tracker_cache()
        set_state(self.tag, "silence_pv", json.dumps({}))
        self._persist(
            enabled=False, time_enabled=False, online_enabled=False,
            presence_mode="offline",
            bio_enabled=False,
            auto_read_pv=False, auto_read_group=False, auto_read_channel=False,
            silence_all=False, tracker_enabled=False,
            tabchi_running=False, tabchi_chat=None, tabchi_text="", tabchi_media=None,
            tabchi_next_run_at=None,
        )

    async def _apply_plain_message(self, event, text: str):
        """پیام عادی (بدون نقطه): هرگز دستور نیست.

        فقط دو اثر سراسریِ روشن روی آن اعمال می‌شود: قالب پیام و
        ترجمه‌ی خودکار. مدیا/فوروارد/via-bot دست نمی‌خورد.
        """
        try:
            _msg = getattr(event, "message", None)
            if (getattr(_msg, "media", None)
                    or getattr(_msg, "fwd_from", None)
                    or getattr(_msg, "via_bot_id", None)):
                return
            from cianet.core import DB_PATH as _db
            from cianet import miniapp_api as _api
            _out = text
            _tr = _api.get_translate_settings(_db, event.sender_id)
            if _tr.get("enabled"):
                try:
                    from cianet.phase2 import translate_text as _translate
                    _out = await asyncio.wait_for(
                        asyncio.to_thread(_translate, text, _tr["out_lang"]),
                        timeout=20)
                except Exception:
                    _out = text
            _mode = _api.get_format_modes(_db, event.sender_id)
            if _mode:
                await event.edit(
                    _api.wrap_format_html(_out, _mode), parse_mode="html")
            elif _out != text:
                await event.edit(_out)
        except Exception:
            pass

    async def _handle(self, event, text: str):
        if not text:
            return
        # دستور سلف فقط با نقطه کار می‌کند (درخواست کاربر 2026-12-11):
        # «.پنل» دستور است، «پنل» پیام عادی است و هیچ قابلیتی را
        # فعال نمی‌کند. پیام بدون نقطه فقط قالب/ترجمه‌ی خودکارِ
        # سراسری را می‌گیرد و برمی‌گردد.
        text, _dot_prefixed = _strip_command_prefix(text)
        if not text:
            return
        if not _dot_prefixed:
            if self.enabled:
                await self._apply_plain_message(event, text)
            return
        # سلف خاموش: هیچ دستور/قابلیتی اجرا نمی‌شود — فقط
        # «.سلف روشن» و «.پنل» (برای روشن‌کردن دوباره) و مسیر
        # تایید خاموش‌کردن. بقیه پیام واضح «سلف خاموش است» می‌گیرند.
        if not self.enabled and text not in (
                "سلف روشن", "سلف خاموش", "سلف خاموش تایید",
                "سلف خاموش لغو", "پنل", "panel"):
            try:
                await event.edit(
                    "⚪ **سلف خاموش است** — هیچ قابلیتی کار نمی‌کند.\n"
                    "روشن‌کردن: `.سلف روشن` یا `.پنل`")
            except Exception:
                pass
            return
        # ─── خروجی HTML چت (آیتم ۷) ──────────────────────────────
        # قبل از گیت گروه: در گروه فقط با ریپلای کار می‌کند و فایل
        # به پیوی ربات می‌رود (داخل گروه هیچ‌چیز نشان داده نمی‌شود).
        try:
            from cianet.chat_export import (
                is_delete_archive_command, is_export_command)
            if is_export_command(text):
                await self._handle_chat_export_cmd(event)
                return
            if is_delete_archive_command(text):
                await self._handle_chat_export_cmd(
                    event, delete_archive=True)
                return
        except Exception as _e:
            print(f"⚠️ [{self.tag}] خطا در دستور خروجی چت: {_e}")
            return
        if text == "پیشنهاد آهنگ" or text.startswith(
                ("جستجو آهنگ", "جستجوی آهنگ", "جستجو موزیک")):
            await self._handle_music_cmd(event, text)
            return
        if text.startswith(("آیدی عددی", "ایدی عددی",
                             "آیدی گروه", "ایدی گروه",
                             "آیدی کانال", "ایدی کانال")):
            await self._handle_chat_id_cmd(event, text)
            return
        # ─── شش قابلیت تازه (user_features) ───────────────────────
        # پاسخ کلمه‌ای، پیام زمان‌بندی، ذخیره استوری/عکس پروفایل،
        # آمار گروه، بکاپ تنظیمات و پاسخ آفلاین — فقط با نقطه،
        # قبل از گیت گروه. آمار گروه در همان گروه جواب می‌گیرد؛
        # بقیه در گروه/کانال خصوصی‌اند: پیام دستور پاک و پاسخ به
        # Saved Messages می‌رود تا تنظیمات کاربر در گروه لو نرود.
        try:
            from cianet import user_features as _uf_cmd
            if _uf_cmd.is_user_feature_command(text):
                from cianet.core import DB_PATH as _uf_db
                _uf_uid = event.sender_id or self._owner_uid()
                _in_group = bool(event.is_group or event.is_channel)
                _current_ref = str(event.chat_id) if _in_group else None
                _peer_ref = None
                if not _in_group and event.chat_id:
                    try:
                        _cid = int(event.chat_id)
                    except (TypeError, ValueError):
                        _cid = 0
                    # پیوی کاربر (نه Saved Messages خود سلف)
                    if _cid > 0 and _cid not in (
                            int(_uf_uid or 0), int(self.my_id or 0)):
                        _peer_ref = str(_cid)
                _uf_out = _uf_cmd.dispatch_user_feature_command(
                    _uf_db, _uf_uid, text,
                    current_chat_ref=_current_ref,
                    current_peer_ref=_peer_ref)
                if _uf_out is not None:
                    _uf_reply, _uf_action = _uf_out
                    _is_stats = bool(_uf_action and _uf_action.get(
                        "kind") == "group_stats")
                    if _uf_action and _uf_action.get("kind") == "story_save":
                        _req = _uf_action["request"]
                        _claimed = await asyncio.to_thread(
                            _uf_cmd.claim_story_request_by_id,
                            _uf_db, _req["id"])
                        if _claimed:
                            _spawn_bg(self._run_story_request(_claimed),
                                      f"story_save:{self.tag}")
                    if _uf_action and _uf_action.get(
                            "kind") == "group_admins":
                        if _uf_action.get("deliver") == "chat":
                            # در همان گروه: همان‌جا با نوار پیشرفت
                            # پرمیوم 0 تا 100 نشان داده می‌شود
                            _prog = self._wait_progress(
                                event,
                                "👑 در حال گرفتن ادمین‌های گروه…")
                            try:
                                _data = await asyncio.wait_for(
                                    self._compute_group_admins(
                                        _uf_action["chat_ref"]),
                                    timeout=90)
                                _txt = _uf_cmd.format_group_admins_fa(
                                    _data)
                            except ValueError as _ve:
                                _txt = f"❌ {_ve}"
                            except Exception:
                                _txt = (
                                    "❌ ادمین‌های گروه گرفته نشد: "
                                    "اکانتت به این گروه دسترسی ندارد.")
                            await _prog.stop()
                            try:
                                await event.edit(_txt)
                            except Exception:
                                try:
                                    await event.reply(_txt)
                                except Exception:
                                    pass
                            return
                        # با لینک/@یوزرنیم در هرجا: نتیجه پیوی ربات
                        _req = _uf_action["request"]
                        _claimed = await asyncio.to_thread(
                            _uf_cmd.claim_gadm_request_by_id,
                            _uf_db, _req["id"])
                        if _claimed:
                            _spawn_bg(
                                self._run_gadm_request(_claimed),
                                f"group_admins:{self.tag}")
                        if _in_group:
                            try:
                                await event.delete()
                            except Exception:
                                pass
                            try:
                                await self.client.send_message(
                                    "me", _uf_reply)
                            except Exception:
                                pass
                        else:
                            try:
                                await event.edit(_uf_reply)
                            except Exception:
                                await event.reply(_uf_reply)
                        return
                    if _is_stats:
                        try:
                            await event.edit(_uf_reply)
                        except Exception:
                            pass
                        try:
                            _stats = await asyncio.wait_for(
                                self._compute_gstats(
                                    _uf_action["chat_ref"],
                                    _uf_action["days"]), timeout=90)
                            _stats_text = _uf_cmd.format_group_stats_fa(
                                _stats, _stats.get("chat_title", ""))
                        except ValueError as _ve:
                            _stats_text = f"❌ {_ve}"
                        except Exception as _se:
                            _stats_text = self._gstats_error_fa(_se)
                        try:
                            await event.edit(_stats_text)
                        except Exception:
                            try:
                                await event.reply(_stats_text)
                            except Exception:
                                pass
                        return
                    if _in_group:
                        try:
                            await event.delete()
                        except Exception:
                            pass
                        try:
                            await self.client.send_message(
                                "me", _uf_reply)
                        except Exception:
                            pass
                    else:
                        try:
                            await event.edit(_uf_reply)
                        except Exception:
                            await event.reply(_uf_reply)
                    return
        except Exception as _uf_exc:
            print(f"⚠️ [{self.tag}] دستور قابلیت تازه: "
                  f"{type(_uf_exc).__name__}: {_uf_exc}")
        # ─── ترجمه خودکار + ترجمه ریپلای (2026-12-11) ─────────────
        # زبان مقصد از مینی‌اپ، دکمه پنل و دستور انتخاب می‌شود (یک
        # state مشترک DB). ترجمه خودکار روشن باشد، هر پیام عادی در
        # گروه/کانال/پیوی ترجمه‌شده ارسال می‌شود (در بخش قالب پایین).
        # خود دستورها هرگز ترجمه نمی‌شوند. قبل از گیت گروه است.
        try:
            _tr_parts = text.split()
            if _tr_parts and _tr_parts[0] in ("ترجمه", "translate"):
                from cianet.core import DB_PATH as _tr_db
                from cianet import miniapp_api as _tr_api
                from cianet.phase2 import (resolve_translate_lang as _tr_res,
                                           translate_text as _tr_text)
                _tr_rest = text.split(None, 1)[1].strip() if len(_tr_parts) > 1 else ""
                _tr_set = _tr_api.get_translate_settings(_tr_db, event.sender_id)
                _tr_status = (
                    "🌐 ترجمه خودکار: "
                    + ("🟢 روشن" if _tr_set["enabled"] else "⚪ خاموش")
                    + f" — زبان پیام‌هات: {_tr_set['out_lang_fa']}"
                    + f"\n↩️ زبان ترجمه ریپلای: {_tr_set['reply_lang_fa']}"
                    + "\n.ترجمه روشن · .ترجمه خاموش"
                    + "\n.ترجمه زبان انگلیسی · .ترجمه ریپلای زبان فارسی"
                    + "\nروی هر پیام ریپلای بزن: .ترجمه")
                if _tr_rest in ("روشن", "on", "فعال"):
                    _tr_set = _tr_api.set_translate_settings(
                        _tr_db, event.sender_id, enabled=True)
                    await event.edit(
                        "✅ ترجمه خودکار روشن شد — از حالا هر پیامی در "
                        f"گروه، کانال و پیوی بفرستی به "
                        f"«{_tr_set['out_lang_fa']}» ترجمه و ارسال می‌شود.\n"
                        "عوض‌کردن زبان: .ترجمه زبان پشتو\n"
                        "خاموش: .ترجمه خاموش")
                    return
                if _tr_rest in ("خاموش", "off", "غیرفعال"):
                    _tr_api.set_translate_settings(
                        _tr_db, event.sender_id, enabled=False)
                    await event.edit("✅ ترجمه خودکار خاموش شد — پیام‌ها عادی ارسال می‌شود.")
                    return
                if _tr_rest in ("وضعیت", "status"):
                    await event.edit(_tr_status)
                    return
                _tr_lang_arg = None
                _tr_field = None
                if _tr_rest.startswith("زبان "):
                    _tr_field, _tr_lang_arg = "out_lang", _tr_rest[5:].strip()
                elif _tr_rest.startswith("ریپلای زبان "):
                    _tr_field = "reply_lang"
                    _tr_lang_arg = _tr_rest[len("ریپلای زبان "):].strip()
                elif _tr_rest.startswith("ریپلای "):
                    _tr_field = "reply_lang"
                    _tr_lang_arg = _tr_rest[len("ریپلای "):].strip()
                if _tr_field:
                    _tr_code = _tr_res(_tr_lang_arg)
                    if not _tr_code:
                        await event.edit(
                            "❌ زبان را نشناختم — اسم زبان یا کدش را "
                            "بنویس، مثل: .ترجمه زبان انگلیسی")
                        return
                    _tr_set = _tr_api.set_translate_settings(
                        _tr_db, event.sender_id, **{_tr_field: _tr_code})
                    if _tr_field == "out_lang":
                        await event.edit(
                            f"✅ زبان ترجمه خودکار شد «{_tr_set['out_lang_fa']}»"
                            + (" — روشن است و روی همه پیام‌هات اعمال می‌شود."
                               if _tr_set["enabled"] else
                               " — برای فعال‌کردن: .ترجمه روشن"))
                    else:
                        await event.edit(
                            f"✅ زبان ترجمه ریپلای شد «{_tr_set['reply_lang_fa']}»"
                            " — روی هر پیام ریپلای بزن: .ترجمه")
                    return
                # ترجمه ریپلای: .ترجمه (یا .ترجمه <زبان>) روی پیام دیگر
                _tr_reply_lang = _tr_res(_tr_rest) if _tr_rest else None
                if getattr(event, "is_reply", False) and (
                        not _tr_rest or _tr_reply_lang):
                    _tr_target = _tr_reply_lang or _tr_set["reply_lang"]
                    try:
                        _tr_msg = await event.get_reply_message()
                    except Exception:
                        _tr_msg = None
                    _tr_src = ""
                    if _tr_msg is not None:
                        _tr_src = (getattr(_tr_msg, "raw_text", None)
                                   or getattr(_tr_msg, "text", None)
                                   or getattr(_tr_msg, "message", None) or "")
                    if not str(_tr_src).strip():
                        await event.edit("❌ پیام ریپلای‌شده متن ندارد.")
                        return
                    try:
                        _tr_out = await asyncio.wait_for(
                            asyncio.to_thread(_tr_text, str(_tr_src),
                                              _tr_target), timeout=20)
                    except Exception as _tr_exc:
                        await event.edit(f"❌ {str(_tr_exc)[:200]}")
                        return
                    await event.edit(f"🌐 {_tr_out}")
                    return
                if not _tr_rest:
                    await event.edit(_tr_status)
                    return
                # .ترجمه متن / .ترجمه <زبان> متن → دیسپچ فاز ۲ پایین
        except Exception:
            pass
        # ─── حالت قالب سراسری (UPGRADE_PLAN §32) ──────────────────
        # هر قالبی روشن باشد (نقل‌قول/بولد/کج/زیرخط/خط‌خورده/مونو/
        # اسپویلر) روی همه‌ی پیام‌های ارسالی در همه‌ی چت‌ها — گروه،
        # کانال و پیوی — اعمال می‌شود تا وقتی خاموش شود. حالت در DB
        # ذخیره است؛ مینی‌اپ، دکمه‌ی پنل و دستور نقطه‌دار یک state
        # مشترک دارند. این بخش قبل از گیت گروه است تا گروه‌ها هم
        # پوشش داده شوند. دستورها هرگز قالب نمی‌گیرند.
        try:
            from cianet.core import DB_PATH as _fmt_db
            from cianet import miniapp_api as _fmt_api
            _fmt_parts0 = text.split()
            _fmt_cmd = None
            if _fmt_parts0 and _fmt_parts0[0] in ("قالب", "format"):
                _fmt_cmd = _fmt_parts0[1] if len(_fmt_parts0) > 1 else ""
            elif (len(_fmt_parts0) == 2
                    and _fmt_parts0[0] in _FORMAT_CMDS
                    and _fmt_parts0[1] in ("روشن", "خاموش", "on", "off")):
                if _fmt_parts0[1] in ("روشن", "on"):
                    _fmt_cmd = _fmt_parts0[0]
                else:
                    # خاموش‌کردن یک قالب فقط وقتی همان قالب فعال است
                    # قالب سراسری را برمی‌دارد؛ قالب دیگری را خاموش نمی‌کند.
                    _want_off = _fmt_api.normalize_format_mode(_fmt_parts0[0])
                    _fmt_cmd = "off:" + (_want_off or "")
            if _fmt_cmd is not None:
                if _fmt_cmd == "":
                    _cur_modes = _fmt_api.get_format_modes(
                        _fmt_db, event.sender_id)
                    _fmt_states = " | ".join(
                        ("🟢 " if _m in _cur_modes else "⚪ ")
                        + _fmt_api.FORMAT_MODE_FA[_m]
                        + (" روشن" if _m in _cur_modes else " خاموش")
                        for _m in ("quote", "spoiler", "mono", "italic",
                                   "bold", "underline", "strike"))
                    await event.edit(
                        "🎨 قالب‌های پیام (هرکدام کلید خودش را دارد):\n"
                        + _fmt_states + "\n"
                        "روشن کردن: .قالب بولد | .قالب نقل‌قول | .قالب اسپویلر\n"
                        "خاموش کردن یکی: .بولد خاموش — همه: .قالب خاموش\n"
                        "قالب‌های روشن روی همه‌ی پیام‌ها در گروه، کانال و پیوی اعمال می‌شود.")
                elif _fmt_cmd.startswith("off:"):
                    _modes = _fmt_api.get_format_modes(
                        _fmt_db, event.sender_id)
                    _off = _fmt_cmd[4:]
                    if _off in _modes:
                        _modes.remove(_off)
                        _fmt_api.set_format_modes(
                            _fmt_db, event.sender_id, _modes)
                    await event.edit(
                        "✅ قالب «" + _fmt_api.FORMAT_MODE_FA.get(_off, _off)
                        + "» خاموش شد؛ بقیه‌ی قالب‌های روشن سر جایشان‌اند.")
                elif _fmt_cmd in ("خاموش", "off", "none", "عادی"):
                    _fmt_api.set_format_modes(_fmt_db, event.sender_id, [])
                    await event.edit(
                        "✅ همه‌ی قالب‌های پیام خاموش شد — پیام‌ها عادی ارسال می‌شود.")
                else:
                    _canon = _fmt_api.normalize_format_mode(_fmt_cmd)
                    if not _canon:
                        await event.edit(
                            "❌ قالب را نشناختم — بولد، کج، زیرخط، "
                            "خط‌خورده، مونو، نقل‌قول، اسپویلر")
                    else:
                        _modes = _fmt_api.get_format_modes(
                            _fmt_db, event.sender_id)
                        if _canon not in _modes:
                            _modes.append(_canon)
                            _fmt_api.set_format_modes(
                                _fmt_db, event.sender_id, _modes)
                        await event.edit(
                            "✅ قالب «" + _fmt_api.FORMAT_MODE_FA[_canon]
                            + "» روشن شد — مستقل از بقیه، روی همه‌ی "
                            "پیام‌هایت در گروه، کانال و پیوی اعمال می‌شود.\n"
                            "خاموش کردن همین: ." + _fmt_cmd + " خاموش")
                return
            # یک‌بارمصرف: .بولد سلام — در گروه هم کار می‌کند.
            if len(_fmt_parts0) >= 2 and _fmt_parts0[0] in _FORMAT_CMDS:
                _tag0 = _FORMAT_CMDS[_fmt_parts0[0]]
                await event.edit(
                    _fmt_api.wrap_format_html(
                        text.split(None, 1)[1],
                        _fmt_api.normalize_format_mode(_fmt_parts0[0])),
                    parse_mode="html")
                return
        except Exception:
            pass
        # ᵛ¹ˑ⁵: .چرخ شانس — در گروه مثل گیف می‌چرخد (ادیت فریم‌به‌فریم
        # روی همان پیام) و جایزه روز اشتراک است؛ همان منطق مشترک
        # مینی‌اپ (core.spin_wheel_subscription، روزی یک بار).
        if _dot_prefixed and text == "چرخ شانس" and self.enabled:
            try:
                from cianet.core import spin_wheel_subscription as _spin
                _res = _spin(event.sender_id)
                if _res.get("already"):
                    await event.edit(
                        "🎡 امروز قبلاً چرخاندی! جایزه امروزت: "
                        + str(_res.get("prize") or "")
                        + "\nفردا دوباره بیا 🍀")
                    return
                _days = [1, 2, 3, 5, 7, 10, 15, 30]
                _spin_emoji = ["🎡", "🌀", "🎡", "✨"]
                for _i in range(10):
                    _hot = _days[_i % len(_days)]
                    _row = " · ".join(
                        ("【" + str(_d) + " روز】" if _d == _hot
                         else str(_d) + " روز") for _d in _days)
                    try:
                        await event.edit(
                            _spin_emoji[_i % len(_spin_emoji)]
                            + " **چرخ شانس می‌چرخد…**\n" + _row)
                    except Exception:
                        break
                    await asyncio.sleep(0.35)
                try:
                    await event.edit(
                        "🎡🎉 **چرخ ایستاد!**\n\n"
                        f"🏆 جایزه‌ات: **{_res.get('days')} روز اشتراک**\n"
                        f"📅 اشتراکت تا {_res.get('expire_date')} فعال است.")
                except Exception:
                    pass
                return
            except Exception:
                pass
        # UPGRADE_PLAN §9/§12 — دستورهای نقطه‌دار فاز ۲ (.ترجمه، .فونت،
        # .امتیاز، .یادآور، .افک …): اگر دستور فاز ۲ بود،
        # پاسخش روی همان پیام ادیت می‌شود و برمی‌گردیم؛ بقیه‌ی دستورها
        # مثل قبل ادامه می‌دهند. فقط وقتی دستور با نقطه بود. (ترجمه
        # ممکن است چند ثانیه شبکه بگیرد — تابع همگام است و خطایش فارسی
        # برمی‌گردد، نه exception.)
        if _dot_prefixed:
            try:
                from cianet.core import DB_PATH as _p2_db_path
                from cianet import phase2 as _p2mod
                if not getattr(self, "_p2_tables_ok", False):
                    _p2mod.ensure_phase2_tables(_p2_db_path)
                    self._p2_tables_ok = True
                _p2_reply = _p2mod.dispatch_phase2_command(
                    _p2_db_path, event.sender_id, "." + text)
                if _p2_reply:
                    try:
                        await event.edit(_p2_reply)
                    except Exception:
                        await event.reply(_p2_reply)
                    return
            except Exception:
                pass
        # UPGRADE_PLAN §4 — پنل در گروه/کانال: پیامِ دستور پاک و پنل به
        # Saved Messages می‌رود، هرگز داخل گروه پست نمی‌شود. این مسیریابی
        # قبل از گیتِ گروه انجام می‌شود تا «پنل» اصلاً به returnِ ساکتِ
        # گیت نرسد؛ «پنل» عمداً به _GROUP_SAFE_CMDS اضافه نشده است.
        # «راهنما» هم همان پنل است و همین مسیرِ خصوصی را می‌رود.
        if (event.is_group or event.is_channel) and text in ("پنل", "panel", "راهنما", "help") and (self.enabled or text in ("پنل", "panel")):
            try:
                await self._send_help_panel(
                    event, private=True,
                    help_only=text in ("راهنما", "help"))
            except Exception:
                pass
            return
        # فال حافظ: فقط با نقطه (.فال حافظ) — متن خوانای غزل + تعبیر در
        # همان چت (گروه هم می‌شود)؛ فقط API فال حافظ کاربر.
        _fal_cmd = " ".join(text.replace("‌", " ").split())
        if _fal_cmd in ("فال حافظ", "فال", "hafez fal", "fal hafez"):
            if not self.enabled:
                return
            try:
                await self._handle_hafez_fal_cmd(event)
            except Exception:
                _msg = ("🔮 فال حافظ فعلاً در دسترس نیست؛ "
                        "چند لحظه بعد دوباره تلاش کن.")
                try:
                    await event.edit(_msg)
                except Exception:
                    try:
                        await event.reply(_msg)
                    except Exception:
                        pass
            return
        # کانفینگ ساب رایگان: .کانفینگ — هر دو لینک ساب رایگان
        # بدون محدودیت (V2Ray/Hiddify/V2Box) در همان چت.
        if _fal_cmd in ("کانفینگ", "کانفینگ ساب", "ساب رایگان",
                        "کانفینگ ساب رایگان", "free sub", "config"):
            if not self.enabled:
                return
            try:
                await self._handle_free_sub_cmd(event)
            except Exception:
                pass
            return
        # ریپورتر: .ریپورتر @هدف کلاهبرداری تایید — همان صف مینی‌اپ/ربات؛
        # بدون «تایید» فقط راهنما و سهمیه نشان داده می‌شود و گزارشی
        # ارسال نمی‌شود.
        if text == "ریپورتر" or text.startswith("ریپورتر "):
            await self._handle_reporter_cmd(event, text)
            return
        # پاکسازی حساب‌های حذف‌شده: فقط با نقطه (گیت نقطه بالاتر
        # است)؛ در گروه خصوصی اجرا می‌شود و تایید جدا می‌خواهد.
        _cleanup_cmd = " ".join(
            text.replace("‌", " ").split())
        if _cleanup_cmd in (
                "حذف حذف شده ها", "پاکسازی حذف شده ها",
                "حذف حذف شده ها تایید", "پاکسازی حذف شده ها تایید"):
            if self.enabled:
                try:
                    await self._handle_deleted_cleanup_cmd(
                        event,
                        confirm=_cleanup_cmd.endswith("تایید"))
                except Exception:
                    pass
            return
        # حذف کانال/گروه بی‌فعالیت (پیش‌فرض ۲ ماه): فقط با نقطه؛
        # در گروه خصوصی اجرا می‌شود و تایید جدا می‌خواهد.
        _inactive_parsed = self._parse_inactive_cmd(_cleanup_cmd)
        if _inactive_parsed:
            if self.enabled:
                try:
                    _ik, _idays, _iconfirm = _inactive_parsed
                    await self._handle_inactive_cmd(
                        event, _ik, confirm=_iconfirm, days=_idays)
                except Exception:
                    pass
            return
        # M-11: دستورات مدیریتی سلف در چت‌های گروهی/کانال عمومی اجرا نشوند (مگر دستورات ریپلای/ابزار مجاز)
        _GROUP_SAFE_CMDS = {
            "پینگ", "ping", "تایم", "time", "ایدی", "بلاک", "آنبلاک", "ذخیره",
            "فوروارد", "مشخصات", "اطلاعات", "سنجاق", "دشمن روشن", "دشمن خاموش",
            "پیام حذف کرده", "پیام حذف‌شده", "پیام حذف شده",
            "پیام‌های حذف‌شده", "پیام های حذف شده", "حذف کرده",
            "پیام حذف کرد", "deleted messages", "deleted",
            "سکوت پیوی روشن", "سکوت پیوی خاموش", "انتخاب تبچی",
            # تبدیل عکس (§16) مثل «ذخیره» یک ابزارِ ریپلایِ بی‌خطر است
            "تبدیل به دایره", "تبدیل به استیکر", "تبدیل به گیف",
            *_DICE_MAP.keys(), *_PRICE_MAP.keys(), "طلا", "دلار", "افغانی",
            "تومان", "یورو", "پوند", "درهم", "لیر", "یوان", "ین", "ارز", "نرخ ارز",
        }
        _tool_prefixes = ("تبدیل ", "مبدل ", "آیپی", "آی پی", "ایپی",
                          "تست آیپی", "تست آی پی", "تست سرعت",
                          "سرعت اینترنت", "آب و هوا", "آب‌وهوا",
                          "هوا ", "کپی ", "فوروارد ", "ردیاب", "ضد حذف",
                          "آنلاین", "آفلاین", "افلاین", "حضور")
        _fiat_amount_cmd = bool(
            len(text.split()) == 2
            and text.split()[0] in ("دلار", "افغانی", "تومان", "یورو",
                                    "پوند", "درهم", "لیر", "یوان", "ین"))
        if (event.is_group or event.is_channel) and text not in _GROUP_SAFE_CMDS and parse_dice_target(text) is None and parse_price_command(text) is None and not _fiat_amount_cmd and not text.startswith(("حذف", "انتخاب تبچی", "ریپورتر") + _tool_prefixes):
            return

        parts = text.split()
        cmd = parts[0]  # فقط برای parts[1] در «حذف N» و پیام خطای انتهای تابع

        # سلف خاموش = هیچ دستور/قابلیتی اجرا نمی‌شود؛ فقط
        # «.سلف روشن» و «.پنل» (خواسته مالک 2026-12-14).
        _ALWAYS_ALLOWED = {
            "سلف روشن", "سلف خاموش", "سلف خاموش تایید",
            "سلف خاموش لغو", "پنل", "panel",
        }
        if not self.enabled and text not in _ALWAYS_ALLOWED:
            try:
                await event.edit(
                    "⚪ **سلف خاموش است** — هیچ قابلیتی کار نمی‌کند.\n"
                    "روشن‌کردن: `.سلف روشن` یا `.پنل`")
            except Exception:
                pass
            return

        try:
            # ─── قالب‌بندی پیام (UPGRADE_PLAN §11) ────────────
            # «.بولد سلام» / «.کج سلام» / «.اسپویلر سلام» … — بقیه‌ی متن با
            # HTML تلگرام قالب می‌گیرد و پیامِ دستور به همان قالب ادیت
            # می‌شود. متنِ کاربر escape می‌شود تا تگِ HTMLِ داخلِ آن اجرا
            # نشود. (فقط در چت‌هایی که گیتِ گروه اجازه می‌دهد؛ در گروه
            # این دستورها مثل بقیه‌ی دستورهای غیرمجاز رد می‌شوند.)
            _fmt_parts = text.split(None, 1)
            if len(_fmt_parts) == 2 and _fmt_parts[0] in _FORMAT_CMDS:
                import html as _html_lib
                _tag = _FORMAT_CMDS[_fmt_parts[0]]
                _body = _html_lib.escape(_fmt_parts[1])
                await event.edit(f"<{_tag}>{_body}</{_tag}>", parse_mode="html")
                return

            # ─── مبدل ارز / تست آی‌پی / آب‌وهوا (UPGRADE_PLAN §31) ──
            _tool_cmd = text.replace("‌", " ")
            if _tool_cmd.startswith(("تبدیل ", "مبدل ")) and \
                    text not in ("تبدیل به دایره", "تبدیل به استیکر",
                                 "تبدیل به گیف"):
                _prog = self._wait_progress(event, "⏳ دریافت نرخ ارز…")
                _aliases = {
                    "دلار": "USD", "usd": "USD", "افغانی": "AFN",
                    "afn": "AFN", "تومان": "IRT", "irt": "IRT",
                    "بیت کوین": "BTC", "بیت‌کوین": "BTC", "btc": "BTC",
                    "اتریوم": "ETH", "eth": "ETH", "تتر": "USDT",
                    "usdt": "USDT", "تون": "TON", "ton": "TON",
                    "ترون": "TRX", "trx": "TRX", "سولانا": "SOL",
                    "sol": "SOL", "طلا": "XAU", "xau": "XAU",
                }
                _body = _tool_cmd.split(None, 1)[1].strip()
                _fa_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                                           "01234567890123456789")
                _body = _body.translate(_fa_digits).replace(",", "")
                _m = re.match(
                    r"^([\d.]+)\s+(.+?)\s+به\s+(.+)$", _body)
                if not _m:
                    await _prog.stop()
                    await event.edit(
                        "ℹ️ مثال مبدل ارز:\n"
                        ".تبدیل 100 دلار به افغانی\n"
                        ".تبدیل 1000 افغانی به تومان\n"
                        ".تبدیل 1 بیت کوین به افغانی")
                    return
                _amount = float(_m.group(1))
                _from = _aliases.get(_m.group(2).strip().lower())
                _to = _aliases.get(_m.group(3).strip().lower())
                if not _from or not _to:
                    await _prog.fail(
                        "ارز را نشناختم — دلار، افغانی، تومان، "
                        "بیت کوین، اتریوم، تتر، تون، ترون، طلا")
                    return
                try:
                    from cianet import miniapp_api as _ma
                    _snap = await asyncio.wait_for(
                        asyncio.to_thread(_ma.fetch_converter), timeout=25)
                    _result = _ma.convert_amount(
                        _amount, _from, _to, _snap.get("unit_usd") or {})
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return
                if _result is None:
                    await _prog.fail("نرخ ارز در دسترس نیست.")
                    return
                _names = {"USD": "دلار", "AFN": "افغانی", "IRT": "تومان"}
                _lines = [
                    "💱 **مبدل ارز**\n",
                    f"{_amount:,.6g} {_names.get(_from, _from)} = "
                    f"**{_result:,.6g} {_names.get(_to, _to)}**",
                ]
                for _code in ("USD", "AFN", "IRT"):
                    _v = _ma.convert_amount(
                        _amount, _from, _code, _snap.get("unit_usd") or {})
                    if _v is not None:
                        _lines.append(
                            f"🔸 {_names[_code]}: {_v:,.6g}")
                if _snap.get("usd_afn"):
                    _lines.append(
                        f"\n۱ دلار = {_snap['usd_afn']:,.2f} افغانی")
                if _snap.get("usd_toman"):
                    _lines.append(
                        f"۱ دلار = {_snap['usd_toman']:,.0f} تومان")
                if _snap.get("afn_toman"):
                    _lines.append(
                        f"۱ افغانی = {_snap['afn_toman']:,.0f} تومان")
                _lines.append(f"\n🕒 {iran_now().strftime('%H:%M:%S')}")
                await _prog.finish("✅ نرخ ارز دریافت شد")
                await event.edit("\n".join(_lines))
                return

            if _tool_cmd in ("تست سرعت", "سرعت اینترنت",
                             "تست سرعت اینترنت", "speedtest"):
                # تست سرعت فقط در مینی‌اپ: سرعت گوشی/اتصال خود کاربر
                # سنجیده می‌شود، نه سرور — این دستور فقط راهنمایی می‌کند.
                await event.edit(
                    "🚀 **تست سرعت اینترنت**\n\n"
                    "تست سرعت فقط در مینی‌اپ است: "
                    "ابزارها ← تست سرعت اینترنت.\n"
                    "سرعت گوشی/اتصال خودت سنجیده می‌شود، نه سرور.")
                return

            if _tool_cmd in ("آیپی", "آی پی", "ایپی", "تست آیپی",
                             "تست آی پی") or \
                    _tool_cmd.startswith(("آیپی ", "آی پی ", "ایپی ",
                                          "تست آیپی ", "تست آی پی ")):
                _prog = self._wait_progress(event, "⏳ تست آی‌پی…")
                _parts_ip = _tool_cmd.split()
                _ip_arg = _parts_ip[-1] if len(_parts_ip) > 1 and \
                    re.fullmatch(r"[\d.:a-fA-F]+", _parts_ip[-1]) else None
                try:
                    from cianet import miniapp_api as _ma
                    _info = await asyncio.wait_for(
                        asyncio.to_thread(_ma.fetch_ip_info, _ip_arg),
                        timeout=25)
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return
                if not _info.get("ok"):
                    await _prog.fail(
                        str(_info.get("verdict_fa")
                                    or "اطلاعات آی‌پی دریافت نشد."))
                    return
                _label = ("آی‌پی سرور سلف" if not _ip_arg
                          else "آی‌پی درخواستی")
                _lines = [
                    f"🛡 **امنیت و اطلاعات آی‌پی** ({_label})\n",
                    f"آی‌پی: `{_info.get('ip')}`",
                    f"{_info.get('flag') or ''} کشور: "
                    f"{_info.get('country') or '—'}",
                    f"شهر: {_info.get('city') or '—'}",
                    f"منطقه: {_info.get('region') or '—'}",
                    f"زیپ‌کد: {_info.get('postal') or '—'}",
                    f"آدرس: {_info.get('address') or '—'}",
                    f"منطقه‌ی زمانی: {_info.get('timezone') or '—'}",
                    f"اینترنت: {_info.get('isp') or '—'}",
                    f"امنیت: {_info.get('security_level_fa') or '—'}"
                    + (f" — امتیاز {_info.get('security_score')}/۱۰۰"
                       if _info.get('security_score') is not None
                       else ""),
                    f"\n{_info.get('verdict_fa') or ''}",
                    "ℹ️ سرعت و آی‌پی گوشی شما فقط در مینی‌اپ (ابزارها ← "
                    "تست سرعت اینترنت) دیده می‌شود.",
                ]
                await _prog.finish("✅ اطلاعات آی‌پی دریافت شد")
                await event.edit("\n".join(_lines))
                return

            if _tool_cmd in ("آب و هوا", "هوا") or \
                    _tool_cmd.startswith(("آب و هوا ", "هوا ")):
                _prog = self._wait_progress(event, "⏳ دریافت آب‌وهوا…")
                if _tool_cmd.startswith("آب و هوا "):
                    _city_q = _tool_cmd[len("آب و هوا "):].strip()
                elif _tool_cmd.startswith("هوا "):
                    _city_q = _tool_cmd[len("هوا "):].strip()
                else:
                    _city_q = ""
                try:
                    from cianet import miniapp_api as _ma
                    if _city_q:
                        _found = await asyncio.wait_for(
                            asyncio.to_thread(_ma.search_cities, _city_q),
                            timeout=20)
                        if not _found:
                            await _prog.fail(
                                f"شهری به نام «{_city_q}» پیدا نشد.")
                            return
                        _c0 = _found[0]
                        _res = await asyncio.wait_for(
                            asyncio.to_thread(
                                _ma.fetch_weather_at, _c0["lat"],
                                _c0["lon"],
                                _c0.get("name_fa") or _c0.get("name")),
                            timeout=20)
                        _cities = [_res["city"]] if _res.get("city") else []
                    else:
                        _res = await asyncio.wait_for(
                            asyncio.to_thread(_ma.fetch_weather),
                            timeout=20)
                        _cities = _res.get("cities") or []
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return
                if not _cities:
                    await _prog.fail("آب‌وهوا دریافت نشد.")
                    return
                _lines = ["🌤 **آب‌وهوا**\n"]
                for _c in _cities:
                    _lines.append(
                        f"{_c.get('icon') or '☁️'} "
                        f"**{_c.get('name_fa') or _c.get('name_en')}**"
                        + (f" ({_c['country']})" if _c.get("country")
                           else "")
                        + f": {_c.get('temp_c')}° — "
                        f"{_c.get('desc_fa') or ''}، 💧 رطوبت "
                        f"{_c.get('humidity')}٪، 💨 باد "
                        f"{_c.get('wind_kmh')} km/h")
                    for _d in (_c.get("forecast") or [])[:5]:
                        _lines.append(
                            f"  {_d.get('icon') or '☁️'} "
                            f"{_d.get('date')}: "
                            f"{_d.get('desc_fa') or ''} "
                            f"{_d.get('min_c')}° تا {_d.get('max_c')}°")
                _lines.append(
                    "\nℹ️ جستجوی شهر و آب‌وهوای لوکیشن در مینی‌اپ "
                    "(ابزارها) هم هست.")
                await _prog.finish("✅ آب‌وهوا دریافت شد")
                await event.edit("\n".join(_lines))
                return

            # ─── تیکت / پشتیبانی (UPGRADE_PLAN §24) ──────────────
            # «.تیکت <متن>» تیکت می‌سازد؛ «.تیکت» تنها وضعیت تیکت باز
            # را نشان می‌دهد. «.پشتیبانی» هم همین جریان را باز می‌کند.
            # در گروه اجرا نمی‌شود (گیت گروه بالاتر آن را رد می‌کند).
            if text == "تیکت" or text.startswith("تیکت ") or text in ("پشتیبانی",):
                from cianet.core import (
                    create_ticket as _ct, add_ticket_message as _atm,
                    get_open_ticket as _got, ticket_message_count as _tmc,
                )
                _sender = event.sender_id
                if text in ("تیکت", "پشتیبانی"):
                    _open = _got(_sender)
                    if _open and _tmc(_open["id"]) > 0:
                        await event.edit(
                            f"تیکت باز داری: #{_open['id']}\n\n"
                            "پیام بعدیت را بفرست تا به همان تیکت اضافه شود، "
                            "یا با «.تیکت <متن>» تیکت جدید بساز.")
                    else:
                        await event.edit(
                            "برای پشتیبانی، پیامت را همین‌جا با دستور "
                            "«.تیکت <متن>» بفرست؛ مثلاً:\n"
                            ".تیکت سلام، کیف پولم شارژ نمی‌شود")
                    return
                _body = text.split(None, 1)[1].strip()
                if not _body:
                    await event.edit("متن تیکت خالی است — بنویس: .تیکت <متن>")
                    return
                _tid = _ct(_sender)
                _atm(_tid, "user", _sender, _body)
                await event.edit(
                    f"تیکت #{_tid} ساخته شد و به پشتیبانی رسید.\n\n"
                    "پاسخ پشتیبانی را در مینی‌اپ (بخش تیکت‌ها) یا در ربات می‌بینی.")
                return

            # ─── کد ردیم / هدیه (ᵛ¹ˑ⁵) ────────────────────────
            if text in ("ردیم", "کد هدیه") or text.startswith(("ردیم ", "کد هدیه ")):
                from cianet import redeem as _rd
                from cianet.core import DB_PATH as _rd_db
                _parts = text.split()
                _code = _parts[-1] if len(_parts) > 1 else ""
                if text.startswith("کد هدیه") and len(_parts) < 3:
                    _code = ""
                if not _code or _code in ("ردیم", "هدیه", "کد"):
                    await event.edit(
                        "🎁 کد هدیه را این‌طور بزن:\n`.ردیم GIFT-XXXX-XXXX`\n"
                        "کدهای فعال در زنگوله‌ی بالای مینی‌اپ هم دیده می‌شوند.")
                    return
                _res = _rd.redeem(_rd_db, _code, event.sender_id)
                await event.edit(("✅ " if _res.get("ok") else "❌ ")
                                 + (_res.get("message") or "کد معتبر نیست."))
                return

            # ─── سلف ─────────────────────────────────────
            if text == "سلف روشن":
                # «روشن شدن» فقط وقتی معنا دارد که کلاینت واقعاً به تلگرام
                # وصل و احراز هویت‌شده باشد. اگر وسط reconnect/خطا باشد،
                # فقط فلگ را ذخیره نمی‌کنیم که کاربر فکر کند سلف اجرا شده
                # در حالی که نیست.
                if not self.client or not self.client.is_connected():
                    await event.edit("❌ سلف به تلگرام متصل نیست؛ ابتدا اتصال را برقرار کن.")
                    return
                try:
                    if not await asyncio.wait_for(self.client.is_user_authorized(), timeout=15):
                        await event.edit("❌ سشن این اکانت احراز هویت نشده؛ ابتدا لاگین را بررسی کن.")
                        return
                except asyncio.TimeoutError:
                    await event.edit("❌ سلف به تلگرام متصل نیست؛ ابتدا اتصال را برقرار کن.")
                    return
                # سشن باید قابل نوشتن باشد — وگرنه enabled=True ذخیره نمی‌شود
                # (کاربر فکر می‌کند سلف روشن است ولی هر write در تلتون با
                # «attempt to write a readonly database» می‌خورد).
                _health = check_session_health(self.tag)
                if not _health["ok"]:
                    await event.edit("❌ سلف قابل اجرا نیست؛ فایل Session قابل نوشتن نیست.")
                    return
                self.enabled = True
                self._persist(enabled=True)
                await event.edit("✅ سلف‌بات **فعال** شد")
                return

            if text == "سلف خاموش":
                if not self.enabled:
                    await event.edit(
                        "⚪ **سلف خاموش است** — روشن‌کردن: `.سلف روشن`")
                    return
                # خاموش‌کردن تایید می‌خواهد (مثل دکمه پنل/مینی‌اپ):
                # اول پرسش، بعد «.سلف خاموش تایید» تا ۲ دقیقه.
                self._self_off_confirm_at = time.time()
                await event.edit(
                    "⚠️ **سلف خاموش شود؟**\n"
                    "با خاموش‌کردن، هیچ قابلیتی کار نمی‌کند تا دوباره "
                    "روشنش کنی.\n"
                    "✅ تایید: `.سلف خاموش تایید`\n"
                    "❌ لغو: `.سلف خاموش لغو`")
                return

            if text == "سلف خاموش لغو":
                self._self_off_confirm_at = 0
                await event.edit(
                    "✅ لغو شد — سلف روشن می‌ماند."
                    if self.enabled else
                    "⚪ **سلف خاموش است** — روشن‌کردن: `.سلف روشن`")
                return

            if text == "سلف خاموش تایید":
                _asked = getattr(self, "_self_off_confirm_at", 0) or 0
                self._self_off_confirm_at = 0
                if not self.enabled:
                    await event.edit(
                        "⚪ **سلف خاموش است** — روشن‌کردن: `.سلف روشن`")
                    return
                if time.time() - _asked > 120:
                    await event.edit(
                        "⚠️ اول `.سلف خاموش` بزن و بعد تایید کن.")
                    return
                await self._power_off_full()
                await event.edit(
                    "✅ سلف‌بات **خاموش** — تمام قابلیت‌ها غیرفعال شدند.\n"
                    "روشن‌کردن: `.سلف روشن` یا `.پنل`")
                return

            # ─── مبنا و قالب ساعت: انتخاب واضح، نه سوییچ ───
            _clock_choice = re.fullmatch(
                r"(?:تایم|ساعت)\s+(افغانستان|کابل|ایران|تهران|۱۲\s*ساعته|12\s*ساعته|۲۴\s*ساعته|24\s*ساعته)",
                text)
            if _clock_choice:
                choice = _clock_choice.group(1).replace(" ", "")
                if choice in ("افغانستان", "کابل", "ایران", "تهران"):
                    self.clock_base = normalize_clock_base(choice)
                    self._persist(clock_base=self.clock_base)
                else:
                    self.clock_hour12 = choice.startswith(("۱۲", "12"))
                    self._persist(clock_hour12=self.clock_hour12)
                await self.refresh_clock()
                st = self.clock_settings()
                await event.edit(
                    f"✅ مبنای ساعت: **{st['base_label']}**\n"
                    f"🕐 قالب: {'۱۲' if st['hour12'] else '۲۴'} ساعته | "
                    f"فونت: {FONT_FA.get(st['font'], st['font'])}\n"
                    f"نمونه: **{self.base_name} {st['preview']}**")
                return

            # ─── تایم ────────────────────────────────────
            if text == "تایم روشن":
                if not self.enabled:
                    await event.edit("❌ ابتدا `.سلف روشن` بزنید")
                    return
                # v2.12.21 (QA7-USER8 BUG#1): قبلاً False ست می‌شد که یه باگِ
                # v2.12.5 بود — _name_loop بعد از یک آپدیت exit می‌کرد. حالا
                # درست True ست می‌شه.
                self.time_enabled = True
                await self._start_time_loops()
                self._persist(time_enabled=True)
                sample = self._clock_text()
                st = self.clock_settings()
                await event.edit(
                    f"✅ ساعت فعال — **{self.base_name} {sample}**\n"
                    f"📍 مبنا: {st['base_label']} | {'۱۲' if st['hour12'] else '۲۴'} ساعته | "
                    f"فونت: {FONT_FA.get(st['font'], st['font'])}"
                )
                return

            if text == "تایم خاموش":
                self.time_enabled = False
                await self._stop_time_loops()
                await self._set_profile(self.base_name, "")
                self._persist(time_enabled=False)
                await event.edit("✅ ساعت خاموش")
                return

            # ─── حضور: همیشه آنلاین / همیشه آفلاین (انحصاری) ───
            _presence_cmds = {
                "آنلاین روشن": "online", "آنلاین همیشه روشن": "online",
                "همیشه آنلاین روشن": "online",
                "آفلاین روشن": "offline", "افلاین روشن": "offline",
                "آفلاین همیشه روشن": "offline",
                "همیشه آفلاین روشن": "offline",
                "حضور عادی": "normal",
            }
            if text in _presence_cmds:
                _mode = _presence_cmds[text]
                await self._set_presence_mode(_mode)
                _fa = {"online": "🟢 همیشه آنلاین روشن شد — حتی وقتی آفلاینی، آنلاین دیده می‌شوی. (همیشه آفلاین خاموش شد)",
                       "offline": "⚪ همیشه آفلاین روشن شد — حتی وقتی آنلاینی، آفلاین دیده می‌شوی. (همیشه آنلاین خاموش شد)",
                       "normal": "✅ حالت حضور عادی شد — وضعیت اجباری نیست."}[_mode]
                await event.edit(_fa)
                return
            if text in ("آنلاین خاموش", "آنلاین همیشه خاموش",
                        "همیشه آنلاین خاموش"):
                # خاموش‌کردن همیشه‌آنلاین فقط وقتی فعال است اثر دارد
                if self._sync_presence_mode(force=True) == "online":
                    await self._set_presence_mode("normal")
                    await event.edit("✅ همیشه آنلاین خاموش شد — حالت حضور عادی است.")
                else:
                    await event.edit("ℹ️ همیشه آنلاین از قبل خاموش بود.")
                return
            if text in ("آفلاین خاموش", "افلاین خاموش",
                        "آفلاین همیشه خاموش", "همیشه آفلاین خاموش"):
                if self._sync_presence_mode(force=True) == "offline":
                    await self._set_presence_mode("normal")
                    await event.edit("✅ همیشه آفلاین خاموش شد — حالت حضور عادی است.")
                else:
                    await event.edit("ℹ️ همیشه آفلاین از قبل خاموش بود.")
                return
            if text in ("حضور", "وضعیت حضور"):
                _mode = self._sync_presence_mode(force=True)
                _fa = {"online": "🟢 همیشه آنلاین: روشن\n⚪ همیشه آفلاین: خاموش",
                       "offline": "🟢 همیشه آنلاین: خاموش\n⚪ همیشه آفلاین: روشن",
                       "normal": "🟢 همیشه آنلاین: خاموش\n⚪ همیشه آفلاین: خاموش\nحالت عادی"}[_mode]
                await event.edit(
                    "👁 **حالت حضور**\n" + _fa + "\n\n"
                    "`.آنلاین همیشه روشن` / `.آفلاین همیشه روشن` / `.حضور عادی`\n"
                    "از مینی‌اپ و دکمه‌ی پنل هم همین وضعیت عوض می‌شود.")
                return

            # ─── نوع اتصال: API رسمی / غیررسمی (§14) ───
            if text in ("اتصال", "نوع اتصال", "اتصال رسمی",
                        "اتصال غیررسمی", "اتصال غیر رسمی"):
                from cianet.core import DB_PATH as _cm_db
                from cianet import miniapp_api as _cm_ma
                _cm_uid = self._owner_uid()
                if text in ("اتصال رسمی",):
                    _cm_ma.set_connection_mode(_cm_db, _cm_uid, "official")
                    await event.edit(
                        "✅ **API رسمی تلگرام**\n\n"
                        "سشن سلف همین حالا قطع می‌شود و فقط ربات رسمی "
                        "با Bot API می‌ماند؛ کنترل سلف خاموش می‌شود.\n"
                        "زمان پاک شدن هشدار کلاینت غیررسمی دست تلگرام "
                        "است و فوری تضمین نمی‌شود. برای برگشت، از "
                        "مینی‌اپ یا پنل ربات «غیررسمی» را انتخاب و سلف "
                        "را دوباره فعال کن.")
                    from cianet.session_mode import (
                        terminate_self_sessions as _cm_term)
                    await _cm_term(self.client)
                    try:
                        from cianet.core import (
                            ensure_stopped as _cm_stop)
                        asyncio.create_task(_cm_stop(
                            self.tag, "official_mode.dot"))
                    except Exception:
                        pass
                    return
                if text in ("اتصال غیررسمی", "اتصال غیر رسمی"):
                    _cm_ma.set_connection_mode(
                        _cm_db, _cm_uid, "unofficial")
                    await event.edit(
                        "⚠️ **API غیررسمی تلگرام**\n\n"
                        "سلف‌بات با Telethon وصل می‌ماند و کنترل کامل "
                        "سلف فعال است؛ تلگرام خودش هشدار کلاینت "
                        "غیررسمی را به مخاطبین نشان می‌دهد.")
                    return
                _cm_mode = _cm_ma.get_connection_mode(_cm_db, _cm_uid)
                await event.edit(
                    "🔌 **نوع اتصال تلگرام**\n"
                    f"حالت فعلی: **{'API رسمی' if _cm_mode == 'official' else 'API غیررسمی'}**\n\n"
                    "`.اتصال رسمی` — سشن سلف قطع، فقط ربات رسمی\n"
                    "`.اتصال غیررسمی` — سلف با Telethon وصل، هشدار "
                    "غیررسمی تلگرام می‌آید\n"
                    "از مینی‌اپ و دکمه پنل هم همین وضعیت عوض می‌شود.")
                return

            # ─── متن‌های پاسخ دشمن/دوست (لیست قابل‌ویرایش کاربر) ──
            if text.startswith(("متن دشمن", "متن دوست")):
                _kind = "enemy" if text.startswith("متن دشمن") else "friend"
                _kind_fa = "دشمن" if _kind == "enemy" else "دوست"
                _rest = text[len("متن دشمن"):].strip()
                try:
                    from cianet.core import DB_PATH as _rt_db
                    from cianet import miniapp_api as _rt_ma
                    _uid = self._owner_uid()
                    if _rest.startswith("افزودن "):
                        _new_text = _rest[len("افزودن "):].strip()
                        _rt_ma.add_reply_text(_rt_db, _uid, _kind, _new_text)
                        self._reply_lists(force=True)
                        await event.edit(
                            f"✅ متن پاسخ {_kind_fa} اضافه شد:\n«{_new_text}»")
                    elif _rest.startswith("ویرایش "):
                        import re as _re
                        _m = _re.match(r"ویرایش\s+(\d+|[۰-۹]+)\s*=\s*(.+)",
                                       _rest, _re.S)
                        if not _m:
                            await event.edit(
                                f"❌ مثال: `.متن {_kind_fa} ویرایش 1 = متن تازه`")
                        else:
                            _rt_ma.edit_reply_text(
                                _rt_db, _uid, _kind, _m.group(2).strip(),
                                index=int(_m.group(1).translate(
                                    str.maketrans("۰۱۲۳۴۵۶۷۸۹",
                                                   "0123456789"))))
                            self._reply_lists(force=True)
                            await event.edit(
                                f"✅ متن پاسخ {_kind_fa} ویرایش شد:\n"
                                f"«{_m.group(2).strip()}»")
                    elif _rest.startswith("حذف "):
                        _num = _rest[len("حذف "):].strip()
                        _num = _num.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
                        if not _num.isdigit():
                            await event.edit(
                                f"❌ مثال: `.متن {_kind_fa} حذف 1` "
                                f"(شماره از `.متن {_kind_fa} لیست`)")
                        else:
                            _rt_ma.delete_reply_text(
                                _rt_db, _uid, _kind, index=int(_num))
                            self._reply_lists(force=True)
                            await event.edit(f"✅ متن پاسخ {_kind_fa} شماره {_num} حذف شد.")
                    elif _rest in ("", "لیست"):
                        _items = _rt_ma.list_reply_texts(_rt_db, _uid, _kind)
                        if _items:
                            _lines = [f"📝 **متن‌های پاسخ {_kind_fa}** ({len(_items)}):"]
                            _lines += [f"{i}. {it['text']}"
                                       for i, it in enumerate(_items, 1)]
                        else:
                            _lines = [f"📝 لیست متن پاسخ {_kind_fa} خالی است."]
                            if _kind == "enemy":
                                _lines.append("تا وقتی متنی اضافه نکنی، پاسخ خنثی پیش‌فرض فرستاده می‌شود.")
                            else:
                                _lines.append("تا وقتی متنی اضافه نکنی، به دوست‌ها پاسخ خودکار داده نمی‌شود.")
                        _lines.append(
                            f"\n`.متن {_kind_fa} افزودن متن تو` · "
                            f"`.متن {_kind_fa} ویرایش 1 = متن تازه` · "
                            f"`.متن {_kind_fa} حذف 1`\n"
                            "از مینی‌اپ و دکمه‌ی پنل هم همین لیست ویرایش می‌شود. "
                            "متن‌ها نوشته‌ی خودت‌اند؛ پاسخ‌ها محدودیت نرخ دارند "
                            "(۸ ثانیه فاصله، حداکثر ۲۰ در ساعت) تا اکانتت بن نشود.")
                        await event.edit("\n".join(_lines))
                    else:
                        await event.edit(
                            f"❌ استفاده: `.متن {_kind_fa} لیست` · "
                            f"`.متن {_kind_fa} افزودن متن` · "
                            f"`.متن {_kind_fa} ویرایش 1 = متن تازه` · "
                            f"`.متن {_kind_fa} حذف 1`")
                except ValueError as _ve:
                    await event.edit(f"❌ {_ve}")
                except Exception:
                    await event.edit("❌ خطا در متن‌های پاسخ — دوباره تلاش کن.")
                return

            # ─── بیو (ساعت زنده روی بیو) ──────────────────
            if text == "بیو روشن":
                if not self.enabled:
                    await event.edit("❌ ابتدا `.سلف روشن` بزنید")
                    return
                if not self.bio_enabled:
                    try:
                        full = await self.client(GetFullUserRequest(self.my_id))
                        self.base_bio = full.full_user.about or ""
                    except Exception:
                        pass
                # v2.12.21 (QA7-USER8 BUG#2): قبلاً False ست می‌شد — باگِ v2.12.5
                self.bio_enabled = True
                await self._start_bio_loop()
                self._persist(bio_enabled=True, base_bio=self.base_bio)
                sample = self._clock_text(include_date=True)
                preview = f"{self.base_bio} {sample}".strip()
                await event.edit(f"✅ بیو-ساعت فعال — نمونه: **{preview}**")
                return

            if text == "بیو خاموش":
                self.bio_enabled = False
                await self._stop_bio_loop()
                try:
                    await self._set_bio(self.base_bio)
                except Exception:
                    pass
                self._persist(bio_enabled=False)
                await event.edit("✅ بیو-ساعت خاموش — بیو به حالت قبل برگشت")
                return

            # ─── تیک خودکار ──────────────────────
            if text == "تیک پیوی روشن":
                self.auto_read_pv = True
                self._persist(auto_read_pv=True)
                await event.edit("✅ تیک خودکار در **پیوی** فعال شد")
                return
            if text == "تیک پیوی خاموش":
                self.auto_read_pv = False
                self._persist(auto_read_pv=False)
                await event.edit("✅ تیک خودکار پیوی غیرفعال شد")
                return

            if text == "تیک گروه روشن":
                self.auto_read_group = True
                self._persist(auto_read_group=True)
                await event.edit("✅ تیک خودکار در **گروه** فعال شد")
                return
            if text == "تیک گروه خاموش":
                self.auto_read_group = False
                self._persist(auto_read_group=False)
                await event.edit("✅ تیک خودکار گروه غیرفعال شد")
                return

            if text == "تیک کانال روشن":
                self.auto_read_channel = True
                self._persist(auto_read_channel=True)
                await event.edit("✅ تیک خودکار در **کانال** فعال شد")
                return
            if text == "تیک کانال خاموش":
                self.auto_read_channel = False
                self._persist(auto_read_channel=False)
                await event.edit("✅ تیک خودکار کانال غیرفعال شد")
                return

            # ─── سکوت ────────────────────────────────────
            if text == "سکوت روشن":
                self.silence_all = True
                self._persist(silence_all=True)
                await event.edit("🔇 سکوت **همه پیوی‌ها** فعال شد")
                return
            if text == "سکوت خاموش":
                self.silence_all = False
                self._persist(silence_all=False)
                await event.edit("🔊 سکوت **همه پیوی‌ها** برداشته شد")
                return

            if text == "سکوت پیوی روشن":
                if not event.is_private:
                    await event.edit("❌ فقط در پیوی قابل استفاده است")
                    return
                self.silence_pv[event.chat_id] = True
                set_state(self.tag, "silence_pv", json.dumps({str(k): True for k in self.silence_pv}))
                await event.edit("🔇 سکوت این پیوی فعال شد")
                return
            if text == "سکوت پیوی خاموش":
                if not event.is_private:
                    await event.edit("❌ فقط در پیوی قابل استفاده است")
                    return
                if event.chat_id in self.silence_pv:
                    del self.silence_pv[event.chat_id]
                set_state(self.tag, "silence_pv", json.dumps({str(k): True for k in self.silence_pv}))
                await event.edit("🔊 سکوت این پیوی برداشته شد")
                return

            # ─── دشمن ────────────────────────────────────
            if text == "دشمن روشن":
                if event.is_channel and not event.is_group:
                    await event.edit("❌ این دستور در کانال غیرفعال است")
                    return
                if not event.is_reply:
                    await event.edit("❌ روی پیام کاربر ریپلای کن")
                    return
                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return
                target_id = r.sender_id
                if target_id == self.my_id:
                    await event.edit("❌ نمی‌توانی خودت را دشمن کنی")
                    return
                if not self._set_enemy_shared(target_id, True):
                    await event.edit("⚠️ این کاربر از قبل دشمن است")
                    return
                name = getattr(r.sender, 'first_name', None) or str(target_id)
                await event.edit(f"🗡 «{name}» دشمن شد")
                return

            if text == "دشمن خاموش":
                if not event.is_reply:
                    await event.edit("❌ روی پیام همان کاربر ریپلای کن")
                    return
                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return
                target_id = r.sender_id
                if not self._set_enemy_shared(target_id, False):
                    await event.edit("⚠️ این کاربر دشمن نیست")
                    return
                name = getattr(r.sender, 'first_name', None) or str(target_id)
                await event.edit(f"✅ دشمنی با «{name}» لغو شد")
                return

            # ─── ضد حذف/ادیت پیوی (ردیاب) ────────────────
            if text in ("ردیاب روشن", "ضد حذف روشن"):
                self._set_tracker_enabled(True)
                await event.edit(
                    "🕵️ **ضد حذف و ادیت فعال شد**\n\n"
                    "از این لحظه، اگر طرف مقابل در پیوی پیامش را حذف یا "
                    "ویرایش کند، نسخه‌ی قبلی در لاگ مینی‌اپ و پیوی ربات می‌آید.\n"
                    "⚠️ فقط پیام‌هایی که از این لحظه به بعد رد و بدل می‌شوند کش و ردیابی خواهند شد.\n"
                    "چت‌های «سکوت»شده مستثنا می‌مانند. از مینی‌اپ و دکمه‌ی پنل هم همین وضعیت عوض می‌شود."
                )
                return
            if text in ("ردیاب خاموش", "ضد حذف خاموش"):
                self._set_tracker_enabled(False)
                await event.edit("✅ ضد حذف و ادیت غیرفعال شد و کش/مدیای حافظه پاک‌سازی شدند")
                return
            if text in ("ردیاب", "ضد حذف", "وضعیت ردیاب"):
                _on = self._sync_tracker_setting(force=True)
                await event.edit(
                    "🕵️ ضد حذف و ادیت پیوی: "
                    + ("🟢 روشن" if _on else "🔴 خاموش")
                    + "\n`.ردیاب روشن` / `.ردیاب خاموش` — لاگ در مینی‌اپ (چت‌ها) دیده می‌شود.")
                return

            # ─── تبچی ────────────────────────────────────
            if text == "تبچی روشن":
                self.tabchi_enabled = True
                await event.edit(
                    "✅ حالت **تبچی** آماده\n\n"
                    "📌 مراحل:\n"
                    "۱. به گروه مد نظر برو\n"
                    "۲. روی پیامی که می‌خوای تکرار شه ریپلای کن\n"
                    "۳. بنویس: `.انتخاب تبچی [دقیقه]`\n"
                    "   مثال: `.انتخاب تبچی 10`"
                )
                return

            if text == "تبچی خاموش":
                await self._stop_tabchi()
                self._persist(
                    tabchi_running=False, tabchi_chat=None,
                    tabchi_text="", tabchi_media=None,
                    tabchi_next_run_at=None,
                )
                await event.edit("✅ تبچی متوقف و پاک‌سازی شد")
                return

            if text == "تبچی وضعیت":
                if not self.tabchi_task or self.tabchi_task.done():
                    await event.edit("⭕ تبچی غیرفعال است\nبرای شروع: `.تبچی روشن`")
                else:
                    preview = (self.tabchi_text[:60] + "...") \
                        if len(self.tabchi_text) > 60 \
                        else (self.tabchi_text or "(رسانه)")
                    await event.edit(
                        f"🔁 **وضعیت تبچی**\n"
                        f"📍 چت: `{self.tabchi_chat}`\n"
                        f"⏱ فاصله: هر **{self.tabchi_interval}** دقیقه\n"
                        f"📝 پیام: {preview}"
                    )
                return

            # دقیق: فقط «انتخاب تبچی» تنها یا «انتخاب تبچی N» (عدد فاصله)
            if re.fullmatch(r"انتخاب تبچی(\s+\d+)?", text):
                if not event.is_reply:
                    await event.edit("❌ روی پیامی که می‌خوای تکرار شه ریپلای کن")
                    return

                interval = 5
                p = text.split()
                if len(p) >= 3:
                    try:
                        interval = max(5, min(int(p[2]), 1440))
                    except ValueError:
                        pass

                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return
                await self._stop_tabchi()

                self.tabchi_chat = event.chat_id
                self.tabchi_text = r.text or ""
                self.tabchi_interval = interval
                self.tabchi_enabled = True
                self.tabchi_next_run_at = None

                if r.media and not r.text:
                    await event.edit("⏳ آماده‌سازی رسانه...")
                    ext = "jpg" if r.photo else ("mp4" if r.video else "bin")
                    path = os.path.join(
                        DOWNLOADS_DIR,
                        f"tabchi_{random.randint(100000, 9999999)}.{ext}"
                    )
                    dl = await r.download_media(file=path)
                    # v2.23.9 (AUDIT-47 51-e#4/#8): دانلودِ ناموفق → فایلِ ناقص
                    # پاک می‌شود (قبلاً یتیم می‌ماند)؛ موفق → 0600 (رسانه ماندگار است).
                    if dl:
                        _chmod_private(dl, 0o600)
                    else:
                        try:
                            if os.path.exists(path):
                                os.remove(path)
                        except OSError:
                            pass
                    self.tabchi_media = dl

                await self._start_tabchi()
                self._persist(
                    tabchi_chat=self.tabchi_chat,
                    tabchi_text=self.tabchi_text,
                    tabchi_media=self.tabchi_media,
                    tabchi_interval=self.tabchi_interval,
                    tabchi_running=True,
                    tabchi_next_run_at=None,
                )

                chat_name = getattr(event.chat, 'title', None) or str(event.chat_id)
                preview = (self.tabchi_text[:50] + "...") \
                    if len(self.tabchi_text) > 50 \
                    else (self.tabchi_text or "(رسانه)")
                await event.edit(
                    f"🔁 **تبچی فعال شد**\n\n"
                    f"📍 {chat_name}\n"
                    f"⏱ هر **{interval}** دقیقه\n"
                    f"📝 {preview}\n\n"
                    f"توقف: `.تبچی خاموش`"
                )
                return

            # دقیق: فقط «تبچی زمان» تنها یا «تبچی زمان X» (یک توکن)
            if re.fullmatch(r"تبچی زمان(\s+\S+)?", text):
                parts_local = text.split()
                if len(parts_local) < 3:
                    await event.edit("❌ مثال: `.تبچی زمان 10`")
                    return
                try:
                    mins = int(parts_local[2])
                except ValueError:
                    await event.edit("❌ مثال: `.تبچی زمان 10`")
                    return
                mins = max(5, min(mins, 1440))
                self.tabchi_interval = mins
                self.tabchi_next_run_at = time.time() + mins * 60
                self._persist(tabchi_interval=mins, tabchi_next_run_at=self.tabchi_next_run_at)
                await event.edit(f"✅ تبچی: هر {mins} دقیقه")
                return

            # ─── وضعیت ────────────────────────────────────
            if text == "وضعیت":
                ic = lambda v: "🟢" if v else "🔴"
                tab_status = "🔁 فعال" if (self.tabchi_task and not self.tabchi_task.done()) else "⭕ غیرفعال"
                sample = self._clock_text() if self.time_enabled else "—"
                enemy_count = sum(len(v) for v in self.enemies.values())
                await event.edit(
                    f"📊 **وضعیت** `{self.tag}`\n\n"
                    f"{ic(self.enabled)}      سلف‌بات\n"
                    f"{ic(self.time_enabled)}  ساعت روی نام — {self.clock_settings()['base_label']} | "
                    f"{'۱۲' if self.clock_hour12 else '۲۴'} ساعته | فونت: {FONT_FA.get(self.current_font, self.current_font)} | {sample}\n"
                    f"{ic(self.bio_enabled)}  ساعت روی بیو\n"
                    f"👁 حالت حضور: {'online': '🟢 همیشه آنلاین', 'offline': '⚪ همیشه آفلاین', 'normal': 'عادی'}[self._sync_presence_mode()]\n"
                    f"📩 تیک پیوی: {ic(self.auto_read_pv)}     تیک گروه: {ic(self.auto_read_group)}     تیک کانال: {ic(self.auto_read_channel)}\n"
                    f"{'🔇' if self.silence_all else '🔊'}       سکوت همه پیوی‌ها\n"
                    f"{'🔇' if self.silence_pv else '🔊'}       سکوت پیوی خاص: {len(self.silence_pv)} چت\n"
                    f"{tab_status} تبچی — {self.tabchi_interval}دقیقه\n"
                    f"{ic(self.tracker_enabled)} ردیاب حذف/ادیت پیوی\n"
                    f"🗡 دشمن‌ها: {enemy_count} نفر\n"
                    f"👤 اسم پایه: `{self.base_name}`\n"
                    f"⏱ آپ‌تایم: {self._uptime()}"
                )
                return

            # ─── پروفایل ──────────────────────────────────
            new_name_match = re.fullmatch(r"اسم جدید\s+(.+)", text, re.DOTALL)
            if new_name_match:
                new = self._clean_name(new_name_match.group(1).strip())
                self.base_name = new
                self._persist(base_name=new)
                await event.edit(f"✅ نام پایه: {new}")
                return

            # دقیق: فقط «فونت X» با X یک توکن تکی
            font_match = re.fullmatch(r"فونت\s+(.+)", text)
            if font_match:
                inp = font_match.group(1).strip().lower()
                fa_rev = {v: k for k, v in FONT_FA.items()}
                fa_rev.update({v.replace("‌", " "): k
                               for k, v in FONT_FA.items()})
                fa_rev.update({v.replace("‌", ""): k
                               for k, v in FONT_FA.items()})
                if inp in fa_rev:
                    inp = fa_rev[inp]
                if inp in _FONT_DIGITS or inp == "normal":
                    self.current_font = inp
                    self._persist(current_font=inp)
                    await self.refresh_clock()
                    sample = self._clock_text()
                    await event.edit(
                        f"✅ فونت ساعت: {FONT_FA.get(inp, inp)}\nنمونه: {self.base_name} **{sample}**"
                    )
                else:
                    opts = "  ".join(f"`{v}`" for v in FONT_FA.values())
                    await event.edit(f"❌ فونت نامعتبر — گزینه‌ها: {opts}")
                return

            if text == "عکس پروفایل":
                if not event.is_reply:
                    await event.edit("ℹ️ روی عکس ریپلای کن")
                    return
                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return
                if not r.photo:
                    await event.edit("❌ عکس ندارد")
                    return
                path = os.path.join(DOWNLOADS_DIR, f"pfp_{random.randint(100000, 9999999)}.jpg")
                # v2.23.9 (AUDIT-47 51-e#4/#8): نتیجهٔ دانلود چک می‌شود (فایلِ
                # ناقص پاک می‌شود) و مسیر 0600 می‌شود — دانلود قبلاً بیرون از
                # try/finally بود.
                _pfp_dl = await r.download_media(file=path)
                if not _pfp_dl:
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except OSError:
                        pass
                    await event.edit("❌ دانلود عکس/ویدیو ناموفق بود")
                    return
                _chmod_private(path, 0o600)
                try:
                    up = await self.client.upload_file(path)
                    await self.client(UploadProfilePhotoRequest(file=up))
                finally:
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except Exception:
                            pass
                await event.edit("✅ عکس پروفایل به‌روزرسانی شد")
                return

            # ─── کپی با ریپلای: `.کپی` روی هر پیام، هرجا ──────
            if text == "کپی":
                _spawn_bg(self._handle_reply_copy(event),
                          f"replycopy:{self.tag}")
                return

            # ─── کپی / فوروارد محتوا از لینک ──────────────
            copy_match = re.fullmatch(r"(?:کپی|فوروارد)\s+(\S+)", text)
            if copy_match:
                link = copy_match.group(1)
                ch_ref, msg_id = self._parse_tg_link(link)
                if not ch_ref:
                    await event.edit(
                        "❌ لینک نامعتبر است.\n"
                        "نمونه‌ی درست:\n`.کپی https://t.me/channel/123`\n"
                        "کانال خصوصی هم می‌شود، اگر خودت عضوش باشی: "
                        "`.کپی https://t.me/c/123456/78`"
                    )
                    return
                await event.edit("⏳ در حال دریافت... کپی به پیوی ربات می‌آید")
                # مهم: خارج از پوششِ ۹۰ ثانیه‌ی _safe_handler اجرا می‌شود.
                # قبلاً دانلودِ مدیای بزرگ بعد از ۹۰ ثانیه cancel می‌شد و
                # پیام روی «در حال دریافت» برای همیشه گیر می‌کرد. حالا یک
                # تسکِ پس‌زمینه با تایم‌اوتِ سختِ خودش، که در هر نتیجه‌ای
                # پیام را به‌روز می‌کند.
                _spawn_bg(self._do_copy(event, ch_ref, msg_id), f"copy:{self.tag}")
                return

            # ══════════════════════════════════════════════
            #  دایس — تمام تلاش‌ها مخفیانه در Saved Messages («me») انجام
            #  می‌شود تا نتیجه‌ی دلخواه (max_val) قطعاً به‌دست بیاید؛ فقط
            #  همان یک دایسِ برنده به‌عنوان یک پیامِ تازه (نه فوروارد) به
            #  چت اصلی کپی می‌شود — یعنی کسی که در چت اصلی می‌بیند، فقط
            #  یک دایس می‌بیند که به‌نظر کاملاً طبیعی و شانسی به max
            #  رسیده.
            #
            #  فیکس مهم: قبلاً این منطق مستقیم داخل _handle اجرا می‌شد که
            #  از طریق _safe_handler با سقف ۹۰ ثانیه پوشیده شده بود. برای
            #  اسلات (max_val=۶۴) که میانگین به max رسیدنش حدود ۲۰ دور
            #  طول می‌کشد ولی توزیعش دم‌بلند است، این یعنی گاهی (حدود ۱۵٪
            #  با سقف‌های قبلی) عملیات قبل از رسیدن به max متوقف می‌شد و
            #  یک دایس تصادفی معمولی می‌فرستاد — دقیقاً برخلاف خواسته‌ی
            #  «حتماً حتماً باید max بیاید». حالا این حلقه به یک تسک کاملاً
            #  مستقل (asyncio.create_task) منتقل شده که اصلاً از سقف
            #  ۹۰ ثانیه‌ی _handle/_safe_handler عبور نمی‌کند — می‌تواند
            #  هر مدت لازم باشد ادامه دهد تا واقعاً max_val پیدا شود.
            # ══════════════════════════════════════════════
            _dice_target = parse_dice_target(text)
            if _dice_target is not None:
                # گاردِ همزمانی: هر سلف فقط یک بازی دایس هم‌زمان دارد. اسپمِ
                # «تاس» قبلاً چند حلقه‌ی موازی می‌ساخت (هرکدام ۳ دایس در هر
                # دور به Saved Messages) — ریسک فلاد و شلوغی کش. پرچم
                # هم‌زمانی قبل از اولین await ست می‌شود تا بین دو فرمانِ
                # هم‌زمان race نشود؛ تسکِ بازی در finally آن را پاک می‌کند.
                if getattr(self, "_dice_running", False):
                    await event.edit("⏳ بازی دایس در حال اجراست.")
                    return
                self._dice_running = True
                try:
                    await event.delete()
                except Exception:
                    pass
                # BUG #6: تسکِ بازی روی نمونه ثبت می‌شود تا در shutdownِ واقعی
                # نمونه (نه در reconnect) cancel شود — بازیِ در جریان باید از
                # کلاینتِ جدیدِ reconnect ادامه دهد.
                self._dice_task = asyncio.create_task(
                    self._run_dice_game(event.chat_id, _dice_target[0], _dice_target[1]))
                return

            # ══════════════════════════════════════════════
            #  قیمت لحظه‌ای — تتر / تون / ترون (به تومان و دلار)
            # ══════════════════════════════════════════════
            _price_cmd = parse_price_command(text)
            if _price_cmd and _price_cmd[0] in _PRICE_MAP:
                _pname, _pamount = _price_cmd
                cg_id, bn_sym, bb_sym, sym, emoji, coin_key = _PRICE_MAP[_pname]
                _prog = self._wait_progress(event, f"⏳ دریافت قیمت {sym}…")
                try:
                    # فیکس: اگر _fetch_crypto_price در نسخه‌ی مستقر پنج/شش مقدار
                    # برگرداند (مثلاً نام منبع انتخابی)، این unpack با
                    # «too many values to unpack» کرش می‌کرد — *_ بقیه را
                    # تحمل می‌کند (در همین نسخه بی‌اثر است).
                    price, change, vol, toman, *_ = await asyncio.wait_for(
                        _fetch_crypto_price(cg_id, bn_sym, bb_sym, coin_key), timeout=20
                    )
                except asyncio.TimeoutError:
                    await _prog.fail("سرور پاسخ نداد")
                    return
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return

                if price == 0:
                    await _prog.fail(f"دریافت قیمت {sym} ناموفق بود.")
                    return
                price = price * _pamount
                toman = toman * _pamount

                icon = "📈" if change >= 0 else "📉"
                toman_str = f"{toman:,.0f} تومان" if toman > 0 else "—"

                lines = [
                    f"{emoji} **{sym}**",
                    f"🇮🇷 قیمت: {toman_str}",
                    f"💲 دلار: {_fmt_price(price)}",
                    f"{icon} تغییرات 24 ساعت: {change:+.2f}%",
                ]
                # قیمت به افغانی هم (plan §31)
                _afn_val = None
                try:
                    _ut, _fr = await asyncio.wait_for(
                        fetch_fiat_rates(), timeout=10)
                    _afn_toman = next(
                        (t for c, _n, t in _fr if c == "AFN"), None)
                    if toman > 0 and _afn_toman:
                        _afn_val = toman / _afn_toman
                        lines.insert(
                            2, f"🇦🇫 افغانی: {_afn_val:,.0f} افغانی")
                except Exception:
                    pass
                if vol > 0:
                    lines.append(f"📊 حجم: {_fmt_vol(vol)}")
                _time_str = iran_now().strftime('%H:%M:%S')
                lines.append(_time_str)
                # لوگوی واقعی سکه به‌صورت عکس + کپشن قیمت؛ اگر لوگو
                # نیامد، همان پیام متنی قبلی می‌ماند.
                logo = None
                try:
                    logo = await asyncio.wait_for(
                        get_coin_logo_bytes(sym), timeout=10)
                except Exception:
                    logo = None
                # ردیف‌های کارت عکس: فارسی و کامل (دلار/تومان/افغانی/
                # تغییر/حجم/ساعت) تا متن روی خود کارت هم دیده شود.
                _rows = [("قیمت دلار", _fmt_price(price)),
                         ("قیمت تومان",
                          f"{toman:,.0f} تومان" if toman > 0 else "—")]
                if _afn_val:
                    _rows.append(("قیمت افغانی", f"{_afn_val:,.0f} افغانی"))
                _rows.append(("تغییر ۲۴ ساعته", f"{change:+.2f}%"))
                if vol > 0:
                    _rows.append(("حجم معاملات", _fmt_vol(vol)))
                _rows.append(("ساعت", _time_str))
                caption = "\n".join([f"**{sym}**"] + lines[1:])
                await _prog.finish("✅ قیمت دریافت شد")
                if await self._send_price_photo(
                        event, sym, _rows, caption, logo,
                        amount=_pamount):
                    return
                await self._edit_price_quote(event, "\n".join(lines))
                return

            # ══════════════════════════════════════════════
            #  قیمت طلا — ۱۸ و ۲۴ عیار از سایت‌های ایرانی
            # ══════════════════════════════════════════════
            if _price_cmd and _price_cmd[0] == "طلا":
                _gamount = _price_cmd[1]
                _prog = self._wait_progress(event, "⏳ دریافت قیمت طلا…")
                try:
                    p18, p24 = await asyncio.wait_for(_fetch_gold_iran(), timeout=20)
                except asyncio.TimeoutError:
                    await _prog.fail("سرور پاسخ نداد")
                    return
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return

                if not p18 and not p24:
                    await _prog.fail("دریافت قیمت ناموفق بود")
                    return

                lines = ["🥇 **قیمت طلا**\n"]
                if p18:
                    lines.append(f"🔸 طلای 18 عیار: {p18 * _gamount:,.0f} تومان")
                if p24:
                    lines.append(f"🔶 طلای 24 عیار: {p24 * _gamount:,.0f} تومان")
                _time_str = iran_now().strftime('%H:%M:%S')
                lines.append(f"\n{_time_str}")
                # لوگوی طلا به‌صورت عکس + کپشن؛ fallback پیام متنی.
                logo = None
                try:
                    logo = await asyncio.wait_for(
                        get_coin_logo_bytes("GOLD"), timeout=10)
                except Exception:
                    logo = None
                _rows = []
                if p18:
                    _rows.append(("قیمت تومان", f"{p18 * _gamount:,.0f} تومان"))
                    _rows.append(("طلای 18 عیار (گرم)", f"{p18 * _gamount:,.0f} تومان"))
                if p24:
                    _rows.append(("طلای 24 عیار (گرم)", f"{p24 * _gamount:,.0f} تومان"))
                _rows.append(("ساعت", _time_str))
                caption = "\n".join(["**قیمت طلا**\n"] + lines[1:])
                await _prog.finish("✅ قیمت دریافت شد")
                if await self._send_price_photo(
                        event, "GOLD", _rows, caption, logo,
                        accent=(245, 190, 60), amount=_gamount):
                    return
                await self._edit_price_quote(event, "\n".join(lines))
                return

            # ══════════════════════════════════════════════
            #  نرخ ارز — دلار و بقیه ارزهای فیات (به تومان)
            # ══════════════════════════════════════════════
            _fiat_cmds = {"دلار": "USD", "افغانی": "AFN", "تومان": "IRT",
                          "یورو": "EUR", "پوند": "GBP", "درهم": "AED",
                          "لیر": "TRY", "یوان": "CNY", "ین": "JPY"}
            _fiat_parts = text.translate(
                str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")).split()
            if _fiat_parts and _fiat_parts[0] in _fiat_cmds and len(_fiat_parts) <= 2:
                _code = _fiat_cmds[_fiat_parts[0]]
                _amount = 1.0
                if len(_fiat_parts) == 2:
                    try:
                        _amount = float(_fiat_parts[1].replace(",", ""))
                    except ValueError:
                        _amount = 0
                if _amount > 0:
                    _prog = self._wait_progress(event, "⏳ دریافت قیمت لحظه‌ای…")
                    try:
                        _usd_toman, _rates = await asyncio.wait_for(
                            fetch_fiat_rates(), timeout=20)
                    except Exception as e:
                        await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                        return
                    _per = {c: t for c, _n, t in (_rates or [])}
                    _afn_t = _per.get("AFN")
                    if not _usd_toman or not _afn_t:
                        await _prog.fail("دریافت قیمت ناموفق بود.")
                        return
                    # تومانِ هر واحد ارز؛ تومان خودش ۱، دلار نرخ آزاد
                    _unit_toman = (1.0 if _code == "IRT"
                                   else float(_per.get(_code) or 0))
                    if _unit_toman <= 0:
                        await _prog.fail("دریافت قیمت ناموفق بود.")
                        return
                    _toman_val = _amount * _unit_toman
                    _usd_val = _toman_val / _usd_toman
                    _afn_val = _toman_val / _afn_t
                    _rows = [("قیمت تومان", f"{_toman_val:,.0f} تومان"),
                             ("قیمت افغانی", f"{_afn_val:,.2f} افغانی"),
                             ("قیمت دلار", f"${_usd_val:,.4f}")]
                    _amt_s = f"{_amount:g} " if _amount != 1 else ""
                    await _prog.finish("✅ قیمت دریافت شد")
                    if await self._send_price_photo(
                            event, _code, _rows, "", None,
                            accent=(60, 220, 140), amount=_amount):
                        return
                    await self._edit_price_quote(
                        event,
                        f"**{_amt_s}{_fiat_parts[0]}**\n"
                        f"قیمت تومان: {_toman_val:,.0f} تومان\n"
                        f"قیمت افغانی: {_afn_val:,.2f} افغانی\n"
                        f"قیمت دلار: ${_usd_val:,.4f}")
                    return

            if text in ("ارز", "نرخ ارز"):
                _prog = self._wait_progress(event, "⏳ دریافت نرخ ارز…")
                try:
                    _usd_toman, _rates = await asyncio.wait_for(
                        fetch_fiat_rates(), timeout=20)
                except asyncio.TimeoutError:
                    await _prog.fail("سرور پاسخ نداد")
                    return
                except Exception as e:
                    await _prog.fail(_friendly_error(e, "selfbot_cmd"))
                    return
                if not _rates:
                    await _prog.fail("دریافت نرخ ارز ناموفق بود.")
                    return
                lines = ["💵 **نرخ ارزها (تومان)**\n"]
                for _code, _name_fa, _toman in _rates:
                    lines.append(f"🔸 {_name_fa} ({_code}): {_toman:,.0f} تومان")
                _afn_t = next((t for c, _n, t in _rates if c == "AFN"), None)
                if _usd_toman and _afn_t:
                    lines.append(
                        f"\n1 دلار = {_usd_toman / _afn_t:,.2f} افغانی"
                        f" • 1 افغانی = {_afn_t:,.0f} تومان"
                        f"\nℹ️ مبدل کامل: .تبدیل 100 دلار به افغانی")
                _time_str = iran_now().strftime('%H:%M:%S')
                lines.append(f"\n{_time_str}")
                _rows = [(f"{_n} ({c})", f"{t:,.0f} تومان")
                         for c, _n, t in _rates[:5]]
                _rows.append(("ساعت", _time_str))
                await _prog.finish("✅ قیمت دریافت شد")
                if await self._send_price_photo(
                        event, "نرخ ارزها", _rows, "\n".join(lines), None,
                        accent=(60, 220, 140)):
                    return
                await self._edit_price_quote(event, "\n".join(lines))
                return

            # ══════════ دستورات تک‌کلمه‌ای ══════════════
            # همه بر اساس تطبیق دقیق و کامل متن پیام کار می‌کنند، نه فقط
            # کلمه‌ی اول — تا جمله‌ی عادی مثل «حذف ۵ سال پیش این اتفاق افتاد»
            # به‌اشتباه به‌عنوان دستور اجرا نشود.
            if text in ("راهنما", "help", "پنل", "panel"):
                # پنلِ راهنما را **درجا** می‌آورد.
                #
                # قبلاً فقط متنِ «@CiaNet_Self_Support_bot help» فرستاده می‌شد — که
                # صرفاً کادرِ جستجوی اینلاین را باز می‌کرد و کاربر باید
                # خودش از فهرست یکی را انتخاب می‌کرد. یعنی سه مرحله برای
                # کاری که باید یک مرحله باشد.
                #
                # حالا خودِ سلف جستجوی اینلاین را می‌زند و نتیجه را مستقیم
                # می‌فرستد؛ کاربر فقط «راهنما» می‌نویسد و پنلِ آماده با
                # دکمه‌های کارکننده ظاهر می‌شود.
                await self._send_help_panel(
                    event, help_only=text in ("راهنما", "help"))
                return

            elif text in ("پینگ", "ping"):
                t0 = time.perf_counter()
                await event.edit("...")
                ms = int((time.perf_counter() - t0) * 1000)
                await event.edit(f"`{ms}ms`")

            elif text in ("تایم", "time"):
                kabul = clock_now("kabul"); tehran = clock_now("tehran")
                st = self.clock_settings()
                await event.edit(
                    f"🕐 **ساعت الان**\n\n"
                    f"🇦🇫 افغانستان — کابل: **{kabul.strftime('%H:%M:%S')}** · {jalali_date(kabul)}\n"
                    f"🇮🇷 ایران — تهران: **{tehran.strftime('%H:%M:%S')}** · {jalali_date(tehran)}\n\n"
                    f"مبنای ساعت سلف: **{st['base_label']}** | {'۱۲' if st['hour12'] else '۲۴'} ساعته | "
                    f"فونت: {FONT_FA.get(st['font'], st['font'])}\n"
                    f"نمونه روی نام: **{self.base_name} {st['preview']}**\n\n"
                    "تغییر مبنا: `.تایم افغانستان` یا `.تایم ایران`\n"
                    "قالب: `.تایم ۱۲ ساعته` یا `.تایم ۲۴ ساعته`\n"
                    f"⏱ آپ‌تایم: {self._uptime()}")

            elif text == "ریستارت":
                if self._restart_task and not self._restart_task.done():
                    await event.edit("⏳ ری‌استارت قبلاً در صف است.")
                    return
                await event.edit("⏳ ری‌استارت در ۳ ثانیه...")
                # BUG #7: تسکِ ری‌استارتِ معلق روی نمونه ثبت می‌شود تا در
                # shutdownِ واقعی نمونه cancel شود — ری‌استارتی که بعد از
                # توقفِ نمونه بیدار شود می‌تواند روی همان سشن clientِ جدیدی
                # بسازد (دو کلاینت روی یک .session). گاردِ بالا از overwrite
                # شدنِ این مرجع توسط یک دستورِ «ریستارت» دومِ سریع جلوگیری
                # می‌کند (همان الگویی که _dice_running برای دستورِ دایس دارد)
                # — بدون این گارد، تسکِ قبلی cancel نمی‌شد و ردش گم می‌شد.
                self._restart_task = asyncio.create_task(self._delayed_restart())

            elif text == "حذف" or re.fullmatch(r"حذف\s+\d+", text):
                if event.is_channel and not event.is_group:
                    await event.edit("⛔ حذف در کانال غیرفعال است")
                    return
                if len(parts) == 1:
                    if not event.is_reply:
                        await event.edit("ℹ️ مثال: حذف 5 یا روی پیام ریپلای کن")
                        return
                    r = await event.get_reply_message()
                    if r is None:
                        await event.edit("❌ پیام یافت نشد")
                        return
                    try:
                        await event.delete()
                        await self.client.delete_messages(event.chat_id, r.id, revoke=True)
                    except Exception:
                        pass
                    return
                try:
                    cnt = int(parts[1])
                except ValueError:
                    await event.edit("ℹ️ مثال: حذف 5")
                    return
                if cnt <= 0:
                    return
                # فیکس: سقف MAX_BULK_DELETE روی تعداد قابل‌حذف. بدون این
                # سقف، یک عدد بسیار بزرگ (مثلاً «حذف 999999999») باعث
                # می‌شد iter_messages برای مدت طولانی (بالقوه ساعت‌ها)
                # درخواست پشت درخواست به تلگرام بزند — هم اکانت را برای
                # آن مدت روی همین یک دستور گیر می‌انداخت، هم ریسک FloodWait
                # شدید یا محدودیت از طرف تلگرام را به‌شدت بالا می‌برد.
                if cnt > MAX_BULK_DELETE:
                    await event.edit(
                        f"❌ حداکثر {MAX_BULK_DELETE} پیام در یک بار قابل حذف است. "
                        f"عدد کوچک‌تری بفرست یا دستور را چندبار اجرا کن."
                    )
                    return
                try:
                    messages = []
                    async for m in self.client.iter_messages(event.chat_id, limit=cnt + 1):
                        messages.append(m)
                    deleted_own = 0
                    deleted_others = 0
                    for m in messages:
                        try:
                            await self.client.delete_messages(event.chat_id, m.id, revoke=True)
                            if m.out:
                                deleted_own += 1
                            else:
                                deleted_others += 1
                        except Exception:
                            pass
                    await self.client.send_message(
                        event.chat_id,
                        f"✅ حذف شد: {deleted_own} پیام شما + {deleted_others} پیام طرف مقابل"
                    )
                except Exception as e:
                    await event.edit(_friendly_error(e, "selfbot_cmd"))
                return

            elif text == "حذف پیام هام" or re.fullmatch(r"حذف پیام هام\s+[۰-۹0-9]+", text):
                # UPGRADE_PLAN §20 — فقط پیام‌های خودِ اکانت، دسته‌ای، با
                # رعایتِ FloodWait. کارِ واقعی در پس‌زمینه انجام می‌شود
                # (مثل broadcast) تا سقفِ ۹۰ ثانیه‌ی _safe_handler آن را
                # قطع نکند؛ پیامِ دستور، پیامِ پیشرفت/نتیجه می‌ماند و خودش
                # حذف نمی‌شود. حذف برگشت‌ناپذیر است (در نتیجه هم گفته می‌شود).
                if event.is_channel and not event.is_group:
                    await event.edit("⛔ حذف در کانال غیرفعال است")
                    return
                _limit = None
                if len(parts) > 3:
                    try:
                        _limit = int(parts[3].translate(
                            str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))
                    except ValueError:
                        await event.edit("ℹ️ مثال: حذف پیام هام 10")
                        return
                    if _limit <= 0:
                        return
                    if _limit > self._DELETE_MY_MAX:
                        await event.edit(
                            f"❌ حداکثر {self._DELETE_MY_MAX} پیام در یک بار قابل حذف است. "
                            f"عدد کوچک‌تری بفرست یا دستور را چندبار اجرا کن."
                        )
                        return
                await event.edit(progress_text(
                    "⏳ در حال حذف پیام‌های شما…",
                    0 if _limit else None, done=0, total=_limit,
                    detail=(None if _limit else
                            "✅ تا اینجا حذف شد: 0")))
                self._delete_my_task = _spawn_bg(
                    self._do_delete_my_messages(event, _limit),
                    f"del_my:{self.tag}",
                )
                return

            elif text in ("تبدیل به دایره", "تبدیل به استیکر", "تبدیل به گیف"):
                # UPGRADE_PLAN §16 — روی عکس ریپلای شده؛ بدون عکس، راهنما.
                _kind = {"تبدیل به دایره": "circle",
                         "تبدیل به استیکر": "sticker",
                         "تبدیل به گیف": "gif"}[text]
                await self._handle_photo_convert(event, _kind)
                return

            elif text == "ایدی":
                if event.is_reply:
                    r = await event.get_reply_message()
                    if r is None:
                        await event.edit("❌ پیام یافت نشد")
                        return
                    name = getattr(r.sender, 'first_name', 'نامشخص')
                    await event.edit(f"🆔 `{r.sender_id}` — {name}")
                else:
                    await event.edit("ℹ️ برای دیدن آیدی، روی یک پیام ریپلای کن و «ایدی» را بفرست")
                return

            elif text == "بلاک":
                if event.is_reply:
                    r = await event.get_reply_message()
                    if r is None:
                        await event.edit("❌ پیام یافت نشد")
                        return
                    try:
                        uid = r.sender_id
                        ent = await self.client.get_input_entity(uid)
                        await self.client(BlockRequest(id=ent))
                        await event.edit(f"🚫 بلاک شد: {uid}")
                    except Exception as e:
                        await event.edit(_friendly_error(e, "selfbot_cmd"))
                else:
                    await event.edit("ℹ️ روی پیام کاربر ریپلای کن")
                return

            elif text == "آنبلاک":
                if event.is_reply:
                    r = await event.get_reply_message()
                    if r is None:
                        await event.edit("❌ پیام یافت نشد")
                        return
                    try:
                        ent = await self.client.get_input_entity(r.sender_id)
                        await self.client(UnblockRequest(id=ent))
                        await event.edit("✅ رفع بلاک شد")
                    except Exception as e:
                        await event.edit(_friendly_error(e, "selfbot_cmd"))
                else:
                    await event.edit("ℹ️ روی پیام کاربر ریپلای کن")
                return

            elif text == "ذخیره":
                if not event.is_reply:
                    await event.edit("ℹ️ روی رسانه تایم‌دار ریپلای کن")
                    return
                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return
                ttl = None
                if r.photo:
                    ttl = (getattr(r.photo, 'ttl_seconds', None)
                           or getattr(r.media, 'ttl_seconds', None))
                elif r.video:
                    ttl = (getattr(r.video, 'ttl_seconds', None)
                           or getattr(r.media, 'ttl_seconds', None))
                if not ttl:
                    await event.edit("❌ تایم‌دار نیست")
                    return
                ext = "jpg" if r.photo else "mp4"
                path = os.path.join(DOWNLOADS_DIR, f"save_{random.randint(100000, 9999999)}.{ext}")
                # v2.23.9 (AUDIT-47 51-e#4): نتیجهٔ دانلود چک می‌شود — فایلِ
                # ناقص/ناموجود پاک می‌شود و پیامِ اصلی دست‌نخورده می‌ماند.
                dl = await r.download_media(file=path)
                if not dl:
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except Exception:
                        pass
                    await event.edit("❌ دانلود رسانه ناموفق بود — پیام اصلی دست نخورده است")
                    return
                _chmod_private(path, 0o600)
                _sent = None
                try:
                    sender = getattr(r.sender, 'first_name', 'نامشخص')
                    # v2.23.9 (AUDIT-47 51-e#1): خروجیِ wrapper چک می‌شود —
                    # wrapped_send_file روی ردِ گیتِ anti-ban (سقفِ روزانه/
                    # cooldown/flood) مقدار None برمی‌گرداند؛ قبلاً نتیجه چک
                    # نمی‌شد، finally فایل را پاک می‌کرد، r.delete() پیامِ
                    # تایم‌دار را حذف می‌کرد و «✅ ذخیره شد» می‌گفت — محتوای
                    # فقط-یک‌بار-زندگی برای همیشه نابود می‌شد (همان کلاسِ M11
                    # در _on_incoming که مسیرِ خودکار را در v2.19.4 بست).
                    _sent = await self.client.send_file(
                        "me", path, caption=f"✅ از {sender} | ⏳{ttl}s")
                except Exception as _se:
                    print(f"⚠️ [save] ارسال ناموفق: {_se}")
                finally:
                    if _sent is not None:
                        try:
                            if os.path.exists(path):
                                os.remove(path)
                        except Exception:
                            pass
                if _sent is None:
                    # فایل حفظ می‌شود تا ارسالِ موفق بعدی؛ پیامِ اصلی هم سرِ جایش
                    print(f"💾 [save] ارسال رد شد — فایل حفظ شد: {path}")
                    await event.edit(
                        "⚠️ الان اجازهٔ ارسال نداریم (سقف روزانه/cooldown) — فایل روی "
                        "سرور نگه داشته شد و پیام اصلی حذف نشد؛ بعداً دوباره «ذخیره» بزن.")
                    return
                await r.delete()
                await event.edit("✅ ذخیره شد")
                return

            # v2.12.17 (USER-REQUEST): ارسال دسته‌جمعی به همه‌ی پیوی/گروه‌ها
            # کاربر روی یه پیام ریپلای می‌کنه و می‌نویسه «ارسال به پیوی» یا
            # «ارسال به گروه». ربات اون پیام رو به همه‌ی PVها یا گروه‌های
            # کاربر فوروارد می‌کنه.
            # v2.12.18 (QA6-BROADCAST): FIX critical bugs:
            #   1. wrap در _spawn_bg تا از ۹۰ثانیه‌ی _safe_handler cancel نشه
            #   2. cooldown رو بلافاصله بعد از check ست کن (نه آخرِ loop)
            #   3. از _gate_outbound برای respect کردنِ anti-ban gate استفاده کن
            #   4. _flood_until رو در FloodWait به‌روز کن
            #   5. فقط در chat خودِ کاربر (is_private) کار کنه
            #   6. delay تصادفی ۱-۳ ثانیه
            elif text in ("ارسال به پیوی", "ارسال به گروه", "ارسال به pv", "ارسال به gp"):
                # v2.12.21 (QA7-USER7): فقط در Saved Messages (chat با خود)
                # کار کنه. قبلاً is_private چک می‌شد که شامل PV با هر کس
                # می‌شد — یعنی کاربر می‌تونست تو PV یه دوست دستور رو بزنه و
                # اون دوست هم متنِ دستور و آمار نهایی رو می‌دید. حالا فقط
                # در Saved Messages (self.my_id) مجاز هست.
                if event.chat_id != self.my_id:
                    await event.edit("ℹ️ این دستور فقط در Saved Messages (پیوی خودت) کار می‌کنه.")
                    return
                if not event.is_reply:
                    await event.edit("ℹ️ روی پیام مدنظر ریپلای کن و بنویس:\n• `.ارسال به پیوی` (همه PV)\n• `.ارسال به گروه` (همه گروه‌ها)")
                    return
                r = await event.get_reply_message()
                if r is None:
                    await event.edit("❌ پیام یافت نشد")
                    return

                # تعیین نوع: pv یا group
                _target_type = "pv" if "پیوی" in text or "pv" in text.lower() else "group"

                # rate limit: ۶۰ ثانیه cooldown بین هر بار استفاده از این
                # دستور. اگه کمتر از این فاصله دوباره بزنه، reject می‌شه.
                # v2.12.18: cooldown بلافاصله ست می‌شه (نه آخرِ loop) تا اگه
                # broadcast وسط کار cancel بشه، کاربر نتونه فوراً دوباره بزنه.
                import time as _time_mod
                _now = _time_mod.time()
                _last_broadcast = getattr(self, "_last_broadcast_at", 0.0)
                _BROADCAST_COOLDOWN = 60.0
                # v2.12.29 (DEEP-4 #2): daily broadcast cap — حداکثر ۵
                # broadcast در روز per SelfBot. این از mass-ban جلوگیری
                # می‌کنه.
                _BROADCAST_DAILY_MAX = 5
                # v2.12.31 (DEBUG-1 HIGH-2): Broadcast concurrency check.
                # بدون این چک، کاربر می‌توانست 5 broadcast را به‌صورت همزمان
                # اجرا کند (هر کدام 30 دقیقه طول می‌کشید) → 5000 پیام در 30
                # دقیقه = mass FloodWait → ban. حالا: فقط 1 broadcast همزمان
                # در هر اکانت مجاز است.
                _existing_task = getattr(self, "_broadcast_task", None)
                if _existing_task is not None and not _existing_task.done():
                    try:
                        await event.edit(
                            "⏳ یک ارسال قبلی هنوز در حال اجراست. لطفاً تا پایان "
                            "آن صبر کن. (می‌توانی با /stop آن را لغو کنی.)"
                        )
                    except Exception:
                        pass
                    return
                _broadcast_day = int(_now // 86400)
                _broadcast_today = getattr(self, "_broadcast_today_count", 0)
                _broadcast_day_id = getattr(self, "_broadcast_day_id", 0)
                if _broadcast_day_id != _broadcast_day:
                    _broadcast_day_id = _broadcast_day
                    _broadcast_today = 0
                if _broadcast_today >= _BROADCAST_DAILY_MAX:
                    await event.edit(
                        f"⏳ سقف روزانه‌ی ارسال ({_BROADCAST_DAILY_MAX} بار) "
                        f"تکمیل شده. فردا دوباره تلاش کن."
                    )
                    return
                # BUG-13 (P1-4, §20.9): شمارنده‌ی روزانه فقط بعد از همه‌ی چک‌های
                # رد شدن increment می‌شود — قبلاً قبل از چکِ cooldown زیاد می‌شد
                # و یک درخواستِ ردشده سهمیه‌ی روزانه (از ۵ broadcast) را می‌سوزاند.
                if _now - _last_broadcast < _BROADCAST_COOLDOWN:
                    _remain = int(_BROADCAST_COOLDOWN - (_now - _last_broadcast))
                    await event.edit(f"⏳ لطفاً {_remain} ثانیه دیگر صبر کن و دوباره امتحان کن.")
                    return
                self._broadcast_today_count = _broadcast_today + 1
                self._broadcast_day_id = _broadcast_day_id
                # v2.12.18: ست کنِ فوریِ cooldown
                self._last_broadcast_at = _now

                # شروع broadcast در پس‌زمینه — مهم: خارج از پوششِ ۹۰ ثانیه‌ی
                # _safe_handler اجرا می‌شه. با ۱۰۰۰ تا × ۲ ثانیه = ۳۰+ دقیقه،
                # اگه داخل _safe_handler باشه بعد از ۹۰ ثانیه cancel می‌شد و
                # کاربر روی «در حال ارسال» گیر می‌کرد.
                # v2.12.28: task رو روی self._broadcast_task ذخیره کن
                # تا در shutdown/reconnect بتونیم cancelش کنیم.
                self._broadcast_task = _spawn_bg(
                    self._do_broadcast(event, r, _target_type),
                    f"broadcast:{self.tag}"
                )
                await event.edit(
                    f"📨 شروع ارسال به {'پیوی‌ها' if _target_type == 'pv' else 'گروه‌ها'}...\n"
                    f"⏳ صبر کن، ممکنه چند دقیقه طول بکشه.\n"
                    f"📊 گزارشِ نهایی بعداً ارسال می‌شه."
                )
                return

            elif text == "فوروارد":
                if event.is_reply:
                    r = await event.get_reply_message()
                    if r is None:
                        await event.edit("❌ پیام یافت نشد")
                        return
                    await r.forward_to("me")
                    await event.edit("✅ فوروارد شد")
                else:
                    await event.edit("ℹ️ ریپلای کنید")
                return

            elif text in ("مشخصات", "اطلاعات"):
                if not event.is_reply:
                    await event.edit(
                        "ℹ️ روی پیام کاربر ریپلای کن و بگو: `.اطلاعات`")
                    return
                r = await event.get_reply_message()
                if r is None or not r.sender_id:
                    await event.edit("❌ پیام یا فرستنده یافت نشد")
                    return
                try:
                    await self._send_info_card(event, r.sender_id)
                except Exception as e:
                    await event.edit(_friendly_error(e, "selfbot_cmd"))
                return

            elif " ".join(text.replace("‌", " ").split()) in (
                    "پیام حذف کرده", "پیام حذف شده",
                    "پیام های حذف شده", "حذف کرده", "پیام حذف کرد",
                    "deleted messages", "deleted"):
                if not event.is_reply:
                    await event.edit(
                        "ℹ️ روی پیام کاربر ریپلای کن و بگو: "
                        "`.پیام حذف کرده`")
                    return
                r = await event.get_reply_message()
                if r is None or not r.sender_id:
                    await event.edit("❌ پیام یا فرستنده یافت نشد")
                    return
                try:
                    await self._send_deleted_messages(event, r)
                except Exception as e:
                    await event.edit(_friendly_error(e, "selfbot_cmd"))
                return

            elif text == "سنجاق":
                if not event.is_reply:
                    await event.edit("ℹ️ روی پیام ریپلای کن")
                    return
                try:
                    reply_msg = await event.get_reply_message()
                    await self.client.pin_message(event.chat_id, reply_msg.id)
                    await event.edit("📌 سنجاق شد")
                except errors.ChatAdminRequiredError:
                    await event.edit("⛔ دسترسی ادمین لازم است")
                except Exception as e:
                    await event.edit(_friendly_error(e, "selfbot_cmd"))
                return

        except Exception as e:
            print(f"❌ [{self.tag}/{cmd}]: {e}")
            try:
                await event.edit(_friendly_error(e, "selfbot_cmd"))
            except Exception:
                pass

    async def _delayed_restart(self):
        try:
            await asyncio.sleep(3)
            # BUG E: اگر در این فاصله اکانت متوقف شده (ACCOUNTS خالی/حذف شده) یا
            # نمونه‌ی جدیدی جایگزین این نمونه شده باشد، این ری‌استارتِ معلق نباید
            # روی نمونه‌ی مرده client جدید بسازد — reconnect() خودش start() را صدا
            # می‌زند و یک TelegramClient تازه روی همان فایلِ سشن باز می‌کرد (دو
            # کلاینت روی یک سشن / ری‌استارت بعد از stop). فقط وقتی هنوز همین
            # نمونه، نمونه‌ی ثبت‌شده‌ی Runtime Manager است، ادامه می‌دهد.
            entry = ACCOUNTS.get(self.tag)
            if entry is None or entry.bot is not self:
                return
            await self.reconnect()
        finally:
            # BUG #7: مرجعِ تسک بعد از پایان/لغو پاک می‌شود (تمیزکاریِ خاموشی
            # هم بعد از cancel/await آن را پاک می‌کند — idempotent).
            self._restart_task = None


    async def _delete_dice_attempt(self, chat_id, msg) -> bool:
        """حذف فوری و *تأییدشده* تلاش غلط — قبل از انداختن بعدی.

        ریشه‌ی باگ زنده: در پیوی ربات، حذف revoke=True بدون خطا
        برمی‌گردد ولی پیام از نمای کاربر پاک نمی‌شود (pts_count=0)؛
        کد قبلی نتیجه را دور می‌انداخت و حلقه ادامه می‌داد، پس
        تلاش‌ها روی هم می‌ماندند. حالا نتیجه بررسی می‌شود، در
        پیوی ربات/حذف بی‌اثر با revoke=False (حذف برای خودم)
        دوباره تلاش و نبودن پیام با get_messages تأیید می‌شود؛
        اگر پیام ماند False برمی‌گردد تا حلقه متوقف شود، نه اسپم.
        """
        if msg is None or getattr(msg, "id", None) is None:
            return False

        def _pts(result):
            if result is None:
                return None
            if isinstance(result, (list, tuple)):
                if not result:
                    return 0
                return sum(getattr(r, "pts_count", 1) or 0
                           for r in result)
            return getattr(result, "pts_count", 1)

        async def _gone():
            try:
                found = await self.client.get_messages(
                    chat_id, ids=msg.id)
            except Exception:
                return None
            if found is None:
                return True
            if isinstance(found, (list, tuple)):
                return len(found) == 0 or all(
                    x is None or type(x).__name__ == "MessageEmpty"
                    for x in found)
            return type(found).__name__ == "MessageEmpty"

        try:
            bot_chat = await self._is_bot_chat(chat_id)
        except Exception:
            bot_chat = False
        peer = getattr(msg, "peer_id", None) or chat_id
        for revoke in ((False, True) if bot_chat else (True, False)):
            for attempt in range(3):
                try:
                    delete = getattr(msg, "delete", None)
                    if callable(delete):
                        result = await delete(revoke=revoke)
                    else:
                        result = await self.client.delete_messages(
                            peer, [msg.id], revoke=revoke)
                    if _pts(result) == 0:
                        break  # بی‌اثر بود؛ حالت دیگر حذف را امتحان کن
                    gone = await _gone()
                    if gone is not False:
                        return True
                    break
                except errors.FloodWaitError as e:
                    await asyncio.sleep(
                        max(getattr(e, "seconds", 2), 1)
                        + random.uniform(0.5, 1.5))
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    if attempt == 2:
                        print(f"⚠️ [{self.tag}] حذف تلاش بازی نشد: {e}")
                        break
                    await asyncio.sleep(0.4 * (attempt + 1))
        return await _gone() is True

    async def _run_dice_game(self, chat_id: int, dice_text: str,
                             target: int = None) -> None:
        """بازی تضمینی همون‌جا، بدون فوروارد: دایس در همان چت انداخته
        می‌شود، نتیجه‌ی غلط سریع پاک می‌شود و دوباره می‌اندازد تا
        دقیقاً همان نتیجه‌ای که کاربر گفت بیاید و بماند
        (`.تاس 6` → 6، `.تاس 1` → 1، `.اسلات` → 777،
        `.اسلات لیمو` → لیمو). تسک مستقل است تا سقف ۹۰ ثانیه‌ی
        هندلر عادی (مخصوصاً اسلات) قطعش نکند؛ بین تلاش‌ها مکث
        کوتاه ضدفلاد هست و FloodWait تلگرام رعایت می‌شود."""
        if dice_text not in _DICE_MAP:
            return
        emoji, max_val = _DICE_MAP[dice_text]
        if target is None:
            target = max_val
        deadline = time.monotonic() + _DICE_SAFETY_CEILING
        # سقف تلاش: اسلات 777 شانس 1/64 دارد؛ بقیه 1/6 یا 1/5.
        _max_attempts = 300 if max_val >= 64 else 80
        _attempts = 0

        async def _tell(msg_text):
            _tok = _DICE_GATE_BYPASS.set(True)
            try:
                await self.client.send_message(chat_id, msg_text)
            except Exception:
                pass
            finally:
                _DICE_GATE_BYPASS.reset(_tok)

        try:
            while True:
                _attempts += 1
                if _attempts > _max_attempts:
                    print(f"⚠️ [{self.tag}] دایس {emoji}: سقف "
                          f"{_max_attempts} تلاش بدون رسیدن به {target}")
                    await _tell(
                        "⚠️ بازی متوقف شد: بعد از "
                        f"{_max_attempts} تلاش نتیجه دلخواه نیامد؛ "
                        "تلاش‌های غلط همه پاک شده‌اند. دوباره امتحان کن.")
                    return
                entry = ACCOUNTS.get(self.tag)
                if entry is not None and entry.bot is not self:
                    return
                if time.monotonic() >= deadline:
                    print(f"⚠️ [{self.tag}] دایس {emoji}: سقف ایمنی "
                          f"{_DICE_SAFETY_CEILING}s بدون رسیدن به {target}")
                    await _tell(
                        "⚠️ بازی متوقف شد: زمان مجاز تمام شد و نتیجه "
                        "دلخواه نیامد؛ دوباره امتحان کن.")
                    return
                _dice_tok = _DICE_GATE_BYPASS.set(True)
                try:
                    msg = await self.client.send_message(
                        chat_id, file=InputMediaDice(emoticon=emoji))
                except errors.FloodWaitError as e:
                    await asyncio.sleep(
                        max(getattr(e, "seconds", 2), 1)
                        + random.uniform(1.5, 3.5))
                    continue
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    print(f"⚠️ [{self.tag}] دایس {emoji} خطا (توقف): {e}")
                    return
                finally:
                    _DICE_GATE_BYPASS.reset(_dice_tok)
                if msg is None:
                    print(f"⚠️ [{self.tag}] دایس {emoji}: ارسال خالی، توقف")
                    return
                value = getattr(getattr(msg, "media", None), "value", None)
                if value is None:
                    value = getattr(getattr(msg, "dice", None),
                                    "value", None)
                if value is None:
                    print(f"⚠️ [{self.tag}] دایس {emoji}: مقدار نامشخص، توقف")
                    await _tell(
                        "⚠️ بازی متوقف شد: نتیجه بازی از تلگرام خوانده "
                        "نشد؛ دوباره امتحان کن.")
                    return
                if value == target:
                    return  # همان نتیجه آمد و ماند — بدون فوروارد
                # غلط بود: اول سریع پاکش کن، بعد دوباره بنداز.
                # اگر حذف در این چت ممکن نیست، متوقف شو و واضح بگو —
                # تلاش‌های غلط نباید پشت سر هم در چت بمانند.
                if not await self._delete_dice_attempt(chat_id, msg):
                    _tok = _DICE_GATE_BYPASS.set(True)
                    try:
                        await self.client.send_message(
                            chat_id,
                            "⚠️ بازی متوقف شد: در این چت نمی‌توانم "
                            "تلاش‌های غلط را حذف کنم، برای همین ادامه "
                            "نمی‌دهم تا چت شلوغ نشود. در گروه یا پیوی "
                            "معمولی دوباره امتحان کن.")
                    except Exception:
                        pass
                    finally:
                        _DICE_GATE_BYPASS.reset(_tok)
                    return
                await asyncio.sleep(random.uniform(0.45, 0.9))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"⚠️ [{self.tag}] دایس {emoji}: خطای غیرمنتظره: {e}")
        finally:
            self._dice_running = False
            self._dice_task = None
    async def reconnect(self):
        if self._reconnecting:
            return
        self._reconnecting = True
        self._set_status("reconnecting")
        try:
            was_time = self.time_enabled
            was_enabled = self.enabled
            was_bio_enabled = self.bio_enabled
            was_base_bio = self.base_bio
            was_tabchi_enabled = self.tabchi_enabled
            was_tabchi_chat = self.tabchi_chat
            was_tabchi_text = self.tabchi_text
            was_tabchi_media = self.tabchi_media
            was_tabchi_interval = self.tabchi_interval
            was_tabchi_next_run_at = self.tabchi_next_run_at

            try:
                self.time_enabled = False
                self.bio_enabled = False
                # توقفِ مشترکِ تسک‌های پس‌زمینه (همان پیاده‌سازیِ واحدِ
                # stop/_cleanup_after_failed_start). _memory_log_task عمداً
                # cancel نمی‌شود — کاملاً مستقل از self.client است و نیازی
                # نیست در هر reconnect از نو ساخته شود.
                await self._cancel_background_tasks(
                    destructive_tabchi=False, cancel_memory_log=False,
                    # BUG #6/#7: reconnect خاموش‌کردن نمونه نیست — بازیِ دایسِ
                    # در جریان باید ادامه دهد و ری‌استارتِ معلق نباید خودش را
                    # cancel کند.
                    cancel_dice=False, cancel_restart=False,
                )
            except Exception:
                pass

            # قبل از disconnect، سشن را صریحاً save می‌کنیم تا فایل‌های
            # -journal/-wal/-shm که در ابتدای start() حذف می‌شوند، زیر پای
            # یک handle باز حذف نشوند (که می‌تواند سشن را خراب یا قفل کند).
            try:
                if self.client:
                    self.client.session.save()
            except Exception:
                pass
            try:
                if self.client:
                    await asyncio.wait_for(self.client.disconnect(), timeout=15)
            except asyncio.TimeoutError:
                print(f"⚠️ [{self.tag}] تایم‌اوت در disconnect حین reconnect — ادامه می‌دهیم")
            except Exception as e:
                print(f"⚠️ [{self.tag}] خطا هنگام disconnect: {e}")

            self.client = None
            self._handlers_registered = False

            await asyncio.sleep(4)
            try:
                await self.start(interactive=False)
                if was_time and not self.time_enabled:
                    self.time_enabled = True
                    await self._start_time_loops()
                if was_enabled:
                    self.enabled = True

                if was_bio_enabled and (not self.bio_task or self.bio_task.done()):
                    self.base_bio = self.base_bio or was_base_bio
                    self.bio_enabled = True
                    await self._start_bio_loop()

                # لایه‌ی محافظتی اضافه برای تبچی: _load_persisted_state (که
                # داخل start() صدا زده شد) باید خودش تبچی را از روی DB
                # resume کرده باشد. اگر به هر دلیلی این اتفاق نیفتاده، از
                # مقادیر تازه‌ی in-memory که همین بالا نگه داشتیم استفاده
                # می‌کنیم.
                if was_tabchi_enabled and (not self.tabchi_task or self.tabchi_task.done()):
                    self.tabchi_chat = self.tabchi_chat or was_tabchi_chat
                    self.tabchi_text = self.tabchi_text or was_tabchi_text
                    self.tabchi_media = self.tabchi_media or was_tabchi_media
                    self.tabchi_interval = self.tabchi_interval or was_tabchi_interval
                    self.tabchi_next_run_at = self.tabchi_next_run_at or was_tabchi_next_run_at
                    if self.tabchi_chat and (
                        self.tabchi_text or (self.tabchi_media and os.path.exists(self.tabchi_media))
                    ):
                        self.tabchi_enabled = True
                        await self._start_tabchi()
                        print(f"♻️ [{self.tag}] تبچی از طریق لایه‌ی محافظتی اضافه resume شد")
            except Exception as e:
                print(f"❌ [{self.tag}] reconnect ناموفق: {e}")
                # اگر start() وسطِ راه (بعد از ساخت تسک‌های پس‌زمینه‌ی همین
                # نمونه) شکست خورده باشد، تسک‌های ناقص همین‌جا متوقف می‌شوند —
                # وگرنه تا تلاشِ بعدیِ reconnect (که آن‌ها را از نو می‌سازد)
                # روی همین نمونه‌ی نیمه‌کاره زنده می‌ماندند. best-effort:
                # خطای تمیزکاری هرگز خطای اصلیِ reconnect را نمی‌پوشاند.
                try:
                    await self._cleanup_after_failed_start()
                except Exception:
                    pass
                raise
        finally:
            self._reconnecting = False

    async def run(self):
        """
        حلقه‌ی اصلی نگه‌داری اتصال. هر Exception کش می‌شود، backoff نمایی
        اعمال می‌شود، و در صورت شکست پیاپی reconnect، پروسه دوباره تلاش
        می‌کند.

        اگر یک خطای احراز هویت غیرقابل‌بازیابی رخ دهد، این حلقه به‌طور
        تمیز از این اکانت خارج می‌شود؛ مسئولیت متوجه‌کردن کاربر با run_bot()
        است.
        """
        consecutive_failures = 0
        MAX_BACKOFF = 300  # حداکثر ۵ دقیقه بین تلاش‌ها در قطعی‌های طولانی

        while True:
            if self._fatal_auth_error:
                self._set_status("auth_failed")
                print(f"🛑 [{self.tag}] خطای احراز هویت غیرقابل‌بازیابی — دیگر تلاشی برای reconnect انجام نمی‌شود.")
                try:
                    set_state(self.tag, "fatal_auth_error", True)
                except Exception:
                    pass
                return

            try:
                if self.client is None:
                    raise ConnectionError("client is None قبل از run_until_disconnected")
                await self.client.run_until_disconnected()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if _is_fatal_auth_error(e):
                    print(f"🛑 [{self.tag}] خطای احراز هویت غیرقابل‌بازیابی در run_until_disconnected: {e}")
                    self._fatal_auth_error = True
                    self._set_status("auth_failed")
                    # PATCH (v2.0.10): notify OWNER + increment ban counter
                    await self._on_fatal_auth(str(e), exc=e)
                    continue
                _em = str(e).lower()
                if "readonly" in _em or "read-only" in _em or "read only" in _em:
                    # خطای «سشن فقط‌خواندنی» — قبل از reconnect، سلامت سشن را
                    # بررسی کن. اگر مالک همان user باشد، check_session_health
                    # خودش mode را امن اصلاح می‌کند و reconnect بعدی موفق
                    # می‌شود؛ اگر قابل رفع نباشد، وضعیت error صادقانه می‌ماند
                    # (نه «فعال»ِ دروغین) و با backoff عادی تلاش ادامه می‌یابد.
                    _health = check_session_health(self.tag)
                    if not _health["ok"]:
                        print(f"❌ [SESSION][{self.tag}][ERROR] {_health['error']} "
                              f"(pid={os.getpid()}, runtime_state={self.runtime_status}, "
                              f"session_path={_session_file_for(self.tag)})")
                    else:
                        print(f"✅ [SESSION][{self.tag}][CHECK] سشن سالم شد — reconnect ادامه می‌یابد")
                print(f"⚠️ [{self.tag}] قطع شد: {e}")
                if DEBUG:
                    import traceback
                    traceback.print_exc()

            if self._fatal_auth_error:
                continue

            # فیکس مهم: قبلاً اینجا قبل از هر تلاش برای reconnect، یک
            # backoff نمایی (که می‌توانست تا ۵ دقیقه طول بکشد) اجرا می‌شد —
            # یعنی از لحظه‌ای که کلاینت واقعاً قطع می‌شد تا لحظه‌ای که
            # reconnect() صدا زده می‌شد و حلقه‌های پس‌زمینه (name/bio/presence)
            # را متوقف می‌کرد، این حلقه‌ها همچنان روی یک کلاینت مرده فعال
            # می‌ماندند و هر چند ثانیه یک‌بار با خطای "Cannot send requests
            # while disconnected" شکست می‌خوردند — دقیقاً چیزی که در لاگ
            # دیده می‌شد. حالا reconnect() بلافاصله و بدون تأخیر بعد از
            # تشخیص قطعی صدا زده می‌شود؛ backoff نمایی فقط وقتی اعمال
            # می‌شود که خودِ تلاش reconnect() شکست بخورد (یعنی مشکل واقعاً
            # در اتصال مجدد است، نه در انتظار بی‌دلیل قبل از حتی امتحان‌کردن).
            wait_time = min(10 * (2 ** min(consecutive_failures, 5)), MAX_BACKOFF)
            self._set_status("reconnecting")

            try:
                await self.reconnect()
                consecutive_failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if _is_fatal_auth_error(e):
                    print(f"🛑 [{self.tag}] خطای احراز هویت غیرقابل‌بازیابی هنگام reconnect: {e}")
                    self._fatal_auth_error = True
                    self._set_status("auth_failed")
                    # PATCH (v2.0.10): notify OWNER + increment ban counter
                    await self._on_fatal_auth(str(e), exc=e)
                    continue
                consecutive_failures += 1
                print(
                    f"❌ reconnect [{self.tag}] شکست خورد (تلاش ناموفق پیاپی: "
                    f"{consecutive_failures}) — دوباره در {wait_time}s: {e}"
                )
                if DEBUG:
                    import traceback
                    traceback.print_exc()
                # اینجا (فقط بعد از شکست واقعی reconnect) صبر می‌کنیم تا
                # دور بعدی — این جای درست backoff نمایی است، نه قبل از
                # اولین تلاش.
                await asyncio.sleep(wait_time)
                # عمداً هیچ raise/return وجود ندارد — حلقه‌ی while True ادامه
                # می‌دهد و در دور بعدی دوباره تلاش می‌کند.

    async def _cancel_background_tasks(self, *, destructive_tabchi: bool,
                                       cancel_memory_log: bool = True,
                                       cancel_dice: bool = True,
                                       cancel_restart: bool = True) -> None:
        """
        تنها منبعِ حقیقت برای «توقفِ همه‌ی تسک‌های پس‌زمینه‌ی متعلق به همین
        نمونه» — stop()، reconnect() و تمیزکاریِ شروعِ ناموفق همه از همین یک
        پیاده‌سازی استفاده می‌کنند تا نتوانند از هم فاصله بگیرند. idempotent:
        مرجعِ None یا تسکِ تمام‌شده رد می‌شود؛ صدا زدنِ چندباره امن است.

        destructive_tabchi:
          True  → _stop_tabchi (shutdown عادی: پاک‌سازیِ کامل + حذف رسانه از دیسک)
          False → _pause_tabchi_task (فقط توقفِ تسک؛ پیکربندی تبچی دست‌نخورده
                  می‌ماند — برای شروعِ ناقص و reconnect که تبچی باید قابل
                  بازیابی باشد)

        cancel_memory_log:
          False فقط در reconnect — حلقه‌ی حافظه کاملاً مستقل از self.client
          است و نیازی نیست در هر reconnect از نو ساخته شود.

        cancel_dice / cancel_restart:
          فقط در shutdownِ واقعی نمونه (stop / شروعِ ناموفق) True هستند — در
          reconnect False تا بازیِ دایسِ در جریان از کلاینتِ جدید ادامه دهد و
          یک ری‌استارتِ معلق خودش را cancel نکند (BUG #6/#7).
        """
        await self._stop_time_loops()
        await self._stop_bio_loop()
        await self._stop_presence_loop()
        if destructive_tabchi:
            await self._stop_tabchi()
        else:
            await self._pause_tabchi_task()
        await self._stop_watchdog()
        if cancel_memory_log and self._memory_log_task:
            self._memory_log_task.cancel()
            await asyncio.gather(self._memory_log_task, return_exceptions=True)
            self._memory_log_task = None
        # BUG #6/#7: تسک‌های دایس/ری‌استارتِ معلق هم متعلق به همین نمونه‌اند —
        # در shutdownِ واقعی cancel و واقعاً await می‌شوند (مرجع هم پاک
        # می‌شود). idempotent: مرجعِ None یا تسکِ تمام‌شده رد می‌شود.
        if cancel_dice and self._dice_task:
            self._dice_task.cancel()
            await asyncio.gather(self._dice_task, return_exceptions=True)
            self._dice_task = None
        if cancel_restart and self._restart_task:
            self._restart_task.cancel()
            await asyncio.gather(self._restart_task, return_exceptions=True)
            self._restart_task = None
        # v2.12.28 (HUNT-2 #1): broadcast task رو cancel کن در shutdown.
        # CancelledError handler در _do_broadcast پیام «ناقص متوقف شد»
        # به Saved Messages می‌فرسته.
        if self._broadcast_task and not self._broadcast_task.done():
            self._broadcast_task.cancel()
            await asyncio.gather(self._broadcast_task, return_exceptions=True)
            self._broadcast_task = None

    async def _cleanup_after_failed_start(self):
        """
        فقط برای نمونه‌ای که start() آن وسطِ راه (بعد از ساخت برخی تسک‌های
        پس‌زمینه) شکست خورده است: همه‌ی تسک‌های متعلق به همین نمونه را cancel
        و واقعاً await می‌کند تا هیچ حلقه‌ی پس‌زمینه‌ای بعد از شکستِ استارت
        زنده نماند — run_bot دوباره تلاش می‌کند و نمونه‌ی تازه‌ای می‌سازد و
        تسک‌های نمونه‌ی مرده (presence/watchdog/memory/name/bio/tabchi) نباید
        روی همان event loop باقی بمانند.

        عمداً از stop() استفاده نمی‌کند: stop() برای shutdown عادی است و شامل
        disconnect/save/close و پاک‌سازیِ مخربِ قابلیت‌ها (مثلاً _stop_tabchi
        که فایلِ رسانه‌ی تبچی را از دیسک حذف می‌کند) است — این‌جا فقط تسک‌ها
        متوقف می‌شوند؛ مالکِ disconnect/save/close خودِ run_bot است و نباید
        دوبار اجرا شود. امن است که چند بار صدا زده شود (همه‌ی _stop_* های
        موجود idempotent هستند و مرجعِ None را رد می‌کنند).

        پیاده‌سازیِ مشترک: _cancel_background_tasks(destructive_tabchi=False).
        """
        await self._cancel_background_tasks(destructive_tabchi=False)

    async def stop(self):
        # PATCH (v2.2.0 REGRESSION FIX): re-add None-check که در commit
        # 59a8baf (revert to v2.0) حذف شده بود ولی commit message صریحاً
        # نوشته بود «can be re-applied on top of v2.0 in a future commit
        # if needed». حالا re-apply می‌کنیم چون بدون این check، اگر
        # start() شکست بخوره و self.client = None بمونه، stop() در هر
        # finally بلوک ۳ AttributeError لاگ می‌کنه (disconnect, save,
        # close) و خطاهای نمایشی در لاگ تولید می‌کند.
        if self.client is None:
            # تسک‌های پس‌زمینه‌ی مربوط به اکانت ممکنه هنوز زنده باشن —
            # بدون اطمینان از cancel شدنشون، تسک‌های مرده روی event loop
            # باقی می‌مونن.
            await self._cancel_background_tasks(destructive_tabchi=True)
            self._clear_tracker_cache()
            return
        self.enabled = self.time_enabled = self.online_enabled = self.bio_enabled = False
        # توقفِ مشترکِ تسک‌های پس‌زمینه — destructive_tabchi=True چون shutdown
        # عادی است (پاک‌سازیِ کامل تبچی + حذف رسانه از دیسک).
        await self._cancel_background_tasks(destructive_tabchi=True)
        self._clear_tracker_cache()
        # ─── ترتیب صحیح shutdown ──────────────────────────────────────────
        # اول disconnect (داخل تلتون entities را ذخیره و سشن را می‌بندد)،
        # بعد save/close صریح. هرگز سشن را قبل از قطع‌کردن نمی‌بندیم تا
        # تلتون بعد از close دوباره به آن write نکند. خطاهای سشن swallow
        # نمی‌شوند — با tag و stage لاگ می‌شوند.
        try:
            await asyncio.wait_for(self.client.disconnect(), timeout=15)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"❌ [SESSION][{self.tag}][DISCONNECT] خطا هنگام قطع: {type(e).__name__}: {str(e)[:120]}")
        try:
            self.client.session.save()
        except Exception as e:
            print(f"❌ [SESSION][{self.tag}][SAVE] خطا هنگام ذخیره‌ی سشن: {type(e).__name__}: {str(e)[:120]}")
        try:
            self.client.session.close()
        except Exception as e:
            print(f"❌ [SESSION][{self.tag}][CLOSE] خطا هنگام بستن سشن: {type(e).__name__}: {str(e)[:120]}")
        self._set_status("stopped")

# ══════════════════════════════════════════════════════════
#  توابع کمکی برای اضافه/حذف اکانت (تعاملی)
# ══════════════════════════════════════════════════════════

