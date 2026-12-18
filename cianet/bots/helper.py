"""HelperBot — ربات راهنما.

این فایل به‌صورت مکانیکی از main.py تک‌فایلی تفکیک شده است (v2.16.0).
بدنه‌ی کلاس‌ها بایت‌به‌بایت همان main.py است؛ فقط هدرِ import تولید شده.
"""

# stdlib / third-party — همان importهای اصلی main.py
from telethon import TelegramClient
import asyncio
from telethon import events
import copy
import os
import re
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

# آدرس مینی‌اپ — همان دامنه‌ی ثابت پروژه؛ اگر PANEL_URL ست شده باشد
# از آن خوانده می‌شود (مثل بقیه‌ی جاهای کد). هیچ توکنی اینجا نیست.
_MINIAPP_BASE = (os.environ.get("PANEL_URL", "").strip().rstrip("/")
                 or "https://cianet-self.duckdns.org")
MINIAPP_URL = _MINIAPP_BASE + "/miniapp/"

# هسته‌ی مشترک — ثابت‌ها/توابع مشترک
from cianet.core import (
    CIANET_SUPPORT_CONTACT,
    DB_PATH,
    HELPER_BOT_TOKEN,
    HELPER_HOME_EN,
    HELPER_HOME_FA,
    HELPER_ORDER,
    HELPER_SESSION_NAME,
    HELPER_TOPICS_EN,
    HELPER_TOPICS_FA,
    OWNER_ID,
    ROLE_ADMIN,
    ROLE_OWNER,
    SESSIONS_DIR,
    _first_account_creds,
    _helper_is_trigger,
    _helper_normalize,
    get_role,
    load_config,
)

# کلاس‌های هم‌خانواده / توابعِ جابه‌جا‌شده
from cianet.bots.ui import UI
from cianet.welcome import (
    DEFAULT_WELCOME_FRAME,
    build_panel_caption,
    build_panel_caption_html,
    build_panel_card,
    panel_display_name,
)


