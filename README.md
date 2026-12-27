# PC Command | System

One admin window for keeping a Windows PC clean: cleanup, disk usage, memory, processes, uninstall and system tools, with a live read-only Home page.

[![Latest release](https://img.shields.io/github/v/release/MrAurevo/Hub-Systeme?style=flat-square&label=&color=e53935)](https://github.com/MrAurevo/Hub-Systeme/releases/latest)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue?style=flat-square)](LICENSE)
![Platform: Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-informational?style=flat-square)

![PC Command | System home screen](docs/screenshots/ui.png)

> **No warranty.** Cleanup, uninstall, purging leftovers and the other actions that change your PC
> come **without any warranty**: they can delete data or change Windows settings, and a deletion
> may not be undoable. Back up your files or create a restore point first. The app says so again
> before every such action. See [TERMS.md](TERMS.md).

## Features

- **Home**: live CPU, RAM, GPU and disk gauges. Read-only.
- **SystemClean**: traces, caches, temporary files and the recycle bin, with a preview before anything is deleted.
- **DiskMap**: disk usage map, large files, duplicates, empty folders, disk health and space changes between two scans.
- **RamCleaner**: memory use per process, trim working sets, end selected processes.
- **ProcessHub**: live processes and Windows services.
- **UninstX**: uninstall programs and look for what they leave behind.
- **SysInspect**: drivers and recent Windows events.
- **Light Admin**: targeted tools such as print queues, power plans, startup items and scheduled tasks, sessions, restore points and Windows repair commands.
- Every action that changes the system asks for confirmation first.
- French and English interface, chosen in the app.
- No account, no telemetry.

The Hub runs as administrator: Windows asks for permission when it starts.

## Download

Get the latest version from [Releases](https://github.com/MrAurevo/Hub-Systeme/releases/latest):

- **`Hub-Systeme-Setup-<version>.exe`** (**use this one**): the installer. It installs into `C:\Program Files\Hub-Systeme\` (administrator rights), a folder only administrators can change, and adds a Start menu shortcut. Uninstall it from Windows Settings › Apps. To update, run the newer installer. An older copy installed in another folder is not reused: the installer tells you where it is, and your settings are kept.
Only the installer is published. Releases up to v2.0.6 also carried a portable `Launch-Hub-Systeme.zip`; you can still build one from source (below).

> [!WARNING]
> **Use the installer.** The Hub runs as administrator. A copy built from source and kept in your user folders can be changed by any program you run, without administrator rights, and those changes would then run with the Hub's administrator rights. Run such a copy only if you understand this, for example in Windows Sandbox.

Check the download against the SHA-256 published with the release:

```powershell
Get-FileHash .\Hub-Systeme-Setup-2.1.0.exe -Algorithm SHA256
```

```bash
sha256sum Hub-Systeme-Setup-2.1.0.exe
```

The Hub needs the Microsoft Edge WebView2 runtime, which Windows 10 and 11 normally include; the installer downloads nothing.

> [!NOTE]
> **SmartScreen or antivirus warning?** The app is not code-signed, so Windows SmartScreen may warn about an unknown publisher, and an antivirus may flag it by mistake (false positive). Check that the file comes from the [releases](https://github.com/MrAurevo/Hub-Systeme/releases) and that its SHA-256 matches the one published there, then choose "More info" › "Run anyway". If it does not match, do not run it. Never turn off your antivirus for it: when in doubt, build it from source.

Requirements: Windows 10 or 11, 64-bit.

## Privacy

- No telemetry, no account, no analytics.
- The only network request the Hub makes on its own is the optional version check: it reads the latest release from `api.github.com`. Turn it off in **About**; then the Hub makes no network request except the links you click.
- The live Home page uses a small server that listens on `127.0.0.1` only, while the Hub is open.
- Your language and update-check choice are kept in `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` (shared with other Mr-Aurevo-X apps). The Hub running as administrator only reads that file: what it saves goes to `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\Data\<your account ID>`, a folder only administrators can change. **About** lists the paths the Hub uses.

Details: [PRIVACY.md](PRIVACY.md).

## Build from source

You need Python 3.12 or later on Windows. Inno Setup 6 builds the installer.

Run from source (with the `python` on your PATH):

```powershell
python -m pip install -r requirements.txt
.\Lancer.cmd
```

Build:

```powershell
.\Build.cmd
.\Build.cmd setup
```

`Build.cmd` creates `.venv`, installs `requirements.txt` and builds `dist\Launch-Hub-Systeme\` (the exe and its `_internal` folder) and `dist\Launch-Hub-Systeme.zip`; `Build.cmd setup` also builds the installer `dist\Hub-Systeme-Setup-<version>.exe`. Lint with `ruff check .`; run the tests with `.venv\Scripts\python -m unittest discover -s tests` (the French/English check needs Node.js). More: [RELEASES.md](RELEASES.md), [ISOLATION.md](ISOLATION.md).

## Support the project

If the Hub saves you time, you can support the author: https://mraurevo.com/#support. Donations are voluntary, not a license fee, and buy no support, update or right; see [TERMS.md](TERMS.md).

## Security

Please report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Contributing

Issues are welcome (bugs, ideas); pull requests are not accepted. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Disclaimer

> [!IMPORTANT]
> **Provided as is, without warranty of any kind.** You use it at your own risk. To the extent permitted by law, the author is not liable for any damage or loss of data.
>
> **The only official downloads are the [releases of this repository](https://github.com/MrAurevo/Hub-Systeme/releases).** The author is not responsible for copies, modified versions or downloads offered anywhere else.

## License

PC Command | System is free software under the GNU General Public License, version 3 or later: GPL-3.0-or-later, see [LICENSE](LICENSE). Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); names and logos in [TRADEMARK.md](TRADEMARK.md).

Versions 2.0.6 and earlier were released under the PolyForm Noncommercial License 1.0.0 and stay under that licence.

---

https://mraurevo.com
