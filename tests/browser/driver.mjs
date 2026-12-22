// Drives an installed Chrome or Edge through its own protocol, so the project needs no browser package.

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BROWSERS = [
  process.env.CHROME,
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
];
const PATIENCE = 60_000;
export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function until(question, what, patience = 8000) {
  for (const end = Date.now() + patience; ; await wait(40)) {
    const found = await question();
    if (found) return found;
    if (Date.now() > end) throw new Error(`Waited too long: ${what}`);
  }
}

const freePort = () =>
  new Promise((resolve) => {
    const server = createServer().listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
const answers = (address) => fetch(address).then((response) => response.ok, () => false);

/** The app with an invented season, or with nothing at all. */
export async function startApp(...options) {
  const port = await freePort(), address = `http://127.0.0.1:${port}`;
  const server = spawn(process.env.PYTHON ?? "python", ["-m", "tests.browser.serve", String(port), ...options], { stdio: ["ignore", "inherit", "inherit"] });
  await until(() => server.exitCode !== null || answers(address), "the app to start", PATIENCE);
  if (server.exitCode !== null) throw new Error("The app did not start");
  return { address, stop: () => server.kill() };
}

export async function openBrowser({ width = 1440, height = 900 } = {}) {
  const program = BROWSERS.find((path) => path && existsSync(path));
  if (!program) throw new Error("No Chrome or Edge found. Set CHROME to its path");
  const port = await freePort(), profile = await mkdtemp(join(tmpdir(), "league-analyst-"));
  const process_ = spawn(program, ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-first-run", "--no-sandbox", "about:blank"], { stdio: "ignore" });
  await until(() => answers(`http://127.0.0.1:${port}/json`), "the browser to start", PATIENCE);
  const tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(({ type }) => type === "page");
  const socket = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve) => (socket.onopen = resolve));

  const waiting = new Map(), problems = [];
  let count = 0;
  socket.onmessage = ({ data }) => {
    const { id, error, result, method, params } = JSON.parse(data);
    if (id) {
      const { resolve, reject } = waiting.get(id);
      waiting.delete(id);
      return error ? reject(new Error(error.message)) : resolve(result);
    }
    if (method === "Runtime.exceptionThrown") problems.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
  };
  const call = (method, params = {}) =>
    new Promise((resolve, reject) => {
      waiting.set(++count, { resolve, reject });
      socket.send(JSON.stringify({ id: count, method, params }));
    });
  /** Runs JavaScript in the page and gives back what it returns. */
  const run = async (code) => {
    const { result, exceptionDetails } = await call("Runtime.evaluate", { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  };

  await call("Page.enable");
  await call("Runtime.enable");
  await call("Network.enable");
  await call("Network.setBlockedURLs", { urls: ["*googleapis.com*", "*gstatic.com*", "*leagueoflegends.com*", "*youtube*"] });
  const resize = (w, h) => call("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await resize(width, height);

  /** Presses with a real mouse. Calling click() from a script skips what a browser does with a press. */
  async function press(selector, words = "") {
    const find = `[...document.querySelectorAll(${JSON.stringify(selector)})].find((n) => n.checkVisibility() && !n.disabled && n.textContent.trim().startsWith(${JSON.stringify(words)}))`;
    let at;
    // Something that is still moving would be missed.
    await until(async () => {
      const before = at;
      at = await run(`const n = ${find}; if (!n) return null; n.scrollIntoView({ block: "nearest" }); const { left, top, width, height } = n.getBoundingClientRect(); return { x: left + width / 2, y: top + height / 2 }`);
      return before && at && Math.hypot(at.x - before.x, at.y - before.y) < 1;
    }, `${selector} ${words}`);
    for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await call("Input.dispatchMouseEvent", { type, ...at, button: type === "mouseMoved" ? "none" : "left", clickCount: 1 });
  }

  return {
    run, press, resize, problems,
    go: (address) => call("Page.navigate", { url: address }),
    type: (text) => call("Input.insertText", { text }),
    see: (code, what = code, patience) => until(() => run(`return ${code}`), what, patience),
    async close() {
      call("Browser.close").catch(() => {});
      await until(() => process_.exitCode !== null, "the browser to close").catch(() => process_.kill());
      await rm(profile, { recursive: true, force: true, maxRetries: 5 }).catch(() => {});
    },
  };
}
