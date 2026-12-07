import errno
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from get_devtools_port import get_devtools_port


ACTIVE = "active"
STALE = "stale"
INCONCLUSIVE = "inconclusive"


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


def check_devtools_port():
    details = get_devtools_port()
    status, message, version = probe_devtools_port(details)
    if status != ACTIVE:
        raise RuntimeError(message)
    return {**details, "cdp_version": version}


if __name__ == "__main__":
    try:
        print(json.dumps(check_devtools_port(), indent=2, sort_keys=True))
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
