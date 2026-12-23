"""Run regression tests on a fresh, loopback-only PostgreSQL cluster.

Run with the project interpreter from the repository root. Requires PostgreSQL
server binaries and cached AI models. No connection to the configured database.
"""
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile

import psycopg
from psycopg.conninfo import make_conninfo


ROOT = Path(__file__).resolve().parents[1]
DATABASE = "civicpulse_phase6_test_local"


def postgres(command, *args):
    default = Path(r"C:\Program Files\PostgreSQL\17\bin")
    folder = os.getenv("PG_BIN")
    executable = (Path(folder) / command if folder else
                  shutil.which(command) or default / f"{command}.exe")
    subprocess.run([executable, *args], check=True, stdout=subprocess.DEVNULL)


def main():
    with tempfile.TemporaryDirectory(prefix="civicpulse-test-") as tmp:
        data = Path(tmp) / "postgres"
        password_file = Path(tmp) / "pw"
        password = secrets.token_hex(24)
        password_file.write_text(password, encoding="ascii")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        postgres("initdb", "-D", data, "-U", "isolated", "--auth=scram-sha-256",
                 f"--pwfile={password_file}", "--encoding=UTF8", "--locale=C")
        postgres("pg_ctl", "-D", data, "-l", Path(tmp) / "log",
                 "-o", f"-p {port} -h 127.0.0.1", "-w", "start")
        try:
            dsn = make_conninfo(host="127.0.0.1", user="isolated", port=port,
                                password=password, dbname="postgres")
            with psycopg.connect(dsn, autocommit=True) as connection:
                connection.execute("CREATE DATABASE civicpulse_phase6_test_local")
            test = make_conninfo(dsn, dbname=DATABASE)
            env = dict(os.environ, DATABASE_URL=test, CIVICPULSE_PHASE6_TEST_DSN=test,
                       JWT_SECRET_KEY=secrets.token_hex(32), HF_HUB_OFFLINE="1",
                       OMP_NUM_THREADS="4", PYTHONUTF8="1", PYTHONPATH=str(ROOT))
            return subprocess.call([sys.executable, "-m", "pytest", "-q", "--tb=short", "tests"],
                                   cwd=ROOT, env=env)
        finally:
            postgres("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    raise SystemExit(main())
