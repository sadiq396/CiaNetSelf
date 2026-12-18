import asyncio, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cianet import music
assert len(music.truncate_caption("x"*5000))<=200
class F: mime_type="audio/mpeg"; name="a.mp3"; duration=240; title="T"*2000; performer="P"; size=1000; ext=".mp3"
class M:
    voice=None; file=F(); document=None; audio=object(); media=object(); message="hi"
    def __init__(s): s.document=object()
class C:
    calls=0
    def iter_messages(self, ch, limit=40, filter=None):
        C.calls+=1
        async def gen():
            yield M()
        return gen()
async def main():
    msg,t,d,ch=await music.random_channel_song_ref(C(), channels=["LRAPFARSI"])
    assert d==240 and len(t)<=120
    n=C.calls
    await music.random_channel_song_ref(C(), channels=["LRAPFARSI"])
    assert C.calls>n, "v1.4: fresh random sampling each time (no candidate cache)"
    # help buttons exist both surfaces
    root=pathlib.Path(__file__).resolve().parents[1]
    assert "راهنما" in (root/"cianet/bots/helper.py").read_text()
    assert "'help', 'راهنما'" in (root/"web_static/miniapp/app.js").read_text()
    src=(root/"cianet/bots/self.py").read_text()
    assert "random_channel_song_ref" in src and "truncate_caption" in src
    print("PASS music fast")
asyncio.run(main())
