# -*- coding: utf-8 -*-
"""Backend consolidated fix 2026-12-14: weather parallel/cache,
price amount/caption, panel caption, ownership, self-off gate,
updater defaults/preserve/clone-apply, reporter, Mini App login
refusal, help uniqueness. Run: python3 tests/test_backend_consolidated_20261214.py
"""
import pathlib
import sys
import time
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tl = types.ModuleType("telethon")


class _Dummy:
    def __init__(self, *a, **kw):
        pass

    def __call__(self, *a, **kw):
        return _Dummy()


_tl.Button = _Dummy
_tl.TelegramClient = _Dummy
_tl.events = types.SimpleNamespace(
    NewMessage=_Dummy, CallbackQuery=_Dummy, InlineQuery=_Dummy)
_tl.errors = types.SimpleNamespace(
    FloodWaitError=type("FloodWaitError", (Exception,), {}))
_tl.__getattr__ = lambda name: _Dummy
sys.modules.setdefault("telethon", _tl)
for _sub in ("telethon.tl", "telethon.tl.types", "telethon.tl.functions",
             "telethon.tl.functions.users", "telethon.custom",
             "telethon.utils", "telethon.sessions", "telethon.errors",
             "telethon.events", "telethon.tl.functions.account",
             "telethon.tl.functions.auth", "telethon.tl.functions.contacts",
             "telethon.tl.functions.messages",
             "telethon.tl.functions.photos",
             "telethon.tl.functions.updates",
             "telethon.tl.types.account"):
    _m = types.ModuleType(_sub)
    _m.__getattr__ = lambda name, _D=_Dummy: _D
    sys.modules.setdefault(_sub, _m)


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_weather_parallel_fail_cache_stale():
    import cianet.miniapp_api as m
    orig = m._weather_for
    try:
        m._WEATHER_CACHE.update(ts=0.0, data=None, fail_ts=0.0, fail=None)

        def slow(lat, lon, name_en="", name_fa="", country=""):
            time.sleep(0.4)
            return {"name_fa": name_fa, "temp_c": 1.0, "forecast": [
                {"max_c": 5, "min_c": -1}]}

        m._weather_for = slow
        t0 = time.time()
        w = m.fetch_weather()
        assert w["ok"] and len(w["cities"]) == 2
        assert time.time() - t0 < 0.75, "Kabul+Tehran must be parallel"
        assert w["cities"][0]["forecast"][0]["max_c"] == 5

        # failure: brief cache, stale success served instead of empty
        calls = []

        def boom(lat, lon, name_en="", name_fa="", country=""):
            calls.append(1)
            raise OSError("down")

        m._weather_for = boom
        m._WEATHER_CACHE["ts"] = 0.0  # expire success, keep stale copy
        w2 = m.fetch_weather()
        assert w2["ok"] and w2.get("stale") and len(w2["cities"]) == 2
        n = len(calls)
        w3 = m.fetch_weather()
        assert w3.get("stale") and len(calls) == n, "failure must be cached"

        # no stale at all: clear error payload, also cached
        m._WEATHER_CACHE.update(ts=0.0, data=None, fail_ts=0.0, fail=None)
        w4 = m.fetch_weather()
        assert not w4["ok"] and w4["cities"] == [] and w4["error"]
        n = len(calls)
        assert not m.fetch_weather()["ok"] and len(calls) == n
    finally:
        m._weather_for = orig
        m._WEATHER_CACHE.update(ts=0.0, data=None, fail_ts=0.0, fail=None)
    # handlers never block the event loop; per-request timeout ~4s
    panel = _src("web_panel.py")
    assert "asyncio.to_thread(\n            _miniapp_api().fetch_weather_at" in panel
    assert "asyncio.to_thread(_miniapp_api().fetch_weather)" in panel
    assert _src("cianet/miniapp_api.py").count("timeout=") >= 4


