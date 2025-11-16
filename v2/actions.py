import os, platform, subprocess, webbrowser

def open_app(name: str) -> str:
    if platform.system() == "Darwin":
        subprocess.run(["open", "-a", name])
        return f"▶️ opened {name}"
    return "macOS-only action for now"

def run_shell(cmd: str) -> str:
    # minimal sandbox: allow simple commands only
    forbidden = ["rm ", "sudo", "shutdown", "reboot", "halt", ":(){:|:&};:"]
    if any(x in cmd for x in forbidden):
        return "❌ blocked dangerous command"
    try:
        out = subprocess.check_output(cmd, shell=True, text=True, timeout=10)
        return out.strip() or "(no output)"
    except subprocess.CalledProcessError as e:
        return f"error: {e.output.strip()}"
    except Exception as e:
        return f"error: {e}"

def web_search(query: str) -> str:
    url = "https://www.google.com/search?q=" + query.replace(" ", "+")
    webbrowser.open(url)
    return f"🌐 opened browser: {query}"
