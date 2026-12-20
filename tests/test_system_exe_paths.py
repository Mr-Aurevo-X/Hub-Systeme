# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The hub runs as admin: Windows programs are started by their full System32 path, never by
a short name that Windows would also look up in the current folder and on PATH."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import metrics_server  # noqa: E402
from tools.diskmap import diskhealth  # noqa: E402
from tools.powerplan import batteryreport  # noqa: E402
from tools.sysinspect import driver_view  # noqa: E402

# A launch list whose first item is a bare program name, e.g. ["powershell", ...
_BARE_LAUNCH = re.compile(
    r'(?:\[\s*|cmd\s*=\s*\[\s*)"(powershell|powershell\.exe|powercfg|powercfg\.exe|cmd|cmd\.exe|'
    r'schtasks|reg|sc|netsh|wevtutil)"\s*,'
)
# Any subprocess call whose program is a bare file name, e.g. subprocess.run(["logoff", ...
_BARE_CALL = re.compile(r'subprocess\.(?:run|Popen|call|check_call|check_output)\(\s*\[\s*"([A-Za-z0-9_.-]+)"')


def test_no_bare_program_name_in_launch_lists():
    hits = []
    for path in BACKEND.rglob("*.py"):
        if "vendor" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in [*_BARE_LAUNCH.finditer(text), *_BARE_CALL.finditer(text)]:
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{path.relative_to(ROOT)}:{line} {m.group(1)}")
    assert not hits, hits


def test_helpers_return_full_system32_paths():
    for fn in (metrics_server._powershell_exe, diskhealth._powershell_exe, driver_view._powershell_exe):
        exe = fn()
        assert os.path.isabs(exe) and exe.lower().endswith(r"windowspowershell\v1.0\powershell.exe")
    powercfg = batteryreport._system_exe("powercfg.exe")
    assert os.path.isabs(powercfg) and powercfg.lower().endswith(r"system32\powercfg.exe")
