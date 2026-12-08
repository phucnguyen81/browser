#!/usr/bin/env python3
import errno
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from json_output import run_cli


ACTIVE = "active"
STALE = "stale"
INCONCLUSIVE = "inconclusive"

LAUNCH_HINT = (
    "If the dedicated Chrome for Testing instance is closed, "
    "run `python scripts/launch_browser.py`, then retry."
)


ROOT = Path(__file__).resolve().parent.parent
ACTIVE_PORT_FILE = ROOT / "chrome_data" / "DevToolsActivePort"


def read_active_port(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 2:
        return None

    try:
        port = int(lines[0])
    except ValueError:
        return None

    websocket = lines[1]
    if not 1 <= port <= 65535 or not websocket.startswith("/devtools/"):
        return None
    return {"port": port, "websocket": websocket}


def get_devtools_port(path=ACTIVE_PORT_FILE):
    deadline = time.monotonic() + 10
    while True:
        try:
            result = read_active_port(path)
        except (OSError, UnicodeError):
            result = None
        if result is not None:
            return result

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError(f"Timed out waiting for a valid DevToolsActivePort file: {path}")
        time.sleep(min(0.25, remaining))


def probe_devtools_port(details):
    endpoint = f"http://127.0.0.1:{details['port']}/json/version"

    try:
        with urlopen(endpoint, timeout=5) as response:
            version = json.load(response)
    except HTTPError as error:
        status = STALE if error.code == 404 else INCONCLUSIVE
        return status, f"CDP endpoint returned HTTP {error.code} at {endpoint}.", None
    except URLError as error:
        reason = error.reason
        refused = getattr(reason, "errno", None) in {errno.ECONNREFUSED, 10061}
        status = STALE if refused else INCONCLUSIVE
        return status, f"Could not read CDP version from {endpoint}: {reason}", None
    except (TimeoutError, UnicodeError, json.JSONDecodeError) as error:
        return INCONCLUSIVE, f"Could not read CDP version from {endpoint}: {error}", None

    if not isinstance(version, dict):
        return INCONCLUSIVE, "CDP version response must be a JSON object.", None

    websocket_url = version.get("webSocketDebuggerUrl")
    if not isinstance(websocket_url, str):
        return INCONCLUSIVE, "CDP version response is missing webSocketDebuggerUrl.", None

    try:
        websocket = urlsplit(websocket_url)
    except ValueError as error:
        return INCONCLUSIVE, "CDP version response contains an invalid WebSocket URL.", None

    if websocket.path != details["websocket"]:
        return STALE, (
            f"CDP WebSocket path mismatch: expected {details['websocket']}, "
            f"received {websocket.path or '<empty>'}."
        ), None

    return ACTIVE, "CDP endpoint is active.", version


def check_browser():
    try:
        details = get_devtools_port()
    except RuntimeError as error:
        error.hints = {"browser": (
            f"{LAUNCH_HINT} If it is still starting, wait briefly and retry."
        )}
        raise

    status, message, version = probe_devtools_port(details)
    if status != ACTIVE:
        error = RuntimeError(message)
        error.hints = {"browser": (
            f"The recorded DevTools endpoint could not be verified. {LAUNCH_HINT}"
            if status == STALE
            else "Check whether the dedicated Chrome for Testing instance is running, "
                 "then retry the DevTools check."
        )}
        raise error
    return {**details, "cdp_version": version}


def main():
    return run_cli(check_browser, metadata={"chrome_dir": str(ROOT / "chrome")})


if __name__ == "__main__":
    sys.exit(main())
