# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hub-Systeme — entry WebView2 (flatten: host.py + backend/)."""

from __future__ import annotations

__author__ = "Mr-Aurevo-X"

import argparse
import ctypes
import os
import sys
from pathlib import Path

import webview

_HUB_ROOT = Path(__file__).resolve().parent
_BACKEND = _HUB_ROOT / "backend"
for _p in (_HUB_ROOT, _BACKEND):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from backend.bridge import HUB_TITLE, Api  # noqa: E402
from security import is_in_protected_folder  # noqa: E402
from window_chrome import create_tool_window  # noqa: E402

# Views the UI can open at start (ui/app.js TITLES). Anything else is ignored: the value ends up
# in a module path, and the elevated relaunch passes it on unchanged.
BOOT_VIEWS = frozenset(
    {"dashboard", "systemclean", "diskmap", "ramcleaner", "processhub", "uninstx", "sysinspect", "admin"}
)

DEFAULT_WIDTH = 1120
DEFAULT_HEIGHT = 740


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _HUB_ROOT


def ui_dir() -> Path:
    # The packaged exe runs as admin: it only serves the UI bundled inside it, never a ui folder
    # dropped next to it.
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", app_dir()))
        nested = base / "ui"
        return nested if nested.is_dir() else base
    return app_dir() / "ui"


def harden_child_env() -> None:
    """Make the tools the admin Hub starts come from Windows, not from folders the user can write.

    Windows PowerShell 5.1 loads modules from the user's Documents folder first; with
    PSModulePath set for the process it keeps only $PSHOME and Program Files. Windows folders
    go first on PATH, so a bare "powershell" or "powercfg" is the system one.
    """
    import unelevated

    windir = unelevated.windows_dir()  # asked from Windows: SystemRoot / WINDIR can be set by the user
    os.environ["SystemRoot"] = os.environ["windir"] = windir
    sys32 = os.path.join(windir, "System32")
    os.environ["PSModulePath"] = os.path.join(sys32, "WindowsPowerShell", "v1.0", "Modules")
    first = [sys32, windir, os.path.join(sys32, "Wbem"), os.path.join(sys32, "WindowsPowerShell", "v1.0")]
    rest = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and p not in first]
    os.environ["PATH"] = os.pathsep.join(first + rest)


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _relaunch_as_admin() -> bool:
    """Relaunch elevated via UAC. True if elevated process started."""
    try:
        frozen = bool(getattr(sys, "frozen", False))
        executable = sys.executable
        if frozen:
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            script = str(Path(sys.argv[0]).resolve())
            rest = " ".join(f'"{a}"' for a in sys.argv[1:])
            params = f'"{script}"' + (f" {rest}" if rest else "")
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
        return int(rc) > 32
    except Exception:
        return False



def _start_hub_metrics(api: Api) -> None:
    """Embedded localhost metrics for Accueil live dashboard."""
    try:
        from backend.metrics_server import start_metrics_server
    except Exception as exc:  # noqa: BLE001
        print(f"[metrics] import failed: {exc}")
        return
    host, port = "127.0.0.1", 8765
    try:
        host, port = start_metrics_server(host, port)
    except OSError:
        try:
            host, port = start_metrics_server("127.0.0.1", 0)
        except Exception as exc:  # noqa: BLE001
            print(f"[metrics] bind failed: {exc}")
            return
    except Exception as exc:  # noqa: BLE001
        print(f"[metrics] start failed: {exc}")
        return
    if hasattr(api, "_set_metrics_endpoint"):
        api._set_metrics_endpoint(host, port)
    else:
        api._metrics_host = host
        api._metrics_port = int(port)


def webview_storage_dir() -> Path:
    """WebView2 profile folder. Private mode stays on: pywebview deletes it when the Hub closes.

    - Elevated, installed in a folder only administrators can change (Program Files):
      {app}\\webview. The admin WebView2 processes write and delete there; in a folder the user
      can change, a junction could send those writes and deletions elsewhere.
    - Otherwise (not elevated, or a copy outside Program Files, which SECURITY.md puts out of
      scope): %LOCALAPPDATA%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2. Without admin rights the
      install folder cannot be written, and WebView2 would stop.
    Never pywebview's default either, a new folder in %TEMP% on each start.
    """
    folder = app_dir()
    if is_admin() and is_in_protected_folder(folder):
        return folder / "webview"
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2"


# WebView2 flag (Microsoft Learn, "WebView2 browser flags"): "Prevents de-elevation of the
# WebView2 on launch". Without it the browser process of the elevated Hub drops its admin rights
# and cannot write its data folder in Program Files ("cannot read or write its data folder").
DO_NOT_DE_ELEVATE = "--do-not-de-elevate"


def use_webview_storage(folder: Path, *, keep_elevated: bool = False) -> None:
    """Give WebView2 this profile folder, with pywebview's usual creation options.

    keep_elevated adds DO_NOT_DE_ELEVATE to those options. It is set in code because an
    elevated host ignores WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS and HKCU overrides; only flags
    given through the WebView2 API (AdditionalBrowserArguments) are honored.

    webview.start(storage_path=...) is not used: pywebview 5.4 then builds the WebView2
    environment without its creation properties, so private mode and the file access the
    bundled UI needs are lost (app.js, a module, is blocked). The WinForms backend picks the
    folder in init_storage(); this replaces it.
    """
    import webview.platforms.winforms as winforms

    def init_storage() -> None:
        folder.mkdir(parents=True, exist_ok=True)
        winforms.cache_dir = str(folder)

    winforms.init_storage = init_storage
    if not keep_elevated:
        return

    import webview.platforms.edgechromium as edge

    if getattr(edge.EdgeChrome, "_hub_keeps_elevated", False):
        return
    base = edge.EdgeChrome

    class EdgeChrome(base):  # type: ignore[misc, valid-type]
        _hub_keeps_elevated = True

        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            # Same CreationProperties object pywebview just set; WebView2 reads it later,
            # when the control creates its environment.
            props = self.webview.CreationProperties
            props.AdditionalBrowserArguments = f"{props.AdditionalBrowserArguments} {DO_NOT_DE_ELEVATE}".strip()

    edge.EdgeChrome = EdgeChrome


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--view", default="", help="Boot module view id (hash deep-link)")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    harden_child_env()
    capture_mode = os.environ.get("HUB_CAPTURE", "").strip() == "1"
    if not capture_mode and not is_admin():
        if _relaunch_as_admin():
            raise SystemExit(0)
        raise SystemExit(f"{HUB_TITLE} nécessite les droits administrateur.")
    index = ui_dir() / "index.html"
    if not index.is_file():
        raise SystemExit(f"UI introuvable: {index}")
    url = index.as_uri()
    view = (args.view or "").strip().lstrip("#")
    if view in BOOT_VIEWS:
        url = f"{url}#{view}"
    api = Api()
    _start_hub_metrics(api)
    create_tool_window(
        title=HUB_TITLE,
        url=url,
        js_api=api,
        width=DEFAULT_WIDTH,
        height=DEFAULT_HEIGHT,
        background_color="#030304",
    )
    use_webview_storage(webview_storage_dir(), keep_elevated=is_admin())
    webview.start()


if __name__ == "__main__":
    main()
