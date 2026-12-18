# -*- coding: utf-8 -*-
"""کارت خوش‌آمد /start و کارت پنل `.پنل` — پلن §18 و §19.

توابع خالص تصویری هستند: بدون Telethon، بدون شبکه، بدون توکن.
فقط Pillow لازم است و آن هم به‌صورت lazy داخل توابع import می‌شود تا
ماژول بدون Pillow هم import شود (با خطای واضح وقتی واقعاً لازم شد).

قاب (همان فایل داده‌شده توسط کاربر):
- ``cianet/assets/welcome_frame.png`` — قاب سایبرپانک آبی افقی ۱۶:۹
  (@sadiq_AFG1 بالا، @CiaNet_Self_bot پایین) برای کارت خوش‌آمد /start
  و کارت `.پنل`؛ کارت پنل عمداً افقی و جمع‌وجور است تا جای زیادی نگیرد.
"""

from __future__ import annotations

import io
import os

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
DEFAULT_WELCOME_FRAME = os.path.join(ASSETS_DIR, "welcome_frame.png")
DEFAULT_PANEL_FRAME = os.path.join(ASSETS_DIR, "panel_frame.jpg")

# فونت وزیرمتن همراه سورس است تا اسم فارسی کاربر روی کارت درست چاپ شود
# (DejaVu حروف فارسی ندارد). اگر نبود، به فونت سیستم برمی‌گردیم.
_BUNDLED_BOLD = os.path.join(ASSETS_DIR, "fonts", "Vazirmatn-Bold.ttf")
_BUNDLED_REGULAR = os.path.join(ASSETS_DIR, "fonts", "Vazirmatn-Regular.ttf")
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def _pil():
    """Pillow را lazy import می‌کند؛ اگر نباشد خطای واضح می‌دهد."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - محیط بدون Pillow
        raise RuntimeError(
            "Pillow نصب نیست؛ برای ساخت کارت خوش‌آمد این را نصب کنید: "
            "pip install 'Pillow>=10.0.0'"
        ) from exc
    return Image, ImageDraw, ImageFont


def _fa_len(draw, text, font) -> float:
    """عرض متن (فارسی/لاتین) همان‌طور که با fa_text رسم می‌شود."""
    from cianet.fa_text import fa_textlength
    return fa_textlength(draw, text, font)


def _draw_fa(draw, xy, text, font, fill, anchor="ma"):
    """رسم متن کارت پروفایل با شکل‌دهی درست فارسی (fa_text)."""
    if any("\u0600" <= ch <= "\u06ff" for ch in str(text)):
        from cianet.fa_text import draw_fa
        draw_fa(draw, xy, text, font, fill, anchor=anchor)
    else:
        draw.text(xy, str(text), font=font, fill=fill, anchor=anchor)


def _load_font(ImageFont, size: int, bold: bool = False):
    """DejaVuSans اگر روی سیستم باشد، وگرنه فونت پیش‌فرض PIL. هرگز کرش نمی‌کند."""
    bundled = (_BUNDLED_BOLD,) if bold else (_BUNDLED_REGULAR, _BUNDLED_BOLD)
    candidates = bundled + (
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",)
        if bold
        else ()
    ) + _FONT_CANDIDATES
    for path in candidates:
        try:
            if os.path.exists(path):
                from cianet.fa_text import fa_font
                return fa_font(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10
    except TypeError:
        return ImageFont.load_default()


def _fit_font(Image, ImageDraw, ImageFont, text: str, max_width: int, start_size: int,
              bold: bool = False):
    """فونت را آن‌قدر کوچک می‌کند تا متن در max_width جا شود."""
    size = start_size
    font = _load_font(ImageFont, size, bold=bold)
    probe = Image.new("RGB", (8, 8))
    draw = ImageDraw.Draw(probe)
    while size > 12 and _fa_len(draw, text, font) > max_width:
        size -= 2
        font = _load_font(ImageFont, size, bold=bold)
    if _fa_len(draw, text, font) > max_width and len(text) > 3:
        text = text[: max(3, len(text) - 3)] + "…"
        while size > 12 and _fa_len(draw, text, font) > max_width:
            size -= 2
            font = _load_font(ImageFont, size, bold=bold)
    return font, text


def _open_photo(Image, photo):
    """photo می‌تواند مسیر فایل، bytes یا شیء file-like باشد؛ None یعنی بدون عکس."""
    if photo is None:
        return None
    if isinstance(photo, (bytes, bytearray)):
        return Image.open(io.BytesIO(bytes(photo)))
    if isinstance(photo, str):
        return Image.open(photo)
    return Image.open(photo)  # file-like


def circular_crop_photo(image, size: int):
    """عکس را به مربع وسط‌برش می‌زند و با گوشه‌های شفاف، دایره‌ای برمی‌گرداند.

    ورودی یک شیء PIL Image است؛ خروجی تصویر RGBA با ماسک دایره‌ای.
    """
    Image, _, _ = _pil()
    img = image.convert("RGBA")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    img = img.crop((left, top, left + side, top + side))
    if img.size != (size, size):
        img = img.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    from PIL import ImageDraw as _ID

    _ID.Draw(mask).ellipse((0, 0, size, size), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def _gradient_circle(Image, ImageDraw, size: int, letter: str):
    """دایره گرادیانی (فیروزه‌ای → آبی) با حرف اول اسم؛ وقتی عکس پروفایل نیست."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    top_color = (64, 224, 208)     # فیروزه‌ای CiaNet
    bottom_color = (37, 99, 235)   # آبی
    grad = Image.new("RGBA", (size, size))
    px = grad.load()
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * t)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * t)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * t)
        for x in range(size):
            px[x, y] = (r, g, b, 255)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
    img.paste(grad, (0, 0), mask)
    if letter:
        from PIL import ImageFont as _IF

        draw = ImageDraw.Draw(img)
        font = _load_font(_IF, int(size * 0.5), bold=True)
        _draw_fa(draw, (size / 2, size / 2), letter, font,
                 (255, 255, 255, 255), anchor="mm")
    return img


