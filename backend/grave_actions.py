# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X

"""Serious actions of this Hub: each one also needs a Yes in a Windows box (native_confirm.py).

Only the actions of ``DESCRIBERS`` show the box; the others keep the page's question alone.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil

import test_build
from native_confirm import NativeConfirmGate, Request
from suite_launch import resolve_suite_language
from window_chrome import window_hwnd

# Categories of the cleaner (Cleanup.Categories.ps1): (French, English).
CLEAN_LABELS = {
    "UserTemp": ("Temp utilisateur", "User temp files"),
    "SystemTemp": ("Temp système", "System temp files"),
    "RecycleBin": ("Corbeille", "Recycle Bin"),
    "BrowserCache": ("Caches navigateurs", "Browser caches"),
    "WindowsUpdate": ("Cache Windows Update", "Windows Update cache"),
    "DeliveryOpt": ("Delivery Optimization", "Delivery Optimization"),
    "Thumbnails": ("Miniatures / icônes", "Thumbnails / icons"),
    "Prefetch": ("Prefetch", "Prefetch"),
    "CrashDumps": ("Dumps / rapports d'erreur", "Dumps / error reports"),
    "SystemCrashDumps": ("Dumps système", "System dumps"),
    "GpuCache": ("Caches GPU", "GPU caches"),
    "AppCaches": ("Caches apps", "App caches"),
    "DownloadsOld": ("Téléchargements anciens (>30 j)", "Old downloads (>30 days)"),
    "WindowsLogs": ("Logs Windows", "Windows logs"),
    "Recent": ("Fichiers récents", "Recent files"),
    "JumpLists": ("Jump lists", "Jump lists"),
    "ExplorerHistory": ("Historique Explorateur", "Explorer history"),
    "ClipboardHistory": ("Historique presse-papiers", "Clipboard history"),
    "Screenshots": ("Captures d'écran", "Screenshots"),
}


def _say(fr: str, en: str) -> str:
    return en if resolve_suite_language() == "en" else fr


def _process(pid: int) -> tuple[str, float | None]:
    """Text and start time of a process: a PID given again to another one is noticed."""
    try:
        p = psutil.Process(pid)
        with p.oneshot():
            name, started = p.name(), p.create_time()
            try:
                exe = p.exe()
            except psutil.Error:
                exe = ""
    except psutil.Error:
        return f"PID {pid}", None
    return f"{name} (PID {pid}){' - ' + exe if exe else ''}", started


def _fields(payload: Any) -> dict[str, Any]:
    """The cleaner's PowerShell reads the names of the fields in any case: so does the box."""
    return {str(k).lower(): v for k, v in (payload or {}).items()}


def _texts(value: Any) -> tuple[str, ...]:
    values = value if isinstance(value, (list, tuple)) else [value]
    return tuple(str(v) for v in values if v is not None)


def _kill(payload: Any) -> Request:
    text, started = _process(int(payload["pid"]))
    return Request(_say("Arrêter ce programme ?", "Stop this program?"), (text,), started)


def _kill_many(payload: Any) -> Request:
    found = [_process(int(pid)) for pid in payload["pids"]]
    return Request(
        _say(f"Arrêter ces programmes ({len(found)}) ?", f"Stop these programs ({len(found)})?"),
        tuple(text for text, _ in found),
        tuple(started for _, started in found),
    )


def _service(payload: Any) -> Request | None:
    if payload["action"] == "start":
        return None
    name = str(payload["name"])
    try:
        shown = psutil.win_service_get(name).display_name()
    except (psutil.Error, OSError):
        shown = ""
    question = (
        _say("Redémarrer ce service Windows ?", "Restart this Windows service?") if payload["action"] == "restart"
        else _say("Arrêter ce service Windows ?", "Stop this Windows service?")
    )
    return Request(question, (f"{shown} ({name})" if shown and shown != name else name,))


def _delete(payload: Any) -> Request:
    return Request(_say("Mettre ce fichier à la corbeille ?", "Move this file to the Recycle Bin?"), (payload["path"],))


def _delete_folder(payload: Any) -> Request:
    return Request(
        _say("Mettre ce dossier vide à la corbeille ?", "Move this empty folder to the Recycle Bin?"),
        (payload["path"],),
    )


