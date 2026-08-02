import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const root = process.cwd();

function fail(message) {
  throw new Error(message);
}

function read(relativePath) {
  const path = join(root, relativePath);
  if (!existsSync(path)) fail(`${relativePath} is missing.`);
  return readFileSync(path, "utf8");
}

function requireText(source, value, file) {
  if (!source.includes(value)) fail(`${file} must include ${value}.`);
}

const branch = execFileSync("git", ["rev-parse", "--abbrev-ref", "HEAD"], {
  cwd: root,
  encoding: "utf8",
}).trim();
if (branch !== "feature/client-shell-real-stack") {
  fail(`Expected feature/client-shell-real-stack, found ${branch}.`);
}

const render = read("render.yaml");
for (const required of [
  "runtime: docker",
  "plan: starter",
  "region: oregon",
  "branch: feature/client-shell-real-stack",
  "autoDeployTrigger: off",
  "healthCheckPath: /healthz/",
  "preDeployCommand: python manage.py migrate --noinput",
  "initialDeployHook: python manage.py seed_staging_review",
  "property: connectionString",
  "plan: basic-256mb",
  "databaseName: buildsight_staging",
  "ipAllowList: []",
]) {
  requireText(render, required, "render.yaml");
}
if ((render.match(/^    region: oregon$/gm) || []).length !== 2) {
  fail("render.yaml must colocate the web service and database in Oregon.");
}
if (/OPENAI_API_KEY|CELERY_BROKER_URL|CELERY_RESULT_BACKEND/.test(render)) {
  fail("render.yaml must not provision AI, Redis, or Celery for review staging.");
}
if (/CHANGE_ME|password\s*:/i.test(render)) {
  fail("render.yaml must not contain a password or placeholder credential.");
}

const dockerfile = read("Dockerfile");
for (const required of [
  "FROM node:22-alpine AS frontend-build",
  "npm run build -- --mode staging",
  "FROM python:3.13-slim AS application",
  "python manage.py collectstatic --noinput",
  "exec gunicorn config.wsgi:application",
  "gunicorn config.wsgi:application",
  "USER buildsight",
]) {
  requireText(dockerfile, required, "Dockerfile");
}
if (/^COPY\s+\.\s+/m.test(dockerfile)) {
  fail("Dockerfile must use an explicit copy allowlist, not COPY . .");
}

const dockerignore = read(".dockerignore");
for (const required of [
  ".env",
  "backups",
  "node_modules",
  "test-results",
  "tmp",
  "*.sqlite3",
  ".private-document-storage",
]) {
  requireText(dockerignore, required, ".dockerignore");
}

const stagingSettings = read("backend/config/settings/staging.py");
for (const required of [
  'BUILDSIGHT_ENVIRONMENT = "staging"',
  "AI_ANALYSIS_ENABLED = False",
  "NOTIFICATION_EMAIL_ENABLED = False",
  "ACCOUNT_REGISTRATION_ENABLED = False",
  "PASSWORD_RECOVERY_ENABLED = False",
  "ORGANIZATION_CREATION_ENABLED = False",
  'EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"',
  'BUILDSIGHT_DEFAULT_PRODUCT_MODE = "COST_CONTROL"',
]) {
  requireText(stagingSettings, required, "backend/config/settings/staging.py");
}

const tracked = execFileSync("git", ["ls-files", "-z"], {
  cwd: root,
  encoding: "utf8",
})
  .split("\0")
  .filter(Boolean);
const unsafeTracked = tracked.filter((path) => {
  const normalized = path.replaceAll("\\", "/").toLowerCase();
  return (
    (normalized.startsWith(".env") && normalized !== ".env.example") ||
    normalized.startsWith("dist/") ||
    normalized.startsWith("backups/") ||
    normalized.startsWith("test-results/") ||
    normalized.startsWith("tmp/") ||
    /\.(?:sqlite3?|sql|dump|backup)$/.test(normalized)
  );
});
if (unsafeTracked.length) {
  fail(`Unsafe generated or secret files are tracked: ${unsafeTracked.join(", ")}`);
}

const builtIndex = read("dist/index.html");
requireText(builtIndex, '/static/assets/', "dist/index.html");
const assetsDirectory = join(root, "dist", "assets");
const compiledAssets = readdirSync(assetsDirectory, { withFileTypes: true })
  .filter((entry) => entry.isFile())
  .map((entry) => readFileSync(join(assetsDirectory, entry.name), "utf8"))
  .join("\n");
if (!compiledAssets.includes("STAGING REVIEW")) {
  fail("The staging build does not contain the required review banner.");
}

process.stdout.write(
  `${JSON.stringify({
    status: "ok",
    branch,
    services: ["web", "postgresql"],
    autoDeploy: false,
    databasePublicAccess: false,
    paidAiConfigured: false,
    stagingBannerCompiled: true,
  })}\n`,
);
