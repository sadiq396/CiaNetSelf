# -*- coding: utf-8 -*-
"""Stub tests: activation sharing, .اطلاعات, time/fonts, presence,
edit log, expandable blockquote. Run: python3 tests/test_live_fixes_20261212.py"""
import pathlib, sys, tempfile, types
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_tl = types.ModuleType("telethon")
class _Btn:
    def __init__(self, text, data=None, url=None, **kw):
        self.text, self.data, self.url = text, data, url
class _Button:
    @staticmethod
    def inline(text, data=None, **kw): return _Btn(text, data=data, **kw)
    @staticmethod
    def url(text, url, **kw): return _Btn(text, url=url, **kw)
    @staticmethod
    def clear(): return None
class _Dummy:
    def __init__(self, *a, **kw): pass
    def __call__(self, *a, **kw): return _Dummy()
_tl.Button=_Button; _tl.TelegramClient=_Dummy
_tl.events=types.SimpleNamespace(NewMessage=_Dummy,CallbackQuery=_Dummy,InlineQuery=_Dummy,MessageEdited=_Dummy,MessageDeleted=_Dummy)
_tl.errors=types.SimpleNamespace()
sys.modules.setdefault("telethon",_tl)
for _sub in ("telethon.tl","telethon.tl.types","telethon.tl.functions","telethon.tl.functions.messages","telethon.tl.functions.channels","telethon.tl.functions.account","telethon.tl.functions.users","telethon.tl.functions.contacts","telethon.tl.functions.photos","telethon.tl.functions.stories","telethon.tl.functions.bots","telethon.tl.functions.payments","telethon.tl.functions.help","telethon.tl.functions.auth","telethon.tl.functions.updates","telethon.tl.functions.phone","telethon.tl.functions.upload","telethon.tl.functions.folders","telethon.tl.functions.stats","telethon.tl.functions.langpack","telethon.tl.custom","telethon.tl.patched","telethon.extensions","telethon.utils","telethon.helpers","telethon.crypto","telethon.network","telethon.sessions","telethon.sync","telethon.hints","telethon.requestiter","telethon.client","telethon.tl.alltlobjects"):
    _m=types.ModuleType(_sub); _m.__getattr__=lambda name,_D=_Dummy:_D; sys.modules.setdefault(_sub,_m)
_tl.__getattr__=lambda name:_Dummy

from cianet.self_login import self_is_activated, mark_activated, record_activation
from cianet import miniapp_api as api
from cianet.core import account_belongs_to, FONT_CHOICES, apply_font

UID=7606881561
with tempfile.TemporaryDirectory() as td:
    db=str(pathlib.Path(td)/"saas.db")
    # legacy user_id only + string ids: bot and Mini App must agree
    cfg={"albert_1":{"user_id":str(UID)}}
    assert account_belongs_to(cfg["albert_1"],"albert_1",UID)
    assert self_is_activated(cfg,UID,db)
    # durable record alone (stale config in other service)
    assert record_activation(db,[111,UID],"tag1")
    assert self_is_activated({},UID,db)
    assert self_is_activated({},111,db)
    assert not self_is_activated({},222,db)
    api.set_connection_mode(db,UID,"official")
    assert not self_is_activated(cfg,UID,db)
    api.set_connection_mode(db,UID,"unofficial")
    # mark_activated records owner+tg
    mark_activated(db,333,"t",tg_user_id=444)
    assert self_is_activated({},333,db) and self_is_activated({},444,db)
    # presence multi-id latest wins
    api.set_presence_mode(db,111,"offline")
    api.set_presence_mode(db,UID,"online")
    assert api.get_presence_mode_for_ids(db,[111,UID])=="online"

# info card: username without @, hidden phone
card=api.info_card_text("Albert",UID,"@albert",None,"bio here",photo_count=4)
assert "یوزرنیم:** albert" in card and "@albert" not in card
assert "مخفی" in card and "4 عکس" in card and "bio here" in card
card2=api.info_card_text("A",1,"x","+93700000000","",photo_count=0)
assert "+93700000000" in card2
# expandable blockquote, escaped
q=api.markdown_to_blockquote_html("✏️ **ادیت پیام**\n<script>`1`")
assert q.startswith("<blockquote expandable>") and "<b>ادیت پیام</b>" in q
assert "<script>" not in q and "&lt;script&gt;" in q and "<code>1</code>" in q
# fonts many + samples differ
assert len(FONT_CHOICES)>=16
assert apply_font("12:34","circled")!=apply_font("12:34","bold")

# static wiring
self_src=(ROOT/"cianet/bots/self.py").read_text()
assert 'text in ("مشخصات", "اطلاعات")' in self_src
assert "محل ادیت" in self_src and "یوزرنیم گروه" in self_src
assert "events.MessageEdited())" in self_src
assert "get_presence_mode_for_ids" in self_src
helper_src=(ROOT/"cianet/bots/helper.py").read_text()
assert '"🕐 ساعت و زمان"' in helper_src and "clock_fonts_page" in helper_src
assert "hf:ck:fonts" in helper_src and "hclock:now" in helper_src
app=(ROOT/"web_static/miniapp/app.js").read_text()
assert "'ساعت و زمان'" in app and "font-grid" in app and "data-font" in app
saas_src=(ROOT/"cianet/bots/saas.py").read_text()
assert "markdown_to_blockquote_html" in saas_src
print("test_live_fixes_20261212 PASS")
