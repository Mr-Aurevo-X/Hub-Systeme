# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Folders and files of the elevated Hub: only in folders administrators control.

An elevated process never writes where the user can: %ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\
WebView2\\<SID>, rights set at creation, links and unknown owners refused, a folder the same
user created first taken over, and only the last folder writable by the user (for WebView2,
which drops its admin rights). Same scheme and tests as Dashboard (tests/test_admin_folders.py).
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import os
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

import admin_folders as wp  # noqa: E402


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
class ElevatedDataTests(unittest.TestCase):
    """The elevated Hub's own files: %ProgramData%\\Mr-Aurevo-X\\Hub-Systeme\\Data\\<SID>, user read only."""

    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(self.cleanup)
        self.sid = wp.current_user_sid()
        self.me = frozenset({self.sid})
        self.parent = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"

    def cleanup(self) -> None:
        # The data folder is read only for this (non-admin) user, its owner here: reset it first.
        subprocess.run(["icacls", str(self.base), "/reset", "/T", "/C", "/Q"], capture_output=True, check=False)
        shutil.rmtree(self.base, True)

    def test_folders_and_rights(self) -> None:
        leaf = wp.elevated_data_dir(self.base, self.sid, self.me, self.parent, self.sid)
        self.assertEqual(leaf, self.base / "Mr-Aurevo-X" / "Hub-Systeme" / "Data" / self.sid)
        self.assertEqual(wp.dacl_sddl(leaf), wp.DATA_LEAF_SDDL.format(sid=self.sid))
        self.assertEqual(
            wp.DATA_LEAF_SDDL, "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;{sid})"
        )
        with self.assertRaises(PermissionError):  # the user can only read it
            (leaf / "x.txt").write_bytes(b"x")
        self.assertEqual(wp.elevated_data_dir(self.base, self.sid, self.me, self.parent, self.sid), leaf)

    def test_link_on_the_way_is_refused(self) -> None:
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        (self.base / "Mr-Aurevo-X" / "Hub-Systeme").mkdir(parents=True)
        junction(self, self.base / "Mr-Aurevo-X" / "Hub-Systeme" / "Data", elsewhere)
        with self.assertRaises(wp.FolderError):
            wp.elevated_data_dir(self.base, self.sid, self.me, self.parent, self.sid)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_hub_data_dir(self) -> None:
        with (
            mock.patch.object(wp, "is_elevated", return_value=False),
            mock.patch.dict("os.environ", {"LOCALAPPDATA": str(self.base)}),
        ):
            self.assertEqual(wp.hub_data_dir(), self.base / "Mr-Aurevo-X" / "Hub-Systeme")
        with (
            mock.patch.object(wp, "is_elevated", return_value=True),
            mock.patch.object(wp, "_data_dir", None),
            mock.patch.object(wp, "elevated_data_dir", return_value=Path(r"C:\ProgramData\x")) as made,
        ):
            self.assertEqual(wp.hub_data_dir(), Path(r"C:\ProgramData\x"))
        made.assert_called_once_with()

    def test_write_protected_file_replaces_and_never_opens_a_left_file(self) -> None:
        target = self.base / "s.json"
        wp.write_protected_file(target, b"one")
        wp.write_protected_file(target, b"two")
        self.assertEqual(target.read_bytes(), b"two")
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["s.json"])
        with mock.patch.object(wp.secrets, "token_hex", return_value="fixed"):
            left = self.base / f"s.json.{wp.os.getpid()}.fixed.tmp"
            left.write_bytes(b"left")
            with self.assertRaises(FileExistsError):
                wp.write_protected_file(target, b"three")
        self.assertEqual(left.read_bytes(), b"left")
        self.assertEqual(target.read_bytes(), b"two")


