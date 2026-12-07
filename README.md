# Browser

This workspace uses Python scripts to install and launch Chrome for Testing. Python 3.8 or newer is required to install the browser. The installer supports Windows x64 and Linux x64.

## Setup

From the repository root on Linux, run:

```sh
python3 scripts/install_browser.py
```

The installer downloads the latest Stable Chrome for Testing build into the ignored `chrome/` folder.

## Usage

- `python3 scripts/launch_browser.py` — Launch Chrome with the persistent profile in `chrome_data/`.
- `python3 scripts/get_devtools_port.py` — Read the active DevTools port.
- `python3 scripts/check_devtools_port.py` — Check whether the DevTools endpoint responds.
- `scripts/json_output.py` — Shared JSON output helper.

## References

- [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing).