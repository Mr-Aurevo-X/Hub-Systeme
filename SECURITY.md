# Security policy — PC Command | System

## Supported versions

Only the latest release on <https://github.com/Mr-Aurevo-X/Hub-Systeme/releases/latest> receives
security fixes. Please check that a problem still exists there before reporting it.

## Reporting a vulnerability

Please report security problems **privately**, never in a public issue, pull request or Discord
message:

1. Open <https://github.com/Mr-Aurevo-X/Hub-Systeme/security/advisories/new>
   (repository → **Security** tab → **Report a vulnerability**).
2. Describe the problem, the Hub version, your Windows version and the steps to reproduce.
   A proof of concept helps, but please do not include other people's data.

What to expect: PC Command | System is a free project maintained by one person in their spare
time. You will get an answer as soon as possible, usually within a few days. Fixes ship as a new
release, credited to you in the release notes if you wish. There is no bug bounty.

## Scope

The Hub runs with administrator rights, so anything that lets someone else use those rights is
in scope, for example:

- a web page, another machine or a non-elevated process getting the Hub to run a command, delete
  a file or change Windows;
- a crafted file name, folder, registry value or uninstall entry leading to command injection
  or to deleting something outside what the user confirmed;
- the cleaning or purge tools following a link or junction out of the folder they clean;
- the Hub opening a network port reachable from other machines, or sending data other than what
  [`PRIVACY.md`](PRIVACY.md) describes.

Out of scope: problems that need an attacker who already runs code as an administrator, the
intended effect of an admin feature the user confirmed, fake downloads from other sites, and the
SmartScreen warning on unsigned builds.
