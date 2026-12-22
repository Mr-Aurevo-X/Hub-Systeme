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
import admin_folders  # noqa: E402
from window_chrome import create_tool_window  # noqa: E402
import bridge_guard  # noqa: E402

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


def redirect_powershell_cache() -> None:
    """Elevated: Windows PowerShell keeps its module analysis cache in the Hub's protected folder.

    By default each PowerShell the Hub starts (as administrator) rewrites
    %LOCALAPPDATA%\\Microsoft\\Windows\\PowerShell\\ModuleAnalysisCache, in a folder the
    user's programs can change. PSModuleAnalysisCachePath moves it (Microsoft Learn,
    about_Environment_Variables). Its StartupProfileData-NonInteractive file cannot be moved.
    """
    if not is_admin():
        return
    try:
        folder = admin_folders.hub_data_dir()
    except OSError:
        return
    os.environ["PSModuleAnalysisCachePath"] = str(folder / "PowerShell-ModuleAnalysisCache")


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
    """WebView2 profile folder, chosen by the real elevation of this process.

    WebView2 drops its admin rights on launch, even for an elevated host, so it cannot write in
    Program Files ("cannot read or write its data folder"); the WebView2 flag against
    de-elevation, given through the API, did not stop that (seen on the installed Hub).
    - Elevated (the installed Hub always is): %ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2\\<SID>,
      in folders only administrators control (admin_folders).
    - Not elevated: %LOCALAPPDATA%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2.
    Never the program folder, never pywebview's default (a new folder in %TEMP% on each start).
    Raises OSError (admin_folders.FolderError) when the folder cannot be used safely.
    """
    if is_admin():
        return admin_folders.elevated_profile_dir()
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    folder = Path(local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def use_webview_storage(folder: Path, *, keep_on_close: bool = False) -> None:
    """Give WebView2 this profile folder, with pywebview's usual creation options.

    webview.start(storage_path=...) is not used: pywebview 5.4 then builds the WebView2
    environment without its creation properties, so private mode and the file access the
    bundled UI needs are lost (app.js, a module, is blocked). The WinForms backend picks the
    folder in init_storage(); this replaces it.

    keep_on_close (elevated): in private mode pywebview deletes the folder with shutil.rmtree
    when the window closes. Elevated, that delete would run as admin inside a folder the user
    can write to (WebView2 needs it), where a junction swapped in during the walk turns it into
    an admin delete elsewhere. So the elevated Hub keeps it; WebView2 runs InPrivate anyway
    (no cookies, cache or storage kept there).
    """
    import webview.platforms.winforms as winforms

    def init_storage() -> None:
        winforms.cache_dir = str(folder)

    winforms.init_storage = init_storage
    if not keep_on_close:
        return

    import webview.platforms.edgechromium as edge

    if getattr(edge.EdgeChrome, "_hub_keeps_profile", False):
        return
    base = edge.EdgeChrome

    class EdgeChrome(base):  # type: ignore[misc, valid-type]
        _hub_keeps_profile = True

        def clear_user_data(self) -> None:
            """pywebview's clear_user_data without the rmtree: close the control and wait."""
            if not edge._state["private_mode"]:
                return
            try:
                process = edge.Process.GetProcessById(edge.Convert.ToInt32(self.webview.CoreWebView2.BrowserProcessId))
                self.webview.Dispose()
                process.WaitForExit(3000)
            except Exception:  # noqa: BLE001  (WebView2 already gone)
                pass

    edge.EdgeChrome = EdgeChrome


def _startup_error(text: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, text, HUB_TITLE, 0x10)
    except Exception:  # noqa: BLE001
        print(text)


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
        _startup_error(
            f"{HUB_TITLE} nécessite les droits administrateur.\n{HUB_TITLE} requires administrator rights."
        )
        raise SystemExit(1)
    index = ui_dir() / "index.html"
    if not index.is_file():
        raise SystemExit(f"UI introuvable: {index}")
    url = index.as_uri()
    view = (args.view or "").strip().lstrip("#")
    if view in BOOT_VIEWS:
        url = f"{url}#{view}"
    redirect_powershell_cache()
    api = Api()
    _start_hub_metrics(api)
    # Before the window exists: the page reaches only the allowed API methods.
    bridge_guard.install()
    create_tool_window(
        title=HUB_TITLE,
        url=url,
        js_api=api,
        width=DEFAULT_WIDTH,
        height=DEFAULT_HEIGHT,
        background_color="#030304",
    )
    try:
        storage = webview_storage_dir()
    except OSError as exc:
        _startup_error(f"Dossier de données WebView2 refusé.\nWebView2 data folder refused.\n\n{exc}")
        raise SystemExit(1) from None
    use_webview_storage(storage, keep_on_close=is_admin())
    webview.start()


if __name__ == "__main__":
    main()
