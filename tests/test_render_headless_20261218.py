"""Render headless startup: no interactive prompt, $PORT panel, one process."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CORE = (ROOT / "cianet" / "core.py").read_text(encoding="utf-8")
PANEL = (ROOT / "web_panel.py").read_text(encoding="utf-8")
ENTRY = (ROOT / "entrypoint.sh").read_text(encoding="utf-8")


def test_headless_detection():
    assert "def _headless_saas_mode()" in CORE
    assert "sys.stdin.isatty()" in CORE
    assert '"RENDER"' in CORE and '"CIANET_HEADLESS"' in CORE


def test_no_prompt_headless():
    # empty config: add_account only when interactive
    assert "or _headless_saas_mode():" in CORE
    # no-arg headless goes straight to all accounts (bots from env)
    assert "await _run_all_accounts(cfg)\n        return\n\n    tags = list(cfg.keys())" in CORE


def test_panel_binds_port_env():
    assert 'os.environ.get("PORT", "")' in CORE
    assert '"0.0.0.0" if _port_env else "127.0.0.1"' in CORE  # Windows unchanged
    assert "_embed_web_panel(host=panel_host, port=panel_port)" in CORE


def test_entrypoint_single_process_all():
    assert "exec python main.py all" in ENTRY
    assert "uvicorn web_panel:app" not in ENTRY  # no duplicate panel process
    assert "CIANET_HEADLESS=1" in ENTRY


def test_health_and_root_head():
    assert '@app.api_route("/api/health", methods=["GET", "HEAD"])' in PANEL
    assert '@app.api_route("/", methods=["GET", "HEAD"])' in PANEL


def test_cancelled_panel_is_quiet():
    assert "except asyncio.CancelledError:" in CORE
