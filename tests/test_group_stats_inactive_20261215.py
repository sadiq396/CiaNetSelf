"""آمار گروه ([object Object]) + حذف گروه/کانال بی‌فعالیت با بازه ماه.

ریشه [object Object]: مینی‌اپ {chat: ...} می‌فرستاد ولی مدل سرور
chat_ref می‌خواست → 422 با detail آرایه‌ای → Error(detail) در JS
پیامش «[object Object]» می‌شد و همان در toast دیده می‌شد.
"""
import asyncio
import importlib.abc
import importlib.machinery
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("ADMIN_ID", "111")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


# ─── Telethon جعلی (mock) تا self.py بدون نصب telethon import شود ──
class _Stub(types.ModuleType):
    __path__ = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        cls = type(name, (Exception,), {})
        setattr(self, name, cls)
        return cls


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "telethon" or fullname.startswith("telethon."):
            return importlib.machinery.ModuleSpec(
                fullname, _Loader(), is_package=True)
        return None


class _Loader(importlib.abc.Loader):
    def create_module(self, spec):
        return _Stub(spec.name)

    def exec_module(self, module):
        pass


sys.meta_path.insert(0, _Finder())

from cianet import miniapp_api as ma          # noqa: E402
from cianet import user_features as uf        # noqa: E402
from cianet.bots.self import SelfBot          # noqa: E402


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


# ═══ ۴) آمار گروه: لینک/@یوزرنیم/آیدی + بازه ═══════════════════════
with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "t.db")
    for ref, want in [("https://t.me/SourceAfrazgap", "@SourceAfrazgap"),
                      ("t.me/SourceAfrazgap", "@SourceAfrazgap"),
                      ("@SourceAfrazgap", "@SourceAfrazgap"),
                      ("-1001234567890", "-1001234567890")]:
        item = uf.gstats_enqueue(db, 111, ref, 7)
        assert item["chat_ref"] == want and item["days"] == 7, item
    for bad in ("https://t.me/+AbCdEfGh", "", "https://example.com/x"):
        try:
            uf.gstats_enqueue(db, 111, bad, 7)
            raise AssertionError(f"bad ref accepted: {bad!r}")
        except ValueError as e:
            assert "لینک گروه" in str(e), e
    # دستور نقطه‌دار با لینک
    out = uf.dispatch_user_feature_command(
        db, 111, "آمار گروه https://t.me/SourceAfrazgap 7")
    assert out[1] == {"kind": "group_stats",
                      "chat_ref": "@SourceAfrazgap", "days": 7}, out

# قالب فارسی: اعضا + فعال‌ترین‌ها + ادمین‌ها
stats = uf.compute_group_stats(
    [{"sender_id": 1, "sender_name": "الف", "ts": 1000},
     {"sender_id": 1, "sender_name": "الف", "ts": 1001},
     {"sender_id": 2, "sender_name": "ب", "ts": 1002}],
    days=7, now=1002)
stats["members_count"] = 4321
stats["admins"] = {"owner": {"id": 9, "name": "مالک", "username": "own"},
                   "admins": [{"id": 8, "name": "ادمین", "username": ""}]}
text = uf.format_group_stats_fa(stats, "گروه تست")
assert "تعداد اعضا: **4321**" in text and "مجموع پیام‌ها: **3**" in text
assert "اعضای فعال: **2**" in text and "👑 مالک" in text and "ادمین" in text


# ─── سلف با کلاینت جعلی: آمار واقعی از سشن کاربر ───────────────────
class Channel:  # نام کلاس برای اسکن مهم است (مثل Telethon)
    pass


class Chat:
    pass


class ChannelParticipantCreator:
    pass


class ChannelParticipantAdmin:
    pass


def make_entity(cls, **kw):
    e = cls()
    e.__dict__.update(kw)
    return e


group = make_entity(
    Channel, id=555, title="SourceAfrazgap Group",
    username="SourceAfrazgap", megagroup=True, broadcast=False,
    participants_count=4321, access_hash=99, creator=False)
now = datetime.now(timezone.utc)


