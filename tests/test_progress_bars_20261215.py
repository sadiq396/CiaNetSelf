"""Items 6-9 (2026-12-15): Ookla-style speed test + shared ▰▱ bars
for delete-my, login code request, downloader/.کپی media."""
import asyncio
import os
import pathlib
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = pathlib.Path(__file__).resolve().parents[1]

from cianet.progress_bar import (
    AnimatedProgress, ProgressThrottle, format_bytes_mb,
    indeterminate_bar, percent_of, progress_bar, progress_text,
)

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

    _tl.Button = _Dummy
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


def test_bar_rendering_0_50_100():
    assert progress_bar(0) == "▱" * 10
    assert progress_bar(50) == "▰" * 5 + "▱" * 5
    assert progress_bar(100) == "▰" * 10
    assert progress_bar(60) == "▰" * 6 + "▱" * 4
    assert progress_bar(-5) == "▱" * 10
    assert progress_bar(250) == "▰" * 10
    assert progress_bar(None) == "▱" * 10
    assert len(indeterminate_bar(3)) == 10
    assert indeterminate_bar(0) != indeterminate_bar(1)
    assert percent_of(60, 100) == 60
    assert percent_of(5, None) is None and percent_of(5, 0) is None
    txt = progress_text("⏳ در حال حذف…", 60, done=60, total=100)
    assert "▰▰▰▰▰▰▱▱▱▱ 60%" in txt and "(60/100)" in txt
    unknown = progress_text("📥 در حال دانلود…", None, tick=1,
                            detail=format_bytes_mb(5 * 1024 * 1024))
    assert "%" not in unknown and "5.0 MB" in unknown


def test_throttle():
    th = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
    assert th.should_emit(0, now=100.0)          # first always
    assert not th.should_emit(2, now=100.5)      # too soon, small delta
    assert th.should_emit(6, now=100.6)          # >=5% jump
    assert not th.should_emit(8, now=101.0)
    assert th.should_emit(9, now=102.5)          # interval passed
    assert not th.should_emit(9, now=105.0)      # unchanged: no wasted edit
    assert th.should_emit(100, now=105.1)        # 100 always
    th2 = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
    assert th2.should_emit(None, now=0.0)
    assert not th2.should_emit(None, now=0.5)
    assert th2.should_emit(None, now=2.0)


def test_animated_progress_never_fakes_100():
    async def main():
        edits = []

        async def edit(text):
            edits.append(text)

        anim = AnimatedProgress(edit, "📲 در حال درخواست کد ورود…",
                                interval=0.01, tau=0.05).start()
        await asyncio.sleep(0.06)
        assert edits and "0%" in edits[0]
        assert all("100%" not in e for e in edits), edits
        assert anim.pct < 100
        await anim.finish("✅ کد ورود ارسال شد")
        assert "▰" * 10 + " 100%" in edits[-1]

        edits.clear()
        anim2 = AnimatedProgress(edit, "📲 در حال درخواست کد ورود…",
                                 interval=0.01, tau=10).start()
        await asyncio.sleep(0.03)
        await anim2.fail("درخواست کد ناموفق بود")
        assert edits[-1].startswith("❌") and "100%" not in edits[-1]
    asyncio.run(main())