class HelperBot:
    """
    رباتِ راهنمای دستورات — مستقل از پنل، با توکنِ خودش.

    محتوای آموزشی + چند تنظیم مشترک کاربر (قالب پیام، حضور، ضد حذف،
    صف کپی محتوا، متن‌های پاسخ) را با همان DB مشترک مینی‌اپ/سلف
    مدیریت می‌کند؛ همیشه فقط برای خودِ فرستنده (event.sender_id) و
    بدون دسترسی به توکن‌ها/سشن‌ها/رمزها.
    """

    # نمونه‌ی زنده‌ی ربات کمکی — تا سلف نتیجه‌ی ادمین‌های گروه و
    # نوتیف‌های ردیاب را داخل همین ربات (نه ربات اصلی) بفرستد.
    _live_instance = None

    def __init__(self):
        self.client = None
        self._pending = {}  # user_id -> (kind, value, ts)
        # کش کارت پنل اینلاین: user_id -> (key, input_photo, ts)
        # ساخت کارت + دانلود عکس پروفایل + آپلود عکس در هر .پنل روی
        # سرور ضعیف از تایم‌اوت سلف رد می‌شد و پنل بدون دکمه می‌آمد.
        self._panel_photo_cache = {}

    @classmethod
    def live_client(cls):
        bot = cls._live_instance
        client = getattr(bot, "client", None) if bot is not None else None
        if client is None:
            return None
        try:
            if not client.is_connected():
                return None
        except Exception:
            pass
        return client

    @staticmethod
    def _quote_html(text, expandable=True):
        from cianet.miniapp_api import markdown_to_blockquote_html
        return markdown_to_blockquote_html(text or "",
                                           expandable=expandable)

    @staticmethod
    async def send_via_helper(owner_id, text):
        """پیام متنی نقل‌قولی از ربات کمکی به پیوی کاربر؛ پیام را
        برمی‌گرداند تا فراخوان بتواند همان را ویرایش کند (پیشرفت
        ادمین‌های گروه). نبود ربات/خطا -> None، بدون ارسال از ربات
        اصلی."""
        client = HelperBot.live_client()
        if client is None or not owner_id:
            return None
        try:
            try:
                return await client.send_message(
                    owner_id, HelperBot._quote_html(text),
                    parse_mode="html")
            except Exception:
                try:
                    return await client.send_message(
                        owner_id,
                        HelperBot._quote_html(text, expandable=False),
                        parse_mode="html")
                except Exception:
                    return await client.send_message(owner_id, text)
        except Exception as e:
            print(f"⚠️ [helper-delivery] {type(e).__name__}")
            return None

    @staticmethod
    async def edit_via_helper(message, text) -> bool:
        """ویرایش همان پیام ربات کمکی با نقل‌قول برجسته."""
        if message is None:
            return False
        try:
            try:
                await message.edit(HelperBot._quote_html(text),
                                   parse_mode="html")
            except Exception:
                await message.edit(
                    HelperBot._quote_html(text, expandable=False),
                    parse_mode="html")
            return True
        except Exception:
            return False

    @staticmethod
    async def deliver_via_helper(owner_id, text=None, file=None,
                                 caption=None, voice_note=False,
                                 progress_callback=None) -> bool:
        """تحویل متن/فایل به پیوی همین ربات کمکی. False یعنی فراخوان
        خودش مسیر جایگزین (Saved Messages) را برود — هرگز ربات اصلی."""
        client = HelperBot.live_client()
        if client is None or not owner_id:
            return False
        try:
            if file is not None:
                _cap = caption or None
                if _cap:
                    try:
                        await client.send_file(
                            owner_id, file,
                            caption=HelperBot._quote_html(_cap),
                            parse_mode="html",
                            voice_note=bool(voice_note),
                            progress_callback=progress_callback)
                        return True
                    except Exception:
                        pass
                await client.send_file(
                    owner_id, file, caption=_cap,
                    voice_note=bool(voice_note),
                    progress_callback=progress_callback)
                return True
            if text:
                return await HelperBot.send_via_helper(
                    owner_id, text) is not None
        except Exception as e:
            print(f"⚠️ [helper-delivery] {type(e).__name__}")
        return False

    @staticmethod
    def _ui_lang(user_id):
        """زبان مشترک پنل ربات و مینی‌اپ از دیتابیس مشترک (saas.db)."""
        try:
            from cianet.miniapp_api import get_ui_lang
            return get_ui_lang(DB_PATH, int(user_id))
        except Exception:
            return "fa"

    @staticmethod
    def _set_ui_lang(user_id, lang):
        try:
            from cianet.miniapp_api import set_ui_lang
            return set_ui_lang(DB_PATH, int(user_id), lang)
        except Exception:
            return "en" if lang == "en" else "fa"

    # ── گیت فعال‌سازی: پنل کامل فقط برای سلف فعال (یا ادمین) ──────
    # همان وضعیت مشترک مینی‌اپ: اکانت متعلق به کاربر در config و
    # حالت اتصال غیررسمی (cianet.self_login.self_is_activated).
    # کاربر فعال‌نشده فقط فعال‌سازی/راهنما/پشتیبانی/اشتراک می‌بیند.
    @staticmethod
    def _is_admin(user_id) -> bool:
        try:
            return get_role(int(user_id), OWNER_ID) in (
                ROLE_OWNER, ROLE_ADMIN)
        except Exception:
            return False

    @staticmethod
    def _panel_unlocked(user_id) -> bool:
        if not user_id:
            return False
        if HelperBot._is_admin(user_id):
            return True
        try:
            from cianet.self_login import self_is_activated
            return self_is_activated(load_config(), user_id, DB_PATH)
        except Exception:
            return False

    @staticmethod
    def _self_enabled(user_id) -> bool:
        """سلف روشن است؟ همان bot_states["enabled"] مشترک دستور
        نقطه‌دار/پنل/مینی‌اپ. ادمین مستثناست (پنل ادمین)."""
        if not user_id:
            return False
        if HelperBot._is_admin(user_id):
            return True
        try:
            from cianet import core as _core
            tag = HelperBot._self_feature_tag(user_id)
            if not tag:
                return False
            return bool((_core.get_all_state(tag) or {}).get("enabled"))
        except Exception:
            return False

    # سلف خاموش: فقط این دکمه‌ها کار می‌کنند (خانه/زبان/بستن و
    # صفحه‌ی سلف برای روشن‌کردن دوباره + تایید/لغو خاموش‌کردن).
    _SELF_OFF_ALLOWED = {
        "hclose", "hnoop", "nav:noop", "hf:sf",
        "hf:sf:tgl:enabled", "hf:sf:offok", "hf:sf:offcancel",
    }

    @staticmethod
    def _self_off_callback_allowed(data: str) -> bool:
        return (data in HelperBot._SELF_OFF_ALLOWED
                or data.startswith(("hh:", "hl:", "hpage:")))

    # ── مالکیت پنل: دکمه‌ها فقط برای کسی که پنل را باز کرده ──────
    # آیدی عددی مالک داخل callback data هر دکمه‌ی پنل رمزگذاری
    # می‌شود (o<owner_id>|<route>) و در هر کالبک با sender مقایسه
    # می‌شود. کاربر دیگر (مثلاً عضو گروهی که پنل اینلاین در آن
    # فرستاده شده) فقط هشدار می‌گیرد و هیچ عملی انجام نمی‌شود؛
    # شامل صفحه‌ها، ابزارها، زبان، راهنما و بستن پنل. کالبک قدیمی
    # بدون مالک هم رد می‌شود تا پنل‌های قبلی قابل سوءاستفاده نباشند
    # (مالک با `.پنل` پنل تازه می‌گیرد).
    PANEL_NOT_YOURS = "🚫 این پنل مال تو نیست، برو برای خودت فعال بکن"
    _OWNER_CB_RE = re.compile(r"^o(\d+)\|(.*)$", re.DOTALL)

    @staticmethod
    def _encode_owner_callback(data: str, owner_id) -> str:
        _owner, inner = HelperBot._decode_owner_callback(data)
        return f"o{int(owner_id)}|{inner}"

    @staticmethod
    def _decode_owner_callback(data: str):
        m = HelperBot._OWNER_CB_RE.match(data or "")
        if not m:
            return None, data or ""
        return int(m.group(1)), m.group(2)

    @staticmethod
    def _linked_panel_ids(owner, sender_id) -> bool:
        """پنل با آیدی اکانت سلف مهر خورده ولی مالک ربات (owner_user_id)
        رویش می‌زند، یا برعکس — هر دو یک نفرند و باید مجاز باشند.
        همین ناهماهنگی آیدی‌ها باعث «این پنل مال تو نیست» برای خود
        مالک می‌شد."""
        try:
            from cianet.self_login import account_owner_ids
            pair = {int(owner), int(sender_id)}
            for acc in (load_config() or {}).values():
                ids = account_owner_ids(acc)
                if pair <= ids:
                    return True
        except Exception:
            pass
        return False

    @staticmethod
    def _check_panel_owner(data: str, sender_id, chat_id=None,
                           is_private=False):
        """(مجاز؟, route داخلی) — مالک پنل همیشه مجاز است.

        مجاز: خود مالک، مالکِ اکانت سلفِ مهرخورده (آیدی‌های لینک‌شده
        در config)، ادمین، و پنلِ پیویِ خود کاربر (chat_id == sender).
        بقیه — مخصوصاً عضو گروه روی پنل اینلاین دیگری — مسدودند.
        کالبک قدیمی بدون مالک فقط در پیوی خود کاربر/ادمین مجاز است.
        """
        owner, inner = HelperBot._decode_owner_callback(data)
        try:
            sender_id = int(sender_id)
        except (TypeError, ValueError):
            return False, inner
        if owner is not None and sender_id == owner:
            return True, inner
        if HelperBot._is_admin(sender_id):
            return True, inner
        # پیوی ربات: زننده‌ی دکمه همان صاحب پنل است، حتی اگر
        # chat_id با sender_id یکی نباشد (در پیوی ربات chat_id
        # گاهی آیدی خود ربات/peer دیگری است و شرط برابری، مالک را
        # اشتباهی با «این پنل مال تو نیست» رد می‌کرد — باگ زنده
        # 2026-12-13). chat_id مثبت یعنی peer کاربر (پیوی)؛ گروه و
        # کانال منفی‌اند و همچنان با مهر مالک قفل می‌مانند.
        try:
            _chat = int(chat_id) if chat_id is not None else None
        except (TypeError, ValueError):
            _chat = None
        if owner is None and (bool(is_private)
                              or (_chat is not None and _chat > 0)):
            # کالبک قدیمی بدون مهر مالک در پیوی خود کاربر
            return True, inner
        if owner is not None and HelperBot._linked_panel_ids(
                owner, sender_id):
            return True, inner
        return False, inner

    @staticmethod
    def _own_buttons(buttons, owner_id):
        """همه‌ی دکمه‌های کالبکی را به مالک پنل مهر می‌زند.

        دکمه‌های URL (لینک ربات اصلی/پشتیبانی) کالبک ندارند و
        دست‌نخورده می‌مانند. ساختار ردیف‌ها و رنگ/استایل دکمه حفظ
        می‌شود (کپی کم‌عمق از همان دکمه با data تازه).
        """
        if buttons is None or not owner_id:
            return buttons
        try:
            owner_id = int(owner_id)
        except (TypeError, ValueError):
            return buttons
        if isinstance(buttons, (list, tuple)):
            return [HelperBot._own_buttons(b, owner_id)
                    for b in buttons]
        data = UI.button_data(buttons)
        url = getattr(buttons, "url", None) or getattr(
            getattr(buttons, "type", None), "url", None)
        if data is None or url:
            return buttons
        if isinstance(data, bytes):
            try:
                data = data.decode()
            except Exception:
                return buttons
        encoded = HelperBot._encode_owner_callback(str(data), owner_id)
        if len(encoded.encode()) > 64:
            # سقف callback data تلگرام؛ چنین routeای در پنل نیست،
            # ولی اگر بود بدون مهر فرستاده نمی‌شود تا قفل نشکند.
            return buttons
        return UI.with_button_data(buttons, encoded.encode())

    @staticmethod
    def _stamp_event(event, owner_id=None):
        """edit/respond این رویداد را طوری می‌پیچد که هر دکمه‌ی
        ارسالی/ویرایشی خودکار مهر مالک بگیرد؛ یعنی همه‌ی صفحه‌ها و
        ابزارها و بستن پنل، بدون جا افتادن هیچ call siteای."""
        owner = owner_id or getattr(event, "sender_id", None)
        if not owner or getattr(event, "_cianet_owner_stamped", False):
            return event
        for name in ("edit", "respond"):
            orig = getattr(event, name, None)
            if not callable(orig):
                continue

            def _make(orig):
                async def _wrapped(*args, **kwargs):
                    if kwargs.get("buttons") is not None:
                        kwargs["buttons"] = HelperBot._own_buttons(
                            kwargs["buttons"], owner)
                    return await orig(*args, **kwargs)
                return _wrapped

            try:
                setattr(event, name, _make(orig))
            except Exception:
                pass
        try:
            event._cianet_owner_stamped = True
        except Exception:
            pass
        return event

    # ── تضمین دکمه‌دار بودن پنل (باگ زنده‌ی تکراری 2026-12-18) ────
    # پنل بدون دکمه هرگز نباید ساخته/فرستاده شود: هر مسیر (اینلاین
    # عکس، اینلاین متنی، ارسال مستقیم) قبل از ارسال دکمه‌ها را
    # می‌شمارد و اگر ساخت دکمه‌های اصلی شکست خورد، دکمه‌های اضطراری
    # (راهنما/ابزارها/بستن) جای آن‌ها می‌آیند.
    @staticmethod
    def _count_buttons(buttons) -> int:
        if buttons is None:
            return 0
        if isinstance(buttons, (list, tuple)):
            return sum(HelperBot._count_buttons(b) for b in buttons)
        return 1

    @staticmethod
    def _emergency_buttons(lang: str, owner_id=None) -> list:
        lang = "en" if lang == "en" else "fa"
        rows = [
            [UI.go("📖 راهنما" if lang == "fa" else "📖 Help",
                   f"hhelp:{lang}"),
             UI.go("🧰 ابزارها" if lang == "fa" else "🧰 Tools",
                   "hb:fa:tools" if lang == "fa" else "hb:en:tools")],
            HelperBot._panel_footer(lang),
        ]
        return HelperBot._own_buttons(rows, owner_id)

    @staticmethod
    def _panel_caption_buttons(lang: str, name, user_id):
        """(کپشن, دکمه‌ها) پنل با تضمین دکمه‌ی غیرخالی و مهر مالک.

        اگر home_buttons/locked_buttons به هر دلیلی خطا بدهند یا خالی
        برگردند، دکمه‌های اضطراری استفاده می‌شوند تا پنل هیچ‌وقت
        بدون دکمه نرود (قبلاً همین خطا کل جواب اینلاین را می‌کشت و
        سلف کارتِ بدون دکمه می‌فرستاد)."""
        lang = "en" if lang == "en" else "fa"
        try:
            if HelperBot._panel_unlocked(user_id):
                caption = HelperBot.home_text_html(lang, name, user_id)
                buttons = HelperBot.home_buttons(lang)
            else:
                caption = HelperBot.locked_text(lang, name, user_id)
                buttons = HelperBot.locked_buttons(lang)
        except Exception as e:
            print(f"⚠️ [helper] ساخت دکمه‌های پنل ناموفق "
                  f"({type(e).__name__}: {e}) — دکمه اضطراری")
            caption = HelperBot.home_text_html(lang, name, user_id)
            buttons = None
        buttons = HelperBot._own_buttons(buttons, user_id)
        if HelperBot._count_buttons(buttons) < 2:
            buttons = HelperBot._emergency_buttons(lang, user_id)
        return caption, buttons

    @staticmethod
    def _result_button_count(result) -> int:
        """تعداد دکمه‌های واقعی داخل نتیجه‌ی اینلاین ساخته‌شده."""
        try:
            markup = getattr(getattr(result, "send_message", None),
                             "reply_markup", None)
            rows = getattr(markup, "rows", None) or []
            return sum(len(getattr(r, "buttons", None) or [])
                       for r in rows)
        except Exception:
            return 0

    @staticmethod
    def _ensure_result_buttons(result, buttons) -> bool:
        """نتیجه‌ی اینلاین حتماً reply_markup دکمه‌دار داشته باشد.

        اگر builder (عکس کش‌شده/نوع نتیجه/نسخه‌ی telethon) دکمه‌ها را
        داخل نتیجه نگذاشته باشد، markup از همان دکمه‌ها ساخته و روی
        send_message نتیجه نصب می‌شود. False یعنی نتیجه قابل اعتماد
        نیست و نباید answer شود — فراخوان مسیر متنی/مستقیم می‌رود."""
        if HelperBot._result_button_count(result) >= 2:
            return True
        if HelperBot._count_buttons(buttons) < 2:
            return False
        send_message = getattr(result, "send_message", None)
        if send_message is None:
            return False
        try:
            from telethon.tl import types as _tg

            def _inline_btn(b):
                btype = getattr(b, "type", None)
                if btype is not None:
                    return copy.copy(b)  # KeyboardInlineButton آماده
                url = getattr(b, "url", None)
                data = UI.button_data(b) or b"hclose"
                if isinstance(data, str):
                    data = data.encode()
                if hasattr(_tg, "KeyboardInlineButton"):
                    # telethon جدید: نوع دکمه داخل KeyboardInlineButton
                    if url:
                        try:
                            _t = _tg.KeyboardButtonUrl(url=url)
                        except TypeError:
                            _t = _tg.KeyboardButtonUrl(
                                text=b.text, url=url)
                    else:
                        try:
                            _t = _tg.KeyboardButtonCallback(data=data)
                        except TypeError:
                            _t = _tg.KeyboardButtonCallback(
                                text=b.text, data=data)
                    return _tg.KeyboardInlineButton(
                        text=b.text, type=_t)
                # telethon قدیمی: خود دکمه‌ی callback/url داخل ردیف
                if url:
                    return _tg.KeyboardButtonUrl(text=b.text, url=url)
                return _tg.KeyboardButtonCallback(
                    text=b.text, data=data)

            _row_cls = getattr(_tg, "KeyboardInlineButtonRow", None) \
                or _tg.KeyboardButtonRow
            rows = []
            for row in buttons or []:
                cells = row if isinstance(row, (list, tuple)) else [row]
                cells = [_inline_btn(b) for b in cells if b is not None]
                if cells:
                    rows.append(_row_cls(cells))
            if not rows:
                return False
            send_message.reply_markup = _tg.ReplyInlineMarkup(rows)
        except Exception as e:
            print(f"⚠️ [helper] نصب markup روی نتیجه اینلاین ناموفق: "
                  f"{type(e).__name__}: {e}")
            return False
        return HelperBot._result_button_count(result) >= 2

    @staticmethod
    async def send_panel_direct(dest_id, owner_id, name=None,
                                help_only=False) -> bool:
        """پنل متنی دکمه‌دار مستقیم از همین ربات کمکی (بدون اینلاین).

        مسیر نجات سلف وقتی نتیجه‌ی اینلاین نیامد/بدون دکمه بود: به‌جای
        کارتِ بدون دکمه، خودِ ربات کمکی پنل را با دکمه‌های واقعی
        می‌فرستد. dest_id می‌تواند گروهِ دستور یا پیوی مالک باشد؛
        دکمه‌ها همیشه به مهر owner_id هستند."""
        client = HelperBot.live_client()
        if client is None or not dest_id or not owner_id:
            return False
        lang = HelperBot._ui_lang(owner_id)
        try:
            if help_only:
                text = HelperBot.help_index_text(lang)
                buttons = HelperBot._own_buttons(
                    HelperBot.help_index_buttons(lang), owner_id)
                if HelperBot._count_buttons(buttons) < 2:
                    buttons = HelperBot._emergency_buttons(
                        lang, owner_id)
                await asyncio.wait_for(
                    client.send_message(dest_id, text,
                                        buttons=buttons),
                    timeout=15)
            else:
                caption, buttons = HelperBot._panel_caption_buttons(
                    lang, name, owner_id)
                await asyncio.wait_for(
                    client.send_message(
                        dest_id, HelperBot._caption_html(caption),
                        parse_mode="html", buttons=buttons),
                    timeout=15)
            return True
        except Exception as e:
            print(f"⚠️ [helper] ارسال مستقیم پنل به {dest_id} ناموفق: "
                  f"{type(e).__name__}: {e}")
            return False

    @staticmethod
    def locked_text(lang: str, name=None, user_id=None) -> str:
        head = ""
        if name is not None or user_id is not None:
            head = f"{name or 'کاربر'} • {user_id}\n\n"
        if lang == "en":
            return (head + "🔐 **Self is not activated yet**\n\n"
                    "You are not logged in yet. Go to the main bot "
                    "@CiaNet_Self_bot and log in there first; then "
                    "come back here for the panel.")
        return (head + "🔐 **سلف هنوز فعال نشده است**\n\n"
                "هنوز لاگین نکرده‌ای. اول به ربات اصلی "
                "@CiaNet_Self_bot برو و آنجا لاگین کن؛ بعد برای "
                "پنل سلف به همین ربات کمکی برگرد.")

    @staticmethod
    def locked_buttons(lang: str) -> list:
        lang = "en" if lang == "en" else "fa"
        main_bot = (os.environ.get("MAIN_BOT_USERNAME", "")
                    .strip().lstrip("@") or "CiaNet_Self_bot")
        support = (CIANET_SUPPORT_CONTACT or "sadiq_AFG1").lstrip("@")
        if lang == "en":
            return [
                [UI.url("📱 Go to main bot & log in",
                        f"https://t.me/{main_bot}?start=activate")],
                [UI.go("📖 Help", "hhelp:en"),
                 UI.url("☎️ Support", f"https://t.me/{support}")],
                [UI.url("🛒 Subscription",
                        f"https://t.me/{main_bot}?start=subscribe")],
                HelperBot._panel_footer(lang),
            ]
        return [
            [UI.url("📱 رفتن به ربات اصلی و لاگین",
                    f"https://t.me/{main_bot}?start=activate")],
            [UI.go("📖 راهنما", "hhelp:fa"),
             UI.url("☎️ پشتیبانی", f"https://t.me/{support}")],
            [UI.url("🛒 اشتراک",
                    f"https://t.me/{main_bot}?start=subscribe")],
            HelperBot._panel_footer(lang),
        ]

    @staticmethod
    def _sender_identity(sender, fallback_id=None):
        """نام نمایشی و آیدی عددی فرستنده برای بالای کپشن پنل."""
        name = panel_display_name(
            getattr(sender, "first_name", None),
            getattr(sender, "last_name", None),
        )
        user_id = getattr(sender, "id", None) or fallback_id
        return name, user_id

    @staticmethod
    def home_text(lang: str, name=None, user_id=None) -> str:
        """کپشن پنل: فقط نام + آیدی عددی و دو خط ثابت زیر آن."""
        if lang == "fa":
            if name is not None or user_id is not None:
                return build_panel_caption(name, user_id)
            return HELPER_HOME_FA
        if name is not None or user_id is not None:
            return (f"{name or 'User'} • {user_id}\n\n"
                    f"{HELPER_HOME_EN}")
        return HELPER_HOME_EN

    @staticmethod
    async def _qedit(event, text, buttons=None):
        """پیام ربات فقط نقل‌قول برجسته (expandable) — خواسته کاربر:
        نه اسپویلر، نه کج، نه تکی؛ فقط نقل‌قول برجسته خفن."""
        from cianet.miniapp_api import markdown_to_blockquote_html as _bq
        body = str(text or "")
        if "<blockquote" not in body:
            body = _bq(body, expandable=True)
        return await event.edit(body, buttons=buttons, parse_mode="html")

    @staticmethod
    def _caption_html(caption: str) -> str:
        text = str(caption or "")
        if "<blockquote>" in text or "<i>" in text:
            return text
        import html as _html
        import re as _re
        body = _html.escape(text)
        return _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", body,
                       flags=_re.S)

    @staticmethod
    def home_text_html(lang: str, name=None, user_id=None) -> str:
        """کپشن HTML پنل: نام + آیدی عددی و نقل‌قول برجسته‌ی باز
        ایتالیک (نمونه‌ی کاربر)؛ برای edit/respond با parse_mode=html."""
        return build_panel_caption_html(name, user_id, lang)

    async def _build_panel_card(self, event, lang: str):
        """کارت، کپشن و دکمه‌های پنلِ یک پیام واحد را آماده می‌کند."""
        sender = None
        try:
            sender = await event.get_sender()
        except Exception:
            sender = getattr(event, "sender", None)
        name, user_id = self._sender_identity(
            sender, getattr(event, "sender_id", None))
        username = getattr(sender, "username", "") or ""
        # کپشن + دکمه‌های مهرخورده با تضمین غیرخالی بودن دکمه‌ها.
        caption, buttons = self._panel_caption_buttons(
            lang, name, user_id)

        photo = None
        if self.client is not None and user_id is not None:
            try:
                # سقف زمانی: دانلود عکس پروفایل روی سرور ضعیف نباید
                # کل جواب اینلاین را از مهلت تلگرام رد کند.
                photo = await asyncio.wait_for(
                    self.client.download_profile_photo(user_id),
                    timeout=4)
            except Exception:
                photo = None

        card_path = None
        try:
            with tempfile.NamedTemporaryFile(
                    prefix="cianet_panel_", suffix=".png",
                    delete=False) as _tmp:
                card_path = _tmp.name
            build_panel_card(
                None, photo, name, username, user_id, card_path)
        except Exception:
            # اگر ساخت کارت شخصی نشد، قاب اصلی هنوز عکسِ چسبیده‌ی پنل
            # است؛ پنل نباید به پیام متنیِ جدا برگردد.
            card_path = DEFAULT_WELCOME_FRAME

        return card_path, caption, buttons

    @staticmethod
    def _remove_panel_card(card_path) -> None:
        if card_path and card_path != DEFAULT_WELCOME_FRAME:
            try:
                os.remove(card_path)
            except Exception:
                pass

    async def _panel_photo_result(self, event, lang: str):
        """نتیجه‌ی اینلاینِ واحد پنل: کارت عکس + کپشن + دکمه‌ها.

        قبلاً کارت، پیام نام/یوزر/آیدی و پیام متنی پنل جدا جدا
        می‌آمدند. حالا ربات راهنما خودِ کارت پروفایل را به‌صورت
        نتیجه‌ی عکس برمی‌گرداند تا سلف با یک کلیک، همان یک پیامِ
        چسبیده (عکس + کپشن کوتاه + دکمه‌های زیر عکس) را بفرستد.
        """
        import time as _time
        sender_id = getattr(event, "sender_id", None)
        cached = self._panel_photo_cache.get(sender_id)
        if cached and _time.time() - cached[2] < 3600:
            # مسیر سریع: عکس آپلودشده‌ی قبلی، بدون دانلود/ساخت/آپلود.
            # کپشن و دکمه‌ها تازه ساخته می‌شوند تا قفل مالک و وضعیت
            # فعال‌سازی همیشه به‌روز باشند.
            sender = None
            try:
                sender = await event.get_sender()
            except Exception:
                sender = getattr(event, "sender", None)
            name, user_id = self._sender_identity(sender, sender_id)
            caption, buttons = self._panel_caption_buttons(
                lang, name, user_id)
            try:
                result = await event.builder.photo(
                    cached[1],
                    text=self._caption_html(caption),
                    parse_mode="html",
                    buttons=buttons,
                )
            except Exception:
                # عکس کش‌شده ممکن است منقضی شده باشد (file reference)؛
                # کش را دور بینداز تا .پنل بعدی کارت تازه بسازد و این
                # نوبت مسیر متنی دکمه‌دار برود — نه پنل بدون دکمه.
                self._panel_photo_cache.pop(sender_id, None)
                raise
            if not self._ensure_result_buttons(result, buttons):
                self._panel_photo_cache.pop(sender_id, None)
                raise RuntimeError(
                    "نتیجه اینلاین عکس کش‌شده بدون دکمه بود")
            return result
        card_path, caption, buttons = await self._build_panel_card(
            event, lang)
        try:
            result = await event.builder.photo(
                card_path,
                text=self._caption_html(caption),
                parse_mode="html",
                buttons=buttons,
            )
        finally:
            # builder.photo آپلود را همان‌جا تمام می‌کند؛ فایل کارت
            # روی دیسک نمی‌ماند (قبلاً هر cache miss یک PNG نشت می‌کرد).
            self._remove_panel_card(card_path)
        if not self._ensure_result_buttons(result, buttons):
            raise RuntimeError("نتیجه اینلاین عکس بدون دکمه بود")
        # عکس آپلودشده را برای .پنل بعدی نگه دار (InputPhoto قابل
        # استفاده‌ی دوباره است تا وقتی file reference منقضی نشده).
        try:
            _photo = getattr(result, "photo", None)
            if _photo is not None and sender_id:
                self._panel_photo_cache[sender_id] = (
                    None, _photo, _time.time())
        except Exception:
            pass
        return result

    async def _send_panel_message(self, event, lang: str):
        """پنل مستقیم ربات راهنما: دقیقاً یک پیام مرتب — عکس کارت +
        کپشن نام/آیدی + دکمه‌ها زیر همان عکس، نه دو تکه. دوتکه‌شدن
        قبلی از این بود که سلف هم «.پنل» داخل پیوی همین ربات را
        می‌دید و پنل اینلاین دوم می‌فرستاد؛ سلف حالا در پیوی ربات
        کمکی پنل نمی‌فرستد و فقط همین پیام می‌آید."""
        card_path, caption, buttons = await self._build_panel_card(
            event, lang)
        try:
            try:
                return await event.respond(
                    self._caption_html(caption),
                    file=card_path,
                    force_document=False,
                    parse_mode="html",
                    buttons=buttons,
                )
            except Exception as e:
                # عکس نیامد؟ پنل متنی با همان دکمه‌ها — هرگز کارت یا
                # متن بدون دکمه به اسم پنل فرستاده نمی‌شود.
                print(f"⚠️ [helper] پنل عکس‌دار ناموفق "
                      f"({type(e).__name__}: {e}) — پنل متنی دکمه‌دار")
                return await event.respond(
                    self._caption_html(caption),
                    parse_mode="html",
                    buttons=buttons,
                )
        finally:
            self._remove_panel_card(card_path)

    async def _send_help_message(self, event, lang: str):
        """«.راهنما» در پیوی ربات کمکی: فهرست بخش‌ها در یک پیام."""
        return await event.respond(
            self.help_index_text(lang),
            buttons=self._own_buttons(
                self.help_index_buttons(lang),
                getattr(event, "sender_id", None)))

    # ── صفحه‌بندی پنل: هر صفحه حداکثر ۱۰ دکمه‌ی قابلیت ──────────
    PAGE_SIZE = 10

    @staticmethod
    def _paginate(items, page, make_nav):
        """items را ۱۰تایی صفحه‌بندی می‌کند؛ خروجی (ردیف‌ها, صفحه, کل)."""
        # ترتیب/پنهان ویرایشگر دکمه‌های ادمین روی پنل کمکی هم اعمال شود
        items = UI.sort_buttons(
            [b for b in (items or [])
             if not getattr(b, "_cianet_hidden", False)])
        pages = max(1, (len(items) + HelperBot.PAGE_SIZE - 1)
                    // HelperBot.PAGE_SIZE)
        page = min(max(0, int(page or 0)), pages - 1)
        chunk = items[page * HelperBot.PAGE_SIZE:
                      (page + 1) * HelperBot.PAGE_SIZE]
        rows = [chunk[i:i + 2] for i in range(0, len(chunk), 2)]
        if pages > 1:
            rows.append(make_nav(page, pages))
        return rows, page, pages

    @staticmethod
    def _page_nav(lang, page, pages, prefix):
        nav = []
        if page > 0:
            nav.append(UI.go("⬅️ قبلی" if lang == "fa" else "⬅️ Previous",
                             f"{prefix}:{lang}:{page - 1}"))
        label = (f"صفحه {page + 1}/{pages}"
                 if lang == "fa" else f"Page {page + 1}/{pages}")
        nav.append(UI.noop(label))
        if page < pages - 1:
            nav.append(UI.go("بعدی ➡️" if lang == "fa" else "Next ➡️",
                             f"{prefix}:{lang}:{page + 1}"))
        return nav

    @staticmethod
    def _panel_footer(lang):
        """ردیف ثابت پایین پنل: تغییر زبان فارسی/English + بستن پنل."""
        other = "en" if lang == "fa" else "fa"
        lang_label = "🌐 English" if lang == "fa" else "🌐 فارسی"
        close_label = "بستن پنل" if lang == "fa" else "Close panel"
        return [UI.go(lang_label, f"hl:{other}"),
                UI.danger(close_label, "hclose")]

    @staticmethod
    def home_buttons(lang: str, page: int = 0) -> list:
        # پنل تمیز و صفحه‌بندی‌شده: هر صفحه حداکثر ۱۰ دکمه‌ی قابلیت،
        # با دکمه‌های قبلی/بعدی، تغییر زبان و بستن پنل. هیچ قابلیتی
        # دوبار نمی‌آید و دکمه‌ی مینی‌اپ در منوی ربات نیست (ورود فقط
        # از دکمه‌ی منوی BotFather است).
        lang = "en" if lang == "en" else "fa"
        topics = HELPER_TOPICS_EN if lang == "en" else HELPER_TOPICS_FA
        # چیدمان خواسته‌شده (2026-12-17):
        # صفحه ۱: راهنما|ابزارها، فال حافظ|تبچی، سکوت|تیک،
        #         پروفایل|بازی‌ها + کانفینگ رایگان تمام‌عرض.
        #         «تبچی» فقط همین‌جاست (داخل ابزارها نیست) و ضربه
        #         رویش راهنمایش را همان‌جا باز می‌کند (hb:*:tabchi).
        # صفحه ۲: چرخ شانس|قرعه‌کشی، کد تخفیف|نمایندگی،
        #         ارسال دسته‌جمعی|وضعیت، نکات|تیکت و پشتیبانی.
        # «کریپتو» از پنل اصلی حذف شد؛ فقط داخل ابزارهاست.
        topic_btns = {}
        for k in HELPER_ORDER:
            if k == "time":
                # تایم تکراری از پنل اصلی حذف شد (فقط داخل ابزارها با
                # نام «ساعت و زمان» است) و فال حافظ جایش آمد.
                topic_btns[k] = UI.go(
                    "🔮 فال حافظ" if lang == "fa" else "🔮 Hafez Fal",
                    f"hfal:{lang}")
            elif k == "crypto":
                continue  # کریپتو فقط داخل ابزارها
            else:
                topic_btns[k] = UI.go(topics[k][0], f"hb:{lang}:{k}")
        items = [
            UI.go("📖 راهنما" if lang == "fa" else "📖 Help",
                  f"hhelp:{lang}"),
            UI.go("🧰 ابزارها" if lang == "fa" else "🧰 Tools",
                  f"hb:{lang}:tools"),
            topic_btns["time"], topic_btns["tabchi"],
            topic_btns["mute"], topic_btns["read"],
            topic_btns["profile"], topic_btns["games"],
            # ── صفحه ۲ پنل اصلی ──
            UI.go("🎡 چرخ شانس و امتیاز" if lang == "fa"
                  else "🎡 Wheel & XP", "hp:wheel"),
            UI.go("🎁 قرعه‌کشی" if lang == "fa" else "🎁 Giveaway",
                  "hp:lottery"),
            UI.go("🏷️ کد تخفیف" if lang == "fa"
                  else "🏷️ Discount code", "hp:discount"),
            UI.go("🤝 نمایندگی" if lang == "fa" else "🤝 Reseller",
                  "hp:reseller"),
            topic_btns["broadcast"], topic_btns["status"],
            topic_btns["tips"],
            UI.go("🎟️ تیکت و پشتیبانی" if lang == "fa"
                  else "🎟️ Tickets & support", "hp:tickets"),
        ]
        # «کانفینگ رایگان» داخل ابزارها نیست: ردیف جدا و تمام‌عرض در
        # صفحه ۱ پنل اصلی، زیر ردیف بازی‌ها/پروفایل.
        free_sub_btn = UI.go(
            "🌐 کانفینگ رایگان" if lang == "fa" else "🌐 Free config",
            f"hfreesub:{lang}")
        if int(page or 0) <= 0:
            rows, _page, _pages = HelperBot._paginate(
                items[:8], 0,
                lambda pg, ps: HelperBot._page_nav(lang, pg, ps, "hpage"))
            if not getattr(free_sub_btn, "_cianet_hidden", False):
                rows.append([free_sub_btn])
            rows.append(HelperBot._page_nav(lang, 0, 2, "hpage"))
        else:
            rows, _page, _pages = HelperBot._paginate(
                items[8:], 0,
                lambda pg, ps: HelperBot._page_nav(lang, pg, ps, "hpage"))
            rows.append(HelperBot._page_nav(lang, 1, 2, "hpage"))
        rows.append(HelperBot._panel_footer(lang))
        return rows

    @staticmethod
    def back_buttons(lang: str) -> list:
        lang = "en" if lang == "en" else "fa"
        return [[UI.go("⬅️ بازگشت" if lang == "fa" else "⬅️ Back",
                       f"hh:{lang}")]]

    # ── هاب ابزارها — همه‌ی قابلیت‌ها داخل دکمه‌ی «ابزارها» ──────
    # منبع حقیقت همان cianet/help_text.py است (FEATURES) تا با اضافه
    # شدن قابلیت جدید، این هاب هم خودکار به‌روز شود.
    @staticmethod
    def _tool_categories():
        from cianet.help_text import build_help_sections
        return [sec["category"] for sec in build_help_sections()]

    @staticmethod
    def tools_hub_buttons(lang: str, page: int = 0) -> list:
        # ابزارها هم صفحه‌بندی‌شده است: هر صفحه حداکثر ۱۰ دکمه‌ی
        # قابلیت + قبلی/بعدی + بازگشت + بستن پنل.
        lang = "en" if lang == "en" else "fa"
        spec = [
            ("🕐 ساعت و زمان", "🕐 Clock & Time", "hf:ck"),
            ("🎨 قالب پیام", "🎨 Message format", "hfmt:fa"),
            ("📥 کپی محتوا", "📥 Copy content", "hcopy"),
            ("🕵️ ضد حذف و ادیت", "🕵️ Anti-delete & edit", "htracker"),
            ("👁 همیشه آنلاین/آفلاین", "👁 Always online/offline",
             "hpresence"),
            ("🔌 نوع اتصال رسمی/غیررسمی", "🔌 Official/unofficial API",
             "hconn"),
            ("📝 متن پاسخ دشمن/دوست", "📝 Enemy/friend replies",
             "hrt:enemy"),
            ("🗑 حذف پیام‌هام", "🗑 Delete my messages", "hdelmy"),
            ("🌐 ترجمه خودکار", "🌐 Auto-translate", "htranslate"),
            ("💬 پاسخ کلمه‌ای", "💬 Keyword reply", "hf:kw"),
            ("⏰ پیام زمان‌بندی", "⏰ Scheduled message", "hf:sc"),
            ("📸 کپی استوری/وضعیت", "📸 Copy story/status", "hf:st"),
            ("📊 آمار گروه", "📊 Group stats", "hf:gs"),
            ("👑 ادمین‌های گروه", "👑 Group admins", "hf:ga"),
            ("🪪 آیدی عددی گروه/کانال", "🪪 Group/channel numeric ID",
             "hf:ci"),
            ("💾 بکاپ تنظیمات", "💾 Settings backup", "hf:bk"),
            ("🌙 پاسخ آفلاین و AFK", "🌙 Offline reply & AFK", "hf:of"),
            ("📋 منشی خودکار", "📋 Auto secretary", "hf:sec"),
            ("🧹 پاکسازی حذف‌شده‌ها", "🧹 Deleted cleanup", "hcleanup"),
            ("📢 حذف کانال‌های بی‌فعالیت", "📢 Inactive channels",
             "hinact:channel"),
            ("👥 حذف گروه‌های بی‌فعالیت", "👥 Inactive groups",
             "hinact:group"),
            ("🎙️ ویس به متن / متن به ویس", "🎙️ Voice to text / TTS", "hp:voice"),
            ("📥 دانلودر", "📥 Downloader", "hp:downloader"),
            ("💬 پاسخ خودکار ساده", "💬 Auto-reply", "hp:autoReply"),
            ("🛡️ مدیریت گروه و ضداسپم", "🛡️ Group & anti-spam", "hp:groupManage"),
            ("↪️ فوروارد خودکار", "↪️ Auto-forward", "hp:autoForward"),
            ("⏰ یادآور", "⏰ Reminder", "hp:reminders"),
            # قرعه‌کشی/چرخ شانس/کد تخفیف/نمایندگی داخل ابزارها
            # نیستند؛ صفحه ۲ پنل اصلی‌اند (2026-12-17).
            ("📈 گزارش هفتگی", "📈 Weekly report", "hp:weekly"),
            ("🔐 ورود دومرحله‌ای", "🔐 Two-factor", "hp:twoFa"),
            ("📱 سشن‌های فعال", "📱 Sessions", "hp:sessions"),
            ("🔔 هشدار کلمه کلیدی", "🔔 Keyword alert", "hp:keywordAlert"),
            ("👥 لیست دوست و دشمن", "👥 Friends & enemies", "hp:friendEnemy"),
            ("📊 آمار و تگ", "📊 Stats & tags", "hp:statsTags"),
            ("🪪 کارت اطلاعات کاربر", "🪪 Profile card", "hp:profileCard"),
            ("🖼️ تبدیل عکس", "🖼️ Convert photo", "hp:convertPhoto"),
            ("🎵 آهنگ", "🎵 Music", "hp:music"),
            # تبچی داخل ابزارها نیست؛ فقط صفحه ۱ پنل اصلی است.
            # کریپتو برعکس فقط همین‌جا داخل ابزارهاست.
            ("💰 کریپتو", "💰 Crypto", f"hb:{lang}:crypto"),
            ("⚡ تیک، سکوت و محافظت ورود", "⚡ Auto-read, silence & login guard",
             "hf:sf"),
            ("🌦️ آب‌وهوا", "🌦️ Weather", "hp:weather"),
            ("🧮 ماشین‌حساب", "🧮 Calculator",
             "hp:calc"),
            ("👛 کیف پول، خرید و کد هدیه", "👛 Wallet, buy & redeem",
             "hp:wallet"),
            ("👤 پروفایل سلف", "👤 Self profile", "hp:selfProfile"),
        ]
        items = [UI.go(fa if lang == "fa" else en, cb)
                 for fa, en, cb in spec]
        rows, _page, _pages = HelperBot._paginate(
            items, page,
            lambda pg, ps: HelperBot._page_nav(
                lang, pg, ps, "htoolspage"))
        rows.append([
            UI.go("⬅️ بازگشت" if lang == "fa" else "⬅️ Back",
                  f"hh:{lang}"),
            UI.danger("بستن پنل" if lang == "fa" else "Close panel",
                      "hclose"),
        ])
        return rows


    # ── صفحات پنل قابلیت‌های فاز۲: همان state مشترک مینی‌اپ/دستور ──
    _FEATURE_PAGES = {
        "voice": ("🎙️ **ویس به متن و متن به ویس**",
                  "روی ویس ریپلای بزن و بنویس `.ویس به متن`.\n"
                  "برای ساخت ویس، دکمه زیر را بزن و متن را بفرست.",
                  ".متن به ویس سلام", "متن ویس را بفرست:"),
        "downloader": ("📥 **دانلودر**",
                       "لینک اینستاگرام/یوتیوب/تیک‌تاک در صف دانلود می‌رود.",
                       ".دانلود https://youtu.be/…", "لینک را بفرست:"),
        "autoReply": ("💬 **پاسخ خودکار ساده**", None,
                      ".پاسخ خودکار سلام = سلام عزیز",
                      "قانون را بفرست: «کلمه = پاسخ»"),
        "groupManage": ("🛡️ **مدیریت گروه و ضداسپم**",
                        "آیدی عددی گروه + روشن/خاموش را بفرست.",
                        ".ضداسپم -1001234567890 روشن",
                        "مثل: `-1001234567890 روشن`"),
        "autoForward": ("↪️ **فوروارد خودکار**", None,
                        ".فوروارد خودکار -100111 -100222",
                        "مبدا و مقصد را بفرست: `-100111 -100222`"),
        "reminders": ("⏰ **یادآور**", None, ".یادآور 10 تماس بگیر",
                      "دقیقه و متن را بفرست: `10 تماس بگیر`"),
        "lottery": ("🎁 **قرعه‌کشی**", None,
                    ".قرعه کشی ساخت جشن = یک ماه اشتراک",
                    "عنوان = جایزه را بفرست:"),
        "discount": ("🏷️ **کد تخفیف**", "اعتبار کد را همین‌جا بررسی کن.",
                     ".کد تخفیف CIA20", "کد تخفیف را بفرست:"),
        "keywordAlert": ("🔔 **هشدار کلمه کلیدی**", None,
                         ".هشدار کلمه محمدصادق", "کلمه هشدار را بفرست:"),
        "friendEnemy": ("👥 **لیست دوست و دشمن**", None,
                        ".دوست 123456 نام · .دشمن 123456",
                        "آیدی دوست را بفرست (دشمن با دستور `.دشمن`):"),
        "statsTags": ("📊 **آمار و تگ**", None, ".آمار · .تگ 123456 مشتری",
                      "تگ را بفرست: `123456 مشتری`"),
        "profileCard": ("🪪 **کارت اطلاعات کاربر**",
                        "شماره فقط وقتی نشان داده می‌شود که خود تلگرام بدهد؛ شماره مخفی قابل دریافت نیست.",
                        ".اطلاعات", "آیدی عددی کاربر را بفرست:"),
        "convertPhoto": ("🖼️ **تبدیل عکس**",
                         "روی عکس ریپلای بزن:\n`.تبدیل به دایره` — ویدیوی دایره‌ای\n"
                         "`.تبدیل به استیکر` — استیکر WEBP\n`.تبدیل به گیف` — گیف متحرک",
                         ".تبدیل به دایره", None),
        "music": ("🎵 **آهنگ**",
                  "`.جستجو آهنگ اسم آهنگ` از یوتیوب صوتی می‌فرستد.\n"
                  "`.پیشنهاد آهنگ` آهنگ رندوم بالای 3 دقیقه از کانال‌های عمومی می‌فرستد. هر دو در همان چت و با نوار پیشرفت.",
                  ".پیشنهاد آهنگ", None),
        "tabchi": ("🔁 **تبچی**",
                   "۱) `.تبچی روشن`\n۲) روی پیام ریپلای بزن\n۳) `.انتخاب تبچی 10`\n"
                   "`.تبچی وضعیت` · `.تبچی خاموش` — فاصله ۵ تا ۱۴۴۰ دقیقه.",
                   ".تبچی وضعیت", None),
        "market": ("💰 **بازار و قیمت ارز**",
                   "قیمت لحظه‌ای با کارت عکس و لوگوی سکه: `.بیت کوین` · `.تتر` · `.طلا` · `.دلار` · `.ارز`\n"
                   "بازار کامل، هشدار قیمت، علاقه‌مندی‌ها و مبدل در مینی‌اپ ← بازار است. تتر پایین لیست کوین‌هاست.",
                   ".بیت کوین", None),
        "weather": ("🌦️ **آب‌وهوا**",
                    "آب‌وهوای شهر با آیکون وضعیت (ابری، باران، برف، باد و…) و پیش‌بینی در مینی‌اپ ← ابزارها ← آب‌وهوا؛ جستجوی شهر و لوکیشن هم دارد.",
                    ".آب و هوا کابل", None),
        "calc": ("🧮 **ماشین‌حساب**",
                 "با دکمه‌های زیر حساب کن.",
                 ".ماشین حساب", None),
        "wallet": ("👛 **کیف پول، خرید و کد هدیه**",
                   "خرید اشتراک و نمایندگی با تتر (USDT) یا با موجودی کیف پول است؛ کارت‌به‌کارت و درگاه ریالی وجود ندارد. "
                   "خرید از مینی‌اپ ← کیف پول یا ربات اصلی؛ کد هدیه با `.ردیم کد` فعال می‌شود و کدهای تازه در زنگوله‌ی مینی‌اپ می‌آیند.",
                   ".ردیم GIFT-XXXX-XXXX", None),
        "selfProfile": ("👤 **پروفایل سلف**",
                        "عکس پروفایل، ویرایش اطلاعات و تنظیمات در مینی‌اپ ← پروفایل است؛ کارت اطلاعات هر کاربر با ریپلای و `.اطلاعات` می‌آید. "
                        "شماره فقط وقتی نشان داده می‌شود که خود تلگرام بدهد.",
                        ".اطلاعات", None),
        "tickets": ("🎟️ **تیکت و پشتیبانی**",
                    "تیکت را در مینی‌اپ (ابزارها ← ارتباط با پشتیبانی) یا با دستور `.تیکت متن` بفرست؛ عکس هم می‌شود. پاسخ ادمین همین‌جا و در مینی‌اپ می‌آید.",
                    ".تیکت سلام، مشکلم این است", None),
    }
    _FEATURE_LIST_CMD = {
        "autoReply": ".پاسخ خودکار لیست", "autoForward": ".فوروارد خودکار لیست",
        "reminders": ".یادآور لیست", "lottery": ".قرعه کشی لیست",
        "keywordAlert": ".هشدار کلمه لیست", "friendEnemy": ".دوست لیست",
        "statsTags": ".آمار", "reseller": ".نمایندگی",
        "weekly": ".گزارش هفتگی", "twoFa": ".2fa", "sessions": ".سشن ها",
        "wheel": ".امتیاز",
    }

    # صفحه‌هایی که روی پنل اصلی‌اند (نه داخل ابزارها): بازگشتشان
    # به پنل اصلی است، نه ابزارها — تبچی صفحه ۱ و چرخ/قرعه/تخفیف/
    # نمایندگی/تیکت صفحه ۲ (2026-12-17).
    _MAIN_PANEL_FEATURES = {"tabchi", "wheel", "lottery", "discount",
                            "reseller", "tickets"}

    @staticmethod
    def _feature_back_row(key):
        if key in HelperBot._MAIN_PANEL_FEATURES:
            return [UI.go("⬅️ پنل اصلی", "hh:fa"),
                    UI.danger("بستن پنل", "hclose")]
        return [UI.go("⬅️ ابزارها", "hb:fa:tools"),
                UI.danger("بستن پنل", "hclose")]

    @staticmethod
    def feature_page(user_id, key):
        from cianet import phase2 as _p2
        _p2.ensure_phase2_tables(DB_PATH)
        if key in ("reseller", "weekly", "twoFa", "sessions", "wheel"):
            titles = {"reseller": "🤝 **نمایندگی**", "weekly": "📈 **گزارش هفتگی**",
                      "twoFa": "🔐 **ورود دومرحله‌ای**",
                      "sessions": "📱 **سشن‌های فعال**",
                      "wheel": "🎡 **چرخ شانس**"}
            body = _p2.dispatch_phase2_command(
                DB_PATH, user_id, HelperBot._FEATURE_LIST_CMD[key]) or ""
            text = titles[key] + "\n\n" + body
            rows = []
            if key == "wheel":
                # ᵛ¹ˑ⁴: جایزه چرخ ۱ تا ۳۰ روز اشتراک است (۳۰ روز خیلی نادر).
                text = (titles[key] + "\n\n"
                        "روزی یک بار بچرخان و ۱ تا ۳۰ روز اشتراک ببر؛ "
                        "اشتراکت همان لحظه تمدید می‌شود.\n\n" + body)
                rows.append([UI.go("🎡 چرخاندن چرخ شانس", "hpact:wheel")])
            rows.append(HelperBot._feature_back_row(key))
            return text, rows
        title, desc, cmd, prompt = HelperBot._FEATURE_PAGES.get(
            key, ("🧰 **ابزارها**", None, ".راهنما", None))
        lines = [title, ""]
        list_cmd = HelperBot._FEATURE_LIST_CMD.get(key)
        if list_cmd:
            body = _p2.dispatch_phase2_command(DB_PATH, user_id, list_cmd)
            if body:
                lines += [body, ""]
            if key == "friendEnemy":
                body = _p2.dispatch_phase2_command(
                    DB_PATH, user_id, ".دشمن لیست")
                if body:
                    lines += [body, ""]
        if desc:
            lines += [desc, ""]
        if key in HelperBot._MAIN_PANEL_FEATURES:
            lines.append(f"دستور: `{cmd}` — در مینی‌اپ هم همین صفحه هست.")
        else:
            lines.append(
                f"دستور: `{cmd}` — در مینی‌اپ ← ابزارها هم همین صفحه هست.")
        rows = []
        if prompt:
            rows.append([UI.go("➕ افزودن / اجرا", f"hpadd:{key}")])
        rows.append(HelperBot._feature_back_row(key))
        return "\n".join(lines), rows

    @staticmethod
    async def send_hafez_fal(event, lang: str = "fa"):
        """فال حافظ در پنل ربات فقط متنی است، بدون عکس
        (خواسته‌ی کاربر 2026-12-14): عنوان + شعر + خلاصه/تعبیر در
        نقل‌قول برجسته‌ی کامل؛ دکمه‌ی فال دیگر + پنل اصلی + بستن.
        عکس فقط در مینی‌اپ می‌ماند."""
        from cianet.hafez import fal_text_html, fetch_fal
        fal = await asyncio.to_thread(fetch_fal)
        buttons = [
            [UI.go("🔮 فال دیگر" if lang == "fa" else "🔮 Another fal",
                   f"hfal:{lang}")],
            [UI.go("⬅️ پنل اصلی" if lang == "fa" else "⬅️ Main panel",
                   f"hh:{lang}"),
             UI.danger("بستن پنل" if lang == "fa" else "Close panel",
                       "hclose")],
        ]
        own = HelperBot._own_buttons(
            buttons, getattr(event, "sender_id", None))
        text = fal_text_html(fal)
        # پیام پنل عکس دارد و edit روی آن فقط کپشن را عوض می‌کند و
        # عکس می‌ماند؛ پس اول پیام پنل پاک و فال متنی جدا فرستاده
        # می‌شود. اگر پاک/ارسال نشد (پنل اینلاین در گروه)، همان
        # پیام ویرایش می‌شود تا دکمه‌ها از کار نیفتند.
        try:
            await event.delete()
        except Exception:
            pass
        try:
            return await event.respond(text, buttons=own,
                                       parse_mode="html")
        except Exception:
            return await event.edit(text, buttons=own,
                                    parse_mode="html")

    @staticmethod
    async def send_free_sub(event, lang: str = "fa"):
        """کانفینگ رایگان در پنل اصلی ربات: هر دو لینک در نقل‌قول
        برجسته با <code> (ضربه = کپی) و دانلود برنامه‌ها فقط متنِ
        لینک‌دار داخل همان متن — بدون هیچ دکمه دانلود شیشه‌ای؛
        فقط بازگشت به پنل اصلی + بستن پنل."""
        from cianet.free_sub import free_sub_html
        buttons = [[
            UI.go("⬅️ پنل اصلی" if lang == "fa" else "⬅️ Main panel",
                  f"hh:{lang}"),
            UI.danger("بستن پنل" if lang == "fa" else "Close panel",
                      "hclose"),
        ]]
        own = HelperBot._own_buttons(
            buttons, getattr(event, "sender_id", None))
        text = free_sub_html(DB_PATH)
        # پیام/عکس پنل هرگز پاک نمی‌شود (2026-12-17): صفحه کانفینگ
        # درجا روی همان پیام پنل ویرایش می‌شود و عکس کارت می‌ماند؛
        # بازگشت (hh) هم کپشن پنل را روی همان عکس برمی‌گرداند.
        # فقط اگر ویرایش نشد (مثلاً لینک ادمین آن‌قدر بلند است که از
        # سقف کپشن عکس رد می‌شود) پیام تازه فرستاده می‌شود — باز هم
        # بدون پاک‌کردن پنل.
        try:
            return await event.edit(text, buttons=own,
                                    parse_mode="html")
        except Exception:
            return await event.respond(text, buttons=own,
                                       parse_mode="html")

    @staticmethod
    async def send_speed_test(event, lang: str = "fa"):
        """تست سرعت فقط در مینی‌اپ است (سرعت گوشی/اتصال خود کاربر)؛
        دکمه‌ی پنل حذف شده و این فقط برای پنل‌های قدیمی راهنمایی می‌کند
        — سرعت سرور هرگز سنجیده نمی‌شود."""
        if lang == "en":
            text = ("🚀 **Internet speed test**\n\n"
                    "Speed test is only in the Mini App: "
                    "Tools → Internet speed test.\n"
                    "It measures your own phone/connection, "
                    "not the server.")
        else:
            text = ("🚀 **تست سرعت اینترنت**\n\n"
                    "تست سرعت فقط در مینی‌اپ است: "
                    "ابزارها ← تست سرعت اینترنت.\n"
                    "سرعت گوشی/اتصال خودت سنجیده می‌شود، نه سرور.")
        buttons = [[
            UI.go("⬅️ بازگشت" if lang == "fa" else "⬅️ Back",
                  f"hh:{lang}"),
            UI.danger("بستن پنل" if lang == "fa" else "Close panel",
                      "hclose"),
        ]]
        await event.edit(
            text,
            buttons=HelperBot._own_buttons(
                buttons, getattr(event, "sender_id", None)))

    @staticmethod
    def tools_hub_text(lang: str) -> str:
        from cianet.help_text import FEATURES
        n = len(FEATURES)
        fa_n = str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        return (f"🧰 **ابزارها — همه‌ی قابلیت‌ها ({fa_n} مورد)**\n\n"
                "روی هر قابلیت بزن تا صفحه‌اش باز شود. دستورها فقط "
                "با نقطه کار می‌کنند، مثل `.پنل` و `.راهنما`؛ بدون "
                "نقطه هیچ دستوری اجرا نمی‌شود.")

    @staticmethod
    def help_index_text(lang: str) -> str:
        from cianet.help_text import build_help_index_text
        return build_help_index_text(lang)

    @staticmethod
    def help_index_buttons(lang: str, page: int = 0) -> list:
        cats = HelperBot._tool_categories()
        items = [UI.go(c, f"hcat:{lang}:{i}") for i, c in enumerate(cats)]
        rows, _page, _pages = HelperBot._paginate(
            items, page,
            lambda pg, ps: HelperBot._page_nav(lang, pg, ps, "hhelp"))
        rows.extend(HelperBot.back_buttons(lang))
        return rows

    @staticmethod
    def category_page(lang: str, idx: int, page: int = 0):
        """یک صفحه‌ی کوتاه از بخش راهنما، زیر سقف کپشن عکس پنل."""
        from cianet.help_text import build_help_category_page
        return build_help_category_page(idx, lang, page)

    @staticmethod
    def category_text(lang: str, idx: int, page: int = 0) -> str:
        """متن کوتاه یک بخش راهنما — فقط همان بخش، دستورها مونواسپیس."""
        return HelperBot.category_page(lang, idx, page)[0]

    @staticmethod
    def category_buttons(lang: str, idx: int = None, page: int = 0,
                         pages: int = 1) -> list:
        rows = []
        if idx is not None and pages > 1:
            nav = []
            if page > 0:
                nav.append(UI.go(
                    "⬅️ قبلی" if lang == "fa" else "⬅️ Previous",
                    f"hcat:{lang}:{idx}:{page - 1}"))
            if page < pages - 1:
                nav.append(UI.go(
                    "بعدی ➡️" if lang == "fa" else "Next ➡️",
                    f"hcat:{lang}:{idx}:{page + 1}"))
            if nav:
                rows.append(nav)
        # دکمه‌ی بازگشت روی هر صفحه‌ی راهنما: برگشت به فهرست بخش‌ها
        # + برگشت به پنل اصلی.
        rows.append([UI.go("⬅️ بازگشت" if lang == "fa" else "⬅️ Back",
                           f"hhelp:{lang}"),
                     UI.go("🏠 پنل" if lang == "fa" else "🏠 Panel",
                           f"hh:{lang}")])
        return rows

    # ── قالب پیام سراسری (§32) — دکمه‌ی پنل ─────────────────────
    @staticmethod
    def format_page(user_id, lang: str):
        from cianet import miniapp_api as _api
        modes = _api.get_format_modes(DB_PATH, user_id)
        cur = ("، ".join(_api.FORMAT_MODE_FA[m] for m in modes)
               if modes else "خاموش (عادی)")
        text = ("🎨 **قالب پیام — سراسری**\n\n"
                f"حالت فعلی: **{cur}**\n\n"
                "هر قالب کلید روشن/خاموش خودش را دارد. هرکدام را روشن "
                "کنی روی همه‌ی پیام‌های ارسالی‌ات در "
                "گروه، کانال و پیوی اعمال می‌شود تا وقتی خاموشش کنی.\n"
                "با دستور هم می‌شود: `.قالب بولد` / `.قالب خاموش`")
        labels = [("quote", "نقل‌قول", "Quote"),
                  ("spoiler", "اسپویلر", "Spoiler"),
                  ("mono", "مونواسپیس", "Monospace"),
                  ("italic", "ایتالیک", "Italic"),
                  ("bold", "بولد", "Bold"),
                  ("underline", "زیرخط", "Underline"),
                  ("strike", "خط‌خورده", "Strikethrough")]
        # هر قالب دکمه‌ی روشن/خاموش خودش را دارد و وضعیتش روی خود
        # دکمه نوشته می‌شود؛ زدن قالب روشن آن را خاموش می‌کند.
        items = []
        for m, fa, en in labels:
            on = m in modes
            if lang == "fa":
                label = ("🟢 " + fa + " — روشن") if on else ("⚪ " + fa + " — خاموش")
            else:
                label = ("🟢 " + en + " — ON") if on else ("⚪ " + en + " — OFF")
            items.append(UI.toggle(label, on, "hfmtset:" + lang + ":" + m))
        rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        off_label = ("⏻ همه قالب‌ها خاموش" if lang == "fa"
                     else "⏻ Turn all formats off")
        rows.append([UI.danger(off_label, "hfmtset:" + lang + ":off")])
        rows.extend(HelperBot.back_buttons(lang))
        return text, rows

    # ── کپی محتوا / ضد حذف / حضور / متن پاسخ — دکمه‌های پنل ──────
    @staticmethod
    def copy_page(user_id):
        from cianet import miniapp_api as _api
        items = _api.list_copy_requests(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال کپی",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["📥 **کپی محتوا از لینک**\n",
                 "لینک پست کانال خصوصی یا عکس/ویدیو/ویس تایم‌دار را "
                 "همین‌جا بفرست و تایید کن؛ کپی به پیوی رباتت می‌آید. "
                 "فقط محتوایی که اکانت سلف خودت از قبل به آن دسترسی "
                 "دارد (عضو کانال باشی).",
                 "\nمثال: `https://t.me/c/123456/78`",
                 "دستور: `.کپی لینک`"]
        if items:
            lines.append("\n**درخواست‌های اخیر:**")
            for it in items:
                lines.append(f"• {st.get(it['status'], it['status'])} — {it['link']}")
        return "\n".join(lines), HelperBot.back_buttons("fa")

    @staticmethod
    def delete_my_page(user_id):
        from cianet import miniapp_api as _api
        items = _api.list_delete_requests(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال حذف",
              "done": "✅ انجام شد", "failed": "❌ ناتمام/ناموفق"}
        lines = ["🗑 **حذف پیام‌هام**\n",
                 "آیدی عددی یا یوزرنیم **گروه یا چت خصوصی** را بفرست "
                 "و اگر خواستی تعداد را هم کنارش بنویس؛ بدون عدد، "
                 "**همه‌ی پیام‌هات** در آن چت حذف می‌شود. فقط "
                 "پیام‌های خودت حذف می‌شود و حذف برگشت ندارد.\n",
                 "مثال‌ها:\n`@group` ← همه‌ی پیام‌هام\n"
                 "`@group 100` ← آخرین ۱۰۰ پیامم\n"
                 "`-1001234567890 10` ← آخرین ۱۰ پیامم",
                 "دستور در همان گروه: `.حذف پیام هام` یا "
                 "`.حذف پیام هام 10` — در مینی‌اپ هم بخش جدا دارد."]
        if items:
            lines.append("\n**درخواست‌های اخیر:**")
            for it in items:
                what = (f"آخرین {it['limit_count']} پیام"
                        if it["limit_count"] else "همه‌ی پیام‌ها")
                lines.append(
                    f"• {st.get(it['status'], it['status'])} — "
                    f"{it['chat_ref']} · {what} · حذف‌شده: "
                    f"{it['deleted_count']}")
        return "\n".join(lines), HelperBot.back_buttons("fa")


    @staticmethod
    def deleted_cleanup_page(user_id):
        from cianet import miniapp_api as _api
        items = _api.list_cleanup_requests(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال انجام",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        kind_fa = {"dialog": "گفتگو", "contact": "مخاطب",
                   "both": "گفتگو و مخاطب"}
        lines = ["🧹 **پاکسازی حساب‌های حذف‌شده**\n",
                 "چت‌ها و مخاطب‌هایی که حسابشان حذف شده "
                 "(Deleted Account) پیدا می‌شوند؛ اول اسکن و "
                 "فهرست را می‌بینی و فقط بعد از تایید تو پاک "
                 "می‌شوند. ⚠️ حذف برگشت ندارد.",
                 "دستور: `.حذف حذف‌شده‌ها`"]
        scan = next((it for it in items if it["action"] == "scan"
                     and it["status"] == "done"), None)
        if scan:
            lines.append(
                f"\n**{scan['found_count']} حساب حذف‌شده پیدا شد:**")
            for it in (scan.get("preview") or [])[:20]:
                lines.append(
                    f"• {it.get('name') or 'حساب حذف‌شده'} "
                    f"({kind_fa.get(it.get('kind'), it.get('kind'))})"
                    f" — `{it.get('id')}`")
            if len(scan.get("preview") or []) > 20:
                lines.append(
                    f"… و {len(scan['preview']) - 20} مورد دیگر")
        if items:
            lines.append("\n**درخواست‌های اخیر:**")
            for it in items:
                what = ("اسکن" if it["action"] == "scan" else "حذف")
                n = (it["found_count"] if it["action"] == "scan"
                     else it["deleted_count"])
                lines.append(
                    f"• {st.get(it['status'], it['status'])} — "
                    f"{what} · {n}")
                if it['status'] in ('pending', 'running'):
                    from cianet.progress_bar import progress_text as _pt
                    lines.append(_pt(
                        f"⏳ در حال {what} {noun}‌های بی‌فعالیت…",
                        it.get('progress_pct') or 0,
                        done=it.get('progress_done') or None,
                        total=it.get('progress_total') or None))
                if it.get("result"):
                    lines.append(f"  {it['result']}")
        rows = [[UI.go("🔍 اسکن کن", "hcleanupscan"),
                 UI.neutral("🔄 بروزرسانی", "hcleanup")]]
        if scan and scan["found_count"] > 0:
            rows.append([UI.danger(
                "🗑 تایید و حذف همه", f"hcleanupok:{scan['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def inactive_cleanup_page(user_id, kind):
        from cianet import miniapp_api as _api
        noun = "کانال" if kind == "channel" else "گروه"
        cmd = (".حذف کانال‌های بی‌فعالیت" if kind == "channel"
               else ".حذف گروه‌های بی‌فعالیت")
        items = _api.list_inactive_requests(
            DB_PATH, user_id, kind=kind, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال انجام",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = [f"🧹 **حذف {noun}‌های بی‌فعالیت**\n",
                 f"بازه بی‌فعالیتی را انتخاب کن (1 ماه تا 2 سال)؛ "
                 f"{noun}‌هایی که در آن بازه هیچ فعالیتی نداشتند "
                 "پیدا می‌شوند، اول فهرست با آخرین فعالیت و تعداد "
                 "اعضا را می‌بینی و فقط بعد از تایید تو از آن‌ها "
                 "خارج می‌شوی. ⚠️ خروج برگشت ندارد. در مینی‌اپ "
                 "می‌توانی موردها را تک‌تک انتخاب کنی.",
                 f"دستور: `{cmd} 6 ماه` (1 تا 24 ماه)"]
        scan = next((it for it in items if it["action"] == "scan"
                     and it["status"] == "done"), None)
        if scan:
            lines.append(
                f"\n**{scan['found_count']} {noun} بی‌فعالیت "
                "پیدا شد:**")
            for it in (scan.get("preview") or [])[:20]:
                last = str(it.get("last_activity") or "")[:10]
                type_fa = ("کانال" if it.get("kind") == "channel"
                           else "گروه")
                lines.append(
                    f"• {it.get('name') or noun} ({type_fa})"
                    + (f" (@{it['username']})"
                       if it.get("username") else "")
                    + f" — آخرین فعالیت: {last}"
                    + f" ({it.get('days_inactive')} روز)"
                    + (f" · {it['members_count']} عضو"
                       if it.get("members_count") is not None else ""))
            if len(scan.get("preview") or []) > 20:
                lines.append(
                    f"… و {len(scan['preview']) - 20} مورد دیگر")
        if items:
            lines.append("\n**درخواست‌های اخیر:**")
            for it in items:
                what = ("اسکن" if it["action"] == "scan" else "خروج")
                n = (it["found_count"] if it["action"] == "scan"
                     else it["deleted_count"])
                lines.append(
                    f"• {st.get(it['status'], it['status'])} — "
                    f"{what} · {n}")
                if it.get("result"):
                    lines.append(f"  {it['result']}")
        # انتخاب بازه ۱ تا ۲۴ ماه (دکمه‌های کوچک، ردیف‌های ۶تایی)
        rows = [[UI.go(f"🔍 {m} ماه", f"hinactscan:{kind}:{m}")
                 for m in range(start, min(start + 6, 25))]
                for start in (1, 7, 13, 19)]
        rows.append([UI.neutral("🔄 بروزرسانی", f"hinact:{kind}")])
        if scan and scan["found_count"] > 0:
            rows.append([UI.danger(
                "🗑 تایید و خروج از همه",
                f"hinactok:{kind}:{scan['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    # تاگل‌های ساده‌ی سلف — همان bot_states دستور نقطه‌دار/مینی‌اپ
    _SELF_FEATURES = [
        ("auto_read_pv", "تیک خودکار پیوی", ".تیک پیوی روشن"),
        ("auto_read_group", "تیک خودکار گروه", ".تیک گروه روشن"),
        ("auto_read_channel", "تیک خودکار کانال", ".تیک کانال روشن"),
        ("silence_all", "سکوت همه پیوی‌ها", ".سکوت روشن"),
        ("login_code_guard", "محافظت ورود", ""),
    ]

    @staticmethod
    def _self_feature_tag(user_id):
        from cianet import core as _core
        cfg = _core.load_config()
        for tag, acc in _core.accounts_of_user(cfg, user_id).items():
            if isinstance(acc, dict) and _core.account_belongs_to(
                    acc, tag, user_id):
                return tag
        return None

    @staticmethod
    def self_features_page(user_id):
        from cianet import core as _core
        tag = HelperBot._self_feature_tag(user_id)
        st = {}
        if tag:
            try:
                st = _core.get_all_state(tag) or {}
            except Exception:
                st = {}
        lines = ["⚡ **قابلیت‌های سلف**\n",
                 "همین وضعیت از مینی‌اپ و دستور نقطه‌دار هم عوض می‌شود."]
        if not tag:
            lines.append("\n⚠️ سلفی برای شما فعال نشده است.")
        rows = []
        _en = bool(st.get("enabled", False))
        if tag and not _en:
            lines.append("⚪ **سلف خاموش است** — هیچ قابلیتی کار "
                         "نمی‌کند؛ از همین‌جا روشنش کن.")
        lines.append(f"{'🟢' if _en else '⚪'} خود سلف — `.سلف روشن` / `.سلف خاموش`")
        rows.append([UI.toggle(f"سلف: {'روشن' if _en else 'خاموش'}",
                               _en, "hf:sf:tgl:enabled")])
        for key, label, cmd in HelperBot._SELF_FEATURES:
            on = bool(st.get(key, False))
            lines.append(f"{'🟢' if on else '⚪'} {label}"
                         + (f" — `{cmd}`" if cmd else ""))
            rows.append([UI.toggle(f"{label}: {'روشن' if on else 'خاموش'}",
                                   on, f"hf:sf:tgl:{key}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def tracker_page(user_id):
        from cianet import miniapp_api as _api
        _te = _api.get_tracker_enabled(DB_PATH, user_id)
        enabled = True if _te is None else bool(_te)
        log = _api.list_tracker_log(DB_PATH, user_id, limit=5)
        lines = ["🕵️ **ضد حذف و ادیت پیوی**\n",
                 f"وضعیت: **{'🟢 روشن' if enabled else '⚪ خاموش'}**",
                 "وقتی طرف مقابل در پیوی پیامش را حذف یا ادیت کند، "
                 "نسخه قبلی در لاگ مینی‌اپ و پیوی همین ربات می‌آید.",
                 "دستور: `.ردیاب روشن` / `.ردیاب خاموش`"]
        if log:
            lines.append("\n**آخرین لاگ‌ها:**")
            for it in log:
                head = "🗑 حذف" if it["kind"] == "deleted" else "✏️ ادیت"
                lines.append(f"• {head} — {it.get('sender_name') or ''}: "
                             f"{(it.get('old_text') or '')[:120]}")
        label = "⚪ خاموش کن" if enabled else "🟢 روشن کن"
        rows = [[UI.toggle(label, enabled, "htrackerset")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def presence_page(user_id):
        from cianet import miniapp_api as _api
        mode = _api.get_presence_mode(DB_PATH, user_id) or "offline"
        text = ("👁 **حالت حضور**\n\n"
                f"🟢 همیشه آنلاین: **{'روشن' if mode == 'online' else 'خاموش'}**\n"
                f"⚪ همیشه آفلاین: **{'روشن' if mode == 'offline' else 'خاموش'}**\n\n"
                "همیشه آنلاین یعنی حتی وقتی آفلاینی آنلاین دیده می‌شوی؛ "
                "همیشه آفلاین یعنی حتی وقتی آنلاینی آفلاین دیده می‌شوی. "
                "دو حالت هم‌زمان روشن نمی‌شوند.\n"
                "دستور: `.آنلاین همیشه روشن` / `.آفلاین همیشه روشن` / `.حضور عادی`")
        rows = [
            [UI.toggle("🟢 همیشه آنلاین" + (" — روشن" if mode == "online" else " — خاموش"),
                       mode == "online", "hpresenceset:online")],
            [UI.toggle("⚪ همیشه آفلاین" + (" — روشن" if mode == "offline" else " — خاموش"),
                       mode == "offline", "hpresenceset:offline")],
        ]
        rows.extend(HelperBot.back_buttons("fa"))
        return text, rows

    @staticmethod
    def connection_page(user_id):
        from cianet import miniapp_api as _api
        mode = _api.get_connection_mode(DB_PATH, user_id)
        text = ("🔌 **نوع اتصال تلگرام**\n\n"
                f"حالت فعلی: **{'API رسمی' if mode == 'official' else 'API غیررسمی'}**\n\n"
                "⚠️ **غیررسمی:** سلف‌بات با Telethon وصل می‌ماند و "
                "کنترل کامل سلف فعال است؛ تلگرام خودش هشدار کلاینت "
                "غیررسمی را به مخاطبین نشان می‌دهد.\n\n"
                "✅ **رسمی:** سشن سلف قطع/پایان داده می‌شود و فقط "
                "ربات رسمی با Bot API می‌ماند؛ کنترل سلف خاموش "
                "می‌شود. زمان پاک شدن هشدار دست تلگرام است و فوری "
                "تضمین نمی‌شود. api_id رسمی جعل نمی‌شود.\n\n"
                "دستور: `.اتصال رسمی` / `.اتصال غیررسمی` / `.اتصال`\n"
                "از مینی‌اپ (پروفایل ← نوع اتصال) هم همین وضعیت "
                "عوض می‌شود — هر سه جا یکی‌اند.")
        rows = [
            [UI.toggle("⚠️ API غیررسمی" + (" — فعال" if mode == "unofficial" else ""),
                       mode == "unofficial", "hconnset:unofficial")],
            [UI.toggle("✅ API رسمی" + (" — فعال" if mode == "official" else ""),
                       mode == "official", "hconnset:official")],
        ]
        rows.extend(HelperBot.back_buttons("fa"))
        return text, rows

    @staticmethod
    def translate_page(user_id):
        from cianet import miniapp_api as _api
        from cianet.phase2 import search_translate_langs
        s = _api.get_translate_settings(DB_PATH, user_id)
        text = ("🌐 **ترجمه خودکار**\n\n"
                f"وضعیت: **{'🟢 روشن' if s['enabled'] else '⚪ خاموش'}**\n"
                f"زبان پیام‌هات: **{s['out_lang_fa']}**\n"
                f"زبان ترجمه ریپلای: **{s['reply_lang_fa']}**\n\n"
                "روشن باشد هر پیامی در گروه، کانال و پیوی بفرستی "
                "خودکار به زبان انتخاب‌شده ترجمه و ارسال می‌شود؛ "
                "خود دستورها ترجمه نمی‌شوند. روی هر پیام ریپلای "
                "بزن و `.ترجمه` بنویس تا به زبان ریپلای ترجمه شود.\n"
                "دستور: `.ترجمه روشن` · `.ترجمه زبان انگلیسی` · "
                "`.ترجمه ریپلای زبان فارسی` · `.ترجمه خاموش`\n"
                "زبان پیام‌هات را انتخاب کن 👇 (بقیه زبان‌ها در مینی‌اپ "
                "با جستجو هستند)")
        rows = [[UI.toggle(
            ("🟢 ترجمه خودکار — روشن" if s["enabled"]
             else "⚪ ترجمه خودکار — خاموش"),
            s["enabled"], "htranslateset:toggle")]]
        common = ["fa", "ps", "en", "ar", "tr", "ur", "ru", "de"]
        langs = {l["code"]: l for l in search_translate_langs("")}
        items = []
        for code in common:
            on = s["out_lang"] == code
            items.append(UI.toggle(
                ("🟢 " if on else "") + langs[code]["name_fa"],
                on, "htranslateset:out:" + code))
        rows.extend(items[i:i + 2] for i in range(0, len(items), 2))
        rows.extend(HelperBot.back_buttons("fa"))
        return text, rows

    @staticmethod
    def reply_texts_page(user_id, kind):
        from cianet import miniapp_api as _api
        kind_fa = "دشمن" if kind == "enemy" else "دوست"
        items = _api.list_reply_texts(DB_PATH, user_id, kind)
        lines = [f"📝 **متن‌های پاسخ {kind_fa}**\n",
                 "متن‌ها را خودت می‌نویسی؛ هیچ متن آماده‌ای در ربات "
                 "نیست. پاسخ‌ها محدودیت نرخ دارند (۸ ثانیه، ۲۰ در ساعت)."]
        if items:
            for i, it in enumerate(items, 1):
                lines.append(f"{i}. {it['text']}")
        else:
            lines.append("لیست خالی است." + (
                " پاسخ خنثی پیش‌فرض فرستاده می‌شود." if kind == "enemy"
                else " به دوست‌ها پاسخ خودکار داده نمی‌شود."))
        lines.append(f"\nدستور: `.متن {kind_fa} افزودن متن` · "
                     f"`.متن {kind_fa} ویرایش 1 = متن تازه` · `.متن {kind_fa} حذف 1`")
        rows = [[UI.go("🛡️ متن‌های دشمن", "hrt:enemy"),
                 UI.go("👥 متن‌های دوست", "hrt:friend")],
                [UI.confirm(f"➕ افزودن متن {kind_fa}", f"hrtadd:{kind}")]]
        for i, it in enumerate(items[:10], 1):
            rows.append([
                UI.go(f"✏️ ویرایش {i}", f"hrtedit:{kind}:{it['id']}"),
                UI.danger(f"🗑 حذف {i}", f"hrtdel:{kind}:{it['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    # ── شش قابلیت تازه — دکمه‌های پنل (state مشترک DB) ───────────
    @staticmethod
    def kw_reply_page(user_id):
        from cianet import user_features as _uf
        enabled = _uf.kw_get_settings(DB_PATH, user_id)["enabled"]
        rules = _uf.kw_list_rules(DB_PATH, user_id)
        lines = ["💬 **پاسخ خودکار کلمه‌ای**\n",
                 f"وضعیت: **{'🟢 روشن' if enabled else '⚪ خاموش'}**",
                 "هر پیام ورودی که کلمه‌ی قانون را داشته باشد، خودکار "
                 "همان پاسخ را می‌گیرد. محدودیت نرخ: ۸ ثانیه فاصله و "
                 "حداکثر ۲۰ پاسخ در ساعت برای هر نفر (ضد بن)."]
        if rules:
            for i, r in enumerate(rules, 1):
                state = "🟢" if r["is_active"] else "⚪"
                lines.append(f"{i}. {state} «{r['keyword']}» ← «{r['reply']}»")
        else:
            lines.append("قانونی نیست.")
        lines.append("\nدستور: `.پاسخ کلمه‌ای افزودن سلام = سلام عزیز`")
        rows = [[UI.toggle(
            "🟢 پاسخ کلمه‌ای — روشن" if enabled
            else "⚪ پاسخ کلمه‌ای — خاموش", enabled, "hf:kw:tgl")],
            [UI.confirm("➕ افزودن قانون", "hf:kw:add")]]
        for i, r in enumerate(rules[:10], 1):
            rows.append([
                UI.toggle(f"{'🟢' if r['is_active'] else '⚪'} قانون {i}",
                          bool(r["is_active"]), f"hf:kw:act:{r['id']}"),
                UI.go(f"✏️ ویرایش {i}", f"hf:kw:edit:{r['id']}"),
                UI.danger(f"🗑 حذف {i}", f"hf:kw:del:{r['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def scheduled_page(user_id):
        from cianet import user_features as _uf
        items = _uf.schedule_list(DB_PATH, user_id, limit=10)
        st = {"pending": "⏳ در انتظار", "sending": "🔄 در حال ارسال",
              "sent": "✅ ارسال شد", "failed": "❌ ناموفق",
              "cancelled": "🚫 لغو شد"}
        lines = ["⏰ **پیام زمان‌بندی‌شده**\n",
                 "پیام سر وقت (کابل یا تهران) با سلف خودت ارسال می‌شود."]
        if items:
            for it in items:
                lines.append(
                    f"• #{it['id']} {st.get(it['status'], it['status'])} — "
                    f"{it['chat_ref']} · {it['run_at_local']} "
                    f"({it['timezone_fa']})\n  {it['text'][:120]}")
        else:
            lines.append("پیام زمان‌بندی‌شده‌ای نیست.")
        lines.append("\nدستور: `.پیام زمان‌بندی افزودن @group "
                     "2026-12-12 21:30 تهران متن پیام`")
        rows = [[UI.confirm("➕ پیام زمان‌بندی تازه", "hf:sc:add")]]
        for it in items:
            if it["status"] == "pending":
                rows.append([UI.danger(
                    f"🚫 لغو #{it['id']}", f"hf:sc:cancel:{it['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def story_page(user_id):
        from cianet import user_features as _uf
        reqs = _uf.story_list_requests(DB_PATH, user_id, limit=5)
        items = _uf.story_list_items(DB_PATH, user_id, limit=10)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال ذخیره",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["📸 **کپی استوری/وضعیت و عکس پروفایل**\n",
                 "یوزرنیم یا آیدی عددی کاربر را بفرست؛ استوری‌های "
                 "فعلی‌اش (فقط آن‌هایی که اکانت خودت می‌بیند) دانلود "
                 "و داخل پیوی ربات ارسال می‌شود و در مینی‌اپ هم هست. "
                 "در پیوی خود کاربر هم `.کپی استوری` یا `.کپی وضعیت` "
                 "بدون یوزرنیم کار می‌کند."]
        for r in reqs:
            lines.append(f"• {st.get(r['status'], r['status'])} — "
                         f"{r['target_ref']}"
                         + (f"\n  {r['result']}" if r.get("result") else ""))
        if items:
            lines.append("\n**ذخیره‌شده‌ها:**")
            for it in items:
                kind_fa = ("استوری" if it["kind"] == "story"
                           else "عکس پروفایل")
                lines.append(f"• {kind_fa} {it['target_ref'] or ''} — "
                             f"{it['created_at'] or ''}")
        lines.append("\nدستور: `.کپی استوری @user` · "
                     "`.کپی وضعیت 123456789` · در پیوی کاربر: "
                     "`.کپی استوری`\nفقط عکس پروفایل: "
                     "`.ذخیره عکس پروفایل @user`")
        rows = [[UI.confirm("📸 کپی استوری/وضعیت", "hf:st:add")],
                [UI.go("🖼 ذخیره عکس پروفایل", "hf:st:addprofile")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def gstats_page(user_id):
        from cianet import user_features as _uf
        items = _uf.gstats_list(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال شمردن",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["📊 **آمار گروه و اعضای فعال**\n",
                 "لینک گروه، @یوزرنیم یا آیدی عددی گروه را بفرست "
                 "(اگر خواستی بازه‌ی روز را هم کنارش بنویس، "
                 "پیش‌فرض ۷ روز؛ مثل https://t.me/group 7)."]
        for it in items:
            lines.append(f"• {st.get(it['status'], it['status'])} — "
                         f"{it['chat_ref']} · {it['days']} روز")
            if it.get("result"):
                lines.append(it["result"][:1500])
        if not items:
            lines.append("هنوز آماری گرفته نشده.")
        lines.append("\nدستور در همان گروه: `.آمار گروه` · "
                     "`.آمار گروه @group 30`")
        rows = [[UI.confirm("📊 آمار گروه تازه", "hf:gs:add")],
                [UI.go("🔄 به‌روزرسانی", "hf:gs")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def gadm_page(user_id):
        from cianet import user_features as _uf
        items = _uf.gadm_list(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال گرفتن",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["👑 **ادمین‌های گروه**\n",
                 "لینک عمومی، @یوزرنیم یا آیدی عددی گروه را بفرست؛ "
                 "مالک اول و بعد ادمین‌ها (نام، یوزرنیم و آیدی عددی) "
                 "همین‌جا در پیوی همین ربات می‌آید. فقط گروهی که اکانت "
                 "خودت به آن دسترسی دارد."]
        for it in items:
            lines.append(f"• {st.get(it['status'], it['status'])} — "
                         f"{it['chat_ref']}")
            if it.get("result"):
                lines.append(it["result"][:2000])
        if not items:
            lines.append("هنوز درخواستی ثبت نشده.")
        lines.append("\nدستور در همان گروه: `.ادمین گروه` · "
                     "`.ادمین های گروه`\nبا لینک در هرجا: "
                     "`.ادمین گروه https://t.me/group`")
        rows = [[UI.confirm("👑 گرفتن ادمین‌های گروه", "hf:ga:add")],
                [UI.go("🔄 به‌روزرسانی", "hf:ga")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def chat_id_page(user_id):
        from cianet import user_features as _uf
        items = _uf.chat_id_list(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال گرفتن",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["🪪 **آیدی عددی گروه/کانال**\n",
                 "لینک عمومی، @یوزرنیم یا آیدی عددی گروه/کانال را "
                 "بفرست؛ آیدی عددی کامل و خام و مالک (اگر تلگرام "
                 "نشان بدهد) همین‌جا در پیوی همین ربات می‌آید. "
                 "مالک پنهان، پنهان می‌ماند."]
        for it in items:
            lines.append(f"• {st.get(it['status'], it['status'])} — "
                         f"{it['chat_ref']}")
            if it.get("result"):
                lines.append(it["result"][:2000])
        if not items:
            lines.append("هنوز درخواستی ثبت نشده.")
        lines.append("\nدستور در همان گروه: `.آیدی عددی گروه`\n"
                     "با لینک در هرجا: "
                     "`.آیدی عددی کانال https://t.me/channel`")
        rows = [[UI.confirm("🪪 گرفتن آیدی عددی", "hf:ci:add")],
                [UI.go("🔄 به‌روزرسانی", "hf:ci")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def backup_page(user_id):
        from cianet import user_features as _uf
        s = _uf.backup_get_settings(DB_PATH, user_id)
        items = _uf.list_settings_backups(DB_PATH, user_id)
        lines = ["💾 **بکاپ خودکار تنظیمات**\n",
                 f"وضعیت: **{'🟢 روشن' if s['enabled'] else '⚪ خاموش'}**"
                 f" — هر {s['interval_hours']} ساعت",
                 "از همه‌ی تنظیمات سلف‌ات بکاپ گرفته می‌شود؛ سشن، توکن "
                 "و رمز داخل بکاپ نیستند. بازیابی با تایید انجام می‌شود."]
        if items:
            for it in items:
                lines.append(f"• #{it['id']} {it['label']} "
                             f"({it['size_bytes']} بایت)")
        else:
            lines.append("بکاپی نیست.")
        lines.append("\nدستور: `.بکاپ تنظیمات` · `.بکاپ تنظیمات لیست` · "
                     "`.بکاپ تنظیمات بازیابی 1 تایید`")
        rows = [[UI.toggle(
            "🟢 بکاپ خودکار — روشن" if s["enabled"]
            else "⚪ بکاپ خودکار — خاموش", s["enabled"], "hf:bk:tgl")],
            [UI.confirm("💾 بکاپ همین حالا", "hf:bk:now")]]
        for it in items[:5]:
            rows.append([UI.go(f"♻️ بازیابی #{it['id']}",
                               f"hf:bk:restore:{it['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def offline_page(user_id):
        from cianet import user_features as _uf
        s = _uf.offline_get_settings(DB_PATH, user_id)
        texts = _uf.offline_list_texts(DB_PATH, user_id)
        lines = ["🌙 **پاسخ خودکار آفلاین**\n",
                 f"وضعیت: **{'🟢 روشن' if s['enabled'] else '⚪ خاموش'}**",
                 f"وقتی AFK باشی یا {s['idle_minutes']} دقیقه فعالیتی "
                 "نداشته باشی، به پیوی‌ها پاسخ می‌رود؛ برای هر نفر "
                 "پیام اول، بعد از ۱۰ پیام دیگر و سپس هر ۱۵ پیام دیگر "
                 "یک پاسخ. به ربات‌ها و دستورها جواب نمی‌دهد."]
        if texts:
            for i, t in enumerate(texts, 1):
                lines.append(f"{i}. {t['text']}")
        else:
            lines.append("متنی نیست — پیام AFK یا متن پیش‌فرض می‌رود.")
        lines.append("\nدستور: `.پاسخ آفلاین روشن` · "
                     "`.پاسخ آفلاین افزودن متن`")
        rows = [[UI.toggle(
            "🟢 پاسخ آفلاین — روشن" if s["enabled"]
            else "⚪ پاسخ آفلاین — خاموش", s["enabled"], "hf:of:tgl")],
            [UI.confirm("➕ افزودن متن", "hf:of:add")]]
        for i, t in enumerate(texts[:10], 1):
            rows.append([
                UI.go(f"✏️ ویرایش متن {i}", f"hf:of:edit:{t['id']}"),
                UI.danger(f"🗑 حذف متن {i}", f"hf:of:del:{t['id']}")])
        from cianet import phase2 as _p2
        _afk = _p2.get_afk(DB_PATH, user_id)
        lines.append("\n🌙 **حالت غایب (AFK):** " + (
            f"روشن — «{_afk.get('message') or 'بدون متن'}»" if _afk
            else "خاموش"))
        rows.append([
            UI.confirm("✏️ متن AFK", "hf:afk:edit"),
            UI.danger("🌙 خاموش کردن AFK", "hf:afk:off")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows


    _calc_state = {}

    @staticmethod
    def _calc_eval(expr):
        """ارزیابی امن عبارت ماشین‌حساب (فقط عدد و + - × ÷ % پرانتز)."""
        import ast as _ast
        src = (expr or "").replace("×", "*").replace("÷", "/") \
            .replace("−", "-").replace("%", "/100")
        if not src.strip() or len(src) > 80:
            raise ValueError("empty")
        tree = _ast.parse(src, mode="eval")
        def _ev(node):
            if isinstance(node, _ast.Expression):
                return _ev(node.body)
            if isinstance(node, _ast.Constant) and isinstance(
                    node.value, (int, float)):
                return float(node.value)
            if isinstance(node, _ast.UnaryOp) and isinstance(
                    node.op, (_ast.UAdd, _ast.USub)):
                v = _ev(node.operand)
                return v if isinstance(node.op, _ast.UAdd) else -v
            if isinstance(node, _ast.BinOp) and isinstance(
                    node.op, (_ast.Add, _ast.Sub, _ast.Mult, _ast.Div)):
                a, b = _ev(node.left), _ev(node.right)
                if isinstance(node.op, _ast.Add):
                    return a + b
                if isinstance(node.op, _ast.Sub):
                    return a - b
                if isinstance(node.op, _ast.Mult):
                    return a * b
                return a / b
            raise ValueError("bad")
        return _ev(tree)

    @staticmethod
    def calculator_page(user_id):
        """ماشین‌حساب دکمه‌ای پنل — خود ماشین‌حساب، نه متن مبدل ارز."""
        expr = HelperBot._calc_state.get(int(user_id), "")
        display = expr or "0"
        result_line = ""
        if expr:
            try:
                val = HelperBot._calc_eval(expr)
                result_line = "\n= " + (
                    f"{val:,.10g}")
            except Exception:
                result_line = ""
        text = ("🧮 **ماشین‌حساب**\n\n"
                f"`{display}`{result_line}")
        def _b(label, key):
            return UI.go(label, f"hcalc:{key}")
        rows = [
            [_b("C", "C"), _b("⌫", "back"), _b("%", "%"), _b("÷", "div")],
            [_b("7", "7"), _b("8", "8"), _b("9", "9"), _b("×", "mul")],
            [_b("4", "4"), _b("5", "5"), _b("6", "6"), _b("−", "sub")],
            [_b("1", "1"), _b("2", "2"), _b("3", "3"), _b("+", "add")],
            [_b("0", "0"), _b(".", "dot"), _b("=", "eq")],
            [UI.go("⬅️ ابزارها", "hb:fa:tools"),
             UI.danger("بستن پنل", "hclose")],
        ]
        return text, rows

    @staticmethod
    def calc_press(user_id, key):
        uid = int(user_id)
        expr = HelperBot._calc_state.get(uid, "")
        _map = {"div": "÷", "mul": "×", "sub": "−", "add": "+",
                "dot": "."}
        if key == "C":
            expr = ""
        elif key == "back":
            expr = expr[:-1]
        elif key == "eq":
            try:
                val = HelperBot._calc_eval(expr)
                expr = f"{val:.10g}"
            except Exception:
                expr = ""
        elif key in _map:
            expr = (expr + _map[key])[:80]
        elif key.isdigit() or key == "%":
            expr = (expr + key)[:80]
        HelperBot._calc_state[uid] = expr
        return HelperBot.calculator_page(uid)

    @staticmethod
    def secretary_page(user_id):
        from cianet import phase2 as _p2
        cur = _p2.get_secretary_settings(DB_PATH, user_id)
        lines = ["📋 **منشی خودکار**\n",
                 f"وضعیت: **{'🟢 روشن' if cur['enabled'] else '⚪ خاموش'}**",
                 f"ساعت کاری: {cur['work_start']} تا {cur['work_end']}",
                 ("⏱ مدت: " + (
                     f"{max(1, round(cur['remaining_seconds'] / 3600))} ساعت دیگر خودش خاموش می‌شود"
                     if cur.get("remaining_seconds") else
                     "بدون محدودیت (خارج ساعت کاری)")),
                 "خارج از ساعت کاری، اول متن خوش‌آمد و بعد متن پاسخ "
                 "تو ارسال می‌شود. {name} یعنی نام فرستنده.",
                 f"\nمتن خوش‌آمد: «{cur.get('welcome_message') or '—'}»",
                 f"متن پاسخ: «{cur.get('default_reply') or '—'}»",
                 "\nدستور: `.منشی خوش‌آمد متن` · `.منشی متن پاسخ` · "
                 "`.منشی روشن` · `.منشی مدت 3` (1 تا 12 ساعت)"]
        rows = [[UI.toggle(
            "🟢 منشی خودکار — روشن" if cur["enabled"]
            else "⚪ منشی خودکار — خاموش", cur["enabled"], "hf:sec:tgl")],
            [UI.confirm("✏️ متن خوش‌آمد", "hf:sec:welcome"),
             UI.confirm("✏️ متن پاسخ", "hf:sec:away")],
            [UI.danger("🗑 حذف متن خوش‌آمد", "hf:sec:delwelcome"),
             UI.danger("🗑 حذف متن پاسخ", "hf:sec:delaway")],
            [UI.confirm(f"{h} ساعت", f"hf:sec:dur:{h}")
             for h in (1, 2, 3, 4)],
            [UI.confirm(f"{h} ساعت", f"hf:sec:dur:{h}")
             for h in (5, 6, 7, 8)],
            [UI.confirm(f"{h} ساعت", f"hf:sec:dur:{h}")
             for h in (9, 10, 11, 12)],
            [UI.go("♾ بدون محدودیت", "hf:sec:dur:0")]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    # ── ساعت زنده — دکمه‌ی «تایم» واقعاً ساعت را نشان می‌دهد ─────
    @staticmethod
    def clock_page(user_id):
        """تنظیمات ساعت سلف در پنل — همان bot_states مینی‌اپ/دستور."""
        from cianet import core as _core
        tag = HelperBot._self_feature_tag(user_id)
        st = {}
        if tag:
            try:
                st = _core.get_all_state(tag) or {}
            except Exception:
                st = {}
        base = st.get("clock_base") or "tehran"
        lines = ["🕐 **ساعت سلف**\n",
                 HelperBot.live_clock_text(), "",
                 f"ساعت روی نام: **{'🟢 روشن' if st.get('time_enabled') else '⚪ خاموش'}**",
                 f"ساعت روی بیو: **{'🟢 روشن' if st.get('bio_enabled') else '⚪ خاموش'}**",
                 f"مبنا: **{'افغانستان — کابل' if base == 'kabul' else 'ایران — تهران'}**",
                 f"قالب: **{'۱۲ ساعته' if st.get('clock_hour12') else '۲۴ ساعته'}**",
                 f"فونت ساعت: **{_core.FONT_FA.get(st.get('current_font') or 'bold', st.get('current_font') or 'bold')}** "
                 f"{_core.apply_font('12:34', st.get('current_font') or 'bold')}"]
        if not tag:
            lines.append("\n⚠️ سلفی برای شما فعال نشده است.")
        rows = [
            [UI.toggle("ساعت روی نام", bool(st.get("time_enabled")),
                       "hf:ck:tgl:time_enabled"),
             UI.toggle("ساعت روی بیو", bool(st.get("bio_enabled")),
                       "hf:ck:tgl:bio_enabled")],
            [UI.go("🇦🇫 مبنا: کابل", "hf:ck:base:kabul"),
             UI.go("🇮🇷 مبنا: تهران", "hf:ck:base:tehran")],
            [UI.go("۱۲ ساعته", "hf:ck:hour:1"),
             UI.go("۲۴ ساعته", "hf:ck:hour:0")],
            # دکمه تایم داخل دکمه ساعت + انتخاب‌گر فونت ساعت
            [UI.go("🕐 ساعت و زمان (ساعت الان)", "hclock:now"),
             UI.go("🔤 فونت ساعت", "hf:ck:fonts")],
        ]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def clock_fonts_page(user_id):
        """همه فونت‌های رقم ساعت با نمونه زنده — همان state مینی‌اپ/دستور."""
        from cianet import core as _core
        tag = HelperBot._self_feature_tag(user_id)
        st = {}
        if tag:
            try:
                st = _core.get_all_state(tag) or {}
            except Exception:
                st = {}
        cur = st.get("current_font") or "bold"
        lines = ["🔤 **فونت ساعت**\n",
                 "یکی را بزن تا فونت رقم‌های ساعت عوض شود:",
                 f"فونت فعلی: **{_core.FONT_FA.get(cur, cur)}** "
                 f"{_core.apply_font('12:34', cur)}",
                 "دستور: `.فونت دایره‌ای`"]
        rows = []
        for f in _core.FONT_CHOICES:
            label = ("✅ " if f == cur else "") + \
                f"{_core.FONT_FA.get(f, f)} {_core.apply_font('12:34', f)}"
            rows.append([UI.go(label, f"hf:ck:font:{f}")])
        rows.append([UI.go("⬅️ ساعت سلف", "hf:ck"),
                     UI.danger("بستن پنل", "hclose")])
        return "\n".join(lines), rows

    @staticmethod
    def live_clock_text() -> str:
        now_kabul = datetime.now(ZoneInfo("Asia/Kabul"))
        now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
        fmt24 = "%H:%M:%S"
        fmt12 = "%I:%M:%S %p"
        return (
            "🕐 **ساعت الان**\n\n"
            f"🇦🇫 کابل: **{now_kabul.strftime(fmt24)}** "
            f"({now_kabul.strftime(fmt12)})\n"
            f"📅 {now_kabul.strftime('%Y-%m-%d')}\n\n"
            f"🇮🇷 تهران: **{now_tehran.strftime(fmt24)}** "
            f"({now_tehran.strftime(fmt12)})\n"
            f"📅 {now_tehran.strftime('%Y-%m-%d')}\n\n"
            "ساعت روی نام سلف با دستور نقطه‌دار روشن/خاموش می‌شود:\n"
            "`.تایم روشن` / `.تایم خاموش`\n"
            "مبنای ساعت را انتخاب کن: `.تایم افغانستان` یا `.تایم ایران`\n"
            "قالب: `.تایم ۱۲ ساعته` یا `.تایم ۲۴ ساعته` · فونت: `.فونت دایره‌ای`\n"
            "یا همه‌چیز را از تنظیمات ساعت در مینی‌اپ ویرایش کن 👇"
        )

    # ── قیمت زنده — دکمه‌ی «کریپتو» واقعاً قیمت را نشان می‌دهد ───
    @staticmethod
    def live_crypto_text() -> str:
        try:
            from cianet.miniapp_api import fetch_market
            _m = fetch_market() or {}
            items = _m.get("items") if isinstance(_m, dict) else _m
            items = items or []
        except Exception:
            items = []
        if not items:
            return ("💰 **قیمت لحظه‌ای**\n\n"
                    "الان قیمت گرفته نشد — کمی بعد دوباره بزن.\n\n"
                    "دستور نقطه‌دار: `.تتر` ، `.بیت کوین` ، `.طلا`")
        # کپشن جدولی کوین اصلی (BTC) با آمار ۲۴ ساعته
        try:
            from cianet.core import format_price_caption
            _it = next((i for i in items if i.get("symbol") == "BTC"
                        and i.get("price_usd")), None) or items[0]
            _rows = [("قیمت دلار", f"${float(_it['price_usd']):,.2f}")]
            if _it.get("price_toman"):
                _rows.append(("قیمت تومان",
                              f"{float(_it['price_toman']):,.0f} تومان"))
            if _it.get("price_afn"):
                _rows.append(("قیمت افغانی",
                              f"{float(_it['price_afn']):,.0f} افغانی"))
            if _it.get("change_24h") is not None:
                _rows.append(("تغییر ۲۴ ساعته",
                              f"{float(_it['change_24h']):+.2f}%"))
            if _it.get("high_24h"):
                _rows.append(("سقف ۲۴ ساعته", str(_it["high_24h"])))
            if _it.get("low_24h"):
                _rows.append(("کف ۲۴ ساعته", str(_it["low_24h"])))
            if _it.get("volume_24h"):
                _v = float(_it["volume_24h"])
                _rows.append(("حجم معاملات",
                              f"${_v/1e9:.2f}B" if _v >= 1e9 else
                              f"${_v/1e6:.1f}M" if _v >= 1e6 else f"${_v:,.0f}"))
            return format_price_caption(
                str(_it.get("symbol") or "BTC"), _rows)
        except Exception:
            pass
        lines = ["💰 **قیمت لحظه‌ای**\n"]
        for it in items[:6]:
            sym = it.get("symbol", "?")
            usd = it.get("price_usd")
            chg = it.get("change_24h")
            toman = it.get("price_toman")
            usd_s = f"${usd:,.2f}" if isinstance(usd, (int, float)) else "—"
            chg_s = f"{chg:+.2f}%" if isinstance(chg, (int, float)) else ""
            tom_s = f"{int(toman):,} تومان" if isinstance(toman, (int, float)) else ""
            lines.append(f"• **{sym}**: {usd_s} {chg_s} {tom_s}".strip())
        lines.append("\nدستور نقطه‌دار: `.تتر` ، `.بیت کوین` ، `.طلا`")
        return "\n".join(lines)

    async def start(self):
        api_id, api_hash = _first_account_creds(load_config())
        if not api_id or not api_hash:
            raise RuntimeError("api_id/api_hash برای ربات راهنما پیدا نشد")
        session_path = os.path.join(SESSIONS_DIR, HELPER_SESSION_NAME)
        self.client = TelegramClient(
            session_path, api_id, api_hash,
            connection_retries=3, retry_delay=2, flood_sleep_threshold=10,
        )
        await asyncio.wait_for(
            self.client.start(bot_token=HELPER_BOT_TOKEN), timeout=30)
        self._register()
        # از این لحظه سلف می‌تواند ادمین‌های گروه/ردیاب را همین‌جا
        # (پیوی ربات کمکی) تحویل دهد.
        HelperBot._live_instance = self
        me = await self.client.get_me()
        print(f"🤖 ربات راهنما بالا آمد: @{getattr(me, 'username', '?')}")
        _main_username = (os.environ.get("MAIN_BOT_USERNAME", "")
                          .strip().lstrip("@") or "CiaNet_Self_bot")
        if (getattr(me, "username", None)
                and me.username.lower() == _main_username.lower()):
            print("⚠️ [token-role] HELPER_BOT_TOKEN متعلق به ربات اصلی است؛ "
                  "جای توکن ربات اصلی و پشتیبانی در .env عوض شده است.")
        return self.client

    def _register(self):
        @self.client.on(events.NewMessage(pattern=r"(?i)^/start(?:@[A-Za-z0-9_]+)?(?:\s+.*)?$"))
        async def _h_start(event):
            from cianet.core import is_stale_replay_event as _stale
            if _stale(event):
                return
            # v2.23.9 (AUDIT-47 51-d#6): فقط چتِ خصوصی — اگر ربات به گروهی
            # اضافه شود، هر عضو با /start پنلِ کامل را در گروه نمی‌گیرد.
            if not getattr(event, "is_private", False):
                return
            self._stamp_event(event)
            await self._send_panel_message(event, "fa")

        @self.client.on(events.NewMessage)
        async def _h_msg(event):
            from cianet.core import is_stale_replay_event as _stale
            if _stale(event):
                return
            self._stamp_event(event)
            if re.match(r"(?i)^/start(?:@[A-Za-z0-9_]+)?(?:\s+.*)?$", event.raw_text or ""):
                return
            # v2.23.9 (AUDIT-47 51-d#6): فقط چتِ خصوصی — trigger تک‌کاراکتریِ «h»
            # از HELPER_TRIGGERS هم حذف شد (در گروه، هر «h» پنلِ کامل می‌شد).
            if not getattr(event, "is_private", False):
                return
            if not self._panel_unlocked(event.sender_id):
                # فعال‌نشده: هیچ جریان قابلیتی (کپی/حذف/متن پاسخ…)
                # اجرا نمی‌شود؛ فقط پنل قفل‌شده‌ی فعال‌سازی می‌آید.
                self._pending.pop(event.sender_id, None)
                await self._send_panel_message(event, "fa")
                return
            text = (event.raw_text or "").strip()
            # سلف خاموش: هیچ جریان قابلیتی در ربات اجرا نمی‌شود؛
            # فقط پنل (.پنل) برای روشن‌کردن دوباره می‌آید.
            if not self._self_enabled(event.sender_id):
                _had_pending = self._pending.pop(
                    event.sender_id, None) is not None
                if _had_pending:
                    _txt, _btns = self.self_features_page(
                        event.sender_id)
                    await event.respond(
                        "⚪ **سلف خاموش است** — هیچ قابلیتی کار "
                        "نمی‌کند.\n\n" + _txt, buttons=_btns)
                elif _helper_is_trigger(
                        _helper_normalize(event.raw_text or "")):
                    await self._send_panel_message(event, "fa")
                return
            # جریان حذف پیام‌هام: «چت [تعداد]» فرستاده شد -> تایید/لغو
            _pend_del = self._pending.get(event.sender_id)
            if _pend_del and _pend_del[0] == "delete_my_input":
                import time as _t
                self._pending.pop(event.sender_id, None)
                if _t.time() - _pend_del[2] < 300 and text:
                    from cianet import miniapp_api as _api
                    _parts = text.split()
                    _ref = _api.normalize_chat_ref(_parts[0])
                    try:
                        _count = _api.normalize_delete_count(
                            _parts[1] if len(_parts) > 1 else None)
                    except ValueError as _ve:
                        _ref = None
                        await event.respond(f"❌ {_ve}")
                    if _ref:
                        self._pending[event.sender_id] = (
                            "delete_my_confirm", (_ref, _count), _t.time())
                        _what = (f"آخرین {_count} پیامت" if _count
                                 else "همه‌ی پیام‌هات")
                        await event.respond(
                            f"🗑 {_what} در چت «{_ref}» حذف شود؟\n"
                            "فقط پیام‌های خودت حذف می‌شود و حذف "
                            "برگشت ندارد!",
                            buttons=[[
                                UI.confirm("✅ تایید حذف", "hdelmyok"),
                                UI.danger("❌ لغو", "hdelmycancel")]])
                    elif _parts:
                        await event.respond(
                            "❌ آیدی عددی یا یوزرنیم گروه/چت خصوصی "
                            "را درست بفرست، مثل `@group` یا "
                            "`@group 100`.")
                    return
            # جریان شش قابلیت تازه: ورودی صفحه‌ی پنل فرستاده شد
            _pend_hf = self._pending.get(event.sender_id)
            if _pend_hf and str(_pend_hf[0]).startswith("hf_"):
                import time as _t
                self._pending.pop(event.sender_id, None)
                if _t.time() - _pend_hf[2] < 300 and text:
                    from cianet import user_features as _uf
                    _kind = _pend_hf[0]
                    try:
                        if _kind == "hf_kw":
                            _sep = "=" if "=" in text else "|"
                            if _sep not in text:
                                raise ValueError(
                                    "به شکل «کلمه = پاسخ» بفرست، "
                                    "مثل: سلام = سلام عزیز")
                            _kw, _reply = (p.strip() for p in
                                           text.split(_sep, 1))
                            _uf.kw_add_rule(DB_PATH, event.sender_id,
                                            _kw, _reply)
                            _txt, _btns = self.kw_reply_page(event.sender_id)
                            await event.respond(
                                "✅ قانون اضافه شد.\n\n" + _txt,
                                buttons=_btns)
                        elif _kind == "hf_sc":
                            # همان قالب دستور: @chat تاریخ ساعت شهر متن
                            _out = _uf.dispatch_user_feature_command(
                                DB_PATH, event.sender_id,
                                "پیام زمان‌بندی افزودن " + text)
                            _txt, _btns = self.scheduled_page(
                                event.sender_id)
                            await event.respond(
                                (_out[0] if _out else "❌ نامعتبر است")
                                + "\n\n" + _txt, buttons=_btns)
                        elif _kind in ("hf_st", "hf_st_profile"):
                            _target = text.split()[0]
                            _uf.story_enqueue(
                                DB_PATH, event.sender_id, _target,
                                "profile" if _kind == "hf_st_profile"
                                else "story")
                            _txt, _btns = self.story_page(event.sender_id)
                            await event.respond(
                                "✅ درخواست ثبت شد؛ سلف خودت فایل‌ها "
                                "را دانلود و داخل پیوی ربات ارسال "
                                "می‌کند.\n\n" + _txt, buttons=_btns)
                        elif _kind == "hf_ga":
                            _uf.gadm_enqueue(DB_PATH, event.sender_id,
                                             text.split()[0])
                            _txt, _btns = self.gadm_page(event.sender_id)
                            await event.respond(
                                "✅ درخواست ثبت شد؛ مالک و ادمین‌های "
                                "گروه همین‌جا در پیوی همین ربات "
                                "می‌آید.\n\n" + _txt, buttons=_btns)
                        elif _kind == "hf_ci":
                            _uf.chat_id_enqueue(
                                DB_PATH, event.sender_id,
                                text.split()[0])
                            _txt, _btns = self.chat_id_page(
                                event.sender_id)
                            await event.respond(
                                "✅ درخواست ثبت شد؛ آیدی عددی "
                                "گروه/کانال همین‌جا در پیوی همین "
                                "ربات می‌آید.\n\n" + _txt,
                                buttons=_btns)
                        elif _kind == "hf_gs":
                            _parts = text.split()
                            _days = 7
                            if len(_parts) > 1:
                                _days = _parts[1]
                            _uf.gstats_enqueue(DB_PATH, event.sender_id,
                                               _parts[0], _days)
                            _txt, _btns = self.gstats_page(event.sender_id)
                            await event.respond(
                                "✅ درخواست آمار ثبت شد؛ سلف خودت "
                                "می‌شمارد و نتیجه همین‌جا و در مینی‌اپ "
                                "می‌آید.\n\n" + _txt, buttons=_btns)
                        elif _kind.startswith("hf_kwedit:"):
                            _uf.kw_edit_rule(
                                DB_PATH, event.sender_id, text,
                                rule_id=int(_kind.split(":", 1)[1]))
                            _txt, _btns = self.kw_reply_page(event.sender_id)
                            await event.respond(
                                "✅ قانون ویرایش شد.\n\n" + _txt,
                                buttons=_btns)
                        elif _kind.startswith("hf_ofedit:"):
                            _uf.offline_edit_text(
                                DB_PATH, event.sender_id, text,
                                text_id=int(_kind.split(":", 1)[1]))
                            _txt, _btns = self.offline_page(event.sender_id)
                            await event.respond(
                                "✅ متن ویرایش شد.\n\n" + _txt,
                                buttons=_btns)
                        elif _kind in ("hf_sec_welcome", "hf_sec_away",
                                       "hf_afk"):
                            from cianet import phase2 as _p2
                            if _kind == "hf_afk":
                                _p2.set_afk(DB_PATH, event.sender_id, text)
                                _txt, _btns = self.offline_page(
                                    event.sender_id)
                                await event.respond(
                                    "✅ متن AFK ذخیره و حالت غایب روشن "
                                    "شد.\n\n" + _txt, buttons=_btns)
                            else:
                                _cur = _p2.get_secretary_settings(
                                    DB_PATH, event.sender_id)
                                _kw = {"welcome_message": text} \
                                    if _kind == "hf_sec_welcome" \
                                    else {"default_reply": text}
                                _p2.set_secretary_settings(
                                    DB_PATH, event.sender_id,
                                    _cur["enabled"], _cur["work_start"],
                                    _cur["work_end"],
                                    _kw.get("default_reply",
                                            _cur.get("default_reply") or ""),
                                    welcome_message=_kw.get(
                                        "welcome_message",
                                        _cur.get("welcome_message") or ""))
                                _txt, _btns = self.secretary_page(
                                    event.sender_id)
                                await event.respond(
                                    "✅ متن منشی ذخیره شد.\n\n" + _txt,
                                    buttons=_btns)
                        elif _kind == "hf_of":
                            _uf.offline_add_text(DB_PATH, event.sender_id,
                                                 text)
                            _txt, _btns = self.offline_page(event.sender_id)
                            await event.respond(
                                "✅ متن اضافه شد.\n\n" + _txt,
                                buttons=_btns)
                    except ValueError as _ve:
                        await event.respond(f"❌ {_ve}")
                    return

            # جریان صفحات پنل فاز۲: ورودی دکمه «افزودن/اجرا» -> همان دستور
            _pend_hp = self._pending.get(event.sender_id)
            if _pend_hp and str(_pend_hp[0]).startswith("hp_"):
                import time as _t
                self._pending.pop(event.sender_id, None)
                if _t.time() - _pend_hp[2] < 300 and text:
                    _key = str(_pend_hp[0])[3:]
                    _prefix = {
                        "voice": ".متن به ویس ", "downloader": ".دانلود ",
                        "autoReply": ".پاسخ خودکار ",
                        "groupManage": ".ضداسپم ",
                        "autoForward": ".فوروارد خودکار ",
                        "reminders": ".یادآور ",
                        "lottery": ".قرعه کشی ساخت ",
                        "discount": ".کد تخفیف ",
                        "keywordAlert": ".هشدار کلمه ",
                        "friendEnemy": ".دوست ", "statsTags": ".تگ ",
                    }.get(_key)
                    try:
                        if _key == "profileCard":
                            from cianet import miniapp_api as _ma
                            _prof = (_ma.get_tg_profile(
                                DB_PATH, int(text.split()[0])) or {})
                            _name = " ".join(filter(None, [
                                _prof.get("first_name"),
                                _prof.get("last_name")])) or "—"
                            _out = (f"🪪 **{_name}**\n"
                                    f"یوزرنیم: @{_prof.get('username') or '—'}\n"
                                    f"آیدی: {text.split()[0]}\n"
                                    f"بیو: {_prof.get('bio') or '—'}\n"
                                    f"شماره: {_prof.get('phone') or 'مخفی'}")
                        elif _prefix:
                            from cianet import phase2 as _p2
                            _p2.ensure_phase2_tables(DB_PATH)
                            _out = _p2.dispatch_phase2_command(
                                DB_PATH, event.sender_id, _prefix + text)
                        else:
                            _out = None
                        _txt, _btns = self.feature_page(event.sender_id, _key)
                        await event.respond(
                            ((_out or "❌ نامعتبر است") + "\n\n" + _txt),
                            buttons=_btns)
                    except Exception as _ve:
                        await event.respond(f"❌ {_ve}")
                    return
            # جریان کپی محتوا: لینک فرستاده شد -> تایید/لغو
            from cianet import miniapp_api as _api
            _chat_ref, _msg_id = _api.parse_tg_link(text)
            if _chat_ref is not None:
                import time as _t
                self._pending[event.sender_id] = ("copy", text, _t.time())
                await event.respond(
                    "📥 این لینک کپی شود و به پیوی رباتت بیاید؟\n"
                    f"`{text}`\n\n"
                    "فقط اگر اکانت سلف خودت به آن محتوا دسترسی داشته باشد.",
                    buttons=[[UI.confirm("✅ تایید کپی", "hcopyok"),
                              UI.danger("❌ لغو", "hcopycancel")]])
                return
            # جریان افزودن متن پاسخ: پیام بعدی متن است
            _pend = self._pending.get(event.sender_id)
            if _pend and _pend[0] == "reply_text_edit":
                import time as _t
                if _t.time() - _pend[2] < 300 and text:
                    self._pending.pop(event.sender_id, None)
                    _kind, _tid = _pend[1]
                    try:
                        _api.edit_reply_text(DB_PATH, event.sender_id,
                                             _kind, text, text_id=_tid)
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _kind)
                        await event.respond("✅ متن ویرایش شد.\n\n" + _txt,
                                            buttons=_btns)
                    except ValueError as _ve:
                        await event.respond(f"❌ {_ve}")
                    return
                self._pending.pop(event.sender_id, None)
            if _pend and _pend[0] == "reply_text":
                import time as _t
                if _t.time() - _pend[2] < 300 and text:
                    self._pending.pop(event.sender_id, None)
                    try:
                        _api.add_reply_text(DB_PATH, event.sender_id,
                                            _pend[1], text)
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _pend[1])
                        await event.respond("✅ متن اضافه شد.\n\n" + _txt,
                                            buttons=_btns)
                    except ValueError as _ve:
                        await event.respond(f"❌ {_ve}")
                    return
                self._pending.pop(event.sender_id, None)
            _norm = _helper_normalize(event.raw_text or "")
            if _helper_is_trigger(_norm):
                # «.پنل» = یک پیام پنل؛ «.راهنما» = فهرست راهنما.
                # سلف در پیوی این ربات دیگر پنل دوم نمی‌فرستد.
                if _norm in (".راهنما", ".help"):
                    await self._send_help_message(
                        event, self._ui_lang(event.sender_id))
                else:
                    await self._send_panel_message(event, "fa")

        @self.client.on(events.CallbackQuery)
        async def _h_cb(event):
            # v2.23.9 (AUDIT-47 51-d#9): decode داخل try — کالبکِ جعلی با
            # بایت‌های غیر-UTF8 نباید UnicodeDecodeError بدهد.
            try:
                data = event.data.decode()
            except Exception:
                try:
                    await event.answer("درخواست نامعتبر.", alert=True)
                except Exception:
                    pass
                return
            # مالکیت پنل: هر کالبک (صفحه/ابزار/زبان/راهنما/بستن)
            # فقط برای بازکننده‌ی پنل کار می‌کند؛ بقیه فقط هشدار
            # می‌گیرند و هیچ عملی انجام نمی‌شود.
            _sid = getattr(event, "sender_id", None)
            if not _sid:
                try:
                    _snd = await event.get_sender()
                    _sid = getattr(_snd, "id", None)
                except Exception:
                    _sid = None
            _chat_id = getattr(event, "chat_id", None)
            _is_priv = bool(getattr(event, "is_private", False)) or (
                isinstance(_chat_id, int) and _chat_id > 0)
            _allowed_owner, data = self._check_panel_owner(
                data, _sid, chat_id=_chat_id, is_private=_is_priv)
            if not _allowed_owner:
                try:
                    await event.answer(self.PANEL_NOT_YOURS, alert=True)
                except Exception:
                    pass
                return
            self._stamp_event(event, owner_id=_sid)
            try:
                _allowed_locked = (
                    data in {"hclose", "hnoop", "nav:noop"}
                    or data.startswith(("hhelp:", "hcat:", "hl:",
                                        "hh:", "hpage:")))
                if not _allowed_locked and not self._panel_unlocked(
                        event.sender_id):
                    await event.answer(
                        "🔐 اول سلف را فعال کن؛ پنل و ابزارها بعد از "
                        "فعال‌سازی باز می‌شوند.", alert=True)
                    try:
                        _sender = await event.get_sender()
                    except Exception:
                        _sender = getattr(event, "sender", None)
                    _name, _uid = self._sender_identity(
                        _sender, getattr(event, "sender_id", None))
                    _lang = self._ui_lang(event.sender_id)
                    await event.edit(
                        self.locked_text(_lang, _name, _uid),
                        parse_mode=None,
                        buttons=self.locked_buttons(_lang))
                    return
                # سلف خاموش: هیچ دکمه‌ی قابلیتی کار نمی‌کند — فقط
                # خانه/بستن و صفحه‌ی سلف (روشن‌کردن دوباره).
                if not self._self_off_callback_allowed(data) \
                        and not self._self_enabled(event.sender_id):
                    try:
                        await event.answer(
                            "⚪ سلف خاموش است — هیچ قابلیتی کار "
                            "نمی‌کند.", alert=True)
                    except Exception:
                        pass
                    _txt, _btns = self.self_features_page(
                        event.sender_id)
                    try:
                        await event.edit(
                            "⚪ **سلف خاموش است** — هیچ قابلیتی کار "
                            "نمی‌کند.\n\n" + _txt, buttons=_btns)
                    except Exception:
                        pass
                    return
                if data in ("hclose",):
                    await event.edit("✅ بسته شد. برای باز کردن دوباره: /start")
                elif data in ("hnoop", "nav:noop"):
                    pass  # شمارنده‌ی صفحه — فقط answer می‌شود
                elif data.startswith("hpage:"):
                    _parts = data.split(":")
                    _lang = _parts[1] if len(_parts) > 1 else "fa"
                    _page = int(_parts[2]) if len(_parts) > 2 else 0
                    try:
                        _sender = await event.get_sender()
                    except Exception:
                        _sender = getattr(event, "sender", None)
                    _name, _uid = self._sender_identity(
                        _sender, getattr(event, "sender_id", None))
                    if self._panel_unlocked(_uid):
                        await event.edit(
                            self.home_text_html(_lang, _name, _uid),
                            parse_mode="html",
                            buttons=self.home_buttons(_lang, _page))
                    else:
                        await event.edit(
                            self.locked_text(_lang, _name, _uid),
                            parse_mode=None,
                            buttons=self.locked_buttons(_lang))
                elif data.startswith("htoolspage:"):
                    _parts = data.split(":")
                    _lang = _parts[1] if len(_parts) > 1 else "fa"
                    _page = int(_parts[2]) if len(_parts) > 2 else 0
                    await event.edit(
                        self.tools_hub_text(_lang),
                        buttons=self.tools_hub_buttons(_lang, _page))
                elif data.startswith("hfal:"):
                    _lang = data.split(":", 1)[1] or "fa"
                    await self.send_hafez_fal(event, _lang)
                elif data.startswith("hfreesub:"):
                    _lang = data.split(":", 1)[1] or "fa"
                    await self.send_free_sub(event, _lang)
                elif data.startswith("hspeed:"):
                    _lang = data.split(":", 1)[1] or "fa"
                    await self.send_speed_test(event, _lang)
                elif data.startswith("hl:") or data.startswith("hh:"):
                    lang = data.split(":", 1)[1]
                    lang = "en" if lang == "en" else "fa"
                    if data.startswith("hl:"):
                        # تغییر زبان در ربات = همان زبان مینی‌اپ
                        self._set_ui_lang(event.sender_id, lang)
                    try:
                        _sender = await event.get_sender()
                    except Exception:
                        _sender = getattr(event, "sender", None)
                    _name, _uid = self._sender_identity(
                        _sender, getattr(event, "sender_id", None))
                    if self._panel_unlocked(_uid):
                        await event.edit(
                            self.home_text_html(lang, _name, _uid),
                            parse_mode="html",
                            buttons=self.home_buttons(lang))
                    else:
                        await event.edit(
                            self.locked_text(lang, _name, _uid),
                            parse_mode=None,
                            buttons=self.locked_buttons(lang))
                elif data.startswith("hhelp:"):
                    # راهنما: فقط فهرست بخش‌ها؛ هر بخش جدا باز می‌شود
                    _parts = data.split(":")
                    lang = _parts[1] if len(_parts) > 1 else "fa"
                    _page = int(_parts[2]) if len(_parts) > 2 else 0
                    await event.edit(
                        self.help_index_text(lang),
                        buttons=self.help_index_buttons(lang, _page))
                elif data.startswith("htools:"):
                    # هاب ابزارها — همه‌ی قابلیت‌ها داخل «ابزارها»
                    _parts = data.split(":")
                    lang = _parts[1] if len(_parts) > 1 else "fa"
                    _page = int(_parts[2]) if len(_parts) > 2 else 0
                    await event.edit(
                        self.tools_hub_text(lang),
                        buttons=self.tools_hub_buttons(lang, _page))
                elif data.startswith("hcat:"):
                    # یک دسته از قابلیت‌ها: عنوان + دستور نقطه‌دار + مثال.
                    # بخش بلند صفحه‌بندی می‌شود تا کپشن عکس پنل جا شود.
                    _parts = data.split(":")
                    lang = _parts[1]
                    idx = int(_parts[2])
                    page = int(_parts[3]) if len(_parts) > 3 else 0
                    text, page, pages = self.category_page(
                        lang, idx, page)
                    if text:
                        await event.edit(
                            text,
                            buttons=self.category_buttons(
                                lang, idx, page, pages))
                elif data.startswith("hfmt:"):
                    lang = data.split(":", 1)[1]
                    _txt, _btns = self.format_page(event.sender_id, lang)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hfmtset:"):
                    from cianet import miniapp_api as _api
                    _parts = data.split(":")
                    if len(_parts) >= 3:
                        _lang, _want = _parts[1], _parts[2]
                    else:  # کالبک قدیمی hfmtset:<mode>
                        _lang, _want = "fa", _parts[1]
                    if _want == "off":
                        _new_mode = _api.set_format_modes(
                            DB_PATH, event.sender_id, [])
                    else:
                        # هر قالب سوییچ مستقل خودش را دارد.
                        _new_mode = _api.toggle_format_mode(
                            DB_PATH, event.sender_id, _want)
                    _txt, _btns = self.format_page(event.sender_id, _lang)
                    await self._qedit(event, _txt, _btns)
                    try:
                        await event.answer(
                            ("قالب روشن شد — در همه چت‌ها اعمال می‌شود"
                             if _new_mode else "قالب خاموش شد")
                            if _lang == "fa" else
                            ("Format on — applies in every chat"
                             if _new_mode else "Format off"))
                    except Exception:
                        pass
                elif data == "hcopy":
                    _txt, _btns = self.copy_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "hcopyok":
                    from cianet import miniapp_api as _api
                    _pend = self._pending.pop(event.sender_id, None)
                    if not _pend or _pend[0] != "copy":
                        await event.edit("❌ لینکی در انتظار نیست — دوباره لینک را بفرست.",
                                         buttons=self.back_buttons("fa"))
                    else:
                        try:
                            _api.enqueue_copy_request(
                                DB_PATH, event.sender_id, _pend[1])
                            await event.edit(
                                "✅ درخواست کپی ثبت شد؛ سلف خودت کپی را "
                                "به پیوی ربات می‌فرستد.",
                                buttons=self.back_buttons("fa"))
                        except ValueError as _ve:
                            await event.edit(f"❌ {_ve}",
                                             buttons=self.back_buttons("fa"))
                elif data == "hcopycancel":
                    self._pending.pop(event.sender_id, None)
                    await event.edit("❌ کپی لغو شد.",
                                     buttons=self.back_buttons("fa"))
                elif data == "hdelmy":
                    import time as _t
                    self._pending[event.sender_id] = (
                        "delete_my_input", None, _t.time())
                    _txt, _btns = self.delete_my_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "hdelmyok":
                    from cianet import miniapp_api as _api
                    _pend = self._pending.pop(event.sender_id, None)
                    if not _pend or _pend[0] != "delete_my_confirm":
                        await event.edit(
                            "❌ درخواستی در انتظار نیست — دوباره از "
                            "دکمه «حذف پیام‌هام» شروع کن.",
                            buttons=self.back_buttons("fa"))
                    else:
                        try:
                            _ref, _count = _pend[1]
                            _api.enqueue_delete_request(
                                DB_PATH, event.sender_id, _ref, _count)
                            _txt, _btns = self.delete_my_page(
                                event.sender_id)
                            await event.edit(
                                "✅ درخواست حذف ثبت شد؛ سلف خودت فقط "
                                "پیام‌های خودت را در آن چت حذف می‌کند "
                                "و نتیجه در پیوی ربات و مینی‌اپ می‌آید."
                                "\n\n" + _txt, buttons=_btns)
                        except ValueError as _ve:
                            await event.edit(f"❌ {_ve}",
                                             buttons=self.back_buttons("fa"))
                elif data == "hdelmycancel":
                    self._pending.pop(event.sender_id, None)
                    await event.edit("❌ حذف پیام‌هام لغو شد.",
                                     buttons=self.back_buttons("fa"))
                elif data == "hcleanup":
                    _txt, _btns = self.deleted_cleanup_page(
                        event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "hcleanupscan":
                    from cianet import miniapp_api as _api
                    _api.enqueue_cleanup_request(
                        DB_PATH, event.sender_id, "scan")
                    _txt, _btns = self.deleted_cleanup_page(
                        event.sender_id)
                    await event.edit(
                        "✅ اسکن ثبت شد؛ چند لحظه بعد «بروزرسانی» "
                        "را بزن تا فهرست بیاید.\n\n" + _txt,
                        buttons=_btns)
                elif data.startswith("hcleanupok:"):
                    from cianet import miniapp_api as _api
                    try:
                        _scan_id = int(data.split(":", 1)[1])
                        _api.enqueue_cleanup_request(
                            DB_PATH, event.sender_id, "run",
                            scan_id=_scan_id)
                        _txt, _btns = self.deleted_cleanup_page(
                            event.sender_id)
                        await event.edit(
                            "✅ حذف ثبت شد؛ فقط همان فهرست تاییدشده "
                            "پاک می‌شود و نتیجه در پیوی ربات و "
                            "مینی‌اپ می‌آید. ⚠️ حذف برگشت ندارد."
                            "\n\n" + _txt, buttons=_btns)
                    except (ValueError, IndexError) as _ve:
                        await event.edit(
                            f"❌ {_ve}",
                            buttons=self.back_buttons("fa"))
                elif data.startswith("hinact:"):
                    _kind = data.split(":", 1)[1]
                    _txt, _btns = self.inactive_cleanup_page(
                        event.sender_id, _kind)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hinactscan:"):
                    from cianet import miniapp_api as _api
                    _parts = data.split(":")
                    _kind = _parts[1]
                    _months = (int(_parts[2]) if len(_parts) > 2
                               and _parts[2].isdigit() else 2)
                    _api.enqueue_inactive_request(
                        DB_PATH, event.sender_id, _kind, "scan",
                        months=max(1, min(_months, 24)))
                    _txt, _btns = self.inactive_cleanup_page(
                        event.sender_id, _kind)
                    await event.edit(
                        "✅ اسکن ثبت شد؛ چند لحظه بعد «بروزرسانی» "
                        "را بزن تا فهرست بیاید.\n\n" + _txt,
                        buttons=_btns)
                elif data.startswith("hinactok:"):
                    from cianet import miniapp_api as _api
                    try:
                        _kind, _scan_id = data.split(":")[1:3]
                        _api.enqueue_inactive_request(
                            DB_PATH, event.sender_id, _kind, "run",
                            scan_id=int(_scan_id))
                        _txt, _btns = self.inactive_cleanup_page(
                            event.sender_id, _kind)
                        await event.edit(
                            "✅ خروج ثبت شد؛ فقط از همان فهرست "
                            "تاییدشده خارج می‌شوی و نتیجه در پیوی "
                            "ربات و مینی‌اپ می‌آید. "
                            "⚠️ خروج برگشت ندارد."
                            "\n\n" + _txt, buttons=_btns)
                    except (ValueError, IndexError) as _ve:
                        await event.edit(
                            f"❌ {_ve}",
                            buttons=self.back_buttons("fa"))
                elif data == "htracker":
                    _txt, _btns = self.tracker_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "htrackerset":
                    from cianet import miniapp_api as _api
                    _cur_v = _api.get_tracker_enabled(
                        DB_PATH, event.sender_id)
                    _cur = True if _cur_v is None else bool(_cur_v)
                    _api.set_tracker_enabled(
                        DB_PATH, event.sender_id, not _cur)
                    _txt, _btns = self.tracker_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "hpresence":
                    _txt, _btns = self.presence_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hpresenceset:"):
                    from cianet import miniapp_api as _api
                    _want = data.split(":", 1)[1]
                    _cur = _api.get_presence_mode(
                        DB_PATH, event.sender_id) or "offline"
                    # زدن حالت فعال آن را خاموش می‌کند (عادی)؛ زدن
                    # حالت دیگر آن را روشن و قبلی را خاموش می‌کند.
                    _api.set_presence_mode(
                        DB_PATH, event.sender_id,
                        "normal" if _cur == _want else _want)
                    _txt, _btns = self.presence_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data == "hconn":
                    _txt, _btns = self.connection_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hconnset:"):
                    from cianet import miniapp_api as _api
                    _want = data.split(":", 1)[1]
                    if _want in ("official", "unofficial"):
                        _api.set_connection_mode(
                            DB_PATH, event.sender_id, _want)
                    _txt, _btns = self.connection_page(event.sender_id)
                    if _want == "official":
                        _txt += ("\n\n✅ حالت رسمی ثبت شد؛ سشن سلف "
                                 "ظرف چند ثانیه قطع می‌شود و فقط "
                                 "ربات رسمی می‌ماند. زمان پاک شدن "
                                 "هشدار دست تلگرام است.")
                    elif _want == "unofficial":
                        _txt += ("\n\n⚠️ حالت غیررسمی ثبت شد. اگر سشن "
                                 "سلف قبلاً با حالت رسمی قطع شده، فقط "
                                 "با لاگین مجدد با شماره وصل می‌شود.")
                    await self._qedit(event, _txt, _btns)
                elif data == "htranslate":
                    _txt, _btns = self.translate_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("htranslateset:"):
                    from cianet import miniapp_api as _api
                    _arg = data.split(":", 1)[1]
                    if _arg == "toggle":
                        _cur = _api.get_translate_settings(
                            DB_PATH, event.sender_id)
                        _api.set_translate_settings(
                            DB_PATH, event.sender_id,
                            enabled=not _cur["enabled"])
                    elif _arg.startswith("out:"):
                        try:
                            _api.set_translate_settings(
                                DB_PATH, event.sender_id,
                                out_lang=_arg[4:])
                        except ValueError:
                            pass
                    _txt, _btns = self.translate_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hrt:"):
                    _kind = data.split(":", 1)[1]
                    if _kind in ("enemy", "friend"):
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _kind)
                        await self._qedit(event, _txt, _btns)
                elif data.startswith("hrtadd:"):
                    import time as _t
                    _kind = data.split(":", 1)[1]
                    if _kind in ("enemy", "friend"):
                        self._pending[event.sender_id] = (
                            "reply_text", _kind, _t.time())
                        _kfa = "دشمن" if _kind == "enemy" else "دوست"
                        await event.edit(
                            f"📝 متن پاسخ {_kfa} را همین‌جا بنویس و بفرست "
                            "(حداکثر ۵۰۰ کاراکتر).",
                            buttons=self.back_buttons("fa"))
                elif data.startswith("hrtedit:"):
                    import time as _t
                    _parts = data.split(":")
                    if len(_parts) == 3 and _parts[1] in ("enemy", "friend"):
                        self._pending[event.sender_id] = (
                            "reply_text_edit",
                            (_parts[1], int(_parts[2])), _t.time())
                        await event.edit(
                            "✏️ متن تازه را همین‌جا بنویس و بفرست "
                            "(حداکثر ۵۰۰ کاراکتر).",
                            buttons=self.back_buttons("fa"))
                elif data.startswith("hrtdel:"):
                    from cianet import miniapp_api as _api
                    _parts = data.split(":")
                    if len(_parts) == 3 and _parts[1] in ("enemy", "friend"):
                        _api.delete_reply_text(
                            DB_PATH, event.sender_id, _parts[1],
                            text_id=int(_parts[2]))
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _parts[1])
                        await self._qedit(event, _txt, _btns)
                elif data.startswith("hf:"):
                    # شش قابلیت تازه — صفحه‌ها و عمل‌های پنل
                    from cianet import user_features as _uf
                    import time as _t
                    _uid = event.sender_id
                    _pages = {"kw": self.kw_reply_page,
                              "sc": self.scheduled_page,
                              "st": self.story_page,
                              "gs": self.gstats_page,
                              "ga": self.gadm_page,
                              "ci": self.chat_id_page,
                              "bk": self.backup_page,
                              "of": self.offline_page,
                              "sec": self.secretary_page,
                              "sf": self.self_features_page,
                              "ck": self.clock_page}
                    _parts = data.split(":")
                    _feat = _parts[1] if len(_parts) > 1 else ""
                    _act = _parts[2] if len(_parts) > 2 else ""
                    _arg = _parts[3] if len(_parts) > 3 else ""
                    if _feat in _pages and not _act:
                        _txt, _btns = _pages[_feat](_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "ck" and _act == "fonts":
                        _txt, _btns = self.clock_fonts_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "ck" and _act in ("tgl", "base", "hour", "font"):
                        from cianet import core as _core
                        _tag = self._self_feature_tag(_uid)
                        if _tag:
                            _st = _core.get_all_state(_tag) or {}
                            if _act == "tgl" and _arg in (
                                    "time_enabled", "bio_enabled"):
                                _core.set_state(
                                    _tag, _arg,
                                    not bool(_st.get(_arg, False)))
                            elif _act == "base" and _arg in (
                                    "kabul", "tehran"):
                                _core.set_state(_tag, "clock_base", _arg)
                            elif _act == "hour" and _arg in ("0", "1"):
                                _core.set_state(
                                    _tag, "clock_hour12", _arg == "1")
                            elif _act == "font" and _arg in _core.FONT_CHOICES:
                                _core.set_state(_tag, "current_font", _arg)
                        _txt, _btns = (self.clock_fonts_page(_uid)
                                       if _act == "font"
                                       else self.clock_page(_uid))
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "sf" and _act in ("offok", "offcancel"):
                        # تایید/لغو خاموش‌کردن سلف از پنل
                        if _act == "offok":
                            from cianet import core as _core
                            _tag = self._self_feature_tag(_uid)
                            if _tag:
                                _core.set_state(_tag, "enabled", False)
                        _txt, _btns = self.self_features_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "sf" and _act == "tgl" and _arg in (
                            "auto_read_pv", "auto_read_group",
                            "auto_read_channel", "silence_all",
                            "login_code_guard", "enabled"):
                        from cianet import core as _core
                        _tag = self._self_feature_tag(_uid)
                        _st = (_core.get_all_state(_tag) or {}
                               if _tag else {})
                        if _arg == "enabled" and _st.get("enabled"):
                            # خاموش‌کردن تایید می‌خواهد؛ تا تایید
                            # نشده هیچ تغییری نمی‌کند.
                            await event.edit(
                                "⚠️ **سلف خاموش شود؟**\n"
                                "با خاموش‌کردن، هیچ قابلیتی کار "
                                "نمی‌کند تا دوباره روشنش کنی.",
                                buttons=[[
                                    UI.confirm("✅ تایید خاموش‌کردن",
                                               "hf:sf:offok"),
                                    UI.danger("❌ لغو",
                                              "hf:sf:offcancel")]])
                        else:
                            if _tag:
                                _core.set_state(
                                    _tag, _arg,
                                    not bool(_st.get(_arg, False)))
                            _txt, _btns = self.self_features_page(_uid)
                            await self._qedit(event, _txt, _btns)
                    elif _feat == "kw" and _act == "tgl":
                        _cur = _uf.kw_get_settings(DB_PATH, _uid)["enabled"]
                        _uf.kw_set_enabled(DB_PATH, _uid, not _cur)
                        _txt, _btns = self.kw_reply_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "kw" and _act == "add":
                        self._pending[_uid] = ("hf_kw", None, _t.time())
                        await event.edit(
                            "💬 قانون را به شکل «کلمه = پاسخ» بفرست، "
                            "مثل:\n`سلام = سلام عزیز`",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "kw" and _act == "del" and _arg.isdigit():
                        _uf.kw_delete_rule(DB_PATH, _uid,
                                           rule_id=int(_arg))
                        _txt, _btns = self.kw_reply_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "kw" and _act == "act" and _arg.isdigit():
                        _rules = {r["id"]: r for r in
                                  _uf.kw_list_rules(DB_PATH, _uid)}
                        _rule = _rules.get(int(_arg))
                        if _rule:
                            _uf.kw_set_rule_active(
                                DB_PATH, _uid, int(_arg),
                                not _rule["is_active"])
                        _txt, _btns = self.kw_reply_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "sc" and _act == "add":
                        self._pending[_uid] = ("hf_sc", None, _t.time())
                        await event.edit(
                            "⏰ پیام زمان‌بندی را این‌طور بفرست:\n"
                            "`@group 2026-12-12 21:30 تهران متن پیام`\n"
                            "منطقه زمانی: تهران یا کابل (پیش‌فرض تهران).",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "sc" and _act == "cancel" \
                            and _arg.isdigit():
                        _uf.schedule_cancel(DB_PATH, _uid, int(_arg))
                        _txt, _btns = self.scheduled_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "st" and _act in ("add", "addprofile"):
                        _profile = _act == "addprofile"
                        self._pending[_uid] = (
                            "hf_st_profile" if _profile else "hf_st",
                            None, _t.time())
                        await event.edit(
                            ("🖼 یوزرنیم یا آیدی عددی کاربر را بفرست، "
                             "مثل `@user` یا `123456789`.\nفقط عکس "
                             "پروفایلی ذخیره می‌شود که اکانت خودت "
                             "می‌بیند." if _profile else
                             "📸 یوزرنیم یا آیدی عددی کاربر را بفرست، "
                             "مثل `@user` یا `123456789`.\nاستوری‌های "
                             "فعلی‌ای که اکانت خودت می‌بیند دانلود و "
                             "داخل پیوی ربات ارسال می‌شود."),
                            buttons=self.back_buttons("fa"))
                    elif _feat == "ga" and _act == "add":
                        self._pending[_uid] = ("hf_ga", None, _t.time())
                        await event.edit(
                            "👑 لینک عمومی، @یوزرنیم یا آیدی عددی گروه "
                            "را بفرست، مثل:\n`https://t.me/group` یا "
                            "`@group`\nمالک اول و بعد ادمین‌ها داخل "
                            "پیوی ربات ارسال می‌شود.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "ci" and _act == "add":
                        self._pending[_uid] = ("hf_ci", None, _t.time())
                        await event.edit(
                            "🪪 لینک عمومی، @یوزرنیم یا آیدی عددی "
                            "گروه/کانال را بفرست، مثل:\n"
                            "`https://t.me/channel` یا `@group`\n"
                            "آیدی عددی کامل و مالک (اگر تلگرام نشان "
                            "بدهد) داخل پیوی ربات ارسال می‌شود.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "gs" and _act == "add":
                        self._pending[_uid] = ("hf_gs", None, _t.time())
                        await event.edit(
                            "📊 آیدی یا یوزرنیم گروه را بفرست؛ اگر "
                            "خواستی بازه‌ی روز را هم کنارش بنویس:\n"
                            "`@group 30`",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "bk" and _act == "tgl":
                        _cur = _uf.backup_get_settings(
                            DB_PATH, _uid)["enabled"]
                        _uf.backup_set_settings(DB_PATH, _uid,
                                                enabled=not _cur)
                        _txt, _btns = self.backup_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "bk" and _act == "now":
                        _item = _uf.create_settings_backup(
                            DB_PATH, _uid, kind="manual")
                        _txt, _btns = self.backup_page(_uid)
                        await event.edit(
                            f"✅ بکاپ تنظیمات گرفته شد (#{_item['id']})."
                            "\n\n" + _txt, buttons=_btns)
                    elif _feat == "bk" and _act == "restore" \
                            and _arg.isdigit():
                        await event.edit(
                            f"⚠️ تنظیمات فعلی‌ات با بکاپ #{_arg} "
                            "جایگزین شود؟",
                            buttons=[[
                                UI.confirm("✅ تایید بازیابی",
                                           f"hf:bk:restoreok:{_arg}"),
                                UI.danger("❌ لغو", "hf:bk")]])
                    elif _feat == "bk" and _act == "restoreok" \
                            and _arg.isdigit():
                        try:
                            _summary = _uf.restore_settings_backup(
                                DB_PATH, _uid, int(_arg))
                            _msg = ("✅ تنظیمات بازیابی شد "
                                    f"({sum(_summary.values())} ردیف).")
                        except ValueError as _ve:
                            _msg = f"❌ {_ve}"
                        _txt, _btns = self.backup_page(_uid)
                        await event.edit(_msg + "\n\n" + _txt,
                                         buttons=_btns)
                    elif _feat == "of" and _act == "tgl":
                        _cur = _uf.offline_get_settings(
                            DB_PATH, _uid)["enabled"]
                        _uf.offline_set_settings(DB_PATH, _uid,
                                                 enabled=not _cur)
                        _txt, _btns = self.offline_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "of" and _act == "add":
                        self._pending[_uid] = ("hf_of", None, _t.time())
                        await event.edit(
                            "🌙 متن پاسخ آفلاین را همین‌جا بنویس و بفرست.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "kw" and _act == "edit" and _arg.isdigit():
                        self._pending[_uid] = (f"hf_kwedit:{_arg}", None,
                                               _t.time())
                        await event.edit(
                            "✏️ متن پاسخ تازه قانون را بفرست.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "of" and _act == "edit" and _arg.isdigit():
                        self._pending[_uid] = (f"hf_ofedit:{_arg}", None,
                                               _t.time())
                        await event.edit(
                            "✏️ متن تازه پاسخ آفلاین را بفرست.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "afk" and _act == "edit":
                        self._pending[_uid] = ("hf_afk", None, _t.time())
                        await event.edit(
                            "🌙 متن AFK را بفرست؛ حالت غایب روشن می‌شود.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "afk" and _act == "off":
                        from cianet import phase2 as _p2
                        _p2.clear_afk(DB_PATH, _uid)
                        _txt, _btns = self.offline_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "sec" and _act == "dur" \
                            and _arg.isdigit() and int(_arg) <= 12:
                        from cianet import phase2 as _p2
                        _p2.set_secretary_duration(
                            DB_PATH, _uid, int(_arg))
                        _txt, _btns = self.secretary_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    elif _feat == "sec" and _act in ("tgl", "welcome",
                                                     "away", "delwelcome",
                                                     "delaway"):
                        from cianet import phase2 as _p2
                        if _act in ("welcome", "away"):
                            self._pending[_uid] = (f"hf_sec_{_act}", None,
                                                   _t.time())
                            await event.edit(
                                "✏️ متن تازه را همین‌جا بنویس و بفرست.",
                                buttons=self.back_buttons("fa"))
                        else:
                            _cur = _p2.get_secretary_settings(DB_PATH, _uid)
                            _en = (not _cur["enabled"]) if _act == "tgl" \
                                else _cur["enabled"]
                            _wel = "" if _act == "delwelcome" else \
                                (_cur.get("welcome_message") or "")
                            _away = "" if _act == "delaway" else \
                                (_cur.get("default_reply") or "")
                            _p2.set_secretary_settings(
                                DB_PATH, _uid, _en, _cur["work_start"],
                                _cur["work_end"], _away,
                                welcome_message=_wel)
                            _txt, _btns = self.secretary_page(_uid)
                            await self._qedit(event, _txt, _btns)
                    elif _feat == "of" and _act == "del" and _arg.isdigit():
                        _uf.offline_delete_text(DB_PATH, _uid,
                                                text_id=int(_arg))
                        _txt, _btns = self.offline_page(_uid)
                        await self._qedit(event, _txt, _btns)
                    else:
                        await event.answer(
                            "این دکمه قدیمی شده است؛ .پنل را دوباره بزن.",
                            alert=True)

                elif data == "hp:calc":
                    _txt, _btns = self.calculator_page(event.sender_id)
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hcalc:"):
                    _txt, _btns = self.calc_press(
                        event.sender_id, data.split(":", 1)[1])
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hp:"):
                    _txt, _btns = self.feature_page(
                        event.sender_id, data.split(":", 1)[1])
                    await self._qedit(event, _txt, _btns)
                elif data.startswith("hpadd:"):
                    import time as _t
                    _key = data.split(":", 1)[1]
                    _prompt = (self._FEATURE_PAGES.get(_key) or
                               (None, None, None, None))[3]
                    self._pending[event.sender_id] = (
                        f"hp_{_key}", None, _t.time())
                    await event.edit(
                        _prompt or "مقدار را بفرست:",
                        buttons=self.back_buttons("fa"))
                elif data == "hpact:wheel":
                    # ᵛ¹ˑ⁴: جایزه چرخ روز اشتراک است (منطق مشترک core).
                    from cianet.core import spin_wheel_subscription as _spin
                    _res = _spin(event.sender_id, db_path=DB_PATH)
                    _out = (_res.get("message") or _res.get("prize") or "")
                    _txt, _btns = self.feature_page(event.sender_id, "wheel")
                    await event.edit((_out or "") + "\n\n" + _txt,
                                     buttons=_btns)
                elif data == "hclock:now":
                    # دکمه‌ی «تایم» → ساعت زنده‌ی کابل/تهران
                    await event.edit(
                        self.live_clock_text(),
                        buttons=[
                            [UI.go("🔄 به‌روزرسانی", "hclock:now")],
                            [UI.go("⬅️ تایم", "hb:fa:time")],
                        ] + self.back_buttons("fa"),
                    )
                elif data == "hcrypto:now":
                    # دکمه‌ی «کریپتو» → کارت عکس قیمت کندل‌استیک (مثل
                    # دستور/گروه) + لیست قیمت در کپشن؛ fallback متنی
                    _btns = [
                        [UI.go("🔄 به‌روزرسانی", "hcrypto:now")],
                        [UI.go("⬅️ کریپتو", "hb:fa:crypto"),
                         UI.go("🧰 ابزارها", "hb:fa:tools")],
                    ]
                    _sent = False
                    try:
                        import io as _io
                        from cianet.core import (
                            fetch_price_candles, get_coin_logo_bytes,
                            render_price_card_bytes)
                        from cianet.miniapp_api import fetch_market
                        _m = fetch_market() or {}
                        _items = (_m.get("items")
                                  if isinstance(_m, dict) else _m) or []
                        _it = next((i for i in _items
                                    if i.get("symbol") == "BTC"
                                    and i.get("price_usd")), None) or next(
                            (i for i in _items if i.get("price_usd")), None)
                        if _it:
                            _sym = str(_it.get("symbol") or "BTC")
                            _rows = [("قیمت دلار",
                                      f"${float(_it['price_usd']):,.2f}")]
                            if _it.get("price_toman"):
                                _rows.append(
                                    ("قیمت تومان",
                                     f"{float(_it['price_toman']):,.0f} تومان"))
                            if _it.get("price_afn"):
                                _rows.append(
                                    ("قیمت افغانی",
                                     f"{float(_it['price_afn']):,.0f} افغانی"))
                            if _it.get("change_24h") is not None:
                                _rows.append(
                                    ("تغییر ۲۴ ساعته",
                                     f"{float(_it['change_24h']):+.2f}%"))
                            if _it.get("high_24h"):
                                _rows.append(("سقف ۲۴ ساعته",
                                              str(_it["high_24h"])))
                            if _it.get("low_24h"):
                                _rows.append(("کف ۲۴ ساعته",
                                              str(_it["low_24h"])))
                            if _it.get("volume_24h"):
                                _v = float(_it["volume_24h"])
                                _rows.append(
                                    ("حجم معاملات",
                                     f"${_v/1e9:.2f}B" if _v >= 1e9 else
                                     f"${_v/1e6:.1f}M" if _v >= 1e6
                                     else f"${_v:,.0f}"))
                            _logo = await asyncio.wait_for(
                                get_coin_logo_bytes(_sym), timeout=10)
                            _candles = await asyncio.wait_for(
                                fetch_price_candles(_sym), timeout=10)
                            _card = render_price_card_bytes(
                                _sym, _rows, _logo, candles=_candles)
                            if _card:
                                _bio = _io.BytesIO(_card)
                                _bio.name = f"{_sym.lower()}-price.png"
                                from cianet.miniapp_api import (
                                    markdown_to_blockquote_html as _bq)
                                await event.respond(
                                    _bq(self.live_crypto_text(),
                                        expandable=False),
                                    file=_bio, buttons=_btns,
                                    parse_mode="html")
                                _sent = True
                    except Exception:
                        _sent = False
                    if not _sent:
                        from cianet.miniapp_api import (
                            markdown_to_blockquote_html as _bq)
                        await event.edit(
                            _bq(self.live_crypto_text(), expandable=False),
                            buttons=_btns, parse_mode="html")
                elif data.startswith("hb:"):
                    _, lang, key = data.split(":", 2)
                    topics = HELPER_TOPICS_FA if lang == "fa" else HELPER_TOPICS_EN
                    if key == "tools":
                        # «ابزارها» به‌جای متن کوتاه، هاب همه‌ی قابلیت‌هاست
                        await event.edit(self.tools_hub_text(lang),
                                         buttons=self.tools_hub_buttons(lang))
                    elif key == "tools_all":
                        # کالبک قدیمی «راهنمای کامل» — دیگر متن کامل
                        # یک‌جا فرستاده نمی‌شود؛ فهرست بخش‌های راهنما
                        # باز می‌شود و هر بخش جدا دیده می‌شود.
                        await event.edit(self.help_index_text(lang),
                                         buttons=self.help_index_buttons(lang))
                    elif key == "time":
                        # «تایم» → متن راهنما + دکمه‌ی ساعت زنده
                        entry = topics.get(key)
                        if entry:
                            await event.edit(
                                entry[1],
                                buttons=[
                                    [UI.go("🕐 ساعت الان", "hclock:now")],
                                        ] + self.back_buttons(lang),
                            )
                    elif key == "crypto":
                        # «کریپتو» فقط داخل ابزارهاست: متن راهنما +
                        # دکمه‌ی قیمت زنده؛ بازگشت به ابزارها.
                        entry = topics.get(key)
                        if entry:
                            await event.edit(
                                entry[1],
                                buttons=[
                                    [UI.go("💰 قیمت الان", "hcrypto:now")],
                                    [UI.go("⬅️ ابزارها"
                                           if lang == "fa"
                                           else "⬅️ Tools",
                                           f"hb:{lang}:tools"),
                                     UI.danger("بستن پنل"
                                               if lang == "fa"
                                               else "Close panel",
                                               "hclose")],
                                ],
                            )
                    else:
                        entry = topics.get(key)
                        if entry:
                            await event.edit(entry[1], buttons=self.back_buttons(lang))
                        else:
                            await event.answer(
                                "این دکمه قدیمی شده است؛ .پنل را دوباره بزن.",
                                alert=True)
                else:
                    # دکمه‌ی قدیمی/ناشناخته نباید بی‌صدا بمیرد
                    # (باگ زنده: «بعضی دکمه‌های ربات کار نمیده»).
                    print(f"⚠️ [helper] دکمه‌ی بدون هندلر: {data!r}")
                    await event.answer(
                        "این دکمه قدیمی شده است؛ .پنل را دوباره بزن.",
                        alert=True)
            except Exception as e:
                # MessageNotModified و امثالش نباید ربات را بشکنند،
                # ولی خطای واقعی هم نباید بی‌صدا بلعیده شود — کاربر
                # باید بفهمد دکمه چرا کار نکرد.
                print(f"⚠️ [helper] دکمه: {type(e).__name__}: {e}")
                if type(e).__name__ == "MessageNotModifiedError":
                    try:
                        await event.answer("همین صفحه باز است.")
                    except Exception:
                        pass
                elif type(e).__name__ in (
                        "MessageIdInvalidError", "ReplyMarkupInvalidError",
                        "MessageEmptyError", "MediaCaptionTooLongError"):
                    # ویرایش پیام عکس‌دار/قدیمی نشد؛ صفحه را به‌صورت
                    # پیام تازه بفرست تا دکمه بی‌اثر دیده نشود.
                    try:
                        await event.respond(
                            "پنل را دوباره باز کردم؛ از دکمه‌های زیر ادامه بده.",
                            buttons=self._own_buttons(
                                self.home_buttons(
                                    self._ui_lang(event.sender_id)),
                                event.sender_id))
                    except Exception:
                        try:
                            await event.answer(
                                "این دکمه قدیمی شده است؛ .پنل را دوباره بزن.",
                                alert=True)
                        except Exception:
                            pass
                else:
                    try:
                        await event.answer(
                            "❌ خطا در پردازش این دکمه؛ دوباره امتحان کن.",
                            alert=True)
                    except Exception:
                        pass
            finally:
                try:
                    await event.answer()
                except Exception:
                    pass

        @self.client.on(events.InlineQuery)
        async def _h_inline(event):
            # نتیجه همیشه خودِ پنلِ آماده است — یک ضربه، بدون مرحله‌ی اضافه.
            # قانون سخت (2026-12-18): نتیجه‌ی بدون دکمه هرگز answer
            # نمی‌شود؛ اول دکمه‌های نتیجه شمرده می‌شوند، اگر نبود
            # نتیجه‌ی متنی دکمه‌دار می‌رود و اگر آن هم نشد، هیچ جوابی
            # نمی‌رود تا سلف دوباره تلاش کند و در نهایت پنل را مستقیم
            # از همین ربات با دکمه بفرستد.
            import time as _time
            _t0 = _time.monotonic()
            norm = _helper_normalize(event.text or "")
            lang = self._ui_lang(event.sender_id)  # زبان مشترک با مینی‌اپ
            # .راهنما = فهرست بخش‌های راهنما؛ .پنل = خود پنل، بدون راهنما
            _want_help = norm in ("راهنما", "help")
            _sender = getattr(event, "sender", None)
            _name, _uid = self._sender_identity(
                _sender, getattr(event, "sender_id", None))
            try:
                if _want_help:
                    _btns = self._own_buttons(
                        self.help_index_buttons(lang), _uid)
                    if self._count_buttons(_btns) < 2:
                        _btns = self._emergency_buttons(lang, _uid)
                    result = await event.builder.article(
                        title="📖 راهنمای CiaNet Self",
                        description="راهنمای بخش‌بندی‌شده",
                        text=self.help_index_text(lang),
                        buttons=_btns,
                    )
                    if not self._ensure_result_buttons(result, _btns):
                        raise RuntimeError(
                            "نتیجه اینلاین راهنما بدون دکمه بود")
                else:
                    # پنل یک پیام واحد است: کارت پروفایل چسبیده به
                    # کپشن نام/آیدی و دکمه‌های زیر همان عکس. سقف ۱۰
                    # ثانیه: اگر ساخت/آپلود کارت کند شد، به‌جای ردشدن
                    # از مهلت جواب اینلاین تلگرام، نتیجه‌ی متنی
                    # دکمه‌دار پایین فرستاده می‌شود.
                    result = await asyncio.wait_for(
                        self._panel_photo_result(event, lang),
                        timeout=10)
                    if self._result_button_count(result) < 2:
                        raise RuntimeError(
                            "نتیجه اینلاین پنل بدون دکمه بود")
                await event.answer(
                    [result], cache_time=0, private=True)
                print(f"✅ [helper] inline {'help' if _want_help else 'panel'}"
                      f" buttons={self._result_button_count(result)}"
                      f" {(_time.monotonic() - _t0) * 1000:.0f}ms"
                      f" inst={id(self) % 100000}")
            except Exception as e:
                print(f"⚠️ [helper] inline: {type(e).__name__}: {e}"
                      f" {(_time.monotonic() - _t0) * 1000:.0f}ms"
                      f" inst={id(self) % 100000}")
                try:
                    if _want_help:
                        _text = self.help_index_text(lang)
                        _btns = self._own_buttons(
                            self.help_index_buttons(lang), _uid)
                        _parse = None
                    else:
                        _cap, _btns = self._panel_caption_buttons(
                            lang, _name, _uid)
                        _text = self._caption_html(_cap)
                        _parse = "html"
                    if self._count_buttons(_btns) < 2:
                        _btns = self._emergency_buttons(lang, _uid)
                    _kw = {"parse_mode": _parse} if _parse else {}
                    _fb = await event.builder.article(
                        title="CiaNet Self",
                        description="پنل مدیریت",
                        text=_text,
                        buttons=_btns, **_kw)
                    if not self._ensure_result_buttons(_fb, _btns):
                        # بدون دکمه answer نمی‌کنیم؛ سلف retry و بعد
                        # ارسال مستقیم دکمه‌دار را انجام می‌دهد.
                        print("⛔ [helper] inline fallback هم بدون دکمه"
                              " بود — جواب اینلاین فرستاده نشد")
                        return
                    await event.answer([_fb], cache_time=0, private=True)
                    print(f"✅ [helper] inline fallback buttons="
                          f"{self._result_button_count(_fb)}")
                except Exception as _e2:
                    print(f"⚠️ [helper] inline fallback: "
                          f"{type(_e2).__name__}: {_e2}")


