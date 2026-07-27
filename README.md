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

This branch begins Phase 1 of the paid SaaS foundation. It adds a Django REST
Framework project and PostgreSQL development configuration alongside the
reconstructed React/Vite demonstration.

## Phase 1 status

Phase 1 establishes development infrastructure and backend foundations. It is
not a production release.

Included in this phase:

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
- Append-only organization audit events
- PostgreSQL configuration for normal development settings
- Isolated in-memory SQLite settings for automated backend tests
- Local console email configuration
- Vite development proxy from `/api` to Django
- Environment template with no real credentials
- Development PostgreSQL service in `compose.yaml`

Not included or production-ready in this phase:

- Live AI analysis or authoritative zoning/market data
- The full planned production role matrix and approval workflows
- Stripe Checkout, subscriptions, invoicing, tax, or webhook processing
- Document storage and production financial-scenario persistence
- Object storage, background workers, or scheduled jobs
- Production email delivery
- GIS/PostGIS behavior
- External parcel, zoning, market, CRM, accounting, construction, or property
  management integrations
- Production infrastructure, TLS, CDN, WAF, secret management, monitoring,
  backups, or disaster recovery

The Analyze with AI stage is a clearly labeled Phase 1 placeholder; it does not
run mock or live analysis. Nothing shown should be treated as zoning,
investment, lending, construction, tax, or legal advice.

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
  |
  | DATABASE_URL
  v
PostgreSQL
```

Default local addresses:

| Service | Address |
| --- | --- |
| Frontend | `http://localhost:5173` |
| Django | `http://127.0.0.1:8000` |
| API | `http://127.0.0.1:8000/api/` |
| PostgreSQL | `127.0.0.1:5432` |

The Vite proxy is for local development only. A production reverse proxy or
hosting platform must route `/api` to the deployed Django service.

## Phase 1 API summary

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

The Owner manages workspace/team settings and all opportunities. Team Members
can create, edit, archive, and advance opportunities. Viewers are read-only.
These rules are enforced by the API, and organization-scoped querysets prevent
callers from selecting another workspace's records by ID.

## Prerequisites

- Git
- Python 3.12 or newer
- Node.js `^20.19.0` or `>=22.12.0` (required by the locked Vite version)
- npm
- Docker Desktop with Docker Compose, or a separately installed PostgreSQL
  server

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

## Start PostgreSQL with Docker

After creating and updating `.env`:

```powershell
docker compose up -d db
docker compose ps
```

The database is ready when the `db` service reports `healthy`.

Useful non-destructive commands:

```powershell
docker compose logs db
docker compose stop db
docker compose start db
docker compose down
```

`docker compose down` preserves the named database volume. Removing that
volume deletes local data and should only be done deliberately.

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
They do not read or modify the development PostgreSQL database.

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

## Security notes

- `.env` and all `.env.*` files except `.env.example` are ignored by Git.
- Never put API keys, Stripe keys, AI-provider keys, passwords, or private
  tokens in frontend code.
- Do not use the development secret, console email backend, HTTP cookie
  settings, Vite server, or Django `runserver` in production.
- Use different credentials and isolated databases for development, staging,
  and production.
- Production AI and payment-provider calls must originate from authenticated
  server-side code, never directly from the browser.
