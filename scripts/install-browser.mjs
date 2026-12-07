import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const script = resolve(root, "scripts", "install_browser.py");
const candidates = process.platform === "win32"
  ? [["py", ["-3", script]], ["python", [script]]]
  : process.platform === "linux"
    ? [["python3", [script]], ["python", [script]]]
    : [];

if (candidates.length === 0) {
  console.error("Chrome for Testing installation supports Windows x64 and Linux x64 only.");
  process.exitCode = 1;
} else {
  for (const [command, args] of candidates) {
    const version = spawnSync(command, [...args.slice(0, -1), "--version"], { cwd: root, encoding: "utf8" });
    if (version.error?.code === "ENOENT" || version.status !== 0) continue;
    const match = `${version.stdout}${version.stderr}`.match(/^Python (\d+)\.(\d+)/m);
    if (!match || Number(match[1]) !== 3 || Number(match[2]) < 8) continue;

    const result = spawnSync(command, args, { cwd: root, stdio: "inherit" });
    if (result.error) {
      console.error(result.error.message);
      process.exitCode = 1;
    } else {
      process.exitCode = result.status ?? 1;
    }
    break;
  }
  if (process.exitCode === undefined) {
    console.error("Could not find Python 3.8 or newer. Install Python 3 and ensure it is available on PATH.");
    process.exitCode = 1;
  }
}
