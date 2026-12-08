# Remote Debugging

Chrome writes a `DevToolsActivePort` file in its user data directory when remote debugging is enabled with an automatically assigned port. The file contains the port on its first line and the browser WebSocket path on its second line. The assigned port can change each time Chrome starts.

Start Chrome with a dynamic debugging port, then discover the port and verify its endpoint:

```powershell
python scripts/launch_browser.py
python scripts/check_browser.py
```

The launcher checks that Chrome is not already using its profile, removes a leftover port file, and starts Chrome. The checker waits up to 10 seconds for a valid port file, then verifies the endpoint at `/json/version`. A successful check emits a JSON response:

```json
{
  "ok": true,
  "chrome_dir": "C:/path/to/browser/chrome",
  "data": {
    "port": 58123,
    "websocket": "/devtools/browser/...",
    "cdp_version": {
      "webSocketDebuggerUrl": "ws://127.0.0.1:58123/devtools/browser/..."
    }
  }
}
```

The checker includes `chrome_dir` in success and error responses. It is the absolute path to the configured Chrome for Testing installation directory, even if that directory is missing.

The `cdp_version` object contains the endpoint response. The `websocket` value is the path from the file’s second line. The file is at `chrome_data/DevToolsActivePort` for the Python launcher’s profile. If Chrome already holds the profile, the launcher reports an error and leaves the existing port file untouched.

Launch Chrome for Testing from the workspace root in PowerShell with a dedicated profile:

```powershell
.\chrome\chrome.exe --remote-debugging-port=0 --user-data-dir="$PWD\chrome_data\debug-profile" --start-maximized
```

For this profile, the file is at `chrome_data/debug-profile/DevToolsActivePort`. Read it with:

```powershell
Get-Content .\chrome_data\debug-profile\DevToolsActivePort
```

The first line is the debugging port for the current browser process. The second line is its browser WebSocket path. The file is only created when Chrome is launched with remote debugging enabled.
