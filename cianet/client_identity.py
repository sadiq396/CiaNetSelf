# -*- coding: utf-8 -*-
"""Plain Telethon identity for self (user) sessions (ᵛ¹ˑ⁶).

Owner explicitly wants Telegram's unofficial-client warning to appear
when the unofficial connection is active, like his sample screenshot.
So no realistic device masking: Telethon's own defaults are used and
Telegram itself decides whether/when it flags the account. No official
api_id is faked and the warning is not guaranteed either way.
Existing sessions keep their old identity until re-login.
"""


def self_client_kwargs():
    return {}
