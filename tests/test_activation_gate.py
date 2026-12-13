# -*- coding: utf-8 -*-
"""Stub tests: non-activated user must not get the full panel.

Run: python3 tests/test_activation_gate.py
"""
import pathlib
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── telethon stub (not installed in sandbox) ─────────────────────
_tl = types.ModuleType("telethon")


class _Btn:
    def __init__(self, text, data=None, url=None, **kw):
        self.text, self.data, self.url = text, data, url


class _Button:
    @staticmethod
    def inline(text, data=None, **kw):
        return _Btn(text, data=data, **kw)

    @staticmethod
    def url(text, url, **kw):
        return _Btn(text, url=url, **kw)

    @staticmethod
    def clear():
        return None


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Button
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace()
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.messages", "telethon.tl.functions.channels",
             "telethon.tl.functions.account", "telethon.tl.functions.users",
             "telethon.tl.functions.contacts", "telethon.tl.functions.photos",
             "telethon.tl.functions.stories", "telethon.tl.functions.bots",
             "telethon.tl.functions.payments", "telethon.tl.functions.help",
             "telethon.tl.functions.auth", "telethon.tl.functions.updates",
             "telethon.tl.functions.phone", "telethon.tl.functions.upload",
             "telethon.tl.functions.folders", "telethon.tl.functions.stats",
             "telethon.tl.functions.langpack", "telethon.tl.functions.bots",
             "telethon.tl.custom", "telethon.tl.patched",
             "telethon.extensions", "telethon.utils", "telethon.helpers",
             "telethon.crypto", "telethon.network", "telethon.sessions",
             "telethon.sync", "telethon.hints", "telethon.requestiter",
             "telethon.client", "telethon.tl.alltlobjects"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)
_tl.__getattr__ = lambda name: _Dummy

from cianet.self_login import self_is_activated  # noqa: E402
from cianet import miniapp_api  # noqa: E402

UID = 424242
CFG_ON = {"me_424242": {"owner_user_id": UID, "tg_user_id": UID}}
CFG_OFF = {"other_1": {"owner_user_id": 111, "tg_user_id": 111}}

with tempfile.TemporaryDirectory() as td:
    db = str(pathlib.Path(td) / "saas.db")
    assert self_is_activated(CFG_ON, UID, db) is True
    assert self_is_activated(CFG_OFF, UID, db) is False
    assert self_is_activated({}, UID, db) is False
    assert self_is_activated(CFG_ON, 0, db) is False
    # official mode = session terminated = locked again
    miniapp_api.set_connection_mode(db, UID, "official")
    assert self_is_activated(CFG_ON, UID, db) is False
    miniapp_api.set_connection_mode(db, UID, "unofficial")
    assert self_is_activated(CFG_ON, UID, db) is True

    # Helper panel gate (shared state + admin exempt)
    from cianet.bots import helper as _h
    _orig_cfg, _orig_role, _orig_db = (
        _h.load_config, _h.get_role, _h.DB_PATH)
    try:
        _h.DB_PATH = db
        _h.get_role = lambda uid, owner: "USER"
        _h.load_config = lambda: CFG_OFF
        assert _h.HelperBot._panel_unlocked(UID) is False
        _h.load_config = lambda: CFG_ON
        assert _h.HelperBot._panel_unlocked(UID) is True
        miniapp_api.set_connection_mode(db, UID, "official")
        assert _h.HelperBot._panel_unlocked(UID) is False
        miniapp_api.set_connection_mode(db, UID, "unofficial")
        _h.load_config = lambda: CFG_OFF
        _h.get_role = lambda uid, owner: "ADMIN"
        assert _h.HelperBot._panel_unlocked(UID) is True
        _h.get_role = lambda uid, owner: "OWNER"
        assert _h.HelperBot._panel_unlocked(UID) is True
    finally:
        _h.load_config, _h.get_role, _h.DB_PATH = (
            _orig_cfg, _orig_role, _orig_db)

    # Locked panel: only activation/help/support/subscription
    labels = [b.text for row in _h.HelperBot.locked_buttons("fa")
              for b in row]
    joined = " | ".join(labels)
    for must in ("رفتن به ربات اصلی و لاگین", "راهنما", "پشتیبانی", "اشتراک"):
        assert must in joined, joined
    for banned in ("ابزارها", "فال حافظ", "تایم", "تبچی", "کریپتو"):
        assert banned not in joined, joined
    # Full panel still exists for activated/admin
    full = " | ".join(b.text for row in _h.HelperBot.home_buttons("fa")
                       for b in row)
    assert "ابزارها" in full and "راهنما" in full, full

print("ALL ACTIVATION GATE STUB TESTS PASS")
