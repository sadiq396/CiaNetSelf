# -*- coding: utf-8 -*-
import os, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for k in list(os.environ):
    if "API_ID" in k or "API_HASH" in k:
        del os.environ[k]
from cianet.api_credentials import env_credentials, mode_credentials, session_tag_for
assert env_credentials("unofficial") is None
os.environ["API_ID"]="111"; os.environ["API_HASH"]="basehash"
assert env_credentials("unofficial") == (111, "basehash")  # fallback
os.environ["API_ID_UNOFFICIAL"]="222"; os.environ["API_HASH_UNOFFICIAL"]="unohash"
os.environ["API_ID_OFFICIAL"]="333"; os.environ["API_HASH_OFFICIAL"]="offhash"
assert env_credentials("unofficial") == (222, "unohash")
assert env_credentials("official") == (333, "offhash")
assert mode_credentials("unofficial", (999, "cfg")) == (222, "unohash")
del os.environ["API_ID_UNOFFICIAL"], os.environ["API_HASH_UNOFFICIAL"]
assert mode_credentials("unofficial", (999, "cfg")) == (111, "basehash")
assert session_tag_for("user_1", "unofficial") == "user_1"
assert session_tag_for("user_1", "official") == "user_1_official"
assert session_tag_for("user_1_official", "official") == "user_1_official"
# no hardcoded extracted/official credential values in new module
src = (ROOT/"cianet/api_credentials.py").read_text(encoding="utf-8")
assert "21882615" not in src
for rel in ("cianet/bots/admin.py","web_panel.py"):
    assert 'mode="unofficial"' in (ROOT/rel).read_text(encoding="utf-8"), rel
assert "mode_credentials" in (ROOT/"cianet/bots/self.py").read_text(encoding="utf-8")
assert "?v=101" in (ROOT/"web_static/miniapp/index.html").read_text(encoding="utf-8")
print("api mode credentials ok")
