# -*- coding: utf-8 -*-
"""ᵛ¹ˑ⁴ items 12-17: wallet purchase (subscription + agency), wheel of
luck subscription prize, notification expiry + seen-hidden.

Run: python3 tests/test_wallet_wheel_notif_v14_20261218.py
"""
import pathlib
import random
import sqlite3
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# telethon stub (core only needs the names at import time)
_tl = types.ModuleType("telethon")
_tl.TelegramClient = object
_tl.Button = object
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)

from cianet import core  # noqa: E402
from cianet import miniapp_phase2 as p2  # noqa: E402

NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


def make_db(balance=0, user_id=111):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cianet-v14-"))
    db = str(tmp / "saas.db")
    with sqlite3.connect(db) as c:
        c.executescript("""
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT,
            first_name TEXT, reseller_id INTEGER, created_at TEXT NOT NULL,
            wallet_balance INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE wallet_transactions (id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, amount INTEGER NOT NULL,
            balance_after INTEGER NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('credit','debit','payment',
                'admin_adjust','refund','reseller_credit')),
            ref TEXT, reason TEXT, created_by INTEGER, created_at TEXT NOT NULL);
        CREATE TABLE pricing (plan TEXT PRIMARY KEY, price_toman INTEGER NOT NULL,
            duration_days INTEGER NOT NULL, price_usdt TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE subscriptions (id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, plan TEXT NOT NULL, start_date TEXT NOT NULL,
            expire_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN
                ('active','expired','pending','superseded')),
            license_id INTEGER, selfbot_tag TEXT,
            warned_24h INTEGER DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE admins (user_id INTEGER PRIMARY KEY,
            role TEXT NOT NULL CHECK(role IN ('OWNER','ADMIN','RESELLER')),
            added_by INTEGER, reseller_max_users INTEGER, created_at TEXT NOT NULL);
        CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_no TEXT UNIQUE NOT NULL, user_id INTEGER NOT NULL,
            plan TEXT NOT NULL, amount_toman INTEGER NOT NULL,
            amount_usdt REAL NOT NULL, status TEXT NOT NULL,
            pay_method TEXT, txid TEXT, payment_id INTEGER,
            created_at TEXT NOT NULL, expires_at TEXT NOT NULL, paid_at TEXT);
        CREATE TABLE logs (id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id INTEGER, action TEXT, details TEXT, created_at TEXT);
        CREATE TABLE crypto_notifications (id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER, recipient_role TEXT NOT NULL,
            recipient_id INTEGER, text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued', created_at TEXT NOT NULL,
            sent_at TEXT, formats TEXT, photo_path TEXT, photo_mime TEXT);
        CREATE TABLE tickets (id INTEGER PRIMARY KEY, user_id INTEGER);
        CREATE TABLE ticket_messages (id INTEGER PRIMARY KEY,
            ticket_id INTEGER, sender_role TEXT, text TEXT,
            photo_path TEXT, created_at TEXT);
        CREATE TABLE redeem_codes (id INTEGER PRIMARY KEY, code TEXT,
            created_at TEXT);
        """)
        c.execute("INSERT INTO users VALUES (?, 'u', 'U', NULL, ?, ?)",
                  (user_id, "2026-12-01 00:00:00", balance))
        c.executemany("INSERT INTO pricing VALUES (?, ?, ?, NULL)", [
            ("۱ ماهه", 150000, 30), ("۳ ماهه", 400000, 90)])
        c.execute("INSERT INTO settings VALUES ('dedicated_bot_price', '500000')")
    return db


def q(db, sql, args=()):
    with sqlite3.connect(db) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(sql, args)]


# ── 12) wallet buys subscription ─────────────────────────────────────
def test_wallet_buy_subscription():
    db = make_db(balance=200000)
    res = core.wallet_purchase(111, "plan:۱ ماهه", db_path=db)
    assert res["ok"] and res["amount"] == 150000 and res["balance"] == 50000
    assert res["days"] == 30 and res["expire_date"]
    assert "150,000" in res["report"] and "50,000" in res["report"]
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 50000
    tx = q(db, "SELECT * FROM wallet_transactions")
    assert len(tx) == 1 and tx[0]["amount"] == -150000
    assert tx[0]["balance_after"] == 50000 and tx[0]["type"] == "payment"
    sub = q(db, "SELECT * FROM subscriptions WHERE status='active'")
    assert len(sub) == 1 and sub[0]["plan"] == "۱ ماهه"
    order = q(db, "SELECT * FROM orders")
    assert order[0]["status"] == "paid" and order[0]["pay_method"] == "wallet"
    # wallet report queued for the bot DM
    notes = q(db, "SELECT * FROM crypto_notifications "
                  "WHERE recipient_role='user'")
    assert notes and "50,000" in notes[0]["text"]
    # second buy extends instead of resetting
    res2 = core.wallet_purchase(111, "plan:۱ ماهه", db_path=db)
    assert not res2["ok"] and res2["error"] == "insufficient_balance"
    assert res2["needed"] == 100000 and "کافی نیست" in res2["message"]
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 50000
    assert len(q(db, "SELECT * FROM subscriptions")) == 1  # nothing changed


