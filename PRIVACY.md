# Privacy — PC Command | System

Publisher: Mr-Aurevo-X · Product: PC Command | System (repository Hub-Systeme)

PC Command | System runs on your PC. It has no account, no analytics, no telemetry and no crash
reporting. The publisher (Mr-Aurevo-X) runs no server and receives no data from the app.

## 1. Network connections made by the Hub

The Hub makes one kind of outbound connection:

| When | Host | What is sent |
|---|---|---|
| When the window opens, **only if** "Check for new versions on GitHub" is on in About (it is on by default) | `api.github.com` | One HTTPS `GET /repos/Mr-Aurevo-X/Hub-Systeme/releases/latest`. GitHub sees your IP address, a `User-Agent` header naming the Hub and its version, and standard HTTPS headers. Nothing about your PC, files or settings is sent. [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement) applies. |

Turn the check off in About and the Hub makes no outbound connection at all. The cleaning,
disk, memory, process, uninstall and admin tools never use the network.

**Local metrics server.** For the live Home page (CPU, RAM, GPU, disks), the Hub listens on
`127.0.0.1:8765` (or another free port), on your own PC only. It cannot be reached from the
network, answers only requests addressed to `127.0.0.1` or `localhost`, and stops when the Hub
closes.

## 2. Links you choose to open

These open in your default browser, only when you click them. The site you open sees what any
browser visit sends (at least your IP address) under its own privacy policy:

- `github.com` — the Hub-Systeme repository and its releases (About, update banner);
- `discord.com` — the optional Discord button.

The crypto tips window only copies an address to your clipboard. Nothing is sent.

## 3. Things the Hub does not control

- **Programs it starts.** Uninstallers, Windows tools (PowerShell, SFC, DISM, Task Scheduler) and
  other Mr-Aurevo-X apps opened from the Hub run as their own programs.
- **Installer.** It downloads nothing. The Microsoft Edge WebView2 Runtime it needs is part of
  Windows 10/11; on a PC without it, install it from Microsoft yourself.
- **WebView2.** The interface is rendered by Microsoft Edge WebView2, a Windows component governed
  by Microsoft's own privacy terms and your Windows diagnostic settings.

## 4. Data stored on your PC

| Path | Content |
|---|---|
| `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` | Accent color, language and update-check choice, shared with other Mr-Aurevo-X apps. The Hub running as administrator only reads it |
| `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\Data\<your Windows account ID>\` | What the Hub running as administrator (the installed Hub always does) saves: settings you change in it (`user-settings.json`, which wins over the shared file), the SpaceDiff snapshot (`spacediff-snapshot.json`) and the last battery report (`battery-report.html`). Only administrators can change these folders; your account can read the last one. Nothing is written in `%LOCALAPPDATA%` or `%TEMP%` then |
| `%LOCALAPPDATA%\Mr-Aurevo-X\SpaceDiff\snapshot.json` | Only if you take a SpaceDiff snapshot without admin rights: the size and free space of your fixed drives, with the time |
| `%TEMP%\battery-report-<time>.html` | Only if you create a battery report (Windows `powercfg`) without admin rights |
| `C:\Program Files\Hub-Systeme\_internal\backend\tools\winclean_runtime\logs\` | SystemClean's logs, undo lists and HTML reports, kept until you uninstall the Hub (the uninstaller deletes them); also each SystemClean request and its answer (`winclean-in-*.json`, `winclean-out-*.json`), deleted as soon as the action ends. The cleaning of your own files, done without admin rights, writes nothing there or anywhere else: its request and answer go through pipes and its log lines are only shown. (Portable zip: the same folder under `_internal` next to the exe; from source: `backend\tools\winclean_runtime\logs`.) |
| `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\WebView2\<your Windows account ID>\` | Interface data (WebView2, private mode: no cookies, cache or storage kept) of the Hub running as administrator, which the installed Hub always does. Only administrators can change these folders; the last one lets your account write for WebView2. The Hub does not delete it when it closes (an admin delete in a folder your account can write to is not safe) |
| `%LOCALAPPDATA%\Mr-Aurevo-X\Hub-Systeme\WebView2\` | The same data when the Hub runs without admin rights: deleted when the Hub closes |
| `C:\Program Files\Hub-Systeme\` | The installed program (installer version) |

The Hub also **reads**, without changing them: `%LOCALAPPDATA%\PCCommand\version.json` if an
older version left one, and, for the BlackBox card on Home, `%LOCALAPPDATA%\Mr-Aurevo-X\blackbox.json`
and `%ProgramData%\BlackBox\etat.json` if the separate BlackBox app is installed.

About → "Local paths" lists these folders.

## 5. Deleting everything

1. Uninstall the Hub from Windows Settings → Apps (or delete the portable folder).
2. Delete `%LOCALAPPDATA%\Mr-Aurevo-X\SpaceDiff\`.
3. Delete `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` if no other Mr-Aurevo-X app uses it.
4. Delete `%LOCALAPPDATA%\Mr-Aurevo-X\Hub-Systeme\` if it is still there (the Hub was stopped before it could clean up).
5. Delete `%ProgramData%\Mr-Aurevo-X\Hub-Systeme\` (WebView2 data and the admin Hub's own files; administrator rights needed).

Because the publisher holds no data about you, there is nothing to request or erase on the
publisher's side.

## 6. Contact

Questions: open an issue on <https://github.com/Mr-Aurevo-X/Hub-Systeme/issues>.
Security problems: see [`SECURITY.md`](SECURITY.md) (private reporting).
