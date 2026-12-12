# SK-GOV360

Suhas Kande Governance & Public Service Intelligence System

## Project Overview
Integrated governance intelligence, public service tracking,
development monitoring, document intelligence and AI reporting.

## Architecture
- Backend: Python FastAPI
- Database: PostgreSQL
- AI: Provider-independent AI integration (`ai_engine`)
- Cache and Queue: Redis (planned deployment)
- File Storage: Local storage adapter (`SK_GOV360_DOCUMENT_STORAGE`) / S3-compatible Object Storage (planned)
- Frontend: React 19 + TypeScript + Vite + Tailwind CSS v4 (`frontend/`)

## Local Development Startup

### 1. Backend API (FastAPI)
From the repository root (with PostgreSQL configured in `.env` and migrations applied only in an approved environment):
```powershell
$env:PYTHONPATH = "backend;."
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend Web Application (Vite)
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```
The Vite dev server runs on `http://localhost:5173` and proxies `/api` and `/health` requests to `http://127.0.0.1:8000`.

### 3. Frontend Verification
```powershell
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Development Principles
- Role-Based Multi-user Access
- Evidence-based Intelligence
- Human Approval for Sensitive Actions
- Security and Audit Logging
- Modular and Scalable Architecture
