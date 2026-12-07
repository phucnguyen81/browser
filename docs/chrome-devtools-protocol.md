# Chrome DevTools Protocol

## Introduction

Chrome DevTools Protocol (CDP) lets tools inspect, debug, and automate Chrome. A CDP client exchanges JSON messages with Chrome over a WebSocket. [Official CDP reference](https://chromedevtools.github.io/devtools-protocol/)

## Quick start

1. Start Chrome with `--remote-debugging-port=9222` and `--user-data-dir` set to a separate profile directory.
2. Request `http://127.0.0.1:9222/json/version` to find the browser endpoint.
3. Open the returned `webSocketDebuggerUrl` in a WebSocket client.

## Examples

### Read browser metadata over HTTP

Set `port` to the debugging port used to start Chrome. The port can change when Chrome restarts.

```sh
port=9222  # Example only
curl -fsS "http://127.0.0.1:$port/json/version"
```

The response includes Chrome's version, the reported protocol version, and the browser WebSocket URL. [CDP endpoint reference](https://chromedevtools.github.io/devtools-protocol/#how-do-i-access-the-browser-target)

### Send a CDP command over WebSocket

Open `webSocketDebuggerUrl` in a WebSocket client and send this JSON message:

```json
{"id": 1, "method": "Browser.getVersion"}
```

Chrome replies with the same `id` and either a `result` or an `error`. For this method, the result includes the Chrome product version and protocol version. [Browser.getVersion reference](https://chromedevtools.github.io/devtools-protocol/tot/Browser/#method-getVersion)

### Send CDP commands from Python

Python's standard library has no built-in WebSocket client. Use `urllib.request` to fetch `/json/version` and a third-party library for the WebSocket connection. Install `websocket-client` with `python -m pip install websocket-client` for this synchronous example. The `websockets` package is another option for async code.

Set `debugger_url` to the `webSocketDebuggerUrl` returned by Chrome.

```python
import json
from websocket import create_connection

ws = create_connection(debugger_url, timeout=5, suppress_origin=True)
try:
    ws.send(json.dumps({"id": 1, "method": "Browser.getVersion"}))
    print(json.loads(ws.recv()))
finally:
    ws.close()
```

## Deep dive

With `--remote-debugging-port=0`, Chrome picks an available port and writes it and the browser WebSocket path to `DevToolsActivePort` in the user data directory. Query `/json/version` on that port to get the full WebSocket URL. [CDP browser endpoint documentation](https://chromedevtools.github.io/devtools-protocol/#how-do-i-access-the-browser-target)

CDP groups methods and events into domains such as `Browser`, `Page`, `Runtime`, and `Network`. Outgoing commands use a method name and can include `params`. Incoming events carry a method name and can include event parameters. When a client attaches to a target using a flattened session, `sessionId` identifies the session for target-specific traffic. [Target domain reference](https://chromedevtools.github.io/devtools-protocol/tot/Target/)

## Other features

- Request `/json/list` on the debugging port to discover targets such as tabs and their WebSocket URLs. [CDP HTTP endpoint reference](https://chromedevtools.github.io/devtools-protocol/)
- Request `/json/protocol` on the same port for the protocol schema served by the running browser build. Use it to check whether a method or parameter is available. [CDP schema documentation](https://chromedevtools.github.io/devtools-protocol/#can-i-get-the-protocol-as-json)

## Troubleshooting

- **Missing or invalid port file.** If you requested an automatic port, confirm Chrome started with remote debugging enabled and look in the user data directory passed at launch.
- **Connection refused or stale WebSocket URL.** Confirm Chrome is running with remote debugging enabled. Query `/json/version` on the current port and use the URL it returns.
- **CDP command fails.** Read the response's `error` field. Check the method and its parameters against the running browser's schema, and confirm you sent the command to the intended target or session.

## References

- [Chrome DevTools Protocol viewer](https://chromedevtools.github.io/devtools-protocol/)
- [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing)
