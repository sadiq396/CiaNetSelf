# -*- coding: utf-8 -*-
"""پاسخ آفلاین/AFK شمارشی: ۱، +۱۰، بعد هر +۱۵ برای هر فرستنده."""
import os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cianet import user_features as uf
from cianet import phase2 as p2

def replies(db, uid, sid, n, **kw):
    return [i for i in range(1, n+1)
            if uf.offline_reply_decide(db, uid, sid, f"سلام {i}", **kw)]

def main():
    with tempfile.TemporaryDirectory() as td:
        db = os.path.join(td, "t.db"); uid, a, b = 111, 222, 333
        uf.offline_set_settings(db, uid, enabled=True, idle_minutes=15)
        uf.offline_add_text(db, uid, "الان نیستم")
        kw = dict(afk_active=True, afk_message="کار دارم")
        assert replies(db, uid, a, 45, **kw) == [1, 11, 26, 41]
        # فرستنده دیگر شمارنده جدا دارد
        assert replies(db, uid, b, 12, **kw) == [1, 11]
        # پیام دستی مالک به همان نفر شمارنده‌اش را از اول می‌کند
        uf.offline_clear_hit(db, uid, a)
        assert replies(db, uid, a, 11, **kw) == [1, 11]
        # تغییر متن دوره تازه است
        uf.offline_edit_text(db, uid, "برمی‌گردم", index=1)
        assert replies(db, uid, a, 1, **kw) == [1]
        # خاموش/روشن‌کردن دوره تازه است
        uf.offline_set_settings(db, uid, enabled=False)
        assert uf.offline_reply_decide(db, uid, a, "سلام") is None
        uf.offline_set_settings(db, uid, enabled=True)
        assert replies(db, uid, a, 11, **kw) == [1, 11]
        # AFK حتی با پاسخ آفلاین خاموش به هر پیام جواب نمی‌دهد
        uf.offline_set_settings(db, uid, enabled=False)
        p2.set_afk(db, uid, "جلسه‌ام")
        got = [uf.offline_reply_decide(db, uid, b, f"م{i}",
               afk_active=True, afk_message="جلسه‌ام") for i in range(1, 27)]
        assert [i for i, x in enumerate(got, 1) if x] == [1, 11, 26]
        assert "جلسه‌ام" in got[0]
        # شروع دوباره AFK شمارنده را ریست می‌کند
        p2.clear_afk(db, uid); p2.set_afk(db, uid, "جلسه‌ام")
        assert uf.offline_reply_decide(db, uid, b, "سلام",
               afk_active=True, afk_message="جلسه‌ام")
        # بدون AFK و بدون بی‌فعالیتی کافی: نه پاسخ، نه شمارش
        uf.offline_set_settings(db, uid, enabled=True)
        assert uf.offline_reply_decide(db, uid, 444, "سلام",
               last_own_activity_ts=1000, now=1001) is None
        assert replies(db, uid, 444, 1, last_own_activity_ts=0, now=99999) == [1]
        # مهاجرت جدول قدیمی: پاسخ قبلی رفته، بعدی بعد از ۱۰ پیام دیگر
        db2 = os.path.join(td, "old.db")
        c = sqlite3.connect(db2)
        c.execute("CREATE TABLE offline_reply_hits (user_id INTEGER NOT NULL,"
                  " sender_id INTEGER NOT NULL, last_ts REAL NOT NULL,"
                  " PRIMARY KEY(user_id, sender_id))")
        c.execute("INSERT INTO offline_reply_hits VALUES (?,?,?)", (uid, a, 1))
        c.commit(); c.close()
        uf.ensure_user_feature_tables(db2)
        c = sqlite3.connect(db2)
        assert c.execute("SELECT msg_count, next_reply_at FROM"
                         " offline_reply_hits").fetchone() == (1, 11)
        c.execute("INSERT INTO offline_reply_settings"
                  " (user_id, enabled) VALUES (?, 1)", (uid,))
        c.commit(); c.close()
        assert replies(db2, uid, a, 15, **kw) == [10]
    print("PASS offline counter 1/+10/+15")

if __name__ == "__main__":
    main()
