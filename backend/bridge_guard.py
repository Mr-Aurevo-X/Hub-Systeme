"""Keep the page on the methods the hub means to expose.

pywebview 5.4 lists for the page only the public methods of js_api (and of its public
attributes, walked recursively), but its dispatcher, webview.util.js_bridge_call, resolves
any dotted name the page sends with getattr. A private attribute or a dunder is reachable
that way too: ``systemclean.wincleaner._api_ps1.write_text`` would rewrite the PowerShell
script the elevated hub runs, and ``is_admin.__self__._window`` hands out the window. A
leading underscore hides a name from the list; it does not stop the call.

The hub runs as admin, so install() wraps the dispatcher: a name reaches the API only if
exposed_methods() lists it, that is, if pywebview itself would have offered it to the page.
"""

from __future__ import annotations

import inspect
import logging
from typing import Any, Callable

import webview.util

logger = logging.getLogger(__name__)

# Calls pywebview's own JS makes through the same channel; handled before any API lookup.
PYWEBVIEW_INTERNAL = frozenset({"pywebviewMoveWindow", "pywebviewEventHandler", "pywebviewAsyncCallback"})

_original: Callable[..., None] | None = None
_allowed: dict[int, frozenset[str]] = {}


def exposed_methods(api: Any) -> list[str]:
    """Dotted names pywebview offers to the page for this js_api (same walk as webview.util)."""
    seen: list[Any] = []
    names: list[str] = []

    def walk(obj: Any, base: str) -> None:
        if any(obj is s for s in seen):
            return
        seen.append(obj)
        for name in dir(obj):
            if name.startswith("_"):
                continue
            full = f"{base}.{name}" if base else name
            attr = getattr(obj, name)
            if inspect.ismethod(attr):
                names.append(full)
            elif inspect.isclass(attr) or (not callable(attr) and hasattr(attr, "__module__")):
                walk(attr, full)

    if api is not None:
        walk(api, "")
    return sorted(names)


def is_allowed(window: Any, func_name: Any) -> bool:
    if not isinstance(func_name, str):
        return False
    if func_name in PYWEBVIEW_INTERNAL:
        return True
    if func_name in (getattr(window, "_functions", None) or {}):
        return True
    key = id(window)
    allowed = _allowed.get(key)
    if allowed is None:
        allowed = frozenset(exposed_methods(getattr(window, "_js_api", None)))
        _allowed[key] = allowed
    return func_name in allowed


def guarded_js_bridge_call(window: Any, func_name: Any, param: Any, value_id: Any) -> None:
    if not is_allowed(window, func_name):
        logger.error("Refused page call to %r: not an exposed API method", func_name)
        return
    assert _original is not None
    _original(window, func_name, param, value_id)


def install() -> None:
    """Wrap pywebview's dispatcher. Call before webview.start(): the platform module
    (edgechromium) imports js_bridge_call by name when the GUI starts; modules already
    loaded are patched here too."""
    global _original
    import sys

    if _original is None:
        _original = webview.util.js_bridge_call
    webview.util.js_bridge_call = guarded_js_bridge_call
    for name, module in list(sys.modules.items()):
        if name.startswith("webview.platforms.") and getattr(module, "js_bridge_call", None) is _original:
            module.js_bridge_call = guarded_js_bridge_call
