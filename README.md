# Browser

Run a dedicated Chrome for Testing instance with its own persistent profile in `chrome_data/`. Chrome picks an available DevTools port at launch, and the browser checker reads `DevToolsActivePort` so tools can connect via CDP (Chrome DevTools Protocol) without a fixed port.

## Setup

From the repository root, run the script `scripts/install_browser.py` to install the browser. The installer downloads the latest Stable Chrome for Testing build into the ignored `chrome/` folder. The installer supports Windows x64 and Linux x64.

## Scripts

1. `scripts/check_browser.py` — Discover the DevTools port and verify that its endpoint responds. A successful check includes `webSocketDebuggerUrl`. On failure, `error.hints.browser` can suggest checking or starting Chrome.
2. `scripts/launch_browser.py` — Launch Chrome with the persistent profile in `chrome_data/`. Launching the browser makes the DevTools port available.
3. `scripts/json_output.py` — Shared JSON output helper.
4. `scripts/run_tests.py` — Run the full test suite.

## Testing

Use Python 3.12 or newer to run the full test suite from the repository root.

```sh
python -B scripts/run_tests.py
```

## References

- [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing).