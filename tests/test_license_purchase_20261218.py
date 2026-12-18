# -*- coding: utf-8 -*-
"""خرید کد لایسنس با موجودی کیف پول (2026-12-18).

Run: python3 tests/test_license_purchase_20261218.py
"""
import pathlib
import sqlite3
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tl = types.ModuleType("telethon")
_tl.TelegramClient = object
_tl.Button = object
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)

from cianet import core  # noqa: E402
from cianet import miniapp_phase2 as p2  # noqa: E402


def make_db(balance=0, user_id=111, with_licenses=True):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cianet-licbuy-"))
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
        """)
        if with_licenses:
            c.execute("""
            CREATE TABLE licenses (id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                license_type TEXT NOT NULL
                    CHECK(license_type IN ('account','reseller','admin')),
                duration_days INTEGER, max_uses INTEGER DEFAULT 1,
                used_count INTEGER DEFAULT 0, reseller_user_limit INTEGER,
                created_by INTEGER, created_at TEXT NOT NULL,
                is_active INTEGER DEFAULT 1)""")
        c.execute("INSERT INTO users VALUES (?, 'u', 'U', NULL, ?, ?)",
                  (user_id, "2026-12-01 00:00:00", balance))
        c.executemany("INSERT INTO pricing VALUES (?, ?, ?, NULL)", [
            ("۱ ماهه", 150000, 30), ("۳ ماهه", 400000, 90),
            (core.group_plan_label("۱ ماهه", 3), 360000, 30)])
        c.execute("INSERT INTO settings VALUES ('dedicated_bot_price', '500000')")
    return db


def q(db, sql, args=()):
    with sqlite3.connect(db) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(sql, args)]


def test_items_include_license_per_normal_plan_only():
    db = make_db(balance=200000)
    items = core.wallet_purchasable_items(111, db_path=db)
    lic = [i for i in items if i["kind"] == "license"]
    assert [i["key"] for i in lic] == ["license:۱ ماهه", "license:۳ ماهه"]
    assert lic[0]["price_toman"] == 150000 and lic[0]["duration_days"] == 30
    assert lic[0]["license_type"] == "account" and lic[0]["max_uses"] == 1
    assert lic[0]["can_afford"] is True and lic[1]["can_afford"] is False
    assert not any(core.is_group_plan(i["plan"]) for i in lic)


def test_buy_license_atomic_and_reported():
    db = make_db(balance=200000)
    res = core.wallet_purchase(111, "license:۱ ماهه", db_path=db)
    assert res["ok"] and res["kind"] == "license"
    assert res["amount"] == 150000 and res["balance"] == 50000
    code = res["license_code"]
    assert code.startswith("SELF-") and code in res["message"]
    assert "150,000" in res["report"] and "50,000" in res["report"]
    assert "کد لایسنس" in res["report"]  # reason
    lic = q(db, "SELECT * FROM licenses")
    assert len(lic) == 1 and lic[0]["code"] == code
    assert lic[0]["license_type"] == "account"
    assert lic[0]["duration_days"] == 30 and lic[0]["max_uses"] == 1
    assert lic[0]["used_count"] == 0 and lic[0]["is_active"] == 1
    # buyer subscription NOT activated by a license purchase
    assert q(db, "SELECT * FROM subscriptions") == []
    tx = q(db, "SELECT * FROM wallet_transactions")
    assert len(tx) == 1 and tx[0]["amount"] == -150000
    assert tx[0]["balance_after"] == 50000 and tx[0]["type"] == "payment"
    assert tx[0]["ref"] == "wallet_purchase:license:۱ ماهه"
    order = q(db, "SELECT * FROM orders")
    assert order[0]["status"] == "paid" and order[0]["pay_method"] == "wallet"
    assert order[0]["plan"] == "کد لایسنس ۱ ماهه"
    # DM queue: wallet report (amount+balance+reason) AND the code itself
    notes = [n["text"] for n in q(
        db, "SELECT text FROM crypto_notifications "
            "WHERE recipient_role='user' AND recipient_id=111")]
    assert any(code in t for t in notes)
    assert any("50,000" in t and "کد لایسنس" in t for t in notes)
    # second buy: distinct code
    res2 = core.wallet_purchase(111, "license:۱ ماهه", db_path=db)
    assert not res2["ok"] and res2["error"] == "insufficient_balance"


def test_buy_license_insufficient_changes_nothing():
    db = make_db(balance=1000)
    res = core.wallet_purchase(111, "license:۱ ماهه", db_path=db)
    assert not res["ok"] and res["error"] == "insufficient_balance"
    assert res["needed"] == 149000 and "کافی نیست" in res["message"]
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 1000
    assert q(db, "SELECT * FROM licenses") == []
    assert q(db, "SELECT * FROM wallet_transactions") == []
    assert q(db, "SELECT * FROM orders") == []
    assert q(db, "SELECT * FROM crypto_notifications") == []


def test_buy_license_rejects_group_and_unknown():
    db = make_db(balance=1000000)
    group = core.group_plan_label("۱ ماهه", 3)
    res = core.wallet_purchase(111, f"license:{group}", db_path=db)
    assert not res["ok"] and res["error"] == "invalid_plan"
    res = core.wallet_purchase(111, "license:ناموجود", db_path=db)
    assert not res["ok"] and res["error"] == "plan_not_found"
    assert q(db, "SELECT * FROM licenses") == []
    assert q(db, "SELECT wallet_balance FROM users")[0]["wallet_balance"] == 1000000


def test_purchased_code_redeemable_via_existing_activation():
    # no licenses table yet: purchase creates it; then existing
    # activate_license (main-DB path) redeems the code exactly once.
    db = make_db(balance=200000, with_licenses=False)
    res = core.wallet_purchase(111, "license:۳ ماهه", db_path=db)
    assert not res["ok"]  # 400k > 200k, still nothing created
    res = core.wallet_purchase(111, "license:۱ ماهه", db_path=db)
    assert res["ok"] and res["license_code"]
    old = core.DB_PATH
    core.DB_PATH = db
    try:
        act = core.activate_license(res["license_code"], 222, username="friend")
        assert act["ok"] and act["type"] == "account"
        assert act["duration_days"] == 30
        again = core.activate_license(res["license_code"], 333)
        assert not again["ok"] and again["error"] == "used"
    finally:
        core.DB_PATH = old
    sub = q(db, "SELECT * FROM subscriptions WHERE user_id=222 AND status='active'")
    assert len(sub) == 1 and sub[0]["license_id"] is not None


def test_buy_license_via_miniapp_handler():
    db = make_db(balance=200000)
    out = p2.wallet_items(db, 111, {})
    assert any(i["kind"] == "license" for i in out["items"])
    res = p2.wallet_purchase(db, 111, {"item": "license:۱ ماهه"})
    assert res["ok"] and res["license_code"] and res["balance"] == 50000
    try:
        p2.wallet_purchase(db, 111, {"item": "license:۳ ماهه"})
        raise AssertionError("insufficient license purchase accepted")
    except ValueError as e:
        assert "کافی نیست" in str(e)
    assert len(q(db, "SELECT * FROM licenses")) == 1


def test_surfaces_wired():
    app = (ROOT / "web_static/miniapp/app.js").read_text()
    saas = (ROOT / "cianet/bots/saas.py").read_text()
    help_text = (ROOT / "cianet/help_text.py").read_text()
    assert "خرید کد لایسنس" in app and "license_code" in app
    assert "it.kind === 'license'" in app
    assert "خرید کد لایسنس" in saas and '_it["kind"] == "license"' in saas
    assert "license_purchase" in help_text and "خرید کد لایسنس" in help_text


if __name__ == "__main__":
    for name, fn in sorted(dict(globals()).items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("ok license purchase 20261218")
