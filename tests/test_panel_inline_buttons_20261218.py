"""Panel inline = sadiq base (2026-12-18 user order).

The retry/counting/direct-send layers this file used to lock in broke
the live inline panel; they are removed. The byte-identical sadiq
function hashes are locked in test_inline_same_chat_20261218.py.
"""
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
helper = (ROOT / "cianet/bots/helper.py").read_text(encoding="utf-8")
self_src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
assert "await results[0].click(target, hide_via=True)" in self_src
for banned in ("send_panel_direct", "_ensure_result_buttons",
               "_panel_caption_buttons", "_inline_result_button_count"):
    assert banned not in helper and banned not in self_src, banned
print("PASS panel inline sadiq base")
