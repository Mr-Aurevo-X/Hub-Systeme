# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

# Shared security helpers for the PC Command Hubs (SecurityHelpers, vendored as backend/security.py).
# The Hubs run elevated: every helper here keeps the user's files, the environment and the
# registry from steering what runs with admin rights. Edit the SecurityHelpers source, then sync.
from __future__ import annotations

import ctypes
import hashlib
import hmac
import os
import re
import secrets
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any


# Uninstall binaries we refuse to launch via UninstX
_BLOCKED_BASENAMES = {
    "cmd.exe",
    "conhost.exe",
    "net.exe",
    "net1.exe",
    "netsh.exe",
    "regsvr32.exe",
    "runas.exe",
    "sc.exe",
    "schtasks.exe",
    "powershell.exe",
    "pwsh.exe",
    "wscript.exe",
    "cscript.exe",
    "mshta.exe",
    "rundll32.exe",
    "reg.exe",
    "regedit.exe",
    "bitsadmin.exe",
    "certutil.exe",
    "curl.exe",
    "wget.exe",
    "bash.exe",
    "msbuild.exe",
    "installutil.exe",
    "regasm.exe",
    "regsvcs.exe",
    "msxsl.exe",
    "cmstp.exe",
    "control.exe",
    "forfiles.exe",
    "pcalua.exe",
    "hh.exe",
    "ieexec.exe",
    "wmic.exe",
    "msdt.exe",
    "odbcconf.exe",
    "desktopimgdownldr.exe",
    "esentutl.exe",
    "expand.exe",
    "extrac32.exe",
    "makecab.exe",
    "certreq.exe",
    "ftp.exe",
    "tftp.exe",
}


# Opened from an elevated process, any of these runs code (or a link target) as admin.
_DENIED_OPEN_EXTS = {
    ".exe", ".cmd", ".bat", ".ps1", ".psm1", ".vbs", ".vbe", ".msi", ".msp", ".com", ".scr",
    ".js", ".jse", ".wsf", ".wsh", ".hta", ".cpl", ".msc", ".reg", ".pif", ".jar", ".chm",
    ".lnk", ".url", ".scf", ".inf", ".sct", ".appref-ms", ".application", ".settingcontent-ms",
}


_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*$"
)


# Never allow blocking these via hosts (would break the machine / updates)
_PROTECTED_DOMAINS = {
    "localhost",
    "local",
    "microsoft.com",
    "www.microsoft.com",
    "windowsupdate.com",
    "update.microsoft.com",
    "download.microsoft.com",
    "office.com",
    "live.com",
    "login.microsoftonline.com",
    "github.com",
    "githubusercontent.com",
}


_SYSTEM_ROOT_PREFIXES = (
    r"c:\windows",
    r"c:\program files",
    r"c:\program files (x86)",
)


def windows_dir() -> str:
    """Windows folder, asked from Windows: SystemRoot / WINDIR can be set by the user."""
    buf = ctypes.create_unicode_buffer(260)
    try:
        n = ctypes.windll.kernel32.GetWindowsDirectoryW(buf, 260)
    except (AttributeError, OSError):
        n = 0
    return buf.value if 0 < n < 260 else r"C:\Windows"


def system32() -> str:
    """System32 folder, asked from Windows."""
    buf = ctypes.create_unicode_buffer(260)
    try:
        n = ctypes.windll.kernel32.GetSystemDirectoryW(buf, 260)
    except (AttributeError, OSError):
        n = 0
    return buf.value if 0 < n < 260 else os.path.join(windows_dir(), "System32")


def system_exe(name: str) -> str:
    """Full path of a System32 program, so a same-named file in the current
    folder is never started with the hub's admin rights."""
    return os.path.join(system32(), name)


def powershell_exe() -> str:
    return os.path.join(system32(), "WindowsPowerShell", "v1.0", "powershell.exe")


def explorer_exe() -> str:
    return os.path.join(windows_dir(), "explorer.exe")


# PowerShell 5.1 always puts the user's Documents module folder first in
# PSModulePath; an elevated script must not auto-load a module from there.
# No command in this line: Join-Path itself would be auto-loaded from the folder it removes.
PS_PRELUDE = (
    "$env:PSModulePath = $PSHOME + '\\Modules'\n"
    # Windows PowerShell writes redirected output in the console code page otherwise.
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
)


