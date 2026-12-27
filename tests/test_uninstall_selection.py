# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""SystemClean uninstalls or purges the line the user confirmed, and nothing else.

The real Invoke-WinCleanApi.ps1 branch runs with the search and the action replaced: nothing on
this PC is uninstalled or deleted.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "backend" / "tools" / "winclean_runtime" / "api" / "Invoke-WinCleanApi.ps1"
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from tools.processguard import servicex  # noqa: E402

STUBS = r"""
$ErrorActionPreference = 'Stop'
$script:done = @(); $script:fail = $null; $LogPath = $null; $Log = $null
function Fail($m) { $script:fail = [string]$m }
function Ok($d) { }
function Item($n, $p) { [PSCustomObject]@{ Name = $n; Path = $p; Kind = 'Folder'; Verdict = 'Safe'; Bytes = 0 } }
function Find-WinCleanInstalledApps { @((Item 'Alpha' $null), (Item 'Beta' $null)) }
function Find-WinCleanLeftovers { @((Item 'a' 'C:\X\a'), (Item 'b' 'C:\X\b')) }
function Invoke-WinCleanOfficialUninstall { param($App) $script:done += $App.Name; @{ Success = $true; Message = 'ok' } }
function Test-WinCleanAdminOnlyHit { param($Path) $true }
function Remove-WinCleanLeftoverHits { param($Hits) $script:done += @($Hits | ForEach-Object { $_.Path }); @{ Removed = 1; Skipped = 0; Failed = 0 } }
"""


def branch(action: str) -> str:
    text = API.read_text(encoding="utf-8-sig")
    found = re.search(rf"\n( +)'{action}' \{{\n(.*?)\n\1\}}", text.replace("\r\n", "\n"), re.S)
    assert found, action
    return found.group(2)


@unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
class Selection(unittest.TestCase):
    def run_all(self, action: str, payloads: list[dict]) -> list[dict]:
        cases = json.dumps(payloads).replace("'", "''")
        script = STUBS + f"""
$out = @()
foreach ($p in (ConvertFrom-Json '{cases}')) {{
  $script:done = @(); $script:fail = $null
  switch ('x') {{ 'x' {{ {branch(action)} }} }}
  $out += @{{ done = @($script:done); fail = $script:fail }}
}}
ConvertTo-Json -Depth 4 -Compress -InputObject @($out)
"""
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "case.ps1"
            file.write_text(script, encoding="utf-8-sig")
            res = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                  "-File", str(file)], capture_output=True, text=True, timeout=60,
                                 creationflags=0x08000000)
        self.assertTrue(res.stdout.strip(), res.stderr)
        return json.loads(res.stdout.strip().splitlines()[-1])

    def check(self, action: str, names: list[str]) -> None:
        first, second, moved, unnamed, nothing = self.run_all(action, [
            {"keyword": "abc", "picks": [0], "names": [names[0]]},
            {"keyword": "abc", "picks": [1], "names": [names[1]]},
            {"keyword": "abc", "picks": [0], "names": [names[1]]},
            {"keyword": "abc", "picks": [0]},
            {"keyword": "abc"},
        ])
        self.assertEqual((first["done"], first["fail"]), ([names[0]], None))
        self.assertEqual((second["done"], second["fail"]), ([names[1]], None))
        for refused in (moved, unnamed, nothing):
            self.assertEqual(refused["done"], [])
            self.assertTrue(refused["fail"])

    def test_official_uninstall(self) -> None:
        self.check("officialUninstall", ["Alpha", "Beta"])

    def test_purge(self) -> None:
        self.check("purgeLeftovers", ["C:\\X\\a", "C:\\X\\b"])


class ServiceNames(unittest.TestCase):
    def test_wildcards_are_refused(self) -> None:
        with unittest.mock.patch.object(servicex.subprocess, "run") as run:
            for name in ("WinDef*", "WinDefen?", "WinDefen[d]"):
                self.assertFalse(servicex.service_action(name, "stop")["ok"])
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