@unittest.skipUnless(sys.platform == "win32", "Windows links")
class NoLinkTests(unittest.TestCase):
    """Files in folders a user program can change: read, deleted or renamed without following a link."""

    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.user = self.base / "user"
        self.user.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "keep.lnk").write_bytes(b"keep")

    def test_read(self) -> None:
        (self.user / "a").mkdir()
        (self.user / "a" / "s.json").write_bytes(b"{}")
        self.assertEqual(wp.read_file_no_link(self.user, ("a", "s.json"), 100), b"{}")
        self.assertIsNone(wp.read_file_no_link(self.user, ("a", "none.json"), 100))
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.user, ("a", "s.json"), 1)  # too big

    def test_read_refuses_a_junction_on_the_way(self) -> None:
        (self.outside / "s.json").write_bytes(b"{}")
        junction(self, self.user / "a", self.outside)
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.user, ("a", "s.json"), 100)

    def test_read_refuses_a_hard_link(self) -> None:
        (self.outside / "s.json").write_bytes(b"{}")
        (self.user / "a").mkdir()
        os.link(self.outside / "s.json", self.user / "a" / "s.json")
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.user, ("a", "s.json"), 100)

    def test_delete(self) -> None:
        (self.user / "x.lnk").write_bytes(b"x")
        wp.delete_file_no_link(self.user, "x.lnk")
        self.assertFalse((self.user / "x.lnk").exists())
        with self.assertRaises(FileNotFoundError):
            wp.delete_file_no_link(self.user, "x.lnk")

    def test_delete_refuses_a_junction_root(self) -> None:
        junction(self, self.user / "Recent", self.outside)
        with self.assertRaises(wp.FolderError):
            wp.delete_file_no_link(self.user / "Recent", "keep.lnk")
        self.assertEqual((self.outside / "keep.lnk").read_bytes(), b"keep")

    def test_delete_refuses_a_junction_above_the_root(self) -> None:
        (self.outside / "Recent").mkdir()
        (self.outside / "Recent" / "keep.lnk").write_bytes(b"keep")
        junction(self, self.user / "Roaming", self.outside)
        with self.assertRaises(wp.FolderError):
            wp.delete_file_no_link(self.user / "Roaming" / "Recent", "keep.lnk")
        self.assertTrue((self.outside / "Recent" / "keep.lnk").exists())

    def test_folder_swapped_for_a_junction_after_the_check(self) -> None:
        recent = self.user / "Recent"
        recent.mkdir()
        real = wp._root_final

        def check_then_swap(k, root):
            final = real(k, root)  # the check passes on the plain folder...
            recent.rmdir()  # ...then a program swaps it for a junction
            made = subprocess.run(["cmd", "/c", "mklink", "/J", str(recent), str(self.outside)], capture_output=True)
            if made.returncode != 0:
                self.skipTest("junction not available")
            return final

        with mock.patch.object(wp, "_root_final", side_effect=check_then_swap), self.assertRaises(wp.FolderError):
            wp.delete_file_no_link(recent, "keep.lnk")
        self.assertEqual((self.outside / "keep.lnk").read_bytes(), b"keep")
        os.rmdir(recent)

    def test_delete_refuses_folders_and_bad_names(self) -> None:
        (self.user / "d.lnk").mkdir()
        with self.assertRaises(OSError):  # a folder is never opened as a file
            wp.delete_file_no_link(self.user, "d.lnk")
        self.assertTrue((self.user / "d.lnk").is_dir())
        for name in ("..\\outside\\keep.lnk", "../outside/keep.lnk", "C:keep.lnk", "..", ""):
            with self.subTest(name=name), self.assertRaises(wp.FolderError):
                wp.delete_file_no_link(self.user, name)
        self.assertTrue((self.outside / "keep.lnk").exists())

    def test_delete_of_a_hard_link_keeps_the_other_name(self) -> None:
        os.link(self.outside / "keep.lnk", self.user / "h.lnk")
        wp.delete_file_no_link(self.user, "h.lnk")
        self.assertEqual((self.outside / "keep.lnk").read_bytes(), b"keep")

    def test_rename(self) -> None:
        (self.user / "a.lnk").write_bytes(b"a")
        wp.rename_file_no_link(self.user, "a.lnk", "a.lnk.disabled")
        self.assertEqual((self.user / "a.lnk.disabled").read_bytes(), b"a")
        self.assertFalse((self.user / "a.lnk").exists())
        self.assertFalse((Path.cwd() / "a.lnk.disabled").exists())  # never resolved against the cwd
        (self.user / "a.lnk").write_bytes(b"new")
        with self.assertRaises(OSError):  # an existing name is never replaced
            wp.rename_file_no_link(self.user, "a.lnk", "a.lnk.disabled")
        self.assertEqual((self.user / "a.lnk.disabled").read_bytes(), b"a")
        for bad in ("..\\x.lnk", "sub\\x.lnk", "C:x.lnk"):
            with self.subTest(bad=bad), self.assertRaises(wp.FolderError):
                wp.rename_file_no_link(self.user, "a.lnk", bad)

    def test_rename_refuses_a_junction_root(self) -> None:
        junction(self, self.user / "Startup", self.outside)
        with self.assertRaises(wp.FolderError):
            wp.rename_file_no_link(self.user / "Startup", "keep.lnk", "keep.lnk.disabled")
        self.assertEqual(sorted(p.name for p in self.outside.iterdir()), ["keep.lnk"])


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
        (folder / "planted.json").write_bytes(b"x")
        with (
            mock.patch.object(wp, "take_over_dir") as took,
            mock.patch.object(wp, "owner_sid", side_effect=[self.sid, "S-1-5-32-544"]),
        ):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid, self.sid)
        took.assert_called_once_with(folder, self.sddl, self.sid, self.sid)
        # What a program of the user had put there is never used: kept aside, in a new folder.
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual([p.read_bytes() for p in self.base.glob("x.old-*/planted.json")], [b"x"])
        with (
            mock.patch.object(wp, "take_over_dir"),
            mock.patch.object(wp, "owner_sid", return_value=self.sid),
            self.assertRaises(wp.FolderError),
        ):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid, self.sid)  # still not admin-owned
        with self.assertRaises(wp.FolderError):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS)  # no user given: refused


if __name__ == "__main__":
    unittest.main()
