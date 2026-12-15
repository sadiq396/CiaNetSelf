import asyncio, os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cianet import miniapp_phase2 as mp2
from cianet.downloader_worker import process_one

class Msg:
    def __init__(self): self.text=""; self.edits=[]
    async def edit(self, text): self.text = text; self.edits.append(text)
class Client:
    def __init__(self): self.sent=[]; self.files=[]; self.msgs=[]
    async def send_message(self, uid, text):
        self.sent.append((uid,text)); m=Msg(); m.text=text; self.msgs.append(m); return m
    async def send_file(self, uid, path, caption=None, supports_streaming=False,
                        progress_callback=None):
        assert os.path.isfile(path)
        if progress_callback: progress_callback(5, 10); progress_callback(10, 10)
        self.files.append((uid, os.path.basename(path), caption, supports_streaming))

def fake_download(url, out_dir, progress_callback=None, max_bytes=None):
    progress_callback(50); progress_callback(100)
    p=os.path.join(out_dir,"video.mp4")
    open(p,"wb").write(b"fake-video")
    return [p]

async def main():
    with tempfile.TemporaryDirectory() as td:
        db=os.path.join(td,"saas.db")
        r=mp2.download_request(db, 123, {"url":"https://youtu.be/abc"})
        assert r["status"]=="queued" and r["platform"]=="youtube", r
        c=Client()
        assert await process_one(db,c,download_fn=fake_download) is True
        assert c.files and c.files[0][0]==123 and c.files[0][3] is True, c.files
        row=sqlite3.connect(db).execute(
            "SELECT status,note,file_name FROM p2_downloads WHERE id=?",(r["id"],)).fetchone()
        assert row[0]=="done" and "ارسال شد" in row[1], row
        # live ▰▱ progress: 0% start, download %, upload, 100% finish
        edits = c.msgs[0].edits
        assert "▱▱▱▱▱▱▱▱▱▱ 0%" in c.sent[0][1], c.sent
        assert any("▰▰▰▰▰▱▱▱▱▱ 50%" in e for e in edits), edits
        assert any("در حال ارسال فایل" in e for e in edits), edits
        assert "▰▰▰▰▰▰▰▰▰▰ 100%" in edits[-1], edits
        # failure path notifies and marks failed
        r2=mp2.download_request(db, 123, {"url":"https://www.tiktok.com/@x/video/1"})
        def boom(*a,**k): raise RuntimeError("yt-dlp نصب نیست")
        assert await process_one(db,c,download_fn=boom) is True
        row=sqlite3.connect(db).execute(
            "SELECT status,note FROM p2_downloads WHERE id=?",(r2["id"],)).fetchone()
        assert row[0]=="failed" and "yt-dlp" in row[1], row
        assert any("ناموفق" in t for _,t in c.sent)
        assert await process_one(db,c,download_fn=fake_download) is False
    print("PASS downloader worker delivery")

if __name__=="__main__":
    asyncio.run(main())
