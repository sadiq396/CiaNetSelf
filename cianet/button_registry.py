# -*- coding: utf-8 -*-
"""رجیستری همه دکمه‌های ربات — منبع واحد ویرایشگر دکمه‌ها.

هر دکمه ثابت ربات اصلی، ربات کمکی (.پنل و ابزارها)، پنل ادمین،
مدیریت اکانت‌ها، نمایندگی و ریپورتر اینجا ثبت است؛ ادمین از مینی‌اپ
متن/رنگ/آیکون/نمایش/ترتیب هرکدام را عوض می‌کند و UI.btn همان
override ذخیره‌شده را روی دکمه واقعی ربات اعمال می‌کند.
id هر دکمه همان callback route آن است (بخش پویا با *).
"""

SECTIONS = [
    {"id": 'main_menu', "title": 'ربات اصلی — منو و کاربر'},
    {"id": 'helper_home', "title": 'ربات کمکی — پنل .پنل'},
    {"id": 'helper_tools', "title": 'ربات کمکی — ابزارها و زیرصفحه\u200cها'},
    {"id": 'admin_main', "title": 'پنل ادمین ربات اصلی'},
    {"id": 'admin_accounts', "title": 'مدیریت اکانت\u200cهای سلف'},
    {"id": 'reseller', "title": 'نمایندگی'},
    {"id": 'reporter', "title": 'ریپورتر'},
    {"id": 'main_pages', "title": 'ربات اصلی — بقیه صفحه\u200cها'},
    {"id": 'nav', "title": 'ناوبری و بستن/بازگشت'},
]

ICONS = {
    'bolt': '⚡',
    'wallet': '💰',
    'shield': '🛡️',
    'lock': '🔒',
    'gift': '🎁',
    'users': '👥',
    'headset': '🛟',
    'chat': '💬',
    'chart': '📈',
    'book': '📖',
    'ticket': '🎫',
    'gear': '⚙️',
    'clock': '🕐',
    'globe': '🌐',
    'bell': '🔔',
    'crown': '👑',
    'star': '⭐',
    'tools': '🧰',
    'send': '📨',
    'check': '✅',
    'back': '⬅️',
    'home': '🏠',
    'refresh': '🔄',
    'fire': '🔥',
    'diamond': '💎',
    'heart': '❤️',
    'camera': '📸',
    'mic': '🎙️',
    'download': '⬇️',
    'calendar': '📅',
    'pin': '📌',
    'none': '',
}

# idهای قدیمی منوی اصلی (تم ذخیره‌شده قبلی) -> route
LEGACY_IDS = {
    'login': 'user_login_account',
    'buy': 'user_renew',
    'reporter': 'user_reporter',
    'activate_license': 'user_activate_license',
    'gift': 'user_redeem',
    'account': 'user_account',
    'reseller': 'user_reseller_info',
    'support': 'user_support',
    'help': 'user_help',
}

