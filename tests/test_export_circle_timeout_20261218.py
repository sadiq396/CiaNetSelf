# -*- coding: utf-8 -*-
"""گیر ۹۰٪ خروجی چت + فیلم→دایره (2026-12-18).

علت: نوار تا ۹۰ بالا می‌رود و ۱۰۰ فقط با پایان واقعی کار می‌آید،
ولی اسکن دیالوگ‌ها/خواندن تاریخچه مهلت نداشت، دانلود رسانه‌ی
خروجی تا ۶۰ فایل × ۲۵ ثانیه طول می‌کشید و تبدیل فیلم دانلود/ارسال
بدون مهلت + ffmpeg سنگین ۶۴۰/veryfast با مهلت ۱۸۰ ثانیه داشت.

این تست: گروه = تازه‌ترین ۵۰ پیام، پیوی = همه‌ی پیام‌ها، هر مرحله
مهلت سخت دارد و با تمام‌شدن مهلت نتیجه‌ی جزئی/خطای فارسی می‌آید،
ffmpeg هنگام timeout کشته می‌شود و لینک خروجی به پیوی ربات کمکی
تحویل داده می‌شود (با راه جایگزین اگر ادیت پیام پیشرفت نشد).
آفلاین با فیک‌ها؛ تلتون لازم نیست (متدها با AST بیرون کشیده می‌شوند).
"""
import ast
import asyncio
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import types
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cianet.chat_export import (  # noqa: E402
    GROUP_EXPORT_MESSAGE_LIMIT, ChatArchiveStore, create_export_link,
    export_message_limit, is_group_chat_id, resolve_export_link,
    trim_export_messages,
)
from cianet.progress_bar import AnimatedProgress, progress_text  # noqa: E402

SELF_SRC = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
TREE = ast.parse(SELF_SRC)


def _extract(names, extra=None):
    """توابع/متدهای نام‌برده از self.py بدون ایمپورت تلتون."""
    nodes = []
    for node in TREE.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name in names:
            nodes.append(node)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef,
                                    ast.AsyncFunctionDef)) \
                        and sub.name in names:
                    nodes.append(sub)
    assert {n.name for n in nodes} == set(names), names
    ns = {"asyncio": asyncio, "os": os, "subprocess": subprocess,
          "time": time}
    # ثابت‌های مهلت ماژول هم از خود سورس خوانده می‌شوند.
    for node in TREE.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id.startswith(
                    ("_EXPORT_", "_CONVERT_")):
            ns[node.targets[0].id] = eval(  # noqa: S307 - ثابت عددی سورس
                compile(ast.Expression(node.value),
                        "const", "eval"), {"__builtins__": {}}, {})
    if extra:
        ns.update(extra)
    exec(compile(ast.Module(body=nodes, type_ignores=[]),
                 "self_extract", "exec"), ns)
    return ns


HELPERS = _extract(["_export_is_group", "_collect_with_deadline",
                    "_run_ffmpeg", "_circle_film_argv"])
_export_is_group = HELPERS["_export_is_group"]
_collect = HELPERS["_collect_with_deadline"]
_run_ffmpeg = HELPERS["_run_ffmpeg"]
_circle_argv = HELPERS["_circle_film_argv"]


def _ts(i):
    return datetime(2026, 12, 16, 10, 0,
                    tzinfo=timezone.utc).timestamp() + i * 60


def _seed(store, owner, chat, n):
    rows = [{"msg_id": i, "text": f"پیام شماره {i}",
             "sender_id": abs(chat), "sender_name": "فرستنده",
             "date_ts": _ts(i), "peer_name": "چت نمونه"}
            for i in range(1, n + 1)]
    assert store.add_messages_bulk(owner, chat, rows) == n


