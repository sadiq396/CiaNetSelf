# -*- coding: utf-8 -*-
"""انتخاب نوع اتصال: API رسمی / غیررسمی — پلن §14.

- غیررسمی (unofficial): سلف‌بات با Telethon و api_id برنامه‌ی ادیت‌شده‌ی مالک (API_ID_UNOFFICIAL در .env سرور) وصل
  می‌ماند؛ کنترل کامل سلف فعال است و تلگرام خودش هشدار کلاینت
  غیررسمی را به مخاطبین نشان می‌دهد (تصمیم با تلگرام است).
- رسمی (official): api_id اصلی (API_ID_OFFICIAL در .env سرور، سشن جدا) و سشن سلف‌بات قطع/پایان داده می‌شود و فقط ربات
  رسمی با Bot API می‌ماند. زمان دقیق پاک شدن هشدار تلگرام دست
  تلگرام است و فوری تضمین نمی‌شود — این ماژول هرگز پاک شدن فوری
  هشدار را قول نمی‌دهد.

توجه امنیتی: api_id رسمی تلگرام جعل نمی‌شود (خلاف قوانین تلگرام و
ریسک بن اکانت). «رسمی» یعنی پایان دادن به سشن غیررسمی، نه ساختن
هویت رسمی جعلی.

Telethon فقط به‌صورت lazy داخل توابع import می‌شود تا این ماژول
بدون Telethon هم import شود.
"""

from __future__ import annotations

CONNECTION_MODES = {
    "official": {
        "fa": "API رسمی تلگرام",
        "description": (
            "سشن سلف‌بات قطع/پایان داده می‌شود و فقط ربات رسمی با Bot API "
            "می‌ماند؛ کنترل سلف خاموش می‌شود. چون سشن غیررسمی فعالی نیست، "
            "هشدار کلاینت غیررسمی باید برود — ولی زمان دقیق پاک شدن هشدار "
            "دست تلگرام است و فوری تضمین نمی‌شود."
        ),
        "selfbot_active": False,
    },
    "unofficial": {
        "fa": "API غیررسمی تلگرام",
        "description": (
            "سلف‌بات با Telethon وصل می‌ماند و کنترل کامل سلف فعال است؛ "
            "تلگرام خودش هشدار کلاینت غیررسمی را به مخاطبین نشان می‌دهد "
            "(تصمیم با تلگرام است)."
        ),
        "selfbot_active": True,
    },
}


async def terminate_self_sessions(client) -> str:
    """سشن سلف‌بات Telethon را قطع/پایان می‌دهد (برای حالت رسمی، §14).

    ``client.log_out()`` را با محافظ try/except صدا می‌زند؛ نتیجه را
    به‌صورت رشته وضعیت فارسی برمی‌گرداند. هرگز exception بیرون نمی‌دهد.
    """
    try:
        await client.log_out()
    except Exception as exc:
        return (
            "⚠️ قطع سشن سلف با خطا مواجه شد "
            f"({type(exc).__name__})؛ لطفاً دوباره تلاش کن یا سشن را از "
            "صفحه اکانت‌ها قطع کن."
        )
    return (
        "✅ سشن سلف‌بات قطع شد؛ حالا فقط ربات رسمی با Bot API فعال است. "
        "زمان پاک شدن هشدار کلاینت غیررسمی دست تلگرام است و ممکن است "
        "فوری نباشد."
    )


async def list_self_sessions(client):
    """لیست سشن‌های فعال اکانت سلف را برمی‌گرداند.

    از GetAuthorizationsRequest تلگرام استفاده می‌کند؛ خروجی لیستی از
    دیکشنری‌هاست: {hash, device, platform, date, current}.
    در صورت خطا، لیست خالی برمی‌گردد (هرگز exception بیرون نمی‌دهد).
    """
    try:
        from telethon.tl.functions.account import GetAuthorizationsRequest

        result = await client(GetAuthorizationsRequest())
    except Exception:
        return []
    sessions = []
    for auth in getattr(result, "authorizations", []) or []:
        sessions.append({
            "hash": getattr(auth, "hash", None),
            "device": getattr(auth, "device_model", "") or "",
            "platform": getattr(auth, "platform", "") or "",
            "date": getattr(auth, "date_created", None),
            "current": bool(getattr(auth, "current", False)),
        })
    return sessions
