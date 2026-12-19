# -*- coding: utf-8 -*-
"""ᵛ¹ˑ⁶: tabchi button+command+miniapp, export link never HTML file,
plain Telethon identity (owner wants unofficial warning), version."""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cianet.client_identity import self_client_kwargs
assert self_client_kwargs() == {}
self_py = (ROOT/"cianet/bots/self.py").read_text(encoding="utf-8")
helper = (ROOT/"cianet/bots/helper.py").read_text(encoding="utf-8")
panel = (ROOT/"web_panel.py").read_text(encoding="utf-8")
app = (ROOT/"web_static/miniapp/app.js").read_text(encoding="utf-8")
index = (ROOT/"web_static/miniapp/index.html").read_text(encoding="utf-8")
# export: no HTML file sent anywhere
assert "_build_chat_html" not in self_py
assert 'send_file(\n                            "me", html_path' not in self_py
assert "لینک خروجی ضدحذف" in self_py
assert "_send_chat_export" in self_py
# tabchi command in groups + first send immediate + media+caption
assert '"تبچی", "تبچی روشن", "تبچی خاموش", "تبچی وضعیت"' in self_py
assert 'if _tab_text in ("تبچی", "تبچی وضعیت")' in self_py
assert "self.tabchi_next_run_at = time.time()" in self_py
assert "if r.media:" in self_py and "if r.media and not r.text" not in self_py
assert "tabchi_sent_count" in self_py
# panel button page + callbacks
assert "def tabchi_page" in helper and "htabchi:tgl" in helper
assert "htabchi:int:" in helper
# miniapp route exists (was missing: page called a 404 endpoint)
assert '@app.get("/api/miniapp/tabchi")' in panel
assert '@app.post("/api/miniapp/tabchi")' in panel
assert "/api/miniapp/tabchi" in app
# version/cache
assert index.count("?v=101") == 5
assert "ᵛ¹ˑ⁶" in index and "ᵛ¹ˑ⁵" not in index
brand = (ROOT/"BRAND.json").read_text(encoding="utf-8")
assert '"version": "1.6"' in brand and "ᵛ¹ˑ⁶" in brand
print("OK v1.6 tabchi + export link + plain identity")
