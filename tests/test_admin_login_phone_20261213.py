# -*- coding: utf-8 -*-
"""Admin login phone: captured on every activation path, backfilled
from the session account, admin-only, clear format (fa labels/en digits)."""
import pathlib, sqlite3, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WEB = (ROOT / "web_panel.py").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()
ADMIN = (ROOT / "cianet/bots/admin.py").read_text()
SELF = (ROOT / "cianet/bots/self.py").read_text()
CORE = (ROOT / "cianet/core.py").read_text()


def test_activation_stores_phone_every_path():
    from cianet.self_login import (activation_entry, activation_records,
                                   mark_activated, normalize_phone,
                                   record_activation)
    assert normalize_phone("0093 700 000 001") == "+93700000001"
    assert normalize_phone("bad") is None
    e = activation_entry(1, "h", "93700000002", 42, 42, "subscription")
    assert e["phone"] == "+93700000002" and e["activated_at"]
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "saas.db")
        # bot path + Mini App path both go through mark_activated(phone=)
        mark_activated(db, 42, "tag42", tg_user_id=42,
                       phone="+93700000002")
        assert activation_records(db)[42][0] == "+93700000002"
        # re-record without phone must not erase the known number
        record_activation(db, [42], "tag42")
        assert activation_records(db)[42][0] == "+93700000002"
        # legacy DB without phone column migrates
        db2 = str(pathlib.Path(td) / "old.db")
        with sqlite3.connect(db2) as c:
            c.execute("CREATE TABLE self_activations (user_id INTEGER"
                      " PRIMARY KEY, tag TEXT, activated_at INTEGER)")
            c.execute("INSERT INTO self_activations VALUES (7,'t',1)")
        record_activation(db2, [7], "t", phone="+93700000007")
        assert activation_records(db2)[7][0] == "+93700000007"
    # every activation call site passes the phone
    assert "phone=getattr(me, \"phone\", None) or data.get(\"phone\")" in ADMIN
    assert "phone=getattr(me, \"phone\", None) or phone" in WEB
    assert "record_activation(DB_PATH, [me.id], tag" in CORE


def test_backfill_and_merge_never_hidden():
    from cianet.miniapp_api import admin_login_info, admin_self_info
    from cianet.self_login import record_activation
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "saas.db")
        record_activation(db, [100], "a", phone="+93700000100")
        cfg = {
            # newer entry WITHOUT phone must not overwrite known phone
            "a": {"type": "user", "user_id": 100, "activated_at": 999999},
            # legacy manual entry: phone but no owner/tg ids, no date
            "b": {"type": "user", "user_id": 200,
                  "phone": "+93700000200"},
            # disabled session, phone known
            "c": {"type": "user", "owner_user_id": 300,
                  "phone": "+93700000300", "disabled": True},
            "bot": {"type": "bot", "user_id": 400, "phone": "+1"},
        }
        info = admin_login_info(cfg, db)
        assert info[100][0] == "+93700000100"
        assert info[200][0] == "+93700000200"
        assert info[300][0] == "+93700000300"
        assert 400 not in info
        si = admin_self_info(cfg, db)
        assert si[100]["self_active"] and not si[100]["disabled"]
        assert si[300]["disabled"] is True
    # session-connect backfill writes me.phone to config + durable DB
    assert 'acc["phone"] = _phone' in SELF
    assert "phone=getattr(me, 'phone', None)" in SELF
    # admin-open live backfill, rate-limited
    assert "_admin_backfill_login_phone" in WEB
    assert "_admin_phone_backfill_at" in WEB


def test_admin_only_and_controls():
    for seg_name in ("miniapp_admin_users", "miniapp_admin_user_detail",
                     "miniapp_admin_user_message",
                     "miniapp_admin_user_request_relogin",
                     "miniapp_admin_user_force_deactivate",
                     "miniapp_admin_user_ban", "miniapp_admin_user_wallet",
                     "miniapp_admin_user_subscription"):
        seg = WEB[WEB.index("async def " + seg_name):]
        seg = seg[:seg.index("\n@app.", 10)] if "\n@app." in seg[10:] else seg
        assert "_miniapp_require_admin(ctx)" in seg, seg_name
    for x in ("auSend", "auRelogin", "auForceOff", "data-aut",
              "قطع اجباری سلف و سشن", "درخواست ورود دوباره سلف",
              "ارسال پیام به کاربر", "تیکت‌های کاربر"):
        assert x in APP, x
    assert "_queue_bot_dm(user_id" in WEB
    assert "admin_force_deactivate" in WEB


def test_format_clear_persian_labels_english_digits():
    detail = APP[APP.index("PAGES.adminUser ="):]
    detail = detail[:detail.index("PAGES.adminTickets")]
    assert "j.role_fa || 'کاربر'" in detail
    assert "plainId(uid)" in detail and "enNum(j.wallet_balance)" in detail
    assert "faNum(uid" not in detail and "faNum(j.wallet_balance" not in detail
    assert "phone_missing_reason" in detail
    assert "'مخفی'" not in detail
    assert "enDigits(subInfo.plan" in detail
    assert '"role_fa": _ROLE_FA.get(' in WEB
    assert "سشن قطع است" in WEB


if __name__ == "__main__":
    test_activation_stores_phone_every_path()
    test_backfill_and_merge_never_hidden()
    test_admin_only_and_controls()
    test_format_clear_persian_labels_english_digits()
    print("PASS admin login phone")