# PowerShell 5.1 always puts the user's Documents module folder first in
# PSModulePath; an elevated script must not auto-load a module from there.
PS_TRUSTED_MODULES = "$env:PSModulePath = $PSHOME + '\\Modules'\n"


# PowerShell closes a single-quoted string on any of these characters, not only on the ASCII
# quote: doubling each of them is the only safe way to embed a value in '...'.
_PS_SINGLE_QUOTES = re.compile("([\u0027\u2018\u2019\u201a\u201b])")


def ps_quote_escape(value: str) -> str:
    """Escape a value for a PowerShell single-quoted string literal."""
    return _PS_SINGLE_QUOTES.sub(r"\1\1", str(value))


def open_unelevated(target: str) -> None:
    """Open a folder, a file or an https link with its default app, without admin rights.

    explorer.exe hands the request to the desktop shell, which runs with the user's normal
    rights; os.startfile from the elevated hub would start the browser or viewer as admin.
    """
    try:
        elevated = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        elevated = False
    if not elevated:
        os.startfile(target)  # type: ignore[attr-defined]
        return
    subprocess.Popen([explorer_exe(), target], shell=False)


# WebView2 reads these from the environment, which any program of the session can set
# (HKCU\Environment). In the elevated hub they could load another browser runtime, add
# browser switches such as a remote debugging port, or move the browser data folder.
WEBVIEW2_ENV_OVERRIDES = (
    "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER",
    "WEBVIEW2_USER_DATA_FOLDER",
    "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
    "WEBVIEW2_RELEASE_CHANNEL_PREFERENCE",
    "WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER",
    "WEBVIEW2_WAIT_FOR_SCRIPT_DEBUGGER",
)


def drop_webview2_overrides(environ: dict[str, str] | None = None) -> list[str]:
    """Remove the WebView2 environment overrides; return the names that were set."""
    env = os.environ if environ is None else environ
    dropped = [name for name in WEBVIEW2_ENV_OVERRIDES if name in env]
    for name in dropped:
        env.pop(name, None)
    return dropped


_FOLDERID_PROGRAM_FILES = (
    "{905E63B6-C1BF-494E-B29C-65B732D3D21A}",  # ProgramFiles
    "{6D809377-6AF0-444B-8957-A3773F02200E}",  # ProgramFilesX64
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}",  # ProgramFilesX86
)


def program_files_roots() -> list[Path]:
    """Program Files folders, asked from Windows (not from environment
    variables): only administrators can write there."""
    roots: list[Path] = []
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
    except (AttributeError, OSError):
        return roots
    for fid in _FOLDERID_PROGRAM_FILES:
        guid = (ctypes.c_byte * 16)()
        if ole32.CLSIDFromString(ctypes.c_wchar_p(fid), ctypes.byref(guid)) != 0:
            continue
        out = ctypes.c_wchar_p()
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0 and out.value:
            try:
                root = Path(out.value).resolve()
            except OSError:
                root = None
            ole32.CoTaskMemFree(out)
            if root is not None and root.is_dir() and root not in roots:
                roots.append(root)
    return roots


def is_under_program_files(path: str | Path) -> bool:
    """True when path, links followed, lies inside a Program Files folder."""
    try:
        target = Path(path).resolve(strict=True)
    except OSError:
        return False
    for root in program_files_roots():
        try:
            target.relative_to(root)
        except ValueError:
            continue
        if target != root:
            return True
    return False


def _known_folder(guid: str) -> str:
    """Path of a Windows known folder (SHGetKnownFolderPath), "" if Windows cannot say."""
    import uuid

    class _GUID(ctypes.Structure):
        _fields_ = [("data", ctypes.c_ubyte * 16)]

    g = _GUID()
    ctypes.memmove(g.data, uuid.UUID(guid).bytes_le, 16)
    out = ctypes.c_wchar_p()
    try:
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out))
    except (AttributeError, OSError):
        return ""
    try:
        return out.value or "" if hr == 0 else ""
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def program_files_dirs() -> list[str]:
    """Program Files folders, asked from Windows: the ProgramFiles variables can be set by the user."""
    dirs = []
    for guid in ("905e63b6-c1bf-494e-b29c-65b732d3d21a", "7c5a40ef-a0fb-4bfc-874a-c0f2e0b9fa8e"):
        path = _known_folder(guid)
        if path and path not in dirs:
            dirs.append(path)
    return dirs


