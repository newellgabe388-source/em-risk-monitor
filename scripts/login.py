"""Manage one private macOS LaunchAgent. Only the app reads the project's .env file."""
import os
import plistlib
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = "local.em-risk-monitor"
AGENT = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def main():
    if sys.platform != "darwin" or sys.argv[1:] not in (["install"], ["remove"]):
        sys.exit("On macOS, use make start-at-login or make stop-at-login.")
    domain = f"gui/{os.getuid()}"
    target = f"{domain}/{LABEL}"
    loaded = subprocess.run(["launchctl", "print", target], capture_output=True).returncode == 0
    if AGENT.exists():
        job = plistlib.loads(AGENT.read_bytes())
        if job.get("Label") != LABEL or job.get("WorkingDirectory") != str(ROOT / "backend"):
            sys.exit(f"A different installation owns {AGENT}. Check it before continuing.")
    elif loaded:
        sys.exit(f"{LABEL} is already loaded without its usual settings file.")

    if sys.argv[1] == "remove":
        if loaded:
            subprocess.run(["launchctl", "bootout", target], check=True)
        AGENT.unlink(missing_ok=True)
        print("Dashboard login service removed. Your data and settings are unchanged.")
        return
    if not loaded:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", 8000)) == 0:
                sys.exit("Port 8000 is busy. Stop the running copy before installing the login service.")
    job = {
        "Label": LABEL,
        "WorkingDirectory": str(ROOT / "backend"),
        "ProgramArguments": [str(ROOT / ".venv/bin/python"), "-m", "app.main"],
        "EnvironmentVariables": {"PORT": "8000", "PUBLIC_HOST": ""},
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 30,
        "StandardErrorPath": str(Path.home() / "Library/Logs/em-risk-monitor.log"),
    }
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    if loaded:
        subprocess.run(["launchctl", "bootout", target], check=True)
    AGENT.write_bytes(plistlib.dumps(job))
    AGENT.chmod(0o600)
    subprocess.run(["launchctl", "bootstrap", domain, str(AGENT)], check=True)
    print("Login service installed for http://127.0.0.1:8000")


if __name__ == "__main__":
    main()
