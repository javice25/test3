# BuildSight private client-review staging

This repository is prepared for a manual Render deployment from
`feature/client-shell-real-stack`. Nothing in this configuration deploys on a
push: `render.yaml` sets automatic deploys to `off`. Applying the Blueprint is
an explicit owner action and creates paid resources.

## Recommended platform and cost

Use Render. The current browser client uses same-origin `/api` requests,
cookie sessions, and CSRF protection, so one Docker web service can run
Gunicorn/Django and serve the compiled React/Vite files through WhiteNoise.
This avoids a second public origin and credentialed CORS. Render also provides
managed HTTPS, private service-to-database networking, logs, health checks,
pre-deploy commands, and first-class worker/Redis options when those are
needed later.

The committed Blueprint selects one Starter web service and one Basic-256mb
PostgreSQL database with 5 GB storage. Render's July 2026 planning example
prices the two compute instances at about **US$13/month**. Flexible PostgreSQL
storage is currently **US$0.30/GB/month**, making this explicit configuration
about **US$14.50/month**, before excess bandwidth or build-pipeline usage:

- https://render.com/articles/how-much-does-cloud-application-hosting-cost-for-small-businesses
- https://render.com/docs/compute-plans
- https://render.com/docs/postgresql-refresh

Render also offers free web and PostgreSQL instances, but the web service
sleeps after 15 minutes of inactivity and a free database expires after 30
days. Those limitations make it a poor client-review default:
https://render.com/docs/free

Always confirm the price displayed by Render before applying the Blueprint.
No resource has been created by this repository preparation.

## Services

Required now for the Cost Control UI review:

1. One public HTTPS Render Docker web service containing React, Django,
   WhiteNoise, and Gunicorn.
2. One new Render PostgreSQL database named `buildsight_staging`, reachable by
   the web service over its internal connection string. Its public IP allow
   list is empty.
3. Render log streaming, `/healthz/` liveness, and `/readyz/` database
   readiness.

Not required now: Redis, a Celery worker, Celery Beat, object storage, an email
sandbox, or OpenAI credentials. Cost Control does not enqueue background work,
and staging settings force AI and email delivery off.

Required later before the complete legacy Opportunity application can be
staged or treated as production-ready:

- authenticated Render Key Value/Redis;
- a separately supervised Celery worker and exactly one Beat scheduler;
- reviewed private object-storage adapters shared by web and workers;
- a production malware scanner;
- a transactional email sandbox/provider;
- an explicitly approved, client-owned AI account and cost controls.

The current local document/export adapters write to ephemeral private
directories. They are deliberately not exposed as static or media files and
are not suitable for a multi-process deployment.

## Safety behavior

`config.settings.staging`:

- never loads the root `.env` file;
- requires a PostgreSQL database whose name contains `staging` and whose host
  is not local or loopback;
- forces `DEBUG=false`, secure cookies, proxy-aware HTTPS redirects, HSTS,
  exact allowed hosts, and HTTPS-only CSRF trusted origins;
- serves the React SPA and static assets from the Docker image;
- forces the Cost Control product mode and denies legacy Opportunity APIs;
- disables Django admin, anonymous registration, password recovery, and
  workspace creation;
- uses Django's dummy email backend and disables notification-email jobs;
- disables AI at configuration, service, and product-access layers and clears
  any injected OpenAI settings;
- adds `X-Robots-Tag: noindex, nofollow, noarchive` and a disallow-all
  `robots.txt` response.

The staging build displays `STAGING REVIEW`, `SYNTHETIC DATA ONLY`, and the
disabled AI/email status. The review user is always active and verified but is
explicitly neither staff nor a superuser, so it cannot access Django admin.

## Environment variables

Render supplies these from the Blueprint or the platform:

- `DJANGO_SETTINGS_MODULE=config.settings.staging`
- `DATABASE_URL` from the new database's private `connectionString`
- `RENDER_EXTERNAL_HOSTNAME`
- `PORT`
- `BUILDSIGHT_STAGING_ALLOW_DATA_COMMANDS=true`
- `WEB_CONCURRENCY=2`

The owner must enter these three `sync: false` values in Render's secret
prompt. Do not put them in Git, chat, build arguments, or a local `.env` file:

