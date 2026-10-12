# Browser

Self-contained Node.js browser automation using a project-local Chrome for Testing binary and Playwright. Launch Chrome with a local CDP endpoint so external tools can control it.

## Setup

```powershell
volta run -- npm install
volta run -- npm run install-browser
```

Task commands default to port `9333` and profile `.browser-profile`. Directly running the launcher requires `CDP_PORT`. For Task commands, set configuration in the current PowerShell session with environment variables.

Before running project commands, read `Taskfile.yaml` for the common tasks and their options. For example, `task info` shows the browser configuration and `task launch` starts Chrome for Testing with a local CDP endpoint.

The browser download and extracted binary are stored in ignored `browsers-cft*` folders. Chrome for Testing is versioned and does not auto-update, which keeps automation reproducible.

## Launch for external tools

```powershell
task info
task launch
```

To choose a different port or profile, set the environment variables before launching:

```powershell
$env:CDP_PORT = "9444"
$env:USER_DATA_DIR = ".profiles/test"
task launch
```

For an incognito launch without a proxy, set `BROWSER_MODE` before running `task launch`:

```powershell
$env:BROWSER_MODE = "incognito"
task launch
```

For an incognito launch through a proxy, set `PROXY_SERVER` and run the proxy task. It selects incognito mode automatically:

```powershell
$env:PROXY_SERVER = "http://127.0.0.1:8080"
task launch-private-proxy
```

These values remain set in the current PowerShell session. `task info` shows the default browser configuration.

## External tool control

External tools can control the same Chrome for Testing instance through the Chrome DevTools Protocol (CDP). Start Chrome with a localhost-only debugging port and a separate profile:

```powershell
chrome.exe `
  --remote-debugging-port=9333 `
  --user-data-dir="$PWD\.browser-profile"
```

An external Playwright process can attach to it:

```js
import { chromium } from "playwright-core";

const browser = await chromium.connectOverCDP("http://127.0.0.1:9333");
const context = browser.contexts()[0];
const page = context.pages()[0];

await page.goto("https://example.com");
console.log(await page.title());
```

Use `127.0.0.1` rather than `0.0.0.0`; an exposed CDP port gives powerful control over the browser.

## Verify

```powershell
volta run -- npm run check
volta run -- npm run smoke
```

The smoke test opens a headless page with sample content and checks its title and text.

Reference: [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing).
