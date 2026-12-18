#!/bin/sh
# CiaNet Self ᵛ¹ˑ⁴ — single process: bots + embedded Mini App panel.
# Render/Docker: panel binds 0.0.0.0:$PORT inside this same process
# (core.py _headless_saas_mode). Do NOT also start a separate uvicorn:
# two copies of the app OOM/restart-loop on a 512MB free instance, and
# `python main.py` without `all` used to hit the interactive
# Add Account / Choice prompt, exit, and restart forever — the bots
# (started only by _run_all_accounts) never came up, so /start was silent.
set -e

mkdir -p "${SELFBOT_DATA_DIR:-/data}/sessions" \
         "${SELFBOT_DATA_DIR:-/data}/downloads" \
         "${SELFBOT_DATA_DIR:-/data}/tracker_media"

export CIANET_HEADLESS=1
export CIANET_EMBED_PANEL=1
echo "🤖 CiaNet Self starting (headless, panel on 0.0.0.0:${PORT:-8000})…"
exec python main.py all
