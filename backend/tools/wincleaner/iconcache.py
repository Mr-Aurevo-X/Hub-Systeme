# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""IconCache — rebuild Explorer icon cache.

The Hub runs as administrator: the cache files sit in the user's own folders, so each
is deleted on a handle opened without following a link, in folders taken from the
user's profile as HKLM ProfileList gives it (not %LOCALAPPDATA%, which the user sets).
ie4uinit and Explorer are started again without admin rights.
"""
from __future__ import annotations

import fnmatch
import os
import time
from pathlib import Path
from typing import Any

import psutil

import admin_folders
import unelevated

PATTERNS = ("iconcache_*.db", "thumbcache_*.db")


def cache_files(local: Path) -> list[tuple[Path, str]]:
    """(folder, name) of each icon or thumbnail cache file to delete."""
    files: list[tuple[Path, str]] = []
    if (local / "IconCache.db").is_file():
        files.append((local, "IconCache.db"))
    explorer = local / "Microsoft" / "Windows" / "Explorer"
    try:
        names = sorted(e.name for e in os.scandir(explorer) if e.is_file(follow_symlinks=False))
    except OSError:
        names = []
    files.extend((explorer, n) for n in names if any(fnmatch.fnmatch(n.lower(), pat) for pat in PATTERNS))
    return files


def rebuild_icon_cache() -> dict[str, Any]:
    try:
        log: list[str] = []
        local = admin_folders.user_profile_dir() / "AppData" / "Local"
        for proc in psutil.process_iter(["name"]):
            if (proc.info.get("name") or "").lower() == "explorer.exe":
                try:
                    proc.kill()
                except psutil.Error:
                    pass
        time.sleep(0.8)
        for folder, name in cache_files(local):
            try:
                admin_folders.delete_file_no_link(folder, name)
                log.append(f"deleted {folder / name}")
            except OSError as exc:
                log.append(f"skip {folder / name} : {exc}")
        system32 = Path(unelevated.windows_dir()) / "System32"
        try:
            pid = unelevated.spawn([str(system32 / "ie4uinit.exe"), "-show"])
            try:
                psutil.Process(pid).wait(timeout=30)
            except (psutil.Error, psutil.TimeoutExpired):
                pass
            log.append("ie4uinit -show")
        except OSError:
            log.append("ie4uinit skip")
        unelevated.spawn([str(Path(unelevated.windows_dir()) / "explorer.exe")])
        log.append("explorer restarted")
        return {"ok": True, "output": "\n".join(log)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
