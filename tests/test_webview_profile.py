# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The WebView2 profile of the elevated Hub: only in folders administrators control.

An elevated process never writes where the user can: %ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\
WebView2\\<SID>, rights set at creation, links and unknown owners refused, a folder the same
user created first taken over, and only the last folder writable by the user (for WebView2,
which drops its admin rights). Same scheme and tests as Dashboard (tests/test_admin_folders.py).
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import webview_profile as wp  # noqa: E402


def junction(test: unittest.TestCase, link: Path, target: Path) -> None:
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False)
    if made.returncode != 0:
        test.skipTest("junction not available")
    test.addCleanup(lambda: link.rmdir() if link.exists() else None)


@unittest.skipUnless(sys.platform == "win32", "Windows rights")
class ElevatedProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.sid = wp.current_user_sid()
        # These tests run without admin rights: the folders are owned by this user, who must
        # also be able to create the next one. The real run uses PARENT_SDDL.
        self.me = frozenset({self.sid})
        self.parent = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"

    def make(self, trusted: frozenset[str] | None = None) -> Path:
        return wp.elevated_profile_dir(self.base, self.sid, trusted or self.me, self.parent, self.sid)

    def test_folders_and_rights(self) -> None:
        leaf = self.make()
        self.assertEqual(leaf, self.base / "Mr-Aurevo-X" / "Hub-Systeme" / "WebView2" / self.sid)
        for folder in (self.base / "Mr-Aurevo-X", self.base / "Mr-Aurevo-X" / "Hub-Systeme", leaf.parent):
            self.assertTrue(
                wp.dacl_sddl(folder).startswith("D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)")
            )
        dacl = wp.dacl_sddl(leaf)
        self.assertEqual(dacl, wp.LEAF_SDDL.format(sid=self.sid))
        self.assertNotIn(";;;BU)", dacl)  # other users: nothing
        self.assertEqual(self.make(), leaf)  # second run reuses it

    def test_production_rights(self) -> None:
        self.assertEqual(wp.PARENT_SDDL, "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)")
        self.assertEqual(wp.TRUSTED_OWNERS, frozenset({"S-1-5-18", "S-1-5-32-544"}))
        self.assertEqual(
            wp.LEAF_SDDL, "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1201ff;;;{sid})(A;OICIIO;0x1301bf;;;{sid})"
        )
        # leaf, for the user: no DELETE (0x10000), WRITE_DAC (0x40000), WRITE_OWNER (0x80000)
        self.assertEqual(0x1201FF & 0xD0000, 0)
        self.assertEqual(0x1301BF & 0xC0000, 0)  # inside it: modify, no rights or owner change

    def test_folder_owned_by_someone_else_is_refused(self) -> None:
        (self.base / "Mr-Aurevo-X").mkdir()  # owned by this user, not by administrators
        with self.assertRaises(wp.FolderError):
            wp.elevated_profile_dir(self.base, "S-1-5-21-1-2-3-1001")  # another user: no take-over

    def test_link_on_the_way_is_refused(self) -> None:
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        self.make()
        hub = self.base / "Mr-Aurevo-X" / "Hub-Systeme"
        shutil.rmtree(hub)
        junction(self, hub, elsewhere)
        with self.assertRaises(wp.FolderError):
            self.make()
        self.assertEqual(list(elsewhere.iterdir()), [])  # nothing created through the link

    def test_bad_sid_is_refused(self) -> None:
        for sid in ("S-1-5-21-1-..\\x", "Everyone", "S-1-5-21-1)(A;;FA;;;WD"):
            with self.subTest(sid=sid), self.assertRaises(wp.FolderError):
                wp.elevated_profile_dir(self.base, sid, self.me, self.parent)

    def test_program_data_comes_from_the_windows_api(self) -> None:
        with mock.patch.dict("os.environ", {"ProgramData": str(self.base), "PROGRAMDATA": str(self.base)}):
            self.assertNotEqual(wp.program_data(), self.base)

    def test_every_folder_may_be_taken_over_for_this_user_only(self) -> None:
        with mock.patch.object(wp, "_protected_dir") as made:
            wp.elevated_profile_dir(self.base, self.sid)
        self.assertEqual(len(made.call_args_list), 4)
        for call in made.call_args_list:
            self.assertEqual(call.args[2:], (wp.TRUSTED_OWNERS, self.sid, "BA"))
        self.assertEqual(made.call_args_list[-1].args[1], wp.LEAF_SDDL.format(sid=self.sid))


@unittest.skipUnless(sys.platform == "win32", "Windows rights")
class TakeOverTests(unittest.TestCase):
    """A folder the user created first under %ProgramData% (any program can) is taken over
    instead of blocking the Hub, without following links."""

    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.sid = wp.current_user_sid()
        self.sddl = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"

    @staticmethod
    def rights(path: Path) -> str:
        """The ACEs of a DACL, without the inherited / protected marks."""
        return re.sub(r"ID(?=[;A-Z]*;)", "", wp.dacl_sddl(path)).replace("D:P", "D:")

    def test_takes_over_without_touching_what_it_holds(self) -> None:
        folder = self.base / "Mr-Aurevo-X"
        (folder / "child" / "grand").mkdir(parents=True)
        (folder / "file.txt").write_bytes(b"x")
        outside = self.base / "outside"
        (outside / "inner").mkdir(parents=True)
        junction(self, folder / "link", outside)
        inside = [folder / "child", folder / "file.txt"]
        untouched = [folder / "child" / "grand", outside, outside / "inner"]
        rights = {p: self.rights(p) for p in inside}
        exact = {p: wp.dacl_sddl(p) for p in untouched}
        self.assertFalse(wp.dacl_sddl(folder).startswith("D:P"))
        wp.take_over_dir(folder, self.sddl, self.sid, self.sid)
        self.assertEqual(wp.dacl_sddl(folder), self.sddl)
        self.assertEqual(wp.owner_sid(folder), self.sid)
        self.assertEqual({p: self.rights(p) for p in inside}, rights)
        self.assertEqual({p: wp.dacl_sddl(p) for p in untouched}, exact)  # deeper and through the link

    def test_junction_is_refused(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        before = wp.dacl_sddl(outside)
        junction(self, self.base / "Mr-Aurevo-X", outside)
        with self.assertRaises(wp.FolderError):
            wp.take_over_dir(self.base / "Mr-Aurevo-X", self.sddl, self.sid, self.sid)
        self.assertEqual(wp.dacl_sddl(outside), before)

    def test_other_owner_is_refused(self) -> None:
        folder = self.base / "Mr-Aurevo-X"
        folder.mkdir()
        before = wp.dacl_sddl(folder)
        with self.assertRaises(wp.FolderError):
            wp.take_over_dir(folder, self.sddl, "S-1-5-21-1-2-3-1001", self.sid)
        self.assertEqual(wp.dacl_sddl(folder), before)

    def test_protected_dir_takes_over_only_for_the_user(self) -> None:
        folder = self.base / "x"
        folder.mkdir()
        with (
            mock.patch.object(wp, "take_over_dir") as took,
            mock.patch.object(wp, "owner_sid", side_effect=[self.sid, "S-1-5-32-544"]),
        ):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid)
        took.assert_called_once_with(folder, self.sddl, self.sid, "BA")
        with (
            mock.patch.object(wp, "take_over_dir"),
            mock.patch.object(wp, "owner_sid", return_value=self.sid),
            self.assertRaises(wp.FolderError),
        ):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid)  # still not admin-owned
        with self.assertRaises(wp.FolderError):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS)  # no user given: refused


if __name__ == "__main__":
    unittest.main()
