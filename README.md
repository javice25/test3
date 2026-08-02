# BuildSight AI

Private client-review staging preparation and the intentionally manual Render
deployment procedure are documented in [`STAGING.md`](STAGING.md).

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

This branch contains Paid Beta foundation work through Step 9. It combines the
existing React/Vite interface with Django REST Framework, PostgreSQL,
approval-gated financial scenarios, a persistent Celery job queue, and
versioned server-side parcel analysis, private opportunity documents, and
organization-scoped collaboration, reporting, and private exports.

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
- Private opportunity document uploads with immutable replacements, malware
  scan states, clean-only downloads, lineage archive, and Viewer read access
- Organization-timezone task due dates, assignees, priorities, statuses, and
  persistent Upcoming and Overdue views
- Opportunity and task discussion threads with author-only comment editing
- Persistent recipient-only in-app notifications, unread counts, and read
  state
- Tenant-isolated dashboard totals, workflow and status groupings, approval
  and overdue-task queues, AI allowance usage, and recent opportunity activity
- Server-side opportunity search, filtering, deterministic sorting, and
  12-record page-number pagination with browser URL persistence
- Persistent, tenant-isolated opportunity CSV exports that freeze the active
  Step 8 search, filters, and ordering when requested
- Background-generated Opportunity Summary, AI Analysis, Acquisition Summary,
  Approved Financial Scenario, and Project Status PDF reports
- Explicit Owner approval before completed exports become visible to Viewers,
  private authorized downloads, bounded retries, and expiring local artifacts
- Append-only organization audit events
- PostgreSQL configuration for normal development settings
- Isolated in-memory SQLite settings for automated backend tests
- Local console email configuration
- Vite development proxy from `/api` to Django
- Environment template with no real credentials
- Development PostgreSQL and Redis services in `compose.yaml`

Not included or production-ready:

- Authoritative external parcel, zoning, entitlement, utility, environmental,
  market, financial, title, legal, or regulatory data
- The full planned production role matrix or custom roles
- Stripe Checkout, subscriptions, invoicing, tax, or webhook processing
- Production object storage for documents or exports, a production
  malware-scanning provider, reviewed storage lifecycle rules, or managed
  encryption-key integration
- Production implementations for email and malware-scan job types
- Production email delivery
- Real-time WebSocket, browser-push, SMS, or mobile-app notifications
- GIS/PostGIS behavior
- External parcel, zoning, market, CRM, accounting, construction, or property
  management integrations
- Production infrastructure, TLS, CDN, WAF, secret management, monitoring,
  backups, or disaster recovery

Normal Analyze with AI runs use the server-side OpenAI Responses API adapter.
They require a client-owned OpenAI API account and a configured model. The
deterministic provider exists only under automated test settings and cannot be
selected by normal Django settings.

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

Step 5 connected the AI job type to the versioned analysis service. The normal
runtime now uses the production OpenAI adapter, while automated tests retain a
test-only deterministic provider. Step 6 connects malware-scan jobs to private document versions
and a deterministic development scanner. Step 9 connects export-owned PDF jobs
and adds a dedicated CSV export job type. The generic jobs API rejects direct
PDF and CSV creation; reports must be requested through `/api/exports/`.
Internal generic PDF jobs retain their side-effect-free compatibility behavior,
and generic transactional-email jobs remain placeholders. Do not treat a
placeholder completion as evidence that an email or report was delivered.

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

The production adapter uses the official OpenAI Python SDK, the Responses API,
strict structured output, and provider-reported input/output token usage. The
model remains explicit environment configuration so it can be changed only
through reviewed server deployment configuration. A paid client-owned OpenAI
account, server-only API key, pricing limits, data-retention terms, and privacy
review remain operational prerequisites.

Before production launch, live PostgreSQL, Redis, Celery worker and scheduler,
concurrency behavior, and the selected real-provider integration must be
validated together in staging.

## Paid Beta Step 6 status

Step 6 adds organization-isolated documents to every saved opportunity. Owners
and Team Members can upload PDF, DOCX, XLSX, CSV, JPG, JPEG, and PNG files up to 25
MB. The browser sends multipart data only to Django. Django validates the
reported type, extension, size, and file signature before writing a private
quarantine object and enqueueing a persistent malware-scan job.

