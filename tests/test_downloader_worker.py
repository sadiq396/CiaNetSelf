import asyncio, os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cianet import miniapp_phase2 as mp2
from cianet.downloader_worker import process_one

class Msg:
    async def edit(self, text): self.text = text
class Client:
    def __init__(self): self.sent=[]; self.files=[]
    async def send_message(self, uid, text):
        self.sent.append((uid,text)); return Msg()
    async def send_file(self, uid, path, caption=None, supports_streaming=False):
        assert os.path.isfile(path)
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
