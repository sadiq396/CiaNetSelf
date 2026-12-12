# ☁️ نصب CiaNet Self روی سرور آمازون (AWS EC2)

> راهنمای ساخت EC2، تنظیم دسترسی شبکه، HTTPS و سرویس خودکار.

## ۱. ساخت نمونه (Instance)

- **AMI:** Ubuntu Server 22.04 / 24.04 LTS
- **نوع نمونه:** حداقل `t3.small` (۲ گیگ رم)؛ برای کاربران زیاد `t3.medium`
- **دیسک:** حداقل ۲۰ گیگ gp3
- **Elastic IP** بگیر و به نمونه وصل کن تا IP با ری‌استارت عوض نشود.
- رکورد DNS دامنه‌ات را به Elastic IP اشاره بده.

## ۲. Security Group

| پورت | کاربرد | منبع |
|---|---|---|
| `22/tcp` | SSH | فقط IP خودت (My IP) |
| `80/tcp` | HTTP / اعتبارسنجی SSL | `0.0.0.0/0` |
| `443/tcp` | HTTPS پنل و Mini App | `0.0.0.0/0` |

پورت `8000` را باز نکن؛ پنل داخلی فقط روی `127.0.0.1` است و nginx جلوی آن قرار می‌گیرد.

## ۳. نصب

```bash
ssh -i your-key.pem ubuntu@YOUR_ELASTIC_IP
sudo apt update && sudo apt upgrade -y
git clone <آدرس-مخزن-شما> cianet-self
cd cianet-self
cp .env.example .env
nano .env        # API_ID / API_HASH / توکن‌ها / ADMIN_ID / PANEL_URL
sudo bash install.sh
sudo bash install_panel.sh your-domain.example
```

یا با Docker:

```bash
sudo apt install -y docker.io docker-compose-v2
cp .env.example .env && nano .env
sudo docker compose up -d --build
```

## ۴. بررسی

```bash
sudo systemctl status selfbot cianet-panel
curl -I https://your-domain.example/miniapp/
```

## ۵. Mini App و BotFather

در [@BotFather](https://t.me/BotFather): **Bot Settings ← Menu Button** و آدرس `https://your-domain.example/miniapp/` را ثبت کن. ورود Mini App بدون رمز و با هویت تلگرام است؛ پنل ادمین فقط برای `ADMIN_ID` باز می‌شود.

## نکات آمازون

- **EBS Snapshot** خودکار برای دیسک فعال کن؛ دیتابیس و سشن‌ها روی همان دیسک‌اند.
- اگر نمونه را Stop/Start می‌کنی، بدون Elastic IP آدرس عوض می‌شود و DNS/Mini App از کار می‌افتد.
- هزینهٔ خروجی شبکه و Elastic IP بلااستفاده را در نظر بگیر.
- هرگز توکن ربات یا `API_HASH` را داخل AMI عمومی یا مخزن گیت نگذار؛ فقط در `.env` روی سرور.