def is_protected_program(path: str | os.PathLike) -> bool:
    """True for an existing file under Windows or Program Files, folders a normal user cannot write."""
    try:
        real = os.path.realpath(os.fspath(path))
    except (OSError, ValueError):
        return False
    if not os.path.isfile(real):
        return False
    low = os.path.normcase(real)
    for root in [windows_dir(), *program_files_dirs()]:
        base = os.path.normcase(os.path.realpath(root)).rstrip("\\/") + os.sep
        if low.startswith(base):
            return True
    return False


def _windows_dir(kind: str) -> str | None:
    """System32 or SysWOW64 as Windows reports it (the environment can be set by the user)."""
    import ctypes

    buf = ctypes.create_unicode_buffer(260)
    k32 = ctypes.windll.kernel32
    fn = k32.GetSystemDirectoryW if kind == "system" else k32.GetSystemWow64DirectoryW
    n = fn(buf, 260)
    return buf.value if 0 < n < 260 else None


def protected_roots() -> list[Path]:
    """Folders only an administrator can write to: Program Files and System32 / SysWOW64."""
    roots: list[str] = []
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion") as key:
            for name in ("ProgramFilesDir", "ProgramFilesDir (x86)", "ProgramW6432Dir"):
                try:
                    roots.append(str(winreg.QueryValueEx(key, name)[0]))
                except OSError:
                    pass
    except OSError:
        pass
    for kind in ("system", "wow64"):
        d = _windows_dir(kind)
        if d:
            roots.append(d)
    out: list[Path] = []
    for r in roots:
        try:
            rp = Path(r).resolve()
        except (OSError, RuntimeError):
            continue
        if rp not in out:
            out.append(rp)
    return out


