# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""RecentFiles — Windows Recent .lnk list / clear (complements Traces)."""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any

import unelevated
from security import ps_quote_escape


def _powershell_exe() -> str:
    """Full System32 path: the hub runs as admin and must never start a powershell.exe
    found in the current folder or on PATH."""
    from security import powershell_exe

    return powershell_exe()

def _ps_json(script: str, timeout: int = 90):
    import json
    import subprocess
    proc = subprocess.run(
        [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0 and not out:
        raise RuntimeError(err or f"PowerShell exit {proc.returncode}")
    if not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"raw": out, "stderr": err, "returncode": proc.returncode}


def _normalize_rows(data):
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    return list(data)


def recent_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Recent"

def list_recent_files() -> dict[str, Any]:
    try:
        rd = recent_dir()
        script = rf"""
$ErrorActionPreference = 'Stop'
$dir = '{ps_quote_escape(str(rd))}'
if (-not (Test-Path -LiteralPath $dir)) {{ @() | ConvertTo-Json -Compress; exit 0 }}
$sh = New-Object -ComObject WScript.Shell
$items = @()
Get-ChildItem -LiteralPath $dir -Filter '*.lnk' -File | Sort-Object LastWriteTime -Descending | ForEach-Object {{
  $target = ''
  try {{ $target = [string]$sh.CreateShortcut($_.FullName).TargetPath }} catch {{ $target = '' }}
  $items += [pscustomobject]@{{
    name = [string]$_.Name
    lnkPath = [string]$_.FullName
    target = $target
    modified = $_.LastWriteTime.ToString('o')
  }}
}}
$items | ConvertTo-Json -Compress -Depth 4
"""
        data = _ps_json(script)
        rows = _normalize_rows(data)
        return {"ok": True, "items": rows, "count": len(rows), "recentDir": str(rd)}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": [], "count": 0}

def open_target(path: str) -> dict[str, Any]:
    try:
        from security import safe_open_path

        safe, err = safe_open_path(path, deny_exec=True)
        if safe is None:
            return {"ok": False, "error": err or "Chemin refuse"}
        if safe.is_dir():
            folder = unelevated.existing_dir(safe)
            if folder is None:
                return {"ok": False, "error": "Chemin refuse"}
            unelevated.open_with_shell(str(folder))
            return {"ok": True, "mode": "folder"}
        mode = unelevated.open_document(safe)
        if mode is None:
            return {"ok": False, "error": "Chemin refuse"}
        return {"ok": True, "mode": mode}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

def clear_recent() -> dict[str, Any]:
    """Delete the shortcuts in Recent without admin rights (user_worker): Recent is the user's
    folder, where a junction could lead an elevated delete elsewhere."""
    from tools.wincleaner import user_worker

    res = user_worker.call("clearRecent", timeout=600)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "Échec", "errorKey": res.get("errorKey") or ""}
    return {"ok": True, "deleted": user_worker.count((res.get("data") or {}).get("deleted"))}
