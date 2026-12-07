import json
import sys
import time
from pathlib import Path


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


if __name__ == "__main__":
    try:
        print(json.dumps(get_devtools_port(), indent=2, sort_keys=True))
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
