import { spawn } from "node:child_process";
import { existsSync, readdirSync, mkdirSync } from "node:fs";
import net from "node:net";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const browserRoot = join(root, "browsers-cft-extracted");
const lockNames = ["SingletonLock", "SingletonCookie", "SingletonSocket"];

try {
  process.loadEnvFile(join(root, ".env"));
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}

function option(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}

function requiredOption(name) {
  const value = option(name);
  if (!value || value.startsWith("--")) {
    throw new Error(`Missing value for ${name}.`);
  }
  return value;
}

function executablePath() {
  const direct = join(browserRoot, "chrome-win64", "chrome.exe");
  if (existsSync(direct)) return direct;
  const chromeRoot = join(browserRoot, "chrome");
  if (existsSync(chromeRoot)) {
    for (const version of readdirSync(chromeRoot)) {
      const candidate = join(chromeRoot, version, "chrome-win64", "chrome.exe");
      if (existsSync(candidate)) return candidate;
    }
  }
  throw new Error("Chrome for Testing is not installed. Run: npm run install-browser");
}

function portNumber(value) {
  const port = Number(value);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(`Invalid port: ${value}. Use an integer from 1 to 65535.`);
  }
  return port;
}

function profilePath(value) {
  const profile = resolve(root, value);
  const outside = relative(root, profile).startsWith("..") || isAbsolute(relative(root, profile));
  if (outside) throw new Error(`User data directory must be inside the workspace: ${profile}`);
  return profile;
}

function checkProfile(profile) {
  if (!existsSync(profile)) return;
  const names = new Set(readdirSync(profile));
  const lock = lockNames.find((name) => names.has(name));
  if (lock) throw new Error(`User data directory is locked (${lock}): ${profile}`);
}

function configuration() {
  const port = portNumber(option("--port", process.env.CDP_PORT || "9333"));
  const profile = profilePath(option("--user-data-dir", ".browser-profile"));
  const incognito = process.argv.includes("--incognito");
  const proxyServer = process.argv.includes("--proxy-server")
    ? requiredOption("--proxy-server")
    : null;
  const executable = executablePath();
  return { port, profile, incognito, proxyServer, executable, browserRoot };
}

function checkPort(port) {
  return new Promise((resolvePort, reject) => {
    const server = net.createServer();
    server.once("error", (error) => {
      server.close();
      if (error.code === "EADDRINUSE") reject(new Error(`Port ${port} is already in use. Choose another with CDP_PORT=...`));
      else reject(error);
    });
    server.listen(port, "127.0.0.1", () => server.close(resolvePort));
  });
}

async function main() {
  const { port, profile, incognito, proxyServer, executable, browserRoot: configuredBrowserRoot } = configuration();
  if (process.argv.includes("--info")) {
    console.log(JSON.stringify({ port, userDataDir: profile, browserDir: configuredBrowserRoot }));
    return;
  }
  checkProfile(profile);
  await checkPort(port);
  if (process.argv.includes("--check")) {
    console.log(`Launch configuration is valid: port=${port} profile=${profile}`);
    return;
  }

  mkdirSync(profile, { recursive: true });
  const args = [
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profile}`,
    "--lang=en-US",
    "--accept-lang=en-US,en",
    "--no-first-run",
    "--no-default-browser-check",
    "--start-maximized"
  ];
  if (incognito) args.push("--incognito");
  if (proxyServer) args.push(`--proxy-server=${proxyServer}`);
  console.log(`Chrome: ${executable}`);
  console.log(`Profile: ${profile}`);
  console.log(`CDP: http://127.0.0.1:${port}`);
  console.log(`Args: ${args.map((arg) => arg.startsWith("--proxy-server=") ? "--proxy-server=<redacted>" : arg).join(" ")}`);

  const child = spawn(executable, args, { cwd: root, stdio: "inherit", windowsHide: false });
  const stop = () => {
    if (!child.killed) child.kill();
  };
  process.once("SIGINT", stop);
  process.once("SIGTERM", stop);
  child.once("exit", (code, signal) => {
    process.exitCode = code ?? (signal ? 1 : 0);
  });
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
