# BuildSight AI

BuildSight AI is a real-estate development workflow application. The existing
React interface demonstrates a deal moving through nine stages:

1. Find Land
2. Analyze with AI
3. Acquire Land
4. Finance Project
5. Develop Infrastructure
6. Build Homes
7. Sell or Rent
8. Manage Assets
9. Reinvest Profits

This branch contains Paid Beta foundation work through Step 5. It combines the
existing React/Vite interface with Django REST Framework, PostgreSQL,
approval-gated financial scenarios, a persistent Celery job queue, and
versioned server-side parcel analysis.

## Paid Beta foundation status

The current foundation is suitable for continued local development and review.
It is not a production release.

Included:

- React/Vite client connected to the Django API
- Django REST Framework project under `backend/`
- API namespace under `/api/`
- Cookie-session authentication with CSRF protection
- Registration, email verification, login/logout, and password-reset flows
- Organization workspace onboarding and member invitations
- Owner, Team Member, and read-only Viewer roles
- Organization-scoped opportunities and parcel details
- Persistent nine-stage workflow state, forward transitions, and reopening of
  previously reached stages
- Owner approval gates and immutable approval decisions
- Backend-calculated rent and for-sale financial scenarios
- Persistent tenant-scoped background jobs with safe placeholder task types
- Versioned Analyze with AI runs using a server-side provider adapter
- Structured result validation, usage limits, cost estimates, retries, and
  preservation of the last selected valid analysis
- Append-only organization audit events
- PostgreSQL configuration for normal development settings
- Isolated in-memory SQLite settings for automated backend tests
- Local console email configuration
- Vite development proxy from `/api` to Django
- Environment template with no real credentials
- Development PostgreSQL and Redis services in `compose.yaml`

Not included or production-ready:

- A client-selected production AI provider or authoritative zoning/market data
- The full planned production role matrix or custom roles
- Stripe Checkout, subscriptions, invoicing, tax, or webhook processing
- Document uploads or object storage
- Production implementations for email, malware-scan, and PDF job types
- Production email delivery
- GIS/PostGIS behavior
- External parcel, zoning, market, CRM, accounting, construction, or property
  management integrations
- Production infrastructure, TLS, CDN, WAF, secret management, monitoring,
  backups, or disaster recovery

Local Analyze with AI runs use a deterministic fake provider. This verifies the
complete server-side workflow without calling an external service or requiring
provider credentials. Its output is test data and must not be treated as
zoning, investment, lending, construction, tax, or legal advice.

## Paid Beta Step 4 status

Step 4 adds the persistent background-job foundation used by later Paid Beta
features. Django stores each job's organization, lifecycle state, progress,
attempt count, safe failure information, idempotency key, related-resource
reference, and timestamps. Celery workers consume jobs through a
Redis-compatible broker. Job records remain available after a browser refresh
because execution and state live on the server, not in React.

Step 4 introduced four placeholder job types:

- AI analysis
- Transactional email
- Malware scanning
- PDF generation

Step 5 now connects the AI job type to the versioned analysis service and local
fake provider. Transactional email, malware scanning, and PDF generation remain
side-effect-free placeholders. Do not treat their completed jobs as evidence
that a real email, scan, or PDF operation occurred.

## Paid Beta Step 5 status

Step 5 replaces the Analyze with AI screen placeholder with a persistent,
organization-scoped analysis workflow. An Owner or Team Member starts a run
from the saved parcel. Django freezes the input snapshot and creates an
idempotent analysis version and background job. A Celery worker invokes the
configured server-side provider adapter, validates the complete structured
result, records token usage and estimated cost, and selects the new version
only after successful validation.

Queued, running, validating, completed, failed, and cancelled states survive
browser refreshes. Failed or cancelled reruns never replace the last selected
valid analysis. Viewer accounts can inspect history but cannot start, retry, or
cancel runs. A completed result does not advance the workflow: Stage 2 must
still be submitted, explicitly approved by an Organization Owner, and advanced
as a separate action.

Every result displays this required warning:

> Zoning, title, market, legal, and regulatory information has not been independently verified.

The local fake provider returns deterministic schema-valid fixtures and has no
external side effects. No permanent production provider or model has been
selected. Connecting one requires a client-approved provider, contract, paid
account, server-side API key, pricing limits, data-retention terms, privacy
review, and provider-specific adapter implementation and validation.

Before production launch, live PostgreSQL, Redis, Celery worker and scheduler,
concurrency behavior, and the selected real-provider integration must be
validated together in staging.

## Development architecture

