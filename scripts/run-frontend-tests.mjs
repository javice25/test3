import { once } from "node:events";
import { spawn, spawnSync } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

const isWindows = process.platform === "win32";
const node = process.execPath;
const viteCli = "node_modules/vite/bin/vite.js";
const playwrightCli = "node_modules/@playwright/test/cli.js";
const previewUrl = "http://127.0.0.1:5174/";
const stagingReview = process.argv.includes("--staging");
const commandEnvironment = stagingReview
  ? {
      ...process.env,
      BUILDSIGHT_TEST_STAGING: "1",
      VITE_ASSET_BASE: "/",
    }
  : process.env;

function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: process.cwd(),
    env: process.env,
    stdio: "inherit",
    ...options,
  });
  if (result.error) throw result.error;
  return result.status ?? 1;
}

async function waitForPreview(child) {
  const exited = once(child, "exit").then(([code, signal]) => {
    throw new Error(
      `Vite preview exited before it was ready (${code ?? signal ?? "unknown"}).`,
    );
  });
  const ready = (async () => {
    const deadline = Date.now() + 30_000;
    while (Date.now() < deadline) {
      try {
        const response = await fetch(previewUrl);
        if (response.ok) return;
      } catch {
        // The preview process is still starting.
      }
      await delay(200);
    }
    throw new Error(`Vite preview did not become ready at ${previewUrl}.`);
  })();
  await Promise.race([ready, exited]);
}

async function stopProcess(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  const exited = once(child, "exit");
  child.kill("SIGTERM");
  const stopped = await Promise.race([
    exited.then(() => true),
    delay(3_000).then(() => false),
  ]);
  if (stopped) return;

  if (isWindows) {
    spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"], {
      stdio: "ignore",
    });
  } else {
    child.kill("SIGKILL");
  }
  await Promise.race([exited, delay(1_000)]);
}

const buildArguments = [viteCli, "build"];
if (stagingReview) buildArguments.push("--mode", "staging");
const buildStatus = run(node, buildArguments, { env: commandEnvironment });
if (buildStatus !== 0) process.exit(buildStatus);

const preview = spawn(
  node,
  [viteCli, "preview", "--host", "127.0.0.1", "--port", "5174", "--strictPort"],
  {
    cwd: process.cwd(),
    env: commandEnvironment,
    stdio: "inherit",
  },
);

let status = 1;
try {
  await waitForPreview(preview);
  const testArguments = [playwrightCli, "test"];
  if (stagingReview) {
    testArguments.push("--grep", "staging review locks public auth routes");
  }
  status = run(node, testArguments, {
    env: { ...commandEnvironment, PLAYWRIGHT_EXTERNAL_SERVER: "1" },
  });
} finally {
  await stopProcess(preview);
}

process.exitCode = status;
