"""Offline unit tests for cianet.music (fake yt-dlp + fake Telethon client).

No network: yt_dlp is replaced in sys.modules and the Telegram client is a
duck-typed fake, mirroring tests/test_downloader_worker.py style.
"""
import asyncio, os, random, sys, tempfile, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cianet import music
from cianet.music import (
    MUSIC_CHANNELS, MusicError, MusicNotFoundError,
    cleanup_file, cleanup_paths, random_channel_song, search_youtube_audio,
)

assert MUSIC_CHANNELS == (
    "LRAPFARSI", "XDFGHJHVB", "RIMIX_KHVDAM", "tv_rapestayl", "AkRemixx")


# ---------------------------------------------------------------- fake yt-dlp
class FakeYoutubeDL:
    captured = {}
    mode = "ok"  # ok | empty | boom

    def __init__(self, opts):
        FakeYoutubeDL.captured = opts
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, target, download=True):
        FakeYoutubeDL.captured["target"] = target
        assert download is True
        if self.mode == "boom":
            raise RuntimeError("network exploded")
        if self.mode == "empty":
            return {"entries": [None]}
        hook = self.opts["progress_hooks"][0]
        hook({"status": "downloading", "downloaded_bytes": 50,
              "total_bytes": 200})
        hook({"status": "downloading", "downloaded_bytes": 150,
              "total_bytes": 200})
        out_dir = os.path.dirname(self.opts["outtmpl"])
        path = os.path.join(out_dir, "Test-Song-abc123.m4a")
        with open(path, "wb") as fh:
            fh.write(b"fake-audio" * 10)
        hook({"status": "finished", "downloaded_bytes": 200,
              "total_bytes": 200})
        return {"entries": [{
            "title": "Test Song", "duration": 213.7,
            "requested_downloads": [{"filepath": path}]}]}


def install_fake_ytdlp(mode="ok"):
    FakeYoutubeDL.mode = mode
    FakeYoutubeDL.captured = {}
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


# ------------------------------------------------------------- fake Telethon
def make_msg(title, duration, *, voice=False, mime="audio/mpeg",
             name=None, fail=False):
    msg = types.SimpleNamespace()
    msg.voice = object() if voice else None
    msg.audio = object() if (not voice and mime.startswith("audio/")) else None
    msg.document = types.SimpleNamespace(attributes=[], mime_type=mime,
                                         size=1024)
    msg.file = types.SimpleNamespace(
        duration=duration, title=title, performer="", mime_type=mime,
        name=name or (title.replace(" ", "_") + ".mp3"), ext=".mp3",
        size=1024)
    msg.message = title

    async def download_media(file=None, progress_callback=None):
        if fail:
            # leave a partial behind; music must clean it before retrying
            with open(file, "wb") as fh:
                fh.write(b"partial")
            raise RuntimeError("download died")
        if progress_callback:
            progress_callback(50, 100)
            progress_callback(100, 100)
        with open(file, "wb") as fh:
            fh.write(b"fake-song" * 10)
        return file

    msg.download_media = download_media
    return msg


class FakeClient:
    """iter_messages over a {channel: [msgs]} dict; optionally filter-hostile."""

    def __init__(self, by_channel, reject_filter=False):
        self.by_channel = by_channel
        self.reject_filter = reject_filter
        self.seen = []

    def iter_messages(self, channel, limit=None, **kwargs):
        if self.reject_filter and "filter" in kwargs:
            raise TypeError("unexpected keyword 'filter'")
        self.seen.append(channel)
        msgs = list(self.by_channel.get(channel, []))[:limit]

        async def gen():
            for m in msgs:
                yield m
        return gen()


class IdentityRng:
    @staticmethod
    def shuffle(seq):
        return None


