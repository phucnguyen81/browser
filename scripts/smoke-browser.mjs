import { existsSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const browserRoot = join(root, "browsers-cft-extracted");

function executablePath() {
  const directCandidate = join(browserRoot, "chrome-win64", "chrome.exe");
  if (existsSync(directCandidate)) return directCandidate;
  const chromeRoot = join(browserRoot, "chrome");
  if (existsSync(chromeRoot)) {
    for (const version of readdirSync(chromeRoot)) {
      const candidate = join(chromeRoot, version, "chrome-win64", "chrome.exe");
      if (existsSync(candidate)) return candidate;
    }
  }
  throw new Error("Chrome for Testing is not installed. Run: npm run install-browser");
}

async function smoke() {
  const browser = await chromium.launch({ executablePath: executablePath(), headless: true });
  try {
    const page = await browser.newPage();
    await page.setContent("<title>Browser smoke test</title><main>ready</main>");
    const title = await page.title();
    const text = await page.locator("body").innerText();
    if (title !== "Browser smoke test" || !text.includes("ready")) {
      throw new Error("Browser smoke test failed.");
    }
    console.log(`Browser smoke test passed: ${title}`);
  } finally {
    await browser.close();
  }
}

smoke().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
