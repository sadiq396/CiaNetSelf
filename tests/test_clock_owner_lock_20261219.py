# -*- coding: utf-8 -*-
"""Live 2026-12-19: ساعت و زمان button errored (Windows ZoneInfo
without tzdata) + panel must work ONLY for its opener, others get
exactly «این پنل مخصوص شما نیست و اجازه دسترسی ندارید!»."""
import asyncio, pathlib, sys, types
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
src = (ROOT/"tests/test_panel_ownership.py").read_text(encoding="utf-8")
exec(src.split("OWNER =")[0])  # telethon stub + HelperBot import

OWNER, OTHER, ADMIN = 8418550572, 123456789, 6891242026
assert HelperBot.PANEL_NOT_YOURS == "این پنل مخصوص شما نیست و اجازه دسترسی ندارید!"

# strict: stamped panel only opener — admin/linked/other blocked
enc = HelperBot._encode_owner_callback("hf:ck", OWNER)
assert HelperBot._check_panel_owner(enc, OWNER, chat_id=-1001) == (True, "hf:ck")
for who in (OTHER, ADMIN):
    assert HelperBot._check_panel_owner(enc, who, chat_id=-1001) == (False, "hf:ck"), who
    assert HelperBot._check_panel_owner(enc, who, chat_id=who, is_private=True)[0] is False
# legacy unstamped: only own PV
assert HelperBot._check_panel_owner("hclose", OWNER, chat_id=OWNER, is_private=True)[0]
assert not HelperBot._check_panel_owner("hclose", OTHER, chat_id=-1001)[0]
assert not HelperBot._check_panel_owner("hclose", OTHER, chat_id=OWNER, is_private=True)[0]

# clock page survives ZoneInfo failure (Windows without tzdata)
import cianet.bots.helper as hmod
_real = hmod.ZoneInfo
def _boom(name): raise Exception("ZoneInfoNotFoundError: "+name)
hmod.ZoneInfo = _boom
try:
    txt, rows = HelperBot.clock_page(OWNER)
    assert "کابل" in txt and "تهران" in txt and rows
    assert "ساعت الان" in HelperBot.live_clock_text()
    txt2, _ = HelperBot.clock_fonts_page(OWNER)
    assert "فونت ساعت" in txt2
finally:
    hmod.ZoneInfo = _real

# handler-level: hf:ck owner works, other/admin blocked with exact alert, no edit
class FakeClient:
    def __init__(self): self.handlers={}
    def on(self,b):
        def deco(fn): self.handlers[b]=fn; return fn
        return deco
class FakeEvent:
    def __init__(self,sid,data):
        self.sender_id=sid; self.data=data.encode(); self.answers=[]; self.edits=[]
        self.chat_id=-1001; self.is_private=False; self.inline_message_id="x"; self.message=None
        self.sender=types.SimpleNamespace(id=sid,first_name="ت",last_name=None,username="t")
    async def answer(self,text=None,alert=False): self.answers.append((text,alert))
    async def edit(self,text=None,**kw): self.edits.append((text,kw))
    async def respond(self,text=None,**kw): self.edits.append((text,kw))
    async def get_sender(self): return self.sender

bot=HelperBot(); bot.client=FakeClient(); bot._register()
cb=bot.client.handlers["CallbackQuery"]
HelperBot._panel_unlocked=staticmethod(lambda uid: True)
HelperBot._self_enabled=staticmethod(lambda uid: True)
async def run():
    for who in (OTHER, ADMIN):
        ev=FakeEvent(who, enc); await cb(ev)
        assert ev.edits==[] and ev.answers==[(HelperBot.PANEL_NOT_YOURS,True)], (who,ev.answers,ev.edits)
    hmod.ZoneInfo=_boom
    try:
        ev=FakeEvent(OWNER, enc); await cb(ev)
    finally:
        hmod.ZoneInfo=_real
    assert ev.edits and "ساعت" in str(ev.edits[0][0]), ev.edits
    # re-stamped buttons still belong to opener
    btns=[b for row in ev.edits[0][1].get("buttons") or [] for b in row]
    assert btns and all(HelperBot._decode_owner_callback(b.data.decode())[0]==OWNER for b in btns if not b.url)
asyncio.run(run())
print("OK clock tz fallback + strict panel owner lock")
