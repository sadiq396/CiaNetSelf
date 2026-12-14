# -*- coding: utf-8 -*-
"""Regression: modern Telegram initData (with signature) must validate.

Bot API 8.0+ initData includes an Ed25519 ``signature`` field. For the
bot-token hash check Telegram includes every field except ``hash``;
excluding ``signature`` rejected every real user with
"initData نامعتبر است" and the self looked inactive in Mini App.
"""
import hashlib, hmac, json, sys, time, urllib.parse
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cianet.miniapp_api import validate_init_data
from cianet.self_login import record_activation, self_is_activated
import tempfile, os

USER = {"id": 424242, "first_name": "Real", "username": "realuser"}
TOK_A, TOK_B = "111:AAA-main", "222:BBB-helper"

def sign(token, extra=None, auth_date=None, include_signature_in_hash=True):
    data = {"auth_date": str(auth_date or int(time.time())),
            "query_id": "AAEtest", "user": json.dumps(USER),
            "signature": "AbCdEf-_0123456789"}
    if extra: data.update(extra)
    items = {k: v for k, v in data.items()
             if include_signature_in_hash or k != "signature"}
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(items.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(data)

# modern payload signed by either bot
for tok in (TOK_A, TOK_B):
    got = validate_init_data(sign(tok), [TOK_A, TOK_B])
    assert got and got["id"] == 424242, tok
# legacy excluded-signature variant still accepted (needs real token)
assert validate_init_data(sign(TOK_A, include_signature_in_hash=False),
                          [TOK_A, TOK_B])["id"] == 424242
# wrong token / tamper rejected
assert validate_init_data(sign("999:WRONG"), [TOK_A, TOK_B]) is None
assert validate_init_data(sign(TOK_A).replace("realuser", "hacker00"),
                          [TOK_A, TOK_B]) is None
# auth_date: 2 days old ok (server clock / cached WebView), 30d stale
assert validate_init_data(sign(TOK_A, auth_date=int(time.time())-2*86400),
                          [TOK_A])["id"] == 424242
assert validate_init_data(sign(TOK_A, auth_date=int(time.time())-30*86400),
                          [TOK_A]) is None
# future within a day (server clock behind) ok
assert validate_init_data(sign(TOK_A, auth_date=int(time.time())+3600),
                          [TOK_A])["id"] == 424242

# live token reading + UI fixes present
panel = (ROOT / "web_panel.py").read_text()
assert "_miniapp_bot_tokens" in panel and '"/etc/cianet.env"' in panel
app = (ROOT / "web_static/miniapp/app.js").read_text()
assert "MuhammadSadiq" in app and "𓏴" not in app and "𓀦" not in app
css = (ROOT / "web_static/miniapp/styles.css").read_text()
assert ".card.center>svg{width:44px" in css
assert "?v=77" in (ROOT / "web_static/miniapp/index.html").read_text()

# shared activation: bot-recorded activation unlocks Mini App truth
with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "saas.db")
    cfg = {"acc": {"owner_user_id": "424242", "tg_user_id": 424242}}
    assert self_is_activated(cfg, 424242, db)
    assert record_activation(db, [424242], "acc")
    assert self_is_activated({}, 424242, db)
print("PASS test_miniapp_initdata_signature")
