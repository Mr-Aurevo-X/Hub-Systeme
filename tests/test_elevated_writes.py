# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The elevated Hub writes nothing under %LOCALAPPDATA%, %APPDATA% or %TEMP%.

Its own files (settings, SpaceDiff snapshot, battery report) go to its protected folder
(admin_folders.hub_data_dir). The shared user-settings.json is only read, without
following a link. Recent shortcuts, Startup entries, icon caches and the Recycle Bin, changed
on purpose in the user's folders, are changed by SystemClean's worker without admin rights,
never by the elevated Hub.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import admin_folders  # noqa: E402
import hub_update  # noqa: E402
import suite_launch  # noqa: E402
from tools.diskmap import spacediff  # noqa: E402
from tools.powerplan import batteryreport  # noqa: E402
from tools.wincleaner import iconcache, recentfiles, recyclebin, user_worker  # noqa: E402


def tree(root: Path) -> dict[str, bytes | None]:
    out: dict[str, bytes | None] = {}
    for dirpath, dirs, files in os.walk(root):
        for d in dirs:
            out[os.path.relpath(os.path.join(dirpath, d), root)] = None
        for f in files:
            full = os.path.join(dirpath, f)
            with open(full, "rb") as fh:
                out[os.path.relpath(full, root)] = fh.read()
    return out


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(self.cleanup)
        self.local = self.base / "Local"
        self.roaming = self.base / "Roaming"
        self.temp = self.base / "Temp"
        self.data = self.base / "ProgramData-Data-SID"  # stands for the protected folder
        self.outside = self.base / "outside"
        for p in (self.local, self.roaming, self.temp, self.data, self.outside):
            p.mkdir()
        (self.local / "Mr-Aurevo-X").mkdir()
        (self.local / "Mr-Aurevo-X" / "user-settings.json").write_text(
            json.dumps({"accent": "#123456", "language": "fr"}), encoding="utf-8"
        )
        env = {"LOCALAPPDATA": str(self.local), "APPDATA": str(self.roaming), "TEMP": str(self.temp), "TMP": str(self.temp)}
        for patcher in (
            mock.patch.dict(os.environ, env),
            mock.patch.object(tempfile, "tempdir", str(self.temp)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def cleanup(self) -> None:
        for p in self.base.rglob("*"):
            try:
                if p.is_junction():
                    os.rmdir(p)
            except OSError:
                pass
        shutil.rmtree(self.base, True)

    def elevated(self, on: bool = True):
        stack = [
            mock.patch.object(admin_folders, "is_elevated", return_value=on),
            mock.patch.object(admin_folders, "hub_data_dir", return_value=self.data),
        ]
        for p in stack:
            p.start()
            self.addCleanup(p.stop)

    def junction(self, link: Path, target: Path) -> None:
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False)
        if made.returncode != 0:
            self.skipTest("junction not available")


@unittest.skipUnless(sys.platform == "win32", "Windows")
class OwnFilesTests(_Base):
    def test_nothing_changes_under_the_user_folders_when_elevated(self) -> None:
        self.elevated()
        before = {p: tree(p) for p in (self.local, self.roaming, self.temp)}

        def powercfg(argv, **_kw):
            Path(argv[argv.index("/output") + 1]).write_text("<html/>", encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        hub_update.write_user_settings_merge({"language": "en"})
        self.assertTrue(hub_update.set_github_update_check(False)["ok"])
        self.assertTrue(spacediff.take_snapshot()["ok"])
        with mock.patch.object(batteryreport.subprocess, "run", side_effect=powercfg):
            report = batteryreport.generate_battery_report()
        self.assertTrue(report["ok"], report)
        self.assertEqual(Path(report["path"]).parent, self.data.resolve())
        self.assertEqual({p: tree(p) for p in before}, before)
        self.assertEqual(
            sorted(p.name for p in self.data.iterdir()),
            ["battery-report.html", "spacediff-snapshot.json", "user-settings.json"],
        )

    def test_settings_merge_the_shared_file_and_the_hub_file(self) -> None:
        self.elevated()
        hub_update.write_user_settings_merge({"language": "en"})
        own = json.loads((self.data / "user-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(own, {"language": "en"})  # only the Hub's own changes
        merged = hub_update.read_user_settings()
        self.assertEqual(merged["accent"], "#123456")  # still read from the shared file
        self.assertEqual(merged["language"], "en")  # the Hub's file wins
        self.assertEqual(suite_launch.resolve_suite_language(), "en")
        self.assertEqual(suite_launch.resolve_suite_accent(), "#123456")
        self.assertEqual(hub_update.settings_write_path(), self.data / "user-settings.json")

    def test_shared_settings_through_a_junction_are_ignored(self) -> None:
        self.elevated()
        shutil.rmtree(self.local / "Mr-Aurevo-X")
        (self.outside / "user-settings.json").write_text(json.dumps({"accent": "#abcdef"}), encoding="utf-8")
        self.junction(self.local / "Mr-Aurevo-X", self.outside)
        self.assertEqual(hub_update.read_user_settings(), {})
        self.assertEqual(suite_launch.resolve_suite_accent(), suite_launch.DEFAULT_ACCENT)

    def test_shared_settings_hard_link_is_ignored(self) -> None:
        self.elevated()
        (self.local / "Mr-Aurevo-X" / "user-settings.json").unlink()
        (self.outside / "s.json").write_text(json.dumps({"accent": "#abcdef"}), encoding="utf-8")
        os.link(self.outside / "s.json", self.local / "Mr-Aurevo-X" / "user-settings.json")
        self.assertEqual(hub_update.read_user_settings(), {})

    def test_not_elevated_keeps_the_shared_file(self) -> None:
        self.elevated(False)
        hub_update.write_user_settings_merge({"language": "en"})
        shared = json.loads((self.local / "Mr-Aurevo-X" / "user-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(shared, {"accent": "#123456", "language": "en"})
        self.assertEqual(list(self.data.iterdir()), [])
        self.assertEqual(spacediff.snapshot_path(), self.local / "Mr-Aurevo-X" / "SpaceDiff" / "snapshot.json")

    def test_not_elevated_never_erases_an_unreadable_shared_file(self) -> None:
        self.elevated(False)
        shared = self.local / "Mr-Aurevo-X" / "user-settings.json"
        shared.write_text("{broken", encoding="utf-8")
        with self.assertRaises(hub_update.SettingsUnreadable):
            hub_update.write_user_settings_merge({"language": "en"})
        self.assertFalse(hub_update.set_github_update_check(False)["ok"])
        self.assertEqual(shared.read_text(encoding="utf-8"), "{broken")
        self.assertEqual([p.name for p in shared.parent.iterdir()], ["user-settings.json"])

    def test_elevated_never_erases_an_unreadable_hub_file(self) -> None:
        self.elevated()
        own = self.data / "user-settings.json"
        own.write_text("[1, 2]", encoding="utf-8")
        with self.assertRaises(hub_update.SettingsUnreadable):
            hub_update.write_user_settings_merge({"language": "en"})
        self.assertEqual(own.read_text(encoding="utf-8"), "[1, 2]")

    def test_not_elevated_settings_are_replaced_in_one_step(self) -> None:
        self.elevated(False)
        shared = self.local / "Mr-Aurevo-X" / "user-settings.json"
        before = shared.read_bytes()
        with mock.patch.object(admin_folders.os, "replace", side_effect=OSError("denied")):
            self.assertFalse(hub_update.set_github_update_check(False)["ok"])
        self.assertEqual(shared.read_bytes(), before)
        self.assertEqual([p.name for p in shared.parent.iterdir()], ["user-settings.json"])

    def test_refused_protected_folder_saves_nothing(self) -> None:
        with (
            mock.patch.object(admin_folders, "is_elevated", return_value=True),
            mock.patch.object(admin_folders, "hub_data_dir", side_effect=admin_folders.FolderError("refused")),
        ):
            before = tree(self.local)
            self.assertFalse(hub_update.set_github_update_check(False)["ok"])
            self.assertFalse(spacediff.take_snapshot()["ok"])
            self.assertEqual(tree(self.local), before)
            self.assertEqual(hub_update.read_user_settings()["accent"], "#123456")


@unittest.skipUnless(sys.platform == "win32", "Windows")
class UserFolderTests(_Base):
    """Recent shortcuts, Startup entries and icon caches sit in the user's folders: they are
    changed by SystemClean's worker without admin rights (tools/wincleaner/user_worker.py),
    never by the elevated Hub. The worker is replaced here: it works on the real folders
    Windows gives it, whatever the environment says."""

    def setUp(self) -> None:
        super().setUp()
        self.elevated()
        (self.outside / "keep.lnk").write_bytes(b"keep")
        self.calls: list[tuple[str, dict | None]] = []
        self.answer: dict = {"ok": True, "data": {"deleted": 3}, "log": ["a", "b"]}

        def fake_call(action, payload=None, **_kw):
            self.calls.append((action, payload))
            return self.answer

        patcher = mock.patch.object(user_worker, "call", side_effect=fake_call)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_recent_goes_to_the_worker(self) -> None:
        recent = recentfiles.recent_dir()
        recent.mkdir(parents=True)
        (recent / "a.lnk").write_bytes(b"a")
        self.assertEqual(recentfiles.clear_recent(), {"ok": True, "deleted": 3})
        self.assertEqual([c[0] for c in self.calls], ["clearRecent"])
        self.assertTrue((recent / "a.lnk").exists())  # nothing deleted by this process

    def test_recent_without_the_worker_deletes_nothing(self) -> None:
        self.answer = user_worker.unavailable("no-shell")
        recent = recentfiles.recent_dir()
        recent.mkdir(parents=True)
        (recent / "a.lnk").write_bytes(b"a")
        got = recentfiles.clear_recent()
        self.assertFalse(got["ok"])
        self.assertEqual(got["errorKey"], user_worker.UNAVAILABLE_KEY)
        self.assertTrue((recent / "a.lnk").exists())

    def _startup(self) -> Path:
        return self.roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"

    def toggle(self, path: Path, enable: bool) -> dict:
        import bridge

        return bridge.ProcessHubApi._toggle_startup_folder(None, str(path), enable)

    def test_startup_entry_goes_to_the_worker_by_name(self) -> None:
        startup = self._startup()
        startup.mkdir(parents=True)
        (startup / "app.lnk").write_bytes(b"x")
        got = self.toggle(startup / "app.lnk", False)
        self.assertTrue(got["ok"], got)
        self.assertEqual(self.calls, [("startupToggle", {"name": "app.lnk", "enable": False})])
        self.assertEqual([p.name for p in startup.iterdir()], ["app.lnk"])  # renamed by the worker only
        self.answer = user_worker.unavailable("elevated")
        self.assertFalse(self.toggle(startup / "app.lnk", False)["ok"])

    def test_startup_as_a_junction_changes_nothing_here(self) -> None:
        # Only the file name reaches the worker, which renames it with the user's own rights
        # in the Startup folder Windows gives it: a junction cannot lead it anywhere else.
        startup = self._startup()
        startup.parent.mkdir(parents=True)
        self.junction(startup, self.outside)
        self.toggle(startup / "keep.lnk", False)
        self.assertTrue(all(c == ("startupToggle", {"name": "keep.lnk", "enable": False}) for c in self.calls))
        self.assertEqual([p.name for p in self.outside.iterdir()], ["keep.lnk"])

    def test_icon_cache_goes_to_the_worker(self) -> None:
        got = iconcache.rebuild_icon_cache()
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["deleted"], 3)
        self.assertEqual([c[0] for c in self.calls], ["iconCache"])
        self.answer = user_worker.unavailable("no-shell")
        self.assertFalse(iconcache.rebuild_icon_cache()["ok"])

    def test_recycle_bin_goes_to_the_worker(self) -> None:
        self.assertEqual(recyclebin.empty_recycle_bin(), {"ok": True})
        self.assertEqual([c[0] for c in self.calls], ["emptyRecycleBin"])
        self.answer = user_worker.unavailable("no-shell")
        self.assertFalse(recyclebin.empty_recycle_bin()["ok"])

    def test_profile_comes_from_hklm(self) -> None:
        with mock.patch.dict(os.environ, {"USERPROFILE": r"D:\fake", "SystemDrive": "Q:", "LOCALAPPDATA": r"D:\fake\L"}):
            home = admin_folders.user_profile_dir()
        self.assertTrue(home.is_dir())
        self.assertNotIn("fake", str(home).lower())
        self.assertFalse(str(home).lower().startswith("q:"))


if __name__ == "__main__":
    unittest.main()
