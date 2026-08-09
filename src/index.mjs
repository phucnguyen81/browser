import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import OpenAI from "openai";
import { chromium } from "playwright-core";

const root = process.cwd();
const browserRoot = join(root, "browsers-cft-extracted");
const model = process.env.OPENAI_MODEL || "gpt-5-mini";
const maxSteps = 12;

const tools = [
  {
    type: "function",
    name: "browser_action",
    description: "Inspect or interact with the current browser page. Use one action at a time.",
    strict: true,
    parameters: {
      type: "object",
      additionalProperties: false,
      properties: {
        action: { type: "string", enum: ["observe", "goto", "click", "type", "press"] },
        value: { type: ["string", "null"], description: "URL, selector, text, or key depending on action." }
      },
      required: ["action", "value"]
    }
  }
];

function executablePath() {
  const directCandidate = join(browserRoot, "chrome-win64", "chrome.exe");
  if (existsSync(directCandidate)) return directCandidate;
  const chromeRoot = join(browserRoot, "chrome");
  if (!existsSync(chromeRoot)) throw new Error("Chrome for Testing is not installed. Run: npm run install-browser");
  for (const version of readdirSync(chromeRoot)) {
    const candidate = join(chromeRoot, version, "chrome-win64", "chrome.exe");
    if (existsSync(candidate)) return candidate;
  }
  throw new Error("Chrome for Testing is not installed. Run: npm run install-browser");
}

async function pageState(page) {
  return {
    url: page.url(),
    title: await page.title().catch(() => ""),
    text: (await page.locator("body").innerText().catch(() => "")).slice(0, 12000)
  };
}

async function runAction(page, action, value) {
  if (action === "observe") return pageState(page);
  if (action === "goto") await page.goto(value, { waitUntil: "domcontentloaded" });
  if (action === "click") await page.locator(value).first().click();
  if (action === "type") await page.keyboard.type(value);
  if (action === "press") await page.keyboard.press(value);
  return pageState(page);
}

async function run(task) {
  if (!process.env.OPENAI_API_KEY) throw new Error("OPENAI_API_KEY is required for an AI run.");
  const browser = await chromium.launch({ executablePath: executablePath(), headless: false });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const client = new OpenAI();
  let input = [{ role: "user", content: task }];

  try {
    for (let step = 1; step <= maxSteps; step += 1) {
      const response = await client.responses.create({
        model,
        tools,
        input,
        instructions: "You control a browser. Inspect the page before acting, use CSS selectors for clicks, and stop when the user's task is complete. Never claim an action succeeded without observing the result.",
        store: false
      });
      input = [...input, ...response.output];
      const calls = response.output.filter((item) => item.type === "function_call");
      if (calls.length === 0) {
        console.log(response.output_text || "Task complete.");
        return;
      }
      for (const call of calls) {
        const args = JSON.parse(call.arguments);
        console.log(`step ${step}: ${args.action}${args.value ? ` ${args.value}` : ""}`);
        const result = await runAction(page, args.action, args.value);
        input.push({ type: "function_call_output", call_id: call.call_id, output: JSON.stringify(result) });
      }
    }
    throw new Error(`Stopped after ${maxSteps} steps.`);
  } finally {
    await browser.close();
  }
}

async function smoke() {
  const browser = await chromium.launch({ executablePath: executablePath(), headless: true });
  const page = await browser.newPage();
  await page.setContent("<title>Browser smoke test</title><main>ready</main>");
  const state = await pageState(page);
  await browser.close();
  if (state.title !== "Browser smoke test" || !state.text.includes("ready")) throw new Error("Browser smoke test failed.");
  console.log(`Browser smoke test passed: ${state.title}`);
}

if (process.argv[2] === "--smoke") {
  smoke().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
} else {
  const task = process.argv.slice(2).join(" ");
  if (!task) {
    console.error('Usage: npm start -- "Describe the browser task"');
    process.exitCode = 1;
  } else {
    run(task).catch((error) => {
      console.error(error.message);
      process.exitCode = 1;
    });
  }
}
