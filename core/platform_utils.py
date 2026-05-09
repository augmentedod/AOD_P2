# core/platform_utils.py
"""
AOD — Cross-platform system utilities.

Provides:
  - open_app(name)  → launch an application by name
  - open_url(url)   → open a URL in the default browser

Supports: macOS, Windows, Linux
Replaces the macOS-only `open -a` usage scattered across the codebase.

Usage:
    from core.platform_utils import open_app, open_url
    open_app("Spotify")
    open_url("https://google.com")
"""

import platform
import subprocess
import webbrowser
import shutil
from typing import Tuple

# Detect once at import time — cheap
_SYSTEM = platform.system()  # "Darwin" | "Windows" | "Linux"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _run(cmd: list, timeout: int = 10) -> Tuple[bool, str]:
    """
    Run a subprocess command safely.
    Returns (success: bool, message: str).
    """
    try:
        subprocess.Popen(cmd)
        return True, f"Launched: {' '.join(cmd)}"
    except FileNotFoundError:
        return False, f"Command not found: {cmd[0]}"
    except PermissionError:
        return False, f"Permission denied: {cmd[0]}"
    except Exception as e:
        return False, f"Error launching {cmd[0]}: {e}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def open_app(name: str) -> str:
    """
    Launch an application by name, cross-platform.

    macOS  : open -a <AppName>
    Windows: start <AppName>  (also tries direct exe name)
    Linux  : tries common launchers (gtk-launch, xdg-open, direct binary)

    Returns a human-readable status string.
    """
    name = name.strip()
    if not name:
        return "❌ No app name provided."

    if _SYSTEM == "Darwin":
        ok, msg = _run(["open", "-a", name])
        if ok:
            return f"▶️ Opened {name} (macOS)"
        # fallback: try as a binary in PATH
        if shutil.which(name.lower()):
            ok2, msg2 = _run([name.lower()])
            if ok2:
                return f"▶️ Launched {name} from PATH (macOS)"
        return f"❌ Could not open '{name}' on macOS. Is it installed? ({msg})"

    elif _SYSTEM == "Windows":
        # Method 1: shell start (works for registered apps + Store apps)
        try:
            subprocess.Popen(f'start "" "{name}"', shell=True)
            return f"▶️ Opened {name} (Windows)"
        except Exception as e1:
            pass
        # Method 2: direct binary if it's in PATH
        binary = name.lower().replace(" ", "") + ".exe"
        if shutil.which(binary):
            ok, msg = _run([binary])
            if ok:
                return f"▶️ Launched {binary} (Windows PATH)"
        return f"❌ Could not open '{name}' on Windows. Is it installed?"

    elif _SYSTEM == "Linux":
        # Method 1: gtk-launch (GNOME/freedesktop .desktop entries)
        if shutil.which("gtk-launch"):
            ok, msg = _run(["gtk-launch", name.lower()])
            if ok:
                return f"▶️ Opened {name} via gtk-launch (Linux)"

        # Method 2: direct binary name in PATH
        binary_guess = name.lower().replace(" ", "-")
        if shutil.which(binary_guess):
            ok, msg = _run([binary_guess])
            if ok:
                return f"▶️ Launched {binary_guess} (Linux PATH)"

        # Method 3: xdg-open (last resort — usually opens files/URLs not apps)
        if shutil.which("xdg-open"):
            ok, msg = _run(["xdg-open", name])
            if ok:
                return f"▶️ Tried xdg-open for {name} (Linux)"

        return (
            f"❌ Could not open '{name}' on Linux.\n"
            f"Tip: make sure the binary or .desktop file exists.\n"
            f"Try: which {name.lower().replace(' ', '-')}"
        )

    else:
        return f"❌ Unsupported OS: {_SYSTEM}"


def open_url(url: str) -> str:
    """
    Open a URL in the default system browser, cross-platform.
    Uses Python's stdlib webbrowser — no external deps.

    Returns a human-readable status string.
    """
    url = url.strip()
    if not url:
        return "❌ No URL provided."

    if not url.startswith(("http://", "https://", "ftp://")):
        url = "https://" + url  # sane default

    try:
        opened = webbrowser.open(url)
        if opened:
            return f"🌐 Opened in browser: {url}"
        else:
            return f"❌ webbrowser.open() returned False for: {url}"
    except Exception as e:
        return f"❌ Could not open URL '{url}': {e}"


def get_platform() -> str:
    """Return current OS name for diagnostic purposes."""
    return _SYSTEM
