# Client-shell real-stack integration test

This suite uses real browser requests through Vite to a real Django process and
a disposable local PostgreSQL database. It contains no request interception,
mock responses, paid AI calls, schema changes, or automatic service startup.

## Required process-only environment

Use a database whose name begins with
`buildsight_integration_client_shell_` and whose host is loopback. Never put
these values in `.env`, source files, shell history, or committed artifacts.

```powershell
$env:BUILDSIGHT_INTEGRATION_ALLOW_SEED = '1'
$env:DATABASE_URL = '<local-disposable-postgresql-url>'
$env:CSRF_TRUSTED_ORIGINS = 'http://127.0.0.1:5175'
$env:FRONTEND_URL = 'http://127.0.0.1:5175'
$env:BUILDSIGHT_PRODUCT_MODE_OVERRIDES = @'
{"slug:int-client-shell-cost-control":"COST_CONTROL","slug:int-client-shell-foreign":"COST_CONTROL","slug:int-client-shell-legacy":"LEGACY_OPPORTUNITIES"}
'@
$env:BUILDSIGHT_INTEGRATION_SEED_JSON = @'
{
  "owner":{"email":"int-client-shell-owner@example.test","password":"<process-only-password>"},
  "viewer":{"email":"int-client-shell-viewer@example.test","password":"<process-only-password>"},
  "foreign_owner":{"email":"int-client-shell-foreign-owner@example.test","password":"<process-only-password>"},
  "legacy_owner":{"email":"int-client-shell-legacy-owner@example.test","password":"<process-only-password>"},
  "invitee":{"email":"int-client-shell-invitee@example.test","password":"<process-only-password>","token":"<process-only-token-at-least-32-characters>"},
  "legacy_invitee":{"email":"int-client-shell-legacy-invitee@example.test","token":"<different-process-only-token-at-least-32-characters>"}
}
'@
```

The six email addresses are mandatory reserved integration identities. Passwords
and tokens are placeholders and intentionally do not work as credentials. If a
reserved user or organization already exists without the command's exact
integration markers, the command refuses to overwrite it.

## Seed

From the repository root:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe backend\manage.py seed_client_shell_integration
```

The command fails closed unless PostgreSQL, the database-name prefix, loopback
host, Django development mode, allow flag, product mapping, and process-only
identity JSON all pass validation. It creates or updates only records labeled
`INT Client Shell` / `INT-CS` in deterministic integration organizations. On a
repeat run it may remove only the labeled invitee's previously accepted
integration membership and any budget line attached to the deterministic
integration budget/assignment; it never flushes or changes restored baseline
organizations.

## Start the real services

Use separate terminals with the same `DATABASE_URL`, product-mode override,
and exact `CSRF_TRUSTED_ORIGINS` / `FRONTEND_URL` values shown above. Django
intentionally rejects login posts from any frontend origin that is not listed.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8011 --noreload
```

```powershell
$env:VITE_API_PROXY_TARGET = 'http://127.0.0.1:8011'
npm.cmd run dev -- --host 127.0.0.1 --port 5175 --strictPort
```

## Run

```powershell
$env:BUILDSIGHT_INTEGRATION_FRONTEND_URL = 'http://127.0.0.1:5175'
node node_modules\@playwright\test\cli.js test --config=playwright.real-stack.config.js
```

Playwright writes only explicit, redacted evidence beneath the ignored
`test-results/client-shell-real-stack/` directory. Automatic traces,
screenshots, and video are disabled so process-only credentials and invitation
URLs are not retained. The suite verifies real
CSRF/session login, owner Decimal persistence and reload, viewer read-only
behavior, product-route denial, opaque cross-organization IDs, invitation
organization selection, and logout.
