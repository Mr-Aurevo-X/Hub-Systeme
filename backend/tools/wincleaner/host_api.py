# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""WinCleaner host API — adapted for Hub-Systeme in-process embed."""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

_BACKEND = Path(__file__).resolve().parents[2]  # backend/
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from tools.wincleaner import iconcache as mod_iconcache  # noqa: E402
from tools.wincleaner import recentfiles as mod_recent  # noqa: E402
from tools.wincleaner import recyclebin as mod_recycle  # noqa: E402
from tools.wincleaner import tempwatch as mod_temp  # noqa: E402
from tools.wincleaner import user_worker  # noqa: E402
from security import ConfirmGate, safe_open_path  # noqa: E402
from suite_launch import resolve_suite_accent, resolve_suite_language  # noqa: E402
import unelevated  # noqa: E402


def _powershell_exe() -> str:
    """Full System32 path: the hub runs as admin and must never start a powershell.exe
    found in the current folder or on PATH."""
    from security import powershell_exe

    return powershell_exe()


def winclean_runtime_root() -> Path:
    """PS API root: api/Invoke-WinCleanApi.ps1 + modules/*.ps1 + lists/ + logs/."""
    return Path(__file__).resolve().parent.parent / "winclean_runtime"


def ensure_winclean_runtime_layout(root: Path | None = None) -> Path:
    """Ensure runtime dirs exist (lists required for debloat / exclusions / purge)."""
    base = Path(root) if root else winclean_runtime_root()
    for sub in ("api", "modules", "lists", "logs"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _decode_cli(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    if not data:
        return ""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("oem", errors="replace")


ALLOWED_ACTIONS = frozenset({
    "ping",
    "getHealth",
    "getLargeFiles",
    "getCategories",
    "listTraces",
    "scanClean",
    "runClean",
    "getBloatApps",
    "removeBloat",
    "runOptimizations",
    "analyzeWinSxS",
    "dismRestoreHealth",
    "sfcScan",
    "getStartup",
    "disableStartup",
    "findPurge",
    "officialUninstall",
    "purgeLeftovers",
    "getExclusions",
    "setExclusions",
    "getSessions",
    "exportReport",
    "createRestorePoint",
})

# Destructive / mutating actions that must go through ConfirmGate.
TOKEN_ACTIONS = frozenset({
    "runClean",
    "removeBloat",
    "runOptimizations",
    "analyzeWinSxS",
    "dismRestoreHealth",
    "sfcScan",
    "disableStartup",
    "officialUninstall",
    "purgeLeftovers",
    "setExclusions",
    "createRestorePoint",
})


# SystemClean categories cleaned by the administrator PowerShell: folders in the Windows folder
# that only administrators can change (Get-WinCleanAdminCategoryIds, Cleanup.Categories.ps1;
# the PowerShell checks the folders again). Every other category is the user's own files,
# cleaned by user_worker without admin rights.
# Get-WinCleanTraceCategoryIds (modules/Traces.ps1), same order.
TRACE_CATEGORY_IDS = (
    "Recent", "JumpLists", "ExplorerHistory", "Thumbnails", "Prefetch", "ClipboardHistory", "Screenshots",
)
ADMIN_CATEGORY_IDS = frozenset({"WindowsUpdate", "DeliveryOpt", "Prefetch", "SystemCrashDumps", "WindowsLogs"})

# Startup entries the administrator PowerShell turns off (HKLM Run keys, all-users Startup
# folder); the user's own ("Registry User", "UserStartup") go to user_worker.
MACHINE_STARTUP_SOURCES = frozenset({"Registry Machine", "Registry Machine32", "CommonStartup"})
USER_STARTUP_SOURCES = frozenset({"Registry User", "UserStartup"})


def _number_seps() -> tuple[str, str]:
    """Decimal and thousands separators of the user's locale, as PowerShell's "{0:N1}" uses."""
    seps = []
    for lctype, default in ((0x0E, "."), (0x0F, ",")):  # LOCALE_SDECIMAL, LOCALE_STHOUSAND
        buf = ctypes.create_unicode_buffer(8)
        try:
            ok = ctypes.windll.kernel32.GetLocaleInfoEx(None, lctype, buf, 8) > 0
        except (AttributeError, OSError):
            ok = False
        seps.append(buf.value if ok else default)
    return seps[0], seps[1]


def _fmt_size(n: int) -> str:
    """Format-WinCleanSize (Core.ps1)."""
    n = int(n)
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        value, unit, digits = n / 1024, "KB", 1
    elif n < 1024 ** 3:
        value, unit, digits = n / 1024 ** 2, "MB", 1
    else:
        value, unit, digits = n / 1024 ** 3, "GB", 2
    dec, thou = _number_seps()
    text = f"{value:,.{digits}f}".replace(",", "\x00").replace(".", dec).replace("\x00", thou)
    return f"{text} {unit}"


def _disk_snapshot() -> dict[str, Any]:
    """New-WinCleanDiskSnapshot (Health.ps1): free and used space of each lettered drive."""
    import psutil

    disks: dict[str, dict[str, int]] = {}
    for part in psutil.disk_partitions(all=False):
        letter = part.device[:1].upper()
        if "cdrom" in (part.opts or "") or not letter.isalpha() or part.device[1:2] != ":":
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        if u.total > 0:
            disks[letter] = {"Free": int(u.free), "Used": int(u.used), "Total": int(u.total)}
    return {"At": time.strftime("%Y-%m-%dT%H:%M:%S"), "Disks": disks}


def _disk_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare-WinCleanDiskSnapshots (Health.ps1), same shape for the page."""
    rows = []
    for name in sorted(set(before["Disks"]) & set(after["Disks"])):
        b, a = before["Disks"][name], after["Disks"][name]
        d = a["Free"] - b["Free"]
        rows.append({
            "Name": name,
            "FreeBefore": b["Free"], "FreeAfter": a["Free"],
            "FreeBeforeText": _fmt_size(b["Free"]), "FreeAfterText": _fmt_size(a["Free"]),
            "DeltaFree": d,
            "DeltaText": ("+" + _fmt_size(d)) if d > 0 else ("-" + _fmt_size(-d)) if d < 0 else "\u00b10",
            "PctUsedBefore": round(100.0 * b["Used"] / b["Total"]) if b["Total"] else 0,
            "PctUsedAfter": round(100.0 * a["Used"] / a["Total"]) if a["Total"] else 0,
        })
    return {"BeforeAt": before["At"], "AfterAt": after["At"], "Rows": rows}


def _split_ids(ids: Any) -> tuple[list[str], list[str]]:
    """Requested category ids: (user's own, admin)."""
    user: list[str] = []
    admin: list[str] = []
    for raw in ids if isinstance(ids, list) else []:
        cid = str(raw or "").strip()
        if not cid or cid in user or cid in admin:
            continue
        (admin if cid in ADMIN_CATEGORY_IDS else user).append(cid)
    return user, admin


class WinCleanerHostApi:
    def __init__(self, gate: ConfirmGate | None = None, root: Path | None = None) -> None:
        # Keep Path handles private — pywebview recursively exposes public attrs
        # (Path.chmod / glob / …) and bloated the JS API by ~750 junk methods.
        self._root = ensure_winclean_runtime_layout(Path(root) if root else None)
        self._api_ps1 = self._root / "api" / "Invoke-WinCleanApi.ps1"
        self._progress_path = self._root / "logs" / "job-progress.json"
        self._job_lock = threading.Lock()
        self._proc_lock = threading.Lock()
        self._job_thread: threading.Thread | None = None
        self._job_running = False
        self._job_error: str | None = None
        self._job_error_key = ""
        self._job_result: dict[str, Any] | None = None
        self._current_proc: subprocess.Popen[bytes] | None = None
        self._closing = False
        self._confirm = gate or ConfirmGate(ttl_seconds=90.0)
        self._window: Any = None
        self._maximized = False

    def _set_window(self, window: Any) -> None:
        """Bound by hub Api._set_window (folder dialogs / HWND)."""
        self._window = window
        try:
            window.events.closed += self._on_window_closed
        except Exception:
            pass

    def _on_window_closed(self) -> None:
        """No screen left to stop a running action: stop it, like Cancel."""
        self._closing = True
        self._kill_current_proc()

    def runtime_info(self) -> dict:
        """Safe diagnostic (no Path objects exposed to pywebview)."""
        return {
            "ok": True,
            "root": str(self._root),
            "apiPs1": str(self._api_ps1),
            "apiExists": self._api_ps1.is_file(),
            "progressPath": str(self._progress_path),
            "admin": is_admin(),
        }

    def _normalize_action(self, action: str) -> str:
        return str(action or "").strip()

    def _normalize_payload(self, payload: dict | None) -> dict:
        """Stable dict for ConfirmGate digests (JS → JSON → Python)."""
        raw = payload if isinstance(payload, dict) else {}
        try:
            return json.loads(json.dumps(raw, ensure_ascii=False, sort_keys=True, default=str))
        except (TypeError, ValueError):
            return dict(raw)

    def prepare_action(self, action: str, payload: dict | None = None) -> dict:
        act = self._normalize_action(action)
        pl = self._normalize_payload(payload)
        if act not in ALLOWED_ACTIONS:
            return {"ok": False, "error": f"Action non autorisée : {act}", "token": None}
        try:
            token = self._confirm.prepare(act, pl)
            return {"ok": True, "token": token, "error": None}
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "token": None}

    def _require_token(self, action: str, payload: dict, token: str | None) -> dict | None:
        if action not in TOKEN_ACTIONS and action in ALLOWED_ACTIONS:
            # Read-only / scan actions: allow without token when called via run().
            return None
        if not self._confirm.consume(str(token or ""), action, payload):
            return {"ok": False, "error": self._confirm.refusal() or "Jeton de confirmation invalide ou expiré", "data": None}
        return None

    def get_suite_accent(self) -> dict:
        return {"ok": True, "accent": resolve_suite_accent()}

    def get_suite_settings(self) -> dict:
        return {
            "ok": True,
            "accent": resolve_suite_accent(),
            "language": resolve_suite_language(),
        }

    def get_suite_language(self) -> dict:
        return {"ok": True, "language": resolve_suite_language()}

    def temp_sizes(self) -> dict:
        return mod_temp.temp_sizes()

    def open_temp_folder(self, path: str) -> dict:
        return mod_temp.open_folder(path)

    def list_recycle_bin(self) -> dict:
        return mod_recycle.list_recycle_bin()

    def prepare_empty_recycle_bin(self) -> dict:
        try:
            return {"ok": True, "token": self._confirm.prepare("empty_recycle_bin", {})}
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "token": None}

    def empty_recycle_bin(self, token: str | None = None) -> dict:
        if not self._confirm.consume(str(token or ""), "empty_recycle_bin", {}):
            return {"ok": False, "error": self._confirm.refusal() or "Jeton de confirmation invalide ou expiré"}
        return mod_recycle.empty_recycle_bin()

    def prepare_rebuild_icon_cache(self) -> dict:
        try:
            return {"ok": True, "token": self._confirm.prepare("rebuild_icon_cache", {})}
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "token": None}

    def rebuild_icon_cache(self, token: str | None = None) -> dict:
        if not self._confirm.consume(str(token or ""), "rebuild_icon_cache", {}):
            return {"ok": False, "error": self._confirm.refusal() or "Jeton de confirmation invalide ou expiré"}
        return mod_iconcache.rebuild_icon_cache()

    def list_recent_files(self) -> dict:
        return mod_recent.list_recent_files()

    def open_recent_target(self, path: str) -> dict:
        return mod_recent.open_target(path)

    def prepare_clear_recent_files(self) -> dict:
        try:
            return {"ok": True, "token": self._confirm.prepare("clear_recent_files", {})}
        except ValueError as exc:
            return {"ok": False, "error": str(exc), "token": None}

    def clear_recent_files(self, token: str | None = None) -> dict:
        if not self._confirm.consume(str(token or ""), "clear_recent_files", {}):
            return {"ok": False, "error": self._confirm.refusal() or "Jeton de confirmation invalide ou expiré"}
        return mod_recent.clear_recent()

    def hub_module_status(self) -> dict:
        return {
            "ok": True,
            "modules": {
                "tempwatch": True,
                "recyclebin": True,
                "iconcache": True,
                "recentfiles": True,
            },
        }




    def _kill_current_proc(self) -> None:
        with self._proc_lock:
            proc = self._current_proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.kill()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    pass
        except Exception:
            pass
        with self._proc_lock:
            if self._current_proc is proc:
                self._current_proc = None

    def _run_ps(self, action: str, payload: dict) -> dict:
        """Invoke PowerShell API (caller already validated action / token)."""
        if not self._api_ps1.is_file():
            return {"ok": False, "error": f"API introuvable: {self._api_ps1}", "data": None}

        req = {"action": action, "payload": payload}
        # The request drives an admin PowerShell: keep it next to the runtime (Program Files once
        # installed), not in %TEMP%, where any program of the session could rewrite it first.
        work = str(self._root / "logs")
        fd_in, path_in = tempfile.mkstemp(prefix="winclean-in-", suffix=".json", dir=work)
        fd_out, path_out = tempfile.mkstemp(prefix="winclean-out-", suffix=".json", dir=work)
        os.close(fd_in)
        os.close(fd_out)
        proc: subprocess.Popen[bytes] | None = None
        try:
            Path(path_in).write_text(json.dumps(req, ensure_ascii=False), encoding="utf-8")
            Path(path_out).write_text("", encoding="utf-8")

            creationflags = 0
            if sys.platform == "win32":
                creationflags = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]

            proc = subprocess.Popen(
                [
                    _powershell_exe(),
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(self._api_ps1),
                    "-InFile",
                    path_in,
                    "-OutFile",
                    path_out,
                ],
                cwd=str(self._root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags)
            self._register_proc(proc)

            try:
                stdout_b, stderr_b = proc.communicate(timeout=3600)
            except subprocess.TimeoutExpired:
                self._kill_current_proc()
                return {"ok": False, "error": "Timeout (opération trop longue)", "data": None}

            raw = Path(path_out).read_text(encoding="utf-8").strip()
            if not raw:
                err = (_decode_cli(stderr_b) or _decode_cli(stdout_b) or f"exit {proc.returncode}").strip()
                return {"ok": False, "error": err or "Réponse API vide", "data": None}
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return {"ok": False, "error": f"JSON invalide: {raw[:400]}", "data": None}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "data": None}
        finally:
            with self._proc_lock:
                if proc is not None and self._current_proc is proc:
                    self._current_proc = None
            for p in (path_in, path_out):
                try:
                    os.unlink(p)
                except OSError:
                    pass

    # ---- Split between the administrator PowerShell and the worker without admin rights ----

    def _register_proc(self, proc: Any) -> None:
        with self._proc_lock:
            self._current_proc = proc
        if self._closing:
            self._kill_current_proc()

    def _call_user(self, action: str, payload: dict) -> dict:
        """One user_worker action; Cancel (cancel_action) stops it like the PowerShell."""
        try:
            return user_worker.call(action, payload, on_start=self._register_proc)
        finally:
            with self._proc_lock:
                self._current_proc = None

    def _dispatch(self, action: str, payload: dict) -> dict:
        if action == "listTraces":
            return self._list_traces(payload)
        if action == "scanClean":
            return self._scan_clean(payload)
        if action == "runClean":
            return self._run_clean(payload)
        if action == "disableStartup":
            return self._disable_startup(payload)
        if action == "purgeLeftovers":
            return self._purge_leftovers(payload)
        return self._run_ps(action, payload)

    @staticmethod
    def _user_notice(res: dict) -> dict:
        return {"errorKey": res.get("errorKey") or "", "error": str(res.get("error") or "")[:600]}

    def _list_traces(self, payload: dict) -> dict:
        """The user's own traces are listed by the worker that deletes them, the rest by the admin."""
        asked = payload.get("ids") or list(TRACE_CATEGORY_IDS)
        user_ids, admin_ids = _split_ids([i for i in asked if i in TRACE_CATEGORY_IDS])
        cats: list[dict] = []
        if user_ids:
            res = self._call_user("listTraces", {"ids": user_ids})
            if not (res.get("ok") and isinstance(res.get("data"), dict)):
                notice = self._user_notice(res)
                return {"ok": False, "error": notice["error"], "errorKey": notice["errorKey"], "data": None}
            cats += [c for c in res["data"].get("categories") or [] if isinstance(c, dict) and c.get("id") in user_ids]
        if admin_ids:
            admin = self._run_ps("listTraces", {"ids": admin_ids})
            if not admin.get("ok"):
                return admin
            cats += [c for c in (admin.get("data") or {}).get("categories") or []
                     if isinstance(c, dict) and c.get("id") in admin_ids]
        cats.sort(key=lambda c: TRACE_CATEGORY_IDS.index(c["id"]))
        total = sum(user_worker.count(c.get("bytes")) for c in cats)
        return {"ok": True, "error": None, "data": {
            "categories": cats, "totalBytes": total, "totalText": _fmt_size(total),
            "totalCount": sum(user_worker.count(c.get("count")) for c in cats),
        }}

    def _scan_clean(self, payload: dict) -> dict:
        user_ids, admin_ids = _split_ids(payload.get("ids"))
        if not user_ids and not admin_ids:
            return {"ok": False, "error": "ids requis", "data": None}
        cats: list[dict] = []
        total = 0
        notice = None
        if user_ids:
            res = self._call_user("scan", {"ids": user_ids})
            if res.get("ok") and isinstance(res.get("data"), dict):
                for c in res["data"].get("categories") or []:
                    if isinstance(c, dict) and c.get("Id") in user_ids:
                        cats.append({k: c.get(k) for k in ("Id", "Label", "Bytes", "Count", "SizeText")})
                        total += user_worker.count(c.get("Bytes"))
            else:
                notice = self._user_notice(res)
                if not admin_ids:
                    return {"ok": False, "error": notice["error"], "errorKey": notice["errorKey"], "data": None}
        # The admin side still runs with no admin ids: it records the scan in the stats.
        admin = self._run_ps("scanClean", {"ids": admin_ids, "userBytes": total})
        if not admin.get("ok"):
            return admin
        data = admin.get("data") or {}
        for c in data.get("categories") or []:
            cats.append(c)
            total += user_worker.count(c.get("Bytes"))
        out = {"categories": cats, "totalBytes": total, "totalText": _fmt_size(total)}
        if notice:
            out["userNotice"] = notice
        return {"ok": True, "error": None, "data": out}

    def _run_clean(self, payload: dict) -> dict:
        user_ids, admin_ids = _split_ids(payload.get("ids"))
        if not user_ids and not admin_ids:
            return {"ok": False, "error": "ids requis", "data": None}
        traces_only = bool(payload.get("tracesOnly"))
        before = _disk_snapshot()
        freed_user = 0
        notice = None
        if user_ids:
            res = self._call_user("clean", {"ids": user_ids, "tracesOnly": traces_only})
            if res.get("ok") and isinstance(res.get("data"), dict):
                freed_user = user_worker.count(res["data"].get("FreedBytes"))
            else:
                notice = self._user_notice(res)
                if not admin_ids:
                    return {"ok": False, "error": notice["error"], "errorKey": notice["errorKey"], "data": None}
        # Only the fields the admin PowerShell knows: a page-sent userFreedBytes is not kept.
        admin = self._run_ps("runClean", {
            "ids": admin_ids, "tracesOnly": traces_only, "userFreedBytes": freed_user,
        })
        if not admin.get("ok"):
            return admin
        freed = freed_user + user_worker.count((admin.get("data") or {}).get("FreedBytes"))
        out = {
            "FreedBytes": freed,
            "FreedText": _fmt_size(freed),
            "diskDelta": _disk_delta(before, _disk_snapshot()),
            "tracesOnly": traces_only,
        }
        if notice:
            out["userNotice"] = notice
        return {"ok": True, "error": None, "data": out}

    def _disable_startup(self, payload: dict) -> dict:
        items = [i for i in payload.get("items") or [] if isinstance(i, dict)][:500]
        user_items = [i for i in items if i.get("source") in USER_STARTUP_SOURCES]
        machine_items = [i for i in items if i.get("source") in MACHINE_STARTUP_SOURCES]
        disabled = failed = 0
        notice = None
        if user_items:
            res = self._call_user("disableStartup", {"items": user_items})
            if res.get("ok") and isinstance(res.get("data"), dict):
                disabled += user_worker.count(res["data"].get("Disabled"))
                failed += user_worker.count(res["data"].get("Failed"))
            else:
                notice = self._user_notice(res)
                failed += len(user_items)
        if machine_items:
            admin = self._run_ps("disableStartup", {"items": machine_items})
            if not admin.get("ok"):
                return admin
            data = admin.get("data") or {}
            disabled += user_worker.count(data.get("Disabled"))
            failed += user_worker.count(data.get("Failed"))
        if notice and not machine_items:
            return {"ok": False, "error": notice["error"], "errorKey": notice["errorKey"], "data": None}
        out: dict[str, Any] = {"Disabled": disabled, "Failed": failed}
        if notice:
            out["userNotice"] = notice
        return {"ok": True, "error": None, "data": out}

    def _purge_leftovers(self, payload: dict) -> dict:
        admin = self._run_ps("purgeLeftovers", payload)
        if not admin.get("ok"):
            return admin
        data = dict(admin.get("data") or {})
        hits = [h for h in data.pop("userHits", None) or [] if isinstance(h, dict)]
        removed = user_worker.count(data.get("Removed"))
        skipped = user_worker.count(data.get("Skipped"))
        failed = user_worker.count(data.get("Failed"))
        out: dict[str, Any] = {}
        if hits:
            # Found and checked by the administrator PowerShell; only the path, kind and name
            # go to the worker, which deletes them with the user's rights.
            res = self._call_user("purge", {"hits": [
                {k: h.get(k) for k in ("Verdict", "Kind", "Name", "Path", "Bytes")} for h in hits
            ]})
            if res.get("ok") and isinstance(res.get("data"), dict):
                removed += user_worker.count(res["data"].get("Removed"))
                skipped += user_worker.count(res["data"].get("Skipped"))
                failed += user_worker.count(res["data"].get("Failed"))
            else:
                out["userNotice"] = self._user_notice(res)
                failed += len(hits)
        out.update({"Removed": removed, "Skipped": skipped, "Failed": failed})
        return {"ok": True, "error": None, "data": out}

    def run(self, action: str, payload: dict | None = None, token: str | None = None) -> dict:
        act = self._normalize_action(action)
        pl = self._normalize_payload(payload)
        if act not in ALLOWED_ACTIONS:
            return {"ok": False, "error": f"Action non autorisée : {act}", "data": None}
        denied = self._require_token(act, pl, token)
        if denied is not None:
            return denied
        return self._dispatch(act, pl)
    def _write_progress_fallback(
        self, percent: int, phase: str, detail: str, done: bool, error: str | None = None
    ) -> None:
        try:
            self._progress_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "percent": percent,
                "phase": phase,
                "detail": detail,
                "done": done,
                "error": error,
                "updatedAt": None,
            }
            self._progress_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _read_progress_file(self) -> dict[str, Any]:
        if not self._progress_path.is_file():
            return {
                "percent": 0,
                "phase": "",
                "detail": "",
                "done": False,
                "error": None,
                "updatedAt": None,
            }
        try:
            return json.loads(self._progress_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {
                "percent": 0,
                "phase": "",
                "detail": "",
                "done": False,
                "error": None,
                "updatedAt": None,
            }

    def _job_worker(self, action: str, payload: dict) -> None:
        try:
            res = self._dispatch(action, payload)
            if not res or not res.get("ok"):
                err = (res or {}).get("error") or "Échec de l'action"
                self._job_error_key = str((res or {}).get("errorKey") or "")
                self._job_error = str(err)
                self._job_result = None
                self._write_progress_fallback(100, "Erreur", str(err), True, str(err))
            else:
                self._job_error = None
                self._job_result = res
                prog = self._read_progress_file()
                if not prog.get("done"):
                    self._write_progress_fallback(
                        100, "Terminé", prog.get("detail") or "OK", True, None
                    )
        except Exception as exc:
            self._job_error = str(exc)
            self._job_result = None
            self._write_progress_fallback(100, "Erreur", str(exc), True, str(exc))
        finally:
            with self._job_lock:
                self._job_running = False

    def start_action(self, action: str, payload: dict | None = None, token: str | None = None) -> dict:
        act = self._normalize_action(action)
        pl = self._normalize_payload(payload)
        if act not in ALLOWED_ACTIONS:
            return {"ok": False, "error": f"Action non autorisée : {act}", "data": None}
        # Async jobs always require a fresh confirm token (UI prepare_action).
        if not self._confirm.consume(str(token or ""), act, pl):
            return {"ok": False, "error": self._confirm.refusal() or "Jeton de confirmation invalide ou expiré", "data": None}
        with self._job_lock:
            if self._job_running:
                # Recover stale flag if worker thread died without clearing.
                if self._job_thread is not None and not self._job_thread.is_alive():
                    self._job_running = False
                else:
                    return {"ok": False, "error": "Une action est déjà en cours", "data": None}
            self._job_running = True
            self._job_error = None
            self._job_error_key = ""
            self._job_result = None
            self._write_progress_fallback(0, act or "Job", "Démarrage...", False, None)
            self._job_thread = threading.Thread(
                target=self._job_worker, args=(act, pl), daemon=True
            )
            self._job_thread.start()
        return {"ok": True, "error": None, "data": {"started": True}}

    def cancel_action(self) -> dict:
        """Kill hung PowerShell and clear job flag so the UI can start new work."""
        self._kill_current_proc()
        with self._job_lock:
            self._job_running = False
            self._job_error = "Annulé"
            self._job_result = None
        self._write_progress_fallback(100, "Annulé", "Annulé par l'UI", True, "Annulé")
        return {"ok": True, "error": None, "data": {"cancelled": True}}

    def get_action_progress(self) -> dict:
        prog = self._read_progress_file()
        with self._job_lock:
            running = self._job_running
            err = self._job_error
            err_key = self._job_error_key if err and not running else ""
        if err and not running:
            prog["done"] = True
            prog["error"] = err
            if not prog.get("phase"):
                prog["phase"] = "Erreur"
        return {
            "ok": True,
            "error": None,
            "data": {
                "percent": int(prog.get("percent") or 0),
                "phase": prog.get("phase") or "",
                "detail": prog.get("detail") or "",
                "done": bool(prog.get("done")) and not running,
                "running": running,
                "error": prog.get("error") or err,
                "errorKey": err_key,
                "updatedAt": prog.get("updatedAt"),
            },
        }

    def get_action_result(self) -> dict:
        with self._job_lock:
            if self._job_running:
                return {"ok": False, "error": "Action encore en cours", "data": None}
            if self._job_error:
                return {"ok": False, "error": self._job_error, "errorKey": self._job_error_key, "data": None}
            if not self._job_result:
                return {"ok": False, "error": "Aucun résultat", "data": None}
            return self._job_result

    def is_admin(self) -> bool:
        return is_admin()

    def open_path(self, path: str) -> dict:
        safe, err = safe_open_path(path, deny_exec=True)
        if safe is None:
            return {"ok": False, "error": err or "Chemin refusé"}
        try:
            if safe.is_file():
                unelevated.open_with_shell(str(safe), select=True)
            elif unelevated.existing_dir(safe) is not None:
                unelevated.open_with_shell(str(safe))
            else:
                return {"ok": False, "error": "Chemin refusé"}
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

