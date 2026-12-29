"""Start the original database locally, with council delivery forcibly disabled."""
import os
from pathlib import Path
import subprocess
import sys
from dotenv import dotenv_values
import psycopg
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]
cfg = dotenv_values(ROOT / ".env")
dsn = cfg.get("DATABASE_URL")
if not dsn:
    raise SystemExit("Missing original .env DATABASE_URL.")
params = conninfo_to_dict(dsn)
if params.get("dbname") != "civicpulse_db" or params.get("host", "localhost") not in ("localhost","127.0.0.1","::1"):
    raise SystemExit("Expected original local civicpulse_db.")
with psycopg.connect(dsn) as conn:
    conn.execute("SELECT category_state, sharing_consent_at, reporting_mode, department_code FROM complaints LIMIT 0")
    conn.execute("SELECT government_scope FROM users LIMIT 0")
    for table in ("complaint_review_events","council_referrals","civic_departments"):
        conn.execute(f"SELECT * FROM {table} LIMIT 0")
print("Starting original database. Referral capture only; no live council email.")
env = dict(os.environ, DATABASE_URL=dsn, CP_DEMO="0", CP_MAIL_MODE="capture",
           CP_LIVE_APPROVED="no", CP_OUTBOX="1", CP_STORAGE_ROOT=str(ROOT))
if cfg.get("JWT_SECRET_KEY"):
    env["JWT_SECRET_KEY"] = cfg["JWT_SECRET_KEY"]
raise SystemExit(subprocess.call([sys.executable, "-m", "uvicorn", "backend.main:app",
                                 "--host", "127.0.0.1", "--port", "8000"], cwd=ROOT, env=env))