```text
Browser
  |
  | http://localhost:5173
  v
React + Vite
  |
  | /api (development proxy)
  v
Django REST Framework
  |                         |
  | DATABASE_URL            | CELERY_BROKER_URL
  v                         v
PostgreSQL                 Redis
                              |
                              v
                         Celery worker
                              |
                +-------------+-------------+
                |                           |
                | job/analysis state        | provider interface
                v                           v
           PostgreSQL              deterministic local fake
                                   (development and tests)
```

Default local addresses:

| Service | Address |
| --- | --- |
| Frontend | `http://localhost:5173` |
| Django | `http://127.0.0.1:8000` |
| API | `http://127.0.0.1:8000/api/` |
| PostgreSQL | `127.0.0.1:5432` |
| Redis | `127.0.0.1:6379` |

The Vite proxy is for local development only. A production reverse proxy or
hosting platform must route `/api` to the deployed Django service.

## Paid Beta API summary

All API routes use trailing slashes. Browser clients use Django session cookies;
unsafe requests must first obtain a CSRF token and send it as `X-CSRFToken`.

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/auth/csrf/` | Establish the CSRF cookie/token |
| `GET` | `/api/auth/session/` | Return the current user, membership, and workspace state |
| `POST` | `/api/auth/register/` | Create an unverified email/password account |
| `POST` | `/api/auth/verify-email/` | Verify an email token |
| `POST` | `/api/auth/resend-verification/` | Issue another verification message |
| `POST` | `/api/auth/login/` | Start an authenticated session |
| `POST` | `/api/auth/logout/` | End the current session |
| `POST` | `/api/auth/forgot-password/` | Request a password-reset message |
| `POST` | `/api/auth/reset-password/` | Set a password with a valid reset token |
| `GET`, `POST`, `PATCH` | `/api/organizations/` | Read, create, or update the caller's workspace |
| `GET` | `/api/memberships/` | List workspace members |
| `GET`, `PATCH`, `DELETE` | `/api/memberships/{id}/` | Read, change, or remove a member within role rules |
| `GET`, `POST` | `/api/invitations/` | List or create invitations |
| `GET`, `DELETE` | `/api/invitations/{id}/` | Read or revoke an invitation |
| `POST` | `/api/invitations/accept/` | Accept an invitation for the signed-in email |
| CRUD | `/api/opportunities/` | Manage organization-scoped opportunities and parcels |
| CRUD | `/api/opportunities/{id}/` | Read, update, archive, or replace one opportunity |
| `GET` | `/api/opportunities/{id}/stages/` | Return all nine persistent stage records |
| `POST` | `/api/opportunities/{id}/advance/` | Complete the current stage and unlock the next |
| `GET` | `/api/audit-events/` | List organization audit history |
| `GET` | `/api/audit-events/{id}/` | Read one organization audit event |
| `GET`, `POST` | `/api/jobs/` | List workspace jobs or create an idempotent placeholder job |
| `GET` | `/api/jobs/{id}/` | Read one workspace job and its persistent state |
| `POST` | `/api/jobs/{id}/cancel/` | Safely cancel a queued or running workspace job |
| `GET` | `/api/worker-health/` | Read sanitized worker, broker, and workspace job health |
| `GET`, `POST` | `/api/ai-analyses/` | List opportunity versions or start an idempotent analysis |
| `GET` | `/api/ai-analyses/{id}/` | Read persistent analysis and job progress |
| `POST` | `/api/ai-analyses/{id}/retry/` | Create an idempotent retry version |
| `POST` | `/api/ai-analyses/{id}/cancel/` | Safely cancel active analysis work |
| `GET` | `/api/ai-analyses/usage/` | Read organization monthly run and estimated-cost usage |

The Owner manages workspace/team settings and all opportunities. Team Members
can create, edit, archive, and advance opportunities. Owners and Team Members
can create and cancel background jobs. Viewers can read workspace jobs but
cannot create or cancel them. Owners and Team Members can start, retry, and
cancel analysis runs; Viewers have read-only analysis access. These rules are
enforced by the API, and organization-scoped querysets prevent callers from
selecting another workspace's records by ID.

## Prerequisites

- Git
- Python 3.12 or newer
- Node.js `^20.19.0` or `>=22.12.0` (required by the locked Vite version)
- npm
- Docker Desktop with Docker Compose, or separately installed PostgreSQL and
  Redis-compatible servers

This workstation has Node.js and Python, but does not have Docker or `psql`.
The PostgreSQL container configuration and commands below are provided for a
proper development environment but could not be executed here. Backend
automated tests use the isolated SQLite test settings and do not require
PostgreSQL.

## Environment setup

Create a private root `.env` from the committed template:

### Windows PowerShell

```powershell
Copy-Item .env.example .env
```

### macOS or Linux

```bash
cp .env.example .env
```

Before running the application, edit `.env` and replace both
`CHANGE_ME` values:

- Generate a unique local `DJANGO_SECRET_KEY`.
- Choose a local PostgreSQL password.
- Put the same PostgreSQL password in `POSTGRES_PASSWORD` and the password
  portion of `DATABASE_URL`.

One way to generate a development-only Django secret is:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Never commit `.env`. Never place production secrets in `VITE_*` variables:
Vite variables are browser-visible by design.

## Start PostgreSQL and Redis with Docker

After creating and updating `.env`:

```powershell
docker compose up -d db redis
docker compose ps
```

The services are ready when both `db` and `redis` report `healthy`.

Useful non-destructive commands:

```powershell
docker compose logs db redis
docker compose stop db redis
docker compose start db redis
docker compose down
```

`docker compose down` preserves the named PostgreSQL and Redis volumes.
Removing those volumes deletes local data and should only be done
deliberately.

The Compose service refuses to start when `POSTGRES_PASSWORD` is absent. The
placeholder in `.env.example` is intentionally not a usable production
credential and must be changed.

## Use an existing PostgreSQL server

Docker is optional. With a local or managed development PostgreSQL server:

1. Create a login role and database owned by that role.
2. Set `DATABASE_URL` in `.env` to the real development connection string.
3. Leave `POSTGRES_*` unset unless you also use `compose.yaml`.
4. Run Django migrations before starting the server.

Equivalent SQL, using a password selected for local development:

```sql
CREATE ROLE buildsight WITH LOGIN PASSWORD '<local-password>';
CREATE DATABASE buildsight OWNER buildsight;
```

Then use:

```dotenv
DATABASE_URL=postgresql://buildsight:<url-encoded-local-password>@127.0.0.1:5432/buildsight
```

Do not reuse a production, personal, or company password.

## Use an existing Redis-compatible server

Docker is optional. Set `CELERY_BROKER_URL` and `CELERY_RESULT_BACKEND` to
separate logical databases or endpoints on the approved local service. The
committed defaults use Redis databases `0` and `1` on `127.0.0.1:6379`.
Production must use authenticated, encrypted connections and network access
controls; the unauthenticated local container is for development only.

## Backend setup and run

Run these commands from the repository root.

### Windows PowerShell

Create a virtual environment and install backend dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

With PostgreSQL running, apply migrations:

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
```