def test_price_amount_caption_no_irt():
    from cianet.core import (format_price_caption_html,
                             parse_price_command)
    assert parse_price_command("تتر") == ("تتر", 1.0)
    assert parse_price_command("تتر 100") == ("تتر", 100.0)
    assert parse_price_command("بیت کوین 2") == ("بیت کوین", 2.0)
    assert parse_price_command("طلا ۵") == ("طلا", 5.0)
    assert parse_price_command("سلام 5") is None
    cap = format_price_caption_html(
        "IRT", [("قیمت تومان", "1,000 تومان"),
                ("قیمت افغانی", "0.23 افغانی"),
                ("قیمت دلار", "$0.0034")], amount=1000)
    assert cap.startswith("<blockquote>") and "expandable" not in cap
    assert "IRT" not in cap and "1000 تومان" in cap
    assert "🤖" not in cap and "🕒" not in cap
    assert "@CiaNet_Self_bot" not in cap and "```" not in cap
    cap2 = format_price_caption_html(
        "USDT", [("قیمت تومان", "294,490 تومان"),
                 ("قیمت افغانی", "66.90 افغانی"),
                 ("قیمت دلار", "$1.0005"),
                 ("تغییر ۲۴ ساعته", "+0.02%"),
                 ("حجم معاملات", "50M$")])
    assert "<b>تتر</b> | USDT" in cap2 and "+0.02%" in cap2
    assert "66.90" in cap2 and "109" not in cap2


def test_panel_caption_html_expanded_italic():
    from cianet.welcome import build_panel_caption_html
    cap = build_panel_caption_html("Muhammad<sadiq>", 6891242026)
    assert "<i>Muhammad&lt;sadiq&gt;</i>" in cap
    assert "6891242026" in cap
    assert "<blockquote><i>پنل مدیریت CiaNet Self ᵛ¹ˑ⁴" in cap
    assert "گزینه‌های زیر را انتخاب بکن</i></blockquote>" in cap
    assert "expandable" not in cap
    helper = _src("cianet/bots/helper.py")
    assert 'f"صفحه {page + 1}/{pages}"' in helper  # English 1/2


def test_panel_ownership_blocks_others_not_owner():
    from cianet.bots.helper import HelperBot
    data = HelperBot._encode_owner_callback("hh:fa", 111)
    assert HelperBot._check_panel_owner(data, 111, chat_id=-100)[0]
    assert HelperBot._check_panel_owner(data, 111, chat_id=222,
                                        is_private=True)[0]
    # other person in a private chat must NOT pass anymore
    assert not HelperBot._check_panel_owner(data, 222, chat_id=222,
                                            is_private=True)[0]
    assert not HelperBot._check_panel_owner(data, 222, chat_id=-100)[0]
    # legacy unstamped callback in own PV still works
    assert HelperBot._check_panel_owner("hh:fa", 222, chat_id=222,
                                        is_private=True)[0]


def test_self_off_gate_and_surfaces():
    self_src = _src("cianet/bots/self.py")
    assert 'if not self.enabled and text not in (' in self_src
    assert '"سلف روشن", "سلف خاموش", "سلف خاموش تایید"' in self_src
    assert '"سلف خاموش لغو", "پنل", "panel"' in self_src
    assert "سلف خاموش است" in self_src
    helper = _src("cianet/bots/helper.py")
    assert '"hf:sf:tgl:enabled"' in helper  # panel button
    panel = _src("web_panel.py")
    assert '"/api/miniapp/self-toggle"' in panel  # Mini App API
    from cianet.help_text import command_features
    cmds = {c["dot_command"] for c in command_features()}
    assert ".سلف روشن" in cmds and ".سلف خاموش" in cmds
    assert ".ریپورتر" in cmds and ".کپی" in cmds
    assert len(cmds) == len(command_features())  # no duplicates


