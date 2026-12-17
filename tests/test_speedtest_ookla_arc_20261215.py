import pathlib, math
root=pathlib.Path(__file__).resolve().parents[1]
js=(root/"web_static/miniapp/app.js").read_text()
css=(root/"web_static/miniapp/styles.css").read_text()
assert "gauge-hub" not in js.split("PAGES.speedTest")[1].split("PAGES.ipTest")[0]
assert "gauge-needle-shape" in js and "SCALE = [0, 5, 10, 50, 100, 250, 500, 750, 1000]" in js
assert "requestAnimationFrame(gFrame)" in js
assert "fracToValue(gCur.frac)" in js  # number derived from arc state
assert "transition:none!important" in css
# simulate smoothing: arc frac and number converge together, monotonic, no lag gap
SCALE=[0,5,10,50,100,250,500,750,1000]
import math as m
def v2f(v):
    for i in range(1,len(SCALE)):
        if v<=SCALE[i]:
            lo,hi=SCALE[i-1],SCALE[i]
            t=(m.log1p(v)-m.log1p(lo))/(m.log1p(hi)-m.log1p(lo))
            return (i-1+t)/(len(SCALE)-1)
    return 1
def f2v(f):
    pos=max(0,min(1,f))*(len(SCALE)-1); i=min(len(SCALE)-2,int(pos)); t=pos-i
    return m.expm1(m.log1p(SCALE[i])+t*(m.log1p(SCALE[i+1])-m.log1p(SCALE[i])))
for v in [0,3.96,5,10,44,100,500,1000]:
    assert abs(f2v(v2f(v))-v)<0.01, v
cur=0.0; target=v2f(3.96)
for frame in range(120):
    cur+=(target-cur)*(1-m.exp(-16/110))
assert abs(f2v(cur)-3.96)<0.05
# measurement method
assert "SAMPLES = 15" in js and "warm" in js
assert "STREAMS = 4" in js and "RAMP_MS = 1500" in js
# upload: adaptive chunks + capped real progress, warmup excluded
# (completed-only 256KB chunks gave exactly 0.0 on weak uplinks)
up=js.split("function uploadTest")[1].split("function setRunning")[0]
assert "completed += size" in up and "Math.min(size, e.loaded" in up
assert "SIZES = [16384, 32768" in up and "RAMP_MS = 1500" in up
assert "cf-meta-city" in js
print("ok")
