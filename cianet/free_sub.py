"""کانفینگ ساب رایگان — لینک‌های اشتراک (subscription) رایگان.

دو لینک پیش‌فرض را مالک داده است (2026-12-15) تا برای همه کاربران
منتشر شود؛ ادمین می‌تواند از پنل ادمین مینی‌اپ عوضشان کند و مقدار
تازه در جدول ``settings`` همان دیتابیس ساس ذخیره می‌شود — بدون تغییر
سورس. هر سه سطح (مینی‌اپ، دکمه پنل ربات، دستور ``.کانفینگ``) از همین
ماژول می‌خوانند تا یک وضعیت مشترک داشته باشند.
"""
import html
import re
import sqlite3

SETTING_KEY_1 = "free_sub_link_1"
SETTING_KEY_2 = "free_sub_link_2"

DEFAULT_FREE_SUB_LINKS = (
    "https://quorteam.vspboost.ru/get/aa669b8b-09f8-4e28-b78f-fa410d95de82",
    "https://raw.githubusercontent.com/hamedp-71/Sub_Checker_Creator/"
    "refs/heads/main/final.txt",
)

FREE_SUB_TITLES = ("ساب اول", "ساب دوم")
FREE_SUB_APPS = "Hiddify · V2Box"
# برنامه‌های سازگار: لوگوی رسمی هر برنامه در مینی‌اپ نشان داده می‌شود و
# ضربه روی کارت، صفحه دانلود همان برنامه در گوگل‌پلی را باز می‌کند.
# دانلود رسمی هر برنامه به تفکیک پلتفرم (بررسی 2026-12-15):
# Hiddify: گوگل‌پلی + اپ‌استور (id6596777532) + ویندوز از ریلیز رسمی گیت‌هاب.
# V2Box: گوگل‌پلی + اپ‌استور (id6446814690)؛ نسخه رسمی ویندوز ندارد و
# لینک ویندوز برایش ساخته نمی‌شود.
FREE_SUB_COMPAT_APPS = [
    {"name": "Hiddify", "package": "app.hiddify.com",
     "play_url": "https://play.google.com/store/apps/details?id=app.hiddify.com",
     "icon": "/miniapp/assets/apps/hiddify.png",
     "downloads": [
         {"platform": "android", "label": "اندروید",
          "url": "https://play.google.com/store/apps/details?id=app.hiddify.com"},
         {"platform": "ios", "label": "آیفون",
          "url": "https://apps.apple.com/app/hiddify-proxy-vpn/id6596777532"},
         {"platform": "windows", "label": "ویندوز",
          "url": "https://github.com/hiddify/hiddify-app/releases/latest/"
                 "download/Hiddify-Windows-Setup-x64.exe"},
     ]},
    {"name": "V2Box", "package": "dev.hexasoftware.v2box",
     "play_url": "https://play.google.com/store/apps/details?id=dev.hexasoftware.v2box",
     "icon": "/miniapp/assets/apps/v2box.png",
     "downloads": [
         {"platform": "android", "label": "اندروید",
          "url": "https://play.google.com/store/apps/details?id=dev.hexasoftware.v2box"},
         {"platform": "ios", "label": "آیفون",
          "url": "https://apps.apple.com/app/v2box-v2ray-client/id6446814690"},
     ]},
]

_URL_RE = re.compile(r"^https?://[^\s<>\"']+$")


def validate_free_sub_link(link) -> str:
    """لینک ساب باید URL کامل http/https باشد؛ وگرنه ValueError."""
    link = str(link or "").strip()
    if not link:
        raise ValueError("لینک ساب خالی است")
    if len(link) > 2000 or not _URL_RE.match(link):
        raise ValueError("لینک ساب معتبر نیست؛ لینک کامل با https:// بفرست")
    return link


def _connect(db_path):
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_settings(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS settings "
        "(key TEXT PRIMARY KEY, value TEXT)")


