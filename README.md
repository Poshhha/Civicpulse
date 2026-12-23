> **CAT304 review build** See [launch, migration, AI results and safe test guide](docs/REVIEW.md) before using the earlier setup below. The new workflow requires the investigation migration.

# CivicPulse AI

CivicPulse AI is a CAT304 sustainability project at Universiti Sains Malaysia. It supports SDG 11 through a bilingual civic complaint portal for Penang Island (MBPP) and Mainland (MBSP).

Residents can submit geolocated complaints with optional photos and track their status. Officers can manage complaints, save AI investigations, review the priority queue and Civic Risk Radar, export analytics, and add private investigation notes. Status history records changes made after the Phase 6 migration.

## Run locally

Use an existing Python environment with the project dependencies, or create a virtual environment with a Python version supported by the installed PyTorch packages. The frontend requires Node.js and npm.

From the project root in PowerShell:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Before starting the backend, copy `.env.example` to `.env` and configure a local PostgreSQL connection and a private JWT signing key. The current backend expects a provisioned `users` and `complaints` schema. The historical `database/schema.sql` documents the original starter schema. On an existing compatible database, follow the [officer workspace setup](docs/OFFICER_WORKSPACE.md) for AI snapshots and the [Phase 6 rollout guide](docs/PHASE_6_DATABASE.md) for notes and history.

From another PowerShell window:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [CivicPulse](http://127.0.0.1:5173) or the [FastAPI docs](http://127.0.0.1:8000/docs). Residents register through the site. An administrator provisions officer accounts in PostgreSQL. The frontend defaults to `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` before building if the API lives elsewhere.

## Officer investigations

Choose a module in the AI Intelligence Hub and select a complaint. Run AI Analysis computes all five complaint-level modules. Civic Risk Radar operates across reports. Load Saved Analysis reads the stored result without inference. Analyse Again refreshes the candidate set, scores and explanations.

Pattern Finder considers eligible earlier and later reports during live investigations. Recurrence requires prior resolution. The queue ranks saved active scores for up to 24 hours and flags changes in the complaint or nearby context. Waiting time continues independently. AI suggestions require review and never change a resident's category.

## Verify

Run this from the repository root with PostgreSQL server tools installed and cached CLIP and MiniLM weights. The helper finds the binaries on PATH or in the default PostgreSQL 17 Windows directory. Set `PG_BIN` to the server bin directory if needed. It creates a temporary cluster with random credentials on loopback, runs pytest, then stops it.

```powershell
.venv\Scripts\python.exe scripts\validate_local.py
Set-Location frontend
npm.cmd run build
```

For direct pytest runs, point `DATABASE_URL` and `CIVICPULSE_PHASE6_TEST_DSN` at a fresh disposable PostgreSQL database named `civicpulse_phase6_test_*` for that process. Run `.venv\Scripts\python.exe -m pytest -q`. The guarded integration fixture writes test records. Default collection uses `tests/` because standalone Photo AI demonstrations require local image files and can write results on import.

See the [system validation report](docs/FINAL_SYSTEM_VALIDATION.md) for tested workflows, model limitations, exact launch commands and rollout checks.

The repository includes runtime AI artifacts and supporting datasets. Keep the local environment file, uploaded complaint photos, database backups, virtual environments and generated build files out of Git.
