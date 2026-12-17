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
  monotonic. Callback errors never break a download.
* No ffmpeg post-processor: the best native audio format is kept as-is
  (m4a preferred), so this works on the weak Windows server too.
* Every download lands in its own ``cianet_music_*`` temp directory.
  On any failure/cancellation that directory is removed; on success the
  caller owns the file and should call :func:`cleanup_file` after sending.
"""
from __future__ import annotations

import asyncio
import inspect
import os
import random
import re
import shutil
import tempfile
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

import time as _time
_CAND_CACHE={}  # channel -> (ts, [(msg,dur,title,filename)])
_CAND_TTL=1800


class MusicError(RuntimeError):
    """User-facing music failure (message is safe to show in the bot)."""


class MusicNotFoundError(MusicError):
    """No suitable song was found (empty search / no long-enough audio)."""


# --------------------------------------------------------------------------
# Progress bridging (sync/async callback, thread-safe, monotonic, throttled)
# --------------------------------------------------------------------------

class _Progress:
    """Serialises percent updates onto the loop and flushes them on demand."""

    def __init__(self, callback: Optional[ProgressCallback]):
        self._cb = callback
        self._loop = asyncio.get_running_loop()
        self._lock = asyncio.Lock()
        self._last = -1.0
        self._pending = []
        self._last_ts=0.0

    async def emit(self, pct) -> None:
        if self._cb is None or pct is None:
            return
        try:
            value = max(0.0, min(100.0, float(pct)))
        except (TypeError, ValueError):
            return
        async with self._lock:
            # Monotonic + throttled: skip <1% steps, but always allow the
            # first update and the final 100.
            if value < self._last:
                return
            if self._last >= 0 and value - self._last < 1.0 and value < 100.0:
                return
            self._last = value
            try:
                result = self._cb(value)
                if inspect.isawaitable(result):
                    await result
            except Exception:
                pass  # a broken progress message must not kill the download

    def emit_threadsafe(self, pct) -> None:
        """Called from the yt-dlp worker thread; never blocks it."""
        if self._cb is None:
            return
        try:
            fut = asyncio.run_coroutine_threadsafe(self.emit(pct), self._loop)
        except RuntimeError:  # loop already closed
            return
        self._pending.append(fut)

    def emit_nowait(self, pct) -> None:
        """Called from Telethon's (sync) progress callback on the loop."""
        if self._cb is None:
            return
        self._pending.append(asyncio.ensure_future(self.emit(pct)))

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


def _download_youtube_sync(query, tmpdir, hook, max_bytes):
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
        # Native audio only, m4a first; no ffmpeg conversion needed.
        "format": (
            f"bestaudio[ext=m4a][abr<=128][filesize<{mb}M]/"
            f"bestaudio[abr<=128][filesize<{mb}M]/"
            f"bestaudio[ext=m4a][filesize<{mb}M]/bestaudio[filesize<{mb}M]/"
            f"worstaudio/worst"
        ),
        "max_filesize": int(max_bytes),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "socket_timeout": 15,
        "concurrent_fragment_downloads": 4,
        "skip_unavailable_fragments": True,
        "retries": 1,
        "fragment_retries": 1,
        "progress_hooks": [hook],
    }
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
    only after the file is safely on disk.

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

    def _hook(d):
        # Fires from the yt-dlp thread (pattern: phase2.download_media).
        if not isinstance(d, dict):
            return
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            if total:
                progress.emit_threadsafe(min(100.0, done * 100.0 / total))
        elif d.get("status") == "finished":
            progress.emit_threadsafe(100.0)

    tmpdir = tempfile.mkdtemp(prefix=_TEMP_PREFIXES[0])
    try:
        filepath, title, duration = await asyncio.wait_for(
            asyncio.to_thread(_download_youtube_sync, query, tmpdir, _hook, max_bytes),
            timeout=150)
    except asyncio.CancelledError:
        # The worker thread may still be writing; its files stay in this
        # private temp dir and are reaped with it best-effort.
        _discard_dir(tmpdir)
        raise
    except BaseException:
        _discard_dir(tmpdir)
        raise
    await progress.flush()
    await progress.emit(100)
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
    """Recent songs (>= min_duration) from one channel; [] on any failure."""
    _hit=_CAND_CACHE.get((id(client),str(channel)))
    if _hit and _time.monotonic()-_hit[0] < _CAND_TTL and _hit[1]:
        return list(_hit[1])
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
    if candidates:
        _CAND_CACHE[(id(client),str(channel))]=(_time.monotonic(), list(candidates))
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


async def _download_message(client, msg, dest, progress):
    """Download one message's media to ``dest``; returns the real path."""
    def _cb(current, total):
        if total:
            progress.emit_nowait(min(100.0, current * 100.0 / total))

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

    Channels (:data:`MUSIC_CHANNELS` unless ``channels`` is given) are
    tried in shuffled order; the first channel with suitable recent audio
    provides a shuffled candidate pool, and download failures fall through
    to the next candidate/channel. ``client`` is any Telethon client
    (userbot session) able to read those public channels.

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
    rng.shuffle(pool)
    max_bytes = int(max_mb or MAX_MB) * 1024 * 1024
    progress = _Progress(progress_cb)
    await progress.emit(0)

    tmpdir = tempfile.mkdtemp(prefix=_TEMP_PREFIXES[1])
    last_error = None
    try:
        for channel in pool:
            try:
                candidates = await asyncio.wait_for(
                    _collect_candidates(client, channel, scan_limit,
                                        int(min_duration), max_bytes),
                    timeout=20)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # private/renamed/flooded channel: skip
                last_error = exc
                continue
            if not candidates:
                continue
            rng.shuffle(candidates)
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
                await progress.flush()
                await progress.emit(100)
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
        min_duration=MIN_DURATION_SECONDS, scan_limit=40, max_mb=None, rng=None):
    """Fast path: return (message, title, duration, channel) WITHOUT
    downloading; caller re-sends msg.document/media (Telegram reuses the
    file, seconds instead of minutes on weak server). Channels scanned
    in parallel, candidates cached 30min."""
    if client is None or not callable(getattr(client, "iter_messages", None)):
        raise MusicError("اتصال تلگرام برای گرفتن آهنگ در دسترس نیست.")
    pool=[str(c).lstrip("@").strip() for c in (channels or MUSIC_CHANNELS) if str(c).strip()]
    rng=rng or random; rng.shuffle(pool)
    max_bytes=int(max_mb or MAX_MB)*1024*1024
    progress=_Progress(progress_cb); await progress.emit(10)
    async def _one(ch):
        try:
            return ch, await asyncio.wait_for(_collect_candidates(
                client,ch,scan_limit,int(min_duration),max_bytes),timeout=20)
        except Exception:
            return ch,[]
    results=await asyncio.gather(*[_one(c) for c in pool])
    await progress.emit(70)
    allc=[(ch,c) for ch,cs in results for c in cs]
    if not allc:
        raise MusicNotFoundError("فعلاً آهنگ مناسبی (حداقل ۳ دقیقه) در کانال‌ها پیدا نشد؛ کمی بعد دوباره امتحان کن.")
    ch,(msg,duration,title,filename)=rng.choice(allc)
    await progress.emit(100)
    return msg, truncate_caption(title,120), int(duration), ch
