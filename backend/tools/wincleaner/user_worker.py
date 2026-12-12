# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""SystemClean's worker without admin rights: every delete in the user's own files.

The Hub runs as administrator. A folder the user can write to (Temp, caches, Downloads,
Recent, the Recycle Bin…) can hold a junction that an elevated delete would walk through,
and PowerShell works by path, so checking first leaves a race. These deletes are made by
``api/Invoke-WinCleanUserApi.ps1``, started with the desktop's own token (see
``unelevated.start_as_user``): a junction there can only lead to what the user may delete
anyway. The request goes in on stdin and the answer comes back on stdout, never through a
file. The answer comes from a process without admin rights: it is only shown and counted,
never acted on with admin rights.

If that process cannot be started, nothing is deleted in those folders and the caller gets
``unavailable``: the Hub never does these deletes as administrator instead.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

_BACKEND = Path(__file__).resolve().parents[2]  # backend/
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

import unelevated  # noqa: E402

MAX_ANSWER = 16 * 1024 * 1024
UNAVAILABLE_KEY = "scUserWorkerUnavailable"
UNAVAILABLE_ERROR = (
    "Fichiers de votre compte non nettoyés : le Hub n'a pas pu lancer son processus sans droits "
    "admin (Explorateur Windows arrêté, Hub lancé par un autre compte ou contrôle de compte "
    "d'utilisateur désactivé). Le Hub ne les nettoie jamais en administrateur à sa place."
)


def worker_script() -> Path:
    return Path(__file__).resolve().parent.parent / "winclean_runtime" / "api" / "Invoke-WinCleanUserApi.ps1"


def powershell_exe() -> str:
    return os.path.join(unelevated.windows_dir(), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def worker_argv() -> list[str]:
    return [
        powershell_exe(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-File", str(worker_script()),
    ]


def unavailable(reason: str = "") -> dict[str, Any]:
    return {
        "ok": False, "unavailable": True, "errorKey": UNAVAILABLE_KEY,
        "error": UNAVAILABLE_ERROR, "reason": reason, "data": None,
    }


def parse_answer(out: bytes, err: bytes, code: int) -> dict[str, Any]:
    """The worker's JSON answer, or an error. Only its shape is checked: it is display data."""
    text = out.decode("utf-8", errors="replace").lstrip("﻿").strip()
    if not text:
        detail = err.decode("utf-8", errors="replace").strip()[:400]
        return {"ok": False, "error": detail or f"Processus utilisateur : réponse vide (code {code})", "data": None}
    try:
        ans = json.loads(text)
    except json.JSONDecodeError:
        return {"ok": False, "error": f"Processus utilisateur : réponse illisible : {text[:200]}", "data": None}
    if not isinstance(ans, dict) or not isinstance(ans.get("ok"), bool):
        return {"ok": False, "error": "Processus utilisateur : réponse inattendue", "data": None}
    log = ans.get("log")
    ans["log"] = [str(x)[:1000] for x in log[:2000]] if isinstance(log, list) else []
    return ans


def call(action: str, payload: dict | None = None, *, timeout: float = 3600.0,
         on_start: Callable[[Any], None] | None = None) -> dict[str, Any]:
    """Run one worker action without admin rights and return its answer."""
    script = worker_script()
    if not script.is_file():
        return {"ok": False, "error": f"Script introuvable : {script}", "data": None}
    request = json.dumps({"action": action, "payload": payload or {}}, ensure_ascii=False).encode("utf-8")
    try:
        code, out, err = unelevated.run_as_user(
            worker_argv(), request, timeout=timeout, max_output=MAX_ANSWER, on_start=on_start
        )
    except unelevated.UnelevatedUnavailable as exc:
        return unavailable(str(exc))
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Timeout (opération trop longue)", "data": None}
    except OSError as exc:
        return {"ok": False, "error": str(exc), "data": None}
    return parse_answer(out, err, code)


def count(value: Any) -> int:
    """A counter from the worker's answer, as a sane non-negative integer."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    return min(max(n, 0), 1 << 50)