- `DJANGO_SECRET_KEY`: a unique random value of at least 50 characters;
- `STAGING_REVIEW_EMAIL`: the single review-account email;
- `STAGING_REVIEW_PASSWORD`: a new review-only password accepted by Django's
  password validators.

For Render's default `onrender.com` address, allowed hosts, CSRF origins, and
`FRONTEND_URL` are derived from `RENDER_EXTERNAL_HOSTNAME`. If a custom domain
is added later, set all three explicitly:

- `DJANGO_ALLOWED_HOSTS`: comma-separated hostnames, without schemes;
- `CSRF_TRUSTED_ORIGINS`: comma-separated `https://` origins;
- `FRONTEND_URL`: the canonical HTTPS origin.

Do not configure `OPENAI_API_KEY`, SMTP credentials, Redis URLs, production
database URLs, local file paths, organization IDs, or user IDs for this review.

## Synthetic data

Every deploy applies migrations through the pre-deploy command. Render's
`initialDeployHook` runs the idempotent `seed_staging_review` management command
only after the first successful deploy, so later client edits do not block or
get reset by routine deployments. Credentials come only from the two
review-account environment variables. The command creates one clearly marked
STAGING/SAMPLE organization and owner, one legal entity, one project, one
phase, several cost codes and assignments, and one draft budget with useful
synthetic amounts. Re-running it manually updates the same labeled records and
does not duplicate them.

If the initial hook fails because a supplied credential does not pass
validation, correct the secret and run this command once from a Render Shell:

```sh
python manage.py seed_staging_review
```

Run the separately guarded cleanup command from a Render Shell if the synthetic
review records need to be removed:

```sh
python manage.py cleanup_staging_review --confirm-staging-sample
```

The cleanup targets only the fixed labeled staging organization and account
and refuses to run outside the guarded staging context.

## Manual deployment steps (do not perform until approved)

1. Confirm the reviewed branch is `feature/client-shell-real-stack` and the
   desired staging-preparation commit is pushed to that branch, not `main`.
2. Create or select an owner-controlled Render workspace with billing enabled.
3. Authorize Render's GitHub app to read this private repository and branch.
   Do not grant access to local databases, production secrets, or the local
   `.env` file.
4. In Render, choose **New > Blueprint**, select this repository, and select
   the root `render.yaml`.
5. Review the two proposed paid resources and current price. Stop if the names,
   region, plan, branch, or price are not acceptable.
6. Enter the three owner-provided secret values listed above. Do not add any
   OpenAI, email, Redis, production, or local credentials.
7. Apply the Blueprint. Render builds the staging-mode Vite bundle and Django
   image, runs migrations, collects static files on web startup, starts
   Gunicorn, and then runs the one-time synthetic-data hook. Automatic future
   deploys remain off.
8. Wait for the initial deploy hook to succeed and `/healthz/` to pass, then
   inspect `/readyz/`. It should return `{"status":"ready"}` without
   database details.
9. Open the assigned HTTPS URL and sign in using the review credentials shared
   out of band. Confirm the staging banner, Cost Control landing page, sample
   budget, absence of Opportunity navigation, and 404 response for `/admin/`.
10. For later updates, manually deploy a reviewed commit from the same feature
    branch. Never merge or deploy Pull Request #1 as part of this procedure.

## Local validation

From the repository root:

```powershell
npm run test:frontend
npm run test:frontend:staging
npm run build
npm run build:staging
npm run validate:staging
.venv\Scripts\python.exe backend\manage.py test --settings=config.settings.test
.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run --settings=config.settings.test
git diff --check
```

Run Django's deployment check with isolated, non-secret placeholder values and
a deliberately non-resolving non-local staging database hostname. The command
loads settings and checks production security; it does not need to connect to
that database:

```powershell
$env:DJANGO_SETTINGS_MODULE='config.settings.staging'
$env:DJANGO_SECRET_KEY='use-a-temporary-50-plus-character-validation-value-only'
$env:DATABASE_URL='postgresql://validation:validation@staging-db.invalid:5432/buildsight_staging'
$env:DJANGO_ALLOWED_HOSTS='staging.example.test'
$env:CSRF_TRUSTED_ORIGINS='https://staging.example.test'
$env:FRONTEND_URL='https://staging.example.test'
.venv\Scripts\python.exe backend\manage.py check --deploy --fail-level WARNING
```

Do not use the local `buildsight` database for any staging check, seed, or
deployment command.
