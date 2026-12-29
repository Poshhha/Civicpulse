> For the combined Phase 4 + 5 patch, follow docs/PHASE4_5_INSTALL.md for installation. The procedure below is retained for disposable test database setup.

# Phase 4 — Penang governance (academic prototype)

- Sign in at the existing /login page using distinct email accounts. Public registration still creates residents only.
- State administrator: /admin, both councils' live aggregate status counts, active unassigned complaint routing, officer provisioning and activation.
- MBPP and MBSP: /officer/overview, same application layout but strictly council-scoped complaint data, AI candidates, snapshots, radar, notes, reports, photos, exports and referrals. Unassigned officers cannot sign in. Previously assigned accounts cannot be moved to the other council: deactivate and create a separate account instead.
- Council routing relies on the stored complaint council (the existing location flow); no new official boundary dataset is introduced. The state administrator can route unassigned active reports; cross-council transfer of already routed reports is intentionally not supported.
- State admin is stored as an officer with scope STATE to preserve the existing schema; the effective API role is state_admin. It cannot investigate, change complaint status or access ordinary officer endpoints.
- Existing snapshots without a jurisdiction marker must be reanalysed. Existing frozen referral jobs without governance_scoped are held from dispatch/retry; they require review before any future delivery. Do not send those potentially cross-council historical reports. New reports use the scoped analysis. Phase 5 can implement reapproval/transfer and department assignment.
- No maintenance-worker login or new SMTP recipient: keep current capture-mode delivery for the prototype. No official council deployment or endorsement is implied.

## Install (Windows PowerShell)

Stop both servers. Ensure that your worktree matches the ZIP source or review conflicts before overwriting. Back up the repository changes using Git, and back up the actual PostgreSQL database. From the repository root:

```powershell
$pg = "C:\Program Files\PostgreSQL\17\bin"
$backup = "$HOME\Downloads\CivicPulse_before_phase4_$(Get-Date -Format yyyyMMdd_HHmmss).dump"
& "$pg\pg_dump.exe" -h localhost -p 5432 -U postgres -d civicpulse_db -Fc -f $backup
if ($LASTEXITCODE -ne 0) { throw "Backup failed. Stop here." }
& "$pg\psql.exe" -h localhost -p 5432 -U postgres -d civicpulse_db -v ON_ERROR_STOP=1 -f ".\database\phase3_privacy_reporting.sql" -f ".\database\phase4_governance.sql"
if ($LASTEXITCODE -ne 0) { throw "Migration failed. Stop here." }
python -m scripts.bootstrap_state_admin
```

The PostgreSQL owner password and new administrator password are prompted; do not paste either in chat, commit them or share them. The migration requires investigation.sql and a Phase 3-ready schema. Existing council officers must be assigned using the new administrator dashboard.

## Verification

Run from the repository root, with the Python virtual environment active.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
python -m pytest tests/test_phase4_governance.py tests/test_platform_endpoints.py tests/test_phase3_privacy.py -q --tb=short
Push-Location frontend
npm run build
Pop-Location
```

For the database integration tests, create a **new disposable** database. Do not use the real database or an old test DB; the fixture can retain reports from a previous run, which can contaminate AI relationship checks.

```powershell
$testDb = "civicpulse_phase6_test_phase4_$(Get-Date -Format yyyyMMddHHmmss)"
& "$pg\psql.exe" -h localhost -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $testDb OWNER civicpulse_user;"
if ($LASTEXITCODE -ne 0) { throw "Test database creation failed." }
$env:CP_PHASE4_TEST_DB = $testDb
$env:CIVICPULSE_PHASE6_TEST_DSN = (@'
import os
from dotenv import load_dotenv
from psycopg.conninfo import conninfo_to_dict, make_conninfo
load_dotenv(".env")
params = conninfo_to_dict(os.environ["DATABASE_URL"])
params["dbname"] = os.environ["CP_PHASE4_TEST_DB"]
params["connect_timeout"] = "10"
print(make_conninfo(**params))
'@ | python -)
```

Then run:

```powershell
python -m pytest tests/ -q --tb=short -o faulthandler_timeout=60
```

For a quick database access-only smoke test, replace tests/ with tests/test_complaint_activity.py and add `-k phase4_jurisdiction`.

Run the backend with `python -m scripts.start_original` (capture only), and run `npm run dev` in frontend in a second terminal. Use http://localhost:5173/login. Create distinct MBPP and MBSP accounts from /admin, assign a legacy account if needed, log out and test both.