def test_wallet_buy_extends_existing():
    db = make_db(balance=1000000)
    core.wallet_purchase(111, "plan:۱ ماهه", db_path=db)
    first = q(db, "SELECT expire_date FROM subscriptions "
                  "WHERE status='active'")[0]["expire_date"]
    core.wallet_purchase(111, "plan:۳ ماهه", db_path=db)
    active = q(db, "SELECT * FROM subscriptions WHERE status='active'")
    assert len(active) == 1
    exp = datetime.strptime(active[0]["expire_date"], "%Y-%m-%d")
    first_exp = datetime.strptime(first, "%Y-%m-%d")
    assert (exp - first_exp).days == 90


# ── 12) wallet buys agency: auto-created + code sent ─────────────────
def test_wallet_buy_agency():
    db = make_db(balance=600000)
    items = core.wallet_purchasable_items(111, db_path=db)
    agency = [i for i in items if i["kind"] == "agency"][0]
    assert agency["price_toman"] == 500000 and agency["can_afford"]
    assert {i["kind"] for i in items} == {"plan", "license", "agency"}
    res = core.wallet_purchase(111, "agency", db_path=db)
    assert res["ok"] and res["balance"] == 100000
    code = res["agency_code"]
    assert code.startswith("CIA-") and code in res["message"]
    admins = q(db, "SELECT * FROM admins WHERE user_id=111")
    assert admins[0]["role"] == "RESELLER"
    assert admins[0]["reseller_max_users"] == 50
    apps = q(db, "SELECT * FROM reseller_applications WHERE user_id=111")
    assert apps[0]["status"] == "approved"
    assert q(db, "SELECT code FROM p2_resellers")[0]["code"] == code
    # code queued to the user via bot DM queue + wallet report
    texts = [n["text"] for n in q(
        db, "SELECT text FROM crypto_notifications "
            "WHERE recipient_role='user' AND recipient_id=111")]
    assert any(code in t for t in texts)
    assert any("100,000" in t for t in texts)
    # buying again: no double charge, same code
    again = core.wallet_purchase(111, "agency", db_path=db)
    assert again["ok"] and again["already_agency"]
    assert again["agency_code"] == code and again["amount"] == 0
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 100000


def test_wallet_agency_insufficient():
    db = make_db(balance=1000)
    res = core.wallet_purchase(111, "agency", db_path=db)
    assert not res["ok"] and res["error"] == "insufficient_balance"
    assert not q(db, "SELECT * FROM admins")
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 1000


def test_wallet_purchase_via_miniapp_handler():
    db = make_db(balance=200000)
    out = p2.wallet_items(db, 111, {})
    # 2 plans + 2 license codes (same plans) + agency
    assert out["balance"] == 200000 and len(out["items"]) == 5
    res = p2.wallet_purchase(db, 111, {"item": "plan:۱ ماهه"})
    assert res["ok"] and res["balance"] == 50000
    try:
        p2.wallet_purchase(db, 111, {"item": "agency"})
        raise AssertionError("insufficient agency purchase accepted")
    except ValueError as e:
        assert "کافی نیست" in str(e)
    paths = {(r["method"], r["path"]) for r in p2.PHASE2_ROUTES}
    assert ("POST", "/api/miniapp/p2/wallet/purchase") in paths
    assert ("GET", "/api/miniapp/p2/wallet/items") in paths


# ── 13/14) wheel: subscription days, weighted, once a day ────────────
def test_wheel_weights():
    prizes = dict(core.WHEEL_SUBSCRIPTION_PRIZES)
    assert set(prizes) == {1, 2, 3, 5, 7, 10, 15, 30}
    total = core.WHEEL_PRIZE_TOTAL_WEIGHT
    assert prizes[30] / total <= 0.005, "30 days must be very very rare"
    assert (prizes[1] + prizes[2] + prizes[3]) / total > 0.75
    rng = random.Random(42)
    draws = [rng.choices(list(prizes), weights=list(prizes.values()))[0]
             for _ in range(20000)]
    assert draws.count(30) / len(draws) < 0.005
    assert sum(1 for d in draws if d <= 3) / len(draws) > 0.7