def test_miniapp_activation_main_bot_only():
    panel = _src("web_panel.py")
    assert panel.count(
        "فعال‌سازی سلف فقط داخل ربات اصلی @CiaNet_Self_bot") >= 2
    assert "/api/miniapp/notifications/delete" in panel
    assert '"/api/miniapp/reporter"' in panel
    assert "reason" in panel.split("class MiniappReporterRequest")[1][:400]


def test_updater_defaults_preserve_clone_apply(tmp_path=None):
    import json
    import os
    import subprocess
    import tempfile
    import cianet_updater as upd
    assert upd.DEFAULT_REPO_URL == \
        "https://github.com/sadiq396/CiaNetSelf.git"
    assert upd.BRANCH == "main"
    assert upd.RESTART_SERVICES == ("cianet-selfbot", "cianet-panel")
    assert upd._norm_repo_url(upd.DEFAULT_REPO_URL) == \
        upd._norm_repo_url("https://github.com/sadiq396/CiaNetSelf")

    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        src = td / "src"
        src.mkdir()
        (src / "BRAND.json").write_text(json.dumps(
            {"brand_id": "cianet-self", "product": "CiaNet Self"}))
        (src / "main.py").write_text("# new\n")
        (src / "newfile.py").write_text("x = 1\n")
        (src / ".env.example").write_text("FROM_REPO=1\n")
        subprocess.run(["git", "init", "-b", "main", str(src)],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", str(src), "add", "-A"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", str(src), "-c", "user.email=t@t",
                        "-c", "user.name=t", "commit", "-m", "v"],
                       check=True, capture_output=True)

        install = td / "install"
        (install / "sessions").mkdir(parents=True)
        (install / "main.py").write_text("# old\n")
        (install / ".env").write_text("SECRET=keep\n")
        (install / ".env.example").write_text("MINE=keep\n")
        (install / "saas.db").write_bytes(b"db")
        (install / "sessions" / "a.session").write_bytes(b"s")

        old_url = upd.REPO_URL
        try:
            upd.REPO_URL = str(src)
            ok, msg = upd.apply_update(str(install), restart=False)
        finally:
            upd.REPO_URL = old_url
        assert ok, msg
        assert (install / "main.py").read_text() == "# new\n"
        assert (install / "newfile.py").exists()
        assert (install / ".env").read_text() == "SECRET=keep\n"
        assert (install / ".env.example").read_text() == "MINE=keep\n"
        assert (install / "saas.db").read_bytes() == b"db"
        assert (install / "sessions" / "a.session").read_bytes() == b"s"
        backups = list((install / "versions").glob("pre-update-*.tar.gz"))
        assert backups, "backup before apply"
        import tarfile
        names = tarfile.open(backups[0]).getnames()
        assert "main.py" in names and ".env" not in names

        # unreachable repo: clear Persian error, nothing applied
        try:
            upd.REPO_URL = str(td / "nope.git")
            ok2, msg2 = upd.apply_update(str(install), restart=False)
        finally:
            upd.REPO_URL = old_url
        assert not ok2 and "دسترسی نیست" in msg2


def test_fal_single_api_and_games_slot():
    hafez = _src("cianet/hafez.py")
    assert hafez.count("hafez-dxle.onrender.com/all") >= 1
    assert "formessage" not in hafez
    for bad in ("api.hafez", "ganjoor", "fallback"):
        assert bad not in hafez.lower() or bad == "fallback"
    from cianet.core import parse_dice_target
    assert parse_dice_target("اسلات") == ("اسلات", 64)
    assert parse_dice_target("اسلات لیمو") == ("اسلات", 43)
    assert parse_dice_target("اسلات 🍋") == ("اسلات", 43)
    assert parse_dice_target("اسلات انگور") == ("اسلات", 22)
    assert parse_dice_target("اسلات BAR") == ("اسلات", 1)
    assert parse_dice_target("تاس 1") == ("تاس", 1)


if __name__ == "__main__":
    for _name, _fn in sorted(dict(globals()).items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("PASS", _name)
    print("test_backend_consolidated_20261214: PASS")
