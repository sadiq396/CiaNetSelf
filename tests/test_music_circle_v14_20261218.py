"""v1.4 items 7/8/9/11 (2026-12-18): fast YouTube music + MB progress,
truly-random channel suggestion from whole history, ffmpeg circle fix.

Offline: fake yt-dlp + fake Telethon client, no network.
"""
import ast
import asyncio
import os
import pathlib
import random
import shutil
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault(
    "CIANET_MUSIC_CACHE_DIR",
    tempfile.mkdtemp(prefix="cianet_music_test_cache_"))
from cianet import music
from cianet.music import (
    MUSIC_CHANNELS, MusicError, cleanup_file, clear_music_cache,
    format_download_detail, format_mb, progress_bar_text,
    random_channel_song_ref, search_youtube_audio,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
assert MUSIC_CHANNELS == (
    "LRAPFARSI", "XDFGHJHVB", "RIMIX_KHVDAM", "tv_rapestayl", "AkRemixx")

# --------------------------------------------------------------- fake yt-dlp
class FakeYoutubeDL:
    calls = 0
    captured = {}
    mode = "ok"  # ok | slow

    def __init__(self, opts):
        FakeYoutubeDL.captured = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, target, download=True):
        FakeYoutubeDL.calls += 1
        hook = self.opts["progress_hooks"][0]
        if self.mode == "slow":
            time.sleep(1.0)
            hook({"status": "downloading", "downloaded_bytes": 1,
                  "total_bytes": 10})  # abort hook must raise here
            raise AssertionError("abort hook did not raise")
        total = 4 * 1048576
        hook({"status": "downloading", "downloaded_bytes": 1048576,
              "total_bytes": total})
        hook({"status": "downloading", "downloaded_bytes": 2 * 1048576,
              "total_bytes": total})
        out_dir = os.path.dirname(self.opts["outtmpl"])
        path = os.path.join(out_dir, "Fast-Song-abc.m4a")
        with open(path, "wb") as fh:
            fh.write(b"fake-audio" * 10)
        hook({"status": "finished", "downloaded_bytes": total,
              "total_bytes": total})
        return {"entries": [{
            "title": "Fast Song", "duration": 200,
            "requested_downloads": [{"filepath": path}]}]}


def install_fake_ytdlp(mode="ok"):
    FakeYoutubeDL.mode = mode
    FakeYoutubeDL.calls = 0
    mod = types.ModuleType("yt_dlp")
    mod.YoutubeDL = FakeYoutubeDL
    old = sys.modules.get("yt_dlp", "missing")
    sys.modules["yt_dlp"] = mod
    return old


def restore_ytdlp(old):
    if old == "missing":
        sys.modules.pop("yt_dlp", None)
    else:
        sys.modules["yt_dlp"] = old


# ------------------------------------------------------------ fake Telethon
def make_song(mid, duration=240):
    msg = types.SimpleNamespace()
    msg.id = mid
    msg.voice = None
    msg.audio = object()
    msg.document = types.SimpleNamespace(
        attributes=[], mime_type="audio/mpeg", size=1000)
    msg.file = types.SimpleNamespace(
        duration=duration, title=f"Song {mid}", performer="",
        mime_type="audio/mpeg", name=f"s{mid}.mp3", ext=".mp3", size=1000)
    msg.message = ""
    msg.media = object()
    return msg


class HistoryClient:
    """Channel with max_id=100000; a real song every 10 ids in history,
    but the RECENT posts are all short teasers (recent-40 scan must fail,
    whole-history sampling must succeed)."""

    max_id = 100000

    def __init__(self):
        self.requested_ids = []
        self.offsets = []

    def iter_messages(self, channel, limit=40, filter=None, offset_id=None):
        if offset_id is None:
            if limit == 1:
                msgs = [make_song(self.max_id)]
            else:  # recent posts: only short teasers
                msgs = [make_song(self.max_id - i, duration=30)
                        for i in range(limit or 40)]
        else:
            self.offsets.append(offset_id)
            start = offset_id - (offset_id % 10)
            msgs = [make_song(i) for i in range(start, 0, -10)][:limit or 12]

        async def gen():
            for m in msgs:
                yield m
        return gen()

    async def get_messages(self, channel, ids=None):
        self.requested_ids.extend(ids or [])
        return [make_song(i) if i % 10 == 0 else None for i in (ids or [])]


class OffsetOnlyClient(HistoryClient):
    get_messages = None  # forces random-offset window sampling


