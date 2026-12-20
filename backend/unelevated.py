# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Start a program with the user's normal rights while the Hub runs as admin.

Taken from Hub-Securite (backend/unelevated.py), reduced to what this Hub uses.
A program a normal user can replace must not inherit the Hub's admin token:
whoever wrote it would get admin rights through the Hub.
When the Hub is not elevated, programs start the ordinary way.
"""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

_SAFER_SCOPEID_USER = 2
_SAFER_LEVELID_NORMALUSER = 0x20000
_SAFER_LEVEL_OPEN = 1
_TOKEN_INTEGRITY_LEVEL = 25
_SE_GROUP_INTEGRITY = 0x20
_MEDIUM_INTEGRITY_SID = "S-1-16-8192"


def is_elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


class _SidAndAttributes(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]


def _api():
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.SaferCreateLevel.argtypes = [
        wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p,
    ]
    advapi32.SaferCreateLevel.restype = wintypes.BOOL
    advapi32.SaferComputeTokenFromLevel.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE),
        wintypes.DWORD, ctypes.c_void_p,
    ]
    advapi32.SaferComputeTokenFromLevel.restype = wintypes.BOOL
    advapi32.SaferCloseLevel.argtypes = [wintypes.HANDLE]
    advapi32.SaferCloseLevel.restype = wintypes.BOOL
    advapi32.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi32.GetLengthSid.argtypes = [ctypes.c_void_p]
    advapi32.GetLengthSid.restype = wintypes.DWORD
    advapi32.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    advapi32.SetTokenInformation.restype = wintypes.BOOL
    advapi32.CreateProcessAsUserW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInformation),
    ]
    advapi32.CreateProcessAsUserW.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return advapi32, kernel32


def _normal_user_token() -> int:
    """Copy of the Hub's token without the Administrators group, at medium integrity."""
    advapi32, kernel32 = _api()
    level = wintypes.HANDLE()
    if not advapi32.SaferCreateLevel(
        _SAFER_SCOPEID_USER, _SAFER_LEVELID_NORMALUSER, _SAFER_LEVEL_OPEN, ctypes.byref(level), None
    ):
        raise OSError(ctypes.get_last_error(), "SaferCreateLevel failed")
    token = wintypes.HANDLE()
    try:
        if not advapi32.SaferComputeTokenFromLevel(level, None, ctypes.byref(token), 0, None):
            raise OSError(ctypes.get_last_error(), "SaferComputeTokenFromLevel failed")
    finally:
        advapi32.SaferCloseLevel(level)
    sid = ctypes.c_void_p()
    if not advapi32.ConvertStringSidToSidW(_MEDIUM_INTEGRITY_SID, ctypes.byref(sid)):
        kernel32.CloseHandle(token)
        raise OSError(ctypes.get_last_error(), "ConvertStringSidToSidW failed")
    try:
        label = _SidAndAttributes(sid, _SE_GROUP_INTEGRITY)
        size = ctypes.sizeof(label) + advapi32.GetLengthSid(sid)
        if not advapi32.SetTokenInformation(token, _TOKEN_INTEGRITY_LEVEL, ctypes.byref(label), size):
            kernel32.CloseHandle(token)
            raise OSError(ctypes.get_last_error(), "SetTokenInformation failed")
    finally:
        kernel32.LocalFree(sid)
    return int(token.value)


