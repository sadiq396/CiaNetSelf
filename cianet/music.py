"""Music helpers: YouTube audio search + random song from public channels.

Two entry points, both async and both reporting download progress as a
plain percent (``0``..``100``) through an optional callback that may be
sync or async::

    filepath, title, duration = await search_youtube_audio("نام آهنگ", cb)
    filepath, title, duration, channel = await random_channel_song(client, cb)

    try:
        ... send filepath ...
    finally:
        cleanup_file(filepath)      # removes the file and its temp dir

Design notes (mirrors cianet/downloader_worker.py + cianet/phase2.py):

* ``yt_dlp`` and Telethon are imported lazily / duck-typed, never at module
  import time, so importing this module works even where the optional
  yt-dlp package (requirements.txt, Phase 2) is not installed; the caller
  gets a clear Persian error instead of a crash.
* yt-dlp runs in a worker thread (``asyncio.to_thread``) exactly like the
  downloader worker; its progress hook fires from that thread and is
  bridged back onto the event loop, throttled to >=1% steps and kept
  monotonic, carrying real downloaded/total MB for the progress bar.
  Callback errors never break a download. A hard timeout aborts the
  download (the hook raises) with a clear Persian error -- no hang.
* No ffmpeg post-processor / re-encode: the smallest good native audio
  format is kept as-is (~96-128 kbps m4a preferred), parallel fragments
  + big HTTP chunks beat throttling, and a repeat query in the same
  process is served from the result cache instantly.
* ``.پیشنهاد آهنگ`` samples a random channel at a random point in its
  whole history (random message-id batch, then random-offset music
  windows) on every call -- never just the recent posts, never the
  same pick twice in a row when an alternative exists.
* Every download lands in its own ``cianet_music_*`` temp directory.
  On any failure/cancellation that directory is removed; on success the
  caller owns the file and should call :func:`cleanup_file` after sending.
"""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import os
import random
import re
import shutil
import tempfile
import threading
import time as _time
import urllib.parse
from pathlib import Path
from typing import Awaitable, Callable, Optional, Tuple, Union

__all__ = [
    "MUSIC_CHANNELS",
    "MIN_DURATION_SECONDS",
    "MusicError",
    "MusicNotFoundError",
    "search_youtube_audio",
    "random_channel_song",
    "random_channel_song_ref",
    "truncate_caption",
    "cleanup_file",
    "cleanup_paths",
    "format_mb",
    "format_download_detail",
    "progress_bar_text",
    "clear_music_cache",
]

#: Public remix/rap channels scanned by :func:`random_channel_song`
#: (usernames without "@", order is shuffled per call).
MUSIC_CHANNELS = (
    "LRAPFARSI",
    "XDFGHJHVB",
    "RIMIX_KHVDAM",
    "tv_rapestayl",
    "AkRemixx",
)

#: A "song" must be at least this long (skips previews/teasers/voice notes).
MIN_DURATION_SECONDS = 180

#: Size cap for one song; Telegram bots can only upload 50 MB anyway.
MAX_MB = int(os.environ.get("CIANET_MUSIC_MAX_MB", "50") or 50)

AUDIO_EXTS = {".mp3", ".m4a", ".ogg", ".opus", ".flac", ".wav", ".aac", ".webm"}

_TEMP_PREFIXES = ("cianet_music_yt_", "cianet_music_ch_")

ProgressCallback = Callable[[float], Union[None, Awaitable[None]]]

def truncate_caption(text, limit=200):
    """Telegram media caption cap is 1024; keep ours short (fix
    MediaCaptionTooLong from long channel post text as title)."""
    t=" ".join(str(text or "").split())
    return t if len(t)<=limit else t[:limit-1].rstrip()+"…"

# v1.4 (2026-12-18): no 30-min candidate cache any more -- .پیشنهاد آهنگ
# samples a random channel at a random point in its WHOLE history on every
# call (see _sample_channel_candidates). Only the channel's max message id
# is cached briefly, plus the last pick (to avoid an immediate repeat).
_MAXID_CACHE = {}  # (id(client), channel) -> (ts, max_id)
_MAXID_TTL = 600
_LAST_PICK = [None]  # (channel, msg_id-or-title) of the previous suggestion
_YT_CACHE = {}  # normalised query -> (ts, cached_path, title, duration)
_YT_CACHE_TTL = int(os.environ.get("CIANET_MUSIC_CACHE_TTL", "21600") or 21600)
_YT_TIMEOUT = int(os.environ.get("CIANET_MUSIC_YT_TIMEOUT", "90") or 90)


def format_mb(num_bytes):
    """``2.5 MB`` with English digits (``0.0 MB`` for unknown)."""
    try:
        return f"{float(num_bytes or 0) / 1048576:.1f} MB"
    except (TypeError, ValueError):
        return "0.0 MB"


