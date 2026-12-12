# SK-360 Single-Pass Engineering Audit and Runbook

**Audit date:** 2026-12-11
**Repository:** `G:\SK-GOV360`
**Observed Git HEAD:** `6eb2143`
**Isolated PostgreSQL database:** `sk_gov360_test`
**Observed Alembic revision:** `fc9d2e6b4a10` (single head)

## 1. Verified project status

| Domain | Verified state | Remaining work / gate |
|---|---|---|
| FastAPI backend | Domain routes registered; OpenAPI generation succeeds (80 paths). | Continue negative permission/scope matrix across every endpoint. |
| Development Works | CRUD, status/progress histories, milestones, task/document links, completion constraints, audit and React pages exist. | New isolated PostgreSQL test now verifies document link create/list/remove and rejects a document scoped to another constituency. Finance, inspection and procurement workflows require policy/domain scope decisions. |
| RBAC and audit | Central permission dependencies, Super Admin role-membership check, request IDs, audit contracts, explicit scope grants and scope admin UI exist. | Persistent scope assignments remain disabled by default. Expand non-admin role/endpoint matrix before activation. |
| Required migrations | `d2f70c431a85`, `f6b24a8d913e`, and `d89a3f174c22` exist and are ancestors in the current linear Alembic history. | No new migration required for the Development Works document-link acceptance test. |
| PostgreSQL schema | Test DB is at `fc9d2e6b4a10`; `alembic check` reports no new upgrade operations. | Main DB `sk_gov360` was not connected to. |
| AI engine | Provider abstraction, Mock/OpenAI/Gemini providers, AI assistant route, Situation Analysis, safe audit, EN/MR/HI request contract exist. | AI remains disabled by default. No live provider configuration/test. Document RAG retrieval is not implemented as a complete user workflow; AI source classification allowlist is empty by policy, so source-document AI must remain blocked until approval. |
| Document Intelligence | Upload/version/storage, PDF/DOCX extraction, durable processing queue, chunks, lease fencing, reconciliation and document scope checks exist. | Vector embeddings/semantic retrieval and source-authorized RAG remain unimplemented and gated. |
| React frontend | React 19, TypeScript, Vite; module pages, API clients, language selector and light/dark theme exist. | 46 Marathi and 11 Hindi dictionary values contain corrupted placeholder text and currently fall back to English. Full translation editorial pass remains. |
| Browser E2E | Component/API tests exist; runtime DB test scripts exist. | Playwright and Selenium are not installed; there is no configured browser E2E runner or dedicated isolated browser identity. Do not describe browser E2E as passed. |

## 2. Changes made in this audit

- Added `tests/postgres/test_development_work_document_scope.py`.
- The test creates two constituencies, one Development Work, and two active documents with distinct exact constituency scope metadata.
- A test-only non-Super-Admin role receives only `development.view`, `development.manage`, and `documents.view`.
- A test-only scope resolver and in-process flag override prove that an in-scope document can be linked, an out-of-scope document is denied, the link is listed, and the link can be removed.
- The test restores the original app-state resolver and authenticated user override. No persistent scope setting was changed and no migration was applied.
- Existing completed source modules and migration files were not rewritten.

## 3. Migration chain and safe verification

The supplied migrations are linked in this order:

```text
b7d49c206fe1
  -> d2f70c431a85  user_scope_assignments
  -> f6b24a8d913e  office_tasks
  -> d89a3f174c22  development_works
  -> c4a91e72b603  news_monitoring
  -> ... later module migrations ...
  -> fc9d2e6b4a10  current head
```

The isolated test database is already at the later head `fc9d2e6b4a10`. Therefore do not attempt to apply the three historical revisions to this already-upgraded database individually. Verify it read-only:

```powershell
Set-Location G:\SK-GOV360
$env:PYTHONPATH = "$((Get-Location).Path);$((Join-Path (Get-Location).Path 'backend'))"
$env:DB_NAME = "sk_gov360_test"

.\.venv\Scripts\alembic.exe heads
.\.venv\Scripts\alembic.exe history --verbose
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe check
```

For a newly provisioned, empty isolated test database only, after verifying the database name, the historical revisions can be stepped through in order:

```powershell
$env:DB_NAME = "sk_gov360_test"
.\.venv\Scripts\alembic.exe upgrade d2f70c431a85
.\.venv\Scripts\alembic.exe upgrade f6b24a8d913e
.\.venv\Scripts\alembic.exe upgrade d89a3f174c22
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe current
```

Never run these migration commands with `DB_NAME=sk_gov360`. The three requested migrations are already part of the current test DB history. No downgrade/reset command is part of this runbook.

## 4. Backend verification

Run from the repository root in PowerShell:

```powershell
Set-Location G:\SK-GOV360
$env:PYTHONPATH = "$((Get-Location).Path);$((Join-Path (Get-Location).Path 'backend'))"
$env:DB_NAME = "sk_gov360_test"
$env:AI_ENABLED = "false"
$env:SK_GOV360_RUN_NEWS_INGESTION_PG_TESTS = "1"
$env:SK_GOV360_RUN_NOTIFICATION_PG_TESTS = "1"

.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/postgres -q -p no:cacheprovider --basetemp="$env:TEMP\sk_gov360_backend_regression"
```

Run only the new Development Works document-scope test:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/postgres/test_development_work_document_scope.py -q -p no:cacheprovider --basetemp="$env:TEMP\sk_gov360_dw_document_scope"
```

## 5. Frontend verification

```powershell
Set-Location G:\SK-GOV360\frontend
npm test -- --reporter=dot
npm run lint
npm run build
```

## 6. Browser E2E status and gate

Current local tooling check returned:

- Python `playwright`: not installed.
- Python `selenium`: not installed.
- Frontend `@playwright/test` / `playwright`: not installed.
- No Playwright configuration or browser E2E test suite found.

Therefore no browser E2E command can truthfully be reported as executed. Existing runtime scripts in the repository are DB-backed document processing checks, not browser automation. In particular, `_runtime_document_e2e.py` creates committed test DB records and uses a fixed storage path; it must not be run unless its preflight confirms an empty dedicated test DB/storage location and an operator explicitly intends to retain those records.

A browser E2E suite should be added only with a dedicated Playwright dependency/browser installation and a dedicated isolated test identity; it must never create or reset users in the main database.

## 7. Runtime and release gates

Observed configuration defaults:

- `SCOPE_ASSIGNMENTS_ENABLED=false`
- `NEWS_INGESTION_WORKER_ENABLED=false`
- `NOTIFICATION_DELIVERY_ENABLED=false`
- AI enabled flag: `false`

No live RSS fetch, AI provider call, OTP/WhatsApp send, external social publication, scheduler activation, or production deployment was performed. The AI source classification allowlist remains empty; do not send source documents to external AI providers until the data classification and provider policy is approved.

## 8. Repository change control

- Preserve all pre-existing modified and untracked user files.
- No staging, commit, push, reset, clean, or deletion.
- Do not run production/main DB migrations or enable background workers as part of test verification.
- After any approved source change, run the targeted test, then the full backend and frontend verification commands above.
