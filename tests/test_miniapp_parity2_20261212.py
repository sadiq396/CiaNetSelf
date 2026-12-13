# -*- coding: utf-8 -*-
"""Parity pass 2 (2026-12-12): reporter user flow, admin per-account,
rollback apply, hourly self-backup group, group-subscription purchase,
own dedicated-bot management, reseller dashboard — Mini App routes +
pages + EN i18n, self-off locking, no fake success, no secret leaks.

Run: python3 tests/test_miniapp_parity2_20261212.py
"""
import os
import pathlib
import re
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
APP = (ROOT / "web_static/miniapp/app.js").read_text()
WEB = (ROOT / "web_panel.py").read_text()
I18N = (ROOT / "web_static/miniapp/i18n.js").read_text()
SELF_BOT = (ROOT / "cianet/bots/self.py").read_text()
REPORTER = (ROOT / "cianet/bots/reporter.py").read_text()
CORE = (ROOT / "cianet/core.py").read_text()


def _block(src, start, length=6000):
    return src[src.index(start):][:length]


def test_pages_routes_and_locking():
    for page in ("reporter", "groupSub", "dedicatedBot", "resellerDash",
                 "adminAccount", "adminSelfBackup"):
        assert f"PAGES.{page} =" in APP, page
    for path in ("/api/miniapp/reporter", "/api/miniapp/group-sub",
                 "/api/miniapp/dedicated-bot",
                 "/api/miniapp/reseller-dashboard",
                 "/api/miniapp/admin/self-backup",
                 "/api/miniapp/admin/accounts/"):
        assert path in APP and path.rstrip("/") in WEB, path
    # Self-off locking: reporter/dedicated/reseller-dash locked for
    # inactive normal users (frontend + backend); group purchase open
    # (buyers have no subscription); admin pages admin-only.
    for page in ("reporter", "dedicatedBot", "resellerDash"):
        assert re.search(rf"\b{page}: 1\b", APP), page
    assert "groupSub: 1" not in APP
    prefixes = WEB.split("_MINIAPP_SELF_CONTROL_PREFIXES = (")[1].split("\n)")[0]
    for prefix in ("/api/miniapp/reporter", "/api/miniapp/dedicated-bot",
                   "/api/miniapp/reseller-dashboard"):
        assert f'"{prefix}"' in prefixes, prefix
    assert "/api/miniapp/group-sub" not in prefixes
    assert "isAdminPage(page) && !(state.me && state.me.is_admin)" in APP
    # EN i18n for the new surfaces.
    for fa in ("ریپورتر", "اشتراک گروهی", "ربات اختصاصی من",
               "داشبورد نمایندگی", "بکاپ ساعتی سلف", "بدون مالک"):
        assert f'"{fa}"' in I18N, fa
    # No bot username inside the Mini App.
    assert "@CiaNet_Self_bot" not in APP


def test_reporter_flow():
    # Confirm + enabled + quota gates; busy guard in queue; stop route.
    block = _block(WEB, "async def miniapp_reporter_create")
    assert "req.confirm" in block and "_reporter_enabled" in block
    assert "reporter_quota_left" in block
    assert "enqueue_reporter_request" in block
    assert "/api/miniapp/reporter/stop" in WEB
    # Executor reuses bot logic: quota/dup/log/pool/flood semantics.
    assert "async def execute_reporter_burst" in REPORTER
    for token in ("reporter_recently_reported", "add_reporter_log",
                  "running_report_clients", "send_reporter_action",
                  "check_reporter_target", "report_count=0"):
        assert token in REPORTER, token
    # Claimed by the user's own SelfBot, stop flag checked per shot.
    assert "claim_next_reporter_request" in SELF_BOT
    assert "reporter_stop_requested" in SELF_BOT


def test_admin_per_account():
    block = _block(WEB, "_ADMIN_QUEUE_ACTIONS = (", 22000)
    assert "_miniapp_require_admin(ctx)" in block
    for action in ("set_proxy", "remove_proxy", "set_name", "set_font",
                   "assign_owner", "delete_account", "send_message",
                   "sessions_list", "sessions_kill", "sessions_wipe",
                   "tfa_status", "tfa_change", "tfa_remove", "tfa_email",
                   "tfa_reset", "tfa_reset_cancel"):
        assert action in block, action
    # Proxy: SSRF guard, password never serialized back.
    assert "_is_safe_proxy_host" in block
    item = _block(WEB, "def _miniapp_admin_account_item", 3000)
    assert '"has_auth"' in item and 'proxy.get("password")' not in item
    assert 'proxy.get("username")' in item  # only as has_auth bool source
    # Name/font write the shared bot_states keys the selfbot syncs.
    assert 'm.set_state(tag, "base_name"' in block
    assert 'm.set_state(tag, "current_font"' in block
    # Sessions/2FA keep the central capability gate + Anti-Ban confirm.
    assert "authorize_sensitive_account_action" in block
    assert "antiban_confirm" in block and "is_dangerous_account" in block
    assert "authorize_sensitive_account_action" in SELF_BOT
    # Orphan assignment only for orphans; delete uses the journal.
    assert "account_is_orphan" in block
    assert "_save_account_delete_journal" in block
    assert '"completed": completed' in block
    # Watcher: proxy restart + journal completion cross-process.
    assert "config_watcher.proxy" in CORE
    assert "_recover_account_delete_journal()" in CORE.split(
        "_config_account_watcher")[1][:6000]