async def main():
    # ---- YouTube: happy path, async progress cb, monotonic 0..100
    old = install_fake_ytdlp()
    try:
        percents = []

        async def cb(pct):
            percents.append(pct)

        filepath, title, duration = await search_youtube_audio(
            "  تست   آهنگ ", cb)
        assert title == "Test Song" and duration == 213, (title, duration)
        assert os.path.isfile(filepath) and filepath.endswith(".m4a")
        assert FakeYoutubeDL.captured["target"] == "ytsearch1:تست آهنگ", \
            FakeYoutubeDL.captured
        assert "bestaudio" in FakeYoutubeDL.captured["format"]
        assert FakeYoutubeDL.captured["noplaylist"] is True
        assert percents[0] == 0 and percents[-1] == 100, percents
        assert percents == sorted(percents), percents
        assert 25.0 in percents and 75.0 in percents, percents
        tmpdir = os.path.dirname(filepath)
        assert cleanup_file(filepath) is True
        assert not os.path.exists(filepath) and not os.path.exists(tmpdir)
        assert cleanup_file(filepath) is False  # already gone: no raise

        # pasted link is used as-is, progress cb optional
        filepath, _, _ = await search_youtube_audio(
            "https://www.youtube.com/watch?v=abc123")
        assert FakeYoutubeDL.captured["target"].startswith("https://")
        cleanup_file(filepath)

        # empty search + yt-dlp failure: Persian MusicError, temp dir gone
        install_fake_ytdlp("empty")
        try:
            await search_youtube_audio("چیزی نیست", cb)
            raise AssertionError("expected MusicNotFoundError")
        except MusicNotFoundError:
            pass
        install_fake_ytdlp("boom")
        try:
            await search_youtube_audio("خراب", cb)
            raise AssertionError("expected MusicError")
        except MusicError as exc:
            assert "یوتیوب" in str(exc), exc
        out_dir = os.path.dirname(FakeYoutubeDL.captured["outtmpl"])
        assert not os.path.exists(out_dir), out_dir
    finally:
        restore_ytdlp(old)

    # empty query rejected before touching yt-dlp
    try:
        await search_youtube_audio("   ")
        raise AssertionError("expected MusicError")
    except MusicError:
        pass

    # yt-dlp not installed -> clear Persian error, no crash on import
    old = sys.modules.get("yt_dlp", "missing")
    sys.modules["yt_dlp"] = None  # makes `import yt_dlp` raise ImportError
    try:
        await search_youtube_audio("آهنگ")
        raise AssertionError("expected MusicError")
    except MusicError as exc:
        assert "yt-dlp نصب نیست" in str(exc), exc
    finally:
        restore_ytdlp(old)

    # ---- Random channel song: skips short/voice/non-audio, sync progress cb
    by_channel = {}
    for ch in MUSIC_CHANNELS:
        by_channel[ch] = [
            make_msg("Short Teaser", 60),                       # < 180s
            make_msg("Voice Note", 400, voice=True),            # voice
            make_msg("Photo Post", 400, mime="image/jpeg",
                     name="photo.jpg"),                         # not audio
            make_msg(f"Song {ch}", 240),                        # the song
        ]
    percents = []
    filepath, title, duration, channel = await random_channel_song(
        FakeClient(by_channel), percents.append, rng=random.Random(1))
    assert channel in MUSIC_CHANNELS, channel
    assert title == f"Song {channel}" and duration == 240, (title, duration)
    assert os.path.isfile(filepath)
    assert percents[0] == 0 and percents[-1] == 100, percents
    assert percents == sorted(percents), percents
    cleanup_file(filepath)
    assert not os.path.exists(filepath)

    # download failure falls through to the next candidate (same channel)
    by_channel = {MUSIC_CHANNELS[0]: [
        make_msg("Broken Song", 200, fail=True),
        make_msg("Good Song", 300),
    ]}
    filepath, title, duration, channel = await random_channel_song(
        FakeClient(by_channel), rng=IdentityRng(),
        channels=[MUSIC_CHANNELS[0]])
    assert (title, duration, channel) == ("Good Song", 300, MUSIC_CHANNELS[0])
    assert os.path.getsize(filepath) > 0
    cleanup_file(filepath)

    # client rejecting the Telethon music filter still works (plain scan)
    real_filter = music._music_filter
    music._music_filter = lambda: object()
    try:
        filepath, title, _, channel = await random_channel_song(
            FakeClient({MUSIC_CHANNELS[0]: [make_msg("Plain Song", 181)]},
                       reject_filter=True),
            rng=IdentityRng(), channels=[MUSIC_CHANNELS[0]])
        assert title == "Plain Song" and channel == MUSIC_CHANNELS[0]
        cleanup_file(filepath)
    finally:
        music._music_filter = real_filter

    # no long-enough audio anywhere -> MusicNotFoundError, never 100%
    percents = []
    try:
        await random_channel_song(
            FakeClient({ch: [make_msg("Short", 30)] for ch in MUSIC_CHANNELS}),
            percents.append, rng=random.Random(2))
        raise AssertionError("expected MusicNotFoundError")
    except MusicNotFoundError:
        pass
    assert 100 not in percents, percents

    # broken client rejected up front
    try:
        await random_channel_song(None)
        raise AssertionError("expected MusicError")
    except MusicError:
        pass

    # ---- cleanup helpers: plain files lose only themselves, dirs survive
    with tempfile.TemporaryDirectory() as td:
        plain = os.path.join(td, "keep-dir.txt")
        open(plain, "wb").write(b"x")
        cleanup_paths(plain, None, os.path.join(td, "missing.mp3"))
        assert not os.path.exists(plain) and os.path.isdir(td)
    print("PASS music youtube + random channel song")


if __name__ == "__main__":
    asyncio.run(main())