class FakeClient:
    def __init__(self):
        self.deleted = []

    async def get_entity(self, ref):
        assert ref in ("@SourceAfrazgap", 555), ref
        return group

    async def iter_messages(self, entity, limit=3000):
        for i, sid in enumerate((1, 1, 2)):
            yield SimpleNamespace(
                date=now - timedelta(hours=i), sender_id=sid,
                sender=SimpleNamespace(
                    first_name=f"کاربر{sid}", last_name=None,
                    username=f"u{sid}"))
        # پیام قدیمی‌تر از بازه: شمرده نمی‌شود و اسکن قطع می‌شود
        yield SimpleNamespace(date=now - timedelta(days=30), sender_id=3,
                              sender=None)

    async def iter_participants(self, entity, filter=None, limit=1000):
        yield SimpleNamespace(
            id=9, first_name="مالک", last_name=None, username="own",
            participant=ChannelParticipantCreator())
        yield SimpleNamespace(
            id=8, first_name="ادمین", last_name=None, username=None,
            participant=ChannelParticipantAdmin())
        yield SimpleNamespace(id=7, first_name="عضو", last_name=None,
                              username=None, participant=object())

    async def iter_dialogs(self):
        old = now - timedelta(days=200)
        yield SimpleNamespace(entity=group, date=old,
                              message=SimpleNamespace(date=old))
        chan = make_entity(
            Channel, id=777, title="کانال قدیمی", username="oldchan",
            broadcast=True, megagroup=False, participants_count=50,
            access_hash=11, creator=False)
        yield SimpleNamespace(entity=chan, date=old,
                              message=SimpleNamespace(date=old))
        fresh = make_entity(
            Chat, id=888, title="گروه تازه", username=None,
            participants_count=5, access_hash=12, creator=False)
        yield SimpleNamespace(entity=fresh, date=now,
                              message=SimpleNamespace(date=now))
        mine = make_entity(
            Channel, id=999, title="کانال خودم", username="mine",
            broadcast=True, megagroup=False, participants_count=3,
            access_hash=13, creator=True)
        yield SimpleNamespace(entity=mine, date=old,
                              message=SimpleNamespace(date=old))

    async def delete_dialog(self, chat_id, revoke=False):
        self.deleted.append(chat_id)


bot = object.__new__(SelfBot)
bot.client = FakeClient()
bot.tag = "test"

got = asyncio.run(bot._compute_gstats("@SourceAfrazgap", 7))
assert got["chat_title"] == "SourceAfrazgap Group", got
assert got["members_count"] == 4321 and got["total_messages"] == 3, got
assert got["active_members"] == 2 and got["ranking"][0]["count"] == 2
assert got["admins"]["owner"]["name"] == "مالک", got["admins"]
assert [a["name"] for a in got["admins"]["admins"]] == ["ادمین"]

# خطای دسترسی/خصوصی و پیدا نشدن: فارسی واضح
for name, needle in [("ChannelPrivateError", "عضو این گروه نیست"),
                     ("UsernameNotOccupiedError", "پیدا نشد"),
                     ("FloodWaitError", "محدودیت")]:
    err = type(name, (Exception,), {})()
    msg = SelfBot._gstats_error_fa(err)
    assert needle in msg and "[object" not in msg, msg

# کانال به‌جای گروه رد می‌شود
chan_only = make_entity(Channel, id=1, title="کانال", broadcast=True,
                        megagroup=False, username="c")


async def _chan_stats():
    bot.client.get_entity = lambda ref: _coro(chan_only)
    try:
        await bot._compute_gstats("@c", 7)
        raise AssertionError("channel accepted as group")
    except ValueError as e:
        assert "کانال است، نه گروه" in str(e)


async def _coro(v):
    return v


asyncio.run(_chan_stats())
bot.client = FakeClient()

# ═══ ۵) بی‌فعالیت: اسکن گروه+کانال، اعضا، سازنده حذف نمی‌شود ══════
all_items = asyncio.run(bot._scan_inactive_chats("all", days=180))
assert [(i["id"], i["kind"], i["members_count"]) for i in all_items] == [
    (555, "group", 4321), (777, "channel", 50)], all_items
assert asyncio.run(bot._scan_inactive_chats("channel", 180))[0]["id"] == 777
assert asyncio.run(bot._scan_inactive_chats("group", 180))[0]["id"] == 555
assert asyncio.run(bot._scan_inactive_chats("all", 365)) == []
preview_text = SelfBot._inactive_preview_text("all", all_items, 180)
assert "(گروه)" in preview_text and "(کانال)" in preview_text
assert "4321 عضو" in preview_text and "آخرین فعالیت" in preview_text

# دستور نقطه‌دار: ماه/سال/روز/هر دو/تایید
assert SelfBot._parse_inactive_cmd(
    "حذف گروه‌های بی‌فعالیت 6 ماه") == ("group", 180, False)
