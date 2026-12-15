"""The page reaches only the API methods it is meant to call.

pywebview offers the page every public method of js_api and walks its public attributes;
its dispatcher also resolves private names and dunders. The hub runs as admin, so a Path,
the window or a wiring method within reach of the page would be a way in.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import webview.util  # noqa: E402

import bridge_guard  # noqa: E402
import window_chrome  # noqa: E402
from bridge import Api  # noqa: E402


# Names a hostile page could send by hand, past the list pywebview gives it.
FORGED = [
    "systemclean.wincleaner._api_ps1.write_text",
    "systemclean.wincleaner._root.joinpath",
    "is_admin.__self__._window",
    "get_app_version.__self__.get_app_version",
    "_confirm.issue",
    "_set_window",
    "_set_metrics_endpoint",
    "systemclean.wincleaner._set_window",
    "__class__",
    "__init__",
    "dashboard.__dict__",
    "systemclean.ACTIONS.count",
    "",
    "get_app_version.",
    "does_not_exist",
    "_x.y",
    "systemclean.wincleaner",
]


class ExposedApi(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Api()

    def test_page_sees_exactly_the_allowed_methods(self) -> None:
        # Both ways: no method the page sees is missing from the list, and every listed
        # name is still a method of the API (none left behind by a rename).
        self.assertEqual(bridge_guard.exposed_methods(self.api), sorted(bridge_guard.ALLOWED_METHODS))

    def test_allowed_names_have_only_public_parts(self) -> None:
        for name in bridge_guard.ALLOWED_METHODS:
            self.assertTrue(all(p and not p.startswith("_") for p in name.split(".")), name)

    def test_public_attributes_are_methods_or_api_namespaces(self) -> None:
        # Mirrors the walk of webview.util.get_functions: no Path, window, client or
        # settings object may sit on a public attribute.
        namespaces = {type(getattr(self.api, n)) for n in ("dashboard", "systemclean", "ramcleaner",
                       "processhub", "uninstx", "sysinspect", "admin")}
        namespaces |= {type(getattr(self.api.admin, n)) for n in ("powerplan", "printqueue",
                        "restorepoint", "usersessions")}
        namespaces |= {type(self.api.systemclean.diskmap), type(self.api.systemclean.wincleaner)}
        seen: list[object] = []

        def walk(obj: object, base: str) -> None:
            if any(obj is s for s in seen):
                return
            seen.append(obj)
            for name in dir(obj):
                if name.startswith("_"):
                    continue
                attr = getattr(obj, name)
                full = f"{base}.{name}" if base else name
                if inspect.ismethod(attr):
                    continue
                if isinstance(attr, tuple) and all(isinstance(x, str) for x in attr):
                    continue  # ACTIONS: plain strings, not walked by pywebview
                self.assertIn(type(attr), namespaces, f"{full} is a {type(attr).__name__}")
                walk(attr, full)

        walk(self.api, "")


class BridgeGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        self.window = SimpleNamespace(_js_api=Api(), _functions={})
        patcher = mock.patch.object(bridge_guard, "_original",
                                    lambda w, name, p, i: self.calls.append(name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_forged_names_never_reach_the_api(self) -> None:
        with self.assertLogs("bridge_guard", level="ERROR") as logs:
            for name in FORGED + [None, 42]:
                bridge_guard.guarded_js_bridge_call(self.window, name, [], "1")
        self.assertEqual(len(logs.records), len(FORGED) + 2)
        self.assertEqual(self.calls, [])

    def test_every_allowed_method_stays_callable(self) -> None:
        names = sorted(bridge_guard.ALLOWED_METHODS) + sorted(bridge_guard.PYWEBVIEW_INTERNAL)
        for name in names:
            bridge_guard.guarded_js_bridge_call(self.window, name, [], "1")
        self.assertEqual(self.calls, names)

    def test_refusal_log_holds_nothing_from_the_page(self) -> None:
        with self.assertLogs("bridge_guard", level="ERROR") as logs:
            bridge_guard.guarded_js_bridge_call(self.window, "_secret.name", ["payload"], "1")
        self.assertNotIn("_secret", logs.output[0])
        self.assertNotIn("payload", logs.output[0])


class GuardInstalled(unittest.TestCase):
    def setUp(self) -> None:
        saved_util = webview.util.js_bridge_call
        saved_original = bridge_guard._original

        def restore() -> None:
            webview.util.js_bridge_call = saved_util
            bridge_guard._original = saved_original

        self.addCleanup(restore)

    def test_every_window_is_created_after_the_guard(self) -> None:
        # window_chrome.py is the shared HostHelpers copy: the Hub installs its own guard
        # right before each create_tool_window() call.
        root = Path(__file__).resolve().parent.parent
        for rel in ("host.py", "backend/tools/uninstx/service_src.py"):
            text = (root / rel).read_text(encoding="utf-8-sig")
            self.assertIn("bridge_guard.install()\n    create_tool_window(", text.replace("\r\n", "\n"), rel)

    def test_install_guards_the_dispatcher(self) -> None:
        bridge_guard.install()
        self.assertIs(webview.util.js_bridge_call, bridge_guard.guarded_js_bridge_call)

    def test_webview2_backend_calls_the_guarded_dispatcher(self) -> None:
        bridge_guard.install()
        try:
            import webview.platforms.edgechromium as edge
        except Exception as exc:  # noqa: BLE001  (WebView2/pythonnet not loadable here)
            self.skipTest(f"edgechromium not importable: {exc}")
        self.assertIs(edge.js_bridge_call, bridge_guard.guarded_js_bridge_call)


if __name__ == "__main__":
    unittest.main()
