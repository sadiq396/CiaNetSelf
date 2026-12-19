# -*- coding: utf-8 -*-
"""Per-mode Telegram api_id/api_hash from server .env only (ᵛ¹ˑ⁶).

Unofficial mode uses the owner's edited-app credentials:
  API_ID_UNOFFICIAL / API_HASH_UNOFFICIAL
Official mode uses the original credentials:
  API_ID_OFFICIAL / API_HASH_OFFICIAL
Both fall back to the existing API_ID / API_HASH (or CIANET_*) when the
per-mode pair is not set, so old installs keep working unchanged.
No credential value is ever hardcoded in source/GitHub/ZIP.
"""
import os

_MODES = ("official", "unofficial")

def _pair(id_names, hash_names):
    api_id = next((os.environ.get(n, "").strip() for n in id_names
                   if os.environ.get(n, "").strip()), "")
    api_hash = next((os.environ.get(n, "").strip() for n in hash_names
                     if os.environ.get(n, "").strip()), "")
    if api_id and api_hash:
        try:
            return int(api_id), api_hash
        except ValueError:
            return None
    return None

def env_credentials(mode=None):
    """(api_id, api_hash) from env for mode, else base env, else None."""
    mode = str(mode or "").strip().lower()
    if mode in _MODES:
        got = _pair((f"API_ID_{mode.upper()}", f"CIANET_API_ID_{mode.upper()}"),
                    (f"API_HASH_{mode.upper()}", f"CIANET_API_HASH_{mode.upper()}"))
        if got:
            return got
    return _pair(("CIANET_API_ID", "API_ID"), ("CIANET_API_HASH", "API_HASH"))

def mode_credentials(mode, fallback=None):
    """Per-mode env credentials, else fallback (config) tuple, else None."""
    got = env_credentials(mode)
    if got:
        return got
    if fallback and fallback[0] and fallback[1]:
        return int(fallback[0]), str(fallback[1])
    return None

def session_tag_for(tag, mode):
    """Separate session file per mode; unofficial keeps the historic
    tag so existing sessions are never orphaned."""
    tag = str(tag)
    if str(mode or "").strip().lower() == "official" and not tag.endswith("_official"):
        return tag + "_official"
    return tag
