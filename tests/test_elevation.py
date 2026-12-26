# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Nothing the page can start gets the Hub's admin rights if a normal user could swap it.

Run: .venv\\Scripts\\python -m unittest discover -s tests
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import security  # noqa: E402
import unelevated  # noqa: E402


class ProtectedFolders(unittest.TestCase):
    def test_windows_reports_program_files_and_system32(self):
        roots = [str(r).lower() for r in security.protected_roots()]
        self.assertTrue(any(r.endswith("\\system32") for r in roots), roots)
        self.assertTrue(any(r.endswith("\\program files") for r in roots), roots)

    def test_environment_cannot_add_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"ProgramFiles": tmp, "SystemRoot": tmp, "windir": tmp}
        ):
            self.assertNotIn(Path(tmp).resolve(), security.protected_roots())

    def test_user_folders_are_not_protected(self):
        local = os.environ.get("LOCALAPPDATA") or str(Path.home())
        self.assertFalse(security.is_in_protected_folder(Path(local) / "Mr-Aurevo-X" / "Lancer.cmd"))
        self.assertFalse(security.is_in_protected_folder(Path(tempfile.gettempdir()) / "x.exe"))

    def test_dot_dot_does_not_escape(self):
        pf = next(r for r in security.protected_roots() if str(r).lower().endswith("program files"))
        self.assertFalse(security.is_in_protected_folder(pf / ".." / "Users" / "x.exe"))


class AdminDecision(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name).resolve()
        self.safe = base / "ProgramFiles"
        self.user = base / "AppData"
        for d in (self.safe / "App", self.user / "App"):
            d.mkdir(parents=True)
        self.safe_exe = self.safe / "App" / "unins000.exe"
        self.user_exe = self.user / "App" / "Update.exe"
        for f in (self.safe_exe, self.user_exe):
            f.write_bytes(b"MZ")
        self.roots = [self.safe]

    def tearDown(self):
        self._tmp.cleanup()

    def may(self, argv):
        return security.uninstaller_may_run_as_admin([str(a) for a in argv], self.roots)

    def test_exe_in_protected_folder(self):
        self.assertTrue(self.may([self.safe_exe, "/SILENT"]))

    def test_exe_in_user_folder(self):
        self.assertFalse(self.may([self.user_exe, "--uninstall"]))

    def test_protected_exe_handed_a_user_file(self):
        self.assertFalse(self.may([self.safe_exe, f'/D={self.user / "App"}']))
        self.assertFalse(self.may([self.safe_exe, f'"{self.user / "App" / "x.msi"}"']))

    def test_protected_exe_handed_a_protected_file(self):
        self.assertTrue(self.may([self.safe_exe, f'/D={self.safe / "App"}']))

    def test_environment_variable_in_argument(self):
        self.assertFalse(self.may([self.safe_exe, "/D=%LOCALAPPDATA%\\App"]))

    def test_missing_exe(self):
        self.assertFalse(self.may([self.safe / "App" / "gone.exe"]))

    def test_msiexec_by_product_code(self):
        argv = ["msiexec.exe", "/x", "{11111111-2222-3333-4444-555555555555}"]
        self.assertTrue(security.uninstaller_may_run_as_admin(argv))

    def test_msiexec_with_a_package_in_temp(self):
        argv = ["msiexec.exe", "/x", str(Path(tempfile.gettempdir()) / "evil.msi")]
        self.assertFalse(security.uninstaller_may_run_as_admin(argv))