# ── ۱) گروه ۵۰ تای تازه، پیوی همه ───────────────────────────────
def test_group_latest_50_pv_all():
    assert GROUP_EXPORT_MESSAGE_LIMIT == 50
    assert is_group_chat_id(-100123456) and is_group_chat_id(-42)
    assert not is_group_chat_id(555000111)
    assert export_message_limit(-100123456) == 50
    assert export_message_limit(555000111) is None
    assert _export_is_group(-100123456)
    assert not _export_is_group(555000111)
    assert _export_is_group(
        555, types.SimpleNamespace(title="گروه", first_name=None))
    msgs = list(range(1, 81))
    assert trim_export_messages(msgs, -1001) == list(range(31, 81))
    assert trim_export_messages(msgs, 555) == msgs

    with tempfile.TemporaryDirectory() as tmp:
        store = ChatArchiveStore(os.path.join(tmp, "saas.db"),
                                 os.path.join(tmp, "archive"))
        _seed(store, 111, -100999, 80)
        _seed(store, 111, 555, 80)
        # خواندن تازه‌ترین‌ها با ترتیب زمانی درست
        latest = store.list_messages(111, -100999, latest_limit=50)
        assert [r["msg_id"] for r in latest] == list(range(31, 81))
        code, count = create_export_link(store, 111, -100999)
        assert code and count == 50
        doc = open(resolve_export_link(store.db_path, code),
                   encoding="utf-8").read()
        assert "پیام شماره 80" in doc and "پیام شماره 31" in doc
        # پیام‌های قدیمی‌تر از ۵۰ تای تازه در صفحه نیستند
        for old_i in (1, 10, 30):
            assert f"پیام شماره {old_i}<" not in doc
        code2, count2 = create_export_link(store, 111, 555)
        assert code2 and count2 == 80
        doc2 = open(resolve_export_link(store.db_path, code2),
                    encoding="utf-8").read()
        assert "پیام شماره 1" in doc2 and "پیام شماره 80" in doc2


# ── ۲) مهلت سخت جمع‌کردن تاریخچه + کشتن ffmpeg ──────────────────
async def _deadline_and_ffmpeg():
    async def slow():
        yield 1
        yield 2
        await asyncio.sleep(5)
        yield 3

    started = time.monotonic()
    items, complete = await _collect(slow(), 0.25)
    assert items == [1, 2] and complete is False
    assert time.monotonic() - started < 1.5

    async def fast():
        for i in range(3):
            yield i

    assert await _collect(fast(), 5) == ([0, 1, 2], True)

    async def broken():
        yield 1
        raise RuntimeError("connection dropped")

    # خطای وسط خواندن هم پیام خوانده‌شده را دور نمی‌اندازد
    assert await _collect(broken(), 5) == ([1], False)

    # ffmpeg گیرکرده واقعاً کشته می‌شود، نه رها در پس‌زمینه
    started = time.monotonic()
    try:
        await _run_ffmpeg(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout=0.3)
        raise AssertionError("expected TimeoutError")
    except (asyncio.TimeoutError, TimeoutError):
        pass
    assert time.monotonic() - started < 2.0
    rc, _err = await _run_ffmpeg(
        [sys.executable, "-c", "pass"], timeout=10)
    assert rc == 0

    argv = _circle_argv("ffmpeg", "in.mp4", "out.mp4")
    joined = " ".join(argv)
    assert "scale=480:480" in joined and "640" not in joined
    assert "ultrafast" in argv and "veryfast" not in argv
    assert argv[argv.index("-crf") + 1] == "28"
    assert argv[argv.index("-t") + 1] == "60"
    assert argv[argv.index("-threads") + 1] == "1"

    # سقف‌ها واقعاً محدودند (نه مهلت‌های چنددقیقه‌ای قبلی)
    assert HELPERS["_EXPORT_MEDIA_TOTAL_TIMEOUT"] <= 60
    assert HELPERS["_EXPORT_MEDIA_FILE_TIMEOUT"] <= 15
    assert HELPERS["_EXPORT_MEDIA_MAX_DOWNLOADS"] <= 30
    assert HELPERS["_EXPORT_HISTORY_TIMEOUT_PV"] <= 60
    assert HELPERS["_CONVERT_FFMPEG_TIMEOUT"] <= 60
    assert HELPERS["_CONVERT_DOWNLOAD_TIMEOUT"] <= 60
    assert HELPERS["_CONVERT_SEND_TIMEOUT"] <= 60


