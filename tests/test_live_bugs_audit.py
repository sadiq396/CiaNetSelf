# -*- coding: utf-8 -*-
"""Stub tests for the live-bug audit checklist (no Telegram/network).

Run: python3 tests/test_live_bugs_audit.py
"""
import ast
import hashlib
import hmac
import io
import json
import pathlib
import sys
import time
import types
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub (same shape as test_activation_gate) ───────────
_tl = types.ModuleType("telethon")


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Dummy
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.messages", "telethon.tl.functions.channels",
             "telethon.tl.functions.account", "telethon.tl.functions.users",
             "telethon.tl.functions.contacts", "telethon.tl.functions.photos",
             "telethon.tl.functions.stories", "telethon.tl.functions.bots",
             "telethon.tl.functions.payments", "telethon.tl.functions.help",
             "telethon.tl.functions.auth", "telethon.tl.functions.updates",
             "telethon.tl.functions.phone", "telethon.tl.functions.upload",
             "telethon.tl.functions.folders", "telethon.tl.functions.stats",
             "telethon.tl.functions.langpack", "telethon.tl.custom",
             "telethon.tl.patched", "telethon.extensions", "telethon.utils",
             "telethon.helpers", "telethon.crypto", "telethon.network",
             "telethon.sessions", "telethon.sync", "telethon.hints",
             "telethon.requestiter", "telethon.client",
             "telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy

from cianet.miniapp_api import validate_init_data  # noqa: E402
from cianet.phone_validation import validate_phone, validate_national  # noqa: E402
from cianet.self_login import normalize_login_code  # noqa: E402
from cianet.hafez import fal_text  # noqa: E402


def sign(token, user):
    data = {"auth_date": str(int(time.time())),
            "query_id": "AAEtest",
            "user": json.dumps(user)}
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(),
                      hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, dcs.encode(),
                            hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(data)


USER = {"id": 424242, "first_name": "Real", "username": "realuser",
        "photo_url": "https://example.invalid/p.jpg"}
TOK_A, TOK_B = "111:AAA-main", "222:BBB-helper"
# initData signed by EITHER bot validates against BOTH tokens
for tok in (TOK_A, TOK_B):
    got = validate_init_data(sign(tok, USER), [TOK_A, TOK_B])
    assert got and got["id"] == 424242 and got["username"] == "realuser"
assert validate_init_data(sign("999:WRONG", USER), [TOK_A, TOK_B]) is None
tampered = sign(TOK_A, USER).replace("realuser", "hacker00")
assert validate_init_data(tampered, [TOK_A, TOK_B]) is None
assert validate_init_data("", [TOK_A, TOK_B]) is None
assert validate_init_data(sign(TOK_A, USER), []) is None

# invalid phone rejected, never advances; valid ones pass
for bad in ("", "abc", "+999123456", "+9370123", "+93777777777",
            "+989123", "0701234567", "+49151234567890123"):
    ok, _e, err = validate_phone(bad)
    assert not ok and err, bad
assert validate_phone("+93701234567")[0]
assert validate_phone("+989123456789")[0]
assert validate_national("DE", "49", "15123456789")[0]
assert not validate_national("AF", "93", "12345")[0]

# exactly-5-digit code
assert normalize_login_code("12 345") == "12345"
assert normalize_login_code("۱۲۳۴۵") == "12345"
for bad in ("1234", "123456", "a12345", "", None):
    assert normalize_login_code(bad) is None, bad

# fal Hafez is text
txt = fal_text({"title": "غزل ۱ حافظ", "verses": ["بیت یک", "بیت دو"],
                "interpretation": "تعبیر"})
assert "بیت یک" in txt and "تعبیر" in txt
helper_src = (ROOT / "cianet/bots/helper.py").read_text()
self_src = (ROOT / "cianet/bots/self.py").read_text()
assert "fal_text_html(fal)" in helper_src and "event.respond(" in helper_src
# panel ownership: owner encoded in every callback, others alerted
assert "PANEL_NOT_YOURS" in helper_src
assert "🚫 این پنل مال تو نیست، برو برای خودت فعال بکن" in helper_src
assert "_check_panel_owner" in helper_src and "_own_buttons" in helper_src
assert "await event.edit(text)" in self_src

# no demo anywhere in shipped code/docs
for path in ROOT.rglob("*"):
    if path.is_file() and "__pycache__" not in str(path) \
            and path.suffix in (".py", ".js", ".html", ".css", ".md",
                                ".txt", ".json") \
            and "tests" not in path.parts:
        body = path.read_text(errors="ignore")
        assert "demo" not in body.lower(), path