Start Django:

```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

### macOS or Linux

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py runserver 127.0.0.1:8000
```

Django's development server is not suitable for production hosting.

## Celery worker and cleanup scheduler

Start these only after PostgreSQL and Redis are healthy and Django migrations
have been applied. Keep Django, the worker, the scheduler, and React in
separate terminals.

On Windows PowerShell, run Celery from the backend directory and use its
single-process pool:

```powershell
Set-Location backend
..\.venv\Scripts\celery.exe -A config worker --loglevel=INFO --pool=solo
```

In another PowerShell terminal, start the scheduler that periodically removes
expired terminal job records in bounded batches and cleans expired Celery
result payloads:

```powershell
Set-Location backend
..\.venv\Scripts\celery.exe -A config beat --loglevel=INFO
```

On macOS or Linux:

```bash
cd backend
../.venv/bin/celery -A config worker --loglevel=INFO
```

Then, in a separate terminal:

```bash
cd backend
../.venv/bin/celery -A config beat --loglevel=INFO
```

The worker and scheduler must run as separately supervised processes outside
local development. Running multiple schedulers for the same environment can
enqueue duplicate cleanup tasks, so deploy exactly one scheduler instance.

## Local AI provider adapter

The committed local settings select a deterministic fake provider class. Start
PostgreSQL, Redis, Django, Celery, and React with the commands in this document,
then open an opportunity at Stage 2 and choose **Start AI analysis**. Keep the
Celery terminal open: the browser only submits and polls the persistent run;
closing or refreshing React does not stop worker execution.

Provider configuration belongs in the root `.env` and is read only by Django
and Celery. Never add provider credentials to `VITE_*` values or frontend
source. To develop a future production adapter:

1. Implement the existing server-side provider interface in a backend module.
2. Return the required structured schema and token usage without logging raw
   credentials or unsafe provider errors.
3. Set `AI_ANALYSIS_PROVIDER_CLASS` to that class's dotted import path.
4. Set the approved model, prompt/schema versions, timeout, run limit, and
   cost settings.
5. Put credentials in the deployment secret manager using provider-specific
   server-only variables.
6. Validate cancellation, timeouts, retries, malformed output, tenant
   isolation, cost limits, and the exact verification notice in staging.

