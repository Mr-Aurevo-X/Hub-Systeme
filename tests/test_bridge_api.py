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

# Every method the page may call. A new one goes here on purpose, after review.
EXPECTED = [
    "admin.powerplan.generate_battery_report",
    "admin.powerplan.get_battery_info",
    "admin.powerplan.get_focus_assist_state",
    "admin.powerplan.list_plans",
    "admin.powerplan.open_battery_folder",
    "admin.powerplan.prepare_action",
    "admin.powerplan.set_focus_assist",
    "admin.powerplan.set_plan",
    "admin.printqueue.list_print_queue",
    "admin.printqueue.prepare_action",
    "admin.printqueue.purge_printer_jobs",
    "admin.restorepoint.create_restore_point",
    "admin.restorepoint.is_admin",
    "admin.restorepoint.list_restore_points",
    "admin.restorepoint.prepare_action",
    "admin.usersessions.is_admin",
    "admin.usersessions.list_sessions",
    "admin.usersessions.logoff_session",
    "admin.usersessions.prepare_action",
    "check_latest_release",
    "copy_crypto_address",
    "dashboard.get_blackbox",
    "dashboard.get_kpis",
    "dashboard.get_metrics_url",
    "dashboard.list_modules",
    "dashboard.open_blackbox",
    "get_about_local_paths",
    "get_app_version",
    "get_suite_accent",
    "get_suite_language",
    "get_suite_settings",
    "get_update_check_pref",
    "get_window_bounds",
    "is_admin",
    "list_crypto_donations",
    "module_catalog",
    "open_release_page",
    "open_support_url",
    "processhub.create_at_logon",
    "processhub.empty_working_set",
    "processhub.get_memory_totals",
    "processhub.get_suite_accent",
    "processhub.get_suite_language",
    "processhub.get_suite_settings",
    "processhub.kill_process",
    "processhub.list_processes",
    "processhub.list_services",
    "processhub.list_startup",
    "processhub.list_tasks",
    "processhub.open_path",
    "processhub.prepare_action",
    "processhub.prepare_create_at_logon",
    "processhub.prepare_empty_working_set",
    "processhub.prepare_kill",
    "processhub.prepare_service_action",
    "processhub.prepare_set_task_enabled",
    "processhub.prepare_toggle_startup_item",
    "processhub.service_action",
    "processhub.set_suite_language",
    "processhub.set_task_enabled",
    "processhub.toggle_startup_item",
    "ramcleaner.analyze",
    "ramcleaner.get_overview",
    "ramcleaner.kill_selected",
    "ramcleaner.prepare_action",
    "ramcleaner.prepare_kill",
    "ramcleaner.prepare_trim",
    "ramcleaner.trim_selected",
    "set_suite_language",
    "set_update_check_pref",
    "set_window_bounds",
    "set_window_title",
    "sysinspect.list_drivers",
    "sysinspect.recent_errors",
    "systemclean.clear_recent_files",
    "systemclean.delete_empty_folder",
    "systemclean.delete_large_file",
    "systemclean.diskmap.cancel_scan",
    "systemclean.diskmap.cancel_search",
    "systemclean.diskmap.compare_snapshot",
    "systemclean.diskmap.delete_empty_folder",
    "systemclean.diskmap.delete_large_file",
    "systemclean.diskmap.get_disk_info",
    "systemclean.diskmap.get_dup_progress",
    "systemclean.diskmap.get_empty_progress",
    "systemclean.diskmap.get_large_progress",
    "systemclean.diskmap.get_scan_progress",
    "systemclean.diskmap.get_scan_result",
    "systemclean.diskmap.get_search_progress",
    "systemclean.diskmap.get_suite_accent",
    "systemclean.diskmap.get_suite_language",
    "systemclean.diskmap.get_suite_settings",
    "systemclean.diskmap.hub_module_status",
    "systemclean.diskmap.list_drives",
    "systemclean.diskmap.open_path",
    "systemclean.diskmap.open_search_file",
    "systemclean.diskmap.open_search_folder",
    "systemclean.diskmap.pick_folder",
    "systemclean.diskmap.prepare_delete_empty_folder",
    "systemclean.diskmap.prepare_delete_large_file",
    "systemclean.diskmap.prepare_trash_dup_paths",
    "systemclean.diskmap.start_find_empty",
    "systemclean.diskmap.start_scan",
    "systemclean.diskmap.start_scan_duplicates",
    "systemclean.diskmap.start_scan_large",
    "systemclean.diskmap.start_search",
    "systemclean.diskmap.take_snapshot",
    "systemclean.diskmap.trash_dup_paths",
    "systemclean.empty_recycle_bin",
    "systemclean.find_empty",
    "systemclean.list_drives",
    "systemclean.list_recent_files",
    "systemclean.list_recycle_bin",
    "systemclean.prepare_action",
    "systemclean.rebuild_icon_cache",
    "systemclean.scan_duplicates",
    "systemclean.scan_large",
    "systemclean.trash_dup_paths",
    "systemclean.wincleaner.cancel_action",
    "systemclean.wincleaner.clear_recent_files",
    "systemclean.wincleaner.empty_recycle_bin",
    "systemclean.wincleaner.get_action_progress",
    "systemclean.wincleaner.get_action_result",
    "systemclean.wincleaner.get_suite_accent",
    "systemclean.wincleaner.get_suite_language",
    "systemclean.wincleaner.get_suite_settings",
    "systemclean.wincleaner.hub_module_status",
    "systemclean.wincleaner.is_admin",
    "systemclean.wincleaner.list_recent_files",
    "systemclean.wincleaner.list_recycle_bin",
    "systemclean.wincleaner.open_path",
    "systemclean.wincleaner.open_recent_target",
    "systemclean.wincleaner.open_temp_folder",
    "systemclean.wincleaner.prepare_action",
    "systemclean.wincleaner.prepare_clear_recent_files",
    "systemclean.wincleaner.prepare_empty_recycle_bin",
    "systemclean.wincleaner.prepare_rebuild_icon_cache",
    "systemclean.wincleaner.rebuild_icon_cache",
    "systemclean.wincleaner.run",
    "systemclean.wincleaner.runtime_info",
    "systemclean.wincleaner.start_action",
    "systemclean.wincleaner.temp_sizes",
    "uninstx.list_apps",
    "uninstx.open_folder",
    "uninstx.prepare_action",
    "uninstx.prepare_uninstall_app",
    "uninstx.scan_leftovers",
    "uninstx.uninstall_app",
    "window_close",
    "window_minimize",
    "window_start_drag",
    "window_start_resize",
    "window_toggle_maximize",
]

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
]