# ── ۳) ادغام تاریخچه: سقف گروه/پیوی + مهلت رسانه و تاریخچه ─────
class _FakeMsg:
    def __init__(self, mid, photo=False, download_sleep=0):
        self.id = mid
        self.action = None
        self.raw_text = f"متن {mid}"
        self.out = False
        self.photo = object() if photo else None
        self.document = object() if photo else None
        self.voice = self.video_note = self.video = None
        self.gif = self.sticker = self.audio = None
        self.contact = self.geo = self.venue = self.poll = None
        self.media = types.SimpleNamespace(ttl_seconds=None)
        self.file = types.SimpleNamespace(
            size=1000, mime_type="image/jpeg", duration=None,
            name="p.jpg")
        self.sender = types.SimpleNamespace(
            first_name="فرستنده", last_name=None, username="sender")
        self.sender_id = 555
        self.date = datetime(2026, 12, 16, 10, 0,
                             tzinfo=timezone.utc)
        self.reply_to_msg_id = None
        self._download_sleep = download_sleep

    async def download_media(self, file=None):
        if self._download_sleep:
            await asyncio.sleep(self._download_sleep)
        return b"\xff\xd8photo"


class _FakeHistoryClient:
    def __init__(self, msgs, hang_after=None):
        self.msgs = msgs            # تازه به قدیمی
        self.hang_after = hang_after
        self.limits = []

    def iter_messages(self, target, limit=None):
        self.limits.append(limit)
        msgs = self.msgs if limit is None else self.msgs[:limit]
        hang_after = self.hang_after

        async def gen():
            for i, m in enumerate(msgs):
                if hang_after is not None and i >= hang_after:
                    await asyncio.sleep(5)
                yield m
        return gen()


class _FakeStore:
    def __init__(self):
        self.rows = []

    def list_messages(self, owner, chat_id):
        return []

    def add_messages_bulk(self, owner, chat_id, rows):
        self.rows = list(rows)
        return len(rows)


async def _merge_cases():
    ns = _extract(["_merge_live_history"], extra=HELPERS)
    merge = ns["_merge_live_history"]
    msgs = [_FakeMsg(i) for i in range(80, 0, -1)]

    # گروه: فقط ۵۰ تای تازه از تلگرام خواسته می‌شود
    client = _FakeHistoryClient(msgs)
    store = _FakeStore()
    stored, complete = await merge(
        types.SimpleNamespace(client=client), store, 111, -100999,
        None, {})
    assert client.limits == [50] and stored == 50 and complete
    assert [r["msg_id"] for r in store.rows] == list(range(31, 81))

    # پیوی: همه‌ی پیام‌ها (بدون سقف تعداد)
    client = _FakeHistoryClient(msgs)
    store = _FakeStore()
    stored, complete = await merge(
        types.SimpleNamespace(client=client), store, 111, 555,
        None, {})
    assert client.limits == [None] and stored == 80 and complete
    assert [r["msg_id"] for r in store.rows] == list(range(1, 81))

    # تاریخچه گیر می‌کند: همان‌چه خوانده شده برمی‌گردد، نه گیر ۹۰٪
    ns["_EXPORT_HISTORY_TIMEOUT_PV"] = 0.3
    client = _FakeHistoryClient(msgs, hang_after=3)
    store = _FakeStore()
    started = time.monotonic()
    stored, complete = await merge(
        types.SimpleNamespace(client=client), store, 111, 555,
        None, {})
    assert stored == 3 and complete is False
    assert time.monotonic() - started < 1.5
    ns["_EXPORT_HISTORY_TIMEOUT_PV"] = \
        HELPERS["_EXPORT_HISTORY_TIMEOUT_PV"]

    # دانلود رسانه گیر می‌کند: بودجه‌ی کلی تمام می‌شود ولی متن
    # همه‌ی پیام‌ها می‌آید و خروجی تمام می‌شود
    ns["_EXPORT_MEDIA_TOTAL_TIMEOUT"] = 0.35
    ns["_EXPORT_MEDIA_FILE_TIMEOUT"] = 0.1
    photo_msgs = [_FakeMsg(i, photo=True, download_sleep=5)
                  for i in range(20, 0, -1)]
    client = _FakeHistoryClient(photo_msgs)
    store = _FakeStore()
    started = time.monotonic()
    stored, complete = await merge(
        types.SimpleNamespace(client=client), store, 111, 555,
        None, {})
    assert stored == 20 and complete
    assert all(r["media_bytes"] is None for r in store.rows)
    assert time.monotonic() - started < 1.5


