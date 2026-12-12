# -*- coding: utf-8 -*-
"""ایموجی پرمیوم ربات — پلن §7.

اصلاحیه کاربر: فروشگاه پرمیوم ساخته نمی‌شود؛ فقط ایموجی‌های ربات
پرمیوم باشند (ایموجی متحرک پرمیوم در پیام‌ها، منو و دکمه‌ها).

توجه مهم: شناسه‌های واقعی ایموجی متحرک پرمیوم تلگرام (custom emoji ID)
اینجا جعل/ساخته نمی‌شود — آن‌ها شناسه‌های واقعی تلگرام‌اند و ادمین
باید آن‌ها را در استودیو تم (Theme Studio) تنظیم کند. این ماژول فقط
ایموجی‌های معمولیِ جایگزین را نگه می‌دارد تا پیام‌ها بدون تنظیم ادمین
هم شیک باشند؛ وقتی ادمین در تم ایموجی پرمیوم را تنظیم کرد، همان
ایموجی جای این‌ها را می‌گیرد.
"""

from __future__ import annotations

# ایموجی هر قابلیت/منو — کلید همان keyهای help_text.FEATURES یا نام دکمه است.
PREMIUM_EMOJI = {
    "miniapp": "💎",
    "miniapp_roles": "👑",
    "miniapp_profile_header": "🪪",
    "miniapp_nav": "🧭",
    "miniapp_clock": "🕐",
    "miniapp_parity": "🔄",
    "theme_studio": "🎨",
    "ready_themes": "🌈",
    "dot_commands": "✨",
    "panel_in_group": "👥",
    "tg_profiles_db": "🗄️",
    "profile_card": "🪪",
    "crypto_chart": "📈",
    "market_tools": "💱",
    "premium_emoji": "💎",
    "enemy_manage": "🗡️",
    "antispam": "🛡️",
    "tabchi": "📣",
    "auto_translate": "🌐",
    "voice_to_text": "🎙️",
    "downloader": "⬇️",
    "font_maker": "🔤",
    "afk": "💤",
    "auto_reply": "🤖",
    "group_manage": "👥",
    "auto_forward": "↗️",
    "reminder": "⏰",
    "lottery": "🎰",
    "wheel": "🎡",
    "discount_code": "🎟️",
    "reseller": "🤝",
    "weekly_report": "📊",
    "auto_backup": "💾",
    "two_fa": "🔐",
    "sessions_list": "📱",
    "miniapp_login": "🔑",
    "numeric_keypad": "🔢",
    "miniapp_quote": "💬",
    "msg_format": "✍️",
    "auto_secretary": "📋",
    "xp_leaderboard": "🏆",
    "miniapp_charge": "💳",
    "self_profile_page": "👤",
    "unofficial_warning": "⚠️",
    "connection_mode": "🔌",
    "nav_buttons": "🔙",
    "convert_circle": "⭕",
    "convert_sticker": "🖼️",
    "convert_gif": "🎞️",
    "keyword_alert": "🔔",
    "panel_greeting": "👋",
    "welcome_card": "🌟",
    "friend_list": "💚",
    "stats_tag": "📊",
    "delete_own": "🗑️",
    "complete_help": "📖",
    "support_button": "🛟",
    # دکمه‌های اصلی ربات
    "buy_self": "🛒",
    "renew": "🔄",
    "account": "👤",
    "wallet": "💳",
    "my_orders": "📦",
    "support": "🛟",
}

# دکمه‌های ربات اصلی، به ترتیب توافق‌شده (§7):
# خرید سلف، تمدید اشتراک، حساب کاربری، کیف پول، سفارش‌های من، پشتیبانی
BUTTON_EMOJIS = [
    ("buy_self", "خرید سلف", "🛒"),
    ("renew", "تمدید اشتراک", "🔄"),
    ("account", "حساب کاربری", "👤"),
    ("wallet", "کیف پول", "💳"),
    ("my_orders", "سفارش‌های من", "📦"),
    ("support", "پشتیبانی", "🛟"),
]


def premium_emoji(key: str, default: str = "✨") -> str:
    """ایموجی پرمیوم یک قابلیت/دکمه؛ اگر تنظیم نشده باشد، ایموجی پیش‌فرض."""
    return PREMIUM_EMOJI.get(key, default)


def main_button_labels():
    """برچسب‌های دکمه‌های اصلی ربات با ایموجی، به ترتیب (§7)."""
    return [f"{emoji} {label}" for _key, label, emoji in BUTTON_EMOJIS]
