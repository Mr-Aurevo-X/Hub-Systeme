# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X
"""When UAC is refused the hub says why in a box (the exe has no console), in French and English."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import host  # noqa: E402


class AdminRefusedTest(unittest.TestCase):
    def test_refused_elevation_shows_a_bilingual_message_then_exits(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "HUB_CAPTURE"}
        box = mock.Mock()
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(host, "is_admin", return_value=False), \
                mock.patch.object(host, "_relaunch_as_admin", return_value=False), \
                mock.patch.object(host, "_parse_args", return_value=mock.Mock(view="")), \
                mock.patch.object(host, "harden_child_env", create=True), \
                mock.patch.object(host, "_trust_windows_tools", create=True), \
                mock.patch.object(host, "_run_helper", create=True, return_value=None), \
                mock.patch("ctypes.windll", create=True) as windll:
            windll.user32.MessageBoxW = box
            with self.assertRaises(SystemExit) as ctx:
                host.main()
        self.assertNotEqual(ctx.exception.code, 0)
        box.assert_called_once()
        text = box.call_args.args[1]
        self.assertIn("droits administrateur", text)
        self.assertIn("administrator rights", text)


if __name__ == "__main__":
    unittest.main()
