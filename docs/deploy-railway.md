# 🚄 نصب CiaNet Self روی Railway

> استقرار ابری از گیت‌هاب، با Volume پایدار برای دیتابیس و سشن‌ها و دامنهٔ HTTPS آماده برای Mini App.

## ۱. ساخت پروژه

1. به [railway.com/new](https://railway.com/new) برو و **Deploy from GitHub repo** را بزن.
2. مخزن CiaNet Self خودت را انتخاب کن. Railway فایل `railway.json` و `Dockerfile` پروژه را خودش تشخیص می‌دهد و با Docker بیلد می‌کند.

## ۲. متغیرهای محیطی (Variables)

در تب **Variables** سرویس، این‌ها را بگذار (مقادیر واقعی خودت؛ نمونه‌ها در `.env.example` است):

| متغیر | توضیح |
|---|---|
| `API_ID` / `API_HASH` | از my.telegram.org |
| `ADMIN_BOT_TOKEN` / `HELPER_BOT_TOKEN` | توکن ربات اصلی و پشتیبانی از BotFather |
| `HELPER_BOT_USERNAME` | یوزرنیم ربات پشتیبانی |
| `ADMIN_ID` | آیدی عددی تلگرام ادمین |
| `PANEL_ADMIN_USER` / `PANEL_ADMIN_PASS_HASH` | ورود پنل وب (هش bcrypt) |
| `PANEL_SESSION_SECRET` | رشتهٔ تصادفی طولانی |
| `PANEL_URL` | دامنهٔ HTTPS سرویس، مثل `https://your-app.up.railway.app` |
| `PANEL_CORS_ORIGINS` | همان دامنه |
| `PANEL_COOKIE_SECURE` | `1` |
| `SELFBOT_DATA_DIR` | `/data` |

`PORT` را Railway خودش می‌دهد؛ پنل روی همان پورت گوش می‌دهد. دستی تنظیمش نکن.

## ۳. Volume پایدار (مهم)

در تنظیمات سرویس یک **Volume** بساز و روی مسیر `/data` سوار کن. دیتابیس‌های SQLite، `config.json` و سشن‌های Telethon آنجا می‌مانند؛ بدون Volume با هر دیپلوی همه‌چیز پاک می‌شود و کاربران باید دوباره لاگین کنند.

## ۴. دامنه و Mini App

1. در تب **Settings ← Networking** گزینهٔ **Generate Domain** را بزن تا دامنهٔ HTTPS بگیری (یا دامنهٔ شخصی وصل کن).
2. `PANEL_URL` و `PANEL_CORS_ORIGINS` را با همان دامنه به‌روز کن و Redeploy بزن.
3. در [@BotFather](https://t.me/BotFather): **Bot Settings ← Menu Button** و آدرس `https://your-domain/miniapp/` را ثبت کن.

## ۵. بررسی

- لاگ‌های سرویس در Railway باید بالا آمدن پنل و سلف‌بات را نشان بدهد.
- `https://your-domain/miniapp/` باید صفحهٔ Mini App را باز کند.
- در ربات `/start` و در گروه `.پنل` را تست کن.

## نکات Railway

- این پروژه یک سرویس با دو پروسهٔ دائمی است (سلف‌بات + پنل) و داخل یک کانتینر اجرا می‌شود؛ Healthcheck روی `/miniapp/` تنظیم شده است.
- پلن رایگان/ارزان ممکن است بعد از مدتی بی‌فعالیتی بخوابد یا سقف منابع داشته باشد؛ برای سلف‌بات همیشه‌آنلاین پلن پایدار بگیر.
- هرگز `.env` واقعی یا توکن‌ها را در گیت‌هاب نگذار؛ فقط در Variables خود Railway.
- از Volume مرتب بکاپ بگیر؛ سشن Telethon یعنی دسترسی به اکانت.