def _delete_many(payload: Any) -> Request:
    paths = _texts(payload["paths"])
    return Request(
        _say(f"Mettre ces fichiers à la corbeille ({len(paths)}) ?", f"Move these files to the Recycle Bin ({len(paths)})?"),
        paths,
    )


def _empty_bin(_payload: Any) -> Request:
    return Request(_say(
        "Vider la corbeille ? Les fichiers seront supprimés définitivement.",
        "Empty the Recycle Bin? The files will be permanently deleted.",
    ))


def _clean(payload: Any) -> Request:
    ids = _texts(_fields(payload).get("ids"))
    return Request(
        _say("Supprimer définitivement ces fichiers ?", "Permanently delete these files?"),
        tuple(_say(*CLEAN_LABELS.get(i.strip(), (i, i))) for i in ids),
    )


def _remove_apps(payload: Any) -> Request:
    return Request(
        _say("Désinstaller ces applications Windows ?", "Uninstall these Windows apps?"),
        _texts(_fields(payload).get("names")),
    )


def _by_keyword(fr: str, en: str) -> Callable[[Any], Request | None]:
    def describe(payload: Any) -> Request | None:
        fields = _fields(payload)
        picks = _texts(fields.get("picks"))
        if not picks:  # refused by the PowerShell: nothing to confirm
            return None
        return Request(
            _say(fr, en),
            (_say(f"Recherche : {fields.get('keyword')}", f"Search: {fields.get('keyword')}"),
             _say(f"Éléments choisis : {len(picks)}", f"Selected items: {len(picks)}")),
        )

    return describe


def _optimize(payload: Any) -> Request | None:
    if _fields(payload).get("services") is False:  # anything else means yes for the PowerShell
        return None
    return Request(_say(
        "Appliquer les optimisations ? Des services Windows seront arrêtés et désactivés.",
        "Apply the optimizations? Windows services will be stopped and disabled.",
    ))


def _start_at_logon(payload: Any) -> Request:
    program = str(Path(payload["program"].strip('"')).resolve())  # what the task will really start
    items = [program]
    if payload["arguments"]:
        items.append(_say("Options : ", "Options: ") + payload["arguments"])
    items.append(_say("Nom de la tâche (remplacée si elle existe) : ", "Task name (replaced if it exists): ")
                 + payload["task_name"])
    return Request(
        _say(
            "Lancer ce programme à chaque ouverture de session ?",
            "Start this program every time you sign in?",
        ),
        tuple(items),
        program,
    )


DESCRIBERS = {
    "kill_process": _kill,
    "kill_selected": _kill_many,
    "service_action": _service,
    "delete_large_file": _delete,
    "delete_empty_folder": _delete_folder,
    "trash_dup_paths": _delete_many,
    "empty_recycle_bin": _empty_bin,
    "runClean": _clean,
    "removeBloat": _remove_apps,
    "officialUninstall": _by_keyword("Désinstaller ces programmes ?", "Uninstall these programs?"),
    "purgeLeftovers": _by_keyword(
        "Supprimer définitivement les restes de ce programme ?", "Permanently delete what this program left?"
    ),
    "runOptimizations": _optimize,
    "create_at_logon": _start_at_logon,
}


def _uninstall(api: Any) -> Callable[[Any], Request]:
    def describe(payload: Any) -> Request:
        app_id = payload["app_id"]
        command, _machine = api.uninstx._catalog[app_id]  # noqa: SLF001
        name = api.uninstx._names.get(app_id) or app_id  # noqa: SLF001
        return Request(_say("Désinstaller ce programme ?", "Uninstall this program?"), (name, command), command)

    return describe


def gate(api: Any) -> NativeConfirmGate:
    """``api`` holds the pywebview window (``_window``) that owns the box."""
    return NativeConfirmGate(
        {**DESCRIBERS, "uninstall_app": _uninstall(api)},
        title=test_build.label("PC Command | System"),
        language=resolve_suite_language,
        owner=lambda: window_hwnd(getattr(api, "_window", None)),
        ttl_seconds=90.0,
    )
