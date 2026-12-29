"""Local original-database migration; no credentials saved, no demo reset."""
import getpass
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from datetime import datetime

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "civicpulse_db"
BASE_TABLES = ("users", "complaints", "complaint_ai_snapshots",
               "complaint_notes", "complaint_status_history")


def binary(name):
    folder = os.getenv("PG_BIN")
    return str(Path(folder) / (name + ".exe" if os.name == "nt" else name)) if folder else (
        shutil.which(name) or str(Path(r"C:\Program Files\PostgreSQL\17\bin") / (name + ".exe")))


def counts(conn, names):
    return {name: conn.execute(sql.SQL("SELECT count(*) FROM public.{}").format(
        sql.Identifier(name))).fetchone()[0] for name in names}


def main():
    # Read the original .env rather than a demo process's overridden DSN.
    config = dotenv_values(ROOT / ".env")
    dsn = config.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("Original .env DATABASE_URL is missing.")
    p = conninfo_to_dict(dsn)
    host = p.get("host", "localhost")
    port = p.get("port", "5432")
    if host not in ("localhost", "127.0.0.1", "::1") or p.get("dbname") != EXPECTED:
        raise SystemExit("Refusing migration: expected local civicpulse_db.")
    with psycopg.connect(dsn) as app:
        actual, role = app.execute("SELECT current_database(),current_user").fetchone()
        if actual != EXPECTED:
            raise SystemExit("Wrong database.")
    print(f"Target: {EXPECTED} at {host}:{port}; application role: {role}")
    print("Stop all CivicPulse servers before continuing. This creates a backup and a temporary verification DB.")
    if input("Type civicpulse_db to confirm: ").strip() != EXPECTED:
        raise SystemExit("Cancelled; no changes.")
    admin = input("PostgreSQL administrator username [postgres]: ").strip() or "postgres"
    password = getpass.getpass("PostgreSQL administrator password: ")
    kwargs = dict(host=host, port=port, user=admin, password=password, connect_timeout=8)
    temp = "civicpulse_verify_" + secrets.token_hex(6)
    backup_dir = ROOT / ".cache" / "db-backups" / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3))
    backup_dir.mkdir(parents=True, exist_ok=False)
    archive = backup_dir / "civicpulse_db.dump"
    cli_env = dict(os.environ, PGPASSWORD=password)
    common = ["-h", host, "-p", port, "-U", admin, "-w"]
    with psycopg.connect(dbname=EXPECTED, **kwargs) as conn:
        before = counts(conn, BASE_TABLES)
        columns = conn.execute("""SELECT column_name,udt_name FROM information_schema.columns
             WHERE table_schema='public' AND table_name='complaints'""").fetchall()
        column_map = dict(columns)
        for col in ("complaint_id", "user_id", "category", "status", "council", "data_origin", "updated_at"):
            if col not in column_map:
                raise SystemExit(f"Required column missing: {col}")
        if column_map["complaint_id"] != "uuid":
            raise SystemExit("Unexpected complaints key type.")
        if "is_demo" in column_map and conn.execute("SELECT count(*) FROM complaints WHERE is_demo").fetchone()[0]:
            raise SystemExit("Refusing migration of database containing demo records.")
        bad = conn.execute("""SELECT count(*) FROM complaints WHERE category IS NOT NULL AND category NOT IN
            ('blocked_drain','flooding','pothole','illegal_dumping','streetlight_out','bad_odour')""").fetchone()[0]
        if bad:
            raise SystemExit("Unexpected existing categories.")
    subprocess.run([binary("pg_dump"), *common, "-Fc", "-f", str(archive), EXPECTED],
                   env=cli_env, check=True)
    if not archive.is_file() or not archive.stat().st_size:
        raise SystemExit("Backup not created.")
    print("Backup saved locally:", archive)
    with psycopg.connect(dbname="postgres", autocommit=True, **kwargs) as admin_conn:
        admin_conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(temp)))
        try:
            subprocess.run([binary("pg_restore"), *common, "--exit-on-error", "--no-owner",
                            "--no-privileges", "-d", temp, str(archive)], env=cli_env, check=True)
            with psycopg.connect(dbname=temp, **kwargs) as restored:
                if counts(restored, BASE_TABLES) != before:
                    raise RuntimeError("Restored row counts do not match.")
                restored.execute((ROOT / "database/investigation.sql").read_text(encoding="utf-8"))
                if counts(restored, BASE_TABLES) != before:
                    raise RuntimeError("Migration changed existing row counts in test restore.")
            print("Backup restored and migration tested on isolated copy.")
        finally:
            # Only drop the uniquely generated verification DB created above.
            admin_conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(temp)))
    with psycopg.connect(dbname=EXPECTED, **kwargs) as conn:
        conn.execute("SET LOCAL lock_timeout = '5s'")
        if counts(conn, BASE_TABLES) != before:
            raise RuntimeError("Original records changed since backup; stop and rerun with servers off.")
        conn.execute((ROOT / "database/investigation.sql").read_text(encoding="utf-8"))
        conn.execute(sql.SQL("GRANT SELECT, INSERT ON public.complaint_review_events TO {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON public.council_referrals TO {}").format(sql.Identifier(role)))
        if counts(conn, BASE_TABLES) != before:
            raise RuntimeError("Existing row counts changed; rolling back.")
        # Verify application role table privileges before committing.
        for table, privileges in (("complaint_review_events", ("SELECT", "INSERT")),
                                  ("council_referrals", ("SELECT", "INSERT", "UPDATE"))):
            for privilege in privileges:
                if not conn.execute("SELECT has_table_privilege(%s,%s,%s)", (role, "public."+table, privilege)).fetchone()[0]:
                    raise RuntimeError(f"Missing {privilege} permission on {table}")
    with psycopg.connect(dsn) as app:
        app.execute("SELECT category_state, sharing_consent_at FROM complaints LIMIT 0")
        app.execute("SELECT * FROM complaint_review_events LIMIT 0")
        app.execute("SELECT * FROM council_referrals LIMIT 0")
    print("Migration applied. Existing row counts preserved. Original .env unchanged.")
    print("Keep the private backup:", archive)


if __name__ == "__main__":
    main()
