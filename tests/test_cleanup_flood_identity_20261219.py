# -*- coding: utf-8 -*-
"""2026-12-19 live: deleted-scan button errored, inactive delete
button did not work, unofficial-client warning."""
import os
import pathlib
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SELFBOT_DATA_DIR", tempfile.mkdtemp())

from cianet import miniapp_api as ma
from cianet.client_identity import self_client_kwargs

db = str(pathlib.Path(tempfile.mkdtemp()) / "t.db")
a = ma.enqueue_cleanup_request(db, 111, "scan")
b = ma.enqueue_cleanup_request(db, 111, "scan")
assert a["id"] == b["id"], "duplicate cleanup scans stacked"
c = ma.enqueue_inactive_request(db, 111, "group", "scan", months=2)
d = ma.enqueue_inactive_request(db, 111, "group", "scan", months=2)
assert c["id"] == d["id"], "duplicate inactive scans stacked"

kw = self_client_kwargs()
assert kw["device_model"] and kw["system_version"]
assert kw["app_version"] and kw["lang_code"] == "fa"
for rel in ("cianet/bots/self.py", "cianet/bots/admin.py",
            "cianet/core.py"):
    assert "self_client_kwargs" in (ROOT / rel).read_text(
        encoding="utf-8"), rel

helper = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
assert "در حال {what} حساب‌های حذف‌شده" in helper
assert "_flood_backoff" in (ROOT / "cianet/bots/self.py").read_text(
    encoding="utf-8")
print("OK cleanup dedupe + flood + client identity")
