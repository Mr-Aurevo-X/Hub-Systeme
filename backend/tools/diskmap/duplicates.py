# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""DuplicateFinder logic — size twins then SHA-256."""
from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable


from .bigfiles import _path_forbidden, recycle_paths

_MAX_FILES = 3000
_CHUNK = 1024 * 1024


def _fmt_bytes(n: int) -> str:
    units = ("o", "Ko", "Mo", "Go", "To")
    v = float(max(0, n))
    for u in units:
        if v < 1024 or u == units[-1]:
            if u == "o":
                return f"{int(v)} {u}"
            return f"{v:.1f} {u}"
        v /= 1024
    return f"{n} o"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(_CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def scan_duplicates(
    folder: str,
    on_progress: Callable[[int, str, str], None] | None = None,
) -> dict[str, Any]:
    def prog(percent: int, phase: str, detail: str = "") -> None:
        if on_progress is not None:
            on_progress(max(0, min(99, int(percent))), phase, detail)

    root = Path(folder or "")
    if not root.is_dir():
        return {"ok": False, "error": "Dossier introuvable"}

    by_size: dict[int, list[Path]] = defaultdict(list)
    scanned = 0
    capped = False
    prog(0, "walk", "0")
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if scanned >= _MAX_FILES:
                capped = True
                break
            fp = Path(dirpath) / name
            try:
                if not fp.is_file():
                    continue
                size = fp.stat().st_size
                by_size[size].append(fp)
                scanned += 1
                if scanned % 25 == 0 or scanned == 1:
                    pct = int(50 * scanned / _MAX_FILES) if _MAX_FILES else 0
                    prog(pct, "walk", f"{scanned}/{_MAX_FILES}")
            except (PermissionError, OSError):
                continue
        if scanned >= _MAX_FILES:
            capped = True
            break

    prog(50, "hash", "0")
    twin_paths: list[tuple[int, Path]] = []
    for size, paths in by_size.items():
        if len(paths) >= 2:
            for p in paths:
                twin_paths.append((size, p))
    total_twins = len(twin_paths)

    groups: list[dict[str, Any]] = []
    hashed = 0
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for p in paths:
            try:
                digest = _sha256_file(p)
                by_hash[digest].append(p)
            except (PermissionError, OSError):
                pass
            hashed += 1
            if total_twins > 0 and (hashed % 5 == 0 or hashed == total_twins or hashed == 1):
                pct = 50 + int(49 * hashed / total_twins)
                prog(pct, "hash", f"{hashed}/{total_twins}")
        for digest, same in by_hash.items():
            if len(same) < 2:
                continue
            files = [
                {
                    "path": str(p),
                    "name": p.name,
                    "size": size,
                    "sizeLabel": _fmt_bytes(size),
                }
                for p in same
            ]
            groups.append(
                {
                    "hash": digest,
                    "size": size,
                    "sizeLabel": _fmt_bytes(size),
                    "count": len(files),
                    "files": files,
                }
            )

    groups.sort(key=lambda g: (-g["size"], -g["count"], g["hash"]))
    return {
        "ok": True,
        "folder": str(root),
        "scanned": scanned,
        "capped": capped,
        "maxFiles": _MAX_FILES,
        "groups": groups,
        "groupCount": len(groups),
    }


def _check_trash(path: Path) -> str | None:
    forbidden = _path_forbidden(path)
    if forbidden:
        return forbidden
    if not path.exists():
        return "Chemin introuvable"
    return None


def trash_one(path: Path) -> tuple[bool, str | None]:
    """To the Recycle Bin without admin rights (bigfiles.recycle_paths)."""
    err = _check_trash(path)
    if err:
        return False, err
    err = recycle_paths([path]).get(str(path))
    return err is None, err


def trash_paths(paths: list[str]) -> dict[str, Any]:
    if not isinstance(paths, list):
        return {"ok": False, "error": "Liste de chemins invalide"}
    trashed: list[str] = []
    errors: list[dict[str, str]] = []
    seen: set[str] = set()
    ready: dict[str, str] = {}
    for raw in paths:
        path_str = str(raw or "").strip()
        if not path_str or path_str in seen:
            continue
        seen.add(path_str)
        err = _check_trash(Path(path_str))
        if err:
            errors.append({"path": path_str, "error": err})
        else:
            ready[str(Path(path_str))] = path_str
    # One worker without admin rights for the whole list.
    for key, err in recycle_paths([Path(k) for k in ready]).items():
        path_str = ready.get(key, key)
        if err is None:
            trashed.append(path_str)
        else:
            errors.append({"path": path_str, "error": err})
    return {
        "ok": len(errors) == 0,
        "trashed": trashed,
        "count": len(trashed),
        "errors": errors,
        "error": errors[0]["error"] if errors else None,
    }
