#!/bin/sh
# CiaNet Self 𝒗₁.₁ — run panel (FastAPI/Mini App) + selfbot in one container.
# Panel binds 0.0.0.0:$PORT here (behind your HTTPS reverse proxy / platform
# domain); on a bare VPS install it stays on 127.0.0.1 behind nginx.
set -e

mkdir -p "${SELFBOT_DATA_DIR:-/data}/sessions" \
         "${SELFBOT_DATA_DIR:-/data}/downloads" \
         "${SELFBOT_DATA_DIR:-/data}/tracker_media"

echo "🌐 CiaNet Self panel + Mini App on 0.0.0.0:${PORT:-8000}"
uvicorn web_panel:app --host 0.0.0.0 --port "${PORT:-8000}" &
PANEL_PID=$!

# If the panel dies, take the container down with it (platform restarts us).
trap 'kill "$PANEL_PID" 2>/dev/null || true' EXIT INT TERM

echo "🤖 CiaNet Self selfbot starting…"
exec python main.py