def test_wheel_spin_grants_subscription_once():
    db = make_db(balance=0)
    res = core.spin_wheel_subscription(
        111, db_path=db, now=NOW, _rng=random.Random(7))
    assert res["ok"] and 1 <= res["days"] <= 30
    sub = q(db, "SELECT * FROM subscriptions WHERE status='active'")
    assert len(sub) == 1
    exp = datetime.strptime(sub[0]["expire_date"], "%Y-%m-%d").date()
    assert (exp - NOW.date()).days == res["days"]
    # both historical tables mirrored
    assert len(q(db, "SELECT * FROM wheel_spins")) == 1
    assert len(q(db, "SELECT * FROM p2_wheel_spins")) == 1
    again = core.spin_wheel_subscription(
        111, db_path=db, now=NOW + timedelta(hours=2),
        _rng=random.Random(9))
    assert again["already"] and again["days"] == res["days"]
    assert len(q(db, "SELECT * FROM subscriptions")) == 1
    # next Kabul day: can spin again and it extends
    nxt = core.spin_wheel_subscription(
        111, db_path=db, now=NOW + timedelta(days=1),
        _rng=random.Random(11))
    assert nxt["ok"]
    active = q(db, "SELECT * FROM subscriptions WHERE status='active'")
    exp2 = datetime.strptime(active[0]["expire_date"], "%Y-%m-%d").date()
    assert (exp2 - exp).days == nxt["days"]
    status = core.wheel_status_for(111, db_path=db,
                                   now=NOW + timedelta(days=1))
    assert status["spun_today"] and status["today_days"] == nxt["days"]
    assert {p["days"] for p in status["prizes"]} == {1, 2, 3, 5, 7, 10, 15, 30}


def test_wheel_via_miniapp_handler():
    db = make_db(balance=0)
    st = p2.wheel_status(db, 111, {})
    assert not st["spun_today"] and len(st["prizes"]) == 8
    res = p2.wheel_spin(db, 111, {})
    assert res["ok"] and res["kind"] == "subscription_days"
    assert q(db, "SELECT * FROM subscriptions WHERE status='active'")
    again = p2.wheel_spin(db, 111, {})
    assert not again["ok"] and again["spun_today"]


# ── 15) notification expiry: default 2d, admin 1-30d, auto-delete ────
def _broadcast(db, text, created):
    with sqlite3.connect(db) as c:
        cur = c.execute(
            "INSERT INTO crypto_notifications (invoice_id, recipient_role,"
            " recipient_id, text, status, created_at) "
            "VALUES (NULL, 'broadcast', 999, ?, 'sent', ?)",
            (text, created.strftime("%Y-%m-%d %H:%M:%S")))
        return cur.lastrowid


def test_notification_expiry():
    db = make_db()
    old = _broadcast(db, "قدیمی", NOW - timedelta(days=3))
    fresh = _broadcast(db, "تازه", NOW - timedelta(days=1))
    long_lived = _broadcast(db, "ماندگار", NOW - timedelta(days=3))
    # admin sets 30 days for the long-lived one; 0/31 rejected
    assert core.set_broadcast_expiry(
        long_lived, 30, set_by=999, db_path=db, now=NOW)["ok"]
    assert not core.set_broadcast_expiry(
        fresh, 0, db_path=db, now=NOW)["ok"]
    assert not core.set_broadcast_expiry(
        fresh, 31, db_path=db, now=NOW)["ok"]
    assert not core.set_broadcast_expiry(
        424242, 5, db_path=db, now=NOW)["ok"]
    # old personal notifications (wallet tx 3 days ago)
    with sqlite3.connect(db) as c:
        c.execute("INSERT INTO wallet_transactions (user_id, amount,"
                  " balance_after, type, created_at) VALUES "
                  "(111, 100, 100, 'credit', ?)",
                  ((NOW - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),))
    res = core.cleanup_expired_notifications(111, db_path=db, now=NOW)
    assert res["deleted_broadcasts"] == 1
    left = {r["id"] for r in q(
        db, "SELECT id FROM crypto_notifications "
            "WHERE recipient_role='broadcast'")}
    assert left == {fresh, long_lived} and old not in left
    assert str(fresh) in res["broadcast_expires_at"]
    gone = q(db, "SELECT notif_key FROM miniapp_notification_dismissed "
                 "WHERE user_id=111")
    assert [g["notif_key"] for g in gone] == ["wallet:1"]
    # fresh broadcast expires after its 2 days
    res2 = core.cleanup_expired_notifications(
        111, db_path=db, now=NOW + timedelta(days=2))
    left2 = {r["id"] for r in q(
        db, "SELECT id FROM crypto_notifications "
            "WHERE recipient_role='broadcast'")}
    assert left2 == {long_lived} and res2["deleted_broadcasts"] == 1


