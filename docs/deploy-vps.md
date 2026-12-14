# 🚀 نصب CiaNet Self روی سرور مجازی (VPS لینوکس)

> گزینهٔ پیشنهادی برای اجرای دائمی: کنترل کامل روی سرویس‌ها، فایروال، HTTPS و ذخیره‌سازی پایدار.

## پیش‌نیازها

- VPS با **Ubuntu 22.04 / 24.04** (یا Debian جدید)، حداقل ۱ گیگ رم و ۱۰ گیگ دیسک
- دسترسی SSH با کاربر دارای `sudo`
- دامنه‌ای که به IP عمومی سرور اشاره کند (برای پنل و Mini App، HTTPS لازم است)
- `API_ID` / `API_HASH` از [my.telegram.org](https://my.telegram.org) و توکن دو ربات از [@BotFather](https://t.me/BotFather)

## روش ۱ — نصب خودکار (پیشنهادی)

```bash
git clone <آدرس-مخزن-شما> cianet-self
cd cianet-self
cp .env.example .env
nano .env        # مقادیر خودت را بگذار — هرگز .env واقعی را در گیت‌هاب نگذار
sudo bash install.sh
```

نصب‌کننده وابستگی‌ها و محیط Python را آماده می‌کند، کد را به `/opt/cianet` می‌برد و دو سرویس systemd می‌سازد:

| سرویس | کار |
|---|---|
| `selfbot` | سلف‌بات + ربات‌های اصلی/پشتیبانی (`python main.py`) |
| `cianet-panel` | پنل وب + Mini App (`uvicorn web_panel:app` روی `127.0.0.1:8000`) |

بعد از آماده‌شدن DNS، HTTPS را فعال کن:

```bash
sudo bash install_panel.sh your-domain.example
```

## روش ۲ — Docker

```bash
cp .env.example .env && nano .env
docker compose up -d --build
docker compose logs -f
```

داده‌ها (دیتابیس SQLite، `config.json`، سشن‌های Telethon) در Volume به نام `cianet-data` می‌مانند. پنل روی `127.0.0.1:8000` است؛ جلوی آن nginx/Caddy با HTTPS بگذار.

## پورت‌ها و فایروال

| پورت | کاربرد | دسترسی |
|---|---|---|
| `22/tcp` | SSH | فقط IP خودت |
| `80/tcp` | HTTP و اعتبارسنجی SSL | عمومی |
| `443/tcp` | HTTPS پنل و Mini App | عمومی |
| `8000/tcp` | پنل داخلی | فقط `127.0.0.1` — هرگز عمومی نکن |

## مدیریت سرویس‌ها

```bash
sudo systemctl status selfbot cianet-panel
sudo systemctl restart selfbot cianet-panel
sudo journalctl -u selfbot -f
sudo journalctl -u cianet-panel -f
```

## Mini App و BotFather

1. در [@BotFather](https://t.me/BotFather) ربات اصلی را انتخاب کن: **Bot Settings ← Menu Button ← Configure menu button**
2. آدرس را بگذار: `https://your-domain.example/miniapp/`
3. ورود به Mini App با هویت تلگرام است (بدون رمز)؛ ادمین با `ADMIN_ID` در `.env` شناخته می‌شود.

## بکاپ

از دیتابیس‌ها و سشن‌ها مرتب بکاپ بگیر (مسیر نصب: `/opt/cianet` یا Volume داکر). سشن Telethon یعنی دسترسی به اکانت — مثل رمز از آن محافظت کن.
