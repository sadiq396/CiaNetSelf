"""حذف همه/یک اکانت از سرور + سبک‌سازی (2026-12-18).

کاربر: همه اکانت‌ها (حتی خودش) حذف شوند، سشن‌ها از خود سرور پاک
شوند، سرور سنگین شده (پینگ ۲۵۹۰ms، پنل تایم‌اوت).
"""
import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_delete_all_and_one_wired_with_confirm():
    s = _src("cianet/bots/saas.py")
    for needle in (
        "admin_del_all_acc_ask", "admin_del_all_acc_yes",
        "admin_del_acc_ask:", "admin_del_acc_yes:",
        "_admin_delete_all_accounts", "_admin_purge_self_account",
        "حذف همه اکانت‌ها و سشن‌ها از سرور",
        "حذف این اکانت و همه سشن‌هاش از سرور",
        "این کار برگشت ندارد. مطمئنی؟",
    ):
        assert needle in s, needle
    # فقط ادمین/مالک
    assert 'data.startswith(("admin_del_all_acc_"' in s
    assert "ROLE_OWNER, ROLE_ADMIN" in s


def test_purge_removes_disk_session_and_db_records():
    s = _src("cianet/bots/saas.py")
    # توقف runtime + حذف فایل سشن + config از مسیر امن موجود
    assert "_safe_replace_self(tag)" in s
    # رکوردهای دیتابیس
    assert "DELETE FROM self_accounts WHERE tag = ?" in s
    assert "DELETE FROM bot_states WHERE tag = ?" in s
    assert "DELETE FROM self_accounts\"" in s  # حذف همه
    # فایل سشن باقی‌مانده و یتیم‌ها از دیسک؛ سشن ربات‌ها دست نمی‌خورد
    assert "_remove_session_files(tag)" in s
    assert "_remove_session_files(t)" in s
    assert 'ADMIN_BOT_SESSION_NAME, "helper_bot"' in s
    # اشتراک/کاربران در مسیر حذف اکانت حذف نمی‌شوند
    purge = s[s.index("async def _admin_purge_self_account"):
              s.index("async def _admin_open_all_account_full")]
    assert "DELETE FROM subscriptions" not in purge
    assert "DELETE FROM users" not in purge


def test_lighten_cache_and_logs():
    s = _src("cianet/bots/self.py")
    assert "_MAX_TOTAL_MEDIA_BYTES = 24 * 1024 * 1024" in s
    assert "_MAX_CACHE_PER_CHAT = 120" in s
    # پیام گروه غیرریپلای کش نمی‌شود
    assert "if not _is_priv and not getattr(message, \"out\", False):" in s
    # آرشیو فقط پیوی
    assert "if _is_priv and chat_id != TELEGRAM_SERVICE_ID:" in s
    # لاگ خطای تکراری throttle دارد
    assert "_err_log_at" in s and "_cache_err_log_at" in s
    # اینلاین sadiq دست نخورده (قفل هش در تست خودش)


def test_warmup_limited():
    for rel in ("cianet/bots/saas.py", "cianet/bots/admin.py"):
        s = _src(rel)
        assert "iter_dialogs(limit=20)" in s, rel
        assert "iter_dialogs(limit=100)" not in s, rel
    # helper/اینلاین sadiq بایت‌به‌بایت می‌ماند (تست قفل هش)


def test_miniapp_sadiq_untouched():
    idx = _src("web_static/miniapp/index.html")
    assert "v=98" in idx


def test_sources_parse():
    for rel in ("cianet/bots/saas.py", "cianet/bots/self.py",
                "cianet/bots/helper.py", "cianet/bots/admin.py",
                "cianet/button_registry.py"):
        ast.parse(_src(rel))
