# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The setup's "Launch" box starts the Hub as the user, not with the setup's admin token.

Without runasoriginaluser, the [Run] line started after installation inherits the elevated
setup's token and environment. With it, the Hub starts as the user who ran the setup and asks
for admin rights itself (UAC), from its own manifest.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import hub_update  # noqa: E402


def run_lines() -> list[str]:
    """Entries of the [Run] sections of the installer scripts."""
    lines: list[str] = []
    for iss in sorted((ROOT / "installer").glob("*.iss")):
        section = ""
        for line in iss.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped.lower()
            elif section == "[run]" and stripped.lower().startswith("filename:"):
                lines.append(stripped)
    return lines


def flags(line: str) -> set[str]:
    m = re.search(r"\bFlags:\s*([^;]*)", line, re.IGNORECASE)
    return set(m.group(1).lower().split()) if m else set()


class InstallerRun(unittest.TestCase):
    def test_launch_box_starts_the_hub_as_the_original_user(self) -> None:
        launch = [line for line in run_lines() if "postinstall" in flags(line)]
        self.assertTrue(launch, "no postinstall [Run] line found")
        for line in launch:
            with self.subTest(line=line):
                self.assertIn("runasoriginaluser", flags(line))
                self.assertIn("shellexec", flags(line))  # so the Hub's manifest can ask for UAC
                self.assertNotIn("runascurrentuser", flags(line))


class InstalledVersion(unittest.TestCase):
    """The installed Hub reads version.json next to its exe before any older stamp in %LOCALAPPDATA%."""

    def test_setup_installs_version_json_next_to_the_exe(self) -> None:
        cfg = json.loads((ROOT / "installer" / "installer.json").read_text(encoding="utf-8"))
        self.assertIn("version.json", cfg["extraFiles"])

    def test_stamp_next_to_the_exe_wins_over_an_old_one(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            exe_dir = Path(d) / "Program Files" / "Hub-Systeme"
            old = Path(d) / "Local" / hub_update.HUB_INSTALL_DIR
            for folder, tag in ((exe_dir, "v9.9.9"), (old, "v1.0.0")):
                folder.mkdir(parents=True)
                (folder / "version.json").write_text(json.dumps({"suiteVersion": tag}), encoding="utf-8")
            with mock.patch.object(hub_update, "localappdata_root", return_value=Path(d) / "Local"), \
                    mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "executable", str(exe_dir / "Launch-Hub-Systeme.exe")):
                self.assertEqual(hub_update.get_local_suite_version(exe_dir), "v9.9.9")


if __name__ == "__main__":
    unittest.main()
