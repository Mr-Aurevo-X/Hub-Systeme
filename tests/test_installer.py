# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The setup's "Launch" box starts the Hub as the user, not with the setup's admin token.

Without runasoriginaluser, the [Run] line started after installation inherits the elevated
setup's token and environment. With it, the Hub starts as the user who ran the setup and asks
for admin rights itself (UAC), from its own manifest.
Run: .venv\\Scripts\\python -m unittest discover -s tests
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


if __name__ == "__main__":
    unittest.main()