def format_download_detail(downloaded_bytes, total_bytes):
    """``2.5 MB / 5.0 MB`` (or just downloaded when total is unknown)."""
    if not downloaded_bytes and not total_bytes:
        return ""
    if total_bytes:
        return f"{format_mb(downloaded_bytes)} / {format_mb(total_bytes)}"
    return format_mb(downloaded_bytes)


def progress_bar_text(pct, downloaded_bytes=None, total_bytes=None):
    """``▰▰▰▰▰▱▱▱▱▱ 50%`` + MB line -- same look as cianet.progress_bar."""
    try:
        value = max(0.0, min(100.0, float(pct)))
    except (TypeError, ValueError):
        value = 0.0
    filled = max(0, min(10, int(round(value / 10.0))))
    lines = ["▰" * filled + "▱" * (10 - filled) + f" {value:.0f}%"]
    detail = format_download_detail(downloaded_bytes, total_bytes)
    if detail:
        lines.append(detail)
    return "\n".join(lines)


class MusicError(RuntimeError):
    """User-facing music failure (message is safe to show in the bot)."""


class MusicNotFoundError(MusicError):
    """No suitable song was found (empty search / no long-enough audio)."""


# --------------------------------------------------------------------------
# Progress bridging (sync/async callback, thread-safe, monotonic, throttled)
# --------------------------------------------------------------------------

