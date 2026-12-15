import pathlib
root=pathlib.Path(__file__).resolve().parents[1]
js=(root/"web_static/miniapp/app.js").read_text()
css=(root/"web_static/miniapp/styles.css").read_text()
assert "max-width:185px" in css and ".speed-go{width:72px" in css
assert "gaugeReset" in js and "rotate(-45 100 100)" in js
assert "candidates" in js and "no-cors" in js and "generate_204" in js
assert "Promise.race([Promise.all(jobs), deadline])" in js
assert "?v=87" in (root/"web_static/miniapp/index.html").read_text()
print("pass")
