import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
self_py = (ROOT / "cianet/bots/self.py").read_text()
helper = (ROOT / "cianet/bots/helper.py").read_text()
app = (ROOT / "web_static/miniapp/app.js").read_text()
help_data = (ROOT / "web_static/miniapp/help_data.js").read_text()

# copy TypeError regression: progress callback must be static
assert "@staticmethod\n    def _media_progress_callback" in self_py
# notices via helper by default
assert "via_helper=True, owner_id=None" in self_py
# no success phrase anywhere in self
assert "لینک خروجی چت ساخته شد" not in self_py
# export live-history fallback
assert "iter_messages" in self_py and "خواندن تاریخچه خروجی چت" in self_py
# panel inline: card file not deleted before answer
assert "builder.photo آپلود را تا" in helper
assert "inline fallback" in helper
# converters accept video
assert "_is_video" in self_py and "video_note=True" in self_py
# music commands + surfaces
assert "_handle_music_cmd" in self_py and "پیشنهاد آهنگ" in self_py
assert "hp:music" in helper and '"music":' in helper
assert "PAGES.music" in app
assert "music_search" in help_data and '"total": 108' in help_data
print("ok list 20261217 night")
