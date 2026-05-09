# agents/recon_agent.py
"""
AOD — ReconAgent: Ethical Security / Network Recon Tools.

⚠️  FOR EDUCATIONAL AND AUTHORIZED USE ONLY ⚠️
────────────────────────────────────────────────────────────────────────────────
This agent provides basic network reconnaissance tools.
ONLY use on:
  - Systems you OWN
  - Networks you have EXPLICIT WRITTEN PERMISSION to test
  - CTF (Capture The Flag) challenge environments
  - Your own localhost / lab environment

Unauthorized scanning, probing, or attacking systems is ILLEGAL
under the IT Act (India), CFAA (USA), and equivalent laws worldwide.
────────────────────────────────────────────────────────────────────────────────

Supported commands (via AOD terminal):
  ping <host>
  dns <domain>          (nslookup)
  whois <domain>
  portscan <host>       (basic nmap -sV --open)
  traceroute <host>
"""

import subprocess
import shutil
import re
from typing import Tuple

# ─── Safety: allowed host pattern ────────────────────────────────────────────
# Only allow valid hostnames, IPs, or localhost.
# Blocks shell injection characters: ; & | $ ` > < ( ) { }
_SAFE_HOST_RE = re.compile(
    r'^(localhost|127\.0\.0\.1|(\d{1,3}\.){3}\d{1,3}|[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z]{2,})+)$'
)

_SHELL_INJECT_RE = re.compile(r'[;&|`$><(){}\\\n\r\t]')

# Default timeouts (seconds)
_PING_TIMEOUT  = 10
_DNS_TIMEOUT   = 10
_WHOIS_TIMEOUT = 15
_NMAP_TIMEOUT  = 60
_TRACE_TIMEOUT = 30


# ─── Input sanitization ──────────────────────────────────────────────────────

def _sanitize_host(host: str) -> Tuple[bool, str]:
    """
    Validate and sanitize a hostname or IP.
    Returns (is_safe: bool, cleaned_host: str).
    """
    host = host.strip().lower()
    if not host:
        return False, ""
    if _SHELL_INJECT_RE.search(host):
        return False, ""
    if not _SAFE_HOST_RE.match(host):
        return False, ""
    return True, host


def _tool_available(name: str) -> bool:
    """Check if a system tool is in PATH."""
    return shutil.which(name) is not None


def _run_safe(cmd: list, timeout: int) -> Tuple[bool, str]:
    """
    Run a subprocess command safely (no shell=True).
    Returns (success, output_string).
    """
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,   # NEVER shell=True with user input
        )
        output = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if output:
            return True, output
        if err:
            return False, f"Error: {err}"
        return True, "(no output)"
    except FileNotFoundError:
        return False, f"Tool not found: {cmd[0]}. Install it first."
    except subprocess.TimeoutExpired:
        return False, f"Timed out after {timeout}s"
    except Exception as e:
        return False, f"Error: {e}"


# ─── Individual tools ─────────────────────────────────────────────────────────

def ping_host(host: str) -> dict:
    safe, clean = _sanitize_host(host)
    if not safe:
        return {"ok": False, "error": f"Invalid or unsafe host: '{host}'"}

    import platform
    count_flag = "-n" if platform.system() == "Windows" else "-c"
    ok, out = _run_safe(["ping", count_flag, "4", clean], _PING_TIMEOUT)
    return {"ok": ok, "text": out, "meta": {"quality": 0.9 if ok else 0.2}}


def dns_lookup(domain: str) -> dict:
    safe, clean = _sanitize_host(domain)
    if not safe:
        return {"ok": False, "error": f"Invalid domain: '{domain}'"}

    if _tool_available("nslookup"):
        ok, out = _run_safe(["nslookup", clean], _DNS_TIMEOUT)
    elif _tool_available("dig"):
        ok, out = _run_safe(["dig", clean, "+short"], _DNS_TIMEOUT)
    elif _tool_available("host"):
        ok, out = _run_safe(["host", clean], _DNS_TIMEOUT)
    else:
        # Python stdlib fallback
        try:
            import socket
            ip = socket.gethostbyname(clean)
            return {"ok": True, "text": f"{clean} → {ip}", "meta": {"quality": 0.8}}
        except Exception as e:
            return {"ok": False, "error": f"DNS lookup failed: {e}"}

    return {"ok": ok, "text": out, "meta": {"quality": 0.85 if ok else 0.2}}


