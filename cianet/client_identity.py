# -*- coding: utf-8 -*-
"""Realistic Telethon device identity for self (user) sessions.

Telegram decides the unofficial-client warning; this only stops the
session looking like a bare library default (no device model). It does
not fake an official api_id and cannot guarantee the warning clears.
Existing sessions keep their old identity until re-login.
"""
import os


def self_client_kwargs():
    return {
        "device_model": os.environ.get(
            "CIANET_DEVICE_MODEL", "POCO C65"),
        "system_version": os.environ.get(
            "CIANET_SYSTEM_VERSION", "Android 14"),
        "app_version": os.environ.get(
            "CIANET_APP_VERSION", "1.5"),
        "lang_code": os.environ.get("CIANET_LANG_CODE", "fa"),
        "system_lang_code": os.environ.get(
            "CIANET_SYSTEM_LANG_CODE", "fa"),
    }
