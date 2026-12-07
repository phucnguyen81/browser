#!/usr/bin/env python3
import platform
import subprocess
import sys
from pathlib import Path

from check_devtools_port import ACTIVE, INCONCLUSIVE, probe_devtools_port
from get_devtools_port import read_active_port
from json_output import run_cli


ROOT = Path(__file__).resolve().parent.parent
CHROME_DIR = ROOT / "chrome"
DATA_DIR = ROOT / "chrome_data"


def executable_name(system):
    if system == "Windows":
        return "chrome.exe"
    if system == "Linux":
        return "chrome"
    raise RuntimeError(f"Unsupported platform: {system}; use Windows or Linux.")


def launch():
    executable = CHROME_DIR / executable_name(platform.system())
    if not executable.is_file():
        raise RuntimeError(f"Chrome for Testing is missing: {executable}. Run python scripts/install_browser.py.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock_names = {"SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"}
    existing_locks = lock_names.intersection(path.name for path in DATA_DIR.iterdir())
    if existing_locks:
        lock_name = sorted(existing_locks)[0]
        raise RuntimeError(f"User data directory is locked ({lock_name}): {DATA_DIR}")

    active_port_file = DATA_DIR / "DevToolsActivePort"
    if active_port_file.exists():
        try:
            details = read_active_port(active_port_file)
        except UnicodeError:
            details = None
        if details is None:
            active_port_file.unlink()
        else:
            status, message, _ = probe_devtools_port(details)
            if status == ACTIVE:
                raise RuntimeError(f"Browser is already active: {message}")
            if status == INCONCLUSIVE:
                raise RuntimeError(f"Cannot safely check existing DevTools port: {message}")
            active_port_file.unlink()

    try:
        process = subprocess.Popen(
            [
                str(executable),
                "--remote-debugging-port=0",
                "--start-maximized",
                f"--user-data-dir={DATA_DIR}",
            ],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise RuntimeError(f"Could not launch Chrome: {error}") from error

    return {"executable": str(executable), "profile": str(DATA_DIR), "pid": process.pid}


def main():
    return run_cli(launch)


if __name__ == "__main__":
    sys.exit(main())