The provider class setting is executable server configuration. Allow only
reviewed backend classes; never accept it from a browser request or customer
input.

## Frontend setup and run

In a second terminal at the repository root:

### Windows PowerShell

```powershell
npm.cmd ci
npm.cmd run dev
```

Using `npm.cmd` avoids the common PowerShell execution-policy error raised by
`npm.ps1`.

### macOS or Linux

```bash
npm ci
npm run dev
```

Open `http://localhost:5173`. Requests beginning with `/api` are proxied to
`VITE_API_PROXY_TARGET`, which defaults to `http://127.0.0.1:8000`.

## Tests and verification

### Backend tests

The test settings intentionally use an isolated in-memory SQLite database.
They do not read or modify the development PostgreSQL database. They also use
Celery's in-memory broker and result backend with eager execution, so automated
tests do not require Redis or a running worker. AI-analysis tests use the
deterministic fake provider and never require external provider credentials.

PostgreSQL integration validation is a required release gate before production
launch. The approval migrations, legacy-opportunity reset, row-lock behavior,
and concurrent submission/decision/advancement paths must be exercised against
the supported PostgreSQL version in a disposable staging database. Passing the
SQLite test suite does not satisfy this production launch requirement.

Windows:

```powershell
.\.venv\Scripts\python.exe backend\manage.py test --settings=config.settings.test
```

macOS or Linux:

```bash
python backend/manage.py test --settings=config.settings.test
```

### Frontend browser tests

The frontend test runner builds the production client, starts an isolated Vite
preview at `http://127.0.0.1:5174`, runs Playwright, and stops the exact preview
process it created. The browser scenarios mock the documented `/api` contract,
so they do not require PostgreSQL or a running Django process. Backend tests
separately verify the real API, CSRF enforcement, permissions, persistence
rules, and two-workspace isolation.

Windows:

```powershell
npm.cmd run test:frontend
```

`npm.cmd test` is the equivalent top-level test alias.

macOS or Linux:

```bash
npm run test:frontend
```

### Production frontend build

Windows:

```powershell
npm.cmd run build
npm.cmd run preview
```

macOS or Linux:

```bash
npm run build
npm run preview
```

`vite preview` validates the compiled frontend locally. It is not a production
web server.

## Environment reference

| Variable | Local purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django signing secret; must be unique outside tests |
| `DJANGO_DEBUG` | Enables development diagnostics; must be `false` in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated Django host allowlist |
| `DATABASE_URL` | Django PostgreSQL connection URL |
| `POSTGRES_DB` | Database created by the Compose PostgreSQL service |
| `POSTGRES_USER` | Login created by the Compose PostgreSQL service |
| `POSTGRES_PASSWORD` | Required password for the Compose PostgreSQL service |
| `POSTGRES_PORT` | Host port mapped to PostgreSQL |
| `FRONTEND_URL` | Canonical frontend origin used by backend browser policies |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted browser origins |
| `SESSION_COOKIE_SECURE` | HTTPS-only session cookie toggle |
| `CSRF_COOKIE_SECURE` | HTTPS-only CSRF cookie toggle |
| `EMAIL_BACKEND` | Console email backend for development |
| `DEFAULT_FROM_EMAIL` | Sender displayed on generated application email |
| `EMAIL_VERIFICATION_MAX_AGE_SECONDS` | Email-verification token lifetime |
| `PASSWORD_RESET_MAX_AGE_SECONDS` | Password-reset token lifetime |
| `REDIS_PORT` | Host port mapped to the local Redis container |
| `CELERY_BROKER_URL` | Redis-compatible broker URL used to enqueue jobs |
| `CELERY_RESULT_BACKEND` | Redis-compatible backend for short-lived Celery task results |
| `CELERY_TASK_DEFAULT_QUEUE` | Queue name shared by Django and workers |
| `CELERY_RESULT_EXPIRES_SECONDS` | Celery result-backend retention period |
| `CELERY_TASK_SOFT_TIME_LIMIT_SECONDS` | Cooperative worker time limit |
| `CELERY_TASK_TIME_LIMIT_SECONDS` | Hard worker time limit; must exceed the soft limit |
| `BACKGROUND_JOB_MAX_ATTEMPTS` | Maximum attempts including the initial attempt |
| `BACKGROUND_JOB_RETRY_BACKOFF_SECONDS` | Initial retry delay for retryable failures |
| `BACKGROUND_JOB_RETRY_BACKOFF_MAX_SECONDS` | Maximum retry delay |
| `BACKGROUND_JOB_RETENTION_DAYS` | Database retention period for terminal job records |
| `BACKGROUND_JOB_CLEANUP_BATCH_SIZE` | Maximum expired job rows removed by one cleanup run |
| `BACKGROUND_JOB_HEALTH_TIMEOUT_SECONDS` | Worker health probe timeout |
| `AI_ANALYSIS_PROVIDER_CLASS` | Dotted path to the reviewed server-side provider adapter |
| `AI_ANALYSIS_MODEL_NAME` | Model identifier recorded with each analysis version |
| `AI_ANALYSIS_PROMPT_VERSION` | Prompt version recorded for audit and reproducibility |
| `AI_ANALYSIS_SCHEMA_VERSION` | Structured-result schema version |
| `AI_ANALYSIS_TIMEOUT_SECONDS` | Maximum provider-call duration |
| `AI_ANALYSIS_MONTHLY_RUN_LIMIT` | Per-organization monthly run ceiling |
| `AI_ANALYSIS_MONTHLY_ESTIMATED_COST_LIMIT_USD` | Per-organization monthly estimated-cost ceiling |
| `AI_ANALYSIS_ESTIMATED_COST_PER_RUN_USD` | Fixed estimated cost added per run |
| `AI_ANALYSIS_INPUT_COST_PER_MILLION_TOKENS_USD` | Input-token estimate rate |
| `AI_ANALYSIS_OUTPUT_COST_PER_MILLION_TOKENS_USD` | Output-token estimate rate |
| `AI_ANALYSIS_MAX_SNAPSHOT_BYTES` | Maximum serialized parcel snapshot size |
| `VITE_API_PROXY_TARGET` | Django target for the Vite development proxy |