assert SelfBot._parse_inactive_cmd(
    "حذف کانال‌های بی‌فعالیت 1 ماه") == ("channel", 30, False)
assert SelfBot._parse_inactive_cmd(
    "حذف گروه و کانال‌های بی‌فعالیت ۲ سال تایید") == ("all", 720, True)
assert SelfBot._parse_inactive_cmd(
    "حذف گروه‌های بی‌فعالیت") == ("group", 60, False)
assert SelfBot._parse_inactive_cmd(
    "حذف گروه‌های بی‌فعالیت 90 روز") == ("group", 90, False)
assert SelfBot._parse_inactive_cmd("حذف گروه‌های بی‌فعالیت 99 ماه")[1] == 720
assert SelfBot._parse_inactive_cmd("پنل") is None

# ─── صف DB: ماه ۱..۲۴، انتخاب تک‌تک، خروج فقط انتخاب‌شده‌ها ───────
with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "t.db")
    assert ma.inactive_months_to_days(1) == 30
    assert ma.inactive_months_to_days(24) == 720
    for bad in (0, 25, "x"):
        try:
            ma.inactive_months_to_days(bad)
            raise AssertionError(f"bad months {bad}")
        except ValueError:
            pass
    scan = ma.enqueue_inactive_request(db, 111, "group", "scan", months=6)
    assert scan["days"] == 180 and scan["months"] == 6, scan
    ma.finish_inactive_request(db, scan["id"], True, 2, 0, all_items, "ok")
    listed = ma.list_inactive_requests(db, 111, kind="group")[0]
    assert listed["preview"][0]["members_count"] == 4321
    assert "access_hash" not in listed["preview"][0]  # بیرون نمی‌رود
    # انتخاب خالی = خطا، نه خروج از همه
    try:
        ma.enqueue_inactive_request(db, 111, "group", "run",
                                    scan_id=scan["id"], selected_ids=[])
        raise AssertionError("empty selection accepted")
    except ValueError as e:
        assert "انتخاب نشده" in str(e)
    run = ma.enqueue_inactive_request(db, 111, "group", "run",
                                      scan_id=scan["id"],
                                      selected_ids=[777])
    claimed = ma.claim_next_inactive_request(db, [111])
    assert claimed["id"] == run["id"]
    assert [i["id"] for i in claimed["preview"]] == [777], claimed

    # اجرای run با سلف جعلی: فقط انتخاب‌شده ترک می‌شود
    from cianet import core as _core
    _core.DB_PATH = db
    delivered = []

    async def _deliver(text=None, **kw):
        delivered.append(text)
    bot._deliver_to_bot_pv = _deliver
    bot.client = FakeClient()
    asyncio.run(bot._run_inactive_request(claimed))
    assert bot.client.deleted == [777], bot.client.deleted
    done = ma.list_inactive_requests(db, 111, kind="group")[0]
    assert done["status"] == "done" and done["deleted_count"] == 1, done

# ═══ سطوح: مینی‌اپ / پنل / سرور ════════════════════════════════════
app = read("web_static/miniapp/app.js")
assert "body: { chat_ref: c, days:" in app          # نه {chat: c}
assert "{ chat: c, days:" not in app
assert "function errText" in app and "new Error(errText(j))" in app
assert "t.textContent = errText(msg)" in app        # toast امن
assert "PAGES.groupStats" in app and "gsOut" in app  # نتیجه همین‌جا
assert "members_count" in app and "ranking" in app and "admins" in app
assert "id=\"icMonths\"" in app and "m <= 24" in app  # ۱ تا ۲۴ ماه
assert "months: Number($('icMonths').value)" in app
assert "ic-check" in app and "selected_ids: selected" in app
assert "برگشت ندارد" in app and "انتخاب همه" in app
assert "آخرین فعالیت" in app and "عضو" in app
panel = read("web_panel.py")
assert "chat: Optional[str] = None" in panel        # alias فرانت کش‌شده
assert "months: Optional[int] = None" in panel
assert "selected_ids: Optional[List[int]] = None" in panel
helper = read("cianet/bots/helper.py")
assert "hinactscan:{kind}:{m}" in helper and "range(start, min(start + 6, 25))" in helper
assert "months=max(1, min(_months, 24))" in helper
for rel in ("cianet/help_text.py", "web_static/miniapp/help_data.js"):
    h = read(rel)
    assert "1 ماه تا 2 سال" in h, rel
    assert "https://t.me/group 7" in h, rel

print("test_group_stats_inactive_20261215 PASS")
