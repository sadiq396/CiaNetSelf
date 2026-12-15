import pathlib, re
root=pathlib.Path(__file__).resolve().parents[1]
js=(root/'web_static/miniapp/app.js').read_text()
css=(root/'web_static/miniapp/styles.css').read_text()
# pill outside gauge, below unit
assert js.index('id="spUnit"') < js.index('</div>\' +\n      \'<div class="speed-phase-wrap">') < js.index('id="spPhase"')
assert '.speed-phase-wrap{display:flex' in css and 'margin:10px 0 2px' in css
# needle at 0 = rotate(-45), sweeps 270 clockwise to 1000
assert 'transform="rotate(-45 100 100)"' in js
assert "(-45 + gCur.frac * 270)" in js and "(45 + gCur.frac" not in js
assert "rotate(45 100 100)" not in js
# no auto sweep on load; ready reset
assert 'sweep(null)' not in js
# all states present
for t in ['آماده تست','پینگ','دانلود','آپلود','تمام','متوقف']:
    assert t in js, t
print('ok')
