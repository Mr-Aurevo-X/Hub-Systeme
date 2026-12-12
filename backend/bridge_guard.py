"""Let the page call only the API methods written down here.

pywebview offers the page the public methods of js_api (walking its public attributes), but
its dispatcher, webview.util.js_bridge_call, resolves any dotted name the page sends with
getattr, private names and dunders included: ``systemclean.wincleaner._api_ps1.write_text``
would rewrite the PowerShell script the elevated hub runs, ``is_admin.__self__._window``
hands out the window. A leading underscore hides a name from the list; it does not stop
the call (window.pywebview._jsApiCallback or chrome.webview.postMessage send any name).

The hub runs as admin, so install() wraps the dispatcher: a name reaches the API only if it
is, exactly, one of ALLOWED_METHODS, or one of pywebview's own calls. The hub API is split
into namespaces (``systemclean.wincleaner.start_action``), so the list holds full dotted
names; every part of each is public, and nothing else matches. A new method is added here
on purpose; tests/test_bridge_api.py checks the list against the API both ways.
"""

from __future__ import annotations

import inspect
import logging
import sys
from typing import Any, Callable

import webview.util

logger = logging.getLogger(__name__)

# Calls pywebview's own JS makes through the same channel; handled before any API lookup.
PYWEBVIEW_INTERNAL = frozenset({"pywebviewMoveWindow", "pywebviewEventHandler", "pywebviewAsyncCallback"})

ALLOWED_METHODS = frozenset(
    {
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
    }
)

_original: Callable[..., None] | None = None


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


def is_allowed(func_name: Any) -> bool:
    return isinstance(func_name, str) and (func_name in ALLOWED_METHODS or func_name in PYWEBVIEW_INTERNAL)


def guarded_js_bridge_call(window: Any, func_name: Any, param: Any, value_id: Any) -> None:
    if not is_allowed(func_name):
        # No name, no parameters: the page chose them.
        logger.error("Refused a page call to a method outside the allowed list")
        return
    assert _original is not None
    _original(window, func_name, param, value_id)


def install() -> None:
    """Wrap pywebview's dispatcher. Call before webview.start(): the platform module
    (edgechromium) imports js_bridge_call by name when the GUI starts; modules already
    loaded are patched here too."""
    global _original
    if _original is None:
        _original = webview.util.js_bridge_call
    webview.util.js_bridge_call = guarded_js_bridge_call
    for name, module in list(sys.modules.items()):
        if name.startswith("webview.platforms.") and getattr(module, "js_bridge_call", None) is _original:
            module.js_bridge_call = guarded_js_bridge_call
