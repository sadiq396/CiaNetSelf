"""Inline panel = byte-identical sadiq functions (user order 2026-12-18).

«نسخه sadiq بزار همون اپدیت بده»: sadiq is the base; v1.4 features are
reapplied around it, but the inline handler/query/click and the panel
card builder are not touched at all. Hashes below are the exact sadiq
function sources; any edit to them fails this test. Telethon stays
<1.45 (the sadiq generation): 1.45 builds style= buttons and breaks
the inline photo result live; colour/premium-icon wiring fail-softs.
"""
import ast, hashlib, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]

def fn_hash(path, name):
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines(True)
    tree = ast.parse("".join(lines))
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            s = min([d.lineno for d in n.decorator_list] + [n.lineno])
            return hashlib.sha256("".join(lines[s-1:n.end_lineno]).encode()).hexdigest()[:16]
    raise AssertionError(name)

EXPECTED = {
    ("cianet/bots/helper.py", "_h_inline"): "2796d8de7d31d004",
    ("cianet/bots/helper.py", "_panel_photo_result"): "fe4b93479689b588",
    ("cianet/bots/helper.py", "_build_panel_card"): "f9317c568f066776",
    ("cianet/bots/helper.py", "home_buttons"): "8a1b3a5641a88a14",
    ("cianet/bots/helper.py", "_own_buttons"): "e2c0fc162939d317",
    ("cianet/bots/self.py", "_send_help_panel"): "627b7b2ec727a389",
}
for (path, name), want in EXPECTED.items():
    got = fn_hash(path, name)
    assert got == want, f"{name} changed from sadiq: {got} != {want}"

req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
assert "telethon>=1.36.0,<1.45.0" in req
print("OK inline byte-identical to sadiq")