Local HTTP requires both cookie-secure flags to be `false`. Production must use
HTTPS and set both to `true`. Production must also use a restricted host list,
an approved frontend origin, a managed secret, a managed database, and an
approved email provider.

## Email in Phase 1

Development uses Django's console email backend. Verification and password
reset messages are printed to the Django terminal; no external email is sent.
SMTP or transactional-email credentials are intentionally absent from the
template. Provider-specific variables will be introduced only after the client
selects and provisions an email service.

## Common problems

### Django cannot connect to PostgreSQL

- Confirm `docker compose ps` shows a healthy database.
- Confirm `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD` correspond to
  `DATABASE_URL`.
- Confirm the URL password is URL-encoded when it contains reserved characters.
- Confirm another PostgreSQL instance is not already using `POSTGRES_PORT`.

### The frontend receives a proxy error for `/api`

- Start Django on `127.0.0.1:8000`.
- Confirm `VITE_API_PROXY_TARGET` points to that address.
- Restart Vite after changing `.env`.

### PowerShell blocks npm

Use `npm.cmd` as shown above instead of changing the machine-wide execution
policy.

### Backend tests pass while normal Django startup fails

Tests use isolated SQLite settings. Normal development settings require a
reachable PostgreSQL server and valid `DATABASE_URL`; passing tests alone does
not verify PostgreSQL connectivity.

### Jobs stay queued or the worker health check is unavailable

- Confirm `docker compose ps` shows Redis as healthy.
- Confirm the Django and Celery processes use the same broker URL.
- Confirm the Celery worker was started from `backend/` with `-A config`.
- On Windows, confirm the worker uses `--pool=solo`.
- Review `docker compose logs redis` and the Celery worker output.
- Restart Django, the worker, and the scheduler after changing queue settings.

### Analysis remains queued or does not show a result

- Confirm the worker is running and consuming `CELERY_TASK_DEFAULT_QUEUE`.
- Confirm Django and the worker use the same database, broker, and analysis
  settings.
- Review the saved analysis's safe error code and message in the application;
  do not expose raw provider responses to a customer.
- Confirm the configured provider class is importable by the worker.
- With the local fake provider, confirm the configured model, prompt version,
  schema version, limits, and costs match `.env.example`.
- Restart Django and Celery after changing server-side provider settings.

## Security notes

- `.env` and all `.env.*` files except `.env.example` are ignored by Git.
- Never put API keys, Stripe keys, AI-provider keys, passwords, or private
  tokens in frontend code.
- Do not use the development secret, console email backend, HTTP cookie
  settings, Vite server, or Django `runserver` in production.
- Use different credentials and isolated databases for development, staging,
  and production.
- Do not expose Redis directly to the public internet. Production broker and
  result-backend traffic must be authenticated, encrypted, and network
  restricted.
- Production AI and payment-provider calls must originate from authenticated
  server-side code, never directly from the browser.
- Do not send parcel data to a production AI provider until the client has
  approved the provider's data handling, retention, licensing, and geographic
  processing terms.