def get_free_sub_links(db_path) -> list:
    """[{'title': 'ساب اول', 'url': ...}, ...] — ذخیره‌شده یا پیش‌فرض."""
    stored = {}
    try:
        with _connect(db_path) as conn:
            _ensure_settings(conn)
            for key in (SETTING_KEY_1, SETTING_KEY_2):
                row = conn.execute(
                    "SELECT value FROM settings WHERE key = ?",
                    (key,)).fetchone()
                if row and str(row["value"] or "").strip():
                    stored[key] = str(row["value"]).strip()
    except Exception:
        stored = {}
    links = []
    for i, key in enumerate((SETTING_KEY_1, SETTING_KEY_2)):
        url = stored.get(key) or DEFAULT_FREE_SUB_LINKS[i]
        links.append({"title": FREE_SUB_TITLES[i], "url": url})
    return links


def set_free_sub_links(db_path, link1, link2) -> list:
    """ذخیره لینک‌های تازه (فقط ادمین صدا می‌زند؛ گیت در لایه API است)."""
    link1 = validate_free_sub_link(link1)
    link2 = validate_free_sub_link(link2)
    with _connect(db_path) as conn:
        _ensure_settings(conn)
        for key, value in ((SETTING_KEY_1, link1),
                           (SETTING_KEY_2, link2)):
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value))
        conn.commit()
    return get_free_sub_links(db_path)


def free_sub_payload(db_path) -> dict:
    return {
        "ok": True,
        "title": "کانفینگ ساب رایگان",
        "note": "رایگان و بدون محدودیت",
        "apps": FREE_SUB_APPS,
        "compat_title": "سازگار با برنامه",
        "compat_apps": FREE_SUB_COMPAT_APPS,
        "links": get_free_sub_links(db_path),
    }


def free_sub_html(db_path) -> str:
    """متن پرمیوم پنل ربات/دستور: نقل‌قول برجسته + لینک‌ها با
    <code> تا با یک ضربه کپی شوند."""
    lines = [
        "🌐 <b>کانفینگ ساب رایگان</b>",
        "رایگان و بدون محدودیت ✨",
        "",
    ]
    for item in get_free_sub_links(db_path):
        lines.append(f"🔗 <b>{html.escape(item['title'])}</b> — روی لینک بزن تا کپی شود:")
        lines.append(f"<code>{html.escape(item['url'])}</code>")
        lines.append("")
    # دانلود برنامه‌ها فقط متن است (بدون دکمه شیشه‌ای): اسم هر برنامه
    # خودش لینک دانلود رسمی همان پلتفرم است، با قالب دقیق خواسته‌شده.
    _fancy = {"Hiddify": "ʜɪᴅᴅɪꜰʏ", "V2Box": "ᴠ2ʙᴏx"}
    _platforms = (("android", "ᴀɴᴅʀᴏɪᴅ", "اندروید"),
                  ("ios", "ɪᴏꜱ", "آیفون"),
                  ("windows", "ᴡɪɴᴅᴏᴡꜱ", "ویندوز"))
    lines.append("📥 دانلود برنامه‌های سازگار ▾")
    for platform, fancy_platform, label in _platforms:
        apps = []
        for app in FREE_SUB_COMPAT_APPS:
            for d in app["downloads"]:
                if d["platform"] == platform:
                    apps.append((app["name"], d["url"]))
        if not apps:
            continue
        lines.append(f"◈ {fancy_platform} ({label})")
        for i, (name, url) in enumerate(apps):
            branch = "└─" if i == len(apps) - 1 else "├─"
            lines.append(
                f'{branch} ✦ <a href="{html.escape(url)}">'
                f'{_fancy.get(name, html.escape(name))}</a>')
    lines += ["", "دستور در هر چت: <code>.کانفینگ</code>"]
    body = "\n".join(lines)
    return f"<blockquote expandable>{body}</blockquote>"
