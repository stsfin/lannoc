"""What every script that installs apps needs: safe package names, finding winget, and Homebrew as its owner."""
from __future__ import annotations

import re


# Install-list package IDs (winget/choco/apt/brew) may contain "@" and "/" (brew taps, scoped names),
# so they get their own pattern. It must NOT reuse the name _SAFE_PKG_RE: redefining that name here
# used to replace the stricter update-ID pattern above for every caller in this module.
# First character may not be "-" so an ID can never be parsed as a command-line option.
_SAFE_INSTALL_PKG_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._+@:/-]{0,119}$")

# The Windows agent runs as LocalSystem, where the winget alias is usually not on PATH: find winget.exe.
WINGET_RESOLVE_PS = (
    "$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source; "
    "if (-not $wg) { $wg = (Get-ChildItem 'C:\\Program Files\\WindowsApps\\Microsoft.DesktopAppInstaller_*\\winget.exe' "
    "-ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }"
)


def brew_as_owner_sh(args: str) -> str:
    """Shell lines that run `brew <args>` on a Mac. The agent is a root LaunchDaemon: launchd's PATH has no
    Homebrew and Homebrew refuses to run as root, so run it as the user who owns the Homebrew install."""
    return (
        'BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done\n'
        'if [ -z "$BREW" ]; then echo "Homebrew is not installed on this Mac" >&2; exit 1; fi\n'
        'OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"\n'
        'if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then\n'
        f'  sudo -u "$OWNER" -H "$BREW" {args}\n'
        f'else\n  "$BREW" {args}\nfi'
    )