# ── ۴) فیلم→دایره: موفقیت، timeout ffmpeg، timeout ارسال ───────
async def _circle_cases():
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "film.mp4")
        open(src, "wb").write(b"fake")
        base = os.path.join(tmp, "conv")
        stages = []

        async def stage(title):
            stages.append(title)

        sent = []

        class Client:
            def __init__(self, hang=False):
                self.hang = hang

            async def send_file(self, chat_id, out, **kw):
                if self.hang:
                    await asyncio.sleep(5)
                sent.append((chat_id, out, kw))

        def make_ns(run_ffmpeg, send_timeout=None):
            ns = _extract(
                ["_convert_to_circle"],
                extra=dict(HELPERS, find_ffmpeg=lambda: "ffmpeg",
                           _FFMPEG_MISSING_FA="❌ ffmpeg نیست",
                           _run_ffmpeg=run_ffmpeg))
            if send_timeout is not None:
                ns["_CONVERT_SEND_TIMEOUT"] = send_timeout
            return ns["_convert_to_circle"]

        async def ok_ffmpeg(argv, timeout):
            assert timeout <= 60
            assert "scale=480:480" in " ".join(argv)
            open(argv[-1], "wb").write(b"note")
            return 0, b""

        event = types.SimpleNamespace(chat_id=555)
        convert = make_ns(ok_ffmpeg)
        ok, err = await convert(
            types.SimpleNamespace(client=Client()), event, src, base,
            [src], stage=stage)
        assert (ok, err) == (True, None)
        assert sent and sent[0][2] == {"video_note": True}
        assert any("تبدیل فیلم به دایره" in t for t in stages)
        assert any("ارسال ویدیوی دایره‌ای" in t for t in stages)

        async def timeout_ffmpeg(argv, timeout):
            raise TimeoutError

        sent.clear()
        convert = make_ns(timeout_ffmpeg)
        ok, err = await convert(
            types.SimpleNamespace(client=Client()), event, src, base,
            [src], stage=stage)
        assert not ok and "طول کشید" in err and not sent

        convert = make_ns(ok_ffmpeg, send_timeout=0.2)
        started = time.monotonic()
        ok, err = await convert(
            types.SimpleNamespace(client=Client(hang=True)), event,
            src, base, [src], stage=stage)
        assert not ok and "ارسال ویدیوی دایره‌ای طول کشید" in err
        assert time.monotonic() - started < 1.5


# ── ۵) تحویل لینک به پیوی ربات کمکی + پایان ۱۰۰٪/خطا ───────────
async def _delivery_cases():
    with tempfile.TemporaryDirectory() as tmp:
        store = ChatArchiveStore(os.path.join(tmp, "saas.db"),
                                 os.path.join(tmp, "archive"))
        _seed(store, 111, 555, 3)
        _seed(store, 111, -100999, 80)
        edits = []
        delivered = []

        async def edit(text):
            edits.append(text)

        class FakeSelf:
            tag = "test"
            _export_me_cache = types.SimpleNamespace(
                first_name="مالک", last_name=None, username="owner",
                id=111)

            def __init__(self, deliver_mode="ok"):
                self.deliver_mode = deliver_mode
                self.merge_calls = []
                outer = self

                class Client:
                    async def download_profile_photo(self, *a, **kw):
                        return None

                    async def get_me(self):
                        return outer._export_me_cache
                self.client = Client()

            def _owner_uid(self):
                return 111

            def _chat_archive_store(self):
                return store

            async def _helper_progress(self, owner, title):
                return object(), edit

            async def _resolve_export_entity(self, chat_id, peer=None):
                if chat_id < 0:
                    return types.SimpleNamespace(
                        title="گروه نمونه", first_name=None,
                        username="group", id=abs(chat_id))
                return types.SimpleNamespace(
                    first_name="آرمین", last_name=None,
                    username="armin", id=chat_id)

            async def _merge_live_history(self, store_, owner, chat_id,
                                          ent, profile, is_group=None):
                self.merge_calls.append((chat_id, is_group))
                return 0, True

            async def _deliver_to_bot_pv(self, text=None,
                                         via_helper=True):
                if self.deliver_mode == "hang":
                    await asyncio.sleep(5)
                if self.deliver_mode == "fail":
                    return None
                delivered.append((text, via_helper))
                return "پیوی ربات کمکی"

        ns = _extract(
            ["_send_chat_export"],
            extra=dict(HELPERS, AnimatedProgress=AnimatedProgress,
                       progress_text=progress_text,
                       _IRAN_TZ=timezone.utc))
        send_export = ns["_send_chat_export"]

        # پیوی: لینک با راه جایگزین به پیوی ربات کمکی می‌رسد و
        # پیام پیشرفت ۱۰۰٪ می‌شود (ادیت مستقیم اینجا در دسترس
        # نیست چون تلتون نصب نیست؛ راه دوم باید لینک را برساند)
        fake = FakeSelf()
        ok, count, dest = await send_export(fake, 555)
        assert ok and count == 3 and dest == "پیوی ربات کمکی"
        assert fake.merge_calls == [(555, False)]
        assert delivered and delivered[0][1] is True
        assert "/e/" in delivered[0][0]
        assert "3 پیام" in delivered[0][0]
        assert edits and "100%" in edits[-1], edits[-1]

        # گروه: سقف ۵۰ در متن تحویل و شمارش خروجی
        delivered.clear()
        edits.clear()
        fake = FakeSelf()
        ok, count, dest = await send_export(fake, -100999)
        assert ok and count == 50 and dest == "پیوی ربات کمکی"
        assert fake.merge_calls == [(-100999, True)]
        assert "تازه‌ترین 50 پیام گروه" in delivered[0][0]
        assert "100%" in edits[-1]

        # تحویل ناموفق: خطای فارسی واضح، نه گیر روی ۹۰٪
        edits.clear()
        fake = FakeSelf(deliver_mode="fail")
        ok, count, dest = await send_export(fake, 555)
        assert not ok and count == 3 and dest is None
        assert "ارسالش به پیوی ربات" in edits[-1]
        assert "90%" not in edits[-1]

        # تحویل گیرکرده: مهلت سخت تمامش می‌کند
        ns["_EXPORT_DELIVER_TIMEOUT"] = 0.2
        edits.clear()
        fake = FakeSelf(deliver_mode="hang")
        started = time.monotonic()
        ok, count, dest = await send_export(fake, 555)
        assert not ok and dest is None
        assert time.monotonic() - started < 2.0
        assert "❌" in edits[-1]


