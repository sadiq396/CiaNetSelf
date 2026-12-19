# -*- coding: utf-8 -*-
"""ᵛ¹ˑ⁶ (2026-12-18 live): tool buttons errored + panel photo vanished
on button press; version 1.5; music search/suggestion in Mini App.
Inline (live-confirmed) and sadiq Mini App base must not break."""
import asyncio
import os
import pathlib
import re
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SELFBOT_DATA_DIR", tempfile.mkdtemp())

# --- version label everywhere user-visible ---
brand = (ROOT / "BRAND.json").read_text(encoding="utf-8")
assert '"version": "1.6"' in brand and "ᵛ¹ˑ⁶" in brand
for rel in ("cianet/welcome.py", "cianet/core.py",
            "web_static/miniapp/index.html", "web_static/miniapp/app.js"):
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert "ᵛ¹ˑ⁶" in text, rel
    assert "ᵛ¹ˑ⁴" not in text, rel
index = (ROOT / "web_static/miniapp/index.html").read_text(encoding="utf-8")
assert index.count("?v=100") == 5

# --- Mini App music page + API wiring ---
app_js = (ROOT / "web_static/miniapp/app.js").read_text(encoding="utf-8")
assert "PAGES.music" in app_js and "/api/miniapp/music" in app_js
assert "جستجو موزیک" in app_js and "پیشنهاد آهنگ" in app_js
web = (ROOT / "web_panel.py").read_text(encoding="utf-8")
assert '"/api/miniapp/music"' in web
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
assert "_run_music_request" in self_src
assert "claim_next_music_request" in self_src

# --- music queue: enqueue/claim/progress/finish, one active per user ---
from cianet import miniapp_api as ma
db = str(pathlib.Path(tempfile.mkdtemp()) / "t.db")
item = ma.enqueue_music_request(db, 111, "search", "دلبر")
assert item["status"] == "pending" and item["kind"] == "search"
again = ma.enqueue_music_request(db, 111, "suggest")
assert again["id"] == item["id"]  # no stacking on weak server
try:
    ma.enqueue_music_request(db, 222, "search", "  ")
    raise AssertionError("empty query accepted")
except ValueError:
    pass
claimed = ma.claim_next_music_request(db, [111])
assert claimed["id"] == item["id"] and claimed["status"] == "running"
ma.update_music_progress(db, item["id"], 55, "2.5 MB / 5.0 MB")
row = ma.list_music_requests(db, 111)[0]
assert row["progress"] == 55 and "MB" in row["detail"]
ma.finish_music_request(db, item["id"], True, "done")
row = ma.list_music_requests(db, 111)[0]
assert row["status"] == "done" and row["progress"] == 100
sug = ma.enqueue_music_request(db, 111, "suggest")
assert sug["kind"] == "suggest" and sug["id"] != item["id"]

# --- panel photo edit: photo kept, long caption split, no dead button ---
# Stub telethon (not installed in this env) like other tests.
if "telethon" not in sys.modules:
    tel = types.ModuleType("telethon")
    class _Btn:
        def __init__(self, text, data=None, url=None, style=None):
            self.text, self.data, self.url, self.style = text, data, url, style
    class _Button:
        @staticmethod
        def inline(text, data, style=None, **k):
            return _Btn(text, data, style=style)
        @staticmethod
        def url(text, url, **k):
            return _Btn(text, url=url)
        @staticmethod
        def text(text, **k):
            return _Btn(text)
    class _Client:
        def __init__(self, *a, **k):
            self.handlers = []
        def on(self, ev):
            def deco(fn):
                self.handlers.append(fn)
                return fn
            return deco
    class _Ev:
        def __init__(self, *a, **k):
            pass
    events = types.SimpleNamespace(
        CallbackQuery=_Ev, NewMessage=_Ev, InlineQuery=_Ev)
    errors = types.SimpleNamespace(
        FloodWaitError=type("FloodWaitError", (Exception,), {}),
        MessageNotModifiedError=type(
            "MessageNotModifiedError", (Exception,), {}))
    tel.Button, tel.TelegramClient = _Button, _Client
    tel.events, tel.errors = events, errors
    tel.__path__ = []
    sys.modules["telethon"] = tel
    sys.modules["telethon.events"] = events
    sys.modules["telethon.errors"] = errors
    for sub in ("tl", "tl.functions", "tl.functions.users",
                "tl.functions.account", "tl.functions.messages",
                "tl.functions.channels", "tl.functions.contacts",
                "tl.types", "sessions"):
        mod = types.ModuleType("telethon." + sub)
        mod.__path__ = []
        mod.__getattr__ = lambda name: type(name, (), {
            "__init__": lambda self, *a, **kw: None})
        sys.modules["telethon." + sub] = mod

from cianet.bots.helper import HelperBot
from cianet.bots.ui import UI


class FakeMsg:
    photo = "PHOTO"
    media = "PHOTO"


class FakeEvent:
    def __init__(self):
        self.sender_id = 111
        self.chat_id = 111
        self.is_private = True
        self.inline_message_id = None
        self.message = FakeMsg()
        self.edits, self.responds = [], []

    async def get_message(self):
        return self.message

    async def edit(self, text=None, *a, **k):
        vis = len(re.sub(r"<[^>]+>", "", str(text or "")))
        if vis > 1024:
            raise type("MediaCaptionTooLongError",
                       (Exception,), {})("caption too long")
        self.edits.append((text, k))
        return types.SimpleNamespace(id=1)

    async def respond(self, text=None, *a, **k):
        self.responds.append((text, k))
        return types.SimpleNamespace(id=2)


async def main():
    # short page: same photo re-attached, buttons stamped
    ev = FakeEvent()
    HelperBot._stamp_event(ev, owner_id=111)
    await ev.edit("صفحه ابزارها",
                  buttons=[[UI.go("بازگشت", "hh:fa")]])
    assert ev.edits and ev.edits[0][1].get("file") == "PHOTO", ev.edits
    # long page: short caption + buttons on photo, full text follows
    ev2 = FakeEvent()
    HelperBot._stamp_event(ev2, owner_id=111)
    long_text = "🧰 عنوان صفحه\n" + ("متن بلند قابلیت. " * 200)
    await ev2.edit(long_text, buttons=[[UI.go("بازگشت", "hh:fa")]])
    assert ev2.edits and ev2.edits[0][1].get("file") == "PHOTO"
    assert len(ev2.edits[0][0]) < 300
    assert ev2.responds and long_text in ev2.responds[0][0]
    # every tools-hub button page fits the caption rule via wrapper
    for page in range(6):
        for row in HelperBot.tools_hub_buttons("fa", page):
            for b in row:
                assert getattr(b, "data", None) or getattr(b, "url", None)

asyncio.run(main())
print("OK v1.5 panel photo + tools + music miniapp")