Document states are pending, scanning, clean, infected, and failed. They remain
visible after closing the document panel, refreshing, signing out, or closing
React because every version and job is stored on the server. Download fails
closed unless the saved version is clean. Downloads stream through the
authenticated Django endpoint with private no-store headers; the API never
returns a storage path, storage key, presigned token, or public object URL.

Replacing a document creates a new immutable version in the same
`document_group_id` lineage. Prior files and rows remain historical; the
replacement never overwrites them. Archiving requires explicit confirmation
and archives the entire lineage without deleting its rows or private objects.
Archived or historical clean versions remain available through protected
download, while replacement and archive actions apply only to the current,
unarchived version. Viewers can inspect history and download clean versions
but cannot upload, replace, or archive.

Local development uses private filesystem storage and a deterministic fake
scanner. The fake scanner has no external side effects and is not an antivirus
product. A client-selected production scanner and production object-storage
adapter are still required before launch.

## Paid Beta Step 7 status

Step 7 adds persistent, organization-isolated collaboration to saved
opportunities. Owners and Team Members can create and update tasks, assign an
active workspace membership, select a priority and status, associate a task
with one of the opportunity's nine stages, and enter a due date in the
organization's saved IANA timezone. Django stores due dates in UTC and returns
both the workspace timezone and localized representation. The React drawer
provides Open, Mine, Upcoming, Overdue, and All views. Viewers can inspect
tasks but cannot change them.

Owners and Team Members can add plain-text comments to either an opportunity
or one task. Only the original author can edit a comment. Tasks and comments
cannot be deleted through customer controls; blocked deletion attempts return
a conflict response and are audited so the collaboration history remains
durable.

Recipient-only in-app notifications cover task assignment and due reminders,
comment email-address mentions, approval requests/results, AI completion or
failure, and document-scan results. Each notification has persistent read
state and a dedupe key. Users can read and mark only their own notifications,
including Viewers. The header bell polls the unread count; Step 7 does not add
WebSockets, browser push, SMS, or a mobile application.

Celery Beat periodically evaluates open task due dates for due-soon, due, and
limited overdue reminders. Local notification-email jobs use the deterministic
fake adapter and record a simulated result without contacting an email
provider. No real notification email is sent. A production email provider,
credentials, delivery adapter, suppression/bounce handling, and operating
policy still require client selection and staging validation.

New workspaces save the browser-detected IANA timezone during onboarding.
Organizations migrated from earlier steps default to `UTC`. Until a dedicated
workspace-settings screen is added, an Owner can change the timezone with
`PATCH /api/organizations/` and a body such as
`{"timezone_name": "America/New_York"}`.

## Paid Beta Step 8 status

Step 8 replaces client-side opportunity filtering with tenant-isolated Django
queries. `GET /api/dashboard/` returns organization-scoped summary values,
exactly nine workflow-stage buckets, status buckets, pending approvals,
overdue tasks, current-month AI usage, and recent opportunity activity.
Asking-price, approved project-cost, and approved projected-profit totals are
calculated on the backend with decimal values. Archived opportunities are
excluded from the default dashboard. Approved financial totals include only a
selected approved scenario backed by the latest effective Finance Project
approval whose saved material snapshot still matches current opportunity,
parcel, stage, and scenario data.

The AI cards use the same server-side allowance period returned by the
AI-usage service, including its explicit `period_start` and `period_end`
timestamps. Recent activity identifies the related opportunity and contains
audit events that either target an opportunity directly or carry an explicit
`opportunity_id`; the Step 8 migration derives that link for existing supported
opportunity resources. Unrelated workspace events are not included.

`GET /api/opportunities/search/` provides case-insensitive search across
opportunity, parcel, address, APN, jurisdiction, and assigned-member fields.
It validates workflow, status, strategy, location, member, approval, date,
archive, and ordering filters. Results use a fixed 12-record page size and add
the opportunity UUID as the final ordering key so tied values remain stable
across pages. Archived opportunities are returned only when the archive filter
explicitly requests archived or all records.

The React dashboard stores search, filter, sort, and page selections in the
browser URL. Refresh and browser back or forward navigation restore those
selections. Dashboard totals always come from Django; React formats the
returned fixed-point decimal strings but does not recalculate authoritative
financial values.

Page-number pagination is deterministic for an unchanged result set. It is not
a persisted query snapshot: concurrent inserts or edits that change ordering
between separate page requests can move a record across a page boundary. A
snapshot or cursor design is deferred until the Paid Beta requires that
cross-request concurrency guarantee. PostgreSQL trigram or full-text indexes
for larger search volumes are also deferred pending measured staging data.

## Paid Beta Step 9 status

Step 9 adds persistent, organization-isolated exports. Owners and Team Members
can request an Opportunity CSV for the current Step 8 search or one of five
opportunity PDF reports: Opportunity Summary, AI Analysis, Acquisition
Summary, Approved Financial Scenario, or Project Status. Viewer accounts
cannot create, retry, cancel, or approve exports. A Viewer can list and
download only a completed, unexpired export that an Owner explicitly approved.

An Opportunity CSV freezes the validated search, filters, ordering, columns,
and matching rows when it is requested. It covers all matching results rather
than only the visible 12-record browser page. Unsupported filter keys are
rejected, archived records follow the explicit Step 8 archive filter, and
user-entered spreadsheet formula prefixes are neutralized. Paid Beta exports
are limited to the configured row, snapshot, and generated-file limits.

Both CSV and PDF work use the persistent Celery job system. Each request has an
organization-scoped idempotency key, immutable input snapshot, report version,
safe lifecycle state, attempt count, and private artifact metadata. Failed,
cancelled, or expired exports can be retried as a new linked export. Bounded
automatic retries handle temporary private-storage failures; unsafe or invalid
snapshots fail without exposing an exception, storage key, or local path.

PDFs are rendered server-side with the pinned ReportLab library and never make
browser or external-provider requests. Reports identify projected values,
current Owner-approved projected values, and realized values separately.
BuildSight AI does not yet store realized project-cost or profit values, so
reports and CSV files state that those values are not recorded instead of
inferring them. AI reports retain the independent-verification warning, and
financial reports treat an approval as current only when the selected approved
scenario and effective Finance approval still match the saved material digest.

Generated files use the provider-neutral private-storage interface. Local
development writes random organization-scoped keys beneath the ignored
`.private-export-storage/` directory. Downloads stream through authenticated
Django access with integrity verification and private no-store headers; API
responses never include a storage key or local path. Celery Beat expires
artifacts in bounded daily batches after the configured retention period while
preserving the export record and audit history.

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
  |                           |
  | version metadata          v
  |                      Celery worker
  |                           |
  +---------------------------+----------------------+----------------------+
                              |                      |                      |
                              | analysis adapter     | document scan adapter| export renderer
                              v                      v                      v
                     OpenAI Responses API    deterministic fake scanner   ReportLab
                              |                      |                      |
                              v                      v                      v
                        validated result      private document storage  private export storage
                                             (development only)        (development only)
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
| `GET`, `POST` | `/api/tasks/` | Filter workspace tasks or create an opportunity task |
| `GET`, `PUT`, `PATCH`, `DELETE` | `/api/tasks/{id}/` | Read or update one task; customer deletion is always blocked and audited |
| `GET`, `POST` | `/api/comments/` | List one opportunity/task thread or add a plain-text comment |
| `GET`, `PUT`, `PATCH`, `DELETE` | `/api/comments/{id}/` | Read or author-edit one comment; customer deletion is always blocked and audited |
| `GET` | `/api/notifications/` | List only the caller's persistent notifications |
| `GET` | `/api/notifications/{id}/` | Read one caller-owned notification |
| `POST` | `/api/notifications/{id}/read/` | Mark one caller-owned notification read |
| `POST` | `/api/notifications/mark-all-read/` | Mark all of the caller's notifications read |
| `GET` | `/api/notifications/unread-count/` | Return the caller's unread notification count |
| `GET`, `POST` | `/api/documents/` | List document versions or upload an opportunity/stage file |
| `GET` | `/api/documents/{id}/` | Read one persistent document and scan-job state |
| `POST` | `/api/documents/{id}/replace/` | Add an immutable replacement version using a file-only multipart body |
| `POST` | `/api/documents/{id}/archive/` | Archive the complete document lineage without deleting versions |
| `GET` | `/api/documents/{id}/download/` | Stream one clean version through the authenticated backend |
| `GET`, `POST` | `/api/exports/` | List authorized export records or request an idempotent CSV/PDF export |
| `GET` | `/api/exports/{id}/` | Read one authorized export and its persistent job state |
| `POST` | `/api/exports/{id}/retry/` | Create a linked retry for a failed, cancelled, or expired export |
| `POST` | `/api/exports/{id}/cancel/` | Safely cancel queued or running export work |
| `POST` | `/api/exports/{id}/approve/` | Owner-approve a completed export for Viewer access |
| `GET` | `/api/exports/{id}/download/` | Stream an authorized, completed, unexpired export through Django |