def _draw_centered_text(Image, draw, ImageDraw, ImageFont, cx: float, y: float, text: str,
                        max_width: int, size: int, fill, bold: bool = False):
    """متن وسط‌چین با سایه تیره برای خوانایی روی قاب؛ y جدید را برمی‌گرداند."""
    if not text:
        return y
    font, text = _fit_font(Image, ImageDraw, ImageFont, text, max_width, size, bold=bold)
    # سایه
    _draw_fa(draw, (cx + 2, y + 2), text, font, (0, 0, 0, 200), anchor="ma")
    _draw_fa(draw, (cx, y), text, font, fill, anchor="ma")
    try:
        height = font.getbbox(text)[3]
    except Exception:
        height = size
    return y + height + int(size * 0.35)


def _text_size(draw, text, font):
    """(عرض، ارتفاع) متن با فونت داده‌شده."""
    try:
        from cianet.fa_text import shape_fa
        box = draw.textbbox((0, 0), shape_fa(text), font=font)
        return int(_fa_len(draw, text, font)), box[3] - box[1]
    except Exception:
        return int(_fa_len(draw, text, font)), getattr(font, "size", 20)


def _compose_premium_text(Image, ImageDraw, ImageFont, frame, cx, top_y,
                          name, username, user_id):
    """بلوک متنی شیشه‌ای پرمیوم کارت `.پنل`: اسم درشت، یوزرنیم، چیپ آیدی.

    پشت متن‌ها یک پنل شیشه‌ای تیره‌ی نیمه‌شفاف با حاشیه‌ی روشن و
    هایلایت بالای پنل کشیده می‌شود؛ عرض پنل با پهن‌ترین خط متن تنظیم
    می‌شود تا روی قاب آبی افقی شیک و وسط‌چین بنشیند.
    """
    w, h = frame.size
    unit = min(w, h)
    max_text_w = int(w * 0.62)
    name = (name or "").strip()
    uname = ""
    if username:
        uname = username if str(username).startswith("@") else "@" + str(username)
    id_text = f"ID: {user_id}" if user_id is not None else ""

    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lines = []  # (text, font, fill, kind)
    if name:
        font, txt = _fit_font(Image, ImageDraw, ImageFont, name, max_text_w,
                              max(24, int(unit * 0.046)), bold=True)
        lines.append((txt, font, (255, 255, 255, 255), "name"))
    if uname:
        font, txt = _fit_font(Image, ImageDraw, ImageFont, uname, max_text_w,
                              max(17, int(unit * 0.034)), bold=False)
        lines.append((txt, font, (205, 225, 255, 255), "user"))
    if id_text:
        font, txt = _fit_font(Image, ImageDraw, ImageFont, id_text, max_text_w,
                              max(15, int(unit * 0.030)), bold=False)
        lines.append((txt, font, (235, 240, 255, 255), "id"))
    if not lines:
        return

    measured = []
    for txt, font, fill, kind in lines:
        tw, th = _text_size(probe, txt, font)
        measured.append((txt, font, fill, kind, tw, th))

    gap = int(unit * 0.016)
    pad_x, pad_y = int(unit * 0.045), int(unit * 0.024)
    content_w = max(m[4] for m in measured)
    # چیپ آیدی کمی پهن‌تر از خود متن است
    for m in measured:
        if m[3] == "id":
            content_w = max(content_w, m[4] + int(unit * 0.07))
    panel_w = min(int(w * 0.72), max(int(unit * 0.46), content_w + pad_x * 2))
    content_h = sum(m[5] for m in measured) + gap * (len(measured) - 1)
    panel_h = content_h + pad_y * 2
    x0 = int(cx - panel_w / 2)
    y0 = int(top_y)
    x1, y1 = x0 + panel_w, y0 + panel_h
    radius = int(unit * 0.035)

    overlay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    # سایه‌ی نرم زیر پنل
    od.rounded_rectangle((x0 + 3, y0 + 8, x1 + 3, y1 + 8), radius=radius,
                         fill=(0, 0, 0, 110))
    # بدنه‌ی شیشه‌ای
    od.rounded_rectangle((x0, y0, x1, y1), radius=radius,
                         fill=(10, 10, 18, 158), outline=(255, 255, 255, 84),
                         width=2)
    # هایلایت شیشه‌ای بالای پنل
    od.line((x0 + radius, y0 + 3, x1 - radius, y0 + 3),
            fill=(255, 255, 255, 120), width=2)
    frame.alpha_composite(overlay)

    # چیپ و متن‌ها روی لایه‌ی جدا کشیده و composite می‌شوند تا آلفای
    # شیشه‌ای درست blend شود (کشیدن مستقیم روی قاب، آلفا را خراب می‌کند).
    text_layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    y = y0 + pad_y
    for txt, font, fill, kind, tw, th in measured:
        if kind == "id":
            chip_pad_x = int(unit * 0.035)
            chip_pad_y = int(unit * 0.010)
            cx0 = int(cx - tw / 2 - chip_pad_x)
            cx1 = int(cx + tw / 2 + chip_pad_x)
            draw.rounded_rectangle(
                (cx0, y - chip_pad_y, cx1, y + th + chip_pad_y),
                radius=int((th + chip_pad_y * 2) / 2),
                fill=(255, 255, 255, 34), outline=(255, 255, 255, 120), width=2)
        # سایه‌ی متن + خود متن (وسط‌چین)
        _draw_fa(draw, (cx + 2, y + 2), txt, font, (0, 0, 0, 190), anchor="ma")
        _draw_fa(draw, (cx, y), txt, font, fill, anchor="ma")
        y += th + gap
    frame.alpha_composite(text_layer)


