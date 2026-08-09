# AI-Controlled Browser

Self-contained Node.js browser automation using a project-local Chrome for Testing binary, Playwright, and the OpenAI Responses API.

## Setup

```powershell
npm install
npm run install-browser
Copy-Item .env.example .env
# Edit .env and set OPENAI_API_KEY=your-key
```

Before running project commands, read `Taskfile.yaml` for the common tasks and their options. For example, `task info` shows the browser configuration and `task launch` starts Chrome for Testing with a local CDP endpoint.

The browser download and extracted binary are stored in ignored `browsers-cft*` folders. Chrome for Testing is versioned and does not auto-update, which keeps automation reproducible.

## Run

```powershell
npm start -- "Open https://example.com and tell me the page title"
```

The agent can observe, navigate, click, type, and press keys. It runs visibly and stops after 12 model-action steps. Use only trusted sites and tasks; this starter does not add authentication, payments, downloads, or destructive-action safeguards.

## Launch for external tools

```powershell
task info
task launch
task launch CDP_PORT=9444 USER_DATA_DIR=.profiles/test
```

The default port is `9333`. The default profile is `.browser-profile`. `task info` shows the browser settings.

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
npm run check
npm run smoke
```

OpenAI function calling supplies the browser action tool; the local runner executes each requested action and returns the resulting page state to the model.

References: [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing), [OpenAI JavaScript quickstart](https://platform.openai.com/docs/quickstart/make-your-first-api-request).
