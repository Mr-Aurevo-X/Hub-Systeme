# Third-party notices — PC Command | System

PC Command | System is licensed under GPL-3.0-or-later (see `LICENSE`). It is built from
third-party components that keep their own licenses. All of them are compatible with the GPL.
This file lists what ships inside `Launch-Hub-Systeme.exe` (a PyInstaller one-file build) and
the installer. Versions are the ones pinned in `requirements.txt` and used by `scripts/build.ps1`.

## Python packages in the exe

| Package | Version | License | Source |
|---|---|---|---|
| pywebview | 5.4 | BSD-3-Clause | https://github.com/r0x0r/pywebview |
| pythonnet | 3.2.1 | MIT | https://github.com/pythonnet/pythonnet |
| clr_loader | 0.3.1 | MIT | https://github.com/pythonnet/clr-loader |
| bottle | 0.13.5 | MIT | https://github.com/bottlepy/bottle |
| proxy_tools | 0.1.0 | MIT | https://github.com/jtushman/proxy_tools |
| typing_extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| cffi | 2.1.1 | MIT-0 | https://github.com/python-cffi/cffi |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| psutil | 6.1.1 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| nvidia-ml-py (pynvml) | 13.610.43 | BSD-3-Clause | https://pypi.org/project/nvidia-ml-py/ |
| pyperclip | 1.9.0 | BSD-3-Clause | https://github.com/asweigart/pyperclip |

## Runtime and native files in the exe

| Component | License | Notes |
|---|---|---|
| Python 3.13 runtime and standard library (`python313.dll`, extension modules) | PSF-2.0 | https://www.python.org — includes zlib (zlib license), Expat (`pyexpat`, MIT), bzip2 (`_bz2`, bzip2 license), liblzma (`_lzma`, 0BSD / public domain), libmpdec (`_decimal`, BSD-2-Clause) |
| OpenSSL 3 (`libcrypto-3.dll`, `libssl-3.dll`) | Apache-2.0 | Shipped with Python, used for the HTTPS update check |
| libffi (`libffi-8.dll`) | MIT | Shipped with Python |
| Microsoft Visual C++ runtime (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`) | Microsoft redistributable license | Microsoft libraries redistributed with Python. The Universal CRT is not shipped: Windows 10 and 11 include it. |
| PyInstaller 6.12 bootloader | GPL-2.0-or-later with the bootloader exception | https://pyinstaller.org |
| Microsoft WebView2 SDK (`Microsoft.Web.WebView2.Core.dll`, `Microsoft.Web.WebView2.WinForms.dll`, `WebView2Loader.dll`) | BSD-3-Clause-style license, Copyright (C) Microsoft Corporation | Shipped inside pywebview |
| `WebBrowserInterop.x64.dll`, `WebBrowserInterop.x86.dll` | BSD-3-Clause | Part of pywebview |
| `Python.Runtime.dll` | MIT | Part of pythonnet |
| `ClrLoader.dll` | MIT | Part of clr_loader |

## Fonts (`ui/fonts`, `ui/vendor/pc-command-kit/fonts`)

| Font | License | Source |
|---|---|---|
| Outfit | SIL Open Font License 1.1 | https://github.com/Outfitio/Outfit-Fonts |
| JetBrains Mono | SIL Open Font License 1.1 | https://github.com/JetBrains/JetBrainsMono |

## Installer

| Component | License | Notes |
|---|---|---|
| Inno Setup 6 | Inno Setup License (BSD-style) | https://jrsoftware.org/isinfo.php — builds `Hub-Systeme-Setup-<version>.exe` |

## Used at runtime, not shipped

| Component | License | Notes |
|---|---|---|
| Microsoft Edge WebView2 Runtime | Microsoft software license | Part of Windows 10/11; not downloaded by the installer |
| NVIDIA driver (NVML) | NVIDIA license | Only if present, for GPU metrics |
| Windows PowerShell, SFC, DISM, `powercfg`, Task Scheduler and other Windows tools | Microsoft | Part of Windows |

## Own assets

The app icons (`brand-icon.ico`, `ui/brand-icon.*`, `ui/app-icon.svg`,
`ui/vendor/pc-command-kit/brand/`) are Mr-Aurevo-X marks: see `TRADEMARK.md`.
