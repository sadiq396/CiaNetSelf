# -*- coding: utf-8 -*-
"""Live bugs 2026-12-14 on ᵥ₁.₂:
1) Panel lock blocked the OWNER (new Telethon: btn.type.data).
2) Mini App initData invalid (panel service tokens empty/stale;
   tokens must also be read live from the owner's config files).
Run: python3 tests/test_v12_live_fixes_20261214.py
"""
import hashlib
import hmac
import json
import pathlib
import sys
import time
import types
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub ────────────────────────────────────────────────
_tl = types.ModuleType("telethon")


class _Btn:
    def __init__(self, text, data=None, url=None, **kw):
        self.text, self.data, self.url = text, data, url
        self.style = kw.get("style")


class _Button:
    @staticmethod
    def inline(text, data=None, **kw):
        return _Btn(text, data=data, **kw)

    @staticmethod
    def url(text, url, **kw):
        return _Btn(text, url=url, **kw)

    @staticmethod
    def clear():
        return None


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Button
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=lambda pattern=None: ("NewMessage", pattern),
    CallbackQuery="CallbackQuery", InlineQuery="InlineQuery")
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types",
             "telethon.tl.functions", "telethon.tl.functions.messages",
             "telethon.tl.functions.channels",
             "telethon.tl.functions.account",
             "telethon.tl.functions.users",
             "telethon.tl.functions.contacts",
             "telethon.tl.functions.photos",
             "telethon.tl.functions.stories",
             "telethon.tl.functions.bots",
             "telethon.tl.functions.payments",
             "telethon.tl.functions.help",
             "telethon.tl.functions.auth",
             "telethon.tl.functions.updates",
             "telethon.tl.functions.phone",
             "telethon.tl.functions.upload",
             "telethon.tl.functions.folders",
             "telethon.tl.functions.stats",
             "telethon.tl.functions.langpack",
             "telethon.tl.custom", "telethon.tl.patched",
             "telethon.extensions", "telethon.utils",
             "telethon.helpers", "telethon.crypto",
             "telethon.network", "telethon.sessions",
             "telethon.sync", "telethon.hints",
             "telethon.requestiter", "telethon.client",
             "telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy

from cianet.bots.helper import HelperBot  # noqa: E402
from cianet.miniapp_api import validate_init_data  # noqa: E402

OWNER, OTHER, ADMIN = 8418550572, 123456789, 6891242026

# ── 1a) NEW Telethon shape: data/url inside btn.type ─────────────
class _CbType:
    def __init__(self, data):
        self.data = data


class _UrlType:
    def __init__(self, url):
        self.url = url


class _NewBtn:
    """KeyboardInlineButton of telethon >= 1.46 (no .data/.url)."""
    def __init__(self, text, type_):
        self.text = text
        self.type = type_
        self.style = object()


rows = [[_NewBtn("ابزارها", _CbType(b"hb:fa:tools")),
         _NewBtn("پشتیبانی", _UrlType("https://t.me/sadiq_AFG1"))],
        [_NewBtn("بستن پنل", _CbType(b"hclose"))]]
stamped = HelperBot._own_buttons(rows, OWNER)
assert stamped[0][0].type.data == f"o{OWNER}|hb:fa:tools".encode(), \
    stamped[0][0].type.data
assert stamped[1][0].type.data == f"o{OWNER}|hclose".encode()
assert stamped[0][1].type.url == "https://t.me/sadiq_AFG1"
# originals untouched
assert rows[0][0].type.data == b"hb:fa:tools"
# owner allowed, other blocked, admin allowed
enc = stamped[0][0].type.data.decode()
assert HelperBot._check_panel_owner(enc, OWNER) == (True, "hb:fa:tools")
assert HelperBot._check_panel_owner(enc, OTHER) == (False, "hb:fa:tools")
HelperBot._is_admin = staticmethod(lambda uid: int(uid) == ADMIN)
assert HelperBot._check_panel_owner(enc, ADMIN)[0] is True
assert HelperBot._check_panel_owner("hclose", OWNER)[0] is False

# ── 1b) OLD Telethon shape still stamped ─────────────────────────
old = HelperBot._own_buttons([[_Btn("x", data=b"hclose"),
                               _Btn("y", url="https://t.me/x")]], OWNER)
assert old[0][0].data == f"o{OWNER}|hclose".encode()
assert old[0][1].url == "https://t.me/x" and old[0][1].data is None

# ── 2) initData signed by EITHER bot token validates ─────────────
def sign(token, user):
    data = {"auth_date": str(int(time.time())),
            "query_id": "AAEtest",
            "user": json.dumps(user, separators=(",", ":"))}
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(),
                      hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, dcs.encode(),
                            hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(data)


USER = {"id": OWNER, "first_name": "Albert", "username": "Albert_0119"}
TOK_MAIN, TOK_HELPER = "111:AAA-main", "222:BBB-helper"
for tok in (TOK_MAIN, TOK_HELPER):
    got = validate_init_data(sign(tok, USER), [TOK_MAIN, TOK_HELPER])
    assert got and got["id"] == OWNER, tok
assert validate_init_data(sign("999:WRONG", USER),
                          [TOK_MAIN, TOK_HELPER]) is None
assert validate_init_data(sign(TOK_MAIN, USER), []) is None

# panel must gather tokens from config files too (source check —
# importing web_panel needs FastAPI; the helper is pure file IO)
src = (ROOT / "web_panel.py").read_text(encoding="utf-8")
assert "_miniapp_bot_tokens" in src
assert '".env.example"' in src and "_env_file_values" in src
assert "_tokens = _miniapp_bot_tokens(m)" in src
# version stays ᵥ₁.₂
brand = json.loads((ROOT / "BRAND.json").read_text(encoding="utf-8"))
assert brand["version"] == "1.2" and brand["display_version"] == "ᵥ₁.₂"

print("ALL V1.2 LIVE-FIX TESTS PASS")
