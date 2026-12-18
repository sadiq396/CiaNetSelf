/* CiaNet Self Mini App ᵛ¹ˑ⁵ — دکمه تمام‌عرض «روشن / تاریک · فارسی / English»
   با قرص حالت فعلی؛ با زدن آن نوار باز می‌شود. زبان در دیتابیس مشترک
   ربات/مینی‌اپ ذخیره می‌شود (تغییر در یکی در دیگری دیده می‌شود) و
   localStorage فقط کش قبل از اولین نقاشی است. ترجمه روی متن‌های رابط
   اعمال می‌شود؛ دستورهای نقطه‌دار و متن کاربر دست نمی‌خورند. */
(function () {
  'use strict';
  var LS = { lang: 'cianet_lang', theme: 'cianet_theme' };
  function store(k, v) {
    try { if (v == null) return localStorage.getItem(k); localStorage.setItem(k, v); }
    catch (e) { if (v == null) return null; }
    try {
      var tg = window.Telegram && window.Telegram.WebApp;
      if (tg && tg.CloudStorage && tg.CloudStorage.setItem) tg.CloudStorage.setItem(k, v, function () {});
    } catch (e) {}
    return v;
  }
  var lang = store(LS.lang) === 'en' ? 'en' : 'fa';
  var theme = store(LS.theme) === 'light' ? 'light' : 'glass'; /* glass=تاریک شیشه‌ای، light=روشن شیشه‌ای */

  /* ── فرهنگ رابط کاربری: فارسی → English ── */
  var DICT = {
    "ساب رایگان و بدون محدودیت — روی لینک بزن تا کپی شود": "Free unlimited subscription — tap the link to copy",
    "هایی که در آن بازه هیچ فعالیتی نداشتند پیدا می‌شوند.": " with no activity in that period are found.",
    "گروه پیدا نشد یا اکانتت عضو آن نیست/به آن دسترسی ندارد.": "Group not found, or your account is not a member / has no access.",
    "انتخاب‌شده خارج شوی؟ ⚠️ این کار برگشت ندارد؛ برای": " selected? ⚠️ This cannot be undone; to",
    "موردهایی که می‌خواهی از آن‌ها خارج شوی را انتخاب کن:": "Select the ones you want to leave:",
    "در این بازه پیامی در گروه نبوده است.": "No messages in the group during this period.",
    "لینک گروه، @یوزرنیم یا آیدی عددی گروه را بگذار؛ سلف خودت پیام‌های بازه را می‌شمارد و نتیجه همین‌جا می‌آید. فقط گروهی که اکانتت عضو آن است یا به آن دسترسی دارد.": "Paste the group link, @username or numeric ID; your self counts messages in the period and the result appears here. Only groups your account is a member of or can access.",
    "اول فهرست را می‌بینی، موردها را خودت انتخاب می‌کنی و فقط": "You see the list first, select items yourself, and only",
    "اطلاعات واردشده درست نیست؛ دوباره چک کن": "The entered information is not correct; check again",
    "متن را بنویس تا پیش‌نمایش با قالب‌های انتخابی اینجا": "Write the text to preview it here with the selected formats",
    'placeholder="متن پیام همگانی… (اگر عکس باشد متن اختیاری است)">': 'Broadcast text… (optional if a photo is attached)',
    "عکس (اختیاری — متن یا عکس، یکی کافی است)": "Photo (optional — text or photo, one is enough)",
    "پیام همگانی انتخاب‌شده از تاریخچه حذف شود؟ برگشت ندارد.": "Delete the selected broadcasts from history? This cannot be undone.",
    "این پیام همگانی از تاریخچه حذف شود؟ برگشت ندارد.": "Delete this broadcast from history? This cannot be undone.",
    "موقعیت پیدا نشد؛ اجازه موقعیت را بررسی کن و دوباره تلاش کن.": "Location not found; check location permission and try again.",
    "از تنظیمات تلگرام/گوشی، اجازه موقعیت را برای این مینی‌اپ روشن کن.": "Turn on location permission for this Mini App in Telegram/phone settings.",
    "موقعیت در این دستگاه در دسترس نیست؛ شهر را جستجو کن.": "Location is not available on this device; search for a city.",
    "نیتت را نگه دار؛ غزل و تعبیرش دارد می‌آید.": "Hold your intention; the ghazal and its interpretation are coming.",
    "موقعیت پیدا نشد؛ دوباره تلاش کن یا شهر را جستجو کن.": "Location not found; try again or search for a city.",
    "توقف تست": "Stop test",
    "تست متوقف شد": "Test stopped",
    "باز کردن تنظیمات": "Open settings",
    "اجازه موقعیت داده نشد؛ برای دیدن آب‌وهوای شهر خودت، اجازه موقعیت را روشن کن.": "Location permission was denied; turn it on to see your city weather.",
    "در حال جستجوی موقعیت شما": "Finding your location",
    "موقعیت پیدا شد؛ در حال گرفتن آب‌وهوای شهر شما…": "Location found; loading your city weather…",
    "خاموش کردن سلف": "Turn off self",
    "سلف خاموش شود؟ تا وقتی دوباره روشنش نکنی هیچ قابلیت سلفی کار نمی‌کند.": "Turn the self off? No self feature will work until you turn it back on.",
    "خاموش است — هیچ قابلیت سلفی کار نمی‌کند": "Off — no self feature works",
    "علاقه‌مندی‌ها": "Favorites",
    "به‌روزرسانی زنده هر 1 ثانیه": "Live update every 1 second",
    "در حال گرفتن فال…": "Taking your fal…",
    "کمی صبر کن؛ سرور فال در حال بیدار شدن است و اولین فال دیرتر می‌آید.": "Please wait; the fal server is waking up and the first fal takes longer.",
    "پاک کردن": "Clear",
    "کپی شد": "Copied",
    "آپدیت تازه روی GitHub هست؛ با دکمه «اعمال آپدیت» نصب می‌شود.": "A new update is on GitHub; install it with the Apply update button.",
    "روشن است — دستورها و قابلیت‌ها کار می‌کنند": "On — commands and features work",
    "خاموش است — دستورهای سلف اجرا نمی‌شوند": "Off — self commands do not run",
    "به‌روز هستی؛ آپدیت تازه‌ای روی GitHub نیست.": "You are up to date; no new update on GitHub.",
    "کنترل کامل هر کاربر: اشتراک، کیف پول، بن و پیام": "Full control of each user: subscription, wallet, ban and message",
    "با یک تایید، کل سهمیه باقی‌مانده امروز پشت‌سرهم روی همین هدف ارسال می‌شود و همان هدف تا پایان فاصله گزارش مجدد قابل گزارش نیست. گزارش مکرر می‌تواند موجب محدودشدن اکانت شود — با مسئولیت خودت.": "With one confirmation, today's whole remaining quota is sent to this target in a row, and the same target cannot be reported again until the re-report interval ends. Repeated reporting may limit your account — at your own responsibility.",
    "ایموجی یا آیدی ایموجی پرمیوم را وارد کن": "Enter an emoji or a premium emoji ID",
    "آیدی ایموجی متحرک را از تلگرام پرمیوم بگیر؛ اگر خالی بماند، ایموجی معمولی بالا روی دکمه می‌نشیند.": "Get the animated emoji ID from Telegram Premium; if left empty, the normal emoji above sits on the button.",
    "مبدل ارز — دلار، افغانی، تومان و کریپتو": "Currency converter — dollar, afghani, toman and crypto",
    "آخرین نسخه sadiq396/CiaNetSelf (شاخه main) روی سرور اعمال شود؟ سرویس ممکن است ری‌استارت شود.": "Apply the latest sadiq396/CiaNetSelf (main branch) to the server? The service may restart.",
    "کانال، گروه یا اکانت جعلی و کلاهبردار را گزارش می‌کند؛ هدف و دلیل (کلاهبرداری یا جعلی) را انتخاب کن و وضعیت گزارش را همین‌جا ببین. در مینی‌اپ از ابزارها ← ریپورتر و در پنل ربات هم هست.": "Reports a fake or scam channel, group or account; choose the target and reason (scam or fake) and see the report status here. In the Mini App under Tools → Reporter, and in the bot panel too.",
    "اتصال Git سرور را وصل کن تا چک و آپدیت کار کند.": "Connect the server Git link so check and update work.",
    "سلف هنوز فعال نشده — اول از ربات اصلی فعالش کن": "Self is not activated yet — activate it from the main bot first",
    "منبع آپدیت وصل است؛ برای دیدن آخرین وضعیت «چک آپدیت» را بزن.": "Update source is connected; tap Check update to see the latest status.",
    "ریپورتر — گزارش اکانت جعلی و کلاهبردار": "Reporter — report fake and scam accounts",
    "فال حافظ فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.": "Hafez Fal is unavailable right now; try again in a few moments.",
    "منبع آپدیت GitHub از پیش تنظیم است، ولی سرور هنوز به این مخزن وصل نیست؛": "The GitHub update source is preset, but the server is not connected to this repository yet;",
    "شهر را جستجو کن تا دقیق نشان داده شود": "Search for your city to show it exactly",
    "ساعت کابل و تهران، فونت ساعت و قالب 12/24": "Kabul and Tehran time, clock font and 12/24 format",
    "ریپورتر": "Reporter",
    "گزارش کانال، گروه یا اکانت جعلی و کلاهبردار": "Report a fake or scam channel, group or account",
    "ریپورتر غیرفعال است": "Reporter is disabled",
    "این بخش فعلا توسط مدیریت غیرفعال شده است.": "This section is currently disabled by management.",
    "سهمیه امروز": "Today's quota",
    "فاصله گزارش مجدد همان هدف": "Re-report interval for the same target",
    "ارسال چنداکانته همزمان": "Simultaneous multi-account sending",
    "در صف اجرا": "Queued",
    "انجام شد": "Done",
    "متوقف شد": "Stopped",
    "توقف گزارش": "Stop report",
    "به‌روزرسانی وضعیت": "Refresh status",
    "گزارش جدید": "New report",
    "نوع هدف": "Target type",
    "کانال": "Channel",
    "گروه": "Group",
    "اکانت": "Account",
    "هدف (@یوزرنیم، لینک یا آیدی عددی)": "Target (@username, link or numeric ID)",
    "دسته گزارش": "Report category",
    "کلاهبرداری": "Scam",
    "جعلی": "Fake",
    "محدوده": "Scope",
    "فقط خود هدف": "Target only",
    "همراه با پیام‌های اخیر (شواهد)": "With recent messages (evidence)",
    "با یک تایید، کل سهمیه باقی‌مانده امروز پشت‌سرهم روی همین هدف شلیک می‌شود و همان هدف تا پایان فاصله گزارش مجدد قابل گزارش نیست. گزارش مکرر می‌تواند موجب محدودشدن اکانت شود — با مسئولیت خودت.": "One confirmation fires your whole remaining daily quota at this target, and it cannot be reported again until the interval ends. Repeated reporting can limit your account — at your own risk.",
    "ارسال گزارش": "Send report",
    "درخواست‌های اخیر": "Recent requests",
    "درخواستی ثبت نشده.": "No requests yet.",
    "تاریخچه گزارش‌ها": "Report history",
    "هنوز گزارشی ثبت نشده است.": "No reports yet.",
    "هدف گزارش را وارد کن": "Enter the report target",
    "تایید نهایی گزارش": "Final report confirmation",
    "کل سهمیه باقی‌مانده امروز روی همین هدف شلیک شود؟": "Fire the whole remaining daily quota at this target?",
    "درخواست گزارش ثبت شد": "Report request queued",
    "گزارش در حال اجرا متوقف شود؟": "Stop the running report?",
    "درخواست توقف ثبت شد": "Stop request recorded",
    "ساعت": "hours",
    "اشتراک گروهی": "Group subscription",
    "خرید چندنفره با تخفیف برای گروه": "Multi-seat purchase with a group discount",
    "خرید گروهی در دسترس نیست": "Group purchase is not available",
    "پلن پایه": "Base plan",
    "تعداد نفرات (با خودت)": "Seats (including you)",
    "مبلغ کل با تخفیف": "Total with discount",
    "تومان (معادل تتری در فاکتور)": "Toman (USDT equivalent on the invoice)",
    "شبکه تتر": "Tether network",
    "ساخت فاکتور تتر": "Create Tether invoice",
    "هنوز پرداختی دیده نشده — چند لحظه بعد دوباره بررسی کن": "No payment seen yet — check again shortly",
    "پرداخت تایید و فعال شد": "Payment confirmed and activated",
    "انقضای فاکتور": "Invoice expiry",
    "ربات اختصاصی من": "My dedicated bot",
    "ساخت و مدیریت ربات اختصاصی خودت": "Create and manage your own dedicated bot",
    "هنوز ربات اختصاصی نداری.": "You have no dedicated bot yet.",
    "ساخت ربات اختصاصی": "Create dedicated bot",
    "توکن ربات از BotFather": "Bot token from BotFather",
    "آیدی عددی مالک ربات (خالی = خودت)": "Bot owner numeric ID (empty = you)",
    "ثبت و ساخت فاکتور": "Register and create invoice",
    "توکن ربات را وارد کن": "Enter the bot token",
    "درخواست ربات با این توکن ثبت و فاکتور تتر ساخته شود؟": "Register the bot request with this token and create a Tether invoice?",
    "وضعیت اجرای این ربات عوض شود؟": "Change this bot's running state?",
    "داشبورد نمایندگی": "Reseller dashboard",
    "مشتری‌ها، وضعیت اشتراک و ساخت لایسنس": "Customers, subscription status and license creation",
    "مشتری‌های من": "My customers",
    "اشتراک فعال": "Active subscription",
    "ساخت لایسنس اکانت": "Create account license",
    "مدت (روز)": "Duration (days)",
    "تعداد استفاده هر کد": "Uses per code",
    "تعداد کد": "Number of codes",
    "ساخت لایسنس": "Create license",
    "لایسنس‌های من": "My licenses",
    "لایسنسی ساخته نشده.": "No licenses created yet.",
    "برای کپی روی کد بزن.": "Tap the code to copy it.",
    "مشتری‌ها و وضعیت اشتراک": "Customers and subscription status",
    "مشتری‌ای پیدا نشد.": "No customers found.",
    "بدون اشتراک فعال": "No active subscription",
    "لایسنس اکانت با این مشخصات ساخته شود؟": "Create an account license with these settings?",
    "لایسنس ساخته شد": "License created",
    "دسترسی نداری": "No access",
    "مشتری‌ها و ساخت لایسنس فقط برای نماینده‌هاست.": "Customers and license creation are for resellers only.",
    "نمایندگی": "Reseller",
    "سطح و زیردست‌های نمایندگی": "Reseller level and downline",
    "مدیریت کامل این اکانت": "Manage this account fully",
    "بدون مالک": "No owner",
    "اکانت سلف": "Self account",
    "اکانتی انتخاب نشده.": "No account selected.",
    "قابلیت‌ها": "Features",
    "قابلیت اکانت عوض شد": "Account feature changed",
    "وضعیت اکانت عوض شد": "Account state changed",
    "این اکانت فعال شود؟": "Enable this account?",
    "این اکانت کامل متوقف شود؟": "Fully stop this account?",
    "ظاهر: اسم پایه و فونت ساعت": "Appearance: base name and clock font",
    "اسم پایه": "Base name",
    "ذخیره اسم پایه": "Save base name",
    "اسم پایه ذخیره شد": "Base name saved",
    "فونت ساعت": "Clock font",
    "ذخیره فونت": "Save font",
    "فونت ذخیره شد": "Font saved",
    "پروکسی اتصال": "Connection proxy",
    "پروکسی تنظیم نشده است.": "No proxy configured.",
    "نوع پروکسی": "Proxy type",
    "آدرس پروکسی": "Proxy address",
    "پورت پروکسی": "Proxy port",
    "نام کاربری پروکسی (اختیاری)": "Proxy username (optional)",
    "رمز پروکسی (اختیاری)": "Proxy password (optional)",
    "ذخیره پروکسی و ری‌استارت اکانت": "Save proxy and restart account",
    "حذف پروکسی": "Remove proxy",
    "پروکسی ذخیره و اکانت با پروکسی جدید ری‌استارت شود؟": "Save the proxy and restart the account with it?",
    "پروکسی ذخیره شد": "Proxy saved",
    "پروکسی حذف و اکانت بدون پروکسی ری‌استارت شود؟": "Remove the proxy and restart the account without it?",
    "پروکسی حذف شد": "Proxy removed",
    "ارسال پیام با این اکانت": "Send a message with this account",
    "مقصد (آیدی عددی، @یوزرنیم یا me برای پیام‌های ذخیره‌شده)": "Destination (numeric ID, @username, or me for Saved Messages)",
    "متن پیام": "Message text",
    "ارسال پیام": "Send message",
    "مقصد و متن پیام را وارد کن": "Enter destination and message text",
    "این پیام از طرف همین اکانت سلف ارسال شود؟": "Send this message from this self account?",
    "نشست‌ها و رمز دو مرحله‌ای": "Sessions and two-step password",
    "فقط مالک سیستم یا کاربر دارای مجوز امنیت اکانت؛ نقش ادمین به‌تنهایی کافی نیست.": "System owner or account-security grantee only; the admin role alone is not enough.",
    "نمایش نشست‌های فعال": "Show active sessions",
    "بستن همه نشست‌های دیگر": "Close all other sessions",
    "وضعیت رمز دو مرحله‌ای": "Two-step password status",
    "رمز فعلی دو مرحله‌ای": "Current two-step password",
    "رمز جدید دو مرحله‌ای": "New two-step password",
    "راهنمای رمز جدید (اختیاری)": "New password hint (optional)",
    "تغییر رمز دو مرحله‌ای": "Change two-step password",
    "حذف رمز دو مرحله‌ای": "Remove two-step password",
    "ایمیل بازیابی جدید": "New recovery email",
    "تغییر ایمیل بازیابی": "Change recovery email",
    "درخواست بازنشانی رمز (بدون رمز فعلی)": "Request password reset (without current password)",
    "لغو درخواست بازنشانی": "Cancel reset request",
    "در حال اجرا با سلف همین اکانت…": "Running with this account's self…",
    "هنوز نتیجه نیامده — سلف شاید خاموش است؛ بعدا دوباره بررسی کن.": "No result yet — the self may be off; check again later.",
    "درخواست ثبت شد": "Request queued",
    "محافظت Anti-Ban": "Anti-Ban protection",
    "این اکانت شماره غیرایرانی یا نامشخص دارد و این عملیات خطرناک است. با تایید اضافه ادامه می‌دهی؟": "This account has a non-Iranian or unknown number and this action is risky. Continue with extra confirmation?",
    "دستگاه": "Device",
    "نشستی پیدا نشد.": "No sessions found.",
    "بستن نشست‌های انتخاب‌شده": "Close selected sessions",
    "نشستی انتخاب نشده است": "No session selected",
    "نشست‌ها": "Sessions",
    "نشست‌های انتخاب‌شده بسته شوند؟": "Close the selected sessions?",
    "همه نشست‌های دیگر این اکانت بسته شوند؟ نشست فعلی سلف می‌ماند.": "Close all other sessions of this account? The current self session stays.",
    "رمز دو مرحله‌ای": "Two-step password",
    "راهنمای رمز": "Password hint",
    "ایمیل بازیابی": "Recovery email",
    "الگوی ایمیل": "Email pattern",
    "پایان انتظار بازنشانی": "Reset wait ends",
    "دارد": "Yes",
    "رمز دو مرحله‌ای این اکانت عوض شود؟": "Change this account's two-step password?",
    "رمز دو مرحله‌ای این اکانت حذف شود؟ امنیت اکانت کمتر می‌شود.": "Remove this account's two-step password? Account security will be lower.",
    "ایمیل بازیابی این اکانت عوض شود؟": "Change this account's recovery email?",
    "بازنشانی رمز": "Password reset",
    "درخواست بازنشانی رمز ثبت شود؟ بعد از دوره انتظار تلگرام رمز حذف می‌شود.": "Submit a password reset request? Telegram removes the password after the waiting period.",
    "تعیین مالک سلف بدون مالک": "Assign owner to ownerless self",
    "آیدی عددی یا @یوزرنیم مالک": "Owner numeric ID or @username",
    "تعیین مالک": "Assign owner",
    "آیدی عددی یا یوزرنیم مالک را وارد کن": "Enter the owner numeric ID or username",
    "این سلف به این کاربر وصل شود؟": "Attach this self to this user?",
    "مالک تعیین شد": "Owner assigned",
    "حذف اکانت": "Delete account",
    "حذف کامل این سلف و فایل سشن؛ برگشت ندارد.": "Fully delete this self and its session file; no undo.",
    "حذف کامل اکانت": "Delete account fully",
    "این سلف و فایل سشنش کامل حذف شود؟ برگشت ندارد.": "Fully delete this self and its session file? No undo.",
    "حذف اکانت ثبت شد": "Account deletion recorded",
    "انجام شد.": "Done.",
    "ناموفق بود.": "It failed.",
    "بکاپ ساعتی سلف": "Hourly self backup",
    "گروه مقصد بکاپ ساعتی سشن‌های سلف": "Destination group for hourly self-session backup",
    "هر ساعت سر ساعت، فایل فقط-سشن رمزگذاری‌شده سلف‌ها به این گروه ارسال می‌شود. ربات باید عضو گروه باشد.": "Every hour on the hour, an encrypted sessions-only file is sent to this group. The bot must be a member.",
    "گروه مقصد": "Destination group",
    "تنظیم نشده": "Not set",
    "وضعیت بکاپ ساعتی": "Hourly backup status",
    "آیدی عددی گروه": "Group numeric ID",
    "در مینی‌اپ فوروارد از گروه ممکن نیست؛ آیدی عددی گروه را وارد کن تا با تلگرام بررسی و ذخیره شود.": "Forwarding from the group is not possible in the Mini App; enter the numeric group ID to verify it with Telegram and save.",
    "بررسی و ذخیره گروه": "Verify and save group",
    "بکاپ ساعتی روشن باشد": "Hourly backup on",
    "حذف گروه بکاپ": "Remove backup group",
    "آیدی عددی گروه را وارد کن": "Enter the numeric group ID",
    "گروه بکاپ ساعتی ذخیره شد": "Hourly backup group saved",
    "وضعیت بکاپ ساعتی عوض شد": "Hourly backup state changed",
    "گروه بکاپ حذف و بکاپ ساعتی خاموش شود؟": "Remove the backup group and turn hourly backup off?",
    "گروه بکاپ حذف شد": "Backup group removed",
    "بازگشت به این نسخه": "Roll back to this version",
    "بازگشت به نسخه قبلی": "Roll back to previous version",
    "بایت": "bytes",
    "نسخه فعلی اول بکاپ گرفته می‌شود، بعد این نسخه اعمال و سرویس‌ها ری‌استارت می‌شوند. ادامه می‌دهی؟": "The current version is backed up first, then this version is applied and services restart. Continue?",
    "تاس، دارت، بسکتبال، فوتبال و اسلات تضمینی": "Guaranteed dice, darts, basketball, football & slots",
    "بازی‌های تضمینی؛ دستور را در چت خودت بفرست، روی هر دستور بزنی کپی می‌شود.": "Guaranteed games; send the command in your own chat — tap a command to copy it.",
    "ارسال تکراری کنترل‌شده با فاصله مجاز 5 تا 1440 دقیقه. اول روی پیام موردنظر ریپلای بزن و «.انتخاب تبچی 10» را بفرست؛ بعد همین‌جا روشن/خاموشش کن — وضعیت با پنل و دستور نقطه‌دار یکی است.": "Controlled repeat-send every 5–1440 minutes. First reply to the target message with the select command, then toggle it here — one shared state with the panel and dot commands.",
    "ادمین‌ها، نماینده‌ها و درخواست‌های نمایندگی": "Admins, resellers and reseller applications",
    "درصد تخفیف اشتراک دسته‌جمعی (0 تا 50)": "Group subscription discount percent (0–50)",
    "روی پیام موردنظر ریپلای بزن و دستور را بفرست؛ فقط در Saved Messages یا پیوی خودت کار می‌کند، بین هر ارسال وقفه ضدبن هست و سقف هر بار 1000 چت است.": "Reply to the target message and send the command; it only works in Saved Messages or your own PM, with anti-ban pauses and a 1000-chat cap per run.",
    "فوروارد به همه پیوی‌ها یا گروه‌های خودت": "Forward to all your own PMs or groups",
    "همان وضعیت مشترک مینی‌اپ، پنل ربات و دستور «.وضعیت».": "The same shared status as the Mini App, bot panel and status command.",
    "بازی‌ها": "Games",
    "ارسال دسته‌جمعی": "Broadcast to my chats",
    "همه تنظیمات فعلی در یک نگاه": "All current settings at a glance",
    "نقش‌ها و نمایندگی": "Roles & resellers",
    "تنظیمات ریپورتر": "Reporter settings",
    "سوییچ، سقف روزانه و آمار ریپورتر": "Reporter switch, daily cap and stats",
    "فعال‌سازی با لایسنس": "Activate with license",
    "سفارش‌های من": "My orders",
    "ویرایش اطلاعات سلف": "Edit self info",
    "ذخیره اطلاعات": "Save info",
    "تبچی روشن باشد": "Tabchi on",
    "فاصله ارسال (دقیقه)": "Send interval (minutes)",
    "ذخیره فاصله": "Save interval",
    "پیام انتخاب شده است": "Message selected",
    "هنوز پیامی انتخاب نشده": "No message selected yet",
    "حذف نقش": "Remove role",
    "تأیید نمایندگی": "Approve reseller",
    "درخواست‌های نمایندگی": "Reseller applications",
    "ریپورتر روشن باشد": "Reporter on",
    "چنداکانته همزمان": "Multi-account at once",
    "سقف روزانه هر کاربر": "Daily cap per user",
    "فاصله گزارش مجدد همان هدف (ساعت)": "Re-report interval for same target (hours)",
    "فعال‌سازی اکانت": "Enable account",
    "توقف کامل اکانت": "Stop account fully",
    "غیرفعال کن": "Deactivate",
    'ساعت کابل/تهران، فونت ساعت و قالب 12/24': 'Kabul/Tehran clock, clock font and 12/24 format',
    'خانه': 'Home', 'بازار': 'Market', 'ابزارها': 'Tools', 'راهنما': 'Help', 'پروفایل': 'Profile',
    'مینی‌اپ': 'Mini App', 'مینی‌اپ سلف': 'Self Mini App', 'مینی‌اپ شیشه‌ای': 'Glassy Mini App',
    'اعلان‌ها و کدهای هدیه': 'Notifications & gift codes', 'اعلان‌ها': 'Notifications', 'اعلان': 'Notification',
    'انصراف': 'Cancel', 'تایید': 'Confirm', 'تایید کد': 'Confirm code', 'تایید و کپی': 'Confirm & copy',
    'تایید و فعال‌سازی': 'Confirm & activate', 'تایید شماره': 'Confirm number',
    '‹ بازگشت': '‹ Back', 'بازگشت': 'Back', 'در حال بارگذاری…': 'Loading…', 'خطا': 'Error',
    'ارتباط با سرور برقرار نشد': 'Could not reach the server', 'خطای سرور': 'Server error',
    'کابل': 'Kabul', 'تهران': 'Tehran', '24 ساعته': '24-hour', '12 ساعته': '12-hour',
    'افغانستان — کابل': 'Afghanistan — Kabul', 'ایران — تهران': 'Iran — Tehran',
    'وضعیت سلف': 'Self status', 'سلف فعال است': 'Self is active', 'سلف فعال نیست': 'Self is not active',
    '● سلف فعال است': '● Self active', '● سلف فعال نیست': '● Self inactive',
    'فعال': 'Active', 'غیرفعال': 'Inactive', 'اشتراک': 'Subscription', 'روز': 'days',
    'موجودی کیف پول': 'Wallet balance', 'موجودی من': 'My balance',
    'کیف پول، خرید اشتراک و کد هدیه': 'Wallet, subscription & gift codes',
    'سلف': 'Self', 'روشن/خاموش، قالب پیام، حضور و ترجمه': 'On/off, message format, presence & translate',
    'ساعت و ترجمه': 'Clock & translate', 'ساعت کابل/تهران و ترجمه خودکار': 'Kabul/Tehran clock & auto-translate',
    'همه قابلیت‌ها در یک جا': 'All features in one place',
    'پشتیبانی و تیکت': 'Support & tickets', 'ارسال تیکت با عکس و پیگیری': 'Send a ticket with photo & track it',
    'پنل مدیریت / ادمین': 'Admin panel', 'پنل ادمین': 'Admin panel', 'امنیت و سیستم': 'Security & system', 'تنظیمات و ظاهر': 'Settings & appearance', 'سلف‌ها و ربات‌ها': 'Selfs & bots', 'مالی و فروش': 'Finance & sales', 'کاربران و پشتیبانی': 'Users & support',
    'دسترسی کامل: کاربران، تیکت، مالی، تنظیمات و همه‌چیز': 'Full access: users, tickets, finance, settings and everything',
    'دسترسی کامل به همه‌چیز': 'Full access to everything',
    '● ادمین — دسترسی کامل': '● Admin — full access', 'مدیریت کامل کاربران و سیستم': 'Full user & system management',
    'سلف هنوز فعال نیست': 'Self is not activated yet',
    'سلف فعال نیست': 'Self is not activated',
    'سلف فعال نیست — از ربات اصلی فعالش کن، مینی‌اپ خودش فعال می‌شود. اینجا شماره خواسته نمی‌شود.': 'Self is not activated — activate it from the main bot and the Mini App activates itself. No phone number is asked here.',
    'فعال‌سازی از ربات': 'Activate from the bot',
    'سلف فعال نیست — از ربات فعالش کن': 'Self is not activated — activate it from the bot',
    'برای فعال‌سازی به ربات اصلی برو و آنجا لاگین کن. ': 'Go to the main bot and log in there to activate. ',
    'مینی‌اپ شماره نمی‌خواهد؛ وقتی سلف از ربات فعال شد، اینجا هم ': 'The Mini App does not ask for a phone number; once the self is activated from the bot, here too ',
    'مینی‌اپ شماره نمی‌خواهد؛ وقتی سلف از ربات فعال شد، اینجا هم': 'The Mini App does not ask for a phone number; once the self is activated from the bot, here too',
    'برای فعال‌سازی به ربات اصلی برو و آنجا لاگین کن.': 'Go to the main bot and log in there to activate.',
    'خودش فعال می‌شود و کنترل سلف باز می‌شود.': 'it activates itself and self control opens.',
    'رفتن به ربات اصلی و فعال‌سازی': 'Go to the main bot and activate',
    'فعال کردم، دوباره چک کن': 'I activated it, check again',
    'هنوز فعال نیست — اول از ربات فعال کن': 'Still not activated — activate from the bot first',
    'ساعت سلف': 'Self clock',
    'ساعت کابل و تهران، فونت ساعت و قالب 12/24 همین‌جا داخل ساعت سلف است.': 'Kabul and Tehran time, clock font and 12/24 format are right here inside the self clock.',
    'تایم کابل/تهران، فونت ساعت و ترجمه': 'Kabul/Tehran time, clock font and translation',
    'سلف هنوز فعال نیست — با شماره فعالش کن': 'Self is not activated yet — activate it with your number',
    'خواندن تنظیمات ذخیره‌شده گروه': 'Load saved group settings',
    'تنظیمات ذخیره‌شده گروه خوانده شد': 'Saved group settings loaded',
    'برای کنترل سلف اول شماره را وارد و فعال کن.': 'Enter your number and activate your self first.',
    'فعال‌سازی سلف': 'Activate self',
    'کنترل سلف': 'Self control', 'روشن و خاموش کردن سلف': 'Turn your self on or off',
    'قالب پیام': 'Message format', 'نقل‌قول، بولد و بقیه — در همه چت‌ها': 'Quote, bold & more — in every chat',
    'حضور آنلاین/آفلاین': 'Online/offline presence', 'همیشه آنلاین، همیشه آفلاین یا عادی': 'Always online, always offline or normal',
    'ترجمه خودکار': 'Auto-translate', 'انتخاب زبان ارسال و ریپلای': 'Choose send & reply languages',
    'دوست و دشمن': 'Friends & enemies', 'متن‌های پاسخ قابل ویرایش': 'Editable reply texts',
    'منشی خودکار': 'Auto secretary', 'متن خوش‌آمد و پاسخ منشی را خودت بنویس': 'Write your own secretary welcome & reply',
    'متن خوش‌آمد': 'Welcome text', 'متن پاسخ منشی': 'Secretary reply text',
    'شروع ساعت کاری': 'Work start', 'پایان ساعت کاری': 'Work end',
    'ذخیره منشی': 'Save secretary', 'حذف متن‌های منشی': 'Delete secretary texts',
    'منشی ذخیره شد': 'Secretary saved',
    'خارج از ساعت کاری، اول متن خوش‌آمد و بعد متن پاسخ تو ارسال می‌شود. {name} یعنی نام فرستنده.':
      'Outside work hours, your welcome text is sent first, then your reply. {name} is the sender name.',
    'پاسخ به پیام‌ها وقتی در دسترس نیستی': 'Replies to messages while you are unavailable',
    'ویرایش': 'Edit', 'ذخیره ویرایش': 'Save edit', 'متن ویرایش شد': 'Text edited',
    'قانون ویرایش شد': 'Rule edited', 'قانون حذف شد': 'Rule deleted',
    'پاسخ کلمه‌ای': 'Keyword reply', 'کلمه کلیدی و پاسخ خودکار': 'Keyword & auto-reply',
    'پاسخ خودکار کلمه‌ای': 'Keyword auto-reply',
    'هر پیام دارای کلمه، همین پاسخ را می‌گیرد': 'Any message with the keyword gets this reply',
    'هنوز قانونی اضافه نشده.': 'No rule added yet.', 'افزودن قانون': 'Add rule',
    'کلمه کلیدی': 'Keyword', 'متن پاسخ': 'Reply text', 'قانون اضافه شد': 'Rule added',
    'کلمه و پاسخ را وارد کن': 'Enter keyword and reply',
    'پاسخ کلمه‌ای روشن شد': 'Keyword reply on', 'پاسخ کلمه‌ای خاموش شد': 'Keyword reply off',
    'وضعیت قانون عوض شد': 'Rule status changed', 'خاموش کن': 'Turn off', 'روشن کن': 'Turn on',
    'حالت غایب (AFK)': 'Away mode (AFK)', 'حالت غایب': 'Away mode',
    'متن AFK را خودت بنویس و ویرایش کن': 'Write and edit your AFK text',
    'متن AFK': 'AFK text', 'ذخیره متن AFK': 'Save AFK text', 'متن AFK ذخیره شد': 'AFK text saved',
    'متن‌های پاسخ وقتی آفلاینی': 'Reply texts while you are offline',
    'پاسخ آفلاین': 'Offline reply', 'وقتی آفلاینی خودکار جواب بدهد': 'Auto-reply while you are offline',
    'کپی محتوا': 'Copy content', 'کپی از لینک به پیوی ربات': 'Copy from a link to the bot DM',
    'حذف پیام‌هام': 'Delete my messages', 'پاکسازی حذف‌شده‌ها': 'Deleted-account cleanup', 'حذف چت‌ها و مخاطب‌های حساب حذف‌شده': 'Delete deleted-account chats and contacts', 'حذف پیام‌های خودت از هر چت': 'Delete your own messages from any chat',
    'ضدحذف و ضدویرایش': 'Anti-delete & anti-edit', 'نسخه قبلی پیام‌های پیوی': 'Previous version of DM messages',
    'سلف روشن شد': 'Self turned on', 'سلف خاموش شد': 'Self turned off', 'سلف روشن باشد': 'Self must be on',
    'سلف هنوز فعال نشده': 'Self is not activated yet', 'سلف فعال شد': 'Self activated',
    'هر قالبی روشن باشد، پیامت در گروه و کانال و پیوی همان‌طور ارسال می‌شود تا خاموشش کنی.':
      'Any format you turn on applies to messages you send in groups, channels and DMs until you turn it off.',
    'نقل‌قول': 'Quote', 'بولد': 'Bold', 'ایتالیک': 'Italic', 'زیرخط': 'Underline',
    'خط‌خورده': 'Strikethrough', 'اسپویلر': 'Spoiler', 'مونواسپیس': 'Monospace',
    'قالب روشن شد': 'Format turned on', 'قالب خاموش شد': 'Format turned off',
    'همیشه آنلاین': 'Always online', 'همیشه آفلاین': 'Always offline', 'عادی': 'Normal',
    'آفلاین هم باشی آنلاین دیده می‌شوی': 'You appear online even when offline',
    'آنلاین هم باشی آفلاین دیده می‌شوی': 'You appear offline even when online',
    'وضعیت واقعی تلگرام': 'Your real Telegram status', 'حالت حضور ذخیره شد': 'Presence saved',
    'زبان پیام‌های ارسالی': 'Language of sent messages', 'زبان ترجمه ریپلای': 'Reply-translate language',
    'هرجا پیام بفرستی ترجمه‌شده ارسال می‌شود': 'Messages you send anywhere go out translated',
    'ذخیره': 'Save', 'ذخیره شد': 'Saved', 'تنظیمات ترجمه ذخیره شد': 'Translate settings saved',
    'فارسی': 'Persian', 'انگلیسی': 'English',
    'مبنای ساعت': 'Clock base', 'قالب ساعت': 'Clock format', 'فونت رقم‌های ساعت': 'Clock digit font',
    'ذخیره ساعت': 'Save clock', 'تنظیمات ساعت ذخیره شد': 'Clock settings saved',
    'ساعت روی نام': 'Clock in name', 'ساعت روی بیو': 'Clock in bio',
    'ساعت کنار اسم سلف': 'Clock next to your self name', 'ساعت داخل بیوی سلف': 'Clock inside your self bio',
    'تاریخ شمسی کنار ساعت بیو': 'Jalali date next to bio clock',
    'مبدل ارز': 'Currency converter', 'دلار': 'USD', 'افغانی': 'AFN', 'تومان': 'Toman',
    'قیمت لحظه‌ای ارز دیجیتال': 'Live crypto prices', 'فقط علاقه‌مندی‌ها': 'Favorites only',
    '★ فقط علاقه‌مندی‌ها': '★ Favorites only', 'علاقه‌مندی': 'Favorite',
    'بیت‌کوین': 'Bitcoin', 'اتریوم': 'Ethereum', 'تتر': 'Tether', 'تون‌کوین': 'Toncoin',
    'ترون': 'TRON', 'سولانا': 'Solana', 'بایننس‌کوین': 'BNB', 'دوج‌کوین': 'Dogecoin',
    'ریپل': 'XRP', 'لایت‌کوین': 'Litecoin', 'نات‌کوین': 'Notcoin', 'طلای دیجیتال': 'Digital gold',
    'قیمت‌ها فعلا در دسترس نیست.': 'Prices are not available right now.',
    'تومان •': 'Toman •', 'آب‌وهوا': 'Weather', 'جستجوی شهر و موقعیت من': 'City search & my location',
    'جستجو': 'Search', 'جستجوی شهر… مثلا هرات': 'Search a city… e.g. Herat', 'موقعیت من': 'My location',
    'آب‌وهوا در دسترس نیست.': 'Weather is not available.', 'شهر پیدا نشد': 'City not found',
    '🔮 فال حافظ فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.':
      '🔮 Hafez fal is unavailable right now; try again in a moment.',
    'اجازه موقعیت داده نشد': 'Location permission denied',
    'موقعیت پیدا نشد؛ اجازه موقعیت را بررسی کن': 'Location not found; check location permission',
    'در حال جستجوی موقعیت شما': 'Finding your location',
    'تلاش دوباره': 'Retry',
    'موقعیت در این دستگاه در دسترس نیست': 'Location is not available on this device',
    'آفتابی': 'Sunny', 'ابری': 'Cloudy', '• رطوبت': '• Humidity', '• باد': '• Wind', 'کیلومتر': 'km/h',
    'تست سرعت اینترنت': 'Internet speed test', 'پینگ، دانلود، آپلود و امنیت آی‌پی': 'Ping, download, upload & IP security',
    'امنیت و اطلاعات آی‌پی': 'IP security & info', 'شروع تست اینترنت': 'Start internet test', 'تست دوباره': 'Test again',
    'پینگ': 'Ping', 'دانلود': 'Download', 'آپلود': 'Upload', 'مگابیت بر ثانیه': 'Mbps',
    'آی‌پی تو': 'Your IP', 'کشور': 'Country', 'شهر': 'City', 'منطقه': 'Region', 'کد پستی': 'Postal code',
    'منطقه زمانی': 'Time zone', 'ارائه‌دهنده اینترنت': 'Internet provider',
    'تمیز': 'Clean', 'مشکوک': 'Suspicious', 'تست دوباره': 'Test again',
    'فال حافظ': 'Hafez Fal', 'غزل و تعبیر فال': 'Ghazal & interpretation',
    'کانفینگ ساب رایگان': 'Free config subscription',
    'ساب رایگان بدون محدودیت برای V2Ray و هیدیفای': 'Free unlimited subscription for V2Ray & Hiddify',
    'رایگان و بدون محدودیت ✨': 'Free and unlimited ✨',
    'ساب اول': 'Subscription 1', 'ساب دوم': 'Subscription 2',
    'کپی لینک': 'Copy link', 'باز کردن': 'Open', 'اشتراک': 'Share',
    'راهنمای استفاده': 'How to use', 'سازگار با برنامه': 'Compatible apps',
    'دانلود از گوگل‌پلی': 'Download on Google Play',
    'ویرایش لینک ساب اول و دوم برای همه کاربران': 'Edit subscription links 1 & 2 for all users',
    'لینک ساب فعلاً در دسترس نیست؛ چند لحظه بعد دوباره تلاش کن.': 'Subscription links are unavailable right now; try again in a few moments.',
    'ذخیره شد؛ لینک‌های ساب برای همه عوض شد': 'Saved; subscription links updated for everyone',
    'این دو لینک برای همه کاربران در مینی‌اپ، پنل ربات و دستور .کانفینگ نشان داده می‌شود و عوضشان کنی همان لحظه برای همه عوض می‌شود.': 'These two links are shown to all users in the Mini App, bot panel and .کانفینگ command; editing them updates everyone instantly.',
    'نیت کن و فال بگیر': 'Make a wish and take your fal', 'گرفتن فال': 'Take a fal',
    'فال دیگر': 'Another fal', 'تعبیر فال': 'Interpretation',
    'ارائه‌دهنده محمدصادق افغان': 'Provided by Mohammad Sadiq Afghan',
    'ماشین‌حساب': 'Calculator', 'مثل آیفون، با تاریخچه': 'iPhone-style, with history',
    'تاریخچه': 'History', 'هنوز محاسبه‌ای نیست.': 'No calculations yet.',
    'لینک پیام': 'Message link', 'لینک را وارد کن': 'Enter the link',
    'لینک پیام کانال یا چت خصوصی را بگذار؛ کپی آن به پیوی ربات ارسال می‌شود.':
      'Paste a channel or private-chat message link; a copy is sent to the bot DM.',
    'این محتوا کپی و به پیوی ربات ارسال شود؟': 'Copy this content to the bot DM?',
    'درخواست کپی ثبت شد': 'Copy request saved',
    'آیدی عددی یا @یوزرنیم': 'Numeric ID or @username', 'تعداد': 'Count', 'همه پیام‌هام': 'All my messages',
    'آیدی عددی یا یوزرنیم گروه/چت خصوصی را بگذار. پیش‌فرض همه پیام‌های خودت حذف می‌شود.':
      'Enter the numeric ID or username of the group/private chat. By default all your own messages are deleted.',
    'حذف پیام‌ها': 'Delete messages', 'پیام‌های خودت در این چت حذف شود؟ برگشت ندارد.':
      'Delete your messages in this chat? This cannot be undone.',
    'درخواست حذف ثبت شد': 'Delete request saved', 'چت را وارد کن': 'Enter the chat',
    'هنوز متنی اضافه نشده.': 'No texts added yet.', 'متن تازه': 'New text', 'افزودن متن': 'Add text',
    'متن اضافه شد': 'Text added', 'متن حذف شد': 'Text deleted', 'متن را وارد کن': 'Enter the text',
    'متن‌های دشمن': 'Enemy texts', 'متن‌های دوست': 'Friend texts',
    'افزودن و حذف متن پاسخ دشمن': 'Add & remove enemy reply texts',
    'افزودن و حذف متن پاسخ دوست': 'Add & remove friend reply texts',
    'متن‌ها را خودت اضافه و حذف می‌کنی؛ هر پیام یکی از همین‌ها جواب می‌گیرد.':
      'You add and remove the texts yourself; each message gets one of them as a reply.',
    'پاسخ خودکار آفلاین': 'Offline auto-reply', 'متن‌های پاسخ وقتی آفلاینی': 'Reply texts while you are offline',
    'وقتی آفلاینی به پیام پیوی جواب می‌دهد': 'Replies to DMs while you are offline',
    'پاسخ آفلاین روشن شد': 'Offline reply turned on', 'پاسخ آفلاین خاموش شد': 'Offline reply turned off',
    'هنوز پیام حذف یا ویرایش‌شده‌ای ثبت نشده.': 'No deleted or edited messages recorded yet.',
    'نگهبان پیام‌های پیوی': 'DM message guardian',
    'خرید اشتراک با تتر': 'Buy subscription with USDT', 'خرید': 'Buy',
    'پلنی برای خرید نیست.': 'No plans available to buy.', 'پلن': 'Plan', 'ماهانه': 'Monthly',
    'روزه': '-day', 'روز باقی‌مانده': 'days left', 'ندارد': 'None',
    'کد هدیه / ردیم': 'Gift code / redeem', 'کد هدیه': 'Gift code', 'فعال کن': 'Redeem',
    'کد فعال شد و اشتراک آمد': 'Code redeemed, subscription active',
    'تراکنش‌ها': 'Transactions', 'تراکنش': 'Transaction', 'تراکنشی نیست.': 'No transactions.',
    'مبلغ دقیق': 'Exact amount',
    'مبلغ دقیق را به این آدرس بفرست؛': 'Send the exact amount to this address;',
    'بعد از تایید شبکه اشتراک خودکار فعال می‌شود.': 'your subscription activates automatically after network confirmation.',
    'پرداخت کردم، بررسی کن': 'I paid, check now', 'در حال بررسی پرداخت…': 'Checking payment…',
    'شبکه': 'Network', 'آدرس دریافت': 'Receive address', 'آدرس کیف پول': 'Wallet address',
    'موضوع': 'Subject', 'متن پیام': 'Message', 'عکس (اختیاری)': 'Photo (optional)',
    'ارسال تیکت': 'Send ticket', 'تیکت ارسال شد': 'Ticket sent', 'تیکت‌های من': 'My tickets',
    'تیکتی نیست.': 'No tickets.', 'تیکت': 'Ticket', 'پاسخ': 'Reply', 'ارسال پاسخ': 'Send reply',
    'پاسخ ارسال شد': 'Reply sent', 'متن تیکت را وارد کن': 'Enter the ticket message',
    'پشتیبانی': 'Support',
    'شماره تلگرامت را وارد کن؛ کد از خود تلگرام می‌آید.': 'Enter your Telegram number; the code comes from Telegram itself.',
    'مینی‌اپ رمز جداگانه ندارد و کد را به هیچ‌کس نده.': 'The Mini App has no separate password — never share your code.',
    'جستجوی کشور': 'Search country', 'مثلا افغانستان، آلمان، +49': 'e.g. Afghanistan, Germany, +49',
    'کد کشور': 'Country code', 'شماره موبایل (بدون کد کشور)': 'Mobile number (without country code)',
    'ارسال کد': 'Send code', 'اول کشور را از جستجو انتخاب کن': 'Pick a country from search first',
    '❌ شماره معتبر نیست — فقط رقم وارد کن، بدون حرف.': '❌ Invalid number — digits only, no letters.',
    '❌ طول شماره برای این کشور درست نیست — شماره اشتباه است. شماره موبایل کامل و درست را وارد کن.': '❌ Wrong number length for this country — enter your full, correct mobile number.',
    '❌ این شماره واقعی به نظر نمی‌رسد. شماره موبایل واقعی تلگرامت را وارد کن.': '❌ This does not look like a real number. Enter your real Telegram mobile number.',
    'شماره را کامل وارد کن': 'Enter the full number',
    'کد ارسال‌شده به': 'Code sent to', 'را با کیپد وارد کن.': '— enter it with the keypad.',
    'کد تلگرام به': 'Telegram code to', 'کد تلگرام': 'Telegram code',
    'کد را کامل وارد کن': 'Enter the full code', 'کد را وارد کن': 'Enter the code',
    'کد 5 رقمی تلگرام': '5-digit Telegram code',
    'کد 5 رقمی تلگرام را وارد کن': 'Enter the 5-digit Telegram code',
    'کد کامل شد؛ تایید کن': 'Code complete — confirm it',
    'پاک کردن رقم': 'Delete digit',
    'رمز دومرحله‌ای': 'Two-step password',
    'این اکانت رمز دومرحله‌ای دارد؛ رمز را وارد کن تا سلف فعال شود.':
      'This account has a two-step password; enter it to activate the self.',
    'رمز دومرحله‌ای را وارد کن': 'Enter the two-step password',
    'رمز دومرحله‌ای اشتباه است — دوباره بفرست': 'Wrong two-step password — try again',
    'کد اشتباه است — دوباره بفرست': 'Wrong code — try again',
    'نمایش یا پنهان کردن رمز': 'Show or hide password',
    'جستجو در راهنما…': 'Search help…', 'چیزی پیدا نشد.': 'Nothing found.',
    'همه': 'All', 'قابلیت با دستور و مثال. روی هر دستور بزن تا کپی شود.':
      'features with commands and examples. Tap a command to copy it.',
    'دستورها فقط با نقطه کار می‌کنند.': 'Commands work only with a dot prefix.',
    'کپی شد:': 'Copied:', 'کپی دستور': 'Copy command',
    'کپی نشد؛ دستور را دستی کپی کن': 'Copy failed; copy the command manually',
    'اعلان تازه‌ای نیست.': 'No new notifications.',
    'این بخش فقط برای ادمین است.': 'This section is for the admin only.',
    'کاربران': 'Users', 'کاربران ثبت‌شده': 'Registered users', 'سلف‌ها': 'Selfbots', 'درآمد': 'Revenue',
    'مشخصات، بن و اشتراک': 'Details, ban & subscription', 'مسدود': 'Banned', 'نقش': 'Role', 'ادمین': 'Admin',
    'کاربری نیست.': 'No users.',
    'سلف و سشن این کاربر قطع شود؟ برای فعال‌سازی دوباره باید از ربات اصلی وارد شود.': 'Cut this user\'s self and session? They must log in again from the main bot to reactivate.',
    'کنترل سلف و پیام': 'Self control & message', 'پیام مستقیم به کاربر': 'Direct message to user', 'ارسال پیام به کاربر': 'Send message to user', 'درخواست ورود دوباره سلف': 'Request self re-login', 'قطع اجباری سلف و سشن': 'Force-cut self & session', 'تیکت‌های کاربر': 'User tickets', 'تیکتی ندارد.': 'No tickets.', '• شماره: مخفی': '• Phone: hidden',
    'پیام همگانی': 'Broadcast', 'ارسال به همه کاربران': 'Send to all users', 'ارسال به همه': 'Send to all',
    'این پیام برای همه کاربران ارسال شود؟': 'Send this message to all users?',
    'پیام همگانی در صف ارسال رفت': 'Broadcast queued',
    'قیمت‌ها و کیف پول تتر': 'Prices & USDT wallet', 'پلن‌ها و آدرس دریافت': 'Plans & receive address',
    'کیف پول تتر ادمین': 'Admin USDT wallet', 'ذخیره کیف پول': 'Save wallet', 'کیف پول ذخیره شد': 'Wallet saved',
    'آدرس را وارد کن': 'Enter the address', 'قیمتی ثبت نشده.': 'No prices set.',
    'کدهای ردیم': 'Redeem codes', 'ساخت و مدیریت کد هدیه': 'Create & manage gift codes',
    'مدت اشتراک (روز)': 'Subscription length (days)', 'سقف استفاده': 'Usage cap', 'ساخت کد': 'Create code',
    'کد ساخته شد': 'Code created', 'کدی ساخته نشده.': 'No codes created.',
    'حذف': 'Delete', 'پاسخ به کاربران': 'Reply to users',
    'تنظیمات و دکمه‌ها': 'Settings & buttons', 'تم و دکمه‌های شیشه‌ای ربات': 'Theme & glassy bot buttons',
    'رنگ و متن دکمه‌های شیشه‌ای ربات فقط دست ادمین است و بدون تغییر سورس اعمال می‌شود.':
      'Bot button colors and texts are admin-only and apply without changing source code.',
    'دکمه‌ای برای ویرایش نیست.': 'No buttons to edit.',
    'دکمه‌های شیشه‌ای ربات': 'Glassy bot buttons', 'متن دکمه': 'Button text',
    'رنگ': 'Color', 'آیکون': 'Icon', 'نمایش دکمه': 'Show button',
    'ذخیره دکمه‌ها': 'Save buttons', 'تم‌های آماده': 'Ready presets',
    'شیشه‌ای خنثی': 'Neutral glass', 'آبی شیشه‌ای': 'Glassy blue',
    'سبز تایید': 'Confirm green', 'قرمز': 'Red', 'ساده': 'Plain', 'آبی': 'Blue',
    'سبز': 'Green', '↑ بالا': '↑ Up', '↓ پایین': '↓ Down',
    'ترتیب دکمه‌ها ذخیره شد': 'Button order saved',
    'ویرایشگر همه دکمه‌های ربات': 'All bot buttons editor',
    'متن این دکمه عدد/نام زنده دارد؛ اگر متنش را عوض کنی ثابت می‌شود.':
      'This button text has a live number/name; editing it makes it fixed.',
    'دکمه‌ها ذخیره شد و روی ربات اعمال می‌شود':
      'Buttons saved and applied to the bot',
    'درصد تخفیف اشتراک دسته‌جمعی (0 تا 50)':
      'Group subscription discount percent (0 to 50)',
    'همه دکمه‌ها به حالت پیش‌فرض برگردند؟':
      'Reset all buttons to default?',
    'بکاپ خودکار دیتابیس': 'Automatic database backup',
    'ایموجی پرمیوم': 'Premium emoji', 'پیش‌نمایش زنده': 'Live preview',
    'هشدار قیمت': 'Price alert', 'وقتی قیمت رسید خبرت می‌کنیم': 'We notify you when the price hits',
    'نماد کوین': 'Coin symbol', 'قیمت هدف (دلار)': 'Target price (USD)', 'ساخت هشدار': 'Create alert',
    'هشدار قیمت ساخته شد': 'Price alert created', 'نماد و قیمت را وارد کن': 'Enter symbol and price',
    'علاقه‌مندی‌ها': 'Favorites', 'کوین‌های ستاره‌دار بازار': 'Starred market coins',
    'کوین ستاره‌داری نیست.': 'No starred coins.',
    'پاسخ کلمه‌ای': 'Keyword reply', 'کلمه کلیدی و پاسخ خودکار': 'Keyword & auto-reply',
    'کلمه کلیدی': 'Keyword', 'متن پاسخ': 'Reply text', 'افزودن قانون': 'Add rule',
    'قانون اضافه شد': 'Rule added', 'کلمه و پاسخ را وارد کن': 'Enter keyword and reply',
    'متن پاسخ را وارد کن': 'Enter the reply text',
    'پیام زمان‌بندی': 'Scheduled message', 'ارسال در زمان انتخابی': 'Send at a chosen time',
    'چت مقصد (آیدی یا یوزرنیم)': 'Target chat (ID or username)', 'زمان ارسال': 'Send time',
    'زمان‌بندی کن': 'Schedule', 'پیام زمان‌بندی شد': 'Message scheduled',
    'یوزرنیم یا آیدی عددی کاربر را بگذار؛ استوری‌های فعلی‌ای که اکانت خودت می‌بیند دانلود و داخل پیوی ربات ارسال می‌شود. در پیوی کاربر هم .کپی استوری یا .کپی وضعیت بدون یوزرنیم کار می‌کند.': 'Enter a username or numeric ID; only current stories your own account can see are downloaded to the bot DM. In the user DM, .کپی استوری or .کپی وضعیت also works without a username.',
    'کپی استوری/وضعیت': 'Copy story/status', 'استوری فعلی کاربر به پیوی ربات': 'Current stories to the bot DM', 'نوع کپی': 'Copy type', 'فقط استوری/وضعیت': 'Stories/status only', 'استوری + عکس پروفایل': 'Stories + profile photos', 'فقط عکس پروفایل': 'Profile photos only', 'کپی کن': 'Copy', 'یوزرنیم یا آیدی عددی را وارد کن': 'Enter a username or numeric ID', 'درخواست کپی استوری ثبت شد': 'Story copy request saved',
    'یوزرنیم یا آیدی عددی': 'Username or numeric ID', 'یوزرنیم را وارد کن': 'Enter the username',
    'نتیجه به پیوی ربات ارسال می‌شود.': 'The result is sent to the bot DM.',
    'آمار گروه': 'Group stats', 'اعضای فعال و تعداد پیام‌ها': 'Active members & message counts',
    'ادمین‌های گروه': 'Group admins', 'مالک و ادمین‌ها با نام و آیدی عددی': 'Owner and admins with name and numeric ID',
    'لینک عمومی، @یوزرنیم یا آیدی عددی گروه را بگذار؛ مالک اول و بعد ادمین‌ها (نام، یوزرنیم و آیدی عددی) داخل پیوی ربات ارسال می‌شود. در همان گروه هم .ادمین گروه یا .ادمین های گروه همان‌جا نشان می‌دهد. فقط گروهی که اکانت خودت به آن دسترسی دارد.': 'Enter a public link, @username or numeric group ID; the owner first, then admins (name, username and numeric ID) are sent to the bot DM. In the group itself, .ادمین گروه or .ادمین های گروه shows them there. Only groups your own account can access.',
    'لینک یا @یوزرنیم یا آیدی عددی گروه': 'Group link, @username or numeric ID', 'گرفتن ادمین‌ها': 'Get admins',
    'درخواست ادمین‌های گروه ثبت شد': 'Group admins request saved', 'نتیجه داخل پیوی ربات ارسال می‌شود.': 'The result is sent to the bot DM.',
    'آیدی یا یوزرنیم گروه': 'Group ID or username', 'بازه (روز)': 'Range (days)',
    'گرفتن آمار': 'Get stats', 'درخواست آمار ثبت شد': 'Stats request saved', 'گروه را وارد کن': 'Enter the group',
    'بکاپ خودکار و بازیابی': 'Auto backup & restore', 'پشتیبان تنظیمات': 'Settings backup',
    'بکاپ بگیر': 'Back up now', 'بکاپ گرفته شد': 'Backup created', 'بکاپی نیست.': 'No backups.',
    'بازیابی': 'Restore', 'بازیابی بکاپ': 'Restore backup', 'بازیابی شد': 'Restored',
    'تنظیمات این بکاپ برگردد؟': 'Restore settings from this backup?',
    'درخواست ذخیره ثبت شد': 'Save request saved', 'همه فیلدها را پر کن': 'Fill in all fields',
    'چیزی اینجا نیست.': 'Nothing here.', 'پیامی نیست.': 'No messages.',
    'ذخیره کن': 'Save', 'نرخ در دسترس نیست': 'Rate unavailable',
    'دلار، افغانی، تومان و کریپتو': 'USD, AFN, Toman & crypto',
    'کیف پول و خرید اشتراک': 'Wallet & buy subscription',
    'تنظیمات ساعت و زبان': 'Clock & language settings',
    'CiaNet Self ᵛ¹ˑ⁵ — مینی‌اپ شیشه‌ای': 'CiaNet Self ᵛ¹ˑ⁵ — Glassy Mini App',
    'زبان': 'Language', 'شیشه‌ای': 'Glass', 'ظاهر': 'Appearance', 'تاریک': 'Dark', 'روشن': 'Light', 'فارسی': 'Persian',
    'روشن / تاریک · فارسی / English': 'Light / Dark · Persian / English',
    'تاریک · فارسی': 'Dark · Persian', 'روشن · فارسی': 'Light · Persian',
    'حذف کانال‌های بی‌فعالیت': 'Inactive-channel cleanup',
    'حذف گروه‌های بی‌فعالیت': 'Inactive-group cleanup',
    'بازه دلخواه 1 ماه تا 2 سال؛ انتخاب و خروج': 'Custom period 1 month to 2 years; select & leave',
    'بازه بی‌فعالیتی': 'Inactivity period', 'ماه': 'months', 'سال': 'year',
    'انتخاب همه': 'Select all', 'لغو انتخاب همه': 'Deselect all',
    'تایید و خروج از انتخاب‌شده‌ها': 'Confirm & leave selected',
    'اول موردها را انتخاب کن': 'Select items first',
    'بله، خارج شو': 'Yes, leave', 'عضو': 'members', 'گروه': 'Group',
    'کانال': 'Channel', 'تعداد اعضا': 'Members', 'مجموع پیام‌ها': 'Total messages',
    'اعضای فعال': 'Active members', 'فعال‌ترین اعضا': 'Most active members',
    'ادمین‌ها': 'Admins', 'آمار گرفته نشد': 'Stats failed',
    'در حال شمردن پیام‌های گروه…': 'Counting group messages…',
    'لینک، @یوزرنیم یا آیدی گروه را وارد کن': 'Enter the group link, @username or ID',
    'آخرین فعالیت': 'Last activity', 'روز بی‌فعالیت': 'days inactive',
    'تایید و خروج از همه': 'Confirm & leave all', 'اسکن کن': 'Scan',
    'درخواست‌های اخیر': 'Recent requests', 'اسکن': 'Scan', 'حذف': 'Delete',
    'در صف': 'Queued', 'در حال انجام': 'Running', 'انجام شد': 'Done', 'ناموفق': 'Failed',
    'پیدا شد': 'found', 'حذف شد': 'deleted', 'خارج شد': 'left',
    'بکاپ': 'Backup', 'روز •': 'days •', 'ارسال شود؟': 'Send it?',
    'پنل مدیریت': 'Admin panel', 'پرداخت تتر': 'USDT payment', 'مدیریت کامل': 'Full management',
    'بکاپ خودکار تنظیمات': 'Settings auto-backup', 'ترجمه خودکار پیام‌ها': 'Auto-translate messages',
    'لینک را بده، کپی به پیوی ربات': 'Give a link, copy goes to the bot DM', '0': '0',
    'پیام': 'Message', 'تو': 'You', '؟': '?', '٪': '%',
    "هر قالب سوییچ مستقل خودش را دارد؛ هرکدام روشن باشد، پیامت در گروه و کانال و پیوی همان‌طور ارسال می‌شود تا خاموشش کنی. روشن‌کردن یکی، بقیه را خاموش نمی‌کند.": "Each format has its own independent switch; any format you turn on applies to messages in groups, channels and DMs until you turn it off. Turning one on does not turn the others off.",
    "چت‌ها و مخاطب‌هایی که حسابشان حذف شده (Deleted Account) پیدا می‌شوند؛ اول اسکن و فهرست را می‌بینی و فقط بعد از تایید تو پاک می‌شوند. حذف برگشت ندارد.": "Chats and contacts whose account is deleted (Deleted Account) are found; you see the scan and list first and they are deleted only after you confirm. Deletion cannot be undone.",
    "دقیقاً مثل منوی ربات؛ هر تغییری همین‌جا زنده دیده می‌شود.": "Exactly like the bot menu; every change shows here live.",
    "کانال‌هایی که 2 ماه (60 روز) هیچ فعالیتی نداشتند پیدا می‌شوند؛ اول اسکن و فهرست با آخرین فعالیت را می‌بینی و فقط بعد از تایید تو از آن‌ها خارج می‌شوی. خروج برگشت ندارد.": "Channels with no activity for 2 months (60 days) are found; you see the scan and list with last activity first and leave only after you confirm. Leaving cannot be undone.",
    "گروه‌هایی که 2 ماه (60 روز) هیچ فعالیتی نداشتند پیدا می‌شوند؛ اول اسکن و فهرست با آخرین فعالیت را می‌بینی و فقط بعد از تایید تو از آن‌ها خارج می‌شوی. خروج برگشت ندارد.": "Groups with no activity for 2 months (60 days) are found; you see the scan and list with last activity first and leave only after you confirm. Leaving cannot be undone.",
    "ارسال تکراری کنترل‌شده با فاصله مجاز 5 تا 1440 دقیقه؛ بدون اسپم انبوه به غریبه‌ها. روی پیام موردنظر ریپلای بزن.": "Controlled repeat sending with an allowed interval of 5 to 1440 minutes; no mass spam to strangers. Reply to the message you want to repeat.",
    "آیدی عددی را بده؛ شماره فقط وقتی نشان داده می‌شود که خود تلگرام آن را بدهد و شماره مخفی قابل دریافت نیست.": "Enter the numeric ID; a phone number is shown only when Telegram itself provides it, and a hidden number cannot be obtained.",
    "آیدی عددی گروه را بده و ضداسپم/ضدلینک را روشن یا خاموش کن؛ همین تنظیم با دستور نقطه‌دار هم یکی است.": "Enter the group numeric ID and turn anti-spam/anti-link on or off; this is the same setting as the dot command.",
    "مینی‌اپ را از دکمه منوی ربات داخل تلگرام باز کن تا اسم و پروفایل واقعی‌ات خوانده شود.": "Open the Mini App from the bot menu button inside Telegram so your real name and profile are read.",
    "در تلگرام روی عکس ریپلای بزن و یکی از این دستورها را بفرست؛ خروجی در همان چت می‌آید.": "Reply to a photo in Telegram and send one of these commands; the result arrives in the same chat.",
    "متن، رنگ و نمایش هر دکمه فقط دست ادمین است و بدون تغییر سورس روی ربات اعمال می‌شود.": "Button text, color and visibility are admin-only and apply to the bot without changing source code.",
    "مینی‌اپ را از داخل ربات تلگرام باز کن تا هویت واقعی‌ات خوانده شود.": "Open the Mini App from inside the Telegram bot so your real identity is read.",
    "لینک اینستاگرام، یوتیوب یا تیک‌تاک را بگذار؛ در صف دانلود می‌رود.": "Paste an Instagram, YouTube or TikTok link; it goes into the download queue.",
    "لینک اینستاگرام، یوتیوب یا تیک‌تاک را بگذار؛ ویدیو دانلود و داخل ربات برایت ارسال می‌شود.": "Paste an Instagram, YouTube or TikTok link; the video is downloaded and sent to you inside the bot.",
    "دانلود شروع شد؛ ویدیو داخل ربات ارسال می‌شود": "Download started; the video will be sent inside the bot",
    "رسمی می‌ماند. زمان پاک شدن هشدار دست تلگرام است. ادامه می‌دهی؟": "remains official. When the warning clears is up to Telegram. Continue?",
    "ایموجی پرمیوم دکمه‌ها و پیام‌های ربات؛ فقط ادمین عوضش می‌کند.": "Premium emoji for bot buttons and messages; only the admin can change it.",
    "همین وضعیت از دکمه‌ی پنل ربات و دستور نقطه‌دار هم عوض می‌شود.": "The same state also changes from the bot panel button and the dot command.",
    "نسخه قبلی پیام حذف یا ویرایش‌شده اینجا و در پیوی ربات می‌آید": "The previous version of a deleted or edited message arrives here and in the bot DM",
    "نسخه قبلی پیام حذف یا ویرایش‌شده اینجا ثبت می‌شود؛ با ریپلای و .پیام حذف کرده هم دیده می‌شود": "The previous version of a deleted or edited message is logged here; reply with .پیام حذف کرده to see it",
    "ضدحذف و ضدویرایش (پیوی و گروه)": "Anti-delete & anti-edit (private & group)",
    "فقط ریپلای به پیام خودت که حذف یا ویرایش شده اینجا می‌آید؛ با .پیام حذف کرده هم دیده می‌شود": "Only replies to your own messages that were deleted or edited appear here; see also .پیام حذف کرده",
    "هنوز چیزی ثبت نشده؛ فقط ریپلای به پیام خودت که حذف یا ویرایش شود اینجا می‌آید.": "Nothing logged yet; only replies to your own messages that get deleted or edited appear here.",
    "برای انتخاب و حذف، روی اعلان نگه دار": "Long-press a notification to select and delete",
    "برای انتخاب و حذف، روی کارت نگه دار": "Long-press a card to select and delete",
    "انتخاب همه": "Select all",
    "سرور تست: نزدیک‌ترین سرور Cloudflare": "Test server: nearest Cloudflare server",
    "قطع سشن از صفحه «نوع اتصال» با انتخاب API رسمی انجام می‌شود.": "End the session from the Connection type page by choosing the official API.",
    "تلگرام خودش هشدار کلاینت غیررسمی را به مخاطبین نشان می‌دهد.": "Telegram itself shows the unofficial-client warning to contacts.",
    "سلف‌بات با Telethon وصل می‌ماند و کنترل کامل سلف فعال است؛": "The selfbot stays connected with Telethon and full self control is active;",
    "تلگرام است و فوری تضمین نمی‌شود. api_id رسمی جعل نمی‌شود.": "is up to Telegram and instant clearing is not guaranteed. An official api_id is never faked.",
    "سشن سلف قطع/پایان داده می‌شود و فقط ربات رسمی با Bot API": "The self session is ended and only the official bot with the Bot API",
    "می‌ماند؛ کنترل سلف خاموش می‌شود. زمان پاک شدن هشدار دست": "remains; self control turns off. When the warning clears is up to",
    "رنگ دکمه‌ها عوض شد؛ برای انتشار «ذخیره دکمه‌ها» را بزن.": "Button colors changed; tap Save buttons to publish.",
    "برای ویس به متن، روی ویس در تلگرام ریپلای بزن و بنویس": "For voice-to-text, reply to a voice message in Telegram and write",
    "؛ متن اینجا هم می‌آید. متن به ویس را همین‌جا بساز.": "; the text also arrives here. Create text-to-voice right here.",
    "سشن سلف قطع می‌شود و کنترل سلف خاموش می‌شود؛ فقط ربات": "The self session ends and self control turns off; only the bot",
    "وقتی این کلمه‌ها در گروه‌ها گفته شوند، خبرت می‌کنیم.": "We notify you when these words are said in groups.",
    "گفتگو/مخاطب حذف‌شده از اکانتت پاک شود؟ برگشت ندارد.": "Delete the deleted-account chats/contacts from your account? This cannot be undone.",
    "فقط سرعت اینترنت گوشی/اتصال خودت سنجیده می‌شود؛ سرعت سرور نیست.": "Only your phone/connection internet speed is measured; this is not the server speed.",
    "غیررسمی = هشدار تلگرام؛ رسمی = قطع سشن سلف": "Unofficial = Telegram warning; official = end self session",
    "تم و دکمه‌های ربات، آزمایشی و عضویت اجباری": "Bot theme & buttons, trial and forced membership",
    "وقتی کلمه‌ات در گروه گفته شد خبرت می‌کنیم": "We notify you when your word is said in a group",
    "قیمت پلن‌ها، کیف پول تتر، فاکتور و سفارش": "Plan prices, USDT wallet, invoices & orders",
    "تم آماده اعمال شد؛ ذخیره کن تا منتشر شود": "Preset applied; save to publish it",
    "ساخت، فعال/غیرفعال، زنگوله، ارسال و حذف": "Create, enable/disable, bell, send & delete",
    "انتخاب پیام ریپلای‌شده و فاصله (دقیقه)": "Choose the replied message and interval (minutes)",
    "آدرس دریافت (فقط آدرس، نه کلید خصوصی)": "Receive address (address only, never a private key)",
    "این کاربر مسدود و سلف‌هایش متوقف شود؟": "Block this user and stop their selfbots?",
    "API غیررسمی — سلف با Telethon وصل است": "Unofficial API — self connected with Telethon",
    "حذف خودکار پیام اسپم و لینک‌های زیاد": "Auto-delete spam and excessive link messages",
    "پست‌های کانال خودکار خوانده می‌شوند": "Channel posts are read automatically",
    "پیام‌های پیوی خودکار خوانده می‌شوند": "DM messages are read automatically",
    "مشخصات، بن/رفع بن، اشتراک و کیف پول": "Details, ban/unban, subscription & wallet",
    "پیام‌های گروه خودکار خوانده می‌شوند": "Group messages are read automatically",
    "سشن فعالی ثبت نشده؛ سلف را فعال کن.": "No active session recorded; activate the self.",
    "ربات‌های اختصاصی": "Dedicated bots",
    "فهرست، اجرا/توقف، تمدید و لغو ربات‌ها": "List, start/stop, extend & revoke bots",
    "بکاپ و بازیابی": "Backup & restore",
    "بکاپ خودکار و بازیابی از فایل بکاپ": "Automatic backup & restore from a backup file",
    "آپدیت و ورژن": "Update & version",
    "نسخه نصب‌شده، چک آپدیت و آپدیت خودکار": "Installed version, update check & auto-update",
    "مجوزهای حساس": "Sensitive permissions",
    "اعطا و سلب مجوز امنیت اکانت": "Grant & revoke account-security permission",
    "این بخش فقط برای مالک سیستم (OWNER) است.": "This section is for the system owner (OWNER) only.",
    "ربات اختصاصی ثبت نشده.": "No dedicated bots registered.",
    "اجرا / توقف": "Start / stop",
    "تمدید 30 روز": "Extend 30 days",
    "بررسی سلامت": "Health check",
    "لغو دسترسی": "Revoke access",
    "حذف کامل": "Delete completely",
    "این ربات اختصاصی لغو یا حذف شود؟ برگشت ندارد.": "Revoke or delete this dedicated bot? This cannot be undone.",
    "در حال اجرا": "Running",
    "متوقف": "Stopped",
    "مالک": "Owner",
    "نماینده": "Reseller",
    "انقضا": "Expires",
    "منبع Git برای به‌روزرسانی تنظیم شده است.": "A Git source is configured for updates.",
    "منبع Git تنظیم نشده؛ نسخه‌های بعدی با ZIP جدید نصب می‌شوند.": "No Git source is configured; later versions are installed with a new ZIP.",
    "چک آپدیت": "Check for updates",
    "آپدیت خودکار: فعال": "Auto-update: on",
    "آپدیت خودکار: خاموش": "Auto-update: off",
    "اعمال آپدیت از Git": "Apply update from Git",
    "نسخه‌های قابل بازگشت": "Rollback versions",
    "نسخه پشتیبانی موجود نیست.": "No backup version available.",
    "آپدیت از Git اعمال شود؟ سرویس ممکن است ری‌استارت شود.": "Apply the update from Git? The service may restart.",
    "تنظیم آپدیت خودکار عوض شد": "Auto-update setting changed",
    "آپدیت اعمال شد": "Update applied",
    "مجوز امنیت اکانت فقط توسط مالک سیستم داده و گرفته می‌شود و اثرش فوری است.": "Account-security permission is granted and revoked only by the system owner and takes effect immediately.",
    "هیچ‌کس مجوز حساس ندارد.": "Nobody has sensitive permission.",
    "اعطای مجوز": "Grant permission",
    "دامنه مجوز": "Permission scope",
    "مشتریانِ خودم": "My customers",
    "فقط این ربات اختصاصی": "Only this dedicated bot",
    "فقط این اکانت": "Only this account",
    "شناسه دامنه": "Scope ID",
    "اعطای مجوز حساس": "Grant sensitive permission",
    "سلب مجوز": "Revoke permission",
    "مجوز قدرتمند امنیت اکانت به این کاربر داده شود؟": "Grant this user the powerful account-security permission?",
    "مجوز حساس این کاربر سلب شود؟": "Revoke this user’s sensitive permission?",
    "مجوز اعطا شد": "Permission granted",
    "مجوز سلب شد": "Permission revoked",
    "بازیابی از فایل بکاپ": "Restore from backup file",
    "فایل ZIP یا CNB1 بکاپ را انتخاب کن؛ قبل از بازیابی بکاپ اضطراری ساخته می‌شود و اطلاعات فعلی جایگزین می‌شود.": "Choose a ZIP or CNB1 backup file; an emergency backup is made first and current data is replaced.",
    "فایل بکاپ": "Backup file",
    "رمز بکاپ (فقط فایل رمزگذاری‌شده)": "Backup password (encrypted file only)",
    "بازیابی بکاپ": "Restore backup",
    "فایل بکاپ را انتخاب کن": "Choose the backup file",
    "اطلاعات فعلی سیستم با این بکاپ جایگزین شود؟": "Replace current system data with this backup?",
    "بازیابی انجام شد": "Restore completed"
  };

  /* ── راهنما به انگلیسی (عنوان + توضیح کوتاه هر قابلیت) ── */
  var CAT_EN = {
    'مینی‌اپ': 'Mini App', 'دستورها': 'Commands', 'پروفایل و کارت': 'Profile & card',
    'قیمت و بازار': 'Prices & market', 'پیام و قالب‌بندی': 'Messages & formatting',
    'تبدیل عکس و رسانه': 'Photo & media conversion', 'دشمن و ضداسپم': 'Enemy & anti-spam',
    'ابزارها': 'Tools', 'اشتراک و کیف پول': 'Subscription & wallet',
    'اتصال و سشن': 'Connection & sessions', 'ظاهر و تم': 'Look & theme',
    'پشتیبانی و راهنما': 'Support & help'
  };
  var HELP_EN = {
    miniapp: ['Glassy Mini App', 'Premium glassy panel instead of a website panel; entry from the bot menu button with Telegram initData auth.'],
    miniapp_roles: ['User / admin mode', 'Normal users see only their own self control; the admin also gets the full admin panel.'],
    miniapp_profile_header: ['Profile header', 'Small profile photo, name and subscription status at the top; tap for the full profile card.'],
    miniapp_nav: ['Bottom navigation', 'Home, Market, Tools, Help and Profile; the admin panel appears only for the admin.'],
    miniapp_clock: ['Kabul & Tehran clock', 'Live Afghanistan/Kabul and Iran/Tehran clock with Jalali date; base, 12/24h and digit fonts in settings.'],
    nav_buttons: ['Back / confirm / cancel', 'Only subpages have a glassy back button (main tabs never do); important actions ask for confirmation. Telegram BackButton is wired too.'],
    dot_commands: ['Dot commands', 'Commands work only with a dot: .پنل works, bare پنل does nothing.'],
    panel_in_group: ['Panel in groups', 'Type .پنل in a group and the panel is delivered privately, not in the group.'],
    panel_greeting: ['Personal panel', '.پنل opens directly with your name and numeric ID on top and panel buttons below — no greeting message.'],
    delete_own: ['Delete my messages', '.حذف پیام هام deletes all your messages in that chat; add a number for the last N. Mini App section too. Irreversible.'],
    tg_profiles_db: ['Telegram profile database', 'Photo, name, username, numeric ID, bio, phone (only if Telegram provides it), premium and last seen.'],
    profile_card: ['User info card', 'Glassy card with photo, name, username, ID, bio and phone when Telegram provides it; hidden numbers stay hidden.'],
    self_profile_page: ['Self profile page', 'Set photo, edit info and settings — three glassy buttons.'],
    unofficial_warning: ['Unofficial client warning', 'Telegram itself shows this warning to contacts; no warning banner is shown in the Mini App. CiaNet never fakes or removes it.'],
    welcome_card: ['/start welcome card', 'Blue cyberpunk frame with your circular profile photo, name, username, ID and a Panel button.'],
    friend_list: ['Friend list', 'Friends list with editable auto-reply texts, rate-limited.'],
    stats_tag: ['Stats & tag', 'Usage stats and user tagging.'],
    crypto_chart: ['Crypto prices with chart', 'Photo card: real coin logo, USD/Toman/AFN price, 24h change and 7-day chart. Group price commands reply with the photo too.'],
    market_tools: ['Price alerts, converter & favorites', 'Full market: coin logos, gold and fiat rates, USD↔AFN↔Toman↔crypto converter, price alerts, favorites, calculator, live-gauge internet speed test (ping/download/upload) and IP security (country, city, ZIP, address, ISP/ASN, security score; speed test is Mini App only, .آیپی in the bot).'],
    msg_format: ['Message formatting', 'Quote, bold, italic, underline, strikethrough, monospace and spoiler — each with its own toggle, applied globally until turned off.'],
    convert_circle: ['Photo to circle', 'Reply to a photo: .تبدیل به دایره makes a 3-second round video note.'],
    convert_sticker: ['Photo to sticker', 'Reply to a photo: .تبدیل به استیکر makes a 512px WEBP sticker.'],
    convert_gif: ['Photo to GIF', 'Reply to a photo: .تبدیل به گیف makes an animated GIF with slow zoom.'],
    keyword_alert: ['Keyword alert', 'Register words; get notified when your name or the word is mentioned in groups.'],
    enemy_manage: ['Enemy management', 'Enemy list with your own editable reply texts, rate-limited (8s, max 20/hour). No built-in swear pack.'],
    antispam: ['Group anti-spam', 'Auto-delete spam/link messages in groups, warnings and temporary mute.'],
    tabchi: ['Advanced tabchi', 'Random delays, start/end times, auto-stop and send stats — limited, no mass spam to strangers.'],
    auto_translate: ['Auto-translate & reply-translate', 'Pick from 59 languages; messages you send anywhere go out translated. Reply-translate has its own language.'],
    voice_to_text: ['Voice to text & back', 'Convert voice messages to text and text to voice.'],
    downloader: ['Downloader', 'Download video and photos from Instagram, YouTube and TikTok.'],
    afk: ['Smart offline mode', 'Tells senders you are unavailable and why.'],
    auto_reply: ['Simple auto-reply', 'Configurable auto-replies without AI.'],
    group_manage: ['Group management', 'Lock, mute, warnings and member management tools.'],
    auto_forward: ['Auto-forward', 'Automatically forward messages between chosen chats.'],
    reminder: ['Reminder', 'A reminder message arrives at the time you set.'],
    lottery: ['Giveaway', 'Draw a winner from group members or a list.'],
    wheel: ['Wheel & daily prize', 'Spin wheel and daily prize in the Mini App.'],
    discount_code: ['Discount code', 'Discount codes for buying and renewing subscriptions.'],
    auto_backup: ['Auto backup', 'Automatic backup of database and settings.'],
    two_fa: ['Two-step verification', '2FA for account security.'],
    sessions_list: ['Sessions list', 'Active Telegram sessions with the option to terminate each.'],
    auto_secretary: ['Auto secretary', 'Write, edit and delete your welcome and reply texts (Mini App, panel and .منشی command).'],
    xp_leaderboard: ['Level, XP & leaderboard', 'XP levels with a daily leaderboard and prizes.'],
    copy_content: ['Copy content from link', 'Paste a private-channel or timed-media link; a copy is sent to the bot DM. Only content your account can already access.'],
    anti_delete_edit: ['Anti-delete & anti-edit', 'When the other side deletes or edits a DM, the previous version comes to the Mini App log and bot DM.'],
    presence_modes: ['Always online / always offline', 'Appear online while offline, or offline while online. Mutually exclusive; normal mode restores real status.'],
    keyword_reply: ['Keyword auto-reply', 'Keyword → reply rules, rate-limited, never replies to your own messages or commands.'],
    scheduled_messages: ['Scheduled messages', 'Schedule a message to any chat in Kabul or Tehran time; list and cancel anytime.'],
    story_profile_saver: ['Copy story/status & profile photos', 'In the user DM send .کپی استوری or .کپی وضعیت, or add a username/numeric ID. Only current stories your own account can already see are downloaded to the bot DM; none/private is reported honestly.'],
    group_stats: ['Group stats, active members & group admins', 'Group link/@username/numeric ID + days: members count, message totals, active members, top members and admins shown in the Mini App; .آمار گروه https://t.me/group 7.'],
    settings_backup: ['Settings auto-backup', 'Periodic backup of all self settings with restore; sessions, tokens and passwords never included.'],
    offline_reply: ['Offline auto-reply', 'Your editable texts reply to DMs while you are offline, at most once per few hours per person.'],
    reseller: ['Multi-level reseller', 'Reseller panel with sales percentage.'],
    weekly_report: ['Weekly report', 'Weekly usage and sales report for the admin.'],
    miniapp_charge: ['Buy subscription with USDT', 'Crypto-only payment (TRC20/BEP20/TON); pay the exact invoice amount and the subscription activates automatically.'],
    crypto_payment: ['Crypto payment & admin pricing', 'Admin sets USDT wallet and all prices from bot and Mini App; payment auto-confirms on-chain. Receive address only — never private keys.'],
    redeem_codes: ['Redeem codes & bell', 'Admin creates gift codes shown in the Mini App bell and sent via the bot; redeeming extends the subscription.'],
    connection_mode: ['Connection type', 'Unofficial: Telethon selfbot stays connected. Official: self session ends, only the Bot API remains.'],
    theme_studio: ['Theme studio', 'Admin-only: change every button color, text, icon, order and visibility without touching source code.'],
    ready_themes: ['Ready themes & live preview', 'Preset themes with live preview; welcome text, logo and bot name editable here too.'],
    premium_emoji: ['Premium emoji', 'Animated premium emoji in bot messages, menus and buttons; per-button emoji from the theme studio.'],
    complete_help: ['Complete help & search', 'Help opens only from the Help button, short and split into sections with back buttons; tap a command to copy it.'],
    support_button: ['Contact support button', 'In-bot button that opens the owner DM directly.'],
    tickets: ['Tickets & support', 'Send tickets from the Mini App or bot, with photos; admin replies from the admin panel.'],
    deleted_cleanup: ['Deleted-account cleanup', 'Finds chats and contacts whose account is deleted: scan and preview first, delete only after you confirm. .حذف حذف‌شده‌ها — irreversible.'],
    inactive_channels: ['Inactive-channel cleanup', 'Custom period 1 month to 2 years: scan, preview (name, type, last activity, members), select items, confirm the irreversible warning, leave only the selected. .حذف کانال‌های بی‌فعالیت 6 ماه — irreversible.'],
    inactive_groups: ['Inactive-group cleanup', 'Custom period 1 month to 2 years: scan, preview (name, type, last activity, members), select items, confirm the irreversible warning, leave only the selected. .حذف گروه‌های بی‌فعالیت 6 ماه — irreversible.'],
    free_sub: ['Free config subscription', 'Two free unlimited subscription links, compatible with Hiddify and V2Box: tap a link in the Mini App (Tools) to copy it, download the apps from Google Play, use the bot panel button, or .کانفینگ in any chat. Admin edits the links from the Mini App admin panel.'],
    hafez_fal: ['Hafez Fal', 'Hafez fortune as a readable text message with ghazal and interpretation: Mini App (Tools), bot panel button and .فال حافظ in any chat. Fetched only from the Hafez fal API; if it is unavailable, a clear error with retry is shown.'],
    ticket_photos: ['Ticket photos', 'Attach photos to tickets from Mini App and bot; admin can reply with a photo. Visible only to owner and admin.']
  };

  /* ── موتور ترجمه ── */
  function norm(s) { return String(s).replace(/‌/g, '').replace(/\s+/g, ' ').trim(); }
  var MAP = {}, PHRASES = [];
  Object.keys(DICT).forEach(function (k) { MAP[norm(k)] = DICT[k]; PHRASES.push([norm(k), DICT[k]]); });
  PHRASES.sort(function (a, b) { return b[0].length - a[0].length; });
  var FA_DIGITS = { '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4', '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9' };
  function translate(s) {
    if (!/[؀-ۿ]/.test(s)) return s;
    var n = norm(s);
    if (MAP[n]) return s.replace(/^(\s*)[\s\S]*?(\s*)$/, '$1' + MAP[n] + '$2');
    var out = n;
    for (var i = 0; i < PHRASES.length; i++) {
      if (PHRASES[i][0].length < 3) continue;
      if (out.indexOf(PHRASES[i][0]) >= 0) out = out.split(PHRASES[i][0]).join(PHRASES[i][1]);
    }
    out = out.replace(/[۰-۹]/g, function (d) { return FA_DIGITS[d]; }).replace(/٪/g, '%').replace(/؟/g, '?');
    return out === n ? s : out;
  }
  var origText = new WeakMap(), origAttr = new WeakMap(), applying = false;
  function skipNode(node) {
    var el = node.parentElement;
    while (el) {
      if (el.classList && (el.classList.contains('cmd') || el.classList.contains('msg'))) return true;
      if (el.hasAttribute && el.hasAttribute('data-no-i18n')) return true;
      el = el.parentElement;
    }
    return false;
  }
  function walk(root) {
    if (!root) return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    var nodes = [], n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach(function (node) {
      if (skipNode(node)) return;
      if (!origText.has(node)) origText.set(node, node.nodeValue);
      var orig = origText.get(node);
      var next = lang === 'en' ? translate(orig) : orig;
      if (node.nodeValue !== next) node.nodeValue = next;
    });
    var els = root.querySelectorAll ? root.querySelectorAll('[placeholder],[aria-label]') : [];
    Array.prototype.forEach.call(els, function (el) {
      if (!origAttr.has(el)) origAttr.set(el, {
        placeholder: el.getAttribute('placeholder'), 'aria-label': el.getAttribute('aria-label')
      });
      var o = origAttr.get(el);
      ['placeholder', 'aria-label'].forEach(function (a) {
        if (o[a] == null) return;
        var v = lang === 'en' ? translate(o[a]) : o[a];
        if (el.getAttribute(a) !== v) el.setAttribute(a, v);
      });
    });
  }
  var observer = new MutationObserver(function () {
    if (applying) return;
    applying = true;
    try { walk(document.body); } finally { applying = false; }
  });

  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'en' ? 'ltr' : 'rtl';
    document.title = lang === 'en' ? 'CiaNet Self — Mini App' : 'CiaNet Self — مینی‌اپ';
    syncMenu();
    applying = true;
    try { walk(document.body); } finally { applying = false; }
  }
  var MODE_COLORS = { glass: '#000000', light: '#eef0f4' };
  function syncMenu() {
    var en = lang === 'en';
    Array.prototype.forEach.call(
      document.querySelectorAll('#appearLangSeg [data-lang]'),
      function (b) {
        b.classList.toggle('active', b.dataset.lang === lang);
        b.textContent = b.dataset.lang === 'en' ? 'English' : (en ? 'Persian' : 'فارسی');
      });
    Array.prototype.forEach.call(
      document.querySelectorAll('#modeSeg [data-mode]'), function (b) {
        b.classList.toggle('active', b.dataset.mode === theme);
        b.textContent = en ? (b.dataset.mode === 'light' ? 'Light' : 'Dark')
                           : (b.dataset.mode === 'light' ? 'روشن' : 'تاریک');
      });
    var label = document.getElementById('appearLabel');
    if (label) label.textContent = en ? 'Light / Dark · Persian / English'
                                      : 'روشن / تاریک · فارسی / English';
    var pill = document.getElementById('appearState');
    if (pill) pill.textContent = en
      ? ((theme === 'light' ? 'Light' : 'Dark') + ' · English')
      : ((theme === 'light' ? 'روشن' : 'تاریک') + ' · فارسی');
    var btn = document.getElementById('appearBtn');
    if (btn) btn.setAttribute('aria-label',
      en ? 'Light / Dark · Persian / English' : 'روشن / تاریک · فارسی / English');
    var adm = document.getElementById('adminCtlBtn');
    if (adm) { adm.setAttribute('aria-label', en ? 'Admin panel' : 'پنل ادمین');
      var sp = adm.querySelector('span');
      if (sp) sp.textContent = en ? 'Admin panel' : 'پنل ادمین'; }
  }
  function applyTheme() {
    document.documentElement.setAttribute('data-theme', theme);
    syncMenu();
    try {
      var tg = window.Telegram && window.Telegram.WebApp;
      var c = MODE_COLORS[theme] || MODE_COLORS.glass;
      if (tg && tg.setHeaderColor) tg.setHeaderColor(c);
      if (tg && tg.setBackgroundColor) tg.setBackgroundColor(c);
      if (tg && tg.setBottomBarColor) tg.setBottomBarColor(c);
    } catch (e) {}
  }
  /* زبان مشترک مینی‌اپ و ربات: یک منبع در دیتابیس سرور (saas.db).
     تغییر در مینی‌اپ در پنل ربات دیده می‌شود و برعکس. */
  function _initData() {
    try {
      var tg = window.Telegram && window.Telegram.WebApp;
      return (tg && tg.initData) || '';
    } catch (e) { return ''; }
  }
  function _sharedLang(method, v) {
    var init = _initData();
    if (!init || !window.fetch) return;
    try {
      fetch('/api/miniapp/ui-lang', {
        method: method,
        headers: { 'Content-Type': 'application/json',
                   'X-Telegram-Init-Data': init },
        body: method === 'POST' ? JSON.stringify({ lang: v }) : undefined
      }).then(function (r) { return r.json(); }).then(function (j) {
        if (method === 'GET' && j && (j.lang === 'en' || j.lang === 'fa')
            && j.lang !== lang) {
          lang = j.lang; store(LS.lang, lang); applyLang();
        }
      }).catch(function () {});
    } catch (e) {}
  }
  function setTheme(v) {
    theme = v === 'light' ? 'light' : 'glass'; store(LS.theme, theme); applyTheme();
  }
  function setLang(v) {
    lang = v === 'en' ? 'en' : 'fa'; store(LS.lang, lang); applyLang();
    _sharedLang('POST', lang);
  }

  window.CiaUI = {
    get lang() { return lang; }, get theme() { return theme; },
    setLang: setLang, setTheme: setTheme,
    toggleTheme: function () { setTheme(theme === 'light' ? 'glass' : 'light'); },
    toggleLang: function () { setLang(lang === 'en' ? 'fa' : 'en'); },
    helpEn: HELP_EN, catEn: CAT_EN, translate: translate
  };

  function wireAppearance() {
    var btn = document.getElementById('appearBtn');
    var bar = document.getElementById('appearBar');
    if (!btn || !bar) return;
    /* اسکریپت زودهنگام داخل index.html دکمه را از لحظه اول سیم‌کشی کرده
       و کلیک‌ها را به CiaUI می‌سپارد؛ دوباره سیم‌کشی نکن. */
    if (btn.dataset.wired) { syncMenu(); return; }
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      var open = bar.classList.toggle('hidden') === false;
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.classList.toggle('open', open);
      syncMenu();
    });
    bar.addEventListener('click', function (e) { e.stopPropagation(); });
    document.addEventListener('click', function () {
      if (!bar.classList.contains('hidden')) {
        bar.classList.add('hidden'); btn.classList.remove('open');
        btn.setAttribute('aria-expanded', 'false');
      }
    });
    Array.prototype.forEach.call(bar.querySelectorAll('[data-mode]'), function (b) {
      b.addEventListener('click', function () { setTheme(b.dataset.mode); });
    });
    Array.prototype.forEach.call(bar.querySelectorAll('[data-lang]'), function (b) {
      b.addEventListener('click', function () { setLang(b.dataset.lang); });
    });
  }
  function _cloudRestore() {
    try {
      var tg = window.Telegram && window.Telegram.WebApp;
      if (!tg || !tg.CloudStorage || !tg.CloudStorage.getItems) return;
      tg.CloudStorage.getItems([LS.theme, LS.lang], function (err, vals) {
        if (err || !vals) return;
        if (!store(LS.theme) && (vals[LS.theme] === 'light' || vals[LS.theme] === 'glass')
            && vals[LS.theme] !== theme) setTheme(vals[LS.theme]);
        if (!store(LS.lang) && (vals[LS.lang] === 'en' || vals[LS.lang] === 'fa')
            && vals[LS.lang] !== lang) setLang(vals[LS.lang]);
      });
    } catch (e) {}
  }
  function init() {
    applyTheme(); applyLang(); wireAppearance();
    _cloudRestore();
    _sharedLang('GET');
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