# no unofficial-warning banner in the Mini App
app_js = (ROOT / "web_static/miniapp/app.js").read_text()
styles = (ROOT / "web_static/miniapp/styles.css").read_text()
panel_src = (ROOT / "web_panel.py").read_text()
assert "unofficialBanner" not in app_js + styles
assert '"unofficial_warning"' not in panel_src
# Mini App gate: boot->login, back() cannot bypass, real profile only
assert "go(needsActivation() ? 'login' : 'home')" in app_js
assert "if (needsActivation() && SELF_PAGES[prev]) prev = 'login'" in app_js
assert "connectionMode: 1" in app_js and "twoFa: 1" in app_js
# Mini App no longer asks phone/code: inactive = locked, activate via bot
assert 'lgPhone' not in app_js and 'self-login/phone' not in app_js
assert 'سلف فعال نیست' in app_js and 'از ربات اصلی فعالش کن.' in app_js
assert 'data-activate' in app_js and "'_bot?start'" in app_js
assert "initDataUnsafe" in app_js and "self_logged_in: false" in app_js

# backend activation gate (extract + exec the pure helper)
tree = ast.parse(panel_src)
ns = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(
            node.targets[0], "id", "") == "_MINIAPP_SELF_CONTROL_PREFIXES":
        exec(compile(ast.Module([node], []), "gate", "exec"), ns)
    if isinstance(node, ast.FunctionDef) and \
            node.name == "_miniapp_path_needs_activation":
        exec(compile(ast.Module([node], []), "gate", "exec"), ns)
needs = ns["_miniapp_path_needs_activation"]
for p in ("/api/miniapp/self-toggle", "/api/miniapp/format-mode",
          "/api/miniapp/chats/1/send", "/api/miniapp/p2/secretary",
          "/api/miniapp/sessions"):
    assert needs(p, "POST"), p
for p in ("/api/miniapp/me", "/api/miniapp/wallet", "/api/miniapp/tickets",
          "/api/miniapp/market", "/api/miniapp/self-login/phone",
          "/api/miniapp/redeem", "/api/miniapp/help"):
    assert not needs(p, "POST"), p
assert not needs("/api/miniapp/connection-mode", "GET")
assert needs("/api/miniapp/connection-mode", "POST")
assert "if not is_admin and _miniapp_path_needs_activation(" in panel_src
assert 'for _name in ("ADMIN_BOT_TOKEN", "HELPER_BOT_TOKEN")' in panel_src

# main-bot stale-button gate + reporter admin exempt
saas_src = (ROOT / "cianet/bots/saas.py").read_text()
assert 'data in ("user_account", "user_reseller_info"' in saas_src
assert saas_src.count("not in (ROLE_OWNER, ROLE_ADMIN)") >= 3
assert 'START_COMMAND_PATTERN = r"(?i)^/start' in saas_src

# price candlestick dark card: crypto, gold, fiat (Persian title)
from PIL import Image  # noqa: E402
from cianet.core import render_price_card_bytes  # noqa: E402

logo_buf = io.BytesIO()
Image.new("RGBA", (200, 200), (247, 147, 26, 255)).save(logo_buf, "PNG")
candles = [(100 + i, 105 + i, 95 + i, 102 + i) for i in range(48)]
cases = [
    ("BTC", [("قیمت دلار", "$97,000.00"), ("قیمت تومان", "9,700,000,000 تومان"),
             ("قیمت افغانی", "6,800,000 افغانی"),
             ("تغییر ۲۴ ساعته", "+2.50%"), ("ساعت", "12:00:00")],
     logo_buf.getvalue(), candles),
    ("GOLD", [("طلای ۱۸ عیار (گرم)", "5,000,000 تومان"),
              ("طلای ۲۴ عیار (گرم)", "6,600,000 تومان"),
              ("ساعت", "12:00:00")], logo_buf.getvalue(), []),
    ("نرخ ارزها", [("دلار (USD)", "100,000 تومان"),
                   ("افغانی (AFN)", "1,400 تومان"),
                   ("یورو (EUR)", "110,000 تومان"),
                   ("ساعت", "12:00:00")], None, []),
]
for title, rows, logo, cd in cases:
    png = render_price_card_bytes(title, rows, logo, candles=cd)
    assert png, title
    img = Image.open(io.BytesIO(png)).convert("RGB")
    assert img.size == (1280, 720), (title, img.size)
    corner = img.getpixel((60, 60))  # dark card, not light/white
    assert max(corner) < 80, (title, corner)

print("ALL LIVE-BUG AUDIT STUB TESTS PASS")
