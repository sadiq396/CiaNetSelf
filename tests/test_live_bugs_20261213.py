# -*- coding: utf-8 -*-
"""Live bugs 2026-12-13: panel owner false-positive, edit-log spam,
Mini App no-phone lock, quote delivery, fal only in Tools, تایم in ساعت سلف."""
import pathlib, sys, types
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_tl = types.ModuleType("telethon")
class _Btn:
    def __init__(self, text, data=None, url=None, **kw):
        self.text, self.data, self.url = text, data, url
class _Button:
    @staticmethod
    def inline(text, data=None, **kw): return _Btn(text, data=data)
    @staticmethod
    def url(text, url, **kw): return _Btn(text, url=url)
    @staticmethod
    def clear(): return None
class _Dummy:
    def __init__(self, *a, **kw): pass
    def __call__(self, *a, **kw): return _Dummy()
_tl.Button = _Button; _tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(NewMessage=lambda pattern=None: ("NewMessage", pattern),
    CallbackQuery="CallbackQuery", InlineQuery="InlineQuery")
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl","telethon.tl.types","telethon.tl.functions",
  "telethon.tl.functions.messages","telethon.tl.functions.channels",
  "telethon.tl.functions.account","telethon.tl.functions.users",
  "telethon.tl.functions.contacts","telethon.tl.functions.photos",
  "telethon.tl.functions.stories","telethon.tl.functions.bots",
  "telethon.tl.functions.payments","telethon.tl.functions.help",
  "telethon.tl.functions.auth","telethon.tl.functions.updates",
  "telethon.tl.functions.phone","telethon.tl.functions.upload",
  "telethon.tl.functions.folders","telethon.tl.functions.stats",
  "telethon.tl.functions.langpack","telethon.tl.custom",
  "telethon.tl.patched","telethon.extensions","telethon.utils",
  "telethon.helpers","telethon.crypto","telethon.network",
  "telethon.sessions","telethon.sync","telethon.hints",
  "telethon.requestiter","telethon.client","telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub); _m.__getattr__ = lambda n, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda n: _Dummy
import cianet.bots.helper as helper_mod
from cianet.bots.helper import HelperBot
SELF_ACC, OWNER, OTHER = 8418550572, 6891242026, 123456789
enc = HelperBot._encode_owner_callback("hb:fa:tools", SELF_ACC)
# owner of the self account tapping panel stamped with self-account id
helper_mod.load_config = lambda: {"a": {"owner_user_id": OWNER, "tg_user_id": SELF_ACC}}
HelperBot._is_admin = staticmethod(lambda uid: False)
assert HelperBot._check_panel_owner(enc, SELF_ACC)[0] is True
assert HelperBot._check_panel_owner(enc, OWNER)[0] is True   # linked owner
assert HelperBot._check_panel_owner(enc, OTHER)[0] is False  # group member
assert HelperBot._check_panel_owner(enc, OTHER, chat_id=-1001, is_private=False)[0] is False
# stamped panel: only its owner, even in a private chat (2026-12-14);
# legacy unstamped callback in own PV still works
assert HelperBot._check_panel_owner(enc, OTHER, chat_id=OTHER, is_private=True)[0] is False
assert HelperBot._check_panel_owner("hclose", OTHER, chat_id=OTHER, is_private=True)[0] is True
assert HelperBot._check_panel_owner("hclose", OTHER)[0] is False

# LIVE 2026-12-13 screenshot: own panel in bot PV, chat_id != sender
# (chat_id is bot/peer id) must NOT say «این پنل مال تو نیست»
BOT_ID = 999000111
assert HelperBot._check_panel_owner(enc, SELF_ACC, chat_id=BOT_ID, is_private=True)[0] is True
assert HelperBot._check_panel_owner(enc, OTHER, chat_id=BOT_ID, is_private=True)[0] is False
assert HelperBot._check_panel_owner("hclose", OTHER, chat_id=BOT_ID, is_private=True)[0] is True
# positive chat_id alone = private peer, even if is_private flag missing
assert HelperBot._check_panel_owner(enc, OTHER, chat_id=OTHER, is_private=False)[0] is False
assert HelperBot._check_panel_owner("hclose", OTHER, chat_id=BOT_ID)[0] is True
# group/channel (negative) still locked for non-owner, owner/linked ok
assert HelperBot._check_panel_owner(enc, OTHER, chat_id=-100123, is_private=False)[0] is False
assert HelperBot._check_panel_owner(enc, SELF_ACC, chat_id=-100123, is_private=False)[0] is True
assert HelperBot._check_panel_owner(enc, OWNER, chat_id=-100123, is_private=False)[0] is True
assert HelperBot._check_panel_owner("hclose", OTHER, chat_id=-100123)[0] is False

# fal in main panel (in place of تایم), not in Tools
def flat(rows): return [b.text for r in rows for b in r]
assert any("فال حافظ" in t for t in flat(HelperBot.home_buttons("fa")))
assert not any("فال حافظ" in t for t in flat(HelperBot.tools_hub_buttons("fa", 0)))
assert any("ساعت و زمان" in t for t in flat(HelperBot.tools_hub_buttons("fa", 0)))
assert not any("تایم" in t for t in flat(HelperBot.home_buttons("fa")))
# تایم inside ساعت سلف page + many clock fonts
_txt, _rows = HelperBot.clock_page(OWNER)
assert "ساعت سلف" in _txt and any("ساعت و زمان" in t for t in flat(_rows))
assert any("فونت ساعت" in t for t in flat(_rows))
from cianet.core import FONT_CHOICES
assert len(FONT_CHOICES) >= 16, FONT_CHOICES
app = (ROOT/"web_static/miniapp/app.js").read_text()
assert "lgPhone" not in app and "self-login/phone" not in app
assert "سلف فعال نیست" in app and "از ربات اصلی فعالش کن." in app
assert "data-activate" in app and "'_bot?start'" in app
assert "head('ساعت سلف')" in app and "تایم" in app
assert app.count("'hafez') +") == 1  # only Tools row
self_src = (ROOT/"cianet/bots/self.py").read_text()
assert "if _is_priv:" in self_src and "_edit_notify_seen" in self_src
assert "فقط ویرایشِ ریپلای به پیام خود کاربر" in self_src
assert self_src.count("markdown_to_blockquote_html") >= 3
saas = (ROOT/"cianet/bots/saas.py").read_text()
assert "markdown_to_blockquote_html(text)" in saas
print("ALL LIVE-BUGS 20261213 TESTS PASS")
