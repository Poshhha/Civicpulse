# CivicPulse Phase 4 + 5 — Combined update
These are CivicPulse **prototype** departments, not official government department names, boundaries, or addresses. Six departments per council: Drainage, Engineering, Road Maintenance, Solid Waste Management, Public Lighting, Environmental Health. Category-based recommendations are deterministic, not a new trained model. Existing AI models and analysis remain unchanged.
 
The existing conservative coordinate cues suggest jurisdiction; reports with unclear or contradictory region selections enter state review. The broad Penang bounding box is not an authoritative boundary. State administrators can correct active, pre-referral cases with a reason. Transfers clear the department and council confirmation and require scoped reanalysis. Approved referrals cannot be transferred.
 
Departments have editable English/Malay labels, active status and local test email aliases. Real SMTP for these unofficial departments is deliberately disabled. An officer must confirm category/council/department, run or refresh AI analysis, preview and approve the email. The worker stores the approved MIME message and attachments under .cache/mail; no government recipient is contacted. Existing Gmail test drafting remains available for synthetic records only; synthetic records are blocked from the actual referral queue. Previously approved jobs without a Phase 5 department are held and require a future supervised reapproval flow.
 
## Windows installation
Stop both servers. Review or checkpoint existing source edits; extract directly into repo root.
 
```powershell
cd "$HOME\Documents\CivicPulse"
Expand-Archive -Path "$HOME\Downloads\CivicPulse_Phase4_5_Patch.zip" -DestinationPath "." -Force
$pg = "C:\Program Files\PostgreSQL\17\bin"
$backup = "$HOME\Downloads\CivicPulse_before_phase45_$(Get-Date -Format yyyyMMdd_HHmmss).dump"
& "$pg\pg_dump.exe" -h localhost -U postgres -d civicpulse_db -Fc -f $backup
if ($LASTEXITCODE -ne 0) { throw "Backup failed" }
& "$pg\psql.exe" -h localhost -U postgres -d civicpulse_db -v ON_ERROR_STOP=1 -f ".\database\phase3_privacy_reporting.sql" -f ".\database\phase4_governance.sql" -f ".\database\phase5_department_routing.sql"
if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
python -m scripts.bootstrap_state_admin
```
 
If you already provisioned a state admin, skip the bootstrap step. Never share credentials. Take the existing PostgreSQL owner password from your own configuration. The migration assumes the existing investigation, complaint notes and snapshots schema is present.
 
## Test
```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
python -m pytest tests/test_phase4_governance.py tests/test_phase5_routing.py tests/test_phase3_privacy.py tests/test_platform_endpoints.py -q --tb=short
Push-Location frontend
npm run build
Pop-Location
```
 
See docs/PHASE4_GOVERNANCE.md for the fresh disposable PostgreSQL test database setup; use the full suite after applying migrations. Never point integration tests at civicpulse_db.
 
Start backend in one terminal with python -m scripts.start_original and frontend in another using npm run dev. Log in through /login as the state admin. Assign/create MBPP and MBSP officers. Test resident submission → council detail → department selection → confirm → analysis → preview → approve → capture → tracking. Check the two council accounts cannot see each other's complaint records; try state transfer before referral and verify both councils' access changes. 