def _compose(frame_path, photo, name, username, user_id, out_path,
             photo_center_frac, photo_diam_frac, text_top_frac, premium=False):
    """هسته مشترک ساخت کارت: قاب + عکس دایره‌ای وسط + اسم/یوزر/آیدی زیر آن.

    premium=True برای کارت `.پنل` است: حلقه‌ی دوتایی طلایی/سفید دور عکس،
    سایه‌ی نرم و بلوک متنی شیشه‌ای (اسم، یوزرنیم، چیپ آیدی) وسط قاب.
    خود قاب کاربر دست‌نخورده می‌ماند؛ فقط عکس و متن رویش می‌نشیند.
    """
    Image, ImageDraw, ImageFont = _pil()
    frame = Image.open(frame_path).convert("RGBA")
    w, h = frame.size

    diam = int(w * photo_diam_frac)
    cx = int(w * photo_center_frac[0])
    cy = int(h * photo_center_frac[1])

    photo_img = None
    try:
        raw = _open_photo(Image, photo)
        if raw is not None:
            photo_img = circular_crop_photo(raw, diam)
    except Exception:
        photo_img = None  # عکس خراب = مثل نداشتن عکس رفتار می‌شود

    if photo_img is None:
        letter = (name or "?").strip()[:1].upper() or "?"
        photo_img = _gradient_circle(Image, ImageDraw, diam, letter)

    if premium:
        # سایه‌ی نرم زیر عکس
        shadow = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse(
            (cx - diam // 2, cy - diam // 2 + 10,
             cx + diam // 2, cy + diam // 2 + 10),
            fill=(0, 0, 0, 120))
        try:
            from PIL import ImageFilter
            shadow = shadow.filter(ImageFilter.GaussianBlur(8))
        except Exception:
            pass
        frame.alpha_composite(shadow)
        frame.alpha_composite(photo_img, (cx - diam // 2, cy - diam // 2))
        draw = ImageDraw.Draw(frame)
        r = diam // 2
        # حلقه‌ی طلایی بیرونی + حلقه‌ی سفید داخلی (پرمیوم)
        draw.ellipse((cx - r - 9, cy - r - 9, cx + r + 9, cy + r + 9),
                     outline=(212, 175, 55, 255), width=3)
        draw.ellipse((cx - r - 3, cy - r - 3, cx + r + 3, cy + r + 3),
                     outline=(255, 255, 255, 255), width=5)
        _compose_premium_text(Image, ImageDraw, ImageFont, frame, cx,
                              int(h * text_top_frac), name, username, user_id)
    else:
        # حلقه سفید نازک دور عکس
        ring = Image.new("RGBA", (diam + 10, diam + 10), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse((0, 0, diam + 10, diam + 10),
                                     outline=(255, 255, 255, 255), width=5)
        frame.alpha_composite(ring, (cx - (diam + 10) // 2, cy - (diam + 10) // 2))
        frame.alpha_composite(photo_img, (cx - diam // 2, cy - diam // 2))

        draw = ImageDraw.Draw(frame)
        max_text_w = int(w * 0.86)
        y = int(h * text_top_frac)
        y = _draw_centered_text(Image, draw, ImageDraw, ImageFont, w / 2, y,
                                (name or "").strip(), max_text_w,
                                max(20, int(w * 0.038)), (255, 255, 255, 255), bold=True)
        if username:
            uname = username if str(username).startswith("@") else "@" + str(username)
            y = _draw_centered_text(Image, draw, ImageDraw, ImageFont, w / 2, y, uname,
                                    max_text_w, max(16, int(w * 0.028)),
                                    (220, 235, 255, 255))
        if user_id is not None:
            y = _draw_centered_text(Image, draw, ImageDraw, ImageFont, w / 2, y,
                                    f"ID: {user_id}", max_text_w,
                                    max(14, int(w * 0.024)), (200, 210, 225, 255))

    # خروجی جمع‌وجور: حداکثر ۱۲۸۰ پیکسل عرض با حفظ نسبت قاب (۱۶:۹)،
    # تا کارت در چت افقی و کم‌ارتفاع دیده شود و فایل هم سبک بماند.
    if w > 1280:
        frame = frame.resize((1280, max(1, round(h * 1280 / w))), Image.LANCZOS)
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    frame.convert("RGB").save(out_path)
    return out_path


def panel_display_name(first_name=None, last_name=None) -> str:
    """نام نمایشی کپشن پنل؛ یوزرنیم عمداً در کپشن نمی‌آید."""
    name = " ".join(
        str(part).strip() for part in (first_name, last_name)
        if part and str(part).strip()
    )
    return name or "کاربر"


def build_panel_caption(name, user_id) -> str:
    """کپشن دقیق پیام واحد `.پنل`.

    فقط نام و آیدی عددی در بالا و دو خط ثابت پنل زیر آن؛ هیچ متن
    راهنما/پشتیبانی دیگری به پیام پنل چسبانده نمی‌شود.
    """
    display_name = str(name or "").strip() or "کاربر"
    from cianet.miniapp_api import plain_id
    return (
        f"{display_name} • {plain_id(user_id)}\n\n"
        "پنل مدیریت CiaNet Self ᵛ¹ˑ⁴\n"
        "گزینه‌های زیر را انتخاب بکن"
    )


def build_panel_caption_html(name, user_id, lang="fa") -> str:
    """کپشن پنل به‌صورت HTML تلگرام (نمونه‌ی کاربر): نام ایتالیک و
    آیدی عددی بالا، دو خط پنل داخل نقل‌قول برجسته‌ی باز (expanded،
    نه جمع‌شده) و ایتالیک. نام escape می‌شود."""
    import html as _html
    display_name = _html.escape(str(name or "").strip() or "کاربر")
    from cianet.miniapp_api import plain_id
    uid = _html.escape(plain_id(user_id))
    if lang == "en":
        body = ("CiaNet Self ᵛ¹ˑ⁴ management panel\n"
                "Choose an option below")
    else:
        body = ("پنل مدیریت CiaNet Self ᵛ¹ˑ⁴\n"
                "گزینه‌های زیر را انتخاب بکن")
    return (f"<i>{display_name}</i> •\n{uid}\n\n"
            f"<blockquote><i>{body}</i></blockquote>")


def build_welcome_card(frame_path, photo_path_or_bytes_or_None, name, username,
                       user_id, out_path):
    """کارت خوش‌آمد /start (پلن §18).

    قاب آبی سایبرپانک + عکس پروفایل دایره‌ای وسط + اسم، @یوزرنیم و آیدی
    عددی کوچک زیر آن. اگر عکس نباشد، دایره گرادیانی با حرف اول اسم می‌آید.
    ``frame_path`` اگر None باشد، قاب پیش‌فرض ``assets/welcome_frame.png``
    استفاده می‌شود. مسیر فایل خروجی را برمی‌گرداند.
    """
    # چیدمان افقی جمع‌وجور روی قاب ۱۶:۹: عکس دایره‌ای وسط، بلوک
    # شیشه‌ای اسم/@یوزرنیم/آیدی زیر آن، بدون پوشاندن برچسب‌های قاب.
    return _compose(
        frame_path or DEFAULT_WELCOME_FRAME,
        photo_path_or_bytes_or_None, name, username, user_id, out_path,
        photo_center_frac=(0.50, 0.385),
        photo_diam_frac=0.155,
        text_top_frac=0.585,
        premium=True,
    )


def build_panel_card(frame_path, photo_path_or_bytes_or_None, name, username,
                     user_id, out_path):
    """کارت `.پنل` (پلن §19) — افقی و جمع‌وجور مثل قاب آبی اصلی.

    روی همان قاب سایبرپانک آبی افقی ۱۶:۹ کاربر (@sadiq_AFG1 بالا،
    @CiaNet_Self_bot پایین) ساخته می‌شود، نه کارت عمودی بزرگ: عکس
    پروفایل دایره‌ای وسط قاب و اسم، @یوزرنیم و آیدی عددی روی پنل
    شیشه‌ای زیر آن چاپ می‌شود. ``frame_path`` اگر None باشد، قاب آبی
    پیش‌فرض استفاده می‌شود.
    """
    return _compose(
        frame_path or DEFAULT_WELCOME_FRAME,
        photo_path_or_bytes_or_None, name, username, user_id, out_path,
        photo_center_frac=(0.50, 0.385),
        photo_diam_frac=0.155,
        text_top_frac=0.585,
        premium=True,
    )