def spawn(argv: list[str], *, force: bool = False) -> int:
    """Start argv[0] (an absolute path) without admin rights and without waiting; return its pid.

    ``force`` takes the non-admin path even when the Hub is not elevated (tests).
    """
    if not (force or is_elevated()):
        proc = subprocess.Popen(
            argv, shell=False,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return proc.pid
    import _winapi

    advapi32, kernel32 = _api()
    token = _normal_user_token()
    try:
        si = _StartupInfo()
        si.cb = ctypes.sizeof(si)
        pi = _ProcessInformation()
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        if not advapi32.CreateProcessAsUserW(
            token, argv[0], cmdline, None, None, False, 0, None, None, ctypes.byref(si), ctypes.byref(pi)
        ):
            raise OSError(ctypes.get_last_error(), "CreateProcessAsUserW failed")
    finally:
        kernel32.CloseHandle(token)
    _winapi.CloseHandle(pi.hProcess)
    _winapi.CloseHandle(pi.hThread)
    return int(pi.dwProcessId)


# ── A program run as the signed-in user, with pipes, from the elevated Hub ──────────────────
#
# SystemClean deletes in the user's own folders with a process that has no admin rights, so a
# junction planted there can never turn a delete into one done as administrator. That process
# gets the token of the desktop shell (Explorer): the user's real, filtered token, as Windows gave
# it at sign-in. The Safer token above is only a copy of the Hub's own token with the
# Administrators group removed, and Software Restriction Policies (Safer) are deprecated.
# CreateProcessWithTokenW needs SeImpersonatePrivilege, which an elevated administrator holds.
# Requests and answers travel over anonymous pipes, never through a file in a folder the user
# can write to. If no such token can be had, nothing runs: the caller must not fall back to admin.


class UnelevatedUnavailable(OSError):
    """No process without admin rights can be started for the user: do not fall back to admin."""


_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_TOKEN_ASSIGN_PRIMARY = 0x0001
_TOKEN_DUPLICATE = 0x0002
_TOKEN_QUERY = 0x0008
_TOKEN_ADJUST_DEFAULT = 0x0080
_TOKEN_ADJUST_SESSIONID = 0x0100
_TOKEN_USER = 1
_TOKEN_SESSION_ID = 12
_TOKEN_ELEVATION = 20
_SECURITY_IMPERSONATION = 2
_TOKEN_PRIMARY = 1
_MEDIUM_RID = 0x2000
_HIGH_RID = 0x3000
_CREATE_NEW_CONSOLE = 0x00000010
_CREATE_UNICODE_ENVIRONMENT = 0x00000400
_STARTF_USESHOWWINDOW = 0x00000001
_STARTF_USESTDHANDLES = 0x00000100
_SW_HIDE = 0
_HANDLE_FLAG_INHERIT = 0x1
_WAIT_TIMEOUT = 0x102
_INFINITE = 0xFFFFFFFF


def _token_api():
    advapi32, kernel32 = _api()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
    advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    advapi32.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.DuplicateTokenEx.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi32.DuplicateTokenEx.restype = wintypes.BOOL
    advapi32.CreateProcessWithTokenW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
        ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInformation),
    ]
    advapi32.CreateProcessWithTokenW.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    kernel32.SetHandleInformation.restype = wintypes.BOOL
    user32.GetShellWindow.argtypes = []
    user32.GetShellWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    userenv.CreateEnvironmentBlock.argtypes = [ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.BOOL]
    userenv.CreateEnvironmentBlock.restype = wintypes.BOOL
    userenv.DestroyEnvironmentBlock.argtypes = [ctypes.c_void_p]
    userenv.DestroyEnvironmentBlock.restype = wintypes.BOOL
    return advapi32, kernel32, user32, userenv


def _token_info(advapi32, token: int, info_class: int) -> ctypes.Array:
    size = wintypes.DWORD(0)
    advapi32.GetTokenInformation(token, info_class, None, 0, ctypes.byref(size))
    # Fixed-size classes (TokenElevation, TokenSessionId) want their exact size.
    buf = ctypes.create_string_buffer(int(size.value) or 4)
    if not advapi32.GetTokenInformation(token, info_class, buf, len(buf), ctypes.byref(size)):
        raise OSError(ctypes.get_last_error(), "GetTokenInformation failed")
    return buf


def token_facts(token: int) -> dict:
    """User SID, session, elevation and integrity level (RID) of a token."""
    advapi32, kernel32, _user32, _userenv = _token_api()
    user = _token_info(advapi32, token, _TOKEN_USER)
    sid_ptr = _SidAndAttributes.from_buffer(user).Sid
    text = ctypes.c_void_p()
    if not advapi32.ConvertSidToStringSidW(sid_ptr, ctypes.byref(text)):
        raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
    try:
        sid = ctypes.wstring_at(text.value)
    finally:
        kernel32.LocalFree(text)
    session = wintypes.DWORD.from_buffer(_token_info(advapi32, token, _TOKEN_SESSION_ID)).value
    elevated = wintypes.DWORD.from_buffer(_token_info(advapi32, token, _TOKEN_ELEVATION)).value
    label = _token_info(advapi32, token, _TOKEN_INTEGRITY_LEVEL)
    il_sid = _SidAndAttributes.from_buffer(label).Sid
    count = advapi32.GetSidSubAuthorityCount(il_sid).contents.value
    rid = advapi32.GetSidSubAuthority(il_sid, count - 1).contents.value if count else 0
    return {"sid": sid, "session": int(session), "elevated": bool(elevated), "integrity": int(rid)}


def check_shell_token(shell: dict, own: dict) -> str | None:
    """Why the desktop's token cannot be used for the user's process, or None if it can.

    It must be the Hub user's own token, in the Hub's session, not elevated, at medium integrity.
    With UAC off the shell runs elevated: refused, since the process would have admin rights.
    """
    if not shell.get("sid") or shell.get("sid") != own.get("sid"):
        return "other-user"
    if shell.get("session") != own.get("session"):
        return "other-session"
    if shell.get("elevated"):
        return "elevated"
    if not _MEDIUM_RID <= int(shell.get("integrity") or 0) < _HIGH_RID:
        return "integrity"
    return None


def shell_user_token() -> int:
    """Primary token for a new process, copied from the desktop shell's token once it is checked."""
    advapi32, kernel32, user32, _userenv = _token_api()
    hwnd = user32.GetShellWindow()
    pid = wintypes.DWORD(0)
    if not hwnd or not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
        raise UnelevatedUnavailable("no-shell")
    hproc = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        raise UnelevatedUnavailable(f"open-shell:{ctypes.get_last_error()}")
    shell_tok = wintypes.HANDLE()
    try:
        if not advapi32.OpenProcessToken(hproc, _TOKEN_QUERY | _TOKEN_DUPLICATE, ctypes.byref(shell_tok)):
            raise UnelevatedUnavailable(f"open-shell-token:{ctypes.get_last_error()}")
    finally:
        kernel32.CloseHandle(hproc)
    try:
        own_tok = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(own_tok)):
            raise UnelevatedUnavailable(f"open-own-token:{ctypes.get_last_error()}")
        try:
            own = token_facts(own_tok)
        finally:
            kernel32.CloseHandle(own_tok)
        reason = check_shell_token(token_facts(shell_tok), own)
        if reason:
            raise UnelevatedUnavailable(reason)
        primary = wintypes.HANDLE()
        access = (_TOKEN_QUERY | _TOKEN_DUPLICATE | _TOKEN_ASSIGN_PRIMARY
                  | _TOKEN_ADJUST_DEFAULT | _TOKEN_ADJUST_SESSIONID)
        if not advapi32.DuplicateTokenEx(
            shell_tok, access, None, _SECURITY_IMPERSONATION, _TOKEN_PRIMARY, ctypes.byref(primary)
        ):
            raise UnelevatedUnavailable(f"duplicate:{ctypes.get_last_error()}")
        return int(primary.value)
    finally:
        kernel32.CloseHandle(shell_tok)


class _TokenProcess:
    """A process started by CreateProcessWithTokenW, with the parts of Popen the callers use."""

    def __init__(self, handle: int, pid: int, stdin, stdout, stderr) -> None:
        self._handle = handle
        self.pid = pid
        self.stdin, self.stdout, self.stderr = stdin, stdout, stderr
        self.returncode: int | None = None

    def poll(self) -> int | None:
        import _winapi

        if self.returncode is None and _winapi.WaitForSingleObject(self._handle, 0) == 0:
            self.returncode = _winapi.GetExitCodeProcess(self._handle)
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        import _winapi

        if self.returncode is None:
            ms = _INFINITE if timeout is None else max(0, int(timeout * 1000))
            if _winapi.WaitForSingleObject(self._handle, ms) == _WAIT_TIMEOUT:
                raise subprocess.TimeoutExpired("user process", timeout)
            self.returncode = _winapi.GetExitCodeProcess(self._handle)
        return self.returncode

    def kill(self) -> None:
        import _winapi

        try:
            _winapi.TerminateProcess(self._handle, 1)
        except OSError:
            pass

    def __del__(self) -> None:
        import _winapi

        try:
            _winapi.CloseHandle(self._handle)
        except (OSError, TypeError, AttributeError):
            pass


