# Changelog

## 2.1.9

- **DiskMap no longer deletes for good what the Recycle Bin cannot take.** Before, an item too big for the Recycle Bin
  could be permanently deleted. Now it stays where it is and a message says why; the same applies when the drive has no
  Recycle Bin, when the bin is turned off or when the path is too long. This version cannot bring back files already
  deleted.
- Traces: the list now shows what will be deleted in subfolders too (clipboard history, screenshots). Before, those files
  were deleted without being listed.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.8

- DiskMap: a deleted file or folder now leaves the lists right away.
- RamCleaner: everything is in English when the app is in English.
- About shows the current name, "PC Command | System", and the project's new address, github.com/MrAurevo/Hub-Systeme.
- About: the Copy, legal text and Close buttons have their normal look again.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.7

- Security: serious actions now also ask for a Yes in a Windows message box: stopping programs or services, deleting files, cleaning, uninstalling, applying optimizations, starting a program at sign-in.
- Security: the app, which runs as administrator, is better separated from the other programs of your session, and its window runs only the app's own scripts.
- Security: live figures can be read only by the app, and critical Windows services are better protected.
- Security: fewer uninstallers are started with administrator rights. When one needs them, a message asks you to start it from Windows Settings.
- SystemClean: "Official uninstall" and "Purge leftovers" work again. They act only on the line you chose and confirmed.
- Starting a program at sign-in works again when the PC and the account have the same name.
- The title bar shows the app name and version.
- The author's name is now shown as Mr-Aurevo.
- Updates: release pages are also accepted from the project's new GitHub home, MrAurevo. Install this version so that the
  button of an update notice keeps opening the release page after the move; earlier versions refuse the new address.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.6

- New app icon.
- DiskMap: the map tiles display correctly.
- SystemClean and DiskMap: results shown as tables instead of raw data.
- The close button follows the language.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.5

- **English interface: the messages of the tools are now in English.** Errors, refusals, progress and the names and
  descriptions of the cleaning categories were often in French. The log files and the exported report are still in
  French, and messages written by Windows itself stay in the language of Windows.
- French interface: several messages that had lost their accents or were unclear are corrected.
- SystemClean: closing the window while a cleaning or a repair is running now stops it, like the Cancel button.
- SystemClean and DiskMap: switching to another tool while one is still loading no longer shows an error.
- A settings file that cannot be read is no longer replaced when you change the language or an option, which erased
  the other settings.
- About, "check for updates" box: when the choice cannot be saved, the box goes back to its previous state and a
  message says so. It used to look saved, then came back at the next start.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.4

Security patch release.

- Security: Windows tools the hub starts (PowerShell, powercfg, logoff and others) are now launched by their full path in the Windows system folder, so a program with the same name elsewhere cannot be run in their place.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.3

- About: the app version is shown again (it read "Version ?" when the dashboard took a few seconds to load).

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.2

Security patch release.

- Security: a path sent by the interface opens only if it is an existing folder.
- Quick search and recent files open only documents, images, audio and video; any other file is shown selected in Explorer instead of being launched. The cleaner shows files in Explorer instead of opening them.
- Security: more values (battery, printers, traces) are escaped before display.
- Crypto tips: the dialog now works the same way in every app; the Discord and tips buttons no longer open twice per click; XRP and XLM are shown with no destination tag or memo.
- Build: every Python dependency of the app is now pinned to an exact version.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.1

- Security: the app run as administrator refuses whole drives, `C:\Users` and `ProgramData` as targets, and never opens a shortcut or script file (`.lnk`, `.url`, `.hta`, `.reg`…).
- Window: it finds its own window instead of the one in front, gets its normal size back after minimise or maximise, and can no longer be resized by its edges while maximised; the resize edges no longer get in the way of the window buttons, and dialogs are centred.
- Installer: the app starts after setup with your normal user rights.
- Installer: the app always installs under `C:\Program Files`; a copy installed elsewhere by an older version is reported, and its desktop shortcut removed.
- A task that runs out of time is now fully stopped before the app moves on, so it no longer keeps its files busy.
- French: jump lists are labelled « Listes de raccourcis ».
- Legal: the in-app terms now say they are governed by Belgian law, like `TERMS.md`; About states the GPL, the source link and the absence of warranty.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 2.1.0

