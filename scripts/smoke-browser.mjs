import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const browserRoot = join(root, "chrome");

function executablePath() {
  const executableName = process.platform === "win32" ? "chrome.exe" : process.platform === "linux" ? "chrome" : null;
  if (executableName && existsSync(join(browserRoot, executableName))) return join(browserRoot, executableName);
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
