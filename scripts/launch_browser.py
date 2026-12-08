#!/usr/bin/env python3
import os
import platform
import socket
import subprocess
import sys
import time

from check_browser import ACTIVE, INCONCLUSIVE, RETRY, probe_devtools_port, read_active_port
from config import CHROME_DIR, DATA_DIR, DEVTOOLS_HOST, DEVTOOLS_PORT, ROOT
from json_output import run_cli
from listener_ownership import owns_listener


def executable_name(system):
    if system == "Windows":
        return "chrome.exe"
    if system == "Linux":
        return "chrome"
    raise RuntimeError(f"Unsupported platform: {system}; use Windows or Linux.")


def check_listener(system, process):
    exit_code = process.poll()
    if exit_code is not None:
        raise RuntimeError(f"Chrome exited during startup with code {exit_code}.")
    try:
        owned = owns_listener(system, DEVTOOLS_HOST, DEVTOOLS_PORT, process.pid)
    except OSError as error:
        raise RuntimeError(f"Could not verify DevTools listener ownership: {error}") from error
    if owned is False:
        raise RuntimeError(f"DevTools port {DEVTOOLS_PORT} has a listener owned by another process.")
    return owned


def wait_for_devtools(system, process):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if check_listener(system, process):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            status, message, _ = probe_devtools_port({"port": DEVTOOLS_PORT}, timeout=min(5, remaining))
            if status == ACTIVE:
                if check_listener(system, process) and process.poll() is None and time.monotonic() < deadline:
                    return
            elif status != RETRY:
                raise RuntimeError(message)
        time.sleep(min(0.25, max(0, deadline - time.monotonic())))
    raise RuntimeError(f"Timed out waiting for Chrome to serve DevTools on port {DEVTOOLS_PORT}.")


def stop_child(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)


def has_stale_linux_lock(profile, existing_locks):
    if "SingletonLock" not in existing_locks or "lockfile" in existing_locks:
        return False
    if any(not (profile / name).is_symlink() for name in existing_locks):
        return False

    try:
        owner = os.readlink(profile / "SingletonLock")
    except OSError:
        return False
    host, _, pid = owner.rpartition("-")
    if host != socket.gethostname() or not pid.isascii() or not pid.isdecimal():
        return False
    pid = pid.lstrip("0")
    if not pid or len(pid) > 10 or int(pid) > 2**31 - 1:
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return False


def launch():
    system = platform.system()
    executable = CHROME_DIR / executable_name(system)
    if not executable.is_file():
        raise RuntimeError(f"Chrome for Testing is missing: {executable}. Run python scripts/install_browser.py.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock_names = {"SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"}
    existing_locks = lock_names.intersection(path.name for path in DATA_DIR.iterdir())
    if existing_locks and not (system == "Linux" and has_stale_linux_lock(DATA_DIR, existing_locks)):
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
        with socket.socket() as listener:
            if system == "Linux":
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((DEVTOOLS_HOST, DEVTOOLS_PORT))
    except OSError as error:
        raise RuntimeError(f"DevTools port {DEVTOOLS_PORT} is unavailable: {error}") from error

    try:
        process = subprocess.Popen(
            [
                str(executable),
                f"--remote-debugging-port={DEVTOOLS_PORT}",
                "--start-maximized",
                f"--user-data-dir={DATA_DIR}",
            ],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise RuntimeError(f"Could not launch Chrome: {error}") from error

    try:
        wait_for_devtools(system, process)
    except (RuntimeError, KeyboardInterrupt) as error:
        try:
            stop_child(process)
        except (OSError, subprocess.TimeoutExpired) as cleanup_error:
            raise RuntimeError(f"{str(error) or 'Interrupted'}. Chrome cleanup failed: {cleanup_error}") from error
        raise

    return {"executable": str(executable), "profile": str(DATA_DIR), "pid": process.pid}


def main():
    return run_cli(launch)


if __name__ == "__main__":
    sys.exit(main())
