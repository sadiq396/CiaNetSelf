"""ادمین‌های گروه: در گروه همان‌جا + با لینک به پیوی ربات + برابری سطوح."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cianet import user_features as uf

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f: return f.read()

with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "t.db")
    # در همان گروه، بدون آرگومان: همان‌جا در گروه نشان داده می‌شود
    for cmd in ("ادمین گروه", "ادمین های گروه", "ادمین‌های گروه"):
        out = uf.dispatch_user_feature_command(
            db, 111, cmd, current_chat_ref="-1001234567890")
        assert out and out[1]["kind"] == "group_admins", (cmd, out)
        assert out[1]["deliver"] == "chat", out
        assert out[1]["chat_ref"] == "-1001234567890"
    # با لینک/@یوزرنیم/آیدی در هرجا: صف + تحویل پیوی ربات
    for cmd, ref in [("ادمین گروه https://t.me/mygroup", "@mygroup"),
                     ("ادمین های گروه t.me/mygroup", "@mygroup"),
                     ("ادمین گروه @mygroup", "@mygroup"),
                     ("ادمین گروه -1001234567890", "-1001234567890")]:
        out = uf.dispatch_user_feature_command(db, 111, cmd)
        assert out[1]["kind"] == "group_admins", (cmd, out)
        assert out[1]["deliver"] == "bot_pv", out
        assert out[1]["request"]["chat_ref"] == ref, (cmd, out)
        assert "پیوی ربات" in out[0]
    # بدون گروه و بدون آرگومان: راهنمای واضح، بدون صف
    before = len(uf.gadm_list(db, 111, limit=50))
    out = uf.dispatch_user_feature_command(db, 111, "ادمین گروه")
    assert out[1] is None and ".ادمین گروه https://t.me/group" in out[0]
    assert len(uf.gadm_list(db, 111, limit=50)) == before
    # لینک دعوت خصوصی صادقانه رد می‌شود
    try:
        uf.gadm_enqueue(db, 111, "https://t.me/+AbCdEfGh")
        raise AssertionError("invite link accepted")
    except ValueError as e:
        assert "دعوت خصوصی" in str(e)
    # صف: claim و finish و ایزولاسیون کاربر
    req = uf.gadm_enqueue(db, 111, "@mygroup")
    claimed = uf.claim_gadm_request_by_id(db, req["id"])
    assert claimed and claimed["status"] == "running"
    assert uf.claim_next_gadm_request(db, [999]) is None
    data = {"chat_title": "گروه تست", "chat_username": "mygroup",
            "owner": {"id": 1, "name": "مالک", "username": "owner_u"},
            "admins": [{"id": 2, "name": "ادمین الف", "username": "adm_a"},
                       {"id": 3, "name": "ادمین ب", "username": ""}]}
    text = uf.format_group_admins_fa(data)
    uf.finish_gadm_request(db, req["id"], True, data, text)
    items = uf.gadm_list(db, 111)
    assert items[0]["status"] == "done" and items[0]["admins"]["owner"]["id"] == 1
    assert uf.gadm_list(db, 999) == []

# قالب: مالک اول، بعد ادمین‌ها با نام/یوزرنیم/آیدی عددی
lines = text.splitlines()
assert lines[0].startswith("👑 **ادمین‌های گروه** — گروه تست")
assert text.index("مالک گروه") < text.index("ادمین‌ها (2 نفر)")
assert "مالک — @owner_u — آیدی: `1`" in text
assert "1. ادمین الف — @adm_a — آیدی: `2`" in text
assert "2. ادمین ب — بدون یوزرنیم — آیدی: `3`" in text

self_src = read("cianet/bots/self.py")
assert "_compute_group_admins" in self_src
assert "ChannelParticipantsAdmins" in self_src
assert "_run_gadm_request" in self_src and "_deliver_to_bot_pv" in self_src
assert 'deliver") == "chat"' in self_src  # در گروه همان‌جا
helper = read("cianet/bots/helper.py")
assert "ادمین‌های گروه" in helper and "hf:ga:add" in helper and "gadm_page" in helper
app = read("web_static/miniapp/app.js")
assert "groupAdmins" in app and "/api/miniapp/group-admins" in app
assert "chat_ref: c" in app
panel = read("web_panel.py")
assert '"/api/miniapp/group-admins"' in panel
for rel in ("cianet/help_text.py", "web_static/miniapp/help_data.js"):
    h = read(rel)
    assert ".ادمین گروه" in h and ".ادمین های گروه" in h, rel
    assert ".ادمین گروه https://t.me/group" in h, rel
print("test_group_admins_cmd PASS")
