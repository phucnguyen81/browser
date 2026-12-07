import json
import sys


def emit_success(data):
    print(json.dumps({"ok": True, "data": data}, indent=2, sort_keys=True))


def emit_error(error_type, message):
    print(
        json.dumps(
            {"ok": False, "error": {"type": error_type, "message": message}},
            indent=2,
            sort_keys=True,
        ),
        file=sys.stderr,
    )


def run_cli(action):
    try:
        result = action()
    except KeyboardInterrupt:
        emit_error("KeyboardInterrupt", "Interrupted")
        return 130
    except Exception as error:
        emit_error(type(error).__name__, str(error))
        return 1

    emit_success(result)
    return 0
