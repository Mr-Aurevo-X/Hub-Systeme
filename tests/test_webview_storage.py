"""Where WebView2 keeps its data: never pywebview's default, a new folder in %TEMP%.

The elevated, installed Hub keeps it in the install folder, where only administrators write.
Without admin rights (or from a portable copy) it goes to %LOCALAPPDATA%: Program Files cannot
be written then, and WebView2 would stop with "cannot read or write its data folder".
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import os
import sys
import tempfile
import types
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

    def storage(self, *, admin: bool, protected: bool, app: str = r"C:\Program Files\Hub-Systeme") -> Path:
        with (
            mock.patch.object(host, "is_admin", return_value=admin),
            mock.patch.object(host, "is_in_protected_folder", return_value=protected),
            mock.patch.object(host, "app_dir", return_value=Path(app)),
        ):
            return host.webview_storage_dir()

    def test_elevated_installed_hub_keeps_it_in_the_install_folder(self) -> None:
        # An admin process writing and deleting in a folder the user can change is open to
        # junctions: the elevated Hub keeps its WebView2 data where only admins write.
        self.assertEqual(self.storage(admin=True, protected=True), Path(r"C:\Program Files\Hub-Systeme\webview"))

    def test_without_admin_rights_it_goes_to_localappdata(self) -> None:
        # Program Files cannot be written without admin rights: WebView2 would stop.
        folder = self.storage(admin=False, protected=True)
        self.assertEqual(folder, Path(self.local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2")
        self.assertFalse(folder.is_relative_to(Path(tempfile.gettempdir())))

    def test_portable_copy_goes_to_localappdata(self) -> None:
        folder = self.storage(admin=True, protected=False, app=r"C:\Users\hub-test\Desktop\Hub")
        self.assertEqual(folder, Path(self.local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2")

    def test_real_protected_check_sees_program_files(self) -> None:
        pf = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or r"C:\Program Files"
        self.assertTrue(host.is_in_protected_folder(Path(pf) / "Hub-Systeme"))
        self.assertFalse(host.is_in_protected_folder(Path(self.local) / "Hub"))

    def test_main_hands_the_folder_to_webview(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["host.py"]),
            mock.patch.object(host, "harden_child_env"),
            mock.patch.object(host, "Api"),
            mock.patch.object(host, "_start_hub_metrics"),
            mock.patch.object(host, "create_tool_window"),
            mock.patch.object(host, "use_webview_storage") as use,
            mock.patch.object(host, "is_admin", return_value=True),
            mock.patch.object(host, "is_in_protected_folder", return_value=False),
            mock.patch.object(host.webview, "start") as start,
        ):
            host.main()
        use.assert_called_once_with(host.webview_storage_dir(), keep_elevated=True)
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

    def edge_with(self, keep_elevated: bool) -> str:
        """Browser arguments of a WebView2 control built after use_webview_storage()."""
        try:
            import webview.platforms.edgechromium as edge
            import webview.platforms.winforms as winforms
        except Exception as exc:  # noqa: BLE001  (pythonnet/WebView2 not loadable here)
            self.skipTest(f"edgechromium not importable: {exc}")
        saved = (edge.EdgeChrome, winforms.init_storage, winforms.cache_dir)
        self.addCleanup(lambda: (setattr(edge, "EdgeChrome", saved[0]), setattr(winforms, "init_storage", saved[1]), setattr(winforms, "cache_dir", saved[2])))

        class FakeEdge:  # stands for pywebview's EdgeChrome: sets its CreationProperties
            def __init__(self, form, window, cache_dir) -> None:
                props = types.SimpleNamespace(AdditionalBrowserArguments="--disable-features=ElasticOverscroll --allow-file-access-from-files")
                self.webview = types.SimpleNamespace(CreationProperties=props)

        edge.EdgeChrome = FakeEdge
        host.use_webview_storage(Path(self.local) / "WebView2", keep_elevated=keep_elevated)
        host.use_webview_storage(Path(self.local) / "WebView2", keep_elevated=keep_elevated)  # not added twice
        return edge.EdgeChrome(None, None, "x").webview.CreationProperties.AdditionalBrowserArguments

    def test_elevated_hub_keeps_webview2_elevated(self) -> None:
        # The elevated Hub's data folder is in Program Files: a de-elevated WebView2 could not
        # write it. The flag goes through the API; an elevated host ignores WEBVIEW2_* variables.
        args = self.edge_with(keep_elevated=True).split()
        self.assertEqual(args.count("--do-not-de-elevate"), 1)
        self.assertIn("--allow-file-access-from-files", args)

    def test_unelevated_hub_does_not_add_the_flag(self) -> None:
        self.assertNotIn("--do-not-de-elevate", self.edge_with(keep_elevated=False))

if __name__ == "__main__":
    unittest.main()
