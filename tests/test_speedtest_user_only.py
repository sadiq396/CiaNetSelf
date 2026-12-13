import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
app=(ROOT/'web_static/miniapp/app.js').read_text()
# Mini App speed test kept: measures the user's own phone/connection
assert 'speed.cloudflare.com/__down' in app
assert 'speed.cloudflare.com/__up' in app
assert 'فقط سرعت اینترنت گوشی/اتصال خودت' in app
assert 'سرعت سرور نیست' in app
assert 'تا سرور CiaNet سنجیده' not in app
# own endpoints only as fallback payload/sink, client-side timing
assert app.count('/api/miniapp/speedtest/')>=3
assert 'performance.now()' in app
assert 'PAGES.speedTest' in app
# Bot panel/tools hub: no speed-test button; .تست سرعت only redirects
# to the Mini App and never measures the server.
helper=(ROOT/'cianet/bots/helper.py').read_text()
self_src=(ROOT/'cianet/bots/self.py').read_text()
api=(ROOT/'cianet/miniapp_api.py').read_text()
assert '"🚀 تست سرعت اینترنت", "🚀 Internet speed test"' not in helper
assert 'run_server_speed_test' not in helper
assert 'run_server_speed_test' not in self_src
assert 'def run_server_speed_test' not in api
assert 'اتصال سرور' not in helper and 'اتصال سرور' not in self_src
assert 'تست سرعت فقط در مینی‌اپ است' in helper
assert 'تست سرعت فقط در مینی‌اپ است' in self_src
panel=(ROOT/'web_panel.py').read_text()
assert '_get_client_ip(request)' in panel  # IP info = user
print('speedtest user-only PASS')