def is_in_protected_folder(path: str | Path, roots: list[Path] | None = None) -> bool:
    try:
        rp = Path(path).resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    for root in roots if roots is not None else protected_roots():
        try:
            rp.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def parse_uninstall_command(cmd: str) -> tuple[list[str] | None, str]:
    """Parse Windows UninstallString into argv without shell=True."""
    raw = (cmd or "").strip()
    if not raw:
        return None, "empty command"
    if "\n" in raw or "\r" in raw:
        return None, "multiline command rejected"
    # Block obvious shell metacharacters chains
    if any(x in raw for x in ("&&", "||", "|", ";", "`", "$(", "${")):
        return None, "shell metacharacters rejected"
    try:
        parts = shlex.split(raw, posix=False)
    except ValueError as exc:
        return None, f"parse error: {exc}"
    if not parts:
        return None, "empty argv"
    exe = parts[0].strip('"')
    # Windows drops trailing dots and spaces, and finds "cmd" as cmd.exe.
    base = Path(exe).name.lower().rstrip(". ")
    if base in _BLOCKED_BASENAMES or f"{base}.exe" in _BLOCKED_BASENAMES:
        return None, f"blocked executable: {base}"
    # msiexec is allowed only for uninstall operations. Registry-supplied
    # install/repair/advertise commands must never be launched by UninstX.
    if base == "msiexec.exe" or base == "msiexec":
        args = [str(arg).strip().strip('"').lower() for arg in parts[1:]]
        uninstall_flags = ("/x", "-x", "/uninstall", "-uninstall")
        has_uninstall = any(
            arg in uninstall_flags or arg.startswith(("/x{", "-x{"))
            for arg in args
        )
        forbidden = ("/i", "-i", "/package", "-package", "/a", "-a", "/j", "-j", "/f", "-f")
        if not has_uninstall:
            return None, "msiexec rejected: uninstall flag /x or /uninstall required"
        if any(arg == flag or arg.startswith(flag + "{") for arg in args for flag in forbidden):
            return None, "msiexec rejected: install/repair flags are not allowed"
        return parts, ""
    # Require an existing .exe/.msi path when it looks like a path
    p = Path(exe)
    suffix = p.suffix.lower()
    if suffix in {".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".com", ".scr"}:
        return None, f"blocked uninstall script: {suffix}"
    if suffix == ".msi":
        return None, "direct MSI launch rejected: use msiexec /x"
    if suffix in {".exe", ".msi"}:
        if not p.is_file():
            return None, f"uninstall binary not found: {exe}"
    return parts, ""


# Windows takes / as well as \ in a path.
_WIN_PATH_IN_ARG = re.compile(r"(?:[A-Za-z]:[\\/]|[\\/]{2})[^\"*?<>|]*")

_GUID = r"\{[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}"
# The only msiexec command that may keep the admin rights: remove one product by its code, with
# display and restart switches. No package path, transform, log file or property.
_MSI_REMOVE = re.compile(
    rf"[/-](?:x|uninstall)\s*{_GUID}(?:\s+[/-](?:q[nbrf]?[+!-]{{0,2}}|quiet|passive|norestart|promptrestart))*",
    re.IGNORECASE,
)


def uninstaller_exe(argv: list[str]) -> Path | None:
    """Absolute path of argv[0]; a bare name is looked up on PATH (System32 first, see host.py)."""
    import shutil

    exe = (argv[0] if argv else "").strip().strip('"')
    if not exe:
        return None
    p = Path(exe)
    if not p.is_absolute():
        found = shutil.which(exe)
        if not found:
            return None
        p = Path(found)
    try:
        p = p.resolve()
    except (OSError, RuntimeError):
        return None
    return p if p.is_file() else None


def uninstaller_may_run_as_admin(argv: list[str], roots: list[Path] | None = None) -> bool:
    """True only for "msiexec /x {product code}" or an uninstaller installed in Program Files.

    ``roots``: the Program Files folders (tests give their own). Every path named in the
    arguments must be there too. A Windows program other than msiexec is never an uninstaller
    to trust: its arguments decide what it does (schtasks, net, conhost...).
    """
    exe = uninstaller_exe(argv)
    if exe is None:
        return False
    args = [str(a).strip().strip('"') for a in argv[1:]]
    if exe.name.lower() == "msiexec.exe":
        if os.path.normcase(exe) != os.path.normcase(Path(system_exe("msiexec.exe")).resolve()):
            return False
        return _MSI_REMOVE.fullmatch(" ".join(args)) is not None
    roots = roots if roots is not None else program_files_roots()
    if not is_in_protected_folder(exe, roots):
        return False
    for a in args:
        if "%" in a or "://" in a:
            return False
        for m in _WIN_PATH_IN_ARG.finditer(a):
            if not is_in_protected_folder(m.group(0).strip().rstrip("\\/"), roots):
                return False
    return True


_ERROR_ELEVATION_REQUIRED = 740


def launch_uninstaller(argv: list[str], *, machine_entry: bool = False) -> dict[str, Any]:
    """Start a parsed uninstall command, with the Hub's admin rights only when both hold:

    - ``machine_entry``: the command was read in HKLM, where only an administrator writes. Any
      program the user runs can write an entry in HKCU, so those never get admin rights;
    - uninstaller_may_run_as_admin() accepts the command itself.
    """
    import subprocess

    import unelevated

    exe = uninstaller_exe(argv)
    if exe is None:
        return {"ok": False, "error": _tr("programme de désinstallation introuvable", "uninstall binary not found")}
    # The name found on disk, not only the one written in the registry.
    if exe.name.lower() in _BLOCKED_BASENAMES:
        name = exe.name.lower()
        return {"ok": False, "error": _tr(f"programme refusé : {name}", f"program refused: {name}")}
    full = [str(exe), *[str(a) for a in argv[1:]]]
    try:
        if machine_entry and uninstaller_may_run_as_admin(full):
            subprocess.Popen(
                full, shell=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return {"ok": True, "started": True, "elevated": unelevated.is_elevated()}
        unelevated.spawn(full)
        return {"ok": True, "started": True, "elevated": False}
    except OSError as exc:
        if _ERROR_ELEVATION_REQUIRED in (exc.errno, getattr(exc, "winerror", None)):
            return {
                "ok": False,
                "error": _tr(
                    "ce désinstalleur demande les droits administrateur : lance-le depuis les Paramètres de Windows",
                    "this uninstaller asks for administrator rights: start it from Windows Settings",
                ),
            }
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def sanitize_domains(domains: list, max_count: int = 50) -> tuple[list[str], list[str]]:
    """Return (accepted, rejected_reasons)."""
    ok: list[str] = []
    bad: list[str] = []
    for raw in domains or []:
        d = str(raw).strip().lower().rstrip(".")
        if not d:
            continue
        if "://" in d or "/" in d or "\\" in d or " " in d:
            bad.append(f"{d}: path/url rejected")
            continue
        if d.startswith("."):
            d = d[1:]
        if d in _PROTECTED_DOMAINS or any(d.endswith("." + p) for p in _PROTECTED_DOMAINS):
            bad.append(f"{d}: protected domain")
            continue
        if not _DOMAIN_RE.match(d):
            bad.append(f"{d}: invalid hostname")
            continue
        if d not in ok:
            ok.append(d)
        if len(ok) >= max_count:
            break
    return ok, bad


def safe_resolve_under(path: str | Path, allowed_roots: list[Path] | None = None) -> Path | None:
    """Resolve path; optionally require it under one of allowed_roots."""
    try:
        p = Path(path).expanduser().resolve()
    except (OSError, RuntimeError):
        return None
    if allowed_roots:
        for root in allowed_roots:
            try:
                p.relative_to(root.resolve())
                return p
            except ValueError:
                continue
        return None
    return p


def is_probably_user_data_path(path: Path) -> bool:
    """Allow open_folder only for real existing paths (no UNC crazy)."""
    s = str(path)
    if s.startswith("\\\\"):
        return False
    return path.exists()


def _system_roots() -> set[str]:
    """Windows, program and machine-wide data folders, wherever Windows is installed.

    Asked from Windows first; the environment variables (which the user can set) only add
    folders to the list, they never remove one.
    """
    roots: set[str] = set(_SYSTEM_ROOT_PREFIXES)
    for windows in (windows_dir(), os.path.dirname(system32())):
        windows = windows.rstrip("\\/")
        drive = os.path.splitdrive(windows)[0] or "C:"
        roots.update({
            windows,
            drive + "\\Program Files",
            drive + "\\Program Files (x86)",
            drive + "\\ProgramData",
        })
    roots.update(program_files_dirs())
    for var in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
        val = (os.environ.get(var) or "").strip().rstrip("\\/")
        if len(val) > 3:
            roots.add(val)
    return {r.rstrip("\\/").lower() for r in roots if r}


def is_blocked_system_path(path: str | Path) -> bool:
    """True for Windows / Program Files / ProgramData trees, a whole drive and the Users
    folder itself: never taken ownership of, never moved by the elevated hub."""
    try:
        low = str(Path(path).resolve()).lower()
    except (OSError, RuntimeError, ValueError):
        return True
    # resolve() keeps the \\?\ and \\.\ device prefixes, which would hide C:\Windows.
    if low.startswith(("\\\\?\\unc\\", "\\\\.\\unc\\")):
        return True
    if low.startswith(("\\\\?\\", "\\\\.\\")):
        low = low[4:]
    low = low.rstrip("\\")
    # A whole drive or the Users folder itself: far too broad to take ownership of.
    if len(low) <= 2 or low == os.path.splitdrive(low)[0] + "\\users":
        return True
    return any(low == p or low.startswith(p + "\\") for p in _system_roots())


def _tr(fr: str, en: str) -> str:
    """French or English text through the app's lang.tr(fr, en); English if it has none."""
    try:
        from lang import tr
    except ImportError:
        return en
    try:
        return tr(fr, en)
    except Exception:  # noqa: BLE001
        return en


def safe_open_path(
    path: str | Path,
    *,
    roots: list[Path] | None = None,
    deny_exec: bool = True,
) -> tuple[Path | None, str]:
    """
    Resolve and optionally jail a path for os.startfile.
    Refuses UNC, missing paths, and executable extensions when deny_exec.
    If roots is None, any existing local path is allowed (still deny_exec).
    """
    raw = str(path or "").strip()
    if not raw:
        return None, _tr("chemin vide", "empty path")
    if raw.startswith("\\\\") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw):
        # UNC or URL-like schemes (http:, file:, etc.) — allow drive letters only via Path
        if not re.match(r"^[a-zA-Z]:[\\/]", raw):
            return None, _tr("URL ou chemin réseau refusé", "URL or network path refused")
    p = safe_resolve_under(raw, roots)
    if p is None:
        if roots:
            return None, _tr("chemin hors des dossiers autorisés", "path outside allowed folders")
        return None, _tr("chemin invalide", "invalid path")
    if not p.exists():
        return None, _tr("chemin introuvable", "path not found")
    if deny_exec and p.is_file() and p.suffix.lower() in _DENIED_OPEN_EXTS:
        ext = p.suffix.lower()
        return None, _tr(f"extension exécutable refusée : {ext}", f"executable extension refused: {ext}")
    return p, ""


def member_path_safe(member: str) -> bool:
    """Reject zip/7z member names that escape the destination (zip-slip)."""
    name = (member or "").replace("\\", "/").strip()
    if not name or name.startswith("/") or name.startswith("../") or "/../" in f"/{name}/":
        return False
    if ".." in Path(name).parts:
        return False
    # Absolute Windows path inside archive
    if re.match(r"^[a-zA-Z]:", name) or name.startswith("//"):
        return False
    return True


def assert_extract_contained(dest: Path, created_paths: list[Path]) -> tuple[bool, str]:
    """Verify every created path stays under dest; caller should delete escapes."""
    try:
        root = dest.resolve()
    except (OSError, RuntimeError):
        return False, "invalid destination"
    for raw in created_paths:
        try:
            p = Path(raw).resolve()
            p.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            return False, f"path escaped destination: {raw}"
    return True, ""


def collect_tree_paths(root: Path) -> list[Path]:
    """List all files/dirs under root (for post-extract scan)."""
    out: list[Path] = []
    if not root.exists():
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        for d in dirnames:
            out.append(base / d)
        for f in filenames:
            out.append(base / f)
    return out


class ConfirmGate:
    """Short-lived host-side confirmation tokens (UI confirm alone is not enough)."""

    def __init__(self, ttl_seconds: float = 60.0) -> None:
        self._ttl = float(ttl_seconds)
        self._secret = secrets.token_bytes(32)
        self._pending: dict[str, tuple[str, str, float]] = {}

    @staticmethod
    def _canonical_payload(payload: Any) -> Any:
        """Normalize pywebview / dict / list payloads for stable digests."""
        if payload is None:
            return None
        if isinstance(payload, (str, int, float, bool)):
            return payload
        if isinstance(payload, (list, tuple)):
            return [ConfirmGate._canonical_payload(x) for x in payload]
        if isinstance(payload, dict):
            return {
                str(k): ConfirmGate._canonical_payload(payload[k])
                for k in sorted(payload.keys(), key=lambda x: str(x))
            }
        # pywebview / Mapping-like objects
        try:
            items = dict(payload)  # type: ignore[arg-type]
            return ConfirmGate._canonical_payload(items)
        except Exception:
            return repr(payload)

    @staticmethod
    def _payload_digest(payload: Any) -> str:
        # Canonical JSON (sorted keys) — repr() broke ConfirmGate when key order
        # or list/tuple differed between prepare_action and start_action (pywebview).
        import json

        try:
            raw = json.dumps(
                ConfirmGate._canonical_payload(payload),
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
                default=str,
            ).encode("utf-8", errors="replace")
        except Exception:
            raw = repr(payload).encode("utf-8", errors="replace")
        return hashlib.sha256(raw).hexdigest()

    def prepare(self, action: str, payload: Any = None) -> str:
        action_key = str(action or "").strip()
        if not action_key:
            raise ValueError("empty action")
        digest = self._payload_digest(payload)
        nonce = secrets.token_hex(16)
        sig = hmac.new(
            self._secret,
            f"{action_key}|{digest}|{nonce}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        token = f"{nonce}.{sig}"
        self._pending[token] = (action_key, digest, time.monotonic() + self._ttl)
        return token

    def refusal(self) -> str | None:
        """Text for the page when the user refused (native_confirm.py); None here."""
        return None

    def consume(self, token: str, action: str, payload: Any = None) -> bool:
        tok = str(token or "").strip()
        entry = self._pending.pop(tok, None)
        if entry is None:
            return False
        action_key, digest, expires = entry
        if time.monotonic() > expires:
            return False
        if action_key != str(action or "").strip():
            return False
        if digest != self._payload_digest(payload):
            return False
        expected = tok.split(".", 1)
        if len(expected) != 2:
            return False
        nonce, sig = expected
        want = hmac.new(
            self._secret,
            f"{action_key}|{digest}|{nonce}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(sig, want)
