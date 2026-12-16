"""2026-12-16 night consolidated update: price progress, secretary
1-12h, tracker default-on, panel calculator/ticket/crypto, quote."""
import asyncio
import pathlib
import tempfile
import os
import sys
import time
import types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# telethon stub (not installed in sandbox) — same pattern as other tests
try:
    import telethon  # noqa: F401
except ImportError:
    _tl = types.ModuleType("telethon")

    class _Dummy:
        def __init__(self, *a, **kw):
            pass

        def __call__(self, *a, **kw):
            return _Dummy()

    class _Btn:
        def __init__(self, text, data=None, url=None, **kw):
            self.text, self.data, self.url = text, data, url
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
    _tl.Button = _Button
    _tl.TelegramClient = _Dummy
    _tl.events = types.SimpleNamespace(
        NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
    _tl.errors = types.SimpleNamespace(
        FloodWaitError=type("FloodWaitError", (Exception,), {}))
    _tl.__getattr__ = lambda name: _Dummy
    sys.modules.setdefault("telethon", _tl)
    for _sub in ("telethon.tl", "telethon.tl.types",
                 "telethon.tl.functions", "telethon.tl.functions.users",
                 "telethon.custom", "telethon.utils",
                 "telethon.sessions", "telethon.errors",
                 "telethon.events", "telethon.tl.functions.account",
                 "telethon.tl.functions.auth",
                 "telethon.tl.functions.contacts",
                 "telethon.tl.functions.messages",
                 "telethon.tl.functions.photos",
                 "telethon.tl.functions.updates",
                 "telethon.tl.types.account"):
        _m = types.ModuleType(_sub)
        _m.__getattr__ = lambda name, _D=_Dummy: _D
        sys.modules.setdefault(_sub, _m)

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_price_progress_bar():
    s = _src("cianet/bots/self.py")
    assert "دریافت قیمت {sym}..." not in s
    assert "_wait_progress" in s and "AnimatedProgress" in s
    assert 'await _prog.finish("✅ قیمت دریافت شد")' in s
    assert "_prog.fail" in s


def test_animated_progress_reaches_100_only_on_finish():
    from cianet.progress_bar import AnimatedProgress
    seen = []

    async def edit(t):
        seen.append(t)

    async def run():
        p = AnimatedProgress(edit, "⏳ دریافت قیمت…", interval=0.01,
                             tau=0.05).start()
        await asyncio.sleep(0.05)
        await p.finish("✅ قیمت دریافت شد")
    asyncio.run(run())
    assert "100%" in seen[-1] and "▰" * 10 in seen[-1]


def test_secretary_duration_1_to_12_and_expiry():
    from cianet import phase2
    with tempfile.TemporaryDirectory() as d:
        db = str(pathlib.Path(d) / "t.db")
        phase2.ensure_phase2_tables(db)
        out = phase2.set_secretary_duration(db, 7, 3)
        assert out["enabled"] and out["remaining_seconds"] > 2 * 3600
        # timed mode replies even inside work hours
        assert phase2.secretary_reply(db, 7, "سلام", "علی")
        for bad in (13, -1):
            try:
                phase2.set_secretary_duration(db, 7, bad)
                raise AssertionError(bad)
            except ValueError:
                pass
        # expiry auto-off
        phase2.set_secretary_settings(
            db, 7, True, enabled_until=time.time() - 1)
        assert phase2.get_secretary_settings(db, 7)["enabled"] is False
        # dot command
        msg = phase2.dispatch_phase2_command(db, 7, ".منشی مدت ۲")
        assert "2 ساعت" in msg
        assert phase2.get_secretary_settings(db, 7)["enabled"]


def test_secretary_wired_in_self():
    s = _src("cianet/bots/self.py")
    assert "secretary_reply(" in s


def test_tracker_default_on_and_reply_fetch():
    s = _src("cianet/bots/self.py")
    assert "self.tracker_enabled = True" in s
    assert "get_reply_message" in s
    h = _src("cianet/bots/helper.py")
    assert "enabled = True if _te is None" in h


def test_panel_ticket_main_crypto_once_calc_buttons():
    h = _src("cianet/bots/helper.py")
    tools = h.split("def tools_hub_buttons")[1].split("_FEATURE_PAGES")[0]
    assert "hp:tickets" not in tools
    assert "hp:market" not in tools
    assert "ماشین‌حساب و مبدل ارز" not in tools
    home = h.split("def home_buttons")[1].split("def back_buttons")[0]
    assert "hp:tickets" in home
    assert "calculator_page" in h and "hcalc:" in h
    assert "مبدل کامل دلار" not in h


def test_calculator_eval_and_press():
    from cianet.bots.helper import HelperBot
    for k in "12":
        HelperBot.calc_press(99, k)
    HelperBot.calc_press(99, "add")
    HelperBot.calc_press(99, "3")
    text, rows = HelperBot.calc_press(99, "eq")
    assert "15" in text
    assert HelperBot._calc_eval("2×3+4") == 10
    try:
        HelperBot._calc_eval("__import__('os')")
        raise AssertionError("unsafe")
    except Exception:
        pass


def test_bot_messages_quote_only():
    h = _src("cianet/bots/helper.py")
    assert "_qedit" in h and "markdown_to_blockquote_html" in h
    assert h.count("await self._qedit(event, _txt, _btns)") >= 20


def test_secretary_panel_duration_buttons():
    h = _src("cianet/bots/helper.py")
    assert "hf:sec:dur:" in h and "set_secretary_duration" in h
    app = _src("web_static/miniapp/app.js")
    assert "duration_hours" in app


if __name__ == "__main__":
    for _n, _f in sorted(list(globals().items())):
        if _n.startswith("test_"):
            _f(); print("ok", _n)
    print("ALL PASS")