- License changed to GPL-3.0-or-later. Versions 2.0.6 and earlier stay under the PolyForm Noncommercial License 1.0.0.
- New legal files: `SECURITY.md` (private vulnerability reporting), `THIRD_PARTY_NOTICES.md`, rewritten `TERMS.md`, `PRIVACY.md`, `TRADEMARK.md`, `NOTICE` and the in-app legal pages (French and English). The installer shows the GPL and ships `LICENSE`, `LICENSE.fr.md`, `NOTICE`, `THIRD_PARTY_NOTICES.md` and `TRADEMARK.md`.
- Every confirmation before a destructive action now says that it comes without warranty and suggests a backup or restore point first.
- About: version, source code link, GPL notice and "provided as is, without warranty".
- Crypto tips window: donation terms shown (voluntary, not a license fee, no refund, check address and network); XRP marked "no destination tag", XLM "no memo". The button is translated.
- Security hardening of the elevated Hub:
  - only known views can be opened from `--view` or the URL hash;
  - PowerShell strings escape every quote character PowerShell accepts;
  - links (`.lnk`, `.url`) and script files are never opened from the Hub;
  - official uninstall and leftover purge rebuild their targets on the backend;
  - folder deletion never follows junctions or symbolic links;
  - device-path forms (`\\?\`, `\\.\`) cannot bypass the protected-path check;
  - the installed Hub loads only its bundled interface and never looks for helper apps in the drive root;
  - the local metrics server answers only the Hub page on `127.0.0.1`;
  - PowerShell and the Windows tools the Hub starts come from Windows folders, never from the user's Documents modules;
  - the unused "open the dedicated app" functions, which started a `Lancer.cmd` from user-writable folders with admin rights, are removed;
  - an uninstaller gets admin rights only when it and every file it is handed are in Program Files or System32; others (per-user apps) start with the user's normal rights;
  - files, folders and links open through the Windows desktop, without the Hub's admin rights;
  - the Hub is now built as one folder (the exe and `_internal`) instead of a single exe that unpacked its Python, interface and scripts into `%TEMP%` on each start; the installer always puts it in `C:\Program Files\Hub-Systeme\`, and an older copy in another folder is not reused (the installer says where it is; settings are kept);
  - the requests passed to the admin PowerShell are written next to it, not in `%TEMP%`.
  - the page can call only the API methods it is meant to use: the window and metrics wiring methods are private, and a name the page sends by hand (a private attribute, a `__self__`) is refused before it reaches the Python side; only the method names written in `backend/bridge_guard.py` go through.
  - the WebView2 data folder (private mode) is no longer a new folder in `%TEMP%` on each start. The Hub running as administrator (the installed Hub always does) keeps it in `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\WebView2\<user SID>`: WebView2 drops its admin rights on launch, so it cannot write in Program Files. The folders on the way are created with rights only administrators can change (set at creation; links and unknown owners refused; a folder the same user created first is taken over); only the last one lets the user write, and the Hub does not delete it on close. Without admin rights: `%LOCALAPPDATA%\Mr-Aurevo-X\Hub-Systeme\WebView2`, deleted on close.
  - the Hub running as administrator writes nothing in `%LOCALAPPDATA%`, `%APPDATA%` or `%TEMP%`, where any program of the user could plant a junction: the settings changed there, the SpaceDiff snapshot and the battery report go to `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\Data\<user SID>` (same protected folders as WebView2, read-only for the user), and its PowerShell keeps its module cache there too. The shared `user-settings.json` is only read, without following links or hard links; the Hub's own settings file wins over it.
  - every delete in the user's own files runs without admin rights: SystemClean's user categories (Temp, caches, Recent, jump lists, Downloads, screenshots, user crash dumps…), the Recycle Bin, Recent shortcuts, the icon cache rebuild, the user's Startup entries, leftovers outside admin-only folders and DiskMap's moves to the Recycle Bin go to a worker (`api\Invoke-WinCleanUserApi.ps1`) started with the desktop's own token (Explorer's, checked: same user, same session, not elevated, medium integrity). The request and the answer go through pipes, never through a file; the worker refuses to run with admin rights and writes no file. A junction in those folders can only lead it to what the user may delete anyway. If it cannot start (Explorer stopped, Hub started by another account, UAC off), nothing is deleted there and SystemClean says so.
  - the admin PowerShell keeps only Windows Update's download cache, Delivery Optimization, Prefetch, system crash dumps (`Minidump`, `LiveKernelReports`) and `Windows\Logs`, and cleans a folder only if it and every folder above it can be changed by administrators only (owner and permissions checked before each cleanup and before entering each subfolder). `Windows\Temp` is not one of them, since every account can add files there: it is now cleaned without admin rights, of what your account may delete. SystemClean takes its Windows and profile folders from Windows and the registry (not `%WINDIR%`, `%USERPROFILE%`), refuses a cleanup folder that is, or sits under, a junction or link, removes a nested link as a link without entering it, and its fallback after a failed delete never walks a link.
  - the setup's "Launch" box starts the Hub as the user who ran the setup (`runasoriginaluser`), not with the setup's admin token and environment; the Hub then asks for admin rights itself (UAC).
- Releases now carry the installer only: the portable zip is no longer published. `Build.cmd` still builds one from source (the exe and its `_internal` folder, with the license files); it runs from a folder you can change, so the README and `SECURITY.md` recommend the installer.
- Fixed: the Discord button opened the link twice; Home showed no gauges when another app already used port 8765; the window buttons stayed in French in English.
- Tests: `python -m unittest discover -s tests` (elevation rules, same French and English texts, methods the page can call, WebView2 and admin data folders, nothing written in the user's folders when elevated, cleanup never going through a junction, user files cleaned only without admin rights and admin-only folders checked, metrics port not shared, setup's launch box).
- The version check sends `Hub-Systeme/<version>` as User-Agent.
- Build from source with `Build.cmd` (self-contained: creates `.venv`, installs `requirements.txt`). The exe carries publisher, product and version in its Windows file details.
- Issues are welcome; pull requests are not accepted (issue templates added, the auto-close workflow removed).

## 2.0.6 and earlier

See [RELEASES.md](RELEASES.md) and the [GitHub Releases](https://github.com/Mr-Aurevo-X/Hub-Systeme/releases).
