# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Title bar: the Hub's name then its version, without brackets, "MX" or the old publisher name."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from backend import hub_update

UI = Path(__file__).resolve().parent.parent / "ui"


class TitleBar(unittest.TestCase):
    def test_name_then_version(self):
        self.assertEqual(hub_update.title_with_version("PC Command", "v1.2.3"), "PC Command 1.2.3")
        self.assertEqual(hub_update.title_with_version("PC Command", None), "PC Command")

    def test_version_on_every_view(self):
        app = (UI / "app.js").read_text(encoding="utf-8")
        self.assertIn('const HUB_NAME = "PC Command | System";', app)
        self.assertIn("`${HUB_NAME} ${appVersion}` : HUB_NAME", app)
        # A module or segment comes after the version, in brackets.
        self.assertIn("`${homeTitle()} [${segmentLabel}]`", app)
        self.assertIn("(TITLES[viewId] || HUB_NAME).replace(HUB_NAME, homeTitle())", app)
        self.assertIn('version.className = "hub-tool-version";', app)
        self.assertIn("window.PcToolChrome?.refresh();", app)  # title set before the bar exists
        # A late version refreshes the current title.
        self.assertIn("await setTitle(currentView, currentSegment);", app)
        self.assertIn(".hub-tool-version", (UI / "hub.css").read_text(encoding="utf-8"))

    def test_no_mx_or_old_name(self):
        page = (UI / "index.html").read_text(encoding="utf-8")
        title = re.search(r'data-tool-title="([^"]*)"', page).group(1)
        self.assertNotRegex(title, r"MX|Mr-Aurevo")
        for name in ("i18n.js", "suite-boot.js"):
            text = (UI / name).read_text(encoding="utf-8")
            shown = [line for line in text.splitlines()
                     if not line.lstrip().startswith(("*", "//")) and "github.com" not in line
                     and "%LOCALAPPDATA%" not in line]
            self.assertNotRegex("\n".join(shown), r"Mr-Aurevo-X|\bMX\b", name)


if __name__ == "__main__":
    unittest.main()
