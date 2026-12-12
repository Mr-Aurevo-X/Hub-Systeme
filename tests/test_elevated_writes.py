# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The elevated Hub writes nothing under %LOCALAPPDATA%, %APPDATA% or %TEMP%.

Its own files (settings, SpaceDiff snapshot, battery report) go to its protected folder
(admin_folders.hub_data_dir). The shared user-settings.json is only read, without
following a link. Recent shortcuts, Startup entries and icon caches, changed on purpose
in the user's folders, are changed on handles opened without following a link: a
junction there changes nothing elsewhere. Same rule as Dashboard 33c685d.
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
from tools.wincleaner import iconcache, recentfiles  # noqa: E402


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
    """Changes made on purpose in the user's folders never go through a junction."""

    def setUp(self) -> None:
        super().setUp()
        self.elevated()
        (self.outside / "keep.lnk").write_bytes(b"keep")

    def test_recent_is_cleared(self) -> None:
        recent = recentfiles.recent_dir()
        recent.mkdir(parents=True)
        (recent / "a.lnk").write_bytes(b"a")
        (recent / "note.txt").write_bytes(b"n")
        self.assertEqual(recentfiles.clear_recent(), {"ok": True, "deleted": 1})
        self.assertEqual([p.name for p in recent.iterdir()], ["note.txt"])

    def test_recent_as_a_junction_deletes_nothing(self) -> None:
        recent = recentfiles.recent_dir()
        recent.parent.mkdir(parents=True)
        self.junction(recent, self.outside)
        self.assertEqual(recentfiles.clear_recent()["deleted"], 0)
        self.assertEqual((self.outside / "keep.lnk").read_bytes(), b"keep")

    def test_junction_above_recent_deletes_nothing(self) -> None:
        (self.outside / "Windows" / "Recent").mkdir(parents=True)
        (self.outside / "Windows" / "Recent" / "keep.lnk").write_bytes(b"keep")
        (self.roaming / "Microsoft").mkdir()
        self.junction(self.roaming / "Microsoft" / "Windows", self.outside / "Windows")
        self.assertEqual(recentfiles.clear_recent()["deleted"], 0)
        self.assertTrue((self.outside / "Windows" / "Recent" / "keep.lnk").exists())

    def _startup(self) -> Path:
        return self.roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"

    def toggle(self, path: Path, enable: bool) -> dict:
        import bridge

        return bridge.ProcessHubApi._toggle_startup_folder(None, str(path), enable)

    def test_startup_entry_is_renamed(self) -> None:
        startup = self._startup()
        startup.mkdir(parents=True)
        (startup / "app.lnk").write_bytes(b"x")
        got = self.toggle(startup / "app.lnk", False)
        self.assertTrue(got["ok"], got)
        self.assertEqual([p.name for p in startup.iterdir()], ["app.lnk.disabled"])
        self.assertTrue(self.toggle(startup / "app.lnk.disabled", True)["ok"])
        self.assertEqual([p.name for p in startup.iterdir()], ["app.lnk"])

    def test_startup_as_a_junction_renames_nothing(self) -> None:
        startup = self._startup()
        startup.parent.mkdir(parents=True)
        self.junction(startup, self.outside)
        got = self.toggle(startup / "keep.lnk", False)
        self.assertFalse(got["ok"])
        self.assertEqual([p.name for p in self.outside.iterdir()], ["keep.lnk"])

    def test_icon_cache_files(self) -> None:
        explorer = self.local / "Microsoft" / "Windows" / "Explorer"
        explorer.mkdir(parents=True)
        for name in ("iconcache_16.db", "thumbcache_32.db", "other.db"):
            (explorer / name).write_bytes(b"x")
        (self.local / "IconCache.db").write_bytes(b"x")
        with (
            mock.patch.object(admin_folders, "user_profile_dir", return_value=self.base / "profile"),
            mock.patch.object(iconcache.psutil, "process_iter", return_value=[]),
            mock.patch.object(iconcache.time, "sleep"),
            mock.patch.object(iconcache.unelevated, "spawn", return_value=0) as spawned,
            mock.patch.object(iconcache.psutil, "Process"),
        ):
            (self.base / "profile" / "AppData").mkdir(parents=True)
            self.junction(self.base / "profile" / "AppData" / "Local", self.local)  # junction: refused
            got = iconcache.rebuild_icon_cache()
            self.assertTrue(got["ok"], got)
            self.assertTrue((explorer / "iconcache_16.db").exists())
            self.assertTrue((self.local / "IconCache.db").exists())
            os.rmdir(self.base / "profile" / "AppData" / "Local")
            (self.base / "profile" / "AppData" / "Local").mkdir()
            shutil.copytree(self.local / "Microsoft", self.base / "profile" / "AppData" / "Local" / "Microsoft")
            got = iconcache.rebuild_icon_cache()
        left = sorted(p.name for p in (self.base / "profile" / "AppData" / "Local" / "Microsoft" / "Windows" / "Explorer").iterdir())
        self.assertEqual(left, ["other.db"])
        argv = [c.args[0] for c in spawned.call_args_list]
        self.assertEqual([Path(a[0]).name.lower() for a in argv], ["ie4uinit.exe", "explorer.exe"] * 2)

    def test_profile_comes_from_hklm(self) -> None:
        with mock.patch.dict(os.environ, {"USERPROFILE": r"D:\fake", "SystemDrive": "Q:", "LOCALAPPDATA": r"D:\fake\L"}):
            home = admin_folders.user_profile_dir()
        self.assertTrue(home.is_dir())
        self.assertNotIn("fake", str(home).lower())
        self.assertFalse(str(home).lower().startswith("q:"))


if __name__ == "__main__":
    unittest.main()