The Owner manages workspace/team settings and all opportunities. Team Members
can create, edit, archive, and advance opportunities. Owners and Team Members
can create and cancel background jobs. Viewers can read workspace jobs but
cannot create or cancel them. Owners and Team Members can start, retry, and
cancel analysis runs; Viewers have read-only analysis access. These rules are
enforced by the API, and organization-scoped querysets prevent callers from
selecting another workspace's records by ID. Owners and Team Members can
upload, replace, and archive documents. Viewers have read-only document
history and can download only versions the server has marked clean. Owners and
Team Members can create and update tasks and comments; Viewers can inspect
them. A comment can be edited only by its original author. Every role can read
and mark only notifications addressed to its own user account. Owners and Team
Members can create, retry, cancel, and download workspace exports. Only the
Owner can approve an export, and Viewers can see or download only approved,
completed, unexpired exports.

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

## Celery worker and scheduler

Start these only after PostgreSQL and Redis are healthy and Django migrations
have been applied. Keep Django, the worker, the scheduler, and React in
separate terminals.

On Windows PowerShell, run Celery from the backend directory and use its
single-process pool:

```powershell
Set-Location backend
..\.venv\Scripts\celery.exe -A config worker --loglevel=INFO --pool=solo
```

In another PowerShell terminal, start the scheduler that processes task due
reminders, removes expired terminal job records and private export artifacts in
bounded batches, and cleans expired Celery result payloads:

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

Normal development, staging, and production settings select
`core.ai.openai_provider.OpenAIResponsesProvider`. Start PostgreSQL, Redis,
Django, Celery, and React with the commands in this document, then open an
opportunity at Stage 2 and choose **Start AI analysis**. Keep the Celery
terminal open: the browser only submits and polls the persistent run; closing
or refreshing React does not stop worker execution.

Provider configuration belongs in the root `.env` and is read only by Django
and Celery. Set `OPENAI_API_KEY` to a client-owned server API key. Set
`OPENAI_PROJECT_ID` and `OPENAI_ORGANIZATION_ID` only when the account requires
explicit scoping. Never add provider credentials to `VITE_*` values or
frontend source.

The configured model is sent to the Responses API without an adapter default.
The request uses the versioned BuildSight prompt, the frozen opportunity and
parcel snapshot, `store=False`, and strict JSON Schema output. The adapter
retains only the validated result and provider-reported token counts. Provider
exceptions, raw prompts, raw responses, and credentials are not persisted or
returned.

Normal settings fail closed when the provider, model, or API key is missing,
when the provider is not the approved production adapter, or when the prompt
or schema version is unsupported. The deterministic provider lives under
`core.tests` and is enabled only by `config.settings.test`.

## Local private document storage and scanner

The default document storage adapter writes beneath
`.private-document-storage/` at the repository root. Django resolves this
location against `PROJECT_ROOT`, so Django and Celery use the same directory
even when started from different working directories. The directory is ignored
by Git. The adapter requests directory mode `0700` and file mode `0600` where
the operating system supports those permissions.

This directory must remain private:

- Never mount it through Django static/media serving, Vite, a public web
  server, a synchronized public folder, or a CDN.
- Do not email or expose its generated object names.
- Do not inspect or modify files there while an upload or replacement is being
  scanned.
- Treat clearing the directory as destructive: database versions would remain
  while their corresponding private objects became unavailable.

The local deterministic scanner records provider `deterministic_fake` and
version `1`. It marks an otherwise valid file infected when the file contains
the configured `DOCUMENT_FAKE_SCANNER_INFECTED_MARKER`; the committed
development marker is `BUILDSIGHT_TEST_MALWARE`. All other valid fixtures are
marked clean. This behavior exists only to exercise quarantine, failure,
download blocking, audit, and user-interface paths. It does not detect real
malware and must never be selected in production.