class ExposedApi(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Api()

    def test_page_sees_only_the_expected_methods(self) -> None:
        self.assertEqual(bridge_guard.exposed_methods(self.api), sorted(EXPECTED))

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
        bridge_guard._allowed.clear()

    def test_forged_names_never_reach_the_api(self) -> None:
        with self.assertLogs("bridge_guard", level="ERROR") as logs:
            for name in FORGED + [None, 42]:
                bridge_guard.guarded_js_bridge_call(self.window, name, [], "1")
        self.assertEqual(len(logs.records), len(FORGED) + 2)
        self.assertEqual(self.calls, [])

    def test_exposed_and_pywebview_names_go_through(self) -> None:
        names = ["get_app_version", "systemclean.wincleaner.start_action", "pywebviewAsyncCallback"]
        for name in names:
            bridge_guard.guarded_js_bridge_call(self.window, name, [], "1")
        self.assertEqual(self.calls, names)


class GuardInstalled(unittest.TestCase):
    def setUp(self) -> None:
        saved_util = webview.util.js_bridge_call
        saved_original = bridge_guard._original

        def restore() -> None:
            webview.util.js_bridge_call = saved_util
            bridge_guard._original = saved_original

        self.addCleanup(restore)

    def test_creating_the_window_guards_the_dispatcher(self) -> None:
        with mock.patch.object(window_chrome.webview, "create_window", return_value=mock.MagicMock()):
            window_chrome.create_tool_window(title="t", url="about:blank", js_api=Api())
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
