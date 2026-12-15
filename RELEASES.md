# Release channels

PC Command | System ships through the GitHub Releases of this repository:

**https://github.com/Mr-Aurevo-X/Hub-Systeme/releases**

Each release carries:

| Asset | What it is |
|:--|:--|
| `Hub-Systeme-Setup-<version>.exe` | **Recommended.** Inno Setup installer: installs into `C:\Program Files\Hub-Systeme\` (only administrators can change it), Start-menu shortcut, uninstaller. The app is a self-contained build (PyInstaller, one folder: the exe and `_internal`): no Python install needed. |
| `SHA256SUMS.txt` | The SHA-256 checksum of every other file of the release. |

Since v2.1.0 only the installer is published; releases up to v2.0.6 also carried a portable `Launch-Hub-Systeme.zip`. A portable folder and zip can still be built from source (`Build.cmd`, see the README).

Updates are never installed silently: when the optional version check finds a newer release, the app tells you and you choose what to do.

## Checking a download

Compare the installer's checksum with its line in `SHA256SUMS.txt`:

```powershell
Get-FileHash .\<installer>.exe -Algorithm SHA256
```

The two values must match. If they do not, delete the file and download it again from the release
page.

## Stable

Production tags (`vX.Y.Z`) on the default branch. GitHub "Latest" non-prerelease. Use this unless you are testing.

## Beta

Prerelease tags named `*-beta.*` (GitHub prerelease flag). Expect breakage. Not for daily machines.

## Nightly / Dev

Convention only: `nightly-YYYYMMDD`. There is no automated nightly build: to try unreleased changes, build from source (`Build.cmd`, see the README).

## Isolation

Keep the installer of a known-good version and use Windows Sandbox when you want the app to outlive host OS churn. See `ISOLATION.md`.

## Release history

- **v2.1.0**: license changed to GPL-3.0-or-later; security hardening of the elevated Hub, which is
  now a one-folder build installed only in Program Files (no more unpacking to `%TEMP%`);
  "without warranty" shown before every destructive action; see [CHANGELOG.md](CHANGELOG.md).
- **v2.0.6**: clean build from a dedicated virtual environment (smaller exe, only the hub's own
  dependencies; only git-tracked files are bundled, so no local logs can ship). The portable zip
  now ships `LICENSE` and `NOTICE`. `NOTICE` credits every bundled third-party component. The
  installer refuses to uninstall or upgrade while the hub is still running.
- **v2.0.5**: legal texts refreshed (product "PC Command | System"), verbatim `LICENSE` + `NOTICE`.
- **v2.0.4**: Windows installer (Inno Setup) next to the portable zip.
