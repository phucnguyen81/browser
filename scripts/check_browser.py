#!/usr/bin/env python3
import errno
import json
import re
import socket
import sys
import time
from http.client import HTTPConnection, HTTPException
from threading import Timer
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from config import DEVTOOLS_HOST, DEVTOOLS_PORT
from json_output import run_cli


ACTIVE = "active"
STALE = "stale"
INCONCLUSIVE = "inconclusive"
RETRY = "retry"

LAUNCH_HINT = (
    "If the dedicated Chrome for Testing instance is closed, "
    "run `python scripts/launch_browser.py`, then retry."
)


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


def read_fixed_version(port, endpoint, timeout):
    deadline = time.monotonic() + timeout
    connection = HTTPConnection(DEVTOOLS_HOST, port, timeout=timeout)
    timer = None
    try:
        connection.connect()
        sock = connection.sock
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("DevTools request deadline expired")

        def interrupt_read():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = Timer(remaining, interrupt_read)
        timer.start()
        connection.request("GET", "/json/version")
        with connection.getresponse() as response:
            if response.status != 200:
                raise HTTPError(endpoint, response.status, response.reason, response.headers, None)
            version = json.load(response)
        if time.monotonic() >= deadline:
            raise TimeoutError("DevTools request deadline expired")
        return version
    except (OSError, HTTPException, ValueError) as error:
        if time.monotonic() >= deadline and not isinstance(error, TimeoutError):
            raise TimeoutError("DevTools request deadline expired") from error
        raise
    finally:
        if timer is not None:
            timer.cancel()
        connection.close()


def probe_devtools_port(details, timeout=5):
    legacy = "websocket" in details
    endpoint = f"http://{DEVTOOLS_HOST}:{details['port']}/json/version"

    try:
        if legacy:
            with urlopen(endpoint, timeout=timeout) as response:
                version = json.load(response)
        else:
            version = read_fixed_version(details["port"], endpoint, timeout)
    except HTTPError as error:
        status = STALE if legacy and error.code == 404 else INCONCLUSIVE
        error.close()
        return status, f"CDP endpoint returned HTTP {error.code} at {endpoint}.", None
    except URLError as error:
        reason = error.reason
        refused = getattr(reason, "errno", None) in {errno.ECONNREFUSED, 10061}
        status = STALE if refused else INCONCLUSIVE
        return status, f"Could not read CDP version from {endpoint}: {reason}", None
    except TimeoutError as error:
        return (INCONCLUSIVE if legacy else RETRY), f"Request timed out at {endpoint}: {error}", None
    except (OSError, HTTPException, UnicodeError, json.JSONDecodeError) as error:
        refused = getattr(error, "errno", None) in {errno.ECONNREFUSED, 10061}
        status = RETRY if not legacy and refused else INCONCLUSIVE
        return status, f"Could not read CDP version from {endpoint}: {error}", None

    if not isinstance(version, dict):
        return INCONCLUSIVE, "CDP version response must be a JSON object.", None

    websocket_url = version.get("webSocketDebuggerUrl")
    if not isinstance(websocket_url, str):
        return INCONCLUSIVE, "CDP version response is missing webSocketDebuggerUrl.", None

    try:
        websocket = urlsplit(websocket_url)
        if not legacy and (
            websocket.scheme != "ws"
            or websocket.netloc != f"{DEVTOOLS_HOST}:{details['port']}"
            or not re.fullmatch(r"/devtools/browser/[^/]+", websocket.path)
            or websocket.query or websocket.fragment
        ):
            return INCONCLUSIVE, "CDP version response contains an unexpected browser WebSocket URL.", None
    except ValueError as error:
        return INCONCLUSIVE, "CDP version response contains an invalid WebSocket URL.", None

    if not legacy:
        browser = version.get("Browser")
        if not isinstance(browser, str) or not re.fullmatch(r"Chrome/\d+(?:\.\d+){3}", browser):
            return INCONCLUSIVE, "CDP version response does not report a Chrome browser version.", None

    if legacy and websocket.path != details["websocket"]:
        return STALE, (
            f"CDP WebSocket path mismatch: expected {details['websocket']}, "
            f"received {websocket.path or '<empty>'}."
        ), None

    return ACTIVE, "CDP endpoint is active.", version


def check_browser():
    deadline = time.monotonic() + 10
    details = {"port": DEVTOOLS_PORT}
    message = f"Timed out waiting for Chrome on port {DEVTOOLS_PORT}."
    while (remaining := deadline - time.monotonic()) > 0:
        status, message, version = probe_devtools_port(details, timeout=min(5, remaining))
        if status == ACTIVE:
            return {
                **details,
                "websocket": urlsplit(version["webSocketDebuggerUrl"]).path,
                "cdp_version": version,
            }
        if status != RETRY:
            error = RuntimeError(message)
            error.hints = {"browser": "Check the listener on the configured DevTools port."}
            raise error
        time.sleep(min(0.25, max(0, deadline - time.monotonic())))

    error = RuntimeError(f"Timed out waiting for Chrome on port {DEVTOOLS_PORT}. {message}")
    error.hints = {"browser": LAUNCH_HINT}
    raise error


def main():
    return run_cli(check_browser)


if __name__ == "__main__":
    sys.exit(main())
