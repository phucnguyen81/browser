# Browser

Run a dedicated Chrome for Testing instance with its own persistent profile in `chrome_data/`. Chrome picks an available DevTools port at launch, and the port discovery script reads `DevToolsActivePort` so tools can connect via CDP (Chrome DevTools Protocol) without a fixed port.

## Setup

From the repository root, run the script `scripts/install_browser.py` to install the browser. The installer downloads the latest Stable Chrome for Testing build into the ignored `chrome/` folder. The installer supports Windows x64 and Linux x64.

## Scripts

- `scripts/launch_browser.py` — Launch Chrome with the persistent profile in `chrome_data/`. Launching the browser makes the DevTools port available.
- `scripts/get_devtools_port.py` — Read the active DevTools port.
- `scripts/check_devtools_port.py` — Check whether the DevTools endpoint responds. A successful check includes `webSocketDebuggerUrl` in the output.
- `scripts/json_output.py` — Shared JSON output helper.
- `scripts/run_tests.py` — Run the full test suite.

## Testing

Use Python 3.12 or newer to run the full test suite from the repository root.

```sh
python -B scripts/run_tests.py
```

## References

- [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing).