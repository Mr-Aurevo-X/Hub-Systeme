# Isolated runtime (Windows)

PC Command | System is a **Windows desktop** app: a self-contained build (Python runtime bundled with PyInstaller, one folder: the exe and `_internal`) that renders its HTML/JS UI with the **Microsoft Edge WebView2 Runtime** (built into Windows 10/11). It runs as **Administrator** (Windows asks when it starts), installed in `C:\Program Files\Hub-Systeme\`. A Linux Docker image cannot run it. Isolation means a **frozen Windows runtime**, not a container OS swap.

## 1. Keep a known-good installer

Each GitHub Release ships `Hub-Systeme-Setup-<version>.exe`. Keep the installer of a version that works for you: reinstalling it restores that exact build. The release also ships `SHA256SUMS.txt`: keep it with the installer to check the file before reinstalling (see `RELEASES.md`).

## 2. Windows Sandbox

Create a `.wsb` file (example):

```xml
<Configuration>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>C:\path\to\folder-with-setup</HostFolder>
      <ReadOnly>true</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>cmd.exe /c echo Run the setup from the mapped folder</Command>
  </LogonCommand>
</Configuration>
```

Run the setup inside the sandbox. Windows Sandbox includes WebView2 on current Windows builds; on older ones, install the WebView2 Runtime first.

## 3. Running from source

Use Python 3.12 or later and the exact pins of `requirements.txt`:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python host.py
```

`Build.cmd` builds the same self-contained folder and zip as the official release, and `Build.cmd setup` the installer (see the README). Run from source or from the portable zip, the Hub's files sit in a folder you can change: keep that for development or a sandbox, and install the setup for daily use (see `SECURITY.md`).

## 4. No OS-forever promise

The publisher does **not** guarantee future Windows builds. Keeping an installer + sandbox is how the app stays usable without waiting for patches.

## 5. Windows SmartScreen ("potentially unsafe")

Windows may flag the app as **potentially unsafe** or show "Windows protected your PC": official installers are **not Authenticode-signed** (no paid publisher code-signing certificate) and may lack Microsoft download reputation. That is a **SmartScreen reputation warning**, not an antivirus malware verdict. Check the installer against `SHA256SUMS.txt` from the same release. See also `TERMS.md`.
