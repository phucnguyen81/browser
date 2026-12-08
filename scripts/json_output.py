import json
import sys


def emit_success(data, *, metadata=None):
    payload = {**(metadata or {}), "ok": True, "data": data}
    print(json.dumps(payload, indent=2, sort_keys=True))


def emit_error(error_type, message, hints=None, *, metadata=None):
    error = {"type": error_type, "message": message}
    if hints is not None:
        error["hints"] = hints
    payload = {**(metadata or {}), "ok": False, "error": error}
    print(json.dumps(payload, indent=2, sort_keys=True), file=sys.stderr)


def run_cli(action, *, metadata=None):
    try:
        result = action()
    except KeyboardInterrupt:
        emit_error("KeyboardInterrupt", "Interrupted", metadata=metadata)
        return 130
    except Exception as error:
        emit_error(
            type(error).__name__, str(error), getattr(error, "hints", None),
            metadata=metadata,
        )
        return 1

    emit_success(result, metadata=metadata)
    return 0