def _callback_wants_detail(callback):
    """True if ``callback(pct, detail)`` is accepted (2+ positional args).

    Keeps old one-argument callbacks (``percents.append``, ``cb(pct)``)
    working while the bot handler receives the MB detail line.
    """
    try:
        params = list(inspect.signature(callback).parameters.values())
    except (TypeError, ValueError):
        return False
    positional = [p for p in params if p.kind in (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params):
        return True
    return len(positional) >= 2


class _Progress:
    """Serialises percent updates onto the loop and flushes them on demand.

    The callback is called as ``cb(pct)`` or, when it accepts a second
    argument, ``cb(pct, "2.5 MB / 5.0 MB")`` with real downloaded/total
    bytes from the yt-dlp (or Telethon) progress hook.
    """

    def __init__(self, callback: Optional[ProgressCallback]):
        self._cb = callback
        self._wants_detail = bool(callback) and _callback_wants_detail(callback)
        self._loop = asyncio.get_running_loop()
        self._lock = asyncio.Lock()
        self._last = -1.0
        self._pending = []
        self._last_ts = 0.0
        self._downloaded = None
        self._total = None

    async def emit(self, pct, downloaded_bytes=None, total_bytes=None) -> None:
        if self._cb is None or pct is None:
            return
        try:
            value = max(0.0, min(100.0, float(pct)))
        except (TypeError, ValueError):
            return
        if downloaded_bytes is not None:
            self._downloaded = downloaded_bytes
        if total_bytes:
            self._total = total_bytes
        async with self._lock:
            # Monotonic + throttled: skip <1% steps, but always allow the
            # first update and the final 100.
            if value < self._last:
                return
            if self._last >= 0 and value - self._last < 1.0 and value < 100.0:
                return
            self._last = value
            self._last_ts = _time.monotonic()
            try:
                if self._wants_detail:
                    result = self._cb(value, format_download_detail(
                        self._downloaded, self._total))
                else:
                    result = self._cb(value)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                pass  # a broken progress message must not kill the download

    def emit_threadsafe(self, pct, downloaded_bytes=None, total_bytes=None):
        """Called from the yt-dlp worker thread; never blocks it."""
        if self._cb is None:
            return
        try:
            fut = asyncio.run_coroutine_threadsafe(
                self.emit(pct, downloaded_bytes, total_bytes), self._loop)
        except RuntimeError:  # loop already closed
            return
        self._pending.append(fut)

    def emit_nowait(self, pct, downloaded_bytes=None, total_bytes=None):
        """Called from Telethon's (sync) progress callback on the loop."""
        if self._cb is None:
            return
        self._pending.append(asyncio.ensure_future(
            self.emit(pct, downloaded_bytes, total_bytes)))

    async def flush(self) -> None:
        """Wait for every scheduled update so 100% lands before returning."""
        pending, self._pending = self._pending, []
        for item in pending:
            try:
                await asyncio.wrap_future(item) if not asyncio.isfuture(item) \
                    else await item
            except Exception:
                pass


# --------------------------------------------------------------------------
# Cleanup helpers
# --------------------------------------------------------------------------

def cleanup_file(filepath) -> bool:
    """Remove a downloaded song and, if it is ours, its temp directory.

    Only a parent directory named ``cianet_music_*`` (created by this
    module) is removed wholesale; for any other path just the file itself
    is deleted. Missing paths are fine. Returns True if something went.
    """
    if not filepath:
        return False
    path = Path(str(filepath))
    removed = False
    try:
        if path.is_dir():
            if path.name.startswith(_TEMP_PREFIXES):
                shutil.rmtree(path, ignore_errors=True)
                removed = not path.exists()
            return removed
        if path.exists() or path.is_symlink():
            path.unlink()
            removed = True
    except OSError:
        pass
    parent = path.parent
    if parent.name.startswith(_TEMP_PREFIXES) and parent.exists():
        shutil.rmtree(parent, ignore_errors=True)
        removed = removed or not parent.exists()
    return removed


def cleanup_paths(*paths) -> None:
    """Best-effort :func:`cleanup_file` for several paths."""
    for path in paths:
        try:
            cleanup_file(path)
        except Exception:
            pass


def _discard_dir(tmpdir) -> None:
    if tmpdir:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _remove_partial(path) -> None:
    """Delete one partial file only (never its temp dir: retries reuse it)."""
    try:
        if path and os.path.isfile(path):
            os.unlink(path)
    except OSError:
        pass


# --------------------------------------------------------------------------
# 1) YouTube audio search (yt-dlp, same options style as phase2.download_media)
# --------------------------------------------------------------------------

def _youtube_target(query: str) -> str:
    """A pasted http(s) link is used as-is; anything else is a YT search."""
    parsed = urllib.parse.urlparse(query)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        host = (parsed.hostname or "").lower()
        if host == "localhost" or host.endswith(".local"):
            raise MusicError("این لینک قابل دانلود نیست.")
        try:
            import ipaddress
            if ipaddress.ip_address(host).is_private:
                raise MusicError("این لینک قابل دانلود نیست.")
        except ValueError as exc:
            if "قابل دانلود" in str(exc):
                raise
        return query
    return f"ytsearch1:{query}"


def _yt_cache_dir():
    path = os.environ.get("CIANET_MUSIC_CACHE_DIR") or os.path.join(
        tempfile.gettempdir(), "cianet_music_cache")
    os.makedirs(path, exist_ok=True)
    return path


def clear_music_cache():
    """Drop cached YouTube results (files + index) and sampling state."""
    _YT_CACHE.clear()
    _MAXID_CACHE.clear()
    _LAST_PICK[0] = None
    try:
        shutil.rmtree(_yt_cache_dir(), ignore_errors=True)
    except Exception:
        pass


def _yt_cache_lookup(query, max_bytes):
    """(cached_path, title, duration) for a repeat query, else None."""
    hit = _YT_CACHE.get(query.casefold())
    if not hit:
        return None
    ts, path, title, duration = hit
    if _time.monotonic() - ts > _YT_CACHE_TTL or not os.path.isfile(path) \
            or not (0 < os.path.getsize(path) <= max_bytes):
        _YT_CACHE.pop(query.casefold(), None)
        return None
    return path, title, duration


def _yt_cache_store(query, filepath, title, duration):
    """Copy a finished download into the result cache (best effort)."""
    try:
        ext = os.path.splitext(filepath)[1].lower() or ".m4a"
        key = hashlib.sha256(query.casefold().encode("utf-8")).hexdigest()
        dest = os.path.join(_yt_cache_dir(), key + ext)
        tmp = dest + ".tmp"
        shutil.copyfile(filepath, tmp)
        os.replace(tmp, dest)
        _YT_CACHE[query.casefold()] = (_time.monotonic(), dest, title, duration)
        # Prune oldest cached files beyond ~40 songs so the weak server's
        # disk does not fill up.
        files = sorted(
            (os.path.join(_yt_cache_dir(), n)
             for n in os.listdir(_yt_cache_dir())),
            key=lambda p: os.path.getmtime(p) if os.path.isfile(p) else 0)
        for old in files[:-40]:
            _remove_partial(old)
    except Exception:
        pass


def _download_youtube_sync(query, tmpdir, hook, max_bytes, abort=None):
    """Blocking yt-dlp work; runs in a thread. Returns (path, title, secs)."""
    try:
        import yt_dlp
    except ImportError:
        raise MusicError(
            "جستجوی آهنگ در دسترس نیست: کتابخانه yt-dlp نصب نیست. "
            "روی سرور بزن: pip install yt-dlp")
    mb = max(1, int(max_bytes) // 1048576)
    opts = {
        "outtmpl": os.path.join(str(tmpdir), "%(title).80s-%(id)s.%(ext)s"),
        # Smallest good native audio, m4a first (Telegram plays it as a
        # proper audio file; webm/opus can arrive as a document), NO
        # ffmpeg post-processor / re-encode -- the file is sent as-is.
        # ~96-128 kbps => a 3-minute song is ~2-3 MB, so the bar reaches
        # 100 fast even on weak internet.
        "format": (
            f"bestaudio[ext=m4a][abr<=96][abr>=64][filesize<{mb}M]/"
            f"bestaudio[ext=m4a][abr<=128][filesize<{mb}M]/"
            f"bestaudio[abr<=96][filesize<{mb}M]/"
            f"bestaudio[abr<=128][filesize<{mb}M]/"
            f"bestaudio[ext=m4a][filesize<{mb}M]/bestaudio[filesize<{mb}M]/"
            f"worstaudio/worst"
        ),
        "max_filesize": int(max_bytes),
        "noplaylist": True,
        "playlist_items": "1",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "restrictfilenames": True,
        # Fail fast instead of hanging: short socket timeout, one retry.
        "socket_timeout": 10,
        "retries": 1,
        "extractor_retries": 1,
        "file_access_retries": 1,
        # Parallel fragments + big HTTP chunks beat YouTube throttling.
        "concurrent_fragment_downloads": 8,
        "http_chunk_size": 10485760,
        "skip_unavailable_fragments": True,
        "fragment_retries": 3,
        "progress_hooks": [hook],
    }
    if abort is not None and abort.is_set():
        raise MusicError("دانلود آهنگ متوقف شد؛ دوباره امتحان کن.")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(_youtube_target(query), download=True)
            entry = info
            if isinstance(info, dict) and info.get("entries") is not None:
                entries = [e for e in info["entries"] if e]
                if not entries:
                    raise MusicNotFoundError(
                        f"آهنگی برای «{query}» پیدا نشد؛ اسم را دقیق‌تر بفرست.")
                entry = entries[0]
            if not isinstance(entry, dict):
                raise MusicNotFoundError(
                    f"آهنگی برای «{query}» پیدا نشد؛ اسم را دقیق‌تر بفرست.")
            if entry.get("is_live"):
                raise MusicError("این نتیجه پخش زنده است و قابل دانلود نیست.")
            filepath = None
            for req in entry.get("requested_downloads") or []:
                if isinstance(req, dict) and req.get("filepath"):
                    filepath = req["filepath"]
                    break
            if not filepath:
                try:
                    filepath = ydl.prepare_filename(entry)
                except Exception:
                    filepath = None
    except MusicError:
        raise
    except Exception as exc:
        msg = str(exc).strip() or type(exc).__name__
        raise MusicError(f"خطا در دانلود آهنگ از یوتیوب: {msg[:300]}")

    if not filepath or not os.path.isfile(filepath):
        # Fallback (same idea as phase2): newest real file in the temp dir.
        files = [p for p in Path(str(tmpdir)).rglob("*")
                 if p.is_file() and p.suffix.lower()
                 not in (".part", ".ytdl", ".temp")]
        filepath = str(max(files, key=lambda p: p.stat().st_mtime)) \
            if files else None
    if not filepath or not os.path.isfile(filepath) \
            or os.path.getsize(filepath) == 0:
        raise MusicNotFoundError(
            "دانلود آهنگ انجام نشد؛ شاید حجمش از سقف مجاز بیشتر است "
            "یا نتیجه‌ای پیدا نشد. اسم دیگری امتحان کن.")
    if os.path.getsize(filepath) > int(max_bytes):
        raise MusicError(
            f"حجم آهنگ از سقف {mb} مگابایت بیشتر است؛ نسخه کوتاه‌تری بفرست.")
    title = truncate_caption(entry.get("title") or query, 120) or query
    try:
        duration = int(float(entry.get("duration") or 0))
    except (TypeError, ValueError):
        duration = 0
    return str(filepath), title, duration


async def search_youtube_audio(
        query: str,
        progress_cb: Optional[ProgressCallback] = None,
        *,
        max_mb: Optional[int] = None) -> Tuple[str, str, int]:
    """Search YouTube for ``query`` and download the top result's audio.

    ``progress_cb(percent)`` (sync or async, optional) receives monotonic
    percents in ``0..100``; it is called with ``0`` up front and ``100``
    only after the file is safely on disk. A callback accepting a second
    argument also gets the MB detail (``"2.5 MB / 5.0 MB"``) from the
    real yt-dlp progress hook. Repeat queries are served from an
    in-process result cache; a download exceeding the timeout
    (``CIANET_MUSIC_YT_TIMEOUT``, default 90s) is aborted with a clear
    Persian error instead of hanging.

    Returns ``(filepath, title, duration_seconds)``. The caller owns
    ``filepath`` (inside a fresh temp dir) and should pass it to
    :func:`cleanup_file` after sending. Raises :class:`MusicError`
    (Persian, user-facing) on any failure, leaving no temp files behind.
    """
    query = " ".join(str(query or "").split())[:200]
    if not query:
        raise MusicError("اسم آهنگ را بفرست؛ مثلاً: .آهنگ نام خواننده")
    max_bytes = int(max_mb or MAX_MB) * 1024 * 1024
    progress = _Progress(progress_cb)
    await progress.emit(0)

    # Repeat query in this process: serve the cached file instantly
    # (search + download are the slow parts; a copy is milliseconds).
    cached = _yt_cache_lookup(query, max_bytes)
    if cached is not None:
        cached_path, title, duration = cached
        tmpdir = tempfile.mkdtemp(prefix=_TEMP_PREFIXES[0])
        try:
            filepath = os.path.join(
                tmpdir, "song" + (os.path.splitext(cached_path)[1] or ".m4a"))
            await asyncio.to_thread(shutil.copyfile, cached_path, filepath)
        except BaseException:
            _discard_dir(tmpdir)
            raise
        size = os.path.getsize(filepath)
        await progress.emit(100, size, size)
        await progress.flush()
        return filepath, title, duration

    abort = threading.Event()

    def _hook(d):
        # Fires from the yt-dlp thread (pattern: phase2.download_media).
        if abort.is_set():
            # Raising inside the hook is how yt-dlp is stopped promptly
            # on timeout/cancel instead of downloading to the end.
            raise MusicError("دانلود آهنگ متوقف شد؛ دوباره امتحان کن.")
        if not isinstance(d, dict):
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        done = d.get("downloaded_bytes") or 0
        if d.get("status") == "downloading":
            if total:
                progress.emit_threadsafe(
                    min(100.0, done * 100.0 / total), done, total)
            elif done:
                # Unknown total: still report MB downloaded, bar stays.
                progress.emit_threadsafe(progress._last if progress._last > 0
                                         else 1.0, done, None)
        elif d.get("status") == "finished":
            progress.emit_threadsafe(100.0, done or total, total or done)

    tmpdir = tempfile.mkdtemp(prefix=_TEMP_PREFIXES[0])
    try:
        filepath, title, duration = await asyncio.wait_for(
            asyncio.to_thread(_download_youtube_sync, query, tmpdir, _hook,
                              max_bytes, abort),
            timeout=_YT_TIMEOUT)
    except asyncio.TimeoutError:
        abort.set()
        _discard_dir(tmpdir)
        raise MusicError(
            "دانلود آهنگ طول کشید و متوقف شد؛ اینترنت ضعیف است، "
            "کمی بعد دوباره امتحان کن.")
    except asyncio.CancelledError:
        abort.set()
        _discard_dir(tmpdir)
        raise
    except BaseException:
        _discard_dir(tmpdir)
        raise
    _yt_cache_store(query, filepath, title, duration)
    await progress.flush()
    size = os.path.getsize(filepath)
    await progress.emit(100, size, size)
    await progress.flush()
    return filepath, title, duration


# --------------------------------------------------------------------------
# 2) Random song from the public channels (Telethon, duck-typed)
# --------------------------------------------------------------------------

def _music_filter():
    """Telethon's music-only message filter, or None if unavailable."""
    try:
        from telethon.tl.types import InputMessagesFilterMusic
        return InputMessagesFilterMusic()
    except Exception:
        return None


def _audio_info(msg):
    """``(duration, title, filename, size)`` if ``msg`` is a song, else None.

    Duck-typed over Telethon's Message: ``msg.audio`` / ``msg.file`` /
    document attributes. Voice notes are rejected even though Telegram
    also stores them as audio documents.
    """
    if msg is None or getattr(msg, "voice", None):
        return None
    file = getattr(msg, "file", None)
    document = getattr(msg, "document", None) or getattr(msg, "audio", None)
    mime = str(getattr(file, "mime_type", "") or
               getattr(document, "mime_type", "") or "").lower()
    filename = str(getattr(file, "name", "") or "")
    ext = os.path.splitext(filename)[1].lower() or \
        str(getattr(file, "ext", "") or "").lower()

    duration = getattr(file, "duration", None)
    title = str(getattr(file, "title", "") or "").strip()
    performer = str(getattr(file, "performer", "") or "").strip()
    is_audio = bool(getattr(msg, "audio", None)) or mime.startswith("audio/") \
        or ext in AUDIO_EXTS
    for attr in getattr(document, "attributes", None) or []:
        if type(attr).__name__ == "DocumentAttributeAudio":
            if getattr(attr, "voice", False):
                return None
            is_audio = True
            if duration is None:
                duration = getattr(attr, "duration", None)
            title = title or str(getattr(attr, "title", "") or "").strip()
            performer = performer or \
                str(getattr(attr, "performer", "") or "").strip()
        elif getattr(attr, "file_name", None) and not filename:
            filename = str(attr.file_name)
            ext = os.path.splitext(filename)[1].lower()
            is_audio = is_audio or ext in AUDIO_EXTS
    if not is_audio:
        return None
    try:
        duration = int(float(duration)) if duration is not None else 0
    except (TypeError, ValueError):
        duration = 0
    if not title:
        stem = os.path.splitext(os.path.basename(filename))[0].strip()
        text = str(getattr(msg, "message", "") or
                   getattr(msg, "text", "") or "").strip()
        title = stem or (text.splitlines()[0][:80] if text else "") or "آهنگ"
    if performer and performer.lower() not in title.lower():
        title = f"{performer} - {title}"
    title = truncate_caption(title, 120)
    size = getattr(file, "size", None) or getattr(document, "size", None)
    try:
        size = int(size) if size else 0
    except (TypeError, ValueError):
        size = 0
    if not filename:
        filename = title + (ext if ext in AUDIO_EXTS else ".mp3")
    return duration, title, filename, size


def _safe_filename(filename: str, title: str) -> str:
    name = os.path.basename(str(filename or "").replace("\\", "/")).strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ")
    if not name:
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title).strip(". ") \
            or "song"
    stem, ext = os.path.splitext(name)
    if ext.lower() not in AUDIO_EXTS:
        ext = ".mp3"
    return (stem[:80].strip() or "song") + ext.lower()


async def _collect_candidates(client, channel, scan_limit, min_duration,
                              max_bytes):
    """Recent songs (>= min_duration) from one channel; [] on any failure.

    Fallback only (small/unknown-history channel): the normal path is
    :func:`_sample_channel_candidates`, which samples the whole history.
    No candidate caching -- every suggestion must be a fresh random pick.
    """
    kwargs = {"limit": scan_limit}
    msg_filter = _music_filter()
    if msg_filter is not None:
        kwargs["filter"] = msg_filter
    candidates = []
    seen_any = False
    try:
        try:
            iterator = client.iter_messages(channel, **kwargs)
        except TypeError:
            if "filter" not in kwargs:
                raise
            iterator = client.iter_messages(channel, limit=scan_limit)
        async for msg in iterator:
            seen_any = True
            info = _audio_info(msg)
            if info is None:
                continue
            duration, title, filename, size = info
            if duration < min_duration:
                continue
            if size and size > max_bytes:
                continue
            candidates.append((msg, duration, title, filename))
    except asyncio.CancelledError:
        raise
    except TypeError:
        if seen_any or "filter" not in kwargs:
            raise
        # A client that rejects the filter kwarg only once iterated.
        return await _collect_candidates_plain(
            client, channel, scan_limit, min_duration, max_bytes)
    return candidates


async def _collect_candidates_plain(client, channel, scan_limit,
                                    min_duration, max_bytes):
    candidates = []
    async for msg in client.iter_messages(channel, limit=scan_limit):
        info = _audio_info(msg)
        if info is None:
            continue
        duration, title, filename, size = info
        if duration >= min_duration and not (size and size > max_bytes):
            candidates.append((msg, duration, title, filename))
    return candidates


def _rng_shuffle(rng, seq):
    shuffle = getattr(rng, "shuffle", None)
    if callable(shuffle):
        shuffle(seq)
    return seq


def _rng_randint(rng, low, high):
    randint = getattr(rng, "randint", None)
    if callable(randint):
        return int(randint(low, high))
    return (low + high) // 2


def _candidate_key(channel, candidate):
    msg, _duration, title, _filename = candidate
    msg_id = getattr(msg, "id", None)
    return (str(channel), msg_id if msg_id is not None else title)


def _valid_candidate(msg, min_duration, max_bytes):
    info = _audio_info(msg)
    if info is None:
        return None
    duration, title, filename, size = info
    if duration < min_duration or (size and size > max_bytes):
        return None
    return (msg, duration, title, filename)


async def _channel_max_id(client, channel):
    """Newest message id in ``channel`` (cached 10 min), or None."""
    key = (id(client), str(channel))
    hit = _MAXID_CACHE.get(key)
    if hit and _time.monotonic() - hit[0] < _MAXID_TTL:
        return hit[1]
    max_id = None
    try:
        async for msg in client.iter_messages(channel, limit=1):
            msg_id = getattr(msg, "id", None)
            if msg_id:
                max_id = int(msg_id)
            break
    except Exception:
        max_id = None
    if max_id:
        _MAXID_CACHE[key] = (_time.monotonic(), max_id)
    return max_id


async def _sample_by_ids(client, channel, max_id, min_duration, max_bytes,
                         rng, batch=30):
    """One request: ``batch`` uniformly random message ids in the channel."""
    get_messages = getattr(client, "get_messages", None)
    if not callable(get_messages) or not max_id:
        return []
    ids = [_rng_randint(rng, 1, max_id) for _ in range(batch)]
    try:
        result = get_messages(channel, ids=ids)
        if inspect.isawaitable(result):
            result = await result
    except TypeError:
        return []  # duck-typed client without ids= support: use offsets
    except Exception:
        return []
    candidates, seen = [], set()
    for msg in result or []:
        if msg is None or getattr(msg, "id", None) in seen:
            continue
        seen.add(getattr(msg, "id", None))
        candidate = _valid_candidate(msg, min_duration, max_bytes)
        if candidate:
            candidates.append(candidate)
    return candidates


async def _sample_by_offset(client, channel, max_id, min_duration, max_bytes,
                            rng, windows=3, window_limit=12):
    """Parallel windows at random offsets across the whole history.

    ``iter_messages(offset_id=N, filter=music)`` returns music at/before
    message ``N``, so a uniform random ``N`` in ``[1, max_id]`` lands
    anywhere in the channel, not just in the recent posts.
    """
    async def _window():
        offset = _rng_randint(rng, 1, max_id)
        kwargs = {"limit": window_limit, "offset_id": offset}
        msg_filter = _music_filter()
        if msg_filter is not None:
            kwargs["filter"] = msg_filter
        found = []
        try:
            try:
                iterator = client.iter_messages(channel, **kwargs)
            except TypeError:
                kwargs.pop("filter", None)
                try:
                    iterator = client.iter_messages(channel, **kwargs)
                except TypeError:
                    return found  # no offset support: caller falls back
            async for msg in iterator:
                candidate = _valid_candidate(msg, min_duration, max_bytes)
                if candidate:
                    found.append(candidate)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        return found

    batches = await asyncio.gather(
        *[_window() for _ in range(windows)], return_exceptions=True)
    candidates, seen = [], set()
    for batch in batches:
        if isinstance(batch, BaseException):
            continue
        for candidate in batch:
            key = _candidate_key(channel, candidate)
            if key not in seen:
                seen.add(key)
                candidates.append(candidate)
    return candidates


async def _sample_channel_candidates(client, channel, scan_limit,
                                     min_duration, max_bytes, rng):
    """Random-history candidates from one channel (bounded, no hang).

    Random message-id batch first (uniform over the whole history, one
    request), then random-offset music windows, then -- only for a small
    or id-less channel -- the recent-posts scan.
    """
    max_id = await _channel_max_id(client, channel)
    if max_id and max_id > scan_limit:
        candidates = await _sample_by_ids(
            client, channel, max_id, min_duration, max_bytes, rng)
        if candidates:
            return candidates
        for _attempt in range(2):
            candidates = await _sample_by_offset(
                client, channel, max_id, min_duration, max_bytes, rng)
            if candidates:
                return candidates
        # Sparse channel: fall through to the recent scan as a last resort.
    return await _collect_candidates(
        client, channel, scan_limit, min_duration, max_bytes)


async def _pick_candidates(client, channels, scan_limit, min_duration,
                           max_bytes, rng, progress=None):
    """(channel, shuffled candidates) from a random channel, or (None, []).

    Channels are tried in shuffled order (so the channel itself is
    random), at most all of them, each sampling bounded by a timeout.
    The previous suggestion is moved to the end so it is not repeated
    when any alternative exists.
    """
    pool = [str(c).lstrip("@").strip() for c in channels if str(c).strip()]
    _rng_shuffle(rng, pool)
    last_error = None
    for channel in pool:
        try:
            candidates = await asyncio.wait_for(
                _sample_channel_candidates(
                    client, channel, scan_limit, min_duration, max_bytes, rng),
                # 5 channels x 10s worst case stays inside the handler's
                # 60s budget; normally the first channel answers in ~1s.
                timeout=10)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # private/renamed/flooded channel: skip
            last_error = exc
            continue
        if not candidates:
            continue
        _rng_shuffle(rng, candidates)
        if len(candidates) > 1 and _LAST_PICK[0] is not None:
            candidates.sort(
                key=lambda c: _candidate_key(channel, c) == _LAST_PICK[0])
        return channel, candidates
    if last_error is not None:
        raise MusicNotFoundError(
            "فعلاً آهنگ مناسبی (حداقل ۳ دقیقه) در کانال‌ها پیدا نشد؛ "
            f"کمی بعد دوباره امتحان کن. ({str(last_error)[:120]})")
    return None, []


async def _download_message(client, msg, dest, progress):
    """Download one message's media to ``dest``; returns the real path."""
    def _cb(current, total):
        if total:
            progress.emit_nowait(
                min(100.0, current * 100.0 / total), current, total)

    download = getattr(msg, "download_media", None)
    if callable(download):
        result = await download(file=dest, progress_callback=_cb)
    elif callable(getattr(client, "download_media", None)):
        result = await client.download_media(
            msg, file=dest, progress_callback=_cb)
    else:
        raise MusicError("دانلود از تلگرام در دسترس نیست.")
    path = str(result) if result else dest
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise MusicError("فایل آهنگ دانلود نشد؛ دوباره امتحان کن.")
    return path


async def random_channel_song(
        client,
        progress_cb: Optional[ProgressCallback] = None,
        *,
        channels=None,
        min_duration: int = MIN_DURATION_SECONDS,
        scan_limit: int = 40,
        max_mb: Optional[int] = None,
        rng=None) -> Tuple[str, str, int, str]:
    """Pick a random song (>= ``min_duration`` s) from the public channels.

    A random channel is sampled at a random point in its WHOLE history
    (random message-id batch / random-offset music windows -- not just
    the recent posts), the previous pick is avoided when possible, and
    download failures fall through to the next candidate. ``client`` is
    any Telethon client (userbot session) able to read those channels.

    ``progress_cb(percent)`` follows the same contract as
    :func:`search_youtube_audio`. Returns
    ``(filepath, title, duration_seconds, channel_username)``; the caller
    owns ``filepath`` and should :func:`cleanup_file` it after sending.
    Raises :class:`MusicNotFoundError` if no channel yields a song.
    """
    if client is None or not callable(getattr(client, "iter_messages", None)):
        raise MusicError("اتصال تلگرام برای گرفتن آهنگ در دسترس نیست.")
    pool = [str(c).lstrip("@").strip()
            for c in (channels or MUSIC_CHANNELS) if str(c).strip()]
    if not pool:
        raise MusicNotFoundError("کانالی برای آهنگ تصادفی تنظیم نشده است.")
    rng = rng or random
    max_bytes = int(max_mb or MAX_MB) * 1024 * 1024
    progress = _Progress(progress_cb)
    await progress.emit(0)

    tmpdir = tempfile.mkdtemp(prefix=_TEMP_PREFIXES[1])
    last_error = None
    try:
        channel, candidates = await _pick_candidates(
            client, pool, scan_limit, int(min_duration), max_bytes, rng)
        for msg, duration, title, filename in candidates[:5]:
            dest = os.path.join(tmpdir, _safe_filename(filename, title))
            try:
                filepath = await asyncio.wait_for(
                    _download_message(client, msg, dest, progress),
                    timeout=120)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = exc
                _remove_partial(dest)
                continue
            if os.path.getsize(filepath) > max_bytes:
                _remove_partial(filepath)
                last_error = MusicError("حجم آهنگ از سقف مجاز بیشتر بود.")
                continue
            _LAST_PICK[0] = _candidate_key(
                channel, (msg, duration, title, filename))
            await progress.flush()
            size = os.path.getsize(filepath)
            await progress.emit(100, size, size)
            await progress.flush()
            return filepath, title, int(duration), channel
        detail = f" ({str(last_error)[:120]})" if last_error else ""
        raise MusicNotFoundError(
            "فعلاً آهنگ مناسبی (حداقل ۳ دقیقه) در کانال‌ها پیدا نشد؛ "
            f"کمی بعد دوباره امتحان کن.{detail}")
    except BaseException:
        _discard_dir(tmpdir)
        raise


async def random_channel_song_ref(client, progress_cb=None, *, channels=None,
        min_duration=MIN_DURATION_SECONDS, scan_limit=40, max_mb=None,
        rng=None):
    """Fast path: return (message, title, duration, channel) WITHOUT
    downloading; the caller re-sends msg.document/media (Telegram reuses
    the file, seconds instead of minutes on the weak server).

    Every call is a fresh random pick: a random channel sampled at a
    random point in its whole history (see
    :func:`_sample_channel_candidates`), >= ``min_duration`` seconds,
    avoiding an immediate repeat of the previous suggestion.
    """
    if client is None or not callable(getattr(client, "iter_messages", None)):
        raise MusicError("اتصال تلگرام برای گرفتن آهنگ در دسترس نیست.")
    pool = [str(c).lstrip("@").strip()
            for c in (channels or MUSIC_CHANNELS) if str(c).strip()]
    if not pool:
        raise MusicNotFoundError("کانالی برای آهنگ تصادفی تنظیم نشده است.")
    rng = rng or random
    max_bytes = int(max_mb or MAX_MB) * 1024 * 1024
    progress = _Progress(progress_cb)
    await progress.emit(10)
    channel, candidates = await _pick_candidates(
        client, pool, scan_limit, int(min_duration), max_bytes, rng)
    if not candidates:
        raise MusicNotFoundError(
            "فعلاً آهنگ مناسبی (حداقل ۳ دقیقه) در کانال‌ها پیدا نشد؛ "
            "کمی بعد دوباره امتحان کن.")
    msg, duration, title, _filename = candidates[0]
    _LAST_PICK[0] = _candidate_key(channel, candidates[0])
    await progress.emit(100)
    await progress.flush()
    return msg, truncate_caption(title, 120), int(duration), channel