Manual local review:

1. Start PostgreSQL, Redis, Django, Celery, and React using the commands in this
   document.
2. Sign in, open an opportunity and select **Documents** in its header.
3. Upload one supported file without the marker. Confirm pending/scanning state
   survives a browser refresh, then confirm a clean-only download appears.
4. Replace it with another supported file. Expand **Version history** and
   confirm both immutable versions remain.
5. Select **Archive**, cancel once, then confirm. Confirm replacement remains
   disabled while clean historical downloads remain protected.
6. Create an otherwise valid CSV containing
   `BUILDSIGHT_TEST_MALWARE`, upload it, and confirm the infected state blocks
   every download.
7. Sign out and back in. Confirm saved versions and states reload from Django.
8. Repeat as a Viewer and confirm upload, replacement, and archive controls are
   absent.

Celery must be running for pending documents to leave the queue. Django and the
worker must use the same database, broker, document adapter settings, and
private storage root.

The `DOCUMENT_S3_*` variables reserve a credential-free configuration
foundation for a future private object-storage adapter. They do not implement
S3 storage, create a bucket, grant access, encrypt objects, or generate signed
URLs. A production adapter must be implemented and reviewed after the client
selects a provider. Credentials must live in the deployment secret manager,
never `.env.example`, `VITE_*`, frontend source, document metadata, or API
responses.

Document staging limitations and release gates:

- This workstation cannot validate live PostgreSQL/Redis/Celery concurrency,
  cross-process private-storage permissions, or worker recovery.
- The local adapter is not shared durable storage and is unsuitable for
  horizontally scaled web and worker processes.
- No production object-storage adapter, private bucket policy, KMS policy,
  retention/lifecycle policy, versioned backup, restore drill, or disaster
  recovery procedure has been implemented.
- No production malware vendor, licensing, credentials, signature-update
  process, outage policy, quarantine-retention policy, or false-positive
  review process has been selected.
- Staging must verify simultaneous replacements, archive/scan races, worker
  retries, large-file memory behavior, interrupted uploads/downloads, safe
  content headers, tenant isolation, audit completeness, and backup/restore
  before customer files are accepted.

## Local reports and private export storage

The default export adapter writes generated CSV and PDF artifacts beneath
`.private-export-storage/` at the repository root. The directory is ignored by
Git and uses the same private path validation and restrictive local file modes
as document storage. Django and Celery must use the same database, broker,
export settings, and absolute storage root.

Keep this directory private. Do not mount it as static/media content, expose it
through Vite or a web server, return its generated keys, or remove artifacts
manually. Customer downloads must continue through `/api/exports/{id}/download/`
so Django rechecks workspace membership, Viewer approval, lifecycle state,
expiry, stored size, and SHA-256 checksum on every request.

The local report path has no third-party account or credentials. ReportLab
renders PDFs inside the Celery worker, and the local storage adapter writes the
result to disk. Start Django, Redis, a Celery worker, Celery Beat, and React
before testing exports. Closing or refreshing React does not interrupt an
export because both its job and export record are persisted by Django.

Completed artifacts expire after `EXPORT_RETENTION_DAYS`, which defaults to 30
days. Celery Beat runs `core.cleanup_expired_exports` daily in bounded batches,
removes the artifact, marks the record expired, and preserves its metadata and
audit history. An expired, failed, or cancelled export can be retried with a
new idempotency key; the retry is a new record linked to its source.

`EXPORT_S3_*` values are reserved configuration only. They do not implement
cloud storage, create a bucket, configure encryption or retention, or grant
access. A reviewed production adapter must use private object storage and
deployment-managed identity or secrets.

Export staging limitations and release gates:

- The local filesystem adapter is not shared durable storage and is unsuitable
  for horizontally scaled Django and Celery processes.
- The client must select the production object-storage provider, bucket region,
  encryption/key policy, artifact-retention period, backup/restore policy, and
  approved corporate report branding before launch.
- Paid Beta reports contain only data already stored by BuildSight AI. Realized
  financials, signed acquisition terms, authoritative zoning/title data, and
  external market verification remain unavailable until separately modeled or
  integrated.