BUTTONS = [
    {'id': 'url:helper_panel', 'section': 'main_menu', 'text': 'پنل سلف — ربات کمکی', 'icon': '🎛', 'tone': 'blue'},
    {'id': 'user_account', 'section': 'main_menu', 'text': 'حساب کاربری', 'icon': '👤', 'tone': 'blue'},
    {'id': 'user_activate_license', 'section': 'main_menu', 'text': 'فعال\u200cسازی با لایسنس', 'icon': '🔑', 'tone': 'blue'},
    {'id': 'user_add_bot:*', 'section': 'main_menu', 'text': 'افزودن سلف‌بات', 'icon': '➕', 'tone': 'green'},
    {'id': 'user_block:*', 'section': 'main_menu', 'text': 'بلاک کاربر', 'icon': '⛔', 'tone': 'red'},
    {'id': 'user_block_go:*:*', 'section': 'main_menu', 'text': 'تأیید بلاک', 'icon': '⛔', 'tone': 'red'},
    {'id': 'user_delete_confirm:*', 'section': 'main_menu', 'text': 'حذف کامل کاربر', 'icon': '', 'tone': 'red'},
    {'id': 'user_expire:*', 'section': 'main_menu', 'text': 'لغو اشتراک', 'icon': '', 'tone': 'red'},
    {'id': 'user_extend_start:*', 'section': 'main_menu', 'text': 'تمدید اشتراک', 'icon': '', 'tone': 'green'},
    {'id': 'user_group_sub', 'section': 'main_menu', 'text': 'اشتراک دسته\u200cجمعی (تخفیف گروهی)', 'icon': '👥', 'tone': 'green'},
    {'id': 'user_help', 'section': 'main_menu', 'text': 'راهنمای فعال\u200cسازی', 'icon': '📖', 'tone': 'blue'},
    {'id': 'user_login_account', 'section': 'main_menu', 'text': 'لاگین اکانت', 'icon': '🔐', 'tone': 'blue'},
    {'id': 'user_manage:*', 'section': 'main_menu', 'text': 'مدیریت این کاربر', 'icon': '👤', 'tone': 'blue'},
    {'id': 'user_manage:*:*', 'section': 'main_menu', 'text': 'انصراف', 'icon': '↩️', 'tone': 'blue'},
    {'id': 'user_orders', 'section': 'main_menu', 'text': 'سفارش\u200cها', 'icon': '🧾', 'tone': 'blue'},
    {'id': 'user_orders_admin:*', 'section': 'main_menu', 'text': 'سفارش\u200cها', 'icon': '🧾', 'tone': 'blue'},
    {'id': 'user_msg_start:*', 'section': 'main_menu', 'text': 'پیام به کاربر', 'icon': '✉️', 'tone': 'blue'},
    {'id': 'user_relogin:*', 'section': 'main_menu', 'text': 'درخواست ورود دوباره', 'icon': '🔐', 'tone': 'blue'},
    {'id': 'user_force_off:*', 'section': 'main_menu', 'text': 'قطع اجباری سلف', 'icon': '⛔', 'tone': 'red'},
    {'id': 'user_redeem', 'section': 'main_menu', 'text': 'کد هدیه / ردیم', 'icon': '🎁', 'tone': 'green'},
    {'id': 'user_referral', 'section': 'main_menu', 'text': 'دعوت دوستان', 'icon': '❤️', 'tone': 'blue'},
    {'id': 'user_renew', 'section': 'main_menu', 'text': 'خرید سلف', 'icon': '🛒', 'tone': 'red'},
    {'id': 'user_reporter', 'section': 'main_menu', 'text': 'ریپورتر', 'icon': '🎙', 'tone': 'blue'},
    {'id': 'user_reseller_apply', 'section': 'main_menu', 'text': 'درخواست نمایندگی', 'icon': '🤝', 'tone': 'green'},
    {'id': 'user_reseller_info', 'section': 'main_menu', 'text': 'نمایندگی سلف', 'icon': '🤝', 'tone': 'blue'},
    {'id': 'user_search_section:*', 'section': 'main_menu', 'text': 'جستجو در این بخش', 'icon': '🔎', 'tone': 'blue'},
    {'id': 'user_search_start', 'section': 'main_menu', 'text': 'جستجوی کاربر', 'icon': '🔎', 'tone': 'blue'},
    {'id': 'user_sub_admin:*', 'section': 'main_menu', 'text': 'مدیریت اشتراک', 'icon': '⏳', 'tone': 'blue'},
    {'id': 'user_sub_status', 'section': 'main_menu', 'text': 'انقضای سلف', 'icon': '', 'tone': 'blue', 'dynamic': True},
    {'id': 'user_support', 'section': 'main_menu', 'text': 'پشتیبانی', 'icon': '☎️', 'tone': 'blue'},
    {'id': 'user_support_end', 'section': 'main_menu', 'text': 'پایان گفتگو', 'icon': '', 'tone': 'plain'},
    {'id': 'user_unblock:*', 'section': 'main_menu', 'text': 'رفع بلاک کاربر', 'icon': '✅', 'tone': 'green'},
    {'id': 'user_unlink_confirm:*', 'section': 'main_menu', 'text': 'حذف از نمایندگی', 'icon': '', 'tone': 'plain'},
    {'id': 'user_wallet', 'section': 'main_menu', 'text': 'کیف پول', 'icon': '💰', 'tone': 'blue'},
    {'id': 'user_wallet_admin:*', 'section': 'main_menu', 'text': 'کیف پول', 'icon': '💰', 'tone': 'green'},
    {'id': 'user_wallet_credit:*', 'section': 'main_menu', 'text': 'شارژ', 'icon': '➕', 'tone': 'green'},
    {'id': 'user_wallet_debit:*', 'section': 'main_menu', 'text': 'کسر', 'icon': '➖', 'tone': 'red'},
    {'id': 'user_wallet_tx', 'section': 'main_menu', 'text': 'همه\u200cی تراکنش\u200cها', 'icon': '🧾', 'tone': 'blue'},
    {'id': 'user_what_is', 'section': 'main_menu', 'text': 'ℹ️ سلف چیست؟', 'icon': '', 'tone': 'blue'},
    {'id': 'hb:fa:broadcast', 'section': 'helper_home', 'text': 'ارسال دسته\u200cجمعی', 'icon': '📨', 'tone': 'blue'},
    {'id': 'hb:fa:copy', 'section': 'helper_home', 'text': 'کپی', 'icon': '📋', 'tone': 'blue'},
    {'id': 'hb:fa:crypto', 'section': 'helper_tools', 'text': 'کریپتو', 'icon': '💰', 'tone': 'blue'},
    {'id': 'hb:fa:games', 'section': 'helper_home', 'text': 'بازی\u200cها', 'icon': '🎮', 'tone': 'blue'},
    {'id': 'hb:fa:mute', 'section': 'helper_home', 'text': 'سکوت', 'icon': '🔇', 'tone': 'blue'},
    {'id': 'hb:fa:online', 'section': 'helper_home', 'text': 'آنلاین', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hb:fa:profile', 'section': 'helper_home', 'text': 'پروفایل', 'icon': '👤', 'tone': 'blue'},
    {'id': 'hb:fa:read', 'section': 'helper_home', 'text': 'تیک', 'icon': '✅', 'tone': 'blue'},
    {'id': 'hb:fa:status', 'section': 'helper_home', 'text': 'وضعیت', 'icon': '📊', 'tone': 'blue'},
    {'id': 'hb:fa:tabchi', 'section': 'helper_home', 'text': 'تبچی', 'icon': '🔁', 'tone': 'blue'},
    {'id': 'hb:fa:time', 'section': 'helper_home', 'text': 'تایم', 'icon': '🕐', 'tone': 'blue'},
    {'id': 'hb:fa:tips', 'section': 'helper_home', 'text': 'نکات', 'icon': '❓', 'tone': 'blue'},
    {'id': 'hb:fa:tools', 'section': 'helper_home', 'text': 'ابزارها', 'icon': '🧰', 'tone': 'blue'},
    {'id': 'hfal:*', 'section': 'helper_home', 'text': 'فال دیگر', 'icon': '🔮', 'tone': 'blue'},
    {'id': 'hfal:fa', 'section': 'helper_home', 'text': 'فال حافظ', 'icon': '🔮', 'tone': 'blue'},
    {'id': 'hfreesub:*', 'section': 'helper_home', 'text': 'کانفینگ رایگان', 'icon': '🌐', 'tone': 'green'},
    {'id': 'hfreesub:fa', 'section': 'helper_home', 'text': 'کانفینگ رایگان', 'icon': '🌐', 'tone': 'green'},
    {'id': 'hhelp:*', 'section': 'helper_home', 'text': 'راهنما', 'icon': '📖', 'tone': 'blue'},
    {'id': 'hhelp:fa', 'section': 'helper_home', 'text': 'راهنما', 'icon': '📖', 'tone': 'blue'},
    {'id': 'url:main_bot_login', 'section': 'helper_home', 'text': 'رفتن به ربات اصلی و لاگین', 'icon': '📱', 'tone': 'blue'},
    {'id': 'url:subscribe', 'section': 'helper_home', 'text': 'اشتراک', 'icon': '🛒', 'tone': 'blue'},
    {'id': 'url:support', 'section': 'helper_home', 'text': 'پشتیبانی', 'icon': '☎️', 'tone': 'blue'},
    {'id': '*:*:*', 'section': 'helper_tools', 'text': 'قبلی', 'icon': '⬅️', 'tone': 'blue'},
    {'id': 'hb:*:tools', 'section': 'helper_tools', 'text': 'ابزارها', 'icon': '🧰', 'tone': 'blue'},
    {'id': 'hcat:*:*:*', 'section': 'helper_tools', 'text': 'قبلی', 'icon': '⬅️', 'tone': 'blue'},
    {'id': 'hcleanup', 'section': 'helper_tools', 'text': 'پاکسازی حذف\u200cشده\u200cها', 'icon': '🧹', 'tone': 'blue'},
    {'id': 'hcleanupok:*', 'section': 'helper_tools', 'text': 'تایید و حذف همه', 'icon': '🗑', 'tone': 'red'},
    {'id': 'hcleanupscan', 'section': 'helper_tools', 'text': 'اسکن کن', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'hclock:now', 'section': 'helper_tools', 'text': 'ساعت و زمان (ساعت الان)', 'icon': '🕐', 'tone': 'blue'},
    {'id': 'hconn', 'section': 'helper_tools', 'text': 'نوع اتصال رسمی/غیررسمی', 'icon': '🔌', 'tone': 'blue'},
    {'id': 'hconnset:official', 'section': 'helper_tools', 'text': 'اتصال رسمی — فعال', 'icon': '✅', 'tone': 'blue'},
    {'id': 'hconnset:unofficial', 'section': 'helper_tools', 'text': 'اتصال غیررسمی — فعال', 'icon': '⚠️', 'tone': 'blue'},
    {'id': 'hcopy', 'section': 'helper_tools', 'text': 'کپی محتوا', 'icon': '📥', 'tone': 'blue'},
    {'id': 'hcopycancel', 'section': 'helper_tools', 'text': 'لغو', 'icon': '❌', 'tone': 'red'},
    {'id': 'hcopyok', 'section': 'helper_tools', 'text': 'تایید کپی', 'icon': '✅', 'tone': 'green'},
    {'id': 'hcrypto:now', 'section': 'helper_tools', 'text': 'به\u200cروزرسانی', 'icon': '🔄', 'tone': 'blue'},
    {'id': 'hdelmy', 'section': 'helper_tools', 'text': 'حذف پیام\u200cهام', 'icon': '🗑', 'tone': 'blue'},
    {'id': 'hdelmycancel', 'section': 'helper_tools', 'text': 'لغو', 'icon': '❌', 'tone': 'red'},
    {'id': 'hdelmyok', 'section': 'helper_tools', 'text': 'تایید حذف', 'icon': '✅', 'tone': 'green'},
    {'id': 'hf:afk:edit', 'section': 'helper_tools', 'text': 'متن حالت غایب', 'icon': '✏️', 'tone': 'green'},
    {'id': 'hf:afk:off', 'section': 'helper_tools', 'text': 'خاموش کردن حالت غایب', 'icon': '🌙', 'tone': 'red'},
    {'id': 'hf:bk', 'section': 'helper_tools', 'text': 'بکاپ تنظیمات', 'icon': '💾', 'tone': 'blue'},
    {'id': 'hf:bk:now', 'section': 'helper_tools', 'text': 'بکاپ همین حالا', 'icon': '💾', 'tone': 'green'},
    {'id': 'hf:bk:restoreok:*', 'section': 'helper_tools', 'text': 'تایید بازیابی', 'icon': '✅', 'tone': 'green'},
    {'id': 'hf:bk:tgl', 'section': 'helper_tools', 'text': 'بکاپ خودکار — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hf:ck', 'section': 'helper_tools', 'text': 'ساعت و زمان', 'icon': '🕐', 'tone': 'blue'},
    {'id': 'hf:ck:base:kabul', 'section': 'helper_tools', 'text': 'مبنا: کابل', 'icon': '🇦🇫', 'tone': 'blue'},
    {'id': 'hf:ck:base:tehran', 'section': 'helper_tools', 'text': 'مبنا: تهران', 'icon': '🇮🇷', 'tone': 'blue'},
    {'id': 'hf:ck:fonts', 'section': 'helper_tools', 'text': 'فونت ساعت', 'icon': '🔤', 'tone': 'blue'},
    {'id': 'hf:ck:hour:0', 'section': 'helper_tools', 'text': '۲۴ ساعته', 'icon': '', 'tone': 'blue'},
    {'id': 'hf:ck:hour:1', 'section': 'helper_tools', 'text': '۱۲ ساعته', 'icon': '', 'tone': 'blue'},
    {'id': 'hf:ck:tgl:bio_enabled', 'section': 'helper_tools', 'text': 'ساعت روی بیو', 'icon': '', 'tone': 'blue'},
    {'id': 'hf:ck:tgl:time_enabled', 'section': 'helper_tools', 'text': 'ساعت روی نام', 'icon': '', 'tone': 'blue'},
    {'id': 'hf:ga', 'section': 'helper_tools', 'text': 'ادمین\u200cهای گروه', 'icon': '👑', 'tone': 'blue'},
    {'id': 'hf:ga:add', 'section': 'helper_tools', 'text': 'گرفتن ادمین\u200cهای گروه', 'icon': '👑', 'tone': 'green'},
    {'id': 'hf:gs', 'section': 'helper_tools', 'text': 'آمار گروه', 'icon': '📊', 'tone': 'blue'},
    {'id': 'hf:gs:add', 'section': 'helper_tools', 'text': 'آمار گروه تازه', 'icon': '📊', 'tone': 'green'},
    {'id': 'hf:kw', 'section': 'helper_tools', 'text': 'پاسخ کلمه\u200cای', 'icon': '💬', 'tone': 'blue'},
    {'id': 'hf:kw:add', 'section': 'helper_tools', 'text': 'افزودن قانون', 'icon': '➕', 'tone': 'green'},
    {'id': 'hf:kw:tgl', 'section': 'helper_tools', 'text': 'پاسخ کلمه\u200cای — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hf:of', 'section': 'helper_tools', 'text': 'پاسخ آفلاین و حالت غایب', 'icon': '🌙', 'tone': 'blue'},
    {'id': 'hf:of:add', 'section': 'helper_tools', 'text': 'افزودن متن', 'icon': '➕', 'tone': 'green'},
    {'id': 'hf:of:tgl', 'section': 'helper_tools', 'text': 'پاسخ آفلاین — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hf:sc', 'section': 'helper_tools', 'text': 'پیام زمان\u200cبندی', 'icon': '⏰', 'tone': 'blue'},
    {'id': 'hf:sc:add', 'section': 'helper_tools', 'text': 'پیام زمان\u200cبندی تازه', 'icon': '➕', 'tone': 'green'},
    {'id': 'hf:sec', 'section': 'helper_tools', 'text': 'منشی خودکار', 'icon': '📋', 'tone': 'blue'},
    {'id': 'hf:sec:away', 'section': 'helper_tools', 'text': 'متن پاسخ', 'icon': '✏️', 'tone': 'green'},
    {'id': 'hf:sec:delaway', 'section': 'helper_tools', 'text': 'حذف متن پاسخ', 'icon': '🗑', 'tone': 'red'},
    {'id': 'hf:sec:delwelcome', 'section': 'helper_tools', 'text': 'حذف متن خوش\u200cآمد', 'icon': '🗑', 'tone': 'red'},
    {'id': 'hf:sec:tgl', 'section': 'helper_tools', 'text': 'منشی خودکار — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hf:sec:dur:*', 'section': 'helper_tools', 'text': 'مدت منشی ساعت', 'icon': '⏱', 'tone': 'blue'},
    {'id': 'hf:sec:dur:0', 'section': 'helper_tools', 'text': 'منشی بدون محدودیت', 'icon': '♾', 'tone': 'blue'},
    {'id': 'hcalc:*', 'section': 'helper_tools', 'text': 'کلید ماشین\u200cحساب', 'icon': '🧮', 'tone': 'blue'},
    {'id': 'hf:sec:welcome', 'section': 'helper_tools', 'text': 'متن خوش\u200cآمد', 'icon': '✏️', 'tone': 'green'},
    {'id': 'hf:sf', 'section': 'helper_tools', 'text': 'تیک، سکوت و محافظت ورود', 'icon': '⚡', 'tone': 'blue'},
    {'id': 'hf:st', 'section': 'helper_tools', 'text': 'کپی استوری/وضعیت', 'icon': '📸', 'tone': 'blue'},
    {'id': 'hf:st:add', 'section': 'helper_tools', 'text': 'کپی استوری/وضعیت', 'icon': '📸', 'tone': 'green'},
    {'id': 'hf:st:addprofile', 'section': 'helper_tools', 'text': 'ذخیره عکس پروفایل', 'icon': '🖼', 'tone': 'blue'},
    {'id': 'hf_afk', 'section': 'helper_tools', 'text': 'حالت غایب', 'icon': '', 'tone': 'blue'},
    {'id': 'hfmt:fa', 'section': 'helper_tools', 'text': 'قالب پیام', 'icon': '🎨', 'tone': 'blue'},
    {'id': 'hh:*', 'section': 'helper_tools', 'text': 'بازگشت', 'icon': '⬅️', 'tone': 'blue'},
    {'id': 'hinact:*', 'section': 'helper_tools', 'text': 'بروزرسانی', 'icon': '🔄', 'tone': 'plain'},
    {'id': 'hinact:channel', 'section': 'helper_tools', 'text': 'حذف کانال\u200cهای بی\u200cفعالیت', 'icon': '📢', 'tone': 'blue'},
    {'id': 'hinact:group', 'section': 'helper_tools', 'text': 'حذف گروه\u200cهای بی\u200cفعالیت', 'icon': '👥', 'tone': 'blue'},
    {'id': 'hinactok:*:*', 'section': 'helper_tools', 'text': 'تایید و خروج از همه', 'icon': '🗑', 'tone': 'red'},
    {'id': 'hinactscan:*', 'section': 'helper_tools', 'text': 'اسکن کن', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'hinactscan:*:*', 'section': 'helper_tools', 'text': 'اسکن با بازه ماه', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'hp:autoForward', 'section': 'helper_tools', 'text': 'فوروارد خودکار', 'icon': '↪️', 'tone': 'blue'},
    {'id': 'hp:autoReply', 'section': 'helper_tools', 'text': 'پاسخ خودکار ساده', 'icon': '💬', 'tone': 'blue'},
    {'id': 'hp:calc', 'section': 'helper_tools', 'text': 'ماشین\u200cحساب', 'icon': '🧮', 'tone': 'blue'},
    {'id': 'hp:convertPhoto', 'section': 'helper_tools', 'text': 'تبدیل عکس', 'icon': '🖼️', 'tone': 'blue'},
    {'id': 'hp:discount', 'section': 'helper_home', 'text': 'کد تخفیف', 'icon': '🏷️', 'tone': 'blue'},
    {'id': 'hp:downloader', 'section': 'helper_tools', 'text': 'دانلودر', 'icon': '📥', 'tone': 'blue'},
    {'id': 'hp:friendEnemy', 'section': 'helper_tools', 'text': 'لیست دوست و دشمن', 'icon': '👥', 'tone': 'blue'},
    {'id': 'hp:groupManage', 'section': 'helper_tools', 'text': 'مدیریت گروه و ضداسپم', 'icon': '🛡️', 'tone': 'blue'},
    {'id': 'hp:keywordAlert', 'section': 'helper_tools', 'text': 'هشدار کلمه کلیدی', 'icon': '🔔', 'tone': 'blue'},
    {'id': 'hp:lottery', 'section': 'helper_home', 'text': 'قرعه\u200cکشی', 'icon': '🎁', 'tone': 'blue'},
    {'id': 'hp:profileCard', 'section': 'helper_tools', 'text': 'کارت اطلاعات کاربر', 'icon': '🪪', 'tone': 'blue'},
    {'id': 'hp:reminders', 'section': 'helper_tools', 'text': 'یادآور', 'icon': '⏰', 'tone': 'blue'},
    {'id': 'hp:reseller', 'section': 'helper_home', 'text': 'نمایندگی', 'icon': '🤝', 'tone': 'blue'},
    {'id': 'hp:selfProfile', 'section': 'helper_tools', 'text': 'پروفایل سلف', 'icon': '👤', 'tone': 'blue'},
    {'id': 'hp:sessions', 'section': 'helper_tools', 'text': 'سشن\u200cهای فعال', 'icon': '📱', 'tone': 'blue'},
    {'id': 'hp:statsTags', 'section': 'helper_tools', 'text': 'آمار و تگ', 'icon': '📊', 'tone': 'blue'},
    {'id': 'hp:tickets', 'section': 'helper_home', 'text': 'تیکت و پشتیبانی', 'icon': '🎟️', 'tone': 'blue'},
    {'id': 'hp:twoFa', 'section': 'helper_tools', 'text': 'ورود دومرحله\u200cای', 'icon': '🔐', 'tone': 'blue'},
    {'id': 'hp:voice', 'section': 'helper_tools', 'text': 'ویس به متن / متن به ویس', 'icon': '🎙️', 'tone': 'blue'},
    {'id': 'hp:wallet', 'section': 'helper_tools', 'text': 'کیف پول، خرید و کد هدیه', 'icon': '👛', 'tone': 'blue'},
    {'id': 'hp:weather', 'section': 'helper_tools', 'text': 'آب\u200cوهوا', 'icon': '🌦️', 'tone': 'blue'},
    {'id': 'hp:weekly', 'section': 'helper_tools', 'text': 'گزارش هفتگی', 'icon': '📈', 'tone': 'blue'},
    {'id': 'hp:wheel', 'section': 'helper_home', 'text': 'چرخ شانس و امتیاز', 'icon': '🎡', 'tone': 'blue'},
    {'id': 'hpact:wheel', 'section': 'helper_home', 'text': 'چرخاندن چرخ شانس', 'icon': '🎡', 'tone': 'blue'},
    {'id': 'hpadd:*', 'section': 'helper_tools', 'text': 'افزودن / اجرا', 'icon': '➕', 'tone': 'blue'},
    {'id': 'hpresence', 'section': 'helper_tools', 'text': 'همیشه آنلاین/آفلاین', 'icon': '👁', 'tone': 'blue'},
    {'id': 'hpresenceset:offline', 'section': 'helper_tools', 'text': 'همیشه آفلاین — روشن', 'icon': '⚪', 'tone': 'blue'},
    {'id': 'hpresenceset:online', 'section': 'helper_tools', 'text': 'همیشه آنلاین — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'hrt:enemy', 'section': 'helper_tools', 'text': 'متن پاسخ دشمن/دوست', 'icon': '📝', 'tone': 'blue'},
    {'id': 'hrt:friend', 'section': 'helper_tools', 'text': 'متن\u200cهای دوست', 'icon': '👥', 'tone': 'blue'},
    {'id': 'htracker', 'section': 'helper_tools', 'text': 'ضد حذف و ادیت', 'icon': '🕵️', 'tone': 'blue'},
    {'id': 'htranslate', 'section': 'helper_tools', 'text': 'ترجمه خودکار', 'icon': '🌐', 'tone': 'blue'},
    {'id': 'htranslateset:toggle', 'section': 'helper_tools', 'text': 'ترجمه خودکار — روشن', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'admin_back_to_hub', 'section': 'admin_main', 'text': 'بازگشت به پنل', 'icon': '🏠', 'tone': 'blue'},
    {'id': 'admin_backup', 'section': 'admin_main', 'text': 'بکاپ و بازیابی', 'icon': '💾', 'tone': 'blue'},
    {'id': 'admin_finance', 'section': 'admin_main', 'text': 'تأیید پرداخت', 'icon': '💰', 'tone': 'blue'},
    {'id': 'admin_hub', 'section': 'admin_main', 'text': 'پنل مدیریت / ادمین', 'icon': '🎛', 'tone': 'green', 'dynamic': True},
    {'id': 'admin_premium_emoji', 'section': 'admin_main', 'text': 'ایموجی پرمیوم', 'icon': '💎', 'tone': 'blue'},
    {'id': 'admin_settings', 'section': 'admin_main', 'text': 'تنظیمات', 'icon': '⚙️', 'tone': 'blue'},
    {'id': 'admin_tab_users', 'section': 'admin_main', 'text': 'بازگشت به کاربران', 'icon': '🔙', 'tone': 'blue'},
    {'id': 'admin_tickets', 'section': 'admin_main', 'text': 'تیکت\u200cهای باز', 'icon': '📨', 'tone': 'blue'},
    {'id': 'admin_tools', 'section': 'admin_main', 'text': 'ابزارهای بیشتر', 'icon': '🧰', 'tone': 'blue'},
    {'id': 'admin_all_accounts', 'section': 'admin_main', 'text': 'مدیریت کامل اکانت‌ها', 'icon': '👥', 'tone': 'blue'},
    {'id': 'admin_all_accounts:*', 'section': 'admin_main', 'text': 'مدیریت کامل اکانت‌ها', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'admin_all_acc:*', 'section': 'admin_main', 'text': 'اکانت سلف', 'icon': '👤', 'tone': 'blue', 'dynamic': True},
    {'id': 'admin_del_all_acc_ask', 'section': 'admin_accounts', 'text': 'حذف همه اکانت‌ها و سشن‌ها از سرور', 'icon': '🗑', 'tone': 'red'},
    {'id': 'admin_del_all_acc_yes', 'section': 'admin_accounts', 'text': 'بله، همه حذف شوند', 'icon': '🗑', 'tone': 'red'},
    {'id': 'admin_del_acc_ask:*', 'section': 'admin_accounts', 'text': 'حذف این اکانت و همه سشن‌هاش از سرور', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'admin_del_acc_yes:*', 'section': 'admin_accounts', 'text': 'بله، حذف شود', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'admin_all_acc_full:*', 'section': 'admin_accounts', 'text': 'مدیریت کامل سلف', 'icon': '⚙️', 'tone': 'blue', 'dynamic': True},
    {'id': 'toggle:allacc:*:*', 'section': 'admin_accounts', 'text': 'روشن/خاموش قابلیت اکانت', 'icon': '🔘', 'tone': 'blue', 'dynamic': True},
    {'id': 'premium_emoji_legacy', 'section': 'admin_main', 'text': 'ایموجی‌های قدیمی پیام‌ها', 'icon': '✨', 'tone': 'blue'},
    {'id': 'premium_emoji_legacy:*', 'section': 'admin_main', 'text': 'ایموجی‌های قدیمی پیام‌ها', 'icon': '✨', 'tone': 'blue', 'dynamic': True},
    {'id': 'premium_emoji_page:*', 'section': 'admin_main', 'text': 'صفحه ایموجی پرمیوم', 'icon': '💎', 'tone': 'blue', 'dynamic': True},
    {'id': 'admin_weekly_report', 'section': 'admin_main', 'text': 'گزارش هفتگی ادمین', 'icon': '📈', 'tone': 'blue'},
    {'id': 'btntheme_color:*', 'section': 'admin_main', 'text': 'رنگ', 'icon': '🎨', 'tone': 'blue'},
    {'id': 'btntheme_down:*', 'section': 'admin_main', 'text': 'پایین', 'icon': '⬇️', 'tone': 'blue'},
    {'id': 'btntheme_rename:*', 'section': 'admin_main', 'text': 'نام', 'icon': '✏️', 'tone': 'blue'},
    {'id': 'btntheme_up:*', 'section': 'admin_main', 'text': 'بالا', 'icon': '⬆️', 'tone': 'blue'},
    {'id': 'owner_announce', 'section': 'admin_main', 'text': 'ارسال پیام همگانی', 'icon': '📨', 'tone': 'green'},
    {'id': 'owner_backup', 'section': 'admin_main', 'text': 'گرفتن بکاپ', 'icon': '', 'tone': 'green'},
    {'id': 'owner_button_theme', 'section': 'admin_main', 'text': 'دکمه\u200cها و تم', 'icon': '🎨', 'tone': 'blue'},
    {'id': 'owner_channel', 'section': 'admin_main', 'text': 'کانال\u200cهای عضویت', 'icon': '📢', 'tone': 'blue'},
    {'id': 'owner_channel_check', 'section': 'admin_main', 'text': 'بررسی همه', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'owner_channel_clear', 'section': 'admin_main', 'text': 'حذف همه', 'icon': '🗑', 'tone': 'red'},
    {'id': 'owner_channel_set', 'section': 'admin_main', 'text': 'افزودن کانال/گروه', 'icon': '➕', 'tone': 'blue'},
    {'id': 'owner_create_license', 'section': 'admin_main', 'text': 'ساخت لایسنس', 'icon': '➕', 'tone': 'green'},
    {'id': 'owner_create_license_batch', 'section': 'admin_main', 'text': 'ساخت گروهی', 'icon': '📦', 'tone': 'green'},
    {'id': 'owner_db_restore', 'section': 'admin_main', 'text': 'بازیابی از بکاپ', 'icon': '', 'tone': 'red'},
    {'id': 'owner_db_restore_go', 'section': 'admin_main', 'text': 'بله، بازیابی کن', 'icon': '', 'tone': 'red'},
    {'id': 'owner_dedicated_list', 'section': 'admin_main', 'text': 'ربات\u200cهای اختصاصی', 'icon': '🤖', 'tone': 'blue'},
    {'id': 'owner_discount_codes', 'section': 'admin_main', 'text': 'کدهای تخفیف', 'icon': '🎟', 'tone': 'blue'},
    {'id': 'owner_discount_create', 'section': 'admin_main', 'text': 'ساخت کد تخفیف', 'icon': '➕', 'tone': 'green'},
    {'id': 'owner_orders', 'section': 'admin_main', 'text': 'سفارش\u200cها', 'icon': '📊', 'tone': 'blue'},
    {'id': 'owner_orphan_bots', 'section': 'admin_main', 'text': 'بقیه\u200cی سلف\u200cهای بدون مالک', 'icon': '⚠️', 'tone': 'blue'},
    {'id': 'owner_payment_gateways', 'section': 'admin_main', 'text': 'کیف پول کریپتو و فاکتورها', 'icon': '💵', 'tone': 'blue'},
    {'id': 'owner_payments', 'section': 'admin_main', 'text': 'بررسی پرداخت\u200cها', 'icon': '💳', 'tone': 'blue'},
    {'id': 'owner_pricing', 'section': 'admin_main', 'text': 'قیمت\u200cگذاری', 'icon': '🏷', 'tone': 'blue'},
    {'id': 'owner_redeem_codes', 'section': 'admin_main', 'text': 'کدهای ردیم اشتراک', 'icon': '🎁', 'tone': 'blue'},
    {'id': 'owner_redeem_create', 'section': 'admin_main', 'text': 'ساخت کد ردیم', 'icon': '➕', 'tone': 'green'},
    {'id': 'owner_resellers', 'section': 'admin_main', 'text': 'بازگشت به لیست نماینده\u200cها', 'icon': '🔙', 'tone': 'blue'},
    {'id': 'owner_rollback_list', 'section': 'admin_main', 'text': 'لیست نسخه\u200cهای قابل بازگشت', 'icon': '↩️', 'tone': 'blue'},
    {'id': 'owner_self_backup', 'section': 'admin_main', 'text': 'بکاپِ ساعتیِ سلف\u200cها به گروه', 'icon': '🗂', 'tone': 'blue'},
    {'id': 'owner_self_backup_clear', 'section': 'admin_main', 'text': 'حذف گروه', 'icon': '⛔', 'tone': 'red'},
    {'id': 'owner_self_backup_set', 'section': 'admin_main', 'text': 'تنظیم گروه', 'icon': '✏️', 'tone': 'blue'},
    {'id': 'owner_self_backup_toggle', 'section': 'admin_main', 'text': 'ارسالِ ساعتی', 'icon': '', 'tone': 'blue'},
    {'id': 'owner_toggle_auto_update', 'section': 'admin_main', 'text': 'آپدیت خودکار: فعال', 'icon': '🟢', 'tone': 'blue'},
    {'id': 'owner_toggle_group_sub', 'section': 'admin_main', 'text': 'اشتراک دسته\u200cجمعی', 'icon': '👥', 'tone': 'blue'},
    {'id': 'owner_toggle_trial', 'section': 'admin_main', 'text': 'اعطایِ خودکار', 'icon': '', 'tone': 'blue'},
    {'id': 'owner_update', 'section': 'admin_main', 'text': 'آپدیت و ورژن', 'icon': '🔄', 'tone': 'green'},
    {'id': 'owner_update_apply', 'section': 'admin_main', 'text': 'اعمال آپدیت از گیت', 'icon': '📥', 'tone': 'green'},
    {'id': 'owner_update_check', 'section': 'admin_main', 'text': 'چک آپدیت', 'icon': '🔄', 'tone': 'blue'},
    {'id': 'owner_users', 'section': 'admin_main', 'text': 'لیست همه کاربران', 'icon': '📋', 'tone': 'blue'},
    {'id': 'premium_emoji_new', 'section': 'admin_main', 'text': 'کلید تازه', 'icon': '➕', 'tone': 'blue'},
    {'id': 'add', 'section': 'admin_accounts', 'text': 'افزودن اکانت', 'icon': '➕', 'tone': 'green'},
    {'id': 'admin_add', 'section': 'admin_accounts', 'text': 'افزودن ادمین', 'icon': '➕', 'tone': 'green'},
    {'id': 'admins', 'section': 'admin_accounts', 'text': 'مدیریت ادمین\u200cها', 'icon': '👥', 'tone': 'blue'},
    {'id': 'appear:*', 'section': 'admin_accounts', 'text': 'ظاهر و پروفایل', 'icon': '🎨', 'tone': 'blue'},
    {'id': 'cancel_wizard', 'section': 'admin_accounts', 'text': 'انصراف', 'icon': '❌', 'tone': 'plain'},
    {'id': 'codearm:*', 'section': 'admin_accounts', 'text': 'گوش\u200cدادن فعال است', 'icon': '👂', 'tone': 'blue'},
    {'id': 'codeget:*', 'section': 'admin_accounts', 'text': 'دریافت کد', 'icon': '📲', 'tone': 'green'},
    {'id': 'confirm_replace:*', 'section': 'admin_accounts', 'text': 'تایید — حذف سلف قبلی و لاگین مجدد', 'icon': '✅', 'tone': 'blue'},
    {'id': 'conn:*', 'section': 'admin_accounts', 'text': 'اتصال و پروکسی', 'icon': '🌐', 'tone': 'blue'},
    {'id': 'del_confirm:*', 'section': 'admin_accounts', 'text': 'حذف کامل اکانت', 'icon': '', 'tone': 'red'},
    {'id': 'disable:*', 'section': 'admin_accounts', 'text': 'توقف موقت سلف‌بات', 'icon': '', 'tone': 'plain'},
    {'id': 'edit_name:*', 'section': 'admin_accounts', 'text': 'تغییر اسم', 'icon': '✏️', 'tone': 'blue'},
    {'id': 'enable:*', 'section': 'admin_accounts', 'text': 'فعال\u200cسازی اکانت', 'icon': '', 'tone': 'green'},
    {'id': 'font_menu:*', 'section': 'admin_accounts', 'text': 'تغییر فونت', 'icon': '🔤', 'tone': 'blue'},
    {'id': 'list', 'section': 'admin_accounts', 'text': 'لیست اکانت\u200cها', 'icon': '📋', 'tone': 'blue'},
    {'id': 'proxy_off:*', 'section': 'admin_accounts', 'text': 'حذف پروکسی', 'icon': '🚫', 'tone': 'red'},
    {'id': 'proxy_skip_auth', 'section': 'admin_accounts', 'text': 'رد کن (بدون یوزرنیم/پسورد)', 'icon': '⏭', 'tone': 'blue'},
    {'id': 'proxy_start:*', 'section': 'admin_accounts', 'text': 'تنظیم پروکسی', 'icon': '🌐', 'tone': 'blue'},
    {'id': 'proxy_type:http', 'section': 'admin_accounts', 'text': 'پروکسی HTTP', 'icon': '', 'tone': 'blue'},
    {'id': 'proxy_type:socks4', 'section': 'admin_accounts', 'text': 'پروکسی SOCKS4', 'icon': '', 'tone': 'blue'},
    {'id': 'proxy_type:socks5', 'section': 'admin_accounts', 'text': 'پروکسی SOCKS5', 'icon': '', 'tone': 'blue'},
    {'id': 'send_msg:*', 'section': 'admin_accounts', 'text': 'ارسال پیام', 'icon': '📨', 'tone': 'blue'},
    {'id': 'send_target_me', 'section': 'admin_accounts', 'text': 'پیام‌های ذخیره‌شده خودش', 'icon': '📥', 'tone': 'blue'},
    {'id': 'sessions:*', 'section': 'admin_accounts', 'text': 'انصراف', 'icon': '', 'tone': 'plain'},
    {'id': 'sesspage:*:*', 'section': 'admin_accounts', 'text': 'صفحه\u200cی قبل', 'icon': '◀️', 'tone': 'plain'},
    {'id': 'status:*', 'section': 'admin_accounts', 'text': 'دیدن وضعیت کامل', 'icon': '📊', 'tone': 'blue'},
    {'id': 'tfa:*', 'section': 'admin_accounts', 'text': 'رمز دو مرحله\u200cای', 'icon': '🔐', 'tone': 'blue'},
    {'id': 'tfacancel:*', 'section': 'admin_accounts', 'text': 'لغو بازنشانی', 'icon': '', 'tone': 'plain'},
    {'id': 'tfachange:*', 'section': 'admin_accounts', 'text': 'تغییر رمز', 'icon': '🔑', 'tone': 'blue'},
    {'id': 'tfaemail:', 'section': 'admin_accounts', 'text': 'تغییر ایمیل', 'icon': '', 'tone': 'blue'},
    {'id': 'tfaemail:*', 'section': 'admin_accounts', 'text': 'تغییر ایمیل', 'icon': '📧', 'tone': 'blue'},
    {'id': 'tfaremove:*', 'section': 'admin_accounts', 'text': 'حذف رمز', 'icon': '🗑', 'tone': 'red'},
    {'id': 'wiz_resend_code', 'section': 'admin_accounts', 'text': 'ارسال مجدد کد', 'icon': '📤', 'tone': 'blue'},
    {'id': 'wizkey:del', 'section': 'admin_accounts', 'text': 'حذف', 'icon': '⌫', 'tone': 'red'},
    {'id': 'wizkey:ok', 'section': 'admin_accounts', 'text': 'تایید کد', 'icon': '✅', 'tone': 'green'},
    {'id': 'reseller_applications', 'section': 'reseller', 'text': 'بازخوانی', 'icon': '🔄', 'tone': 'blue'},
    {'id': 'reseller_approve:*', 'section': 'reseller', 'text': 'تأیید', 'icon': '✅', 'tone': 'green'},
    {'id': 'reseller_dedicated_bot', 'section': 'reseller', 'text': 'ربات اختصاصی', 'icon': '🤖', 'tone': 'blue'},
    {'id': 'reseller_reject:*', 'section': 'reseller', 'text': 'رد', 'icon': '❌', 'tone': 'red'},
    {'id': 'reseller_subs', 'section': 'reseller', 'text': 'وضعیت اشتراک\u200cها', 'icon': '⏳', 'tone': 'blue'},
    {'id': 'reseller_user_search_start', 'section': 'reseller', 'text': 'جستجو در مشتریانم', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'reporter:cat:fake', 'section': 'reporter', 'text': 'جعلی', 'icon': '🃏', 'tone': 'blue'},
    {'id': 'reporter:cat:scam', 'section': 'reporter', 'text': 'کلاهبرداری', 'icon': '🎭', 'tone': 'blue'},
    {'id': 'reporter:history', 'section': 'reporter', 'text': 'تاریخچه گزارش\u200cها', 'icon': '📜', 'tone': 'blue'},
    {'id': 'reporter:new', 'section': 'reporter', 'text': 'گزارش جدید', 'icon': '🎯', 'tone': 'green'},
    {'id': 'reporter:owner', 'section': 'reporter', 'text': 'تنظیمات ریپورتر (مالک)', 'icon': '⚙️', 'tone': 'blue'},
    {'id': 'reporter:owner:multi', 'section': 'reporter', 'text': 'چنداکانتهٔ همزمان', 'icon': '', 'tone': 'blue'},
    {'id': 'reporter:owner:toggle', 'section': 'reporter', 'text': 'ریپورتر روشن/خاموش', 'icon': '', 'tone': 'blue'},
    {'id': 'reporter:scope:msgs', 'section': 'reporter', 'text': 'همراه با پیام\u200cهای اخیر', 'icon': '📨', 'tone': 'blue'},
    {'id': 'reporter:scope:peer', 'section': 'reporter', 'text': 'فقط خودِ هدف', 'icon': '🎯', 'tone': 'blue'},
    {'id': 'reporter:stop', 'section': 'reporter', 'text': 'توقف', 'icon': '⛔', 'tone': 'plain'},
    {'id': 'reporter:ttype:channel', 'section': 'reporter', 'text': 'کانال', 'icon': '📡', 'tone': 'blue'},
    {'id': 'reporter:ttype:group', 'section': 'reporter', 'text': 'گروه', 'icon': '👥', 'tone': 'blue'},
    {'id': 'reporter:ttype:user', 'section': 'reporter', 'text': 'اکانت', 'icon': '👤', 'tone': 'blue'},
    {'id': 'announce_cancel', 'section': 'main_pages', 'text': 'انصراف', 'icon': '', 'tone': 'plain'},
    {'id': 'announce_send:go', 'section': 'main_pages', 'text': 'ارسال به همه', 'icon': '📨', 'tone': 'green'},
    {'id': 'announce_fmt:*', 'section': 'main_pages', 'text': 'قالب پیام همگانی', 'icon': '🎨', 'tone': 'blue'},
    {'id': 'cap_add_start', 'section': 'main_pages', 'text': 'اعطای مجوز به شخص', 'icon': '➕', 'tone': 'blue'},
    {'id': 'cap_choose_scope:*', 'section': 'main_pages', 'text': 'فعال\u200cکردن', 'icon': '✅', 'tone': 'green'},
    {'id': 'cap_confirm:*:*', 'section': 'main_pages', 'text': 'مشتریانِ خودم', 'icon': '👥', 'tone': 'blue'},
    {'id': 'cap_grant:*:*', 'section': 'main_pages', 'text': 'بله، اعطا کن', 'icon': '', 'tone': 'red'},
    {'id': 'cap_list', 'section': 'main_pages', 'text': 'مجوزهای حساس', 'icon': '🔐', 'tone': 'red'},
    {'id': 'cap_revoke:*:*', 'section': 'main_pages', 'text': 'سلبِ مجوز', 'icon': '⛔', 'tone': 'red'},
    {'id': 'cap_user:*', 'section': 'main_pages', 'text': 'انصراف', 'icon': '', 'tone': 'plain'},
    {'id': 'channel_confirm_save', 'section': 'main_pages', 'text': 'بله، اضافه کن', 'icon': '', 'tone': 'green'},
    {'id': 'channel_retry', 'section': 'main_pages', 'text': 'بررسی عضویت', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'cl_batch_dur:180', 'section': 'main_pages', 'text': '۱۸۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_batch_dur:30', 'section': 'main_pages', 'text': '۳۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_batch_dur:365', 'section': 'main_pages', 'text': '۳۶۵ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_batch_dur:90', 'section': 'main_pages', 'text': '۹۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_batch_type:account', 'section': 'main_pages', 'text': 'اشتراک کاربر', 'icon': '👤', 'tone': 'blue'},
    {'id': 'cl_batch_type:admin', 'section': 'main_pages', 'text': 'ادمین', 'icon': '🛡', 'tone': 'blue'},
    {'id': 'cl_batch_type:reseller', 'section': 'main_pages', 'text': 'نمایندگی', 'icon': '🤝', 'tone': 'blue'},
    {'id': 'cl_dur:180', 'section': 'main_pages', 'text': '۱۸۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_dur:30', 'section': 'main_pages', 'text': '۳۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_dur:365', 'section': 'main_pages', 'text': '۳۶۵ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_dur:90', 'section': 'main_pages', 'text': '۹۰ روز', 'icon': '', 'tone': 'blue'},
    {'id': 'cl_type:account', 'section': 'main_pages', 'text': 'اشتراک کاربر', 'icon': '👤', 'tone': 'blue'},
    {'id': 'cl_type:admin', 'section': 'main_pages', 'text': 'ادمین', 'icon': '🛡', 'tone': 'blue'},
    {'id': 'cl_type:reseller', 'section': 'main_pages', 'text': 'نمایندگی', 'icon': '🤝', 'tone': 'blue'},
    {'id': 'crypto_admin_cancel:*', 'section': 'main_pages', 'text': 'لغو', 'icon': '', 'tone': 'red'},
    {'id': 'crypto_cancel:*', 'section': 'main_pages', 'text': 'لغو این فاکتور کریپتویی', 'icon': '', 'tone': 'red'},
    {'id': 'crypto_invoices', 'section': 'main_pages', 'text': 'فاکتورهای کریپتویی / تایید دستی', 'icon': '🧾', 'tone': 'blue'},
    {'id': 'dbcap:*', 'section': 'main_pages', 'text': 'مجوز امنیت اکانت', 'icon': '🔐', 'tone': 'blue'},
    {'id': 'dbcap_grant:*', 'section': 'main_pages', 'text': 'فعال\u200cکردن', 'icon': '✅', 'tone': 'green'},
    {'id': 'dbcap_revoke:*', 'section': 'main_pages', 'text': 'غیرفعال\u200cکردن', 'icon': '⛔', 'tone': 'red'},
    {'id': 'dedicated_bot_buy', 'section': 'main_pages', 'text': 'ربات اختصاصی', 'icon': '🤖', 'tone': 'green'},
    {'id': 'dedicated_delete_go:*', 'section': 'main_pages', 'text': 'حذف کامل', 'icon': '', 'tone': 'red'},
    {'id': 'dedicated_extend:*', 'section': 'main_pages', 'text': 'تمدید', 'icon': '➕', 'tone': 'green'},
    {'id': 'dedicated_health:*', 'section': 'main_pages', 'text': 'بررسی سلامت', 'icon': '🔍', 'tone': 'blue'},
    {'id': 'dedicated_manage:*', 'section': 'main_pages', 'text': 'برگشت به ربات', 'icon': '↩️', 'tone': 'plain'},
    {'id': 'dedicated_pay:crypto', 'section': 'main_pages', 'text': 'پرداخت با تتر', 'icon': '💵', 'tone': 'green'},
    {'id': 'dedicated_revoke:*', 'section': 'main_pages', 'text': 'لغو دسترسی', 'icon': '', 'tone': 'red'},
    {'id': 'dedicated_toggle:*', 'section': 'main_pages', 'text': 'راه\u200cاندازی مجدد (پروسه خاموش است)', 'icon': '🔄', 'tone': 'green'},
    {'id': 'group_discount_set', 'section': 'main_pages', 'text': 'درصد تخفیف دسته\u200cجمعی', 'icon': '👥', 'tone': 'blue'},
    {'id': 'lic_filter:account', 'section': 'main_pages', 'text': 'اشتراک', 'icon': '👤', 'tone': 'green'},
    {'id': 'lic_filter:admin', 'section': 'main_pages', 'text': 'ادمین', 'icon': '🛡', 'tone': 'green'},
    {'id': 'lic_filter:all', 'section': 'main_pages', 'text': 'همه', 'icon': '', 'tone': 'green'},
    {'id': 'lic_filter:reseller', 'section': 'main_pages', 'text': 'نمایندگی', 'icon': '🤝', 'tone': 'green'},
    {'id': 'license_access', 'section': 'main_pages', 'text': 'لایسنس و دسترسی', 'icon': '🎫', 'tone': 'blue'},
    {'id': 'license_access_admins', 'section': 'main_pages', 'text': 'ادمین\u200cهای فعال', 'icon': '👑', 'tone': 'blue'},
    {'id': 'license_access_list', 'section': 'main_pages', 'text': 'لایسنس\u200cهای ساخته\u200cشده', 'icon': '📋', 'tone': 'green'},
    {'id': 'order_cancel:*', 'section': 'main_pages', 'text': 'لغو فاکتور', 'icon': '', 'tone': 'red'},
    {'id': 'orphan_manage:*', 'section': 'main_pages', 'text': 'مدیریت کامل سلف', 'icon': '⚙️', 'tone': 'blue'},
    {'id': 'orphan_own:*', 'section': 'main_pages', 'text': 'تعیین مالک', 'icon': '👤', 'tone': 'green'},
    {'id': 'plan_new', 'section': 'main_pages', 'text': 'پلن جدید', 'icon': '➕', 'tone': 'green'},
    {'id': 'redeem_delete:*', 'section': 'main_pages', 'text': 'حذف', 'icon': '🗑', 'tone': 'red'},
    {'id': 'self_backup_confirm_save', 'section': 'main_pages', 'text': 'بله، ذخیره کن', 'icon': '', 'tone': 'green'},
    {'id': 'start_send_phone', 'section': 'main_pages', 'text': 'ارسال شماره', 'icon': '📱', 'tone': 'green'},
    {'id': 'users_list:nosub:0', 'section': 'main_pages', 'text': 'بدون اشتراک', 'icon': '', 'tone': 'blue'},
    {'id': 'users_section_admins', 'section': 'main_pages', 'text': 'ادمین\u200cها و اپراتورها', 'icon': '👮', 'tone': 'blue'},
    {'id': 'users_section_direct', 'section': 'main_pages', 'text': 'اشتراک\u200cهای مستقیم (ربات اصلی)', 'icon': '👤', 'tone': 'blue'},
    {'id': 'users_section_resellers', 'section': 'main_pages', 'text': 'نمایندگان و زیرمجموعه', 'icon': '🤝', 'tone': 'blue'},
    {'id': 'hclose', 'section': 'nav', 'text': 'بستن پنل', 'icon': '', 'tone': 'red'},
    {'id': 'hl:*', 'section': 'nav', 'text': 'تغییر زبان (فارسی / انگلیسی)', 'icon': '🌐', 'tone': 'blue'},
    {'id': 'hpage:*', 'section': 'nav', 'text': 'قبلی', 'icon': '⬅️', 'tone': 'blue'},
    {'id': 'hpage_next:*', 'section': 'nav', 'text': 'بعدی ➡️', 'icon': '', 'tone': 'blue'},
    {'id': 'nav:back', 'section': 'nav', 'text': 'بازگشت', 'icon': '⬅️', 'tone': 'blue'},
    {'id': 'nav:home', 'section': 'nav', 'text': 'منوی اصلی', 'icon': '🏠', 'tone': 'blue'},
    {'id': 'nav:refresh', 'section': 'nav', 'text': 'بروزرسانی', 'icon': '🔄', 'tone': 'blue'},
    {'id': 'acc:*', 'section': 'admin_accounts', 'text': 'اکانت سلف', 'icon': '👤', 'tone': 'blue', 'dynamic': True},
    {'id': 'admin_del:*', 'section': 'admin_accounts', 'text': 'حذف ادمین', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'feat:*', 'section': 'admin_accounts', 'text': 'قابلیت\u200cها', 'icon': '⚡', 'tone': 'blue', 'dynamic': True},
    {'id': 'login_country:*', 'section': 'admin_accounts', 'text': 'کشور لاگین', 'icon': '🌐', 'tone': 'blue', 'dynamic': True},
    {'id': 'login_guard:*', 'section': 'admin_accounts', 'text': 'محافظ ورود', 'icon': '🔐', 'tone': 'blue', 'dynamic': True},
    {'id': 'sesskill:*', 'section': 'admin_accounts', 'text': 'بستن انتخاب\u200cشده\u200cها', 'icon': '✂️', 'tone': 'red', 'dynamic': True},
    {'id': 'sessterm:*', 'section': 'admin_accounts', 'text': 'بله، همه را ببند', 'icon': '✅', 'tone': 'red', 'dynamic': True},
    {'id': 'sesstog:*:*', 'section': 'admin_accounts', 'text': 'انتخاب سشن', 'icon': '📱', 'tone': 'blue', 'dynamic': True},
    {'id': 'sesswipe:*', 'section': 'admin_accounts', 'text': 'خروج از همه سشن\u200cها', 'icon': '🚪', 'tone': 'red', 'dynamic': True},
    {'id': 'tfago:*', 'section': 'admin_accounts', 'text': 'ادامه ورود دومرحله\u200cای', 'icon': '🔐', 'tone': 'green', 'dynamic': True},
    {'id': 'tfareset:*', 'section': 'admin_accounts', 'text': 'بازنشانی رمز دومرحله\u200cای', 'icon': '🔐', 'tone': 'red', 'dynamic': True},
    {'id': 'toggle:*:*', 'section': 'admin_accounts', 'text': 'روشن/خاموش قابلیت', 'icon': '⚡', 'tone': 'blue', 'dynamic': True},
    {'id': 'wizkey:*', 'section': 'admin_accounts', 'text': 'کلید عددی', 'icon': '🔢', 'tone': 'blue', 'dynamic': True},
    {'id': 'hcat:*:*', 'section': 'helper_tools', 'text': 'دسته ابزارها', 'icon': '🧰', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:bk:restore:*', 'section': 'helper_tools', 'text': 'بازیابی بکاپ', 'icon': '♻️', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:ck:font:*', 'section': 'helper_tools', 'text': 'فونت ساعت', 'icon': '🕐', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:kw:act:*', 'section': 'helper_tools', 'text': 'قانون کلمه\u200cای', 'icon': '💬', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:kw:del:*', 'section': 'helper_tools', 'text': 'حذف قانون', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'hf:kw:edit:*', 'section': 'helper_tools', 'text': 'ویرایش قانون', 'icon': '✏️', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:of:del:*', 'section': 'helper_tools', 'text': 'حذف متن آفلاین', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'hf:of:edit:*', 'section': 'helper_tools', 'text': 'ویرایش متن آفلاین', 'icon': '✏️', 'tone': 'blue', 'dynamic': True},
    {'id': 'hf:sc:cancel:*', 'section': 'helper_tools', 'text': 'لغو زمان\u200cبندی', 'icon': '🚫', 'tone': 'red', 'dynamic': True},
    {'id': 'hf:sf:offok', 'section': 'helper_tools', 'text': 'تأیید خاموش‌کردن سلف', 'icon': '⚪', 'tone': 'red', 'dynamic': True},
    {'id': 'hf:sf:offcancel', 'section': 'helper_tools', 'text': 'لغو خاموش‌کردن سلف', 'icon': '↩️', 'tone': 'plain', 'dynamic': True},
    {'id': 'hf:sf:tgl:*', 'section': 'helper_tools', 'text': 'تیک/سکوت/محافظ', 'icon': '⚡', 'tone': 'blue', 'dynamic': True},
    {'id': 'hfmtset:*:*', 'section': 'helper_tools', 'text': 'قالب پیام', 'icon': '🎨', 'tone': 'blue', 'dynamic': True},
    {'id': 'hrtadd:*', 'section': 'helper_tools', 'text': 'افزودن متن پاسخ', 'icon': '➕', 'tone': 'green', 'dynamic': True},
    {'id': 'hrtdel:*:*', 'section': 'helper_tools', 'text': 'حذف متن پاسخ', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'hrtedit:*:*', 'section': 'helper_tools', 'text': 'ویرایش متن پاسخ', 'icon': '✏️', 'tone': 'blue', 'dynamic': True},
    {'id': 'htrackerset', 'section': 'helper_tools', 'text': 'تنظیم ضد حذف و ادیت', 'icon': '🕵️', 'tone': 'blue', 'dynamic': True},
    {'id': 'htranslateset:out:*', 'section': 'helper_tools', 'text': 'زبان ترجمه', 'icon': '🌐', 'tone': 'green', 'dynamic': True},
    {'id': 'reporter:cancel', 'section': 'reporter', 'text': 'انصراف ریپورتر', 'icon': '🚫', 'tone': 'plain', 'dynamic': True},
    {'id': 'reporter:go', 'section': 'reporter', 'text': 'شلیک گزارش', 'icon': '🔥', 'tone': 'red', 'dynamic': True},
    {'id': 'reporter:owner:cap', 'section': 'reporter', 'text': 'سقف روزانه ریپورتر', 'icon': '±', 'tone': 'blue', 'dynamic': True},
    {'id': 'reporter:owner:dup', 'section': 'reporter', 'text': 'فاصله گزارش مجدد', 'icon': '±', 'tone': 'blue', 'dynamic': True},
    {'id': 'admin_users', 'section': 'admin_main', 'text': 'آمار کاربران', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'btntheme_icon:*', 'section': 'admin_main', 'text': 'آیکون دکمه', 'icon': '⭐', 'tone': 'blue', 'dynamic': True},
    {'id': 'btntheme_vis:*', 'section': 'admin_main', 'text': 'نمایش دکمه', 'icon': '👁', 'tone': 'blue', 'dynamic': True},
    {'id': 'channel_remove:*:*', 'section': 'admin_main', 'text': 'حذف کانال', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'crypto_wallet_del:*', 'section': 'admin_main', 'text': 'حذف کیف پول کریپتو', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'orphan_acc:*', 'section': 'admin_main', 'text': 'اکانت بدون مالک', 'icon': '👤', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_db_restore_cancel', 'section': 'admin_main', 'text': 'لغو بازیابی دیتابیس', 'icon': '🚫', 'tone': 'plain', 'dynamic': True},
    {'id': 'owner_rollback_go:*', 'section': 'admin_main', 'text': 'بازگشت به نسخه', 'icon': '↩️', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_rollback_page:*', 'section': 'admin_main', 'text': 'صفحه نسخه\u200cها', 'icon': '📄', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_tickets', 'section': 'admin_main', 'text': 'تیکت\u200cهای باز', 'icon': '📨', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_toggle_lang', 'section': 'admin_main', 'text': 'تغییر زبان', 'icon': '🌐', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_trial', 'section': 'admin_main', 'text': 'اشتراک آزمایشی', 'icon': '🎁', 'tone': 'blue', 'dynamic': True},
    {'id': 'owner_trial_days', 'section': 'admin_main', 'text': 'تعداد روزهای آزمایشی', 'icon': '📅', 'tone': 'blue', 'dynamic': True},
    {'id': 'pay_approve:*', 'section': 'admin_main', 'text': 'تایید پرداخت', 'icon': '✅', 'tone': 'green', 'dynamic': True},
    {'id': 'pay_reject:*', 'section': 'admin_main', 'text': 'رد پرداخت', 'icon': '🚫', 'tone': 'red', 'dynamic': True},
    {'id': 'premium_emoji_edit:*', 'section': 'admin_main', 'text': 'ویرایش ایموجی پرمیوم', 'icon': '✏️', 'tone': 'blue', 'dynamic': True},
    {'id': 'reseller_application:*', 'section': 'reseller', 'text': 'درخواست نمایندگی', 'icon': '👤', 'tone': 'blue', 'dynamic': True},
    {'id': 'reseller_customers:*', 'section': 'reseller', 'text': 'مشتریان نماینده', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'reseller_users', 'section': 'reseller', 'text': 'مشتریان من', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'role_del:*', 'section': 'admin_main', 'text': 'حذف دسترسی', 'icon': '🗑', 'tone': 'red', 'dynamic': True},
    {'id': 'ticket_unit:*', 'section': 'main_pages', 'text': 'تیکت', 'icon': '🎫', 'tone': 'blue', 'dynamic': True},
    {'id': 'user_acc:*:*', 'section': 'main_menu', 'text': 'اکانت سلف من', 'icon': '👤', 'tone': 'blue', 'dynamic': True},
    {'id': 'user_accounts:*', 'section': 'main_menu', 'text': 'همه سلف\u200cها', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'users_list:*:*', 'section': 'admin_main', 'text': 'صفحه کاربران', 'icon': '📄', 'tone': 'blue', 'dynamic': True},
    {'id': 'users_list:active:0', 'section': 'admin_main', 'text': 'کاربران فعال', 'icon': '🟢', 'tone': 'green', 'dynamic': True},
    {'id': 'users_list:all:0', 'section': 'admin_main', 'text': 'همه کاربران', 'icon': '👥', 'tone': 'blue', 'dynamic': True},
    {'id': 'users_list:expired:0', 'section': 'admin_main', 'text': 'کاربران منقضی', 'icon': '🔴', 'tone': 'red', 'dynamic': True},
    {'id': 'hb:*:*', 'section': 'helper_home', 'text': 'بخش پنل', 'icon': '🎛', 'tone': 'blue', 'dynamic': True},
    {'id': 'htoolspage:*', 'section': 'nav', 'text': 'صفحه ابزارها', 'icon': '📄', 'tone': 'blue', 'dynamic': True},
    {'id': 'wallet_buy:*', 'section': 'main_menu', 'text': 'خرید با کیف پول', 'icon': '👛', 'tone': 'green', 'dynamic': True},
    {'id': 'wallet_buy_agency', 'section': 'main_menu', 'text': 'خرید نمایندگی با کیف پول', 'icon': '🤝', 'tone': 'green', 'dynamic': True},
    {'id': 'hf:ci', 'section': 'helper_tools', 'text': 'آیدی عددی گروه/کانال', 'icon': '🪪', 'tone': 'blue'},
    {'id': 'hf:ci:add', 'section': 'helper_tools', 'text': 'گرفتن آیدی عددی', 'icon': '🪪', 'tone': 'green'},
]

BY_ID = {b["id"]: b for b in BUTTONS}
TONES = ("plain", "blue", "green", "red")


SECTION_TITLES = {s["id"]: s["title"] for s in SECTIONS}


def section_title(section_id):
    """عنوان فارسی بخش دکمه (برای ویرایشگرها)."""
    return SECTION_TITLES.get(str(section_id or ""), "بقیه دکمه‌ها")


def is_known_button(button_id):
    """آیا این شناسه دکمه ثبت‌شده رجیستری است؟ (الگوهای * هم معتبرند)"""
    return str(button_id or "") in BY_ID


def persian_label(button_id, default="دکمه"):
    """برچسب فارسی یک دکمه؛ شناسه انگلیسی هرگز به‌جای اسم نشان داده نمی‌شود."""
    btn = BY_ID.get(str(button_id or ""))
    if btn and str(btn.get("text") or "").strip():
        return str(btn["text"]).strip()
    return default


def list_buttons_for_editor(premium_icons=None):
    """همه دکمه‌ها برای ویرایشگر ادمین: اسم فارسی + بخش فارسی + شناسه.

    premium_icons: نگاشت اختیاری {button_id: custom_emoji_id} تا هر
    ردیف شناسه ایموجی پرمیوم فعلی خودش را هم داشته باشد. خروجی کپی
    است و BUTTONS اصلی را دست نمی‌زند؛ ترتیب همان ترتیب رجیستری است.
    """
    icons = premium_icons if isinstance(premium_icons, dict) else {}
    out = []
    for btn in BUTTONS:
        cid = icons.get(btn["id"])
        out.append({
            "id": btn["id"],
            "label": persian_label(btn["id"]),
            "text": persian_label(btn["id"]),
            "section": btn.get("section") or "",
            "section_title": section_title(btn.get("section")),
            "icon": btn.get("icon") or "",
            "tone": btn.get("tone") or "blue",
            "dynamic": bool(btn.get("dynamic")),
            "custom_emoji_id": str(cid) if cid not in (None, "") else None,
            "premium_emoji_id": str(cid) if cid not in (None, "") else None,
        })
    return out


def registry_payload():
    """خروجی آماده ویرایشگر مینی‌اپ (فقط ادمین از API می‌گیرد).

    هر دکمه علاوه بر فیلدهای قبلی، label و section_title فارسی دارد
    تا هیچ ویرایشگری مجبور نشود شناسه انگلیسی را به ادمین نشان دهد.
    """
    buttons = []
    for btn in BUTTONS:
        item = dict(btn)
        item["label"] = persian_label(btn["id"])
        item["section_title"] = section_title(btn.get("section"))
        buttons.append(item)
    return {"sections": SECTIONS, "buttons": buttons, "icons": ICONS}


def _route_candidates(route):
    """route واقعی -> کلیدهای رجیستری از دقیق تا الگوی *."""
    r = str(route or "")
    if r.startswith("o") and "|" in r:  # مهر مالک پنل کمکی
        head, _, tail = r.partition("|")
        if head[1:].isdigit():
            r = tail
    yield r
    parts = r.split(":")
    for i in range(len(parts) - 1, 0, -1):
        yield ":".join(parts[:i] + ["*"] * (len(parts) - i))
    if parts:
        yield parts[0] + ":*"


def override_for(route, saved):
    """override ذخیره‌شده ادمین برای این route (یا None)."""
    if not isinstance(saved, list):
        return None
    by_id = {}
    for b in saved:
        if isinstance(b, dict) and b.get("id"):
            by_id[str(b["id"])] = b
            legacy = LEGACY_IDS.get(str(b["id"]))
            if legacy:
                by_id.setdefault(legacy, b)
    for cand in _route_candidates(route):
        if cand in by_id:
            return by_id[cand]
    return None


def sanitize_buttons(saved):
    """فقط دکمه شناخته‌شده با مقادیر امن نگه داشته می‌شود."""
    out, seen = [], set()
    if not isinstance(saved, list):
        return out
    for b in saved[:600]:
        if not isinstance(b, dict):
            continue
        bid = str(b.get("id") or "")
        bid = LEGACY_IDS.get(bid, bid)
        if bid not in BY_ID or bid in seen:
            continue
        seen.add(bid)
        item = {"id": bid}
        text = str(b.get("text") or "").strip()[:64]
        if text:
            item["text"] = text
        if b.get("tone") in TONES:
            item["tone"] = b["tone"]
        icon = str(b.get("icon") or "").strip()[:16]
        if icon:
            item["icon"] = icon
        if isinstance(b.get("visible"), bool):
            item["visible"] = b["visible"]
        try:
            item["order"] = int(b.get("order"))
        except (TypeError, ValueError):
            pass
        out.append(item)
    return out

