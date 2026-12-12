# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""SystemClean's cleanup, run as administrator, never deletes through a junction or link.

Roots come from Windows (GetSystemDirectory) and HKLM ProfileList, never from the
environment; a root, or a folder above it, that is a junction is refused; a nested link
is removed as a link; the fallback after a failed delete never walks a link.
The real PowerShell modules are run on folders created in the test temp folder.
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

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "backend" / "tools" / "winclean_runtime" / "modules"


def ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class CleanupLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(self.cleanup)
        self.home = self.base / "profile"  # stands for the user's profile folder
        self.outside = self.base / "outside"
        (self.outside / "sub").mkdir(parents=True)
        (self.outside / "keep.txt").write_bytes(b"keep")
        (self.outside / "sub" / "keep2.txt").write_bytes(b"keep")
        self.home.mkdir()

    def cleanup(self) -> None:
        for p in self.base.rglob("*"):
            try:
                if p.is_dir() and (p.is_junction() or p.is_symlink()):
                    subprocess.run(["attrib", "-R", str(p)], capture_output=True, check=False)
                    os.rmdir(p)
            except OSError:
                pass
        shutil.rmtree(self.base, True)

    def run_ps(self, body: str, *, bases: bool = True) -> object:
        lines = [
            "$ErrorActionPreference = 'Stop'",
            f". {ps_quote(MODULES / 'Core.ps1')}",
            f". {ps_quote(MODULES / 'Cleanup.Cleaner.ps1')}",
            f". {ps_quote(MODULES / 'Cleanup.Scanner.ps1')}",
            "function Get-WinCleanUserExclusions { @() }",
        ]
        if bases:
            win = os.path.dirname(os.environ.get("SystemRoot", r"C:\Windows") + "\\x")
            lines.append(f"$script:WinCleanTrustedBases = @({ps_quote(win)}, {ps_quote(self.home)})")
        lines.append(body)
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "\n".join(lines)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        text = out.stdout.strip().splitlines()
        return json.loads(text[-1]) if text else None

    def junction(self, link: Path, target: Path) -> None:
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, check=False)
        if made.returncode != 0:
            self.skipTest("junction not available")

    def assert_outside_intact(self) -> None:
        self.assertEqual((self.outside / "keep.txt").read_bytes(), b"keep")
        self.assertEqual((self.outside / "sub" / "keep2.txt").read_bytes(), b"keep")

    def test_bases_ignore_the_environment(self) -> None:
        got = self.run_ps(
            "$env:WINDIR = 'D:\\fake-win'; $env:USERPROFILE = 'D:\\fake-home'; $env:SystemDrive = 'Q:'\n"
            "Get-WinCleanTrustedBases | ConvertTo-Json -Compress",
            bases=False,
        )
        system_dir = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        self.assertEqual(got[0].lower(), os.path.dirname(system_dir).lower())
        self.assertEqual(len(got), 2)
        self.assertTrue(Path(got[1]).is_dir())
        self.assertNotIn("fake", got[1].lower())
        self.assertFalse(got[1].lower().startswith("q:"))

    def test_safe_root(self) -> None:
        plain = self.home / "AppData" / "Local" / "Temp"
        plain.mkdir(parents=True)
        self.junction(self.home / "AppData" / "Local" / "NVIDIA", self.outside)
        self.junction(self.home / "Roaming", self.outside)
        cases = {
            "plain": (plain, True),
            "junction root": (self.home / "AppData" / "Local" / "NVIDIA", False),
            "junction above": (self.home / "Roaming" / "sub", False),
            "outside the bases": (self.outside, False),
            "the profile itself": (self.home, False),
            "dot-dot out": (self.home / ".." / "outside", False),
            "missing below a plain folder": (plain / "none", True),
        }
        body = "$r = [ordered]@{}\n" + "\n".join(
            f"$r[{ps_quote(k)}] = [bool](Test-WinCleanSafeRoot -Path {ps_quote(p)})" for k, (p, _) in cases.items()
        ) + "\n$r | ConvertTo-Json -Compress"
        got = self.run_ps(body)
        self.assertEqual(got, {k: v for k, (_, v) in cases.items()})

    def test_directory_contents_refuse_a_junction_root(self) -> None:
        self.junction(self.home / "DXCache", self.outside)
        self.run_ps(f"Clear-WinCleanDirectoryContents -Path {ps_quote(self.home / 'DXCache')} | Out-Null; 'null'")
        self.assert_outside_intact()

    def test_directory_contents_refuse_a_junction_above(self) -> None:
        (self.outside / "Cache").mkdir()
        (self.outside / "Cache" / "x.bin").write_bytes(b"x")
        self.junction(self.home / "discord", self.outside)
        self.run_ps(f"Clear-WinCleanDirectoryContents -Path {ps_quote(self.home / 'discord' / 'Cache')} | Out-Null; 'null'")
        self.assertTrue((self.outside / "Cache" / "x.bin").exists())

    def test_plain_root_is_cleaned_and_a_nested_link_removed_as_a_link(self) -> None:
        temp = self.home / "Temp"
        (temp / "a" / "b").mkdir(parents=True)
        (temp / "a" / "b" / "f.tmp").write_bytes(b"x")
        (temp / "g.tmp").write_bytes(b"x")
        self.junction(temp / "a" / "link", self.outside)
        self.run_ps(f"Clear-WinCleanDirectoryContents -Path {ps_quote(temp)} | Out-Null; 'null'")
        self.assertTrue(temp.is_dir())
        self.assertEqual(list(temp.iterdir()), [])
        self.assert_outside_intact()

    def test_fallback_never_walks_a_link_whose_delete_failed(self) -> None:
        temp = self.home / "Temp"
        temp.mkdir()
        link = temp / "planted"
        self.junction(link, self.outside)
        # The junction's own delete fails (locked, denied...): the item-by-item fallback runs.
        self.run_ps(
            "$orig = ${function:Remove-WinCleanTree}\n"
            "function Remove-WinCleanTree { param([string]$Path) "
            f"if ($Path -eq {ps_quote(link)}) {{ throw 'locked' }}; & $orig -Path $Path }}\n"
            f"Remove-WinCleanItemSafe -Path {ps_quote(link)} | Out-Null; 'null'"
        )
        self.assert_outside_intact()
        self.assertTrue(link.exists())

    def test_fallback_still_cleans_a_plain_folder(self) -> None:
        folder = self.home / "Temp" / "busy"
        (folder / "d").mkdir(parents=True)
        (folder / "a.tmp").write_bytes(b"x")
        (folder / "d" / "b.tmp").write_bytes(b"x")
        self.run_ps(
            "$orig = ${function:Remove-WinCleanTree}\n"
            "function Remove-WinCleanTree { param([string]$Path) "
            f"if ($Path -eq {ps_quote(folder)}) {{ throw 'locked' }}; & $orig -Path $Path }}\n"
            f"Remove-WinCleanItemSafe -Path {ps_quote(folder)} | Out-Null; 'null'"
        )
        self.assertEqual(list(folder.iterdir()), [])

    def test_aged_files_refuse_a_junction_root(self) -> None:
        old = self.outside / "old.bin"
        old.write_bytes(b"x")
        os.utime(old, (1_000_000_000, 1_000_000_000))
        self.junction(self.home / "Downloads", self.outside)
        self.run_ps(f"Clear-WinCleanAgedFiles -Path {ps_quote(self.home / 'Downloads')} -MaxAgeDays 30 | Out-Null; 'null'")
        self.assertTrue(old.exists())

    def test_aged_files_in_a_plain_root(self) -> None:
        dl = self.home / "Downloads"
        dl.mkdir()
        old = dl / "old.bin"
        old.write_bytes(b"x")
        os.utime(old, (1_000_000_000, 1_000_000_000))
        (dl / "new.bin").write_bytes(b"x")
        self.run_ps(f"Clear-WinCleanAgedFiles -Path {ps_quote(dl)} -MaxAgeDays 30 | Out-Null; 'null'")
        self.assertFalse(old.exists())
        self.assertTrue((dl / "new.bin").exists())


if __name__ == "__main__":
    unittest.main()
