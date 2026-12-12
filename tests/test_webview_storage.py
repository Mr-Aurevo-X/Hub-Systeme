"""WebView2 keeps its data in a per-user folder, never in %TEMP% or the install folder.

Installed in Program Files, the install folder cannot be written without admin rights:
WebView2 would stop with "cannot read or write its data folder". pywebview's default in
private mode is a new folder in %TEMP%.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import host  # noqa: E402


class WebViewStorage(unittest.TestCase):
    def setUp(self) -> None:
        # A path only: nothing is created (main() and webview are mocked).
        self.local = r"C:\Users\hub-test\AppData\Local"
        env = mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local, "HUB_CAPTURE": "1"})
        env.start()
        self.addCleanup(env.stop)

    def test_folder_is_per_user_under_localappdata(self) -> None:
        folder = host.webview_storage_dir()
        self.assertEqual(folder, Path(self.local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2")
        self.assertFalse(folder.is_relative_to(host.app_dir()))
        self.assertFalse(folder.is_relative_to(Path(tempfile.gettempdir())))

    def test_main_hands_the_folder_to_webview(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["host.py"]),
            mock.patch.object(host, "harden_child_env"),
            mock.patch.object(host, "Api"),
            mock.patch.object(host, "_start_hub_metrics"),
            mock.patch.object(host, "create_tool_window"),
            mock.patch.object(host, "use_webview_storage") as use,
            mock.patch.object(host.webview, "start") as start,
        ):
            host.main()
        use.assert_called_once_with(host.webview_storage_dir())
        start.assert_called_once()
        # storage_path would drop pywebview's WebView2 options (private mode, file access).
        self.assertNotIn("storage_path", start.call_args.kwargs)
        self.assertTrue(start.call_args.kwargs.get("private_mode", True))

    def test_winforms_backend_uses_the_folder(self) -> None:
        try:
            import webview.platforms.winforms as winforms
        except Exception as exc:  # noqa: BLE001  (pythonnet/WinForms not loadable here)
            self.skipTest(f"winforms not importable: {exc}")
        saved = (winforms.init_storage, winforms.cache_dir)
        self.addCleanup(lambda: (setattr(winforms, "init_storage", saved[0]), setattr(winforms, "cache_dir", saved[1])))
        folder = Path(tempfile.mkdtemp(prefix="hub-wv2-")) / "WebView2"
        host.use_webview_storage(folder)
        winforms.init_storage()
        self.assertEqual(winforms.cache_dir, str(folder))
        self.assertTrue(folder.is_dir())
        folder.rmdir()
        folder.parent.rmdir()

if __name__ == "__main__":
    unittest.main()
