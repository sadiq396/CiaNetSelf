import pathlib, math
root=pathlib.Path(__file__).resolve().parents[1]
js=(root/"web_static/miniapp/app.js").read_text()
css=(root/"web_static/miniapp/styles.css").read_text()
seg=js.split("PAGES.speedTest")[1].split("PAGES.ipTest")[0]
# wide long button, no circular GO
assert 'class="speed-start"' in seg and "شروع تست اینترنت" in seg
assert "speed-go" not in seg and ">GO<" not in seg
assert ".speed-start{display:block;width:100%" in css
# premium top metric cards ping/down/up + jitter, active highlight
for i in ("spCardPing","spCardDown","spCardUp","spPing","spDown","spUp","spJitter"):
    assert i in seg, i
assert ".speed-metrics{display:grid;grid-template-columns:repeat(3,1fr)" in css
assert "el.classList.toggle('active'" in seg
# no centre dot / no arc tip dot; needle+arc+number one state
assert 'id="spTip"' not in seg and "gauge-tip" not in seg
assert "(-45 + gCur.frac * 270)" in seg
assert "fracToValue(gCur.frac)" in seg and "gauge-hub" not in seg
assert "url(#spArcGrad)" in css and "spGlow" in seg
# tip position math: frac 0 -> (42,158); frac 1 -> (158,158)
for frac,(x,y) in [(0,(42,158)),(1,(158,158))]:
    a=math.radians(135+frac*270)
    assert abs(100+82*math.cos(a)-x)<0.05 and abs(100+82*math.sin(a)-y)<0.05
# number/unit/phase separated, no overlap positions
assert ".speed-num{position:absolute" in css and "bottom:19%" in css
assert ".speed-unit{position:absolute" in css and "bottom:10.5%" in css
assert seg.index('id="spUnit"') < seg.index('speed-phase-wrap') < seg.index('id="spPhase"')
# measurement unchanged: warmup, median ping, parallel streams, completed chunks
assert "SAMPLES = 15" in seg and "median(low)" in seg
assert "STREAMS = 4" in seg and "STREAMS = 3" in seg and "completed += size" in seg
assert "?v=91" in (root/"web_static/miniapp/index.html").read_text()
print("ok")
