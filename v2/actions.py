# v2/actions.py
"""
AOD — High-level action helpers.

These wrap core/platform_utils for cross-platform support.
Previously this file was macOS-only. Now it works on macOS, Windows, Linux.
"""

import subprocess
import webbrowser

# Cross-platform launcher — single source of truth
try:
    from core.platform_utils import open_app as _open_app_util, open_url as _open_url_util
except ImportError:
    # Fallback if core not in path (e.g. running v2/ standalone)
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from core.platform_utils import open_app as _open_app_util, open_url as _open_url_util


def open_app(name: str) -> str:
    """
    Launch an application by name.
    Cross-platform: macOS, Windows, Linux.
    """
    return _open_app_util(name)


def run_shell(cmd: str) -> str:
    """
    Run a shell command with a basic safety sandbox.
    Blocks dangerous patterns.
    """
    FORBIDDEN = [
        "rm -rf", "rm -r", "sudo rm",
        "sudo", "shutdown", "reboot", "halt",
        ":(){:|:&};:",  # fork bomb
        "mkfs", "dd if=",
        "> /dev/", "chmod 777 /",
    ]
    cmd_lower = cmd.lower().strip()
    for danger in FORBIDDEN:
        if danger in cmd_lower:
            return f"❌ Blocked dangerous command: contains '{danger}'"
    try:
        out = subprocess.check_output(
            cmd, shell=True, text=True,
            timeout=10, stderr=subprocess.STDOUT
        )
        return out.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "❌ Command timed out (10s limit)"
    except subprocess.CalledProcessError as e:
        return f"❌ Command error: {(e.output or '').strip()}"
    except Exception as e:
        return f"❌ Error: {e}"


def web_search(query: str) -> str:
    """
    Open a Google search in the default browser.
    Cross-platform via stdlib webbrowser.
    """
    url = "https://www.google.com/search?q=" + query.replace(" ", "+")
    return _open_url_util(url)
