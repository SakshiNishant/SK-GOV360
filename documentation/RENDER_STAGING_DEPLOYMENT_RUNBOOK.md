# SK-GOV360 Render Staging Deployment Runbook

## Safety boundary

This Blueprint creates only a new Render database named `sk_gov360_staging`, a staging FastAPI service, and a staging static frontend. It does not reference or connect to the local/main `sk_gov360` database. It does not run migrations automatically. AI, RSS workers, notification delivery, and scope-assignment enforcement remain disabled.

Do not add production database credentials to this staging Blueprint. Do not set `ALLOW_MAIN_DATABASE_MIGRATIONS`.

## Render Blueprint

1. Push/attach the repository to Render only after reviewing the local diff and deciding which source branch is to be published. The current local working tree contains user changes that are not in the remote repository; a Git push is not part of this runbook and has not been performed.
2. In Render Dashboard choose **New > Blueprint**, select the repository and branch containing this `render.yaml`, then review the resources before applying.
3. Confirm exactly these three new resources:
   - PostgreSQL: `sk-gov360-staging-db`, database `sk_gov360_staging`, owner `sk_gov360_owner`.
   - Web service: `sk-gov360-staging-api`.
   - Static site: `sk-gov360-staging-frontend`.
4. The database plan in the Blueprint is `basic-256mb` (paid persistent storage). Confirm current Render pricing/region availability in the dashboard before provisioning.
5. Do not enable automatic deploys. The Blueprint sets them off.

## Staging application role bootstrap

Migrations explicitly require a database role named `sk_gov360_app`. Render's generated database owner is not the application login. During the initial Blueprint sync, Render prompts for `DB_PASSWORD`; choose a unique strong password, store it in a password manager, and use that same value for the application role below. After the staging database is provisioned:

1. In the staging database **Networking / IP Allow List**, temporarily add only the trusted migration workstation public IP as a `/32` entry. Do not allow `0.0.0.0/0`. The Blueprint defaults to no external inbound access.
2. Open the staging database's **Connect** panel and use its External Database URL in a trusted workstation terminal. Never paste it into chat or commit it.
3. Read the External Database URL into a process-only environment variable without echoing it:
   ```powershell
   $secureUrl = Read-Host "Render staging external database URL" -AsSecureString
   $env:STAGING_DATABASE_URL = [System.Net.NetworkCredential]::new("", $secureUrl).Password
   ```
4. Connect using `psql` as `sk_gov360_owner` to database `sk_gov360_staging`.
5. Execute the checked-in SQL:
   ```powershell
   psql "$env:STAGING_DATABASE_URL" -v ON_ERROR_STOP=1 -f scripts/bootstrap_staging_role.sql
   psql "$env:STAGING_DATABASE_URL" -v ON_ERROR_STOP=1
   ```
6. At the psql prompt run `\\password sk_gov360_app`, enter the exact same strong password chosen for Render `DB_PASSWORD` twice, then `\\q`.
7. Set the resulting password in the Render API service as secret environment variable `DB_PASSWORD`. Keep `DB_USER=sk_gov360_app`.
8. Keep the temporary workstation `/32` entry only until the migrations below are complete. The API service uses the private Render database hostname and does not require public inbound access.

## Run migrations from the trusted workstation

Use the Render database's **External** host and port for the one-time migration process. The application service receives only the least-privilege `sk_gov360_app` credentials; do not add the database-owner password to the web service.

PowerShell (run from repository root after the staging DB and app role exist):

```powershell
Set-Location G:\SK-GOV360
$env:PYTHONPATH = "$((Get-Location).Path);$((Join-Path (Get-Location).Path 'backend'))"
$env:APP_ENV = "staging"
$env:DB_HOST = Read-Host "Render staging external database host"
$env:DB_PORT = Read-Host "Render staging external database port"
$env:DB_NAME = "sk_gov360_staging"
$env:MIGRATION_DB_USER = "sk_gov360_owner"
```

For the migration password, enter it as a SecureString and keep it only in the current PowerShell process:

```powershell
$secure = Read-Host "Render staging database owner password" -AsSecureString
$env:MIGRATION_DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secure).Password
$env:ALLOW_STAGING_DATABASE_MIGRATIONS = "1"
$env:ALLOW_MAIN_DATABASE_MIGRATIONS = ""
```

Verify the target before any write:

```powershell
if ($env:DB_NAME -ne "sk_gov360_staging") { throw "Refusing non-staging database target" }
if ($env:ALLOW_STAGING_DATABASE_MIGRATIONS -ne "1") { throw "Staging migration guard missing" }
if ($env:ALLOW_MAIN_DATABASE_MIGRATIONS -eq "1") { throw "Main database approval flag must not be set" }
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic history --verbose
.\.venv\Scripts\python.exe -m alembic upgrade d2f70c431a85
.\.venv\Scripts\python.exe -m alembic upgrade f6b24a8d913e
.\.venv\Scripts\python.exe -m alembic upgrade d89a3f174c22
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

After migrations, switch the local API process environment to the staging database's **application role** (not the owner role), then seed RBAC and create a dedicated staging Super Admin interactively:

```powershell
$env:DB_USER = "sk_gov360_app"
$secureAppPassword = Read-Host "Staging application database password" -AsSecureString
$env:DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secureAppPassword).Password
.\.venv\Scripts\python.exe scripts/seed_rbac.py
.\.venv\Scripts\python.exe scripts/create_super_admin.py
```

Use a staging-only username and a unique strong password. Do not import production users or citizen records. Do not run `assign_role_permissions.py --replace`; do not use production credentials for these scripts.

The staging migration guard was extended to permit only the exact database name `sk_gov360_staging` when `ALLOW_STAGING_DATABASE_MIGRATIONS=1`. The existing main-database guard remains unchanged and requires its separate flag; never set it. The requested three revisions are ancestors of current head `fc9d2e6b4a10`; the three explicit upgrades are safe on a fresh database and the final `upgrade head` applies later modules. Never downgrade or reset.

After migration, remove the temporary workstation `/32` entry from the Render database IP allow list. Then clear the one-time secrets from the local shell:

```powershell
Remove-Item Env:STAGING_DATABASE_URL,Env:MIGRATION_DB_PASSWORD,Env:MIGRATION_DB_USER,Env:DB_PASSWORD,Env:DB_USER,Env:DB_HOST,Env:DB_PORT,Env:DB_NAME,Env:ALLOW_STAGING_DATABASE_MIGRATIONS,Env:ALLOW_MAIN_DATABASE_MIGRATIONS -ErrorAction SilentlyContinue
```

## Render environment wiring

API service:
- `APP_ENV=staging`
- `DB_HOST/DB_PORT/DB_NAME` are linked to the Render staging database.
- `DB_USER=sk_gov360_app`; `DB_PASSWORD` is the app-role password set after bootstrap.
- `JWT_SECRET_KEY`, `RATE_LIMIT_HMAC_KEY`, and `GRIEVANCE_ENCRYPTION_KEY` are generated by Render.
- `CORS_ORIGINS` must be the exact static-site HTTPS origin, e.g. `https://sk-gov360-staging-frontend.onrender.com` (no trailing slash).
- AI, workers, notifications, and scope assignment are false.

Static frontend:
- `VITE_API_BASE_URL` must be the exact API HTTPS origin, e.g. `https://sk-gov360-staging-api.onrender.com` (no trailing slash).
- Vite embeds this value at build time. Save the value and trigger a new static-site deploy after setting it.

The Blueprint preconfigures the expected Render subdomains from the two service names. After resource creation, verify the actual service domains in Render. If Render assigned a different domain, update API `CORS_ORIGINS` and frontend `VITE_API_BASE_URL` to the exact HTTPS origins, then redeploy the API and rebuild the static site.

## Deploy and verify

1. Set API service `CORS_ORIGINS` to the static site's HTTPS origin.
2. Set static site `VITE_API_BASE_URL` to the API HTTPS origin.
3. Trigger manual deploys: API first, then frontend.
4. API checks:
   ```powershell
   $apiBase = Read-Host "Staging API base URL, including https://"
   Invoke-RestMethod "$apiBase/health"
   Invoke-RestMethod "$apiBase/health/database"
   Invoke-RestMethod "$apiBase/openapi.json" | Select-Object -ExpandProperty paths
   ```
5. CORS preflight:
   ```powershell
   $webOrigin = Read-Host "Staging frontend origin, including https://"
   Invoke-WebRequest -Method Options -Uri "$apiBase/health" -Headers @{ Origin = $webOrigin; "Access-Control-Request-Method" = "GET"; "Access-Control-Request-Headers" = "authorization,content-type" }
   ```
   Confirm `Access-Control-Allow-Origin` exactly matches the frontend origin.
6. Open the frontend URL. Verify login, role-based navigation, language switch EN/MR/HI, light/dark theme, dashboard, constituency scope, Departments, Grievances, Office Tasks, Development Works, document list/detail, News Monitoring, Issue Monitoring, Social Content Approval, Analytics and notification preferences.
7. Using dedicated staging users only, test:
   - unauthenticated protected API returns 401;
   - user without permission returns 403;
   - user from another constituency cannot read/link a scoped Development Work or document;
   - permitted user can create/read/update a staging Development Work, record progress/milestone, link an Office Task/document, and see audit events;
   - audit entries contain actor/action/request ID and no grievance narrative, OTP, phone number, or secrets;
   - invalid/expired/revoked session is rejected.
8. Do not create production citizens, phone contacts, OTPs, or actual WhatsApp messages. Keep notification delivery disabled.
9. Confirm the main database has not been configured in either Render service. Confirm `DB_NAME=sk_gov360_staging` in the API service.

## Browser E2E

The repository does not currently include Playwright or Selenium configuration. Component tests are not browser E2E. Before claiming browser E2E passed, add a dedicated Playwright suite and a dedicated staging-only identity, then run it against the staging URL. Do not reuse production credentials.

## Production release gate

Staging success does not authorize production. Production needs a separate Render production database, production app-role/migrator bootstrap, backup/restore drill, retention and legal-hold policy, approved data migration/seed plan, secret rotation and encryption-key backup, RBAC/scope matrix approval, browser E2E, monitoring/alerting, document object-storage plan, and an explicit production migration/deploy approval. Never point the staging service at `sk_gov360` or copy citizen data into staging.
