"""کپی استوری/وضعیت: پیوی بدون آرگومان + یوزرنیم/آیدی + برابری سطوح."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cianet import user_features as uf

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f: return f.read()

with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "t.db")
    # در پیوی کاربر، بدون یوزرنیم: هدف همان کاربر پیوی است
    out = uf.dispatch_user_feature_command(db, 111, "کپی استوری", current_peer_ref="222222222")
    assert out and out[1]["kind"] == "story_save", out
    req = out[1]["request"]
    assert req["target_ref"] == "222222222" and req["want"] == "story", req
    assert "پیوی ربات" in out[0]
    # وضعیت با یوزرنیم بدون @ و با @ و آیدی عددی
    for cmd, target in [("کپی وضعیت some_user", "@some_user"),
                        ("کپی استوری @some_user", "@some_user"),
                        ("کپی وضعیت 123456789", "123456789"),
                        ("کپی وضیعت 123456789", "123456789")]:
        out = uf.dispatch_user_feature_command(db, 111, cmd)
        assert out[1]["request"]["target_ref"] == target, (cmd, out)
        assert out[1]["request"]["want"] == "story"
    # بدون پیوی و بدون هدف: راهنمای واضح، بدون صف
    before = len(uf.story_list_requests(db, 111, limit=50))
    out = uf.dispatch_user_feature_command(db, 111, "کپی استوری")
    assert out[1] is None and ".کپی استوری @user" in out[0]
    assert len(uf.story_list_requests(db, 111, limit=50)) == before
    # دستور قدیمی هنوز هر دو را می‌گیرد
    out = uf.dispatch_user_feature_command(db, 111, "ذخیره استوری @some_user")
    assert out[1]["request"]["want"] == "both"

self_src = read("cianet/bots/self.py")
assert "current_peer_ref=_peer_ref" in self_src
assert "GetPeerStoriesRequest" in self_src
assert "استوری فعالی که اکانتت ببیند" in self_src  # هیچ/خصوصی صادقانه
assert "_deliver_to_bot_pv" in self_src and "کپی استوری/وضعیت" in self_src
helper = read("cianet/bots/helper.py")
assert "کپی استوری/وضعیت" in helper and "hf:st:add" in helper
app = read("web_static/miniapp/app.js")
assert "کپی استوری/وضعیت" in app and "target_ref: u" in app and "want: $('stWant').value" in app
assert "{ username: u }" not in app  # باگ فیلد قدیمی مینی‌اپ
for rel in ("cianet/help_text.py", "web_static/miniapp/help_data.js"):
    h = read(rel)
    assert ".کپی استوری" in h and ".کپی وضعیت 123456789" in h, rel
print("test_story_copy_cmd PASS")
