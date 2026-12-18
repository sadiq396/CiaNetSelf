"""Regression: Telethon InlineResult buttons live on .message.reply_markup.

Old counter checked .result.send_message only -> always 0 -> never clicked
-> panel fell back to helper PV instead of same chat (live 2026-12-18).
"""
import ast
import pathlib
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
src = (ROOT / "cianet/bots/self.py").read_text(encoding="utf-8")
assert 'getattr(result, "message", None)' in src
assert "entity=_target_entity" in src
assert "results[0].click(_target_entity" in src

tree = ast.parse(src)
fn = None
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name == "_inline_result_button_count":
        fn = node
        break
assert fn is not None
fn.decorator_list = []
ns = {}
exec(compile(ast.Module([fn], []), "counter", "exec"), ns)
count = ns["_inline_result_button_count"]

markup = types.SimpleNamespace(rows=[
    types.SimpleNamespace(buttons=[object(), object()]),
    types.SimpleNamespace(buttons=[object()]),
])
# Real received shape: InlineResult.message = BotInlineMessage
result = types.SimpleNamespace(
    message=types.SimpleNamespace(reply_markup=markup))
assert count(result) == 3, count(result)
# Builder shape still works
built = types.SimpleNamespace(
    send_message=types.SimpleNamespace(reply_markup=markup))
assert count(built) == 3
# Buttonless stays 0 (never clicked)
assert count(types.SimpleNamespace(
    message=types.SimpleNamespace(reply_markup=None))) == 0
print("PASS inline same chat")