class Launch(unittest.TestCase):
    def test_user_folder_exe_starts_without_admin(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Update.exe"
            exe.write_bytes(b"MZ")
            with mock.patch("subprocess.Popen") as popen, mock.patch.object(unelevated, "spawn") as spawn:
                res = security.launch_uninstaller([str(exe), "--uninstall"])
            self.assertTrue(res["ok"])
            self.assertFalse(res["elevated"])
            popen.assert_not_called()
            spawn.assert_called_once()
            self.assertEqual(spawn.call_args[0][0][0], str(exe.resolve()))

    def test_system_exe_starts_directly(self):
        with mock.patch("subprocess.Popen") as popen, mock.patch.object(unelevated, "spawn") as spawn:
            res = security.launch_uninstaller(["msiexec.exe", "/x", "{11111111-2222-3333-4444-555555555555}"],
                                              machine_entry=True)
        self.assertTrue(res["ok"])
        spawn.assert_not_called()
        popen.assert_called_once()
        self.assertTrue(popen.call_args[0][0][0].lower().endswith("\\system32\\msiexec.exe"))

    def test_the_list_remembers_where_each_command_was_read(self):
        """Same command in HKLM and HKCU: only the HKLM one may keep the Hub's admin rights."""
        from tools.uninstx import service_src

        from backend import bridge
        import winreg

        cmd = "msiexec.exe /x {11111111-2222-3333-4444-555555555555}"

        def reg_str(_key, name):
            return {"DisplayName": "App", "UninstallString": cmd}.get(name, "")

        def enum(_key, index):
            if index:
                raise OSError
            return "App"

        for make in (lambda: bridge.UninstXApi(security.ConfirmGate()), service_src.Api):
            with mock.patch.object(winreg, "OpenKey", return_value=mock.MagicMock()), mock.patch.object(
                winreg, "EnumKey", side_effect=enum
            ), mock.patch.object(service_src, "_reg_str", side_effect=reg_str), mock.patch.object(
                service_src, "_reg_int", return_value=0
            ):
                api = make()
                apps = {a["hive"]: a["id"] for a in api.list_apps()["apps"]}
            self.assertNotEqual(apps["HKLM"], apps["HKCU"])
            for hive, admin in (("HKLM", True), ("HKCU", False)):
                target = "backend.bridge" if isinstance(api, bridge.UninstXApi) else "tools.uninstx.service_src"
                with mock.patch(f"{target}.launch_uninstaller", return_value={"ok": True}) as launch:
                    self.assertTrue(api.uninstall_app(apps[hive], api.prepare_uninstall_app(apps[hive])["token"])["ok"])
                self.assertEqual(launch.call_args.kwargs, {"machine_entry": admin})

    def test_normal_user_token_really_starts_a_program(self):
        """The non-admin path itself, forced even though the tests are not elevated."""
        sys32 = next(r for r in security.protected_roots() if str(r).lower().endswith("system32"))
        pid = unelevated.spawn([str(sys32 / "cmd.exe"), "/c", "exit", "0"], force=True)
        self.assertGreater(pid, 0)


class OpenWithShell(unittest.TestCase):
    """Links, files and folders open through the desktop shell, not the admin Hub."""

    def test_elevated_hands_off_to_explorer_from_the_windows_folder(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            os.environ, {"WINDIR": tmp, "SystemRoot": tmp}
        ), mock.patch.object(unelevated, "is_elevated", return_value=True), mock.patch(
            "subprocess.Popen"
        ) as popen, mock.patch("os.startfile", create=True) as startfile:
            unelevated.open_with_shell("https://discord.gg/example")
        startfile.assert_not_called()
        argv = popen.call_args[0][0]
        self.assertEqual(Path(argv[0]).name.lower(), "explorer.exe")
        self.assertFalse(argv[0].lower().startswith(str(Path(tmp)).lower()))
        self.assertEqual(argv[1], "https://discord.gg/example")

    def test_select_shows_the_item_in_its_folder(self):
        with mock.patch("subprocess.Popen") as popen:
            unelevated.open_with_shell(r"C:\Users\x\file.txt", select=True)
        self.assertEqual(popen.call_args[0][0][1], r"/select,C:\Users\x\file.txt")


class PowerShellRuntime(unittest.TestCase):
    """The WinClean runtime (officialUninstall) applies the same rule before Start-Process."""

    PURGE = Path(__file__).resolve().parent.parent / "backend" / "tools" / "winclean_runtime" / "modules" / "Purge.ps1"

    def refusal(self, exe: str, args: str, machine: bool = True) -> str:
        import subprocess

        script = (
            f". '{self.PURGE}'; "
            "$r = Get-WinCleanUninstallRefusal -Exe $env:T_EXE -ArgText $env:T_ARGS "
            f"-MachineEntry ${str(machine).lower()}; "
            "if ($r) { $r } else { 'ALLOWED' }"
        )
        sys32 = next(r for r in security.protected_roots() if str(r).lower().endswith("system32"))
        out = subprocess.run(
            [str(sys32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=60, env={**os.environ, "T_EXE": exe, "T_ARGS": args},
        )
        return out.stdout.strip()

    def test_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            user_exe = Path(tmp) / "Update.exe"
            user_exe.write_bytes(b"MZ")
            msi = str(Path(tmp) / "evil.msi")
            self.assertEqual(self.refusal("msiexec.exe", "/x {11111111-2222-3333-4444-555555555555} /qn"), "ALLOWED")
            self.assertIn("UninstX", self.refusal(str(user_exe), "--uninstall"))
            self.assertIn("fichier hors", self.refusal("msiexec.exe", f"/x {msi}"))
            self.assertIn("variable", self.refusal("msiexec.exe", "/x %TEMP%\\a.msi"))
            self.assertIn("cmd.exe", self.refusal("cmd.exe", "/c whoami"))
            product = "/x {11111111-2222-3333-4444-555555555555}"
            self.assertIn("compte utilisateur", self.refusal("msiexec.exe", product, machine=False))
            self.assertIn("fichier hors", self.refusal("msiexec.exe", "/x " + msi.replace("\\", "/")))
            self.assertIn("code produit", self.refusal("msiexec.exe", "/x evil.msi"))
            self.assertIn("code produit", self.refusal("msiexec.exe", product + " TRANSFORMS=evil.mst"))
            self.assertIn("schtasks.exe", self.refusal("schtasks.exe", "/create /tr calc /rl highest"))

    def test_requests_stay_next_to_the_runtime(self):
        """The JSON that drives the admin PowerShell is never written to %TEMP%."""
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from tools.wincleaner.host_api import WinCleanerHostApi

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "runtime"
            (root / "api").mkdir(parents=True)
            (root / "api" / "Invoke-WinCleanApi.ps1").write_text("", encoding="utf-8")
            api = WinCleanerHostApi(root=root)
            seen: list[str] = []

            def fake_popen(argv, **_kw):
                seen.extend([argv[argv.index("-InFile") + 1], argv[argv.index("-OutFile") + 1]])
                Path(seen[1]).write_text('{"ok": true, "data": null}', encoding="utf-8")
                proc = mock.Mock(returncode=0)
                proc.communicate.return_value = (b"", b"")
                return proc

            with mock.patch("subprocess.Popen", side_effect=fake_popen):
                self.assertTrue(api._run_ps("status", {})["ok"])
            self.assertEqual(len(seen), 2)
            for path in seen:
                self.assertEqual(Path(path).parent, root / "logs")
                self.assertFalse(Path(path).exists())


if __name__ == "__main__":
    unittest.main()