# ── ۶) سیم‌کشی سورس: هیچ مرحله‌ای بدون مهلت نمانده ──────────────
def test_source_wiring_no_unbounded_stage():
    # تاریخچه/دیالوگ/رسانه‌ی قبلیِ بدون مهلت رفته‌اند
    assert "iter_messages(target, limit=500)" not in SELF_SRC
    assert "downloads >= 60" not in SELF_SRC
    assert "timeout=180" not in SELF_SRC.split(
        "_handle_music_cmd")[0].split("_handle_photo_convert")[1]
    assert "_collect_with_deadline" in SELF_SRC
    assert "limit=_EXPORT_GROUP_LIMIT if group else None" in SELF_SRC
    assert "media_deadline" in SELF_SRC
    # دانلود/ارسال تبدیل و ffmpeg کشنده
    assert "r.download_media(file=src)" in SELF_SRC
    assert "_CONVERT_DOWNLOAD_TIMEOUT" in SELF_SRC
    assert "create_subprocess_exec" in SELF_SRC
    assert "proc.kill()" in SELF_SRC
    assert "scale=640:640" not in SELF_SRC
    # خروجی: مرحله‌ها، مهلت ساخت/تحویل، گارد کلی و پایان قطعی
    for title in ("در حال خواندن پیام‌های چت",
                  "در حال ساخت لینک خروجی چت",
                  "در حال ارسال لینک به پیوی ربات"):
        assert title in SELF_SRC
    assert "_EXPORT_LINK_TIMEOUT" in SELF_SRC
    assert "_EXPORT_DELIVER_TIMEOUT" in SELF_SRC
    assert "asyncio.timeout(\n                    180 if target < 0 else 300)" \
        in SELF_SRC
    assert "is_group=is_group" in SELF_SRC
    compile(SELF_SRC, "cianet/bots/self.py", "exec")
    compile((ROOT / "cianet/chat_export.py").read_text(
        encoding="utf-8"), "cianet/chat_export.py", "exec")


async def _main():
    await _deadline_and_ffmpeg()
    await _merge_cases()
    await _circle_cases()
    await _delivery_cases()


def test_async_cases():
    asyncio.run(_main())


if __name__ == "__main__":
    test_group_latest_50_pv_all()
    test_source_wiring_no_unbounded_stage()
    test_async_cases()
    print("PASS export/circle 90% timeout (group 50, PV all, "
          "hard deadlines, helper delivery)")