def test_delete_my_live_progress():
    from cianet.bots.self import SelfBot

    class FakeClient:
        def __init__(self, n):
            self.msgs = [types.SimpleNamespace(
                id=i, out=True, sender_id=42) for i in range(1, n + 1)]
            self.deleted = []
            self.edits = []

        async def iter_messages(self, chat):
            for m in self.msgs:
                yield m

        async def delete_messages(self, chat, ids, revoke=True):
            self.deleted.extend(ids)

        async def edit_message(self, chat, msg_id, text):
            self.edits.append(text)

    async def main():
        bot = object.__new__(SelfBot)
        bot.my_id = 42
        bot.client = FakeClient(25)
        event = types.SimpleNamespace(chat_id=-1001, id=999)
        await bot._do_delete_my_messages(event, 20)
        assert len(bot.client.deleted) == 20
        joined = "\n".join(bot.client.edits)
        assert "25%" in joined and "(5/20)" in joined, bot.client.edits
        assert "50%" in joined and "(10/20)" in joined
        assert bot.client.edits[-1].startswith("✅ حذف شد: 20")
        assert "▰" * 10 + " 100%" in bot.client.edits[-1]
        assert "(20/20)" in bot.client.edits[-1]

        # limit=None: indeterminate while running, honest 100% at end
        bot.client = FakeClient(3)
        await bot._do_delete_my_messages(event, None)
        assert len(bot.client.deleted) == 3
        assert "100%" in bot.client.edits[-1]
        assert "(3/3)" in bot.client.edits[-1]
    asyncio.run(main())


def test_media_progress_callback_unknown_total():
    from cianet.bots.self import SelfBot

    async def main():
        edits = []

        async def edit(text):
            edits.append(text)

        cb = SelfBot._media_progress_callback(edit, "📥 در حال دانلود…")
        cb(50 * 1024 * 1024, 100 * 1024 * 1024)
        await asyncio.sleep(0)
        assert "▰" * 5 + "▱" * 5 + " 50%" in edits[-1]
        assert "50.0 MB / 100.0 MB" in edits[-1]
        cb2 = SelfBot._media_progress_callback(edit, "📥 در حال دانلود…")
        cb2(3 * 1024 * 1024, None)
        await asyncio.sleep(0)
        assert "%" not in edits[-1] and "3.0 MB" in edits[-1]
    asyncio.run(main())


def test_speedtest_premium_markup_and_measurement_kept():
    app = (ROOT / "web_static/miniapp/app.js").read_text()
    css = (ROOT / "web_static/miniapp/styles.css").read_text()
    for needle in ('id="spGo"', "speed-go", ">GO<", "spNeedle",
                   "gauge-tick", "spStepPing", "spStepDown", "spStepUp",
                   "spSummary", "function sweep", "setStep",
                   'id="spJitter"', "کیفیت اتصال"):
        assert needle in app, needle
    for cls in (".speed-go{", ".speed-step.active", ".gauge-needle",
                ".speed-summary", "@keyframes spPulse"):
        assert cls in css, cls
    # accurate Cloudflare parallel measurement + stop + IP info kept
    assert "speed.cloudflare.com/__down" in app
    assert "speed.cloudflare.com/__up" in app
    assert "STREAMS = 4" in app and "STREAMS = 3" in app
    assert 'id="spStop"' in app and "spIp" in app
    assert "فقط سرعت اینترنت گوشی/اتصال خودت" in app


def test_login_progress_wiring():
    admin = (ROOT / "cianet/bots/admin.py").read_text()
    seg = admin[admin.index("async def _do_send_code"):]
    seg = seg[:seg.index("# ── کیپد عددی")]
    assert "در حال درخواست کد" in seg
    assert "AnimatedProgress" in seg
    # 100% only after the real send_code_request returned
    assert seg.index("send_code_request") < seg.index("_progress.finish")
    assert "_progress.fail" in seg


def test_copy_and_downloader_progress_wiring():
    self_src = (ROOT / "cianet/bots/self.py").read_text()
    assert self_src.count("progress_callback=self._media_progress_callback") >= 4
    assert "در حال دانلود…" in self_src and "در حال ارسال…" in self_src
    worker = (ROOT / "cianet/downloader_worker.py").read_text()
    assert "progress_callback=_upload_progress" in worker
    assert "progress_text" in worker and "ProgressThrottle" in worker
    phase2 = (ROOT / "cianet/phase2.py").read_text()
    assert "progress_callback(None, done)" in phase2  # unknown total


if __name__ == "__main__":
    for _name, _fn in sorted(dict(globals()).items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("test_progress_bars_20261215: PASS")