- Staging must validate live PostgreSQL, Redis, Celery worker/Beat concurrency,
  cancellation and retry races, ReportLab fonts and multipage rendering,
  private cloud storage, large-result memory behavior, integrity failures,
  expiry cleanup, tenant isolation, and backup/restore.
- Export history is intentionally preserved but its API list is not yet
  paginated. Add a cursor/page contract and frontend history navigation before
  production-scale retention creates large organization histories.
- Production object cleanup needs idempotent deletion plus reconciliation or a
  durable outbox so a storage deletion and database/audit transition can recover
  safely if either side fails.
- Legal, tax, accounting, accessibility, retention, and customer-disclosure
  review remain client launch decisions; generated reports are not a substitute
  for professional approval.

## Manual Step 7 collaboration review

1. Start PostgreSQL, Redis, Django, the Celery worker, Celery Beat, and React
   using the commands above.
2. Sign in as an Owner, open an opportunity, select **Collaboration**, and
   create a task with an active assignee, stage, priority, and local due time.
   Confirm the drawer names the workspace timezone and the saved time displays
   correctly.
3. Edit, complete, reopen, and filter the task. Refresh the browser and sign
   out/in; confirm the task and its state remain.
4. Create one opportunity comment and one task-thread comment. Confirm the
   author can edit each, another Team Member cannot edit them, and neither a
   task nor comment offers a customer delete control.
5. Sign in as a Viewer. Confirm tasks and comments are visible while create,
   edit, assignment, completion, and comment-composer controls are absent.
6. Assign a task to another active member, then sign in as that member.
   Confirm the bell shows a persistent assignment notification and that
   marking one or all notifications read survives refresh.
7. Create a nonterminal task due within 24 hours. For a shorter local review,
   set `TASK_REMINDER_INTERVAL_SECONDS=60` in the private `.env` and restart
   Celery Beat. Confirm the worker creates one deduplicated due-soon
   notification and does not duplicate it on the next scheduler pass.
8. With `NOTIFICATION_EMAIL_ENABLED=true`, inspect the related transactional
   email job in Django admin. Confirm it reaches a simulated terminal state
   through `DeterministicFakeEmailAdapter` and that no real email is delivered.

## Manual Step 8 dashboard and search review

1. Start Django and React, sign in, and confirm the dashboard shows nine stage
   buckets, status counts, asking-price pipeline, approved financial totals,
   pending approvals, overdue tasks, AI usage, and recent activity.
2. Compare the approved totals with selected Finance Project scenarios.
   Confirm draft, rejected, stale, unselected, and archived values are absent.
3. Search separately by opportunity name and code, parcel name, address, APN,
   city, county, and assigned-member name or email.
4. Combine stage, status, strategy, state, county, owner, assigned-member,
   approval, created-date, target-date, and archive filters. Confirm changing a
   search or filter returns to page 1.
5. Exercise every sort option and move through at least three pages. Confirm
   tied records do not repeat or disappear while the result set is unchanged.
6. Refresh on a filtered page, then use browser Back and Forward. Confirm the
   URL, controls, sort, page, and results remain synchronized.
7. Select archived records explicitly, open one, and confirm it is review-only.
   Repeat the dashboard and search review as a Viewer.
8. Repeat at desktop, tablet, and mobile widths using only the keyboard for the
   search, filters, clear action, pagination, and opportunity opening.

## Manual Step 9 reports and exports review

1. Start PostgreSQL, Redis, Django, a Celery worker, Celery Beat, and React.
   Sign in as an Owner and open **Reports & exports**.
2. Apply several Step 8 search filters and ordering choices, request an
   Opportunity CSV, and refresh while it runs. Download it after completion and
   confirm its rows and order match all filtered results, not only the current
   page.
3. Open one opportunity and request each of the five PDF types. Confirm queued,
   running, completed, safe-error, and retry states remain understandable at
   desktop, tablet, and mobile widths.
4. Review the PDFs for opportunity identity, as-of timestamp, value-basis
   labels, AI verification notice, and the explicit statement that realized
   values are not recorded. Confirm the Approved Financial Scenario report is
   blocked unless the selected scenario has a current effective Finance
   approval.
5. Sign in as a Team Member. Confirm export creation, retry, cancellation, and
   download work, while approval remains unavailable.