def test_rollback_and_self_backup():
    upd = _block(WEB, "async def miniapp_admin_update_action", 3000)
    assert "_miniapp_require_owner(ctx)" in upd
    assert 'action == "rollback"' in upd and "req.confirm" in upd
    rb = _block(WEB, "async def _miniapp_rollback_apply", 9000)
    for token in ('endswith(".commit")', "stable/", "git\", \"checkout\"",
                  "main.py.pre-rollback.", "mark_rolled_back",
                  "_ast.parse", "systemctl", "restart"):
        assert token in rb, token
    assert "data-rollback" in APP
    sb = _block(WEB, "async def miniapp_admin_self_backup_set", 5000)
    assert "_miniapp_require_owner(ctx)" in sb
    assert "SELF_BACKUP_GROUP_SETTING" in sb
    assert "SELF_BACKUP_ENABLED_SETTING" in sb
    assert "getChat" in sb  # live resolve before save, like the bot


def test_group_dedicated_reseller():
    gate = _block(WEB, "def _group_sub_gate", 1200)
    assert "group_sub_enabled" in gate
    assert "get_active_subscription" in gate
    grp = _block(WEB, "async def miniapp_group_sub_invoice", 3000)
    assert "register_group_plan" in grp and "GROUP_SEATS_CHOICES" in grp
    assert "create_invoice" in grp
    ded = _block(WEB, "async def miniapp_dedicated_bot_create", 4000)
    assert "getMe" in ded and "create_dedicated_bot" in ded
    assert "DEDICATED_BOT_PLAN" in ded
    # Own-scope only; token never returned.
    own = _block(WEB, "async def miniapp_dedicated_bot_action", 3000)
    assert "owner_id" in own and "reseller_id" in own
    assert '"token":' not in ded.split("create_dedicated_bot")[1][:2000]
    res = _block(WEB, "async def miniapp_reseller_dashboard", 3000)
    assert "list_users_for_reseller" in res
    lic = _block(WEB, "async def miniapp_reseller_license_create", 3000)
    assert "LICENSE_TYPE_ACCOUNT" in lic  # reseller: account only
    assert "create_license" in lic


def test_queues_behavioral():
    os.environ["CIANET_BACKUP_PASS"] = "test-queue-secret"
    from cianet import miniapp_api as ma
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "saas.db")
        # Reporter: enqueue, busy guard, claim, stop flag, finish.
        row = ma.enqueue_reporter_request(db, 42, "channel", "@scamx",
                                          "scam", "msgs")
        assert row["status"] == "pending" and row["scope"] == "msgs"
        try:
            ma.enqueue_reporter_request(db, 42, "user", "@other", "fake")
            raise AssertionError("busy guard missing")
        except ValueError:
            pass
        claimed = ma.claim_next_reporter_request(db, [42])
        assert claimed["id"] == row["id"]
        assert ma.claim_next_reporter_request(db, [42]) is None
        stopped = ma.request_reporter_stop(db, 42)
        assert stopped["stop_requested"] is True
        assert ma.reporter_stop_requested(db, row["id"]) is True
        ma.finish_reporter_request(db, row["id"], "stopped", "ok",
                                   sent=3, failed=0, total=10)
        rows = ma.list_reporter_requests(db, 42)
        assert rows[0]["status"] == "stopped" and rows[0]["sent"] == 3
        # Invalid reporter inputs rejected.
        for args in ((42, "nope", "@x", "scam"), (42, "user", "@x", "nope"),
                     (42, "user", "", "scam")):
            try:
                ma.enqueue_reporter_request(db, *args)
                raise AssertionError(args)
            except ValueError:
                pass
        # Admin queue: secret encrypted at rest, wiped at claim.
        arow = ma.enqueue_admin_account_request(
            db, "tag1", 7, "tfa_change",
            secret={"old_password": "OLDSECRET", "new_password": "NEW"})
        with sqlite3.connect(db) as c:
            raw = c.execute(
                "SELECT secret_enc, payload FROM admin_account_requests"
                " WHERE id = ?", (arow["id"],)).fetchone()
        assert raw[0] and "OLDSECRET" not in raw[0]
        assert "OLDSECRET" not in (raw[1] or "")
        assert "secret_enc" not in arow  # never returned to the panel
        claimed = ma.claim_next_admin_account_request(db, "tag1")
        assert claimed["id"] == arow["id"]
        secret = ma.decrypt_queue_secret(claimed["secret_enc"])
        assert secret["old_password"] == "OLDSECRET"
        with sqlite3.connect(db) as c:
            raw = c.execute(
                "SELECT secret_enc FROM admin_account_requests"
                " WHERE id = ?", (arow["id"],)).fetchone()
        assert raw[0] is None  # wiped at claim
        ma.finish_admin_account_request(db, arow["id"], True,
                                        {"message": "done"})
        got = ma.get_admin_account_request(db, arow["id"])
        assert got["status"] == "done"
        assert got["result"]["message"] == "done"
        # Secret actions without a secret fail closed.
        try:
            ma.enqueue_admin_account_request(db, "tag1", 7, "tfa_remove")
            raise AssertionError("secret required")
        except ValueError:
            pass
    # No shared secret configured -> encryption fails closed.
    saved = {k: os.environ.pop(k, None) for k in
             ("CIANET_BACKUP_PASS", "ADMIN_BOT_TOKEN", "HELPER_BOT_TOKEN")}
    try:
        try:
            ma.encrypt_queue_secret({"x": 1})
            raise AssertionError("fail closed")
        except ValueError:
            pass
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


if __name__ == "__main__":
    test_pages_routes_and_locking()
    test_reporter_flow()
    test_admin_per_account()
    test_rollback_and_self_backup()
    test_group_dedicated_reseller()
    test_queues_behavioral()
    print("ALL MINIAPP PARITY2 TESTS PASS")
