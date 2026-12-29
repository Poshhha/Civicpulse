# CivicPulse AI system validation

Universiti Sains Malaysia · CAT304 · 22 December 2026

## Review status

The local repair branch is `fix/backend-intelligence`. The initial working tree was clean. After `git fetch origin --no-tags`, HEAD, local main and origin/main at [Poshhha/Civicpulse](https://github.com/Poshhha/Civicpulse) matched `3e264f0`. There were no incoming main commits to integrate. The local backup branch `backup/pre-validation-3e264f0` preserves that commit. All changes remain uncommitted for review. No push, merge, deployment, schema change or operational write was performed.

The final isolated suite passed **138 tests**. The production frontend built and both roles completed local browser workflows. These results cover software behavior. Field performance and official jurisdiction boundaries remain unverified.

## Findings and repairs

| Area | Confirmed cause | Implementation and verification |
| --- | --- | --- |
| Complaint Pattern Finder | SQL, the service and the pair engine each discarded reports submitted after the selected complaint. | The officer route passes the database analysis time. Queries extend forward by at most 168 hours and never past that time. Historical callers retain their submission-time cutoff. The existing symmetric 250 m, 168 h and resolution gates, trained artifact, features and threshold 0.6894355633435331 remain intact. Tests cover both directions, new submissions after saving, duplicate and self IDs, rejected, invalid, synthetic, distant and future reports. The table links to the matched report's Pattern tab with date, factors and score. |
| AI Photo Identifier | A text prediction of bad odour bypassed strong-image handling. Weak or excluded inputs could still influence decisions. Even “Dirty” alone produced a recommendation. | English, Malay and mixed examples supplement the reference phrases. Odour requires affirmative smell language. Negation, vague descriptions, weak and unrelated inputs can lead to abstention. Existing 0.60 image and 0.40 text warning levels now gate usable evidence. Conflicting valid modalities require review. A strong image can lead on a non-odour disagreement using the existing 0.90 score and 0.30 margin. Raw predictions stay visible separately from the recommendation and original resident category. |
| Visual observations and uploads | Text disagreement expanded the labels probed in a photo. Generic positive/negative prompts and repeated image passes produced misleading cues. The UI displayed the same photo twice. Upload validation relied on MIME and size. | Only usable images supply root-cause observations. The extractor uses category-specific paired prompts in one batch and checks labels, sources and scores. Observations remain unverified. The viewer appears once. Pillow validates declared format and decodability before storage. Text-only submission is available and an unavailable legacy attachment can fall back to text with a warning. |
| Root-Cause Detective | Unrelated nearby or unverified historical records added denominator weight despite contributing no support. Contradicted alternatives and weakening evidence were hidden. | Only relevant positive context activates those weights. Rejected context is excluded. Malay negations and clause boundaries are supported. The 50-scenario knowledge base, weights and minimum signal are retained. The panel exposes contradictory signals, missing inspections, recommendations and advisory hypotheses. Automated visual cues never populate officer verification. |
| Problem Comeback Detector | Live discovery needed a separate candidate set to avoid leaking later reports into recurrence. No defect was reproduced in the existing recurrence score. | The service reconstructs historical status at submission. Prior resolution must precede the next report. Short gaps remain possible reopenings. Tests cover category, distance, semantics, timestamps, unresolved reports, missing coordinates, insufficient history and later reports. The panel links back to the relevant Comeback tab. |
| Smart Priority Assistant | A matching record timestamp alone made old snapshots appear current. Nearby changes were invisible. Saved waiting time appeared alongside a live queue duration. Informal hazards were missed. | Separate live wait and wait at scoring. A common SQL rule marks older versions, changed records, nearby updates or active scores aged 24 hours as outdated. It uses analysis start time to catch changes during inference. Queue, summaries, detail, analytics and CSV use the same policy. Active eligible scores sort descending, with newest save breaking ties. Reanalysis remains explicit. Title and description now contribute bilingual reported signals under the existing weights and caps. |
| Civic Risk Radar and location | Moving a pin retained a previously chosen council. Uncertain jurisdiction could not be submitted. Separate category and status filters could match different cluster members. A hidden cluster could remain selected. | Moving a pin clears jurisdiction. Island maps to MBPP and mainland to MBSP. An unassigned selection stores null region and council. API tests reject inconsistent pairs and out-of-bounds points. Combined filters require one matching member. Attention filters also limit markers. Resize handling, marker interaction and the narrow-screen details panel were repaired. Existing haversine DBSCAN remains at 250 m and three reports per origin and region. |
| Access and data isolation | Core complaint routes could return synthetic data even though AI routes filtered it. | Lists, details, photo lookups, status changes, notes and history now enforce live origins. Owner and officer permissions remain enforced. Invalid uploads and other residents' photo access were tested. No operational records entered write tests. |
| Navigation, state and performance | Hub cards lost module selection. Snapshot load failures looked like empty results. A queue badge exceeded a 390 px viewport by 14 px. All routes loaded together. Text-only analysis initialized CLIP and generated an unused embedding. | Module selection now survives complaint selection and related links. Errors and loading states are visible, the queue wraps correctly, and English and Malay labels distinguish saved results. Visible officer workspaces refresh records and summaries once per minute and on return. Inference still requires an explicit request. Route splitting separates charts and Leaflet. Static NYC reference data loads once per analytics mount. The root model shares multilingual MiniLM. CLIP loads lazily, and new backend results omit embeddings. |
| Test discovery | Several standalone photo demonstration files run at import time, need absent sample photos or write reports. | Default pytest collection targets the regression directory. Standalone model evaluations remain independently runnable. A temporary PostgreSQL launcher supplies disposable credentials and shuts down its own cluster. |

### Decisions that need review

- The 24-hour active-score limit is a proposed refresh interval. NYC administrative closures remain a provisional waiting reference. They establish no Penang service deadline. A saved score never ticks upward in the browser.
- Nearby changes use a conservative 250 m search over the candidate time window, including potential closure history up to 365 days. A nearby edit can trigger review even when the model would reject the pair. Direct SQL deletes, changes that move a record outside the search radius, and imports that preserve old update timestamps can evade this check. Reanalyse after bulk changes. The correlated lookup should be profiled at larger volumes.
- Version 1.2.0 supersedes earlier results for ranking. Existing snapshots remain readable. Analyse Again replaces the latest snapshot for that complaint under the existing single-row storage contract. There is no automatic bulk rewrite.
- The supported rectangle covers 5.0–5.7 latitude and 100.0–100.7 longitude. No official boundary polygons were available. Region comes from the resident, and an officer should verify jurisdiction. A consistent region/council choice can still be geographically wrong.
- Model and knowledge-base prose remains largely English in both locales. The investigation controls and result labels are bilingual. The browser check sampled Bahasa Melayu on desktop and English on mobile.

## Database and integration evidence

The configured PostgreSQL connection was used read-only to inspect columns and effective table permissions, execute the snapshot freshness query and run Radar on eligible records in a 30-day window. Radar returned clusters. No private report details are included. No migration was needed.

| Public tables | Effective permissions checked for the application connection |
| --- | --- |
| users, complaints | SELECT, INSERT, UPDATE, DELETE, REFERENCES |
| complaint_ai_snapshots, complaint_notes, complaint_status_history | SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER |

The application role lacked superuser and database creation privileges. Review broad privileges with the database owner before deployment. No grants were changed.

The isolated PostgreSQL 17 workflow created fixture users and complaints, applied the existing snapshot and activity SQL in the temporary cluster, and used the real FastAPI routes. Tests exercised registration and login for residents, login for a provisioned officer, authorization, photo upload and retrieval, status history, private notes, rollback after forced history failure, concurrent transitions, snapshot save/load, stale exclusion, reanalysis, analytics and CSV. The disposable base tables mirror required columns but do not reproduce every operational constraint, grant or index.

The recurrence test submitted a complaint, resolved it through the API, shifted only that fixture's creation and resolution times to four and two days earlier, then submitted a nearby similar complaint. The second report returned `potential_recurrence`. A third active submission invalidated the second report's saved analysis. Reanalysis found the two active reports in both directions. Reanalysing the original resolved report returned no later historical evidence.

## Commands and observed results

Run from the project root in PowerShell using the existing environment. The tests used Python 3.11.9, PostgreSQL 17, Node 24.22.1 and Vite 6.4.6. Model files were already cached locally.

| Command or check | Result |
| --- | --- |
| Initial isolated `.venv\Scripts\python.exe -m pytest -q tests` | 115 passed before the added regressions |
| `.venv\Scripts\python.exe scripts\validate_local.py` | 138 passed in 30.66 seconds, no skips or failures. Runs pytest with an isolated loopback cluster and offline models. |
| `.venv\Scripts\python.exe -m compileall -q backend analytics complaint_intelligence photo_ai tests scripts` | Passed |
| `.venv\Scripts\python.exe -c "import backend.main, backend.ai_service, photo_ai.integration, complaint_intelligence.correlation, complaint_intelligence.recurrence, complaint_intelligence.root_cause, analytics.smart_priority, analytics.civic_risk_radar"` | Passed |
| `.venv\Scripts\python.exe -m complaint_intelligence.evaluate_root_cause datasets/evaluation/root_cause_review_cases.json --multilingual` | 13 of 13 answerable scenarios ranked first and one abstention on the insufficient case. The lexical run without the flag matched 10 of 13 and abstained on the insufficient case. |
| `.venv\Scripts\python.exe -m photo_ai.evaluate_text` | Six of six supplied English examples matched their expected class. This is a small smoke test. |
| `Set-Location frontend` then `npm.cmd run build` | Passed. Entry JavaScript 351.31 kB, gzip 112.18 kB. Chart chunk 464.83 kB and Leaflet 149.65 kB. Vite reported ignored dependency-level use-client directives. |
| `git diff --check` | Passed |
| Local browser check via `.venv\Scripts\python.exe .cache/check.py browser` | Passed in headless Edge using cached Playwright Core, FastAPI and Vite preview. The temporary harness is local to this workstation and excluded from Git. |

The browser run used a disposable cluster and temporary upload directory. It loaded the landing page, resident registration, dashboard, profile, help, complaint list, report form and details. It submitted three reports including one without a photograph, moved the pin, verified the region reset, and retrieved photos. It opened officer login, overview, analytics, settings, Hub, management, investigation, all five tabs, priority and Radar. It checked two related links, a single viewer, note privacy, priority filtering, a status transition, resident history, a clickable hotspot and a filtered empty state. The tested mobile pages fit 390 px. The Malay Hub rendered at 1440 px. External browser requests were blocked during checks, so live tile delivery and physical GPS accuracy were not assessed. The local servers stopped after testing.

## AI evidence and limitations

- The supplied mixed-language example still produced raw text class `bad_odour` at 0.54303 with the cached model. Text-only fusion abstained. A controlled regression replayed the reported 0.928 drain image and 0.537 odour text scores, retained the image recommendation and requested review. The original photograph was unavailable. This verifies the decision rule only.
- Additional text-only probes produced blocked drain for “Longkang depan rumah penuh plastik, water cannot flow”, pothole for “Jalan depan sekolah berlubang besar”, and odour with review for “Smells terrible, bau busuk dari parit”. “No foul smell here”, “Dirty” and an unrelated meal comment produced no recommendation. These are development probes.
- Comparing archived visual results with the supplied label file revealed previously flagged false positives for blocked grate, alligator cracks and a single dark lamp. The sample image files were absent. No new visual accuracy estimate or reduction in those errors has been established. A neutral fixture image exercised the actual CLIP path in integration tests. Removing generic prompt pairs narrows cue coverage.
- Root-cause review IDs were present in the supplied JSON. Their independent provenance was not established. The evaluator uses simulated visual labels. These results do not establish site diagnoses or end-to-end photo accuracy.
- Priority examples at zero wait with the same pothole baseline returned low 25 for a small pothole, medium 40 near a school, high 65 for an impassable road and critical 85 for reported fast-rising water and an entrapped child. Reported hazards require human assessment. Inferred visual signals cannot trigger emergency scoring.
- Pattern Finder retains its synthetic training limitations. Comeback evidence cannot establish repair failure or reliably count distinct incidents without verified grouping. Radar measures report concentrations, including separately grouped unassigned regions. No field reliability estimate is available for these modules.

## Files changed

The following paths are relative to the repository root. Braces list files in a shared directory.

- `README.md`, `docs/FINAL_SYSTEM_VALIDATION.md`, `pytest.ini`, `scripts/validate_local.py`
- `analytics/smart_priority.py`
- `backend/{ai_routes,ai_service,complaint_activity,main,officer_workspace}.py`
- `complaint_intelligence/{correlation,evaluate_root_cause,root_cause}.py`
- `photo_ai/{integration,multimodal_classifier,output_adapter,text_classifier,visual_evidence}.py`
- `frontend/src/main.jsx`, `frontend/src/styles/global.css`, `frontend/src/utils/formatters.js`
- `frontend/src/i18n/{en.js,index.jsx,ms.js}`
- `frontend/src/components/ai/{ComebackDetectorPanel,PatternFinderPanel,PhotoIdentifierPanel,RootCausePanel,SmartPriorityPanel}.jsx`
- `frontend/src/components/maps/{ComplaintMiniMap,LocationPicker}.jsx`
- `frontend/src/pages/resident/ReportIssuePage.jsx`
- `frontend/src/pages/officer/{AiIntelligenceHubPage,AnalyticsReportsPage,CivicRiskRadarPage,ComplaintManagementPage,OfficerComplaintDetailPage,OfficerLayout,OfficerOverviewPage,PriorityQueuePage}.jsx`
- `tests/test_{ai_service,complaint_activity,pattern_finder,photo_fusion,root_cause,smart_priority}.py`

## Local launch and next steps

Use two PowerShell windows. The commands assume the existing private environment configuration, dependencies, five tables and model cache. No credentials belong in source control.

```powershell
Set-Location 'C:\Users\poshe\Documents\CivicPulse'
$env:HF_HUB_OFFLINE = '1'
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location 'C:\Users\poshe\Documents\CivicPulse\frontend'
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open [the portal](http://127.0.0.1:5173). Use an existing officer account or have the administrator provision one. On a new workstation, install dependencies as described in the README and provision the CLIP and both MiniLM caches before offline operation. A database administrator must supply the compatible base schema on a fresh installation. The historical starter SQL alone is insufficient.

1. Review the uncommitted changes, refresh policy, optional photograph rule and jurisdiction handling before integration.
2. Validate representative multilingual reports and independently labelled Penang photographs, including unrelated scenes and visual negatives. Compare ranked causes and recurrences against inspection and repair records.
3. Check real devices, GPS and map tiles, profile the SQL and concurrent inference at expected volume, and review database privileges, upload storage, backups and recovery in staging.
4. After approval, integrate through the team review process and verify the staging deployment before any production rollout. Refresh outdated cases individually as needed.