def _start_with_token(token: int, argv: list[str], cwd: str | None):
    import _winapi
    import msvcrt
    import os

    advapi32, kernel32, _user32, userenv = _token_api()
    ends: list[int] = []
    try:
        in_r, in_w = _winapi.CreatePipe(None, 0)
        out_r, out_w = _winapi.CreatePipe(None, 0)
        err_r, err_w = _winapi.CreatePipe(None, 0)
        ends = [in_r, in_w, out_r, out_w, err_r, err_w]
        for h in (in_r, out_w, err_w):  # the child's ends
            kernel32.SetHandleInformation(h, _HANDLE_FLAG_INHERIT, _HANDLE_FLAG_INHERIT)
        env = ctypes.c_void_p()
        if not userenv.CreateEnvironmentBlock(ctypes.byref(env), token, False):
            raise UnelevatedUnavailable(f"environment:{ctypes.get_last_error()}")
        desktop = ctypes.create_unicode_buffer("winsta0\\default")
        si = _StartupInfo()
        si.cb = ctypes.sizeof(si)
        si.lpDesktop = ctypes.cast(desktop, wintypes.LPWSTR)
        si.dwFlags = _STARTF_USESTDHANDLES | _STARTF_USESHOWWINDOW
        si.wShowWindow = _SW_HIDE
        si.hStdInput, si.hStdOutput, si.hStdError = in_r, out_w, err_w
        pi = _ProcessInformation()
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        try:
            ok = advapi32.CreateProcessWithTokenW(
                token, 0, argv[0], cmdline, _CREATE_NEW_CONSOLE | _CREATE_UNICODE_ENVIRONMENT,
                env, cwd or os.path.join(windows_dir(), "System32"), ctypes.byref(si), ctypes.byref(pi),
            )
            error = ctypes.get_last_error()
        finally:
            userenv.DestroyEnvironmentBlock(env)
        if not ok:
            raise UnelevatedUnavailable(f"start:{error}")
        kernel32.CloseHandle(pi.hThread)
        for h in (in_r, out_w, err_w):
            kernel32.CloseHandle(h)
            ends.remove(h)
        stdin = os.fdopen(msvcrt.open_osfhandle(in_w, 0), "wb")
        ends.remove(in_w)
        stdout = os.fdopen(msvcrt.open_osfhandle(out_r, os.O_RDONLY), "rb")
        ends.remove(out_r)
        stderr = os.fdopen(msvcrt.open_osfhandle(err_r, os.O_RDONLY), "rb")
        ends.remove(err_r)
        return _TokenProcess(int(pi.hProcess), int(pi.dwProcessId), stdin, stdout, stderr)
    finally:
        for h in ends:
            kernel32.CloseHandle(h)
        kernel32.CloseHandle(token)


