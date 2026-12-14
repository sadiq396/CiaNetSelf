# -*- coding: utf-8 -*-
"""قالب‌بندی پیام همگانی CiaNet Self ᵛ¹ˑ³ — منبع مشترک مینی‌اپ و ربات.

فرمت‌ها مستقل و هم‌زمان‌اند (هر کدام روشن/خاموش جدا): quote, spoiler,
italic, bold, underline, strikethrough, monospace. هر فرمت فعال روی کل
متن اعمال می‌شود و در ربات به entity واقعی تلگرام تبدیل می‌شود؛
offset/length تلگرام برحسب واحد UTF-16 است (ایموجی‌های astral دو واحد).
این ماژول stdlib خالص است؛ Telethon فقط داخل telethon_entities و به‌صورت
تنبل import می‌شود تا تست‌پذیر بماند.
"""
from __future__ import annotations

import json

BROADCAST_FORMATS = (
    "quote", "spoiler", "italic", "bold", "underline",
    "strikethrough", "monospace",
)

FORMAT_LABELS_FA = {
    "quote": "نقل‌قول",
    "spoiler": "اسپویلر",
    "italic": "ایتالیک",
    "bold": "پررنگ",
    "underline": "زیرخط",
    "strikethrough": "خط‌خورده",
    "monospace": "مونواسپیس",
}

# سقف کپشن عکس تلگرام و سقف متن پیام همگانی بدون عکس
CAPTION_MAX = 1024
TEXT_MAX = 4000
PHOTO_MAX_BYTES = 8 * 1024 * 1024

_ENTITY_NAMES = {
    "quote": "MessageEntityBlockquote",
    "spoiler": "MessageEntitySpoiler",
    "italic": "MessageEntityItalic",
    "bold": "MessageEntityBold",
    "underline": "MessageEntityUnderline",
    "strikethrough": "MessageEntityStrike",
    "monospace": "MessageEntityCode",
}

_IMAGE_TYPES = (
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
)


def normalize_formats(formats) -> list:
    """فقط فرمت‌های شناخته‌شده، بدون تکرار، با ترتیب ثابت BROADCAST_FORMATS.

    مقدار ناشناخته خطاست (ValueError) تا فرانت/ادمین اشتباهش را ببیند،
    نه اینکه بی‌صدا قالب گم شود.
    """
    if formats is None:
        return []
    if isinstance(formats, str):
        formats = parse_formats(formats)
    wanted = []
    for f in formats or []:
        name = str(f or "").strip().lower()
        if not name:
            continue
        if name not in BROADCAST_FORMATS:
            raise ValueError(f"قالب نامعتبر است: {name}")
        if name not in wanted:
            wanted.append(name)
    return [f for f in BROADCAST_FORMATS if f in wanted]


def parse_formats(raw) -> list:
    """خواندن formats از DB: JSON list (فرمت ذخیره) یا رشته‌ی کامادار قدیمی."""
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        try:
            return normalize_formats(list(raw))
        except ValueError:
            return [f for f in BROADCAST_FORMATS if f in raw]
    text = str(raw).strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except Exception:
        data = [p.strip() for p in text.split(",")]
    if isinstance(data, str):
        data = [data]
    try:
        return normalize_formats(data)
    except ValueError:
        return [f for f in BROADCAST_FORMATS if f in (data or [])]


def dump_formats(formats) -> str:
    return json.dumps(normalize_formats(formats), ensure_ascii=False)


def utf16_length(text: str) -> int:
    """طول متن برحسب واحد UTF-16 — همان چیزی که entity تلگرام می‌خواهد."""
    return len((text or "").encode("utf-16-le")) // 2


def entity_specs(text: str, formats) -> list:
    """مشخصات entity برای کل متن: [{format, offset, length}] (UTF-16)."""
    text = text or ""
    if not text:
        return []
    length = utf16_length(text)
    return [{"format": f, "offset": 0, "length": length}
            for f in normalize_formats(formats)]


def telethon_entities(text: str, formats) -> list:
    """entityهای واقعی Telethon برای کل متن (خالی اگر متنی/فرمتی نیست)."""
    specs = entity_specs(text, formats)
    if not specs:
        return []
    from telethon.tl import types as _types
    out = []
    for spec in specs:
        cls = getattr(_types, _ENTITY_NAMES[spec["format"]])
        if spec["format"] == "quote":
            # نقل‌قول باز (نه تاشده)؛ نسخه‌های قدیمی‌تر collapsed ندارند
            try:
                out.append(cls(offset=spec["offset"],
                               length=spec["length"], collapsed=False))
                continue
            except TypeError:
                pass
        out.append(cls(offset=spec["offset"], length=spec["length"]))
    return out


def sniff_image(data: bytes):
    """(ext, mime) از magic bytes عکس واقعی، وگرنه None. سقف حجم با caller."""
    if not data:
        return None
    for magic, ext, mime in _IMAGE_TYPES:
        if data.startswith(magic):
            return ext, mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


__all__ = [
    "BROADCAST_FORMATS", "FORMAT_LABELS_FA", "CAPTION_MAX", "TEXT_MAX",
    "PHOTO_MAX_BYTES", "normalize_formats", "parse_formats",
    "dump_formats", "utf16_length", "entity_specs", "telethon_entities",
    "sniff_image",
]
