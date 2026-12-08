# Chrome DevTools Protocol

## Introduction

Chrome DevTools Protocol (CDP) lets tools inspect, debug, and automate Chrome. A CDP client exchanges JSON messages with Chrome over a WebSocket. [Official CDP reference](https://chromedevtools.github.io/devtools-protocol/)

## Quick start

From the workspace root, launch Chrome for Testing and check the endpoint.

```powershell
python scripts/launch_browser.py
python scripts/check_browser.py
```

The launcher checks the profile and port before starting Chrome. It then waits up to 10 seconds for the new process to own the listener and serve a valid `/json/version` response. A port conflict, early exit, or startup timeout produces a launch error. The standalone checker also waits up to 10 seconds for the endpoint. A successful check emits JSON.

```json
{
  "ok": true,
  "data": {
    "port": 29222,
    "websocket": "/devtools/browser/...",
    "cdp_version": {
      "webSocketDebuggerUrl": "ws://127.0.0.1:29222/devtools/browser/..."
    }
  }
}
```

The checker queries the live endpoint on `29222`. Use `data.cdp_version.webSocketDebuggerUrl` to connect. The `websocket` field contains the path from that URL. The endpoint reports browser metadata without verifying the executable or profile behind the listener.

### Manual launch

Use an explicit port to connect at a known address. Close any Chrome instance already using the same profile before starting it with a different port. From the workspace root, launch Chrome for Testing in PowerShell.

```powershell
.\chrome\chrome.exe --remote-debugging-port=29222 --user-data-dir="$PWD\chrome_data" --start-maximized
```

Request the browser endpoint directly on the configured port.

```powershell
(Invoke-RestMethod http://127.0.0.1:29222/json/version).webSocketDebuggerUrl
```

Open the returned URL in a WebSocket client.

## Examples

### Read browser metadata over HTTP

Set `port` to the debugging port used to start Chrome. The workspace uses port `29222`.

```sh
port=29222  # Example only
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

CDP groups methods and events into domains such as `Browser`, `Page`, `Runtime`, and `Network`. Outgoing commands use a method name and can include `params`. Incoming events carry a method name and can include event parameters. When a client attaches to a target using a flattened session, `sessionId` identifies the session for target-specific traffic. [Target domain reference](https://chromedevtools.github.io/devtools-protocol/tot/Target/)

## Other features

- Request `/json/list` on the debugging port to discover targets such as tabs and their WebSocket URLs. [CDP HTTP endpoint reference](https://chromedevtools.github.io/devtools-protocol/)
- Request `/json/protocol` on the same port for the protocol schema served by the running browser build. Use it to check whether a method or parameter is available. [CDP schema documentation](https://chromedevtools.github.io/devtools-protocol/#can-i-get-the-protocol-as-json)

## Troubleshooting

- **Port already in use.** The launcher stops if it cannot bind to `29222`. Check which application is using that port before retrying.
- **Stale port file after switching to a fixed port.** In this workspace, after switching to `--remote-debugging-port=9444`, `chrome_data/DevToolsActivePort` still held the previous automatically assigned port and WebSocket path. The old checker read that stale port and reported a connection failure. The current checker queries `29222` directly. The launcher still checks legacy records before starting Chrome.
- **Google sign-in reports “This browser or app may not be secure.”** In Chrome for Testing 158.0.8127.107 on Windows, Google sign-in was blocked with `--remote-debugging-port=0` and succeeded after restarting with `--remote-debugging-port=9444` and the same `chrome_data` profile. Chrome sets `navigator.webdriver` to `true` when the debugging port is set to `0`, and Google may block sign-in from browsers it detects as automated. [MDN webdriver reference](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/webdriver) · [Google Account Help](https://support.google.com/accounts/answer/7675428?hl=en)
- **Connection refused or stale WebSocket URL.** Confirm Chrome is running with remote debugging enabled. Query `/json/version` on the current port and use the URL it returns.
- **CDP command fails.** Read the response's `error` field. Check the method and its parameters against the running browser's schema, and confirm you sent the command to the intended target or session.

## References

- [Chrome DevTools Protocol viewer](https://chromedevtools.github.io/devtools-protocol/)
- [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing)
