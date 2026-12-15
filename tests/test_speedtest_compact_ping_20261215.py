import pathlib
R=pathlib.Path(__file__).resolve().parents[1]
app=(R/'web_static/miniapp/app.js').read_text()
css=(R/'web_static/miniapp/styles.css').read_text()
idx=(R/'web_static/miniapp/index.html').read_text()
# needle short, number below gauge (no negative overlap margin in compact block)
assert 'gauge-needle-shape' in app and 'gauge-hub' not in app
assert '.speed-num{position:absolute' in css
assert '.speed-gauge{position:relative;max-width:300px' in css
assert '.speed-go{width:96px;height:96px}' in css
# ping: warmup excluded, single chosen server, per-sample timeout,
# median of cleaned samples, spikes discarded, no summing attempts
assert "cfUrl('warm')" in app and 'SAMPLES = 15' in app and 'TIMEOUT = 2500' in app
assert 'median(low)' in app and 'mn * 3' in app
assert 'bytes=0&r=' in app
assert '?v=85' in idx
print('speedtest compact ping PASS')
