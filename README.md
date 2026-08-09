# AI-Controlled Browser

Self-contained Node.js browser automation using a project-local Chrome for Testing binary, Playwright, and the OpenAI Responses API.

## Setup

```powershell
npm install
npm run install-browser
Copy-Item .env.example .env
# Edit .env and set OPENAI_API_KEY=your-key
```

The browser download and extracted binary are stored in ignored `browsers-cft*` folders. Chrome for Testing is versioned and does not auto-update, which keeps automation reproducible.

## Run

```powershell
npm start -- "Open https://example.com and tell me the page title"
```

The agent can observe, navigate, click, type, and press keys. It runs visibly and stops after 12 model-action steps. Use only trusted sites and tasks; this starter does not add authentication, payments, downloads, or destructive-action safeguards.

## Verify

```powershell
npm run check
npm run smoke
```

OpenAI function calling supplies the browser action tool; the local runner executes each requested action and returns the resulting page state to the model.

References: [Chrome for Testing](https://developer.chrome.com/blog/chrome-for-testing), [OpenAI JavaScript quickstart](https://platform.openai.com/docs/quickstart/make-your-first-api-request).