async def main():
    # ---- 8) MB progress formatting: bar + English-digit MB
    assert format_mb(1048576) == "1.0 MB"
    assert format_download_detail(1048576, 4 * 1048576) == "1.0 MB / 4.0 MB"
    bar = progress_bar_text(50, 1048576, 2 * 1048576)
    assert bar.startswith("▰▰▰▰▰▱▱▱▱▱ 50%"), bar
    assert "1.0 MB / 2.0 MB" in bar, bar
    assert progress_bar_text(100).startswith("▰" * 10 + " 100%")

    # ---- 7+8) YouTube: small format, fast flags, MB detail, cache
    clear_music_cache()
    old = install_fake_ytdlp()
    try:
        seen = []

        async def cb(pct, detail=""):
            seen.append((pct, detail))

        filepath, title, duration = await search_youtube_audio(
            "Fast Song Query", cb)
        assert (title, duration) == ("Fast Song", 200)
        opts = FakeYoutubeDL.captured
        assert "abr<=96" in opts["format"] and "ext=m4a" in opts["format"], opts
        assert "postprocessors" not in opts  # no re-encode
        assert opts["concurrent_fragment_downloads"] >= 8
        assert opts["http_chunk_size"] >= 1048576
        assert opts["socket_timeout"] <= 10 and opts["retries"] <= 1
        pcts = [p for p, _ in seen]
        assert pcts[0] == 0 and pcts[-1] == 100 and pcts == sorted(pcts), seen
        details = [d for _, d in seen]
        assert "1.0 MB / 4.0 MB" in details, details
        assert "2.0 MB / 4.0 MB" in details, details
        cleanup_file(filepath)

        # repeat query (different case) served from cache: no new download
        filepath2, title2, _ = await search_youtube_audio("fast song query", cb)
        assert title2 == "Fast Song" and os.path.isfile(filepath2)
        assert FakeYoutubeDL.calls == 1, FakeYoutubeDL.calls
        cleanup_file(filepath2)

        # ---- 7) timeout: clear Persian error, no hang
        install_fake_ytdlp("slow")
        real_timeout = music._YT_TIMEOUT
        music._YT_TIMEOUT = 0.2
        try:
            started = time.monotonic()
            try:
                await search_youtube_audio("Slow Song Query", cb)
                raise AssertionError("expected MusicError on timeout")
            except MusicError as exc:
                assert "طول کشید" in str(exc), exc
            assert time.monotonic() - started < 0.9
        finally:
            music._YT_TIMEOUT = real_timeout
    finally:
        restore_ytdlp(old)
        clear_music_cache()

    # ---- 9) suggestion: random anywhere in whole history, >=3min, no repeat
    client = HistoryClient()
    picks = []
    for seed in range(12):
        msg, title, duration, channel = await random_channel_song_ref(
            client, channels=["LRAPFARSI"], rng=random.Random(100 + seed))
        assert duration >= 180 and channel == "LRAPFARSI"
        assert msg.id % 10 == 0, msg.id
        picks.append(msg.id)
    assert client.requested_ids, "message-id sampling was not used"
    assert min(client.requested_ids) < 50000, client.requested_ids[:5]
    assert min(picks) < 50000, picks  # old history, not just recent posts
    assert all(a != b for a, b in zip(picks, picks[1:])), picks

    # offset-window path (no get_messages): random offsets across history
    client2 = OffsetOnlyClient()
    msg, title, duration, channel = await random_channel_song_ref(
        client2, channels=["AkRemixx"], rng=random.Random(7))
    assert duration >= 180 and msg.id % 10 == 0
    assert client2.offsets and all(1 <= o <= 100000 for o in client2.offsets)

    # ---- 11) find_ffmpeg: env path wins; missing -> None (Persian error
    # is shown by the converter, checked in source below)
    self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
    tree = ast.parse(self_src)
    node = next(n for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name == "find_ffmpeg")
    ns = {"os": os, "shutil": shutil,
          "__file__": str(ROOT / "cianet/bots/self.py")}
    exec(compile(ast.Module(body=[node], type_ignores=[]),
                 "find_ffmpeg", "exec"), ns)
    find_ffmpeg = ns["find_ffmpeg"]
    with tempfile.TemporaryDirectory() as td:
        fake_exe = os.path.join(td, "ffmpeg.exe")
        open(fake_exe, "wb").write(b"x")
        os.environ["CIANET_FFMPEG"] = fake_exe
        try:
            assert find_ffmpeg() == fake_exe
        finally:
            del os.environ["CIANET_FFMPEG"]
    real_which = shutil.which
    shutil.which = lambda name: None
    try:
        assert find_ffmpeg() is None
    finally:
        shutil.which = real_which

    # converter + music handler wiring (source-level, Telethon not needed)
    assert self_src.count("find_ffmpeg()") >= 3
    assert "_FFMPEG_MISSING_FA" in self_src
    assert "اینستالر ویندوز" in self_src  # clear Persian missing-ffmpeg error
    assert r"crop=min(iw\\,ih)" in self_src  # escaped filter comma (film fix)
    assert "video_note=True" in self_src  # photo/film -> circle kept
    assert '"-preset", "veryfast"' in self_src
    assert "async def _progress(pct, detail=" in self_src  # MB detail shown
    assert "1.6" in self_src  # throttled progress edits

    # installer auto-installs ffmpeg (winget, else static zip), fail-soft
    installer = ROOT.parent / "install-windows.ps1"
    if installer.exists():
        ps = installer.read_text(encoding="utf-8")
        assert "winget install --id Gyan.FFmpeg" in ps
        assert "ffmpeg-release-essentials.zip" in ps
        assert "Join-Path $InstallDir 'ffmpeg'" in ps  # C:\cianet\ffmpeg
        assert "Expand-Archive $ffmpegZip $FfmpegDir" in ps
        assert "$env:CIANET_FFMPEG = $ffmpegExe" in ps
        assert "SetEnvironmentVariable('Path'" in ps  # PATH for session+user
        assert "WARNING: ffmpeg was not installed" in ps  # bot still starts

    clear_music_cache()
    print("PASS music/circle v1.4 (fast yt + MB progress + random history "
          "+ ffmpeg)")


if __name__ == "__main__":
    asyncio.run(main())