def whois_lookup(domain: str) -> dict:
    safe, clean = _sanitize_host(domain)
    if not safe:
        return {"ok": False, "error": f"Invalid domain: '{domain}'"}

    if not _tool_available("whois"):
        return {
            "ok": False,
            "error": "whois not installed. Run: sudo apt install whois (Linux) or brew install whois (Mac)"
        }

    ok, out = _run_safe(["whois", clean], _WHOIS_TIMEOUT)
    # Trim whois output — can be very long
    if ok and len(out) > 2000:
        out = out[:2000] + "\n... (trimmed)"
    return {"ok": ok, "text": out, "meta": {"quality": 0.85 if ok else 0.2}}


def port_scan(host: str) -> dict:
    safe, clean = _sanitize_host(host)
    if not safe:
        return {"ok": False, "error": f"Invalid host: '{host}'"}

    if not _tool_available("nmap"):
        return {
            "ok": False,
            "error": (
                "nmap not installed.\n"
                "Install: sudo apt install nmap (Linux) / brew install nmap (Mac) / "
                "https://nmap.org (Windows)"
            )
        }

    # Basic safe scan: version detection, open ports only, no aggressive flags
    # -sV: service version detection
    # --open: only show open ports
    # -T3: normal timing (not aggressive)
    # NO: -sS (SYN scan needs root), NO: -O (OS detection), NO: -A (aggressive)
    cmd = ["nmap", "-sV", "--open", "-T3", clean]
    ok, out = _run_safe(cmd, _NMAP_TIMEOUT)
    return {"ok": ok, "text": out, "meta": {"quality": 0.9 if ok else 0.2}}


def traceroute_host(host: str) -> dict:
    safe, clean = _sanitize_host(host)
    if not safe:
        return {"ok": False, "error": f"Invalid host: '{host}'"}

    import platform
    tool = "tracert" if platform.system() == "Windows" else "traceroute"
    if not _tool_available(tool):
        return {"ok": False, "error": f"'{tool}' not found in PATH."}

    ok, out = _run_safe([tool, clean], _TRACE_TIMEOUT)
    return {"ok": ok, "text": out, "meta": {"quality": 0.85 if ok else 0.2}}


# ─── Agent class ─────────────────────────────────────────────────────────────

class ReconAgent:
    """
    Ethical security recon agent.
    Handles: ping, dns, whois, portscan, traceroute.
    """

    _WARNING = (
        "\n⚠️  AUTHORIZATION REQUIRED: Only use on systems/networks you own "
        "or have explicit written permission to test."
    )

    def can_handle(self, step: dict) -> bool:
        q = step.get("query", "").lower()
        kind = step.get("kind", "").lower()
        return kind == "security" or any(k in q for k in (
            "ping ", "dns ", "whois ", "portscan ", "port scan ",
            "nslookup ", "traceroute ", "nmap ", "recon "
        ))

    def run(self, step: dict) -> dict:
        q = step.get("query", "").strip()
        q_lower = q.lower()

        # Extract host — last word after command keyword
        def _extract_host(q: str, keywords: list) -> str:
            for kw in keywords:
                if kw in q.lower():
                    after = q.lower().split(kw, 1)[-1].strip()
                    # take first token
                    return after.split()[0] if after else ""
            # fallback: last word
            parts = q.split()
            return parts[-1] if len(parts) > 1 else ""

        try:
            if q_lower.startswith("ping "):
                host = _extract_host(q, ["ping "])
                result = ping_host(host)

            elif any(k in q_lower for k in ("dns ", "nslookup ")):
                host = _extract_host(q, ["dns ", "nslookup "])
                result = dns_lookup(host)

            elif "whois " in q_lower:
                host = _extract_host(q, ["whois "])
                result = whois_lookup(host)

            elif any(k in q_lower for k in ("port scan ", "portscan ", "nmap ")):
                host = _extract_host(q, ["port scan ", "portscan ", "nmap "])
                result = port_scan(host)

            elif "traceroute " in q_lower:
                host = _extract_host(q, ["traceroute "])
                result = traceroute_host(host)

            else:
                return {
                    "ok": False,
                    "error": (
                        "ReconAgent: unrecognized command.\n"
                        "Supported: ping <host>, dns <domain>, whois <domain>, "
                        "portscan <host>, traceroute <host>"
                    )
                }

            # Append authorization warning to all results
            if result.get("text"):
                result["text"] += self._WARNING
            return result

        except Exception as e:
            return {"ok": False, "error": f"ReconAgent error: {e}"}
