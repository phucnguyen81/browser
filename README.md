# Browser

This workspace uses Python scripts to install and launch Chrome for Testing. Python 3.8 or newer is required to install the browser. The installer supports Windows x64 and Linux x64.

## Setup

On Windows:

```powershell
py -3 scripts/install_browser.py
```

On Linux:

```sh
python3 scripts/install_browser.py
```

The installer downloads the latest Stable Chrome for Testing build into the ignored `chrome` folder.

## Launch

On Windows:

```powershell
py -3 scripts/launch_browser.py
```

On Linux:

```sh
python3 scripts/launch_browser.py
```

The launcher uses a persistent profile in the ignored `chrome_data` folder.

Reference: [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing).
