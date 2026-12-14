# -*- coding: utf-8 -*-
"""Admin user stats: login phone shown for activated users, else ثبت نشده; @username,
numeric ID, name, photo/bio/subscription/balance in Mini App + bot admin."""
import pathlib, sqlite3, sys, tempfile
ROOT=pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0,str(ROOT))
WEB=(ROOT/"web_panel.py").read_text(); APP=(ROOT/"web_static/miniapp/app.js").read_text()
SAAS=(ROOT/"cianet/bots/saas.py").read_text(); INDEX=(ROOT/"web_static/miniapp/index.html").read_text()
def test_miniapp_admin_users():
    seg=WEB[WEB.index('"/api/miniapp/admin/users"'):WEB.index('"/api/miniapp/admin/accounts"')]
    assert "_miniapp_require_admin(ctx)" in seg
    for x in ["p.phone","p.photo_url","p.bio","subscription","wallet_balance","profile_username"]: assert x in seg,x
    assert "u.login_phone || u.phone" in APP and "phone_missing_reason" in APP
    assert "u.photo_url" in APP and "p.photo_url || u.photo_url" in APP
    assert "(u.phone || '')" in APP  # search by phone
    assert "?v=76" in INDEX
def test_bot_admin_users():
    for x in ["_admin_user_profile","get_tg_profile(DB_PATH","_admin_login_phone","موجودی:","بیو:"]: assert x in SAAS,x
    card=SAAS[SAAS.index("def _user_card_lines"):SAAS.index("def _sub_ui_state")]
    assert "@{username}" in card and "`{plain_id(uid)}`" in card
    mgmt=SAAS[SAAS.index("def _build_user_management_view"):SAAS.index("async def _show_user_sub_admin")]
    assert "📱 شماره لاگین:" in mgmt and "@{username}" in mgmt and "کیف پول" in mgmt
def test_phone_only_if_provided():
    from cianet.miniapp_api import upsert_tg_profile,get_tg_profile
    with tempfile.TemporaryDirectory() as td:
        db=str(pathlib.Path(td)/"t.db")
        upsert_tg_profile(db,{"id":111,"username":"a","first_name":"A"})
        assert get_tg_profile(db,111)["phone"] is None
        upsert_tg_profile(db,{"id":222,"username":"b","first_name":"B","phone":"+93700000000","bio":"hi","photo_url":"x"})
        p=get_tg_profile(db,222); assert p["phone"]=="+93700000000" and p["bio"]=="hi"
        upsert_tg_profile(db,{"id":222,"username":"b","first_name":"B"})
        assert get_tg_profile(db,222)["phone"]=="+93700000000"
if __name__=="__main__":
    test_miniapp_admin_users(); test_bot_admin_users(); test_phone_only_if_provided(); print("PASS admin user stats")
