# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X

"""Windows confirmation box for the serious actions of an app that runs as administrator.

The page asks its own question and gets a ConfirmGate token, but a program that drives the
page (script injected, remote debugging) could do both. This box belongs to the elevated
process: a program without administrator rights can neither click it nor answer it, and the
page only ever learns the answer.

``NativeConfirmGate`` is a ConfirmGate whose ``consume`` also asks this box for the actions
listed in ``describers``. The text is written here, from what the action will really use,
never from words sent by the page. Any doubt (no answer, no description, target changed while
the box was open, another box already open) is a refusal.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from security import ConfirmGate

MAX_ITEMS = 10
MAX_ITEM_CHARS = 160
# A second click meant for the box before this one must not answer it.
MIN_ANSWER_SECONDS = 0.5

_MB_YESNO = 0x4
_MB_ICONWARNING = 0x30
_MB_DEFBUTTON2 = 0x100  # "No" is the default: Enter refuses
_MB_TASKMODAL = 0x2000
_MB_SETFOREGROUND = 0x10000
_IDYES = 6

_box_lock = threading.Lock()


@dataclass(frozen=True)
class Request:
    """What the box says. ``key`` is not shown: it tells whether the target is still the same."""

    question: str
    items: tuple[str, ...] = ()
    key: Any = field(default=None)


Describer = Callable[[Any], "Request | None"]


def clean(value: Any, limit: int = MAX_ITEM_CHARS) -> str:
    """One readable line: no line break, control or text-direction character, middle cut."""
    text = "".join(
        "\N{REPLACEMENT CHARACTER}" if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs") else c
        for c in str(value)
    )
    if len(text) > limit:
        half = (limit - 7) // 2
        text = f"{text[:half]} [...] {text[-half:]}"
    return text


def box_text(request: Request, lang: str) -> str:
    lines = [request.question]
    if request.items:
        lines.append("")
        lines += [f"\N{BULLET} {clean(i)}" for i in request.items[:MAX_ITEMS]]
        more = len(request.items) - MAX_ITEMS
        if more > 0:
            lines.append(f"... and {more} more" if lang == "en" else f"... et {more} de plus")
    lines.append("")
    lines.append(
        "If you did not ask for this, choose No." if lang == "en"
        else "Si tu n'as rien demandé, choisis Non."
    )
    return "\n".join(lines)


def _message_box(owner: int, text: str, title: str) -> bool:
    if sys.platform != "win32":
        return False
    box = ctypes.WinDLL("user32", use_last_error=True).MessageBoxW
    box.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    box.restype = ctypes.c_int
    flags = _MB_YESNO | _MB_ICONWARNING | _MB_DEFBUTTON2 | _MB_SETFOREGROUND
    if not owner:
        flags |= _MB_TASKMODAL
    return box(owner or None, text, title, flags) == _IDYES


class NativeConfirmGate(ConfirmGate):
    def __init__(
        self,
        describers: Mapping[str, Describer],
        *,
        title: str,
        language: Callable[[], str],
        owner: Callable[[], int] = lambda: 0,
        ttl_seconds: float = 60.0,
    ) -> None:
        super().__init__(ttl_seconds)
        self._describers = dict(describers)
        self._title = title
        self._language = language
        self._owner = owner
        self._last = threading.local()

    def consume(self, token: str, action: str, payload: Any = None) -> bool:
        self._last.refused = False
        if not super().consume(token, action, payload):
            return False
        describe = self._describers.get(str(action or "").strip())
        return describe is None or self._ask(describe, payload)

    def refusal(self) -> str | None:
        """Text for the page when the user answered No to the last box of this thread."""
        if not getattr(self._last, "refused", False):
            return None
        return "Cancelled" if self._lang() == "en" else "Annulé"

    def _lang(self) -> str:
        try:
            return "en" if self._language() == "en" else "fr"
        except Exception:  # noqa: BLE001
            return "fr"

    def _ask(self, describe: Describer, payload: Any) -> bool:
        if not _box_lock.acquire(blocking=False):
            return False
        try:
            request = describe(payload)
            if request is None:  # this payload does nothing serious
                return True
            try:
                owner = int(self._owner() or 0)
            except Exception:  # noqa: BLE001
                owner = 0
            text = box_text(request, self._lang())
            while True:
                shown = time.monotonic()
                yes = _message_box(owner, text, self._title)
                if not yes:
                    self._last.refused = True
                    return False
                if time.monotonic() - shown >= MIN_ANSWER_SECONDS:
                    break
            return describe(payload) == request
        except Exception:  # noqa: BLE001
            return False
        finally:
            _box_lock.release()