6. As the Owner, approve one completed export. Sign in as a Viewer and confirm
   only that approved, completed, unexpired export appears and downloads.
   Confirm unapproved, pending, failed, cancelled, and expired records remain
   inaccessible.
7. Sign in to a second workspace and confirm the first workspace's export IDs,
   names, statuses, counts, files, and job details cannot be read or changed.
8. Inspect audit history for creation, completion, approval, download, retry,
   failure, cancellation, expiry, and blocked-access events. Confirm no storage
   key or local path appears in the browser or API response.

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
deterministic fake provider, and document tests use temporary private storage
with the deterministic fake scanner. Collaboration tests exercise timezone
validation, tenant isolation, roles, task/comment immutability, notification
deduplication, due reminders, and simulated email jobs. Export tests use
temporary private storage and the local in-process PDF renderer while checking
search parity, approval visibility, lifecycle safety, integrity, and tenant
isolation. They never require external provider, email, or object-storage
credentials and do not modify the normal local storage roots.

PostgreSQL integration validation is a required release gate before production
launch. The approval migrations, legacy-opportunity reset, row-lock behavior,
and concurrent submission/decision/advancement paths must be exercised against
the supported PostgreSQL version in a disposable staging database. Passing the
SQLite test suite does not satisfy this production launch requirement. Live
Redis/Celery concurrency, ReportLab rendering, private object storage,
retention cleanup, and download behavior must also be validated together in
staging.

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
The browser document scenarios mock Django's multipart, scan-state, version,
archive, and protected-download contract; they do not run a real malware
engine. Collaboration scenarios mock persistent tasks, opportunity/task
comments, recipient-only notifications, refresh behavior, keyboard focus, and
mobile/tablet layouts; backend tests independently enforce the real
organization and recipient boundaries.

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
| `NOTIFICATION_EMAIL_ENABLED` | Enables server-side notification-email jobs; the local adapter only simulates delivery |
| `NOTIFICATION_EMAIL_ADAPTER_CLASS` | Dotted path to the reviewed server-side notification-email adapter |
| `TASK_REMINDER_INTERVAL_SECONDS` | Celery Beat interval for evaluating due-soon, due, and overdue task reminders |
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
| `OPENAI_API_KEY` | Required client-owned server-side OpenAI API key |
| `OPENAI_PROJECT_ID` | Optional OpenAI project scope for the server client |
| `OPENAI_ORGANIZATION_ID` | Optional OpenAI organization scope for the server client |
| `DOCUMENT_MAX_UPLOAD_BYTES` | Maximum accepted document size; capped at 25 MB |
| `DOCUMENT_STORAGE_ADAPTER_CLASS` | Reviewed server-side private storage adapter |
| `DOCUMENT_LOCAL_STORAGE_ROOT` | Ignored development-only private filesystem root |
| `DOCUMENT_MALWARE_SCANNER_CLASS` | Reviewed server-side malware-scanner adapter |
| `DOCUMENT_FAKE_SCANNER_INFECTED_MARKER` | Non-secret deterministic test marker |
| `DOCUMENT_S3_BUCKET` | Reserved future private object-storage bucket name |
| `DOCUMENT_S3_REGION` | Reserved future object-storage region |
| `DOCUMENT_S3_ENDPOINT_URL` | Reserved future S3-compatible endpoint |
| `DOCUMENT_S3_KEY_PREFIX` | Reserved future private-object key prefix |
| `EXPORT_STORAGE_ADAPTER_CLASS` | Reviewed server-side private export-storage adapter |
| `EXPORT_LOCAL_STORAGE_ROOT` | Ignored development-only private export root |
| `EXPORT_RETENTION_DAYS` | Days a completed export artifact remains downloadable |
| `EXPORT_CLEANUP_BATCH_SIZE` | Maximum expired export artifacts processed by one cleanup run |
| `EXPORT_MAX_CSV_ROWS` | Maximum opportunities frozen into one Paid Beta CSV |
| `EXPORT_MAX_SNAPSHOT_BYTES` | Maximum immutable CSV/PDF request snapshot size |
| `EXPORT_MAX_FILE_BYTES` | Maximum generated CSV or PDF artifact size |
| `EXPORT_REPORT_VERSION` | Report layout and snapshot version saved with each export |
| `EXPORT_S3_BUCKET` | Reserved future private export bucket name |
| `EXPORT_S3_REGION` | Reserved future private export-storage region |
| `EXPORT_S3_ENDPOINT_URL` | Reserved future S3-compatible export endpoint |
| `EXPORT_S3_KEY_PREFIX` | Reserved future private export-object key prefix |
| `VITE_API_PROXY_TARGET` | Django target for the Vite development proxy |

