# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Suite-wide accent color and language, shared by the Mr-Aurevo-X apps."""
from __future__ import annotations

import os

import hub_update

DEFAULT_ACCENT = "#e03545"
ENV_ACCENT = "MRAUREVOX_ACCENT"
ENV_LANG = "MRAUREVOX_LANG"


def resolve_suite_accent(default: str = DEFAULT_ACCENT) -> str:
    env = (os.environ.get(ENV_ACCENT) or "").strip()
    if env.startswith("#") and len(env) in (4, 7):
        return env
    accent = str(hub_update.read_user_settings().get("accent") or "").strip()
    if accent.startswith("#") and len(accent) in (4, 7):
        return accent
    return default


def resolve_suite_language(default: str = "fr") -> str:
    env = (os.environ.get(ENV_LANG) or "").strip().lower()
    if env in ("fr", "en"):
        return env
    lang = str(hub_update.read_user_settings().get("language") or "").strip().lower()
    if lang in ("fr", "en"):
        return lang
    return default if default in ("fr", "en") else "fr"
