"""گارد ضد ری‌پلی تاریخچه بعد از ری‌استارت (2026-12-14).

پیام قدیمی که تلتون با catch-up دوباره می‌فرستد نباید دستور اجرا کند
یا به پیوی ربات فوروارد شود؛ پیام تازه باید عادی کار کند.
"""
import asyncio
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cianet.core import is_stale_replay_event, claim_processed_message


def _ev(age_sec, chat_id=111, msg_id=222):
    d = datetime.now(timezone.utc) - timedelta(seconds=age_sec)
    return SimpleNamespace(chat_id=chat_id, id=msg_id, date=d,
                           message=SimpleNamespace(date=d, edit_date=None))


def test_old_message_is_stale():
    assert is_stale_replay_event(_ev(3600)) is True
    assert is_stale_replay_event(_ev(7 * 3600)) is True


def test_fresh_message_is_not_stale():
    assert is_stale_replay_event(_ev(5)) is False
    assert is_stale_replay_event(_ev(60)) is False


def test_no_date_is_not_stale():
    assert is_stale_replay_event(SimpleNamespace()) is False


def test_fresh_edit_of_old_message_is_not_stale():
    old = datetime.now(timezone.utc) - timedelta(days=2)
    ev = SimpleNamespace(
        chat_id=1, id=2, date=old,
        message=SimpleNamespace(date=old,
                                edit_date=datetime.now(timezone.utc)))
    assert is_stale_replay_event(ev) is False


def test_dedupe_claim_once():
    scope = f"test:{int(time.time() * 1000)}"
    assert claim_processed_message(scope, 555, 777) is True
    assert claim_processed_message(scope, 555, 777) is False
    assert claim_processed_message(scope, 555, 778) is True


def test_safe_handler_skips_old_and_duplicate():
    from cianet.bots.self import SelfBot
    bot = SelfBot.__new__(SelfBot)
    bot.tag = f"test{int(time.time() * 1000)}"
    calls = []

    async def handler(ev):
        calls.append(ev.id)

    async def run():
        await bot._safe_handler("cmd_h", handler, _ev(3600, msg_id=1))
        await bot._safe_handler("cmd_h", handler, _ev(5, msg_id=2))
        await bot._safe_handler("cmd_h", handler, _ev(5, msg_id=2))

    asyncio.run(run())
    assert calls == [2], calls


if __name__ == "__main__":
    test_old_message_is_stale()
    test_fresh_message_is_not_stale()
    test_no_date_is_not_stale()
    test_fresh_edit_of_old_message_is_not_stale()
    test_dedupe_claim_once()
    test_safe_handler_skips_old_and_duplicate()
    print("OK replay guard")
