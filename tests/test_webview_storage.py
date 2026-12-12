"""Where WebView2 keeps its data: never pywebview's default, a new folder in %TEMP%.

WebView2 drops its admin rights on launch, even for an elevated host: it cannot write in
Program Files ("cannot read or write its data folder"), seen on the installed Hub. Elevated,
the Hub keeps it in %ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\WebView2\\<SID> (admin_folders,
tested in test_admin_folders.py) and does not delete it on close. Without admin rights it
goes to %LOCALAPPDATA%.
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
        # A path only: folder creation is mocked, main() and webview too.
        self.local = r"C:\Users\hub-test\AppData\Local"
        env = mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local, "HUB_CAPTURE": "1"})
        env.start()
        self.addCleanup(env.stop)

    def storage(self, *, admin: bool) -> tuple[Path, mock.Mock]:
        with (
            mock.patch.object(host, "is_admin", return_value=admin),
            mock.patch.object(
                host.admin_folders, "elevated_profile_dir", return_value=Path(r"C:\ProgramData\x")
            ) as elevated,
            mock.patch.object(Path, "mkdir"),
        ):
            return host.webview_storage_dir(), elevated

    def test_elevated_hub_uses_the_protected_programdata_folder(self) -> None:
        folder, elevated = self.storage(admin=True)
        elevated.assert_called_once_with()
        self.assertEqual(folder, Path(r"C:\ProgramData\x"))

    def test_without_admin_rights_it_goes_to_localappdata(self) -> None:
        folder, elevated = self.storage(admin=False)
        elevated.assert_not_called()
        self.assertEqual(folder, Path(self.local) / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2")
        self.assertFalse(folder.is_relative_to(Path(tempfile.gettempdir())))

    def test_never_the_install_folder(self) -> None:
        for admin in (True, False):
            with self.subTest(admin=admin):
                self.assertFalse(self.storage(admin=admin)[0].is_relative_to(host.app_dir()))

    def main_with(self, *, admin: bool, storage: dict) -> tuple[mock.Mock, mock.Mock]:
        with (
            mock.patch.object(sys, "argv", ["host.py"]),
            mock.patch.object(host, "harden_child_env"),
            mock.patch.object(host, "redirect_powershell_cache") as ps_cache,
            mock.patch.object(host, "Api"),
            mock.patch.object(host, "_start_hub_metrics"),
            mock.patch.object(host, "create_tool_window"),
            mock.patch.object(host, "is_admin", return_value=admin),
            mock.patch.object(host, "webview_storage_dir", **storage),
            mock.patch.object(host, "_startup_error"),
            mock.patch.object(host, "use_webview_storage") as use,
            mock.patch.object(host.webview, "start") as start,
        ):
            host.main()
        ps_cache.assert_called_once_with()
        return use, start

    def test_elevated_powershell_cache_goes_to_the_protected_folder(self) -> None:
        with (
            mock.patch.dict(os.environ, {}),
            mock.patch.object(host, "is_admin", return_value=True),
            mock.patch.object(host.admin_folders, "hub_data_dir", return_value=Path(r"C:\ProgramData\d")),
        ):
            os.environ.pop("PSModuleAnalysisCachePath", None)
            host.redirect_powershell_cache()
            self.assertEqual(os.environ["PSModuleAnalysisCachePath"], r"C:\ProgramData\d\PowerShell-ModuleAnalysisCache")

    def test_powershell_cache_unchanged_without_admin_or_folder(self) -> None:
        for admin, data in ((False, {"return_value": Path("x")}), (True, {"side_effect": OSError("refused")})):
            with (
                self.subTest(admin=admin),
                mock.patch.dict(os.environ, {}),
                mock.patch.object(host, "is_admin", return_value=admin),
                mock.patch.object(host.admin_folders, "hub_data_dir", **data),
            ):
                os.environ.pop("PSModuleAnalysisCachePath", None)
                host.redirect_powershell_cache()
                self.assertNotIn("PSModuleAnalysisCachePath", os.environ)

    def test_main_hands_the_folder_to_webview(self) -> None:
        folder = Path(r"C:\ProgramData\x")
        use, start = self.main_with(admin=True, storage={"return_value": folder})
        use.assert_called_once_with(folder, keep_on_close=True)
        start.assert_called_once()
        # storage_path would drop pywebview's WebView2 options (private mode, file access).
        self.assertNotIn("storage_path", start.call_args.kwargs)
        self.assertTrue(start.call_args.kwargs.get("private_mode", True))

    def test_unelevated_main_lets_pywebview_clean_up(self) -> None:
        use, _ = self.main_with(admin=False, storage={"return_value": Path(self.local)})
        self.assertEqual(use.call_args.kwargs, {"keep_on_close": False})

    def test_refused_folder_stops_the_hub(self) -> None:
        with self.assertRaises(SystemExit):
            self.main_with(admin=True, storage={"side_effect": OSError("link refused")})

    def test_winforms_backend_uses_the_folder(self) -> None:
        try:
            import webview.platforms.winforms as winforms
        except Exception as exc:  # noqa: BLE001  (pythonnet/WinForms not loadable here)
            self.skipTest(f"winforms not importable: {exc}")
        saved = (winforms.init_storage, winforms.cache_dir)
        self.addCleanup(
            lambda: (setattr(winforms, "init_storage", saved[0]), setattr(winforms, "cache_dir", saved[1]))
        )
        folder = Path(self.local) / "WebView2"
        host.use_webview_storage(folder)
        winforms.init_storage()
        self.assertEqual(winforms.cache_dir, str(folder))

    def edge_with(self, keep_on_close: bool) -> tuple[object, list]:
        """pywebview's edgechromium module after use_webview_storage(), and the folders removed."""
        try:
            import webview.platforms.edgechromium as edge
            import webview.platforms.winforms as winforms
        except Exception as exc:  # noqa: BLE001  (pythonnet/WebView2 not loadable here)
            self.skipTest(f"edgechromium not importable: {exc}")
        saved = (edge.EdgeChrome, winforms.init_storage, winforms.cache_dir)
        self.addCleanup(
            lambda: (
                setattr(edge, "EdgeChrome", saved[0]),
                setattr(winforms, "init_storage", saved[1]),
                setattr(winforms, "cache_dir", saved[2]),
            )
        )
        removed: list = []

        class FakeEdge:  # stands for pywebview's EdgeChrome: rmtree of its folder in private mode
            def __init__(self) -> None:
                self.webview = mock.Mock()
                self.user_data_folder = "profile"

            def clear_user_data(self) -> None:
                removed.append(self.user_data_folder)

        edge.EdgeChrome = FakeEdge
        folder = Path(self.local) / "WebView2"
        host.use_webview_storage(folder, keep_on_close=keep_on_close)
        host.use_webview_storage(folder, keep_on_close=keep_on_close)  # wrapped once only
        return edge, removed

    def test_elevated_hub_does_not_delete_the_profile_on_close(self) -> None:
        # An admin rmtree in a folder the user can write to could follow a junction elsewhere.
        edge, removed = self.edge_with(keep_on_close=True)
        self.assertEqual(edge.EdgeChrome.__mro__[1].__name__, "FakeEdge")  # not wrapped twice
        control = edge.EdgeChrome()
        with (
            mock.patch.object(edge, "_state", {"private_mode": True}),
            mock.patch.object(edge, "Process") as process,
            mock.patch.object(edge, "Convert"),
            mock.patch("shutil.rmtree") as rmtree,
        ):
            control.clear_user_data()
        self.assertEqual(removed, [])
        rmtree.assert_not_called()
        control.webview.Dispose.assert_called_once_with()  # the control is still closed
        process.GetProcessById.return_value.WaitForExit.assert_called_once_with(3000)

    def test_unelevated_hub_keeps_pywebview_cleanup(self) -> None:
        edge, removed = self.edge_with(keep_on_close=False)
        edge.EdgeChrome().clear_user_data()
        self.assertEqual(removed, ["profile"])

    def test_no_de_elevate_flag_left(self) -> None:
        # --do-not-de-elevate did not stop WebView2 from dropping its rights: not used any more.
        self.assertNotIn("do-not-de-elevate", Path(host.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