def test_admin_expiry_via_handler():
    db = make_db()
    bid = _broadcast(db, "همگانی", NOW)
    out = p2.admin_notification_expiry(
        db, 999, {"broadcast_id": bid, "expiry_days": 7})
    assert out["ok"] and out["expiry_days"] == 7
    route = [r for r in p2.PHASE2_ROUTES
             if r["path"] == "/api/miniapp/admin/notifications/expiry"]
    assert route and route[0]["admin"] is True
    try:
        p2.admin_notification_expiry(
            db, 999, {"broadcast_id": bid, "expiry_days": 45})
        raise AssertionError("expiry > 30 accepted")
    except ValueError:
        pass


# ── 17) seen notifications are not shown again ───────────────────────
def test_seen_hidden():
    db = make_db()
    out = core.mark_notifications_seen(
        111, ["broadcast:5", "wallet:2", "broadcast:5"], db_path=db)
    assert out["marked"] == 2
    read = {r["notif_key"] for r in q(
        db, "SELECT notif_key FROM miniapp_notification_read "
            "WHERE user_id=111")}
    dismissed = {r["notif_key"] for r in q(
        db, "SELECT notif_key FROM miniapp_notification_dismissed "
            "WHERE user_id=111")}
    assert read == dismissed == {"broadcast:5", "wallet:2"}
    out2 = p2.notifications_seen(db, 111, {"keys": ["ticket:9"]})
    assert out2["marked"] == 1
    paths = {(r["method"], r["path"]) for r in p2.PHASE2_ROUTES}
    assert ("POST", "/api/miniapp/p2/notifications/seen") in paths
    assert ("POST", "/api/miniapp/p2/notifications/cleanup") in paths


# ── UI / bot wiring ──────────────────────────────────────────────────
def test_surfaces_wired():
    app = (ROOT / "web_static/miniapp/app.js").read_text()
    css = (ROOT / "web_static/miniapp/styles.css").read_text()
    saas = (ROOT / "cianet/bots/saas.py").read_text()
    helper = (ROOT / "cianet/bots/helper.py").read_text()
    self_py = (ROOT / "cianet/bots/self.py").read_text()
    # wallet purchase UI + agency code + insufficient message path
    assert "data-wbuy" in app and "/api/miniapp/p2/wallet/purchase" in app
    assert "agency_code" in app and "خرید با موجودی کیف پول" in app
    # spinning wheel animation + prize days
    assert "wheelDisc" in app and "conic-gradient" in app
    assert ".wheel-spinning" in css and "@keyframes wheelSpin" in css
    assert "۳۰ روز خیلی خیلی نادر" in app
    # notifications: cleanup, seen-hidden, premium icon/dot, expiry label
    assert "/api/miniapp/p2/notifications/cleanup" in app
    assert "/api/miniapp/p2/notifications/seen" in app
    assert "n.read !== true" in app and "notif-ico" in app
    assert "notif-dot" in app and ".notif-ico" in css
    assert "bcExpiry" in app
    assert "/api/miniapp/admin/notifications/expiry" in app
    # bot panel: wallet buy buttons + invoice wallet pay
    assert "wallet_buy_agency" in saas and "order_wallet:" in saas
    assert "pay_order_wallet_atomic(event.sender_id, oid)" in saas
    assert "پرداخت فقط با ارز دیجیتال (تتر) انجام می‌شود." not in \
        saas.split("async def _pay_order_from_wallet")[1].split("async def")[0]
    # helper panel wheel + group animated wheel in self
    assert "spin_wheel_subscription" in helper
    assert "چرخ شانس می‌چرخد" in self_py
    assert "spin_wheel_subscription" in self_py
    assert "asyncio.sleep(0.35)" in self_py


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("ok wallet/wheel/notif v14 20261218")