def start_as_user(argv: list[str], *, cwd: str | None = None):
    """Start argv[0] (an absolute path) as the signed-in user, without admin rights, with pipes.

    Returns a Popen-like object (stdin, stdout, stderr, pid, poll, wait, kill). When the Hub is
    not elevated, an ordinary child process. Raises UnelevatedUnavailable when the Hub has admin
    rights and no process without them can be started.
    """
    if not is_elevated():
        return subprocess.Popen(
            argv, shell=False, cwd=cwd,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return _start_with_token(shell_user_token(), argv, cwd)


def communicate(proc, input_bytes: bytes = b"", *, timeout: float = 3600.0,
                max_output: int = 16 * 1024 * 1024) -> tuple[int, bytes, bytes]:
    """Send input_bytes, wait for the process, and return (exit code, stdout, stderr).

    Each output is cut at max_output bytes. A program the process started that kept a pipe
    open cannot hold the Hub: once the process has exited, its output is read for 5 s more.
    On timeout the process is killed and subprocess.TimeoutExpired is raised.
    """
    import threading

    bufs = {"out": bytearray(), "err": bytearray()}

    def reader(stream, key: str) -> None:
        buf = bufs[key]
        try:
            while True:
                chunk = stream.read1(65536)
                if not chunk:
                    return
                room = max_output - len(buf)
                if room > 0:
                    buf.extend(chunk[:room])
        except (OSError, ValueError):
            return

    def writer() -> None:
        try:
            if input_bytes:
                proc.stdin.write(input_bytes)
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    threads = [
        threading.Thread(target=writer, daemon=True),
        threading.Thread(target=reader, args=(proc.stdout, "out"), daemon=True),
        threading.Thread(target=reader, args=(proc.stderr, "err"), daemon=True),
    ]
    for t in threads:
        t.start()
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        # TerminateProcess only starts the end of the process: wait for it, as subprocess.run
        # does, so the caller never gets the timeout while the process still holds its files.
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        raise
    finally:
        for t in threads[1:]:
            t.join(5)
        for stream, t in ((proc.stdout, threads[1]), (proc.stderr, threads[2])):
            if not t.is_alive():
                try:
                    stream.close()
                except OSError:
                    pass
    return int(code), bytes(bufs["out"]), bytes(bufs["err"])


def run_as_user(argv: list[str], input_bytes: bytes = b"", *, timeout: float = 3600.0,
                max_output: int = 16 * 1024 * 1024, on_start=None) -> tuple[int, bytes, bytes]:
    """start_as_user + communicate. on_start(proc) lets the caller keep the process to stop it."""
    proc = start_as_user(argv)
    if on_start is not None:
        on_start(proc)
    return communicate(proc, input_bytes, timeout=timeout, max_output=max_output)


def windows_dir() -> str:
    """Windows folder as Windows reports it (WINDIR / SystemRoot can be set by the user)."""
    buf = ctypes.create_unicode_buffer(260)
    try:
        n = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, 260)
    except (AttributeError, OSError):
        n = 0
    return buf.value if 0 < n < 260 else r"C:\Windows"


def existing_dir(path) -> "Path | None":
    """Resolve a path that came from the page; return it only if it is an existing directory.

    Used before open_with_shell so the page can never make the shell launch a file.
    """
    from pathlib import Path

    raw = str(path or "").strip().strip('"')
    if not raw:
        return None
    try:
        p = Path(raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    try:
        return p if p.is_dir() else None
    except OSError:
        return None


# File types a click from the page may open with their default app. Anything else is only
# shown selected in Explorer: a type missing from a deny-list would otherwise be launched.
OPENABLE_EXTS = frozenset({
    ".txt", ".log", ".md", ".csv", ".json", ".xml", ".pdf", ".rtf", ".odt", ".ods", ".odp",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".ico",
    ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus",
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv",
})


def open_document(path) -> "str | None":
    """Open an existing local file from the page: a known document type opens with its app,
    any other file is shown selected in its folder. Returns "opened", "shown" or None."""
    from pathlib import Path

    raw = str(path or "").strip().strip('"')
    if not raw or raw.startswith("\\\\") or raw.startswith("//"):
        return None
    try:
        p = Path(raw).resolve(strict=True)
        if not p.is_file() or str(p).startswith("\\\\"):
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    if p.suffix.lower() in OPENABLE_EXTS:
        open_with_shell(str(p))
        return "opened"
    open_with_shell(str(p), select=True)
    return "shown"


def open_with_shell(target: str, *, select: bool = False) -> None:
    """Open a file, folder or https URL with its default app, without admin rights.

    The app that opens a file type or a link is chosen in the user's own registry (HKCU),
    which any program the user runs can change. explorer.exe hands the request to the
    desktop shell, which runs with the user's normal rights. ``select`` shows the item
    selected in its folder instead of opening it.
    """
    import os

    explorer = os.path.join(windows_dir(), "explorer.exe")
    if select:
        subprocess.Popen([explorer, f"/select,{target}"], shell=False)
        return
    if not is_elevated():
        os.startfile(target)  # type: ignore[attr-defined]
        return
    subprocess.Popen([explorer, target], shell=False)
