"""HelperBot — ربات راهنما.

این فایل به‌صورت مکانیکی از main.py تک‌فایلی تفکیک شده است (v2.16.0).
بدنه‌ی کلاس‌ها بایت‌به‌بایت همان main.py است؛ فقط هدرِ import تولید شده.
"""

# stdlib / third-party — همان importهای اصلی main.py
from telethon import TelegramClient
import asyncio
from telethon import events
import os
from datetime import datetime
from zoneinfo import ZoneInfo

# آدرس مینی‌اپ — همان دامنه‌ی ثابت پروژه؛ اگر PANEL_URL ست شده باشد
# از آن خوانده می‌شود (مثل بقیه‌ی جاهای کد). هیچ توکنی اینجا نیست.
_MINIAPP_BASE = (os.environ.get("PANEL_URL", "").strip().rstrip("/")
                 or "https://cianet-self.duckdns.org")
MINIAPP_URL = _MINIAPP_BASE + "/miniapp/"

# هسته‌ی مشترک — ثابت‌ها/توابع مشترک
from cianet.core import (
    BUILD_VERSION,
    DB_PATH,
    HELPER_BOT_TOKEN,
    HELPER_HOME_EN,
    HELPER_HOME_FA,
    HELPER_ORDER,
    HELPER_SESSION_NAME,
    HELPER_TOPICS_EN,
    HELPER_TOPICS_FA,
    SESSIONS_DIR,
    _first_account_creds,
    _helper_is_trigger,
    _helper_normalize,
    load_config,
)

# کلاس‌های هم‌خانواده / توابعِ جابه‌جا‌شده
from cianet.bots.ui import UI


