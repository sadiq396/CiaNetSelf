# -*- coding: utf-8 -*-
"""Admin tickets + redeem toggle + compact admin + activation button.

- Admin picks any user ticket (name + numeric ID shown), replies to
  that exact user, optionally replying to one specific message.
- Bot: admin replies (Telegram reply) to the ticket notification and
  the answer goes to the same user; notification shows name + ID.
- Redeem codes: admin enables/disables each code (functional).
- Admin panel cleaner, smaller buttons; admin-only front+back.
- Mini App activation button opens main bot /start only, short lock
  text, no phone/code in Mini App.

Run: python3 tests/test_admin_tickets_redeem.py
"""
import pathlib
import re
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WEB = (ROOT / "web_panel.py").read_text()
APP = (ROOT / "web_static/miniapp/app.js").read_text()
CSS = (ROOT / "web_static/miniapp/styles.css").read_text()
SAAS = (ROOT / "cianet/bots/saas.py").read_text()
CORE = (ROOT / "cianet/core.py").read_text()
INDEX = (ROOT / "web_static/miniapp/index.html").read_text()


def test_ticket_backend():
    # admin list carries identity + last message, admin-only
    seg = WEB[WEB.index('"/api/miniapp/admin/tickets"'):]
    seg = seg[:seg.index("# ─── Mini App tickets")]
    assert "_miniapp_require_admin(ctx)" in seg
    assert "_ticket_identity" in seg and "needs_reply" in seg
    assert '"name": ident["name"]' in seg and '"user_id"' in seg
    # detail returns user identity; reply threading + exact-user delivery
    assert '"user": ident' in WEB
    assert "reply_to_message_id" in WEB
    assert '_queue_bot_dm(int(t["user_id"])' in WEB
    assert "notified_user_id" in WEB
    # a reply target outside this ticket is rejected
    assert "پیام موردنظر در این تیکت نیست" in WEB
    # non-owner non-admin cannot read/reply another user's ticket
    assert WEB.count('raise HTTPException(403, "این تیکت مال شما نیست")') >= 2
    # core threading column, validated against same ticket
    assert "reply_to_message_id" in CORE
    assert "AND ticket_id = ?" in CORE


def test_ticket_bot_reply():
    assert "_handle_admin_ticket_reply" in SAAS
    assert "_notify_admins_ticket" in SAAS
    assert "_ticket_user_label" in SAAS
    assert "آیدی عددی" in SAAS
    assert "روی همین پیام ریپلای بزن تا جوابت به همین" in SAAS
    # only admin/owner, only reply to bot's own ticket notification
    seg = SAAS[SAAS.index("async def _handle_admin_ticket_reply"):]
    seg = seg[:seg.index("async def _owner_show_tickets")]
    assert "ROLE_OWNER, ROLE_ADMIN" in seg
    assert 'getattr(replied, "out", False)' in seg
    assert 'send_message(trow["user_id"], body)' in seg
    # dispatched before wizards in message handler
    assert SAAS.index("_handle_admin_ticket_reply(event)") < \
        SAAS.index("wiz = self.wizards.get(event.sender_id)")


def test_ticket_frontend():
    assert "آیدی عددی: " in APP and "منتظر پاسخ" in APP
    assert "data-reply-to" in APP and "پاسخ به این پیام" in APP
    assert "reply_to_message_id: replyTo" in APP
    assert "adminTicketFilter" in APP  # open/closed/all + search
    assert "msg-quote" in APP and "msg-quote" in CSS


def test_redeem_toggle_functional():
    from cianet import redeem as rd
    with tempfile.TemporaryDirectory() as td:
        db = str(pathlib.Path(td) / "t.db")
        conn = sqlite3.connect(db)
        conn.executescript(
            "CREATE TABLE users (user_id INTEGER PRIMARY KEY, "
            "username TEXT, first_name TEXT, reseller_id INTEGER, "
            "created_at TEXT);"
            "CREATE TABLE subscriptions (id INTEGER PRIMARY KEY "
            "AUTOINCREMENT, user_id INTEGER, plan TEXT, start_date TEXT, "
            "expire_date TEXT, status TEXT, license_id INTEGER, "
            "selfbot_tag TEXT, created_at TEXT);")
        conn.commit(); conn.close()
        item = rd.create_code(db, created_by=1, is_admin=True,
                              duration_days=30, max_uses=5)
        assert item["is_active"] is True
        off = rd.toggle_code(db, item["id"], is_admin=True)
        assert off["is_active"] is False
        # disabled code cannot be redeemed and is hidden from bell
        res = rd.redeem(db, item["code"], 42)
        assert res["ok"] is False and res["error"] == "inactive"
        assert rd.available_codes(db, 42) == []
        on = rd.set_active(db, item["id"], True, is_admin=True)
        assert on["is_active"] is True
        assert rd.redeem(db, item["code"], 42)["ok"] is True
        # non-admin cannot toggle
        try:
            rd.toggle_code(db, item["id"], is_admin=False)
            raise AssertionError("non-admin toggle allowed")
        except PermissionError:
            pass
    # backend admin-only + frontend explicit toggle/filter
    seg = WEB[WEB.index('"/api/miniapp/admin/redeem/{code_id}/toggle"'):]
    assert "_miniapp_require_admin(ctx)" in seg[:400]
    assert "adminRedeemFilter" in APP
    assert "غیرفعال کن" in APP and "فعال کن" in APP
    assert "redeem_toggle:" in SAAS  # bot parity


def test_compact_admin_only():
    assert "admin-grid" in APP and "admin-grid" in CSS
    assert "#view.admin-view .btn{padding:8px 13px" in CSS
    assert "view.classList.toggle('admin-view', isAdminPage(page))" in APP
    # normal user: no admin page, no admin button (server is_admin only)
    assert "if (isAdminPage(page) && !(state.me && state.me.is_admin))" in APP
    assert "state.me._verified && state.me.is_admin" in APP
    # every admin API route guarded
    routes = re.findall(r'@app\.(?:get|post)\("(/api/miniapp/admin/[^"]+)"\)'
                        r'\nasync def \w+\([^)]*\):(.*?)(?=\n@app\.|\nclass |\Z)',
                        WEB, re.S)
    assert len(routes) >= 40, len(routes)
    for path, body in routes:
        assert ("_miniapp_require_admin" in body
                or "_miniapp_require_owner" in body), path


def test_activation_button():
    # opens main bot /start only — no deep-link param, no phone/code UI
    assert "openMainBotStart" in APP
    assert "'_bot?start'" in APP
    assert "start=activate" not in APP
    assert "data-activate" in APP and "wireActivate" in APP
    # short lock text everywhere
    assert "از ربات اصلی فعالش کن." in APP
    assert "مینی‌اپ شماره نمی‌خواهد؛ وقتی سلف از ربات فعال شد" not in APP
    login = APP[APP.index("PAGES.login = function"):]
    login = login[:login.index("PAGES.notifications")]
    assert "data-activate" in login
    for bad in ("lgPhone", "keypad", "code-box", "شماره موبایل"):
        assert bad not in login, bad
    assert "?v=74" in INDEX


if __name__ == "__main__":
    test_ticket_backend()
    test_ticket_bot_reply()
    test_ticket_frontend()
    test_redeem_toggle_functional()
    test_compact_admin_only()
    test_activation_button()
    print("ALL ADMIN TICKETS/REDEEM/ACTIVATION TESTS PASS")
