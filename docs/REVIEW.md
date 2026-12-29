# CAT304 review build

This guide supersedes the earlier validation and manual test notes for the investigation workflow.

## Local demo

Use PowerShell in the repository root with the project virtual environment, requirements, frontend npm dependencies, PostgreSQL 17 binaries (or PG_BIN), Node and cached models.

    .venv\Scripts\python.exe scripts/demo.py init
    .venv\Scripts\python.exe scripts/demo.py start

Open http://localhost:5173 and use officer@example.test (MBPP), mbsp@example.test (MBSP), admin@example.test (state), or resident@example.test. Open the generated password locally with the command below. Never share this file.

    notepad.exe (Join-Path ".cache\demo" ((Get-Content .cache\demo\current) + "\password.txt"))

Stop the launcher with Ctrl+C. Run the same script with reset while stopped to provision another 20-record database and new credentials. Previous databases remain in the local cluster. Repeated init reuses the current database. Use stop-db after stopping the app to shut down the isolated cluster. This script uses loopback port 55483, verifies the cluster data directory, generates a private signing key and stores uploads under the selected demo workspace. It never edits .env. Demo rows simulate the resident submission path on a separate database with is_demo true. Use fictional details only. The initial drain illustration in datasets/demo/drain.png was generated with OpenAI ImageGen for this exercise. It is synthetic and excluded from model evaluation. Other records are text only.

## Manual walkthrough

1. Register a fictional user or log in as the demo resident. Pin a location. Submit a description, photo or both. Sharing consent is optional. Review the suggestion and flag an incorrect suggestion. New submissions increase the count until reset.
2. As officer, open Demo 01. Review the single photo, address, category and saved priority. Open the detailed AI report. Inspect Photo Identifier scores and possible cues. A smell requires affirmative text. Compare Demo 18. A vague Demo 17 retains its fixture label for distribution but needs review. Try a lost student card separately for an unknown category.
3. Compare Pattern Finder links on 01 and 02. Analyse again after a new nearby report. Look for matching in both directions and no self-link. Check Root-Cause Detective hypotheses, missing evidence and field actions. Inspect Comeback Detector for the earlier resolved 03. An unresolved neighbour alone should not establish recurrence.
4. Check Smart Priority in the queue. Initial examples include 11 low, 01 medium, 09 high and 05 critical. Compare elapsed time with the saved assessment. Open Risk Radar and inspect island and mainland clusters, active totals and category counts. Zoom, filter and switch language on a narrow screen.
5. Confirm or correct the category and council on 01. Verify the asset owner first. Reanalyse and download the PDF. Add a private investigation note. Preview the email, review attachments and approve In Progress. Verify local capture, tracking and history under Council Referrals. Try mainland 05 and no-consent 11. An internal status update alone does not refer a case. Recheck the resident timeline and privacy.
6. Inspect analytics and switch to Malay. Knowledge-base narratives, technical messages and exported reports may remain English.

## Architecture and evidence

React calls authenticated FastAPI routes. PostgreSQL stores cases, officer activity, snapshots, review events and the outbox. Classification runs in a worker thread using cached models under a lock. The initial result is suggested or sent for review. Dispute clears the working category. Confirmation records the previous decision. The officer initiates the full analysis. Reanalysis uses current eligible neighbours while recurrence retains submission-time chronology. Saved reports become stale on case edits, qualifying nearby changes or active snapshot expiry. Radar summarises observed density with DBSCAN over 30 days. Recompute before action. Geographic estimates are approximate. Assignment requires human confirmation.

Photo runtime uses pretrained openai/clip-vit-base-patch32 zero-shot prompts for five visible categories, with negative prompts and separate visual cues. See photo_ai/image_classifier.py and multimodal_classifier.py. The repository's preliminary 76-photo study reported 15/15 for CLIP and 86.67% for the team's experimental logistic regression. No independent photo collection, processed datasets/images/processed/clip_features.npz or photo_ai/models/image_classifier.joblib was available for verification. Class balance, duplicate leakage, poor-light performance, confusion matrix and real-world accuracy remain unknown. No image retraining or replacement. Strong images cannot establish odour. Conflicts require review.