class HelperBot:
    """
    رباتِ راهنمای دستورات — مستقل از پنل، با توکنِ خودش.

    محتوای آموزشی + چند تنظیم مشترک کاربر (قالب پیام، حضور، ضد حذف،
    صف کپی محتوا، متن‌های پاسخ) را با همان DB مشترک مینی‌اپ/سلف
    مدیریت می‌کند؛ همیشه فقط برای خودِ فرستنده (event.sender_id) و
    بدون دسترسی به توکن‌ها/سشن‌ها/رمزها.
    """

    def __init__(self):
        self.client = None
        self._pending = {}  # user_id -> (kind, value, ts)

    @staticmethod
    def home_text(lang: str) -> str:
        # نسخه پایین پنل نوشته می‌شود تا بعد از نصب معلوم باشد کدِ
        # جدید (𝒗₁.₁) در حال اجراست، نه نسخه‌ی قدیمی.
        base = HELPER_HOME_FA if lang == "fa" else HELPER_HOME_EN
        return f"{base}\n{BUILD_VERSION}"

    @staticmethod
    def home_buttons(lang: str) -> list:
        topics = HELPER_TOPICS_FA if lang == "fa" else HELPER_TOPICS_EN
        items = [UI.go(topics[k][0], f"hb:{lang}:{k}") for k in HELPER_ORDER]
        rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        # v2 Mini App (UPGRADE_PLAN §1): مینی‌اپ باید داخل خودِ ربات
        # باشد، نه فقط پنل وب. دکمه‌ی URL به /miniapp روی همان دامنه؛
        # ورودی اصلیِ مینی‌اپ دکمه‌ی منوی BotFather است (V2-README.md).
        rows.append([UI.url("🌐 مینی‌اپ", MINIAPP_URL)])
        # §32: دکمه‌ی پنل قالب پیام — همان state سراسری مینی‌اپ/دستور
        rows.append([UI.go("🎨 قالب پیام" if lang == "fa"
                           else "🎨 Message format", "hfmt:" + lang)])
        rows.append([UI.go("📥 کپی محتوا", "hcopy"),
                     UI.go("🕵️ ضد حذف و ادیت", "htracker")])
        rows.append([UI.go("👁 همیشه آنلاین/آفلاین", "hpresence"),
                     UI.go("📝 متن پاسخ دشمن/دوست", "hrt:enemy")])
        rows.append([UI.go("🗑 حذف پیام‌هام", "hdelmy"),
                     UI.go("🌐 ترجمه خودکار", "htranslate")])
        # شش قابلیت تازه — همان state مشترک مینی‌اپ/دستور نقطه‌دار
        rows.append([UI.go("💬 پاسخ کلمه‌ای", "hf:kw"),
                     UI.go("⏰ پیام زمان‌بندی", "hf:sc")])
        rows.append([UI.go("📸 ذخیره استوری", "hf:st"),
                     UI.go("📊 آمار گروه", "hf:gs")])
        rows.append([UI.go("💾 بکاپ تنظیمات", "hf:bk"),
                     UI.go("🌙 پاسخ آفلاین", "hf:of")])
        rows.append([
            UI.confirm("English" if lang == "fa" else "فارسی",
                       f"hl:{'en' if lang == 'fa' else 'fa'}"),
            UI.danger("بستن" if lang == "fa" else "Close", "hclose"),
        ])
        return rows

    @staticmethod
    def back_buttons(lang: str) -> list:
        return [[UI.go("⬅️ بازگشت" if lang == "fa" else "⬅️ Back", f"hh:{lang}")]]

    # ── هاب ابزارها — همه‌ی قابلیت‌ها داخل دکمه‌ی «ابزارها» ──────
    # منبع حقیقت همان cianet/help_text.py است (FEATURES) تا با اضافه
    # شدن قابلیت جدید، این هاب هم خودکار به‌روز شود.
    @staticmethod
    def _tool_categories():
        from cianet.help_text import FEATURES
        cats = []
        for f in FEATURES:
            c = f.get("category") or "دیگر"
            if c not in cats:
                cats.append(c)
        return cats

    @staticmethod
    def tools_hub_buttons(lang: str) -> list:
        cats = HelperBot._tool_categories()
        items = [UI.go(c, f"hcat:{lang}:{i}") for i, c in enumerate(cats)]
        rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        from cianet.help_text import FEATURES as _F
        _n = str(len(_F)).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        rows.append([UI.go(f"📖 راهنمای کامل ({_n} قابلیت)",
                           f"hb:{lang}:tools_all")])
        rows.extend(HelperBot.back_buttons(lang))
        return rows

    @staticmethod
    def tools_hub_text(lang: str) -> str:
        from cianet.help_text import FEATURES
        n = len(FEATURES)
        fa_n = str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        if lang == "fa":
            return (f"🧰 **ابزارها — همه‌ی قابلیت‌ها ({fa_n} مورد)**\n\n"
                    "هر قابلیت هم با دکمه و هم با دستور نقطه‌دار کار "
                    "می‌کند. یک دسته را بزن تا دستورهایش را ببینی 👇")
        return (f"🧰 **Tools — all features ({n})**\n\n"
                "Every feature works both via button and via dot "
                "command. Pick a category 👇")

    @staticmethod
    def category_text(lang: str, idx: int) -> str:
        """متن یک دسته از قابلیت‌ها: عنوان + دستور نقطه‌دار + مثال."""
        from cianet.help_text import FEATURES
        cats = HelperBot._tool_categories()
        if idx < 0 or idx >= len(cats):
            return ""
        cat = cats[idx]
        items = [f for f in FEATURES if (f.get("category") or "دیگر") == cat]
        head = (f"🧰 **{cat}** — {len(items)} قابلیت\n\n" if lang == "fa"
                else f"🧰 **{cat}** — {len(items)} features\n\n")
        lines = [head]
        for f in items:
            cmd = f.get("dot_command") or "—"
            ex = f.get("example") or ""
            lines.append(f"• **{f['title_fa']}**\n  دستور: `{cmd}`"
                         + (f"\n  مثال: {ex}" if ex and ex != cmd else ""))
        text = "\n".join(lines)
        if len(text) > 3900:
            text = text[:3900] + "\n…"
        return text

    @staticmethod
    def category_buttons(lang: str) -> list:
        return [[UI.go("⬅️ ابزارها" if lang == "fa" else "⬅️ Tools",
                       f"htools:{lang}")]] + HelperBot.back_buttons(lang)

    # ── قالب پیام سراسری (§32) — دکمه‌ی پنل ─────────────────────
    @staticmethod
    def format_page(user_id, lang: str):
        from cianet import miniapp_api as _api
        mode = _api.get_format_mode(DB_PATH, user_id)
        cur = _api.FORMAT_MODE_FA.get(mode, mode) if mode else "خاموش (عادی)"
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
            on = mode == m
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
    def tracker_page(user_id):
        from cianet import miniapp_api as _api
        enabled = bool(_api.get_tracker_enabled(DB_PATH, user_id))
        log = _api.list_tracker_log(DB_PATH, user_id, limit=5)
        lines = ["🕵️ **ضد حذف و ادیت پیوی**\n",
                 f"وضعیت: **{'🟢 روشن' if enabled else '⚪ خاموش'}**",
                 "وقتی طرف مقابل در پیوی پیامش را حذف یا ادیت کند، "
                 "نسخه قبلی در لاگ مینی‌اپ و پیوی ربات می‌آید.",
                 "دستور: `.ردیاب روشن` / `.ردیاب خاموش`"]
        if log:
            lines.append("\n**آخرین لاگ‌ها:**")
            for it in log:
                head = "🗑 حذف" if it["kind"] == "deleted" else "✏️ ادیت"
                lines.append(f"• {head} — {it.get('sender_name') or ''}: "
                             f"{(it.get('old_text') or '')[:120]}")
        label = "⚪ خاموش کن" if enabled else "🟢 روشن کن"
        rows = [[UI.toggle(label, enabled, "htrackerset")],
                [UI.url("🌐 لاگ کامل در مینی‌اپ", MINIAPP_URL)]]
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
        rows.append([UI.url("🌐 همه زبان‌ها در مینی‌اپ", MINIAPP_URL)])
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
        lines.append(f"\nدستور: `.متن {kind_fa} افزودن متن` · `.متن {kind_fa} حذف 1`")
        rows = [[UI.go("🛡️ متن‌های دشمن", "hrt:enemy"),
                 UI.go("👥 متن‌های دوست", "hrt:friend")],
                [UI.confirm(f"➕ افزودن متن {kind_fa}", f"hrtadd:{kind}")]]
        for i, it in enumerate(items[:10], 1):
            rows.append([UI.danger(f"🗑 حذف {i}", f"hrtdel:{kind}:{it['id']}")])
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
        lines = ["📸 **ذخیره استوری و عکس پروفایل**\n",
                 "یوزرنیم یا آیدی عددی کاربر را بفرست؛ استوری‌ها و "
                 "عکس‌های پروفایلش (فقط آن‌هایی که اکانت خودت می‌بیند) "
                 "ذخیره و به پیوی رباتت می‌آید و در مینی‌اپ هم هست."]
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
        lines.append("\nدستور: `.ذخیره استوری @user` · "
                     "`.ذخیره عکس پروفایل @user`")
        rows = [[UI.confirm("📸 ذخیره از کاربر", "hf:st:add")],
                [UI.url("🌐 دیدن فایل‌ها در مینی‌اپ", MINIAPP_URL)]]
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    @staticmethod
    def gstats_page(user_id):
        from cianet import user_features as _uf
        items = _uf.gstats_list(DB_PATH, user_id, limit=5)
        st = {"pending": "⏳ در صف", "running": "🔄 در حال شمردن",
              "done": "✅ انجام شد", "failed": "❌ ناموفق"}
        lines = ["📊 **آمار گروه و اعضای فعال**\n",
                 "آیدی یا یوزرنیم گروه را بفرست (اگر خواستی بازه‌ی روز "
                 "را هم کنارش بنویس، پیش‌فرض ۷ روز)."]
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
                 "نداشته باشی، به پیوی‌ها پاسخ می‌رود؛ هر نفر حداکثر "
                 f"یکی در هر {s['cooldown_hours']:g} ساعت. به ربات‌ها "
                 "و دستورها جواب نمی‌دهد."]
        if texts:
            for i, t in enumerate(texts, 1):
                lines.append(f"{i}. {t['text']}")
        else:
            lines.append("متنی نیست — پیام AFK یا متن پیش‌فرض می‌رود.")
        lines.append("\nدستور: `.پاسخ آفلاین روشن` · "
                     "`.پاسخ آفلاین افزودن متن` · `.پاسخ آفلاین فاصله 6`")
        rows = [[UI.toggle(
            "🟢 پاسخ آفلاین — روشن" if s["enabled"]
            else "⚪ پاسخ آفلاین — خاموش", s["enabled"], "hf:of:tgl")],
            [UI.confirm("➕ افزودن متن", "hf:of:add")]]
        for i, t in enumerate(texts[:10], 1):
            rows.append([UI.danger(f"🗑 حذف متن {i}",
                                   f"hf:of:del:{t['id']}")])
        rows.extend(HelperBot.back_buttons("fa"))
        return "\n".join(lines), rows

    # ── ساعت زنده — دکمه‌ی «تایم» واقعاً ساعت را نشان می‌دهد ─────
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
            items = fetch_market() or []
        except Exception:
            items = []
        if not items:
            return ("💰 **قیمت لحظه‌ای**\n\n"
                    "الان قیمت گرفته نشد — کمی بعد دوباره بزن.\n\n"
                    "دستور نقطه‌دار: `.تتر` ، `.بیت کوین` ، `.طلا`")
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
        me = await self.client.get_me()
        print(f"🤖 ربات راهنما بالا آمد: @{getattr(me, 'username', '?')}")
        return self.client

    def _register(self):
        @self.client.on(events.NewMessage(pattern=r"^/start"))
        async def _h_start(event):
            # v2.23.9 (AUDIT-47 51-d#6): فقط چتِ خصوصی — اگر ربات به گروهی
            # اضافه شود، هر عضو با /start پنلِ کامل را در گروه نمی‌گیرد.
            if not getattr(event, "is_private", False):
                return
            name = ""
            try:
                s = await event.get_sender()
                name = getattr(s, "first_name", "") or ""
            except Exception:
                pass
            await event.respond(
                f"👋 سلام {name}\n\n🛟 **CiaNet Self Support**\n"
                f"مرکز راهنمایی و پشتیبانی CiaNet Self هستم.\n"
                f"هر بخش را که بزنی، دستورهایش را برایت می‌نویسم 👇",
                buttons=self.home_buttons("fa"),
            )

        @self.client.on(events.NewMessage)
        async def _h_msg(event):
            if (event.raw_text or "").startswith("/start"):
                return
            # v2.23.9 (AUDIT-47 51-d#6): فقط چتِ خصوصی — trigger تک‌کاراکتریِ «h»
            # از HELPER_TRIGGERS هم حذف شد (در گروه، هر «h» پنلِ کامل می‌شد).
            if not getattr(event, "is_private", False):
                return
            text = (event.raw_text or "").strip()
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
                        elif _kind == "hf_st":
                            _target = text.split()[0]
                            _uf.story_enqueue(DB_PATH, event.sender_id,
                                              _target, "both")
                            _txt, _btns = self.story_page(event.sender_id)
                            await event.respond(
                                "✅ درخواست ذخیره ثبت شد؛ سلف خودت "
                                "فایل‌ها را به پیوی ربات می‌فرستد.\n\n"
                                + _txt, buttons=_btns)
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
            if _helper_is_trigger(_helper_normalize(event.raw_text or "")):
                await event.respond(self.home_text("fa"),
                                    buttons=self.home_buttons("fa"))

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
            try:
                if data == "hclose":
                    await event.edit("✅ بسته شد. برای باز کردن دوباره: /start")
                elif data.startswith("hl:") or data.startswith("hh:"):
                    lang = data.split(":", 1)[1]
                    await event.edit(self.home_text(lang),
                                     buttons=self.home_buttons(lang))
                elif data.startswith("htools:"):
                    # هاب ابزارها — همه‌ی قابلیت‌ها داخل «ابزارها»
                    lang = data.split(":", 1)[1]
                    await event.edit(self.tools_hub_text(lang),
                                     buttons=self.tools_hub_buttons(lang))
                elif data.startswith("hcat:"):
                    # یک دسته از قابلیت‌ها: عنوان + دستور نقطه‌دار + مثال
                    _, lang, idx = data.split(":", 2)
                    text = self.category_text(lang, int(idx))
                    if text:
                        await event.edit(text,
                                         buttons=self.category_buttons(lang))
                elif data.startswith("hfmt:"):
                    lang = data.split(":", 1)[1]
                    _txt, _btns = self.format_page(event.sender_id, lang)
                    await event.edit(_txt, buttons=_btns)
                elif data.startswith("hfmtset:"):
                    from cianet import miniapp_api as _api
                    _parts = data.split(":")
                    if len(_parts) >= 3:
                        _lang, _want = _parts[1], _parts[2]
                    else:  # کالبک قدیمی hfmtset:<mode>
                        _lang, _want = "fa", _parts[1]
                    if _want == "off":
                        _new_mode = _api.set_format_mode(
                            DB_PATH, event.sender_id, None)
                    else:
                        # دکمه‌ی هر قالب toggle است: روشن -> خاموش،
                        # خاموش -> روشن (و قالب قبلی خاموش می‌شود).
                        _new_mode = _api.toggle_format_mode(
                            DB_PATH, event.sender_id, _want)
                    _txt, _btns = self.format_page(event.sender_id, _lang)
                    await event.edit(_txt, buttons=_btns)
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
                    await event.edit(_txt, buttons=_btns)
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
                    await event.edit(_txt, buttons=_btns)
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
                elif data == "htracker":
                    _txt, _btns = self.tracker_page(event.sender_id)
                    await event.edit(_txt, buttons=_btns)
                elif data == "htrackerset":
                    from cianet import miniapp_api as _api
                    _cur = bool(_api.get_tracker_enabled(
                        DB_PATH, event.sender_id))
                    _api.set_tracker_enabled(
                        DB_PATH, event.sender_id, not _cur)
                    _txt, _btns = self.tracker_page(event.sender_id)
                    await event.edit(_txt, buttons=_btns)
                elif data == "hpresence":
                    _txt, _btns = self.presence_page(event.sender_id)
                    await event.edit(_txt, buttons=_btns)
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
                    await event.edit(_txt, buttons=_btns)
                elif data == "htranslate":
                    _txt, _btns = self.translate_page(event.sender_id)
                    await event.edit(_txt, buttons=_btns)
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
                    await event.edit(_txt, buttons=_btns)
                elif data.startswith("hrt:"):
                    _kind = data.split(":", 1)[1]
                    if _kind in ("enemy", "friend"):
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _kind)
                        await event.edit(_txt, buttons=_btns)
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
                elif data.startswith("hrtdel:"):
                    from cianet import miniapp_api as _api
                    _parts = data.split(":")
                    if len(_parts) == 3 and _parts[1] in ("enemy", "friend"):
                        _api.delete_reply_text(
                            DB_PATH, event.sender_id, _parts[1],
                            text_id=int(_parts[2]))
                        _txt, _btns = self.reply_texts_page(
                            event.sender_id, _parts[1])
                        await event.edit(_txt, buttons=_btns)
                elif data.startswith("hf:"):
                    # شش قابلیت تازه — صفحه‌ها و عمل‌های پنل
                    from cianet import user_features as _uf
                    import time as _t
                    _uid = event.sender_id
                    _pages = {"kw": self.kw_reply_page,
                              "sc": self.scheduled_page,
                              "st": self.story_page,
                              "gs": self.gstats_page,
                              "bk": self.backup_page,
                              "of": self.offline_page}
                    _parts = data.split(":")
                    _feat = _parts[1] if len(_parts) > 1 else ""
                    _act = _parts[2] if len(_parts) > 2 else ""
                    _arg = _parts[3] if len(_parts) > 3 else ""
                    if _feat in _pages and not _act:
                        _txt, _btns = _pages[_feat](_uid)
                        await event.edit(_txt, buttons=_btns)
                    elif _feat == "kw" and _act == "tgl":
                        _cur = _uf.kw_get_settings(DB_PATH, _uid)["enabled"]
                        _uf.kw_set_enabled(DB_PATH, _uid, not _cur)
                        _txt, _btns = self.kw_reply_page(_uid)
                        await event.edit(_txt, buttons=_btns)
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
                        await event.edit(_txt, buttons=_btns)
                    elif _feat == "kw" and _act == "act" and _arg.isdigit():
                        _rules = {r["id"]: r for r in
                                  _uf.kw_list_rules(DB_PATH, _uid)}
                        _rule = _rules.get(int(_arg))
                        if _rule:
                            _uf.kw_set_rule_active(
                                DB_PATH, _uid, int(_arg),
                                not _rule["is_active"])
                        _txt, _btns = self.kw_reply_page(_uid)
                        await event.edit(_txt, buttons=_btns)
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
                        await event.edit(_txt, buttons=_btns)
                    elif _feat == "st" and _act == "add":
                        self._pending[_uid] = ("hf_st", None, _t.time())
                        await event.edit(
                            "📸 یوزرنیم یا آیدی عددی کاربر را بفرست، "
                            "مثل `@user`.\nفقط استوری و عکس پروفایلی "
                            "ذخیره می‌شود که اکانت خودت می‌بیند.",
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
                        await event.edit(_txt, buttons=_btns)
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
                        await event.edit(_txt, buttons=_btns)
                    elif _feat == "of" and _act == "add":
                        self._pending[_uid] = ("hf_of", None, _t.time())
                        await event.edit(
                            "🌙 متن پاسخ آفلاین را همین‌جا بنویس و بفرست.",
                            buttons=self.back_buttons("fa"))
                    elif _feat == "of" and _act == "del" and _arg.isdigit():
                        _uf.offline_delete_text(DB_PATH, _uid,
                                                text_id=int(_arg))
                        _txt, _btns = self.offline_page(_uid)
                        await event.edit(_txt, buttons=_btns)
                elif data == "hclock:now":
                    # دکمه‌ی «تایم» → ساعت زنده‌ی کابل/تهران
                    await event.edit(
                        self.live_clock_text(),
                        buttons=[
                            [UI.go("🔄 به‌روزرسانی", "hclock:now")],
                            [UI.url("🌐 ساعت در مینی‌اپ", MINIAPP_URL)],
                            [UI.go("⬅️ تایم", "hb:fa:time")],
                        ] + self.back_buttons("fa"),
                    )
                elif data == "hcrypto:now":
                    # دکمه‌ی «کریپتو» → قیمت زنده
                    await event.edit(
                        self.live_crypto_text(),
                        buttons=[
                            [UI.go("🔄 به‌روزرسانی", "hcrypto:now")],
                            [UI.go("⬅️ کریپتو", "hb:fa:crypto")],
                        ] + self.back_buttons("fa"),
                    )
                elif data.startswith("hb:"):
                    _, lang, key = data.split(":", 2)
                    topics = HELPER_TOPICS_FA if lang == "fa" else HELPER_TOPICS_EN
                    if key == "tools":
                        # «ابزارها» به‌جای متن کوتاه، هاب همه‌ی قابلیت‌هاست
                        await event.edit(self.tools_hub_text(lang),
                                         buttons=self.tools_hub_buttons(lang))
                    elif key == "tools_all":
                        # راهنمای کامل، تکه‌تکه به‌عنوان پیام جدید
                        from cianet.help_text import build_help_text
                        full = build_help_text()
                        await event.edit("📖 راهنمای کامل فرستاده شد 👇",
                                         buttons=self.tools_hub_buttons(lang))
                        for _i in range(0, len(full), 4000):
                            await event.respond(full[_i:_i + 4000])
                    elif key == "time":
                        # «تایم» → متن راهنما + دکمه‌های عمل (ساعت زنده، مینی‌اپ)
                        entry = topics.get(key)
                        if entry:
                            await event.edit(
                                entry[1],
                                buttons=[
                                    [UI.go("🕐 ساعت الان", "hclock:now")],
                                    [UI.url("🌐 ساعت در مینی‌اپ", MINIAPP_URL)],
                                ] + self.back_buttons(lang),
                            )
                    elif key == "crypto":
                        # «کریپتو» → متن راهنما + دکمه‌ی قیمت زنده
                        entry = topics.get(key)
                        if entry:
                            await event.edit(
                                entry[1],
                                buttons=[
                                    [UI.go("💰 قیمت الان", "hcrypto:now")],
                                ] + self.back_buttons(lang),
                            )
                    else:
                        entry = topics.get(key)
                        if entry:
                            await event.edit(entry[1], buttons=self.back_buttons(lang))
            except Exception as e:
                # MessageNotModified و امثالش نباید ربات را بشکنند
                print(f"⚠️ [helper] دکمه: {type(e).__name__}")
            finally:
                try:
                    await event.answer()
                except Exception:
                    pass

        @self.client.on(events.InlineQuery)
        async def _h_inline(event):
            # نتیجه همیشه خودِ پنلِ آماده است — یک ضربه، بدون مرحله‌ی اضافه.
            norm = _helper_normalize(event.text or "")
            lang = "en" if norm in ("en", "english") else "fa"
            try:
                await event.answer([
                    event.builder.article(
                        title="🛟 CiaNet Self Support" if lang == "fa" else "🛟 CiaNet Self Support",
                        description="مرکز راهنمایی CiaNet Self" if lang == "fa" else "CiaNet Self help center",
                        text=self.home_text(lang),
                        buttons=self.home_buttons(lang),
                    )
                ], cache_time=0)
            except Exception as e:
                print(f"⚠️ [helper] inline: {type(e).__name__}")


