import pathlib
R = pathlib.Path(__file__).resolve().parents[1]
js = (R / "web_static/miniapp/app.js").read_text()
css = (R / "web_static/miniapp/styles.css").read_text()
idx = (R / "web_static/miniapp/index.html").read_text()
seg = js.split("PAGES.speedTest")[1].split("PAGES.ipTest")[0]
up = seg.split("function uploadTest")[1].split("function setRunning")[0]

# root cause of upload 0.0: fixed 256KB chunks, completed-only counting
assert "CHUNK = 262144" not in up and "sent += CHUNK" not in up
# adaptive payload: small on weak net, grows on fast net; 3 streams
assert "STREAMS = 3" in up and "SIZES = [16384, 32768, 65536" in up
assert "1048576" in up and "sizeIdx[idx]++" in up and "sizeIdx[idx]--" in up
# real progress counted but capped at chunk size; warmup excluded;
# trimmed window mean -> never inflated by socket buffering
assert "xhr.upload.onprogress" in up and "Math.min(size, e.loaded" in up
assert "RAMP_MS = 1500" in up and "rampBytes" in up
assert "windows.length >= 6" in up
# only 2xx counts as completed; error -> own endpoint, tiny payload
assert "xhr.status >= 200 && xhr.status < 300" in up
assert "/api/miniapp/speedtest/upload" in up and "speed.cloudflare.com/__up" in up
assert "eff === 0" in up  # zero-bytes watchdog fallback
# live upload in card + gauge during upload phase; final keeps upload
assert "$('spUp').textContent" in up and "gauge(live)" in up
assert "gauge(up == null ? result.down : up)" in seg
assert "gaugeReset(); bar(1)" not in seg  # needle no longer reset to 0
assert "سنجیده نشد" in seg  # honest failure, never fake 0.0 summary
# premium segmented progress: ping/download/upload + percent + shine
for i in ("spSegPing", "spSegDown", "spSegUp", "spProgPct", "spProgStage"):
    assert i in seg, i
for cls in (".speed-segs{", ".speed-seg.seg-ping", ".speed-seg.seg-down",
            ".speed-seg.seg-up", "@keyframes spShine", ".speed-prog-meta{"):
    assert cls in css, cls
# no centre dot / hub / tip dot; needle ends before centre
assert "gauge-hub" not in seg and 'id="spTip"' not in seg
assert "84,100.4" in seg  # needle inner end at r=16 from centre
# standing spec kept
assert 'class="speed-start"' in seg and "شروع تست اینترنت" in seg
assert "تست دوباره" in seg and "speed-go" not in seg
assert "آماده تست" in seg and seg.index('id="spUnit"') < seg.index('id="spPhase"')
assert "?v=92" in idx and "?v=91" not in idx
print("speedtest upload+progress 20261217 PASS")