Text uses maximum cosine similarity to category references and negative examples with paraphrase-multilingual-MiniLM-L12-v2. Similarity measures proximity, not calibrated accuracy. Short informal expressions and competing labels can mislead the matcher, as in Demo 14. all-MiniLM-L6-v2 remains available for legacy embeddings. Priority uses category and bilingual risk rules, impact, elapsed time against historical closure references and contextual matching and recurrence evidence. NYC durations are a backlog proxy only. No supervised urgency model was trained.

Run .venv\Scripts\python.exe -m scripts.text_eval to reproduce docs/text_eval.json. The 105 authored synthetic sentences in datasets/demo/text.psv are grouped by scenario with English, Malay and mixed variants kept together. Within each class three scenarios train, one selects logistic regression C by macro F1 and one tests. A character similarity guard rejects very close strings across splits. This is a small controlled check with 63 training, 21 validation and 21 test sentences. It cannot rule out semantic overlap with reference prompts or represent independent field performance. Matrix order is bad_odour, blocked_drain, flooding, illegal_dumping, pothole, streetlight_out, unknown. Runtime scores include review suggestions before the automatic acceptance gate.

| Test method | Accuracy | Macro F1 |
| --- | ---: | ---: |
| Current fusion with text only | 95.24% | 0.951 |
| Multilingual logistic | 95.24% | 0.951 |
| English MiniLM logistic | 85.71% | 0.860 |

Runtime matched 7/7 English, 6/7 Malay and 7/7 mixed. The two experimental fits were in memory only. No demonstrated improvement justified changing production weights.

## Operational switch and mail

Stop demo first. The original database is unchanged. Before switching, have the complaints owner verify the six-category check, take a protected pg_dump -Fc backup and test restoration separately. Apply database/investigation.sql using psql -1 -v ON_ERROR_STOP=1 -f database/investigation.sql as owner on the verified target. Grant the application role SELECT and INSERT on complaint_review_events and SELECT, INSERT and UPDATE on council_referrals. Existing notes, history and snapshot tables are required. Legacy categories remain intact and consent starts absent. Do not run demo_base.sql on operational data. In two fresh shells using the existing .env after migration run

    .venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

    Set-Location frontend
    npm.cmd run dev -- --host localhost --port 5173 --strictPort

CP_MAIL_MODE=capture is default. CP_OUTBOX=1 starts the worker (automatic in demo). Restrict access to .cache/mail and database backups. Captured MIME includes contact and attachment data. Use only test records for validation. Approval binds the preview to the current report and locks one referral per case. Three attempts maximum. Ambiguous SMTP acceptance must be reconciled manually. Sent means SMTP acceptance only. Council acknowledgement and complaint resolution are separate.

Leave live mail off. Only after explicit authorisation and recipient verification set backend environment variables CP_MAIL_MODE=smtp, CP_OUTBOX=1, CP_LIVE_APPROVED=yes, CP_LIVE_DATABASE to the exact approved database name, CP_SMTP_HOST, CP_SMTP_PORT=587, CP_SMTP_FROM, CP_SMTP_USER and CP_SMTP_PASSWORD for a dedicated STARTTLS account. Set CP_MBSP_TO and CP_MBSP_VERIFIED=yes or CP_MBPP_TO and CP_MBPP_VERIFIED=yes individually after verification. Never use VITE_ secrets. [MBSP](https://www.mbsp.gov.my/index.php/en/faq-eng?id=185&view=category) publishes aduan@mbsp.gov.my. Use the [MBPP portal](https://aduan.mbpp.gov.my/support/register) to check the channel. The proposed MBPP email is unverified. No government API or partnership.

## Reproduction

Run .venv\Scripts\python.exe scripts/validate_local.py for regression tests on a temporary cluster and npm.cmd run build inside frontend. The expanded suite passed 140 tests. Browser checks use separate temporary data. Review git status --short -uall and git diff before staging. Only the intentional synthetic fixtures belong in source control. No generated database, browser harness, login file or capture should be staged.

### Local validation on 23 December 2026

Python compilation and git diff --check passed. The production build passed with ignored module directive warnings. Headless Edge exercised registration, login, map submission, resident tracking, officer dashboard, correction, six report tabs, PDF download, local capture, external reference tracking, private notes, status change, priority filtering, analytics and radar on disposable PostgreSQL. Width checks covered 390 px and a Malay referrals view at 1440 px. This run preceded a small detailed evidence rendering adjustment for string-valued recommendations. The final build was rerun. Demo health, officer login, 20-row distribution and PDF response were checked separately. No live SMTP or operational migration was tested.