Local HTTP requires both cookie-secure flags to be `false`. Production must use
HTTPS and set both to `true`. Production must also use a restricted host list,
an approved frontend origin, a managed secret, a managed database, and an
approved email provider.

## Email in Phase 1

Development uses Django's console email backend. Verification and password
reset messages are printed to the Django terminal; no external email is sent.
Step 7 notification-email jobs use a separate deterministic adapter that marks
delivery simulated and sends nothing.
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

### Task reminders or notification-email jobs do not run

- Confirm both the Celery worker and exactly one Celery Beat scheduler are
  running with the same database and broker settings as Django.
- Confirm the task has a timezone-aware due date, is not completed/cancelled,
  and has an active assignee or active creator membership.
- Confirm `TASK_REMINDER_INTERVAL_SECONDS` is a positive integer and restart
  Celery Beat after changing it.
- Confirm `NOTIFICATION_EMAIL_ENABLED` is true when testing email jobs. The
  committed adapter records simulated delivery only and never sends email.
- Review the recipient's notification and related safe job state in Django
  admin; never expose raw worker exceptions or email-provider responses.

### Analysis remains queued or does not show a result

- Confirm the worker is running and consuming `CELERY_TASK_DEFAULT_QUEUE`.
- Confirm Django and the worker use the same database, broker, and analysis
  settings.
- Review the saved analysis's safe error code and message in the application;
  do not expose raw provider responses to a customer.
- Confirm the configured provider class is importable by the worker.
- Confirm `OPENAI_API_KEY` is available only to Django and Celery, the
  configured model is enabled for the client account, and prompt/schema
  versions, limits, and pricing match `.env.example`.
- Restart Django and Celery after changing server-side provider settings.

### A document remains pending or cannot be downloaded

- Confirm the Celery worker is running and consuming the same queue Django
  uses.
- Confirm Django and Celery resolve the same
  `DOCUMENT_LOCAL_STORAGE_ROOT` and can read/write it.
- Confirm the database version points to a scan job and review its safe status
  and error code in the application; do not expose a storage key or raw worker
  exception.
- Confirm the selected file extension, reported MIME type, detected signature,
  and size meet the supported-file rules.
- Download is intentionally unavailable for pending, scanning, infected,
  failed, or unknown states. Do not bypass this check by serving the local
  storage directory.
- The deterministic marker is only for local testing. If it appears in an
  otherwise valid fixture, the expected result is infected.
- Restart Django and Celery after changing document adapters, limits, marker,
  or storage-root settings.

### An export remains queued or cannot be downloaded

- Confirm Django, Celery, and Celery Beat use the same database, broker,
  `EXPORT_STORAGE_ADAPTER_CLASS`, and `EXPORT_LOCAL_STORAGE_ROOT`.
- Review the export and related job's safe status, attempt count, and error
  code. Never expose raw worker exceptions, request snapshots, storage keys, or
  local paths.
- A download is intentionally unavailable until generation completes. Viewer
  downloads additionally require explicit Owner approval.
- Completed artifacts stop downloading after their saved expiry. Confirm
  Celery Beat is running the bounded cleanup task and create a linked retry when
  another artifact is needed.
- Restart Django and Celery after changing report version, storage, retention,
  row, snapshot, or file-size settings.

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
- Never expose `.private-document-storage/` through static/media routes or
  return storage locators in API responses. Production document downloads must
  remain authenticated, authorized, private, and clean-only.
- Never expose `.private-export-storage/` through static/media routes or return
  export storage locators or immutable request snapshots in API responses.
  Production downloads must reauthorize the caller and verify the artifact on
  every request.
- Keep CSV formula neutralization enabled, render PDF fields as escaped plain
  text, and do not let report rendering fetch customer-supplied URLs or remote
  resources.
- Replace the deterministic scanner and local filesystem adapter before
  accepting customer documents in production.
- Replace the local export filesystem adapter with reviewed private object
  storage before customer launch.
