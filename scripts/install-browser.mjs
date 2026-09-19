import { execFileSync } from "node:child_process";
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";

const root = process.cwd();
const downloadRoot = join(root, "browsers-cft");
const extractRoot = join(root, "browsers-cft-extracted");

function findZip(folder) {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const path = join(folder, entry.name);
    if (entry.isFile() && entry.name.endsWith(".zip")) return path;
    if (entry.isDirectory()) {
      const found = findZip(path);
      if (found) return found;
    }
  }
}

let archive = existsSync(downloadRoot) ? findZip(downloadRoot) : undefined;
if (!archive) {
  const browsersCli = join(root, "node_modules", "@puppeteer", "browsers", "lib", "cjs", "main-cli.js");
  if (!existsSync(browsersCli)) throw new Error("@puppeteer/browsers is not installed. Run: npm install");
  execFileSync(process.execPath, [browsersCli, "install", "chrome@stable", "--path", "browsers-cft"], { stdio: "inherit" });
  archive = findZip(downloadRoot);
}
if (!archive) throw new Error("Chrome for Testing archive was not downloaded.");
const command = `Expand-Archive -LiteralPath '${archive.replaceAll("'", "''")}' -DestinationPath '${extractRoot.replaceAll("'", "''")}' -Force`;
execFileSync("powershell.exe", ["-NoProfile", "-Command", command], { stdio: "inherit" });
if (!existsSync(join(extractRoot, "chrome-win64", "chrome.exe"))) throw new Error("Chrome for Testing extraction did not produce chrome.exe.");
console.log(`Chrome for Testing installed in ${extractRoot}`);
