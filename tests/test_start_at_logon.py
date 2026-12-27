# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""Start at logon works when the PC and the account have the same name."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from tools.startupx import cronlocal  # noqa: E402

STUBS = """
function New-ScheduledTaskAction { param($Execute, $Argument) }
function New-ScheduledTaskTrigger { param([switch]$AtLogOn) }
function New-ScheduledTaskPrincipal { param($UserId, $LogonType) if ($UserId -notmatch '^[^\\\\]+\\\\[^\\\\]+$') { throw "ambiguous: $UserId" } }
function Register-ScheduledTask { param($TaskName, $Action, $Trigger, $Principal, [switch]$Force) }
"""


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class StartAtLogon(unittest.TestCase):
    def test_the_account_is_named_with_its_pc(self) -> None:
        """No task is created: the Task Scheduler commands are replaced."""
        real = subprocess.run

        def run(argv, **kw):
            return real([*argv[:-1], STUBS + argv[-1]], **kw)

        with mock.patch.object(cronlocal.subprocess, "run", side_effect=run):
            res = cronlocal.create_at_logon("Test", r"C:\Windows\System32\where.exe", "/?")
        self.assertEqual(res, {"ok": True, "name": "Test"})


if __name__ == "__main__":
    unittest.main()
