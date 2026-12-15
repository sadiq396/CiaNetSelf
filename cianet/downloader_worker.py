"""Downloader queue worker: actually downloads and delivers to bot PV.

Mini App, helper panel and `.دانلود` all insert into p2_downloads.
This worker (run by the main SaaS bot) claims queued rows, downloads via
yt-dlp (cianet.phase2.download_media) in a thread, sends the file(s) to
the user's PV in the main bot, reports progress/errors, and cleans up.
"""
import asyncio
import os
import shutil
import sqlite3
import tempfile
import time

from cianet.progress_bar import (
    ProgressThrottle, format_bytes_mb, percent_of, progress_text,
)

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}
MAX_MB = int(os.environ.get("CIANET_DOWNLOAD_MAX_MB", "200") or 200)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ensure_download_columns(db_path):
    with sqlite3.connect(str(db_path), timeout=15) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS p2_downloads ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,"
            " url TEXT NOT NULL, platform TEXT, status TEXT DEFAULT 'queued',"
            " note TEXT, created_at TEXT)")
        cols = {r[1] for r in conn.execute("PRAGMA table_info(p2_downloads)")}
        for name, ddl in (("attempts", "INTEGER DEFAULT 0"),
                          ("updated_at", "TEXT"),
                          ("file_name", "TEXT")):
            if name not in cols:
                conn.execute(f"ALTER TABLE p2_downloads ADD COLUMN {name} {ddl}")
        # Recover jobs stuck in downloading from a crashed process.
        conn.execute(
            "UPDATE p2_downloads SET status='queued', note='دوباره در صف دانلود قرار گرفت'"
            " WHERE status='downloading' AND COALESCE(attempts,0) < 3")
        conn.execute(
            "UPDATE p2_downloads SET status='failed',"
            " note='دانلود بعد از چند تلاش ناموفق متوقف شد'"
            " WHERE status='downloading' AND COALESCE(attempts,0) >= 3")


def _update(db_path, job_id, status, note):
    with sqlite3.connect(str(db_path), timeout=15) as conn:
        conn.execute(
            "UPDATE p2_downloads SET status=?, note=?, updated_at=? WHERE id=?",
            (status, str(note)[:500], _now(), job_id))


def claim_next(db_path):
    """Atomically claim one queued job. Returns dict or None."""
    ensure_download_columns(db_path)
    with sqlite3.connect(str(db_path), timeout=15, isolation_level=None) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM p2_downloads WHERE status='queued' ORDER BY id LIMIT 1"
        ).fetchone()
        if row is None:
            conn.execute("COMMIT")
            return None
        conn.execute(
            "UPDATE p2_downloads SET status='downloading',"
            " attempts=COALESCE(attempts,0)+1, note='در حال دانلود…', updated_at=?"
            " WHERE id=? AND status='queued'", (_now(), row["id"]))
        conn.execute("COMMIT")
        return dict(row)


async def process_one(db_path, client, download_fn=None, max_mb=None):
    """Process one queued job. Returns True if a job was handled."""
    job = claim_next(db_path)
    if job is None:
        return False
    job_id, user_id, url = job["id"], int(job["user_id"]), job["url"]
    platform = job.get("platform") or "لینک"
    max_bytes = int(max_mb or MAX_MB) * 1024 * 1024
    status_msg = None
    tmpdir = tempfile.mkdtemp(prefix=f"cianet_dl_{job_id}_")
    loop = asyncio.get_running_loop()
    # نوار ▰▱ مشترک، ادیت throttle‌شده (~1.8 ثانیه یا هر ~5٪).
    throttle = ProgressThrottle(min_interval=1.8, min_delta_pct=5)
    tick = {"n": 0}

    async def _edit(text):
        if status_msg is not None:
            try:
                await status_msg.edit(text)
            except Exception:
                pass

    def _progress(pct, done_bytes=None):
        # از ترد yt-dlp صدا زده می‌شود؛ pct=None یعنی کل نامعلوم.
        if not throttle.should_emit(pct):
            return
        tick["n"] += 1
        if pct is None:
            note = (f"در حال دانلود… {format_bytes_mb(done_bytes)}")
            text = progress_text(
                f"📥 در حال دانلود از {platform}…", None,
                tick=tick["n"], detail=format_bytes_mb(done_bytes))
        else:
            note = f"در حال دانلود… {pct:.0f}%"
            text = progress_text(
                f"📥 در حال دانلود از {platform}…", pct,
                detail=format_bytes_mb(done_bytes)
                if done_bytes else None)
        _update(db_path, job_id, "downloading", note)
        asyncio.run_coroutine_threadsafe(_edit(text), loop)

    def _upload_progress(current, total):
        # Telethon send_file progress_callback روی همان لوپ.
        pct = percent_of(current, total)
        if not throttle.should_emit(pct):
            return
        tick["n"] += 1
        text = progress_text(
            "📤 در حال ارسال فایل…", pct, tick=tick["n"],
            detail=(f"{format_bytes_mb(current)} / "
                    f"{format_bytes_mb(total)}" if total
                    else format_bytes_mb(current)))
        asyncio.ensure_future(_edit(text))

    try:
        try:
            status_msg = await client.send_message(
                user_id, progress_text(
                    f"📥 در حال دانلود از {platform}…", 0,
                    detail=format_bytes_mb(0)))
        except Exception:
            status_msg = None
        if download_fn is None:
            from cianet.phase2 import download_media
            download_fn = download_media
        files = await asyncio.to_thread(
            download_fn, url, tmpdir,
            progress_callback=_progress, max_bytes=max_bytes)
        files = [str(f) for f in (files or []) if os.path.isfile(str(f))]
        if not files:
            raise RuntimeError("فایلی برای ارسال ساخته نشد؛ لینک را بررسی کن.")
        for path in files:
            size = os.path.getsize(path)
            if size > max_bytes:
                raise RuntimeError(
                    f"حجم فایل ({size // 1048576} مگابایت) از سقف "
                    f"{max_bytes // 1048576} مگابایت بیشتر است.")
            ext = os.path.splitext(path)[1].lower()
            throttle.reset()
            await _edit(progress_text(
                "📤 در حال ارسال فایل…", 0,
                detail=f"0.0 MB / {format_bytes_mb(size)}"))
            await client.send_file(
                user_id, path,
                caption=f"✅ دانلود آماده شد ({platform})",
                supports_streaming=ext in VIDEO_EXTS,
                progress_callback=_upload_progress)
        names = ", ".join(os.path.basename(f) for f in files)
        with sqlite3.connect(str(db_path), timeout=15) as conn:
            conn.execute(
                "UPDATE p2_downloads SET status='done', note=?, file_name=?,"
                " updated_at=? WHERE id=?",
                ("دانلود شد و داخل ربات ارسال شد", names[:300], _now(), job_id))
        await _edit(progress_text(
            "✅ دانلود تمام شد و فایل ارسال شد.", 100))
    except Exception as exc:
        msg = str(exc).strip() or type(exc).__name__
        _update(db_path, job_id, "failed", msg)
        try:
            await client.send_message(user_id, f"❌ دانلود ناموفق بود: {msg[:400]}")
        except Exception:
            pass
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return True


async def downloader_loop(db_path, client, poll_seconds=3):
    ensure_download_columns(db_path)
    while True:
        try:
            handled = await process_one(db_path, client)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # never let the loop die
            print(f"⚠️ [downloader] {type(exc).__name__}: {exc}")
            handled = False
        if not handled:
            await asyncio.sleep(poll_seconds)
