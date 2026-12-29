"""Safely seed 13 clearly marked synthetic Penang complaints into civicpulse_db.

Preserves existing complaints and user accounts. Idempotent via deterministic
[DEMO] titles. Never enables real council email delivery.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import uuid

from dotenv import dotenv_values
import psycopg
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]

SYNTHETIC_COMPLAINTS = [
    ("P1-SYN-01", "[DEMO] Silted roadside drain near Jalan Masjid Negeri", "Longkang tersumbat dengan daun kering dan sampah plastik selepas hujan.", "blocked_drain", "MBPP", "submitted", 5.4018, 100.3034, "Jalan Masjid Negeri, George Town, Penang"),
    ("P1-SYN-02", "[DEMO] Drain blockage near Jelutong market (recurrence check)", "Blocked drain again near the junction, water pooling slowly.", "blocked_drain", "MBPP", "resolved", 5.3902, 100.3125, "Jelutong, George Town, Penang"),
    ("P1-SYN-03", "[DEMO] Flash pooling at Persiaran Gurney slip road", "Air naik paras buku lali di laluan masuk selepas hujan lebat.", "flooding", "MBPP", "in_progress", 5.4329, 100.3099, "Persiaran Gurney, Penang Island"),
    ("P1-SYN-04", "[DEMO] Low-lying road flooding at Bayan Baru industrial link", "Road flooded near traffic lights, cars slowing down to one lane.", "flooding", "MBPP", "submitted", 5.3267, 100.2839, "Bayan Baru, Penang Island"),
    ("P1-SYN-05", "[DEMO] Deep pothole along Jalan Perusahaan Perai", "Lubang besar atas jalan, bahaya untuk penunggang motosikal waktu malam.", "pothole", "MBSP", "submitted", 5.3741, 100.3982, "Jalan Perusahaan, Perai, Seberang Perai"),
    ("P1-SYN-06", "[DEMO] Edge pavement crack near Butterworth ferry approach", "Pothole forming near curb edge, mixed Malay/English report.", "pothole", "MBSP", "in_progress", 5.3976, 100.3638, "Butterworth, Seberang Perai"),
    ("P1-SYN-07", "[DEMO] Illegal furniture dumping at Sungai Dua backlane", "Ada orang buang tilam dan kotak lama tepi lorong belakang.", "illegal_dumping", "MBPP", "submitted", 5.3492, 100.2981, "Sungai Dua, Penang Island"),
    ("P1-SYN-08", "[DEMO] Construction debris pile near Bukit Mertajam", "Illegal dumping of bricks and bags beside vacant lot.", "illegal_dumping", "MBSP", "resolved", 5.3632, 100.4606, "Bukit Mertajam, Seberang Perai"),
    ("P1-SYN-09", "[DEMO] Streetlight out along Jalan Tun Dr Awang", "Lampu jalan padam dua tiang berturut-turut, gelap sangat.", "streetlight_out", "MBPP", "submitted", 5.3341, 100.2935, "Jalan Tun Dr Awang, Bayan Lepas, Penang"),
    ("P1-SYN-10", "[DEMO] Flickering lamp post near Bandar Perda", "Streetlight out intermittently near bus stop.", "streetlight_out", "MBSP", "in_progress", 5.3688, 100.4287, "Bandar Perda, Bukit Mertajam, Penang"),
    ("P1-SYN-11", "[DEMO] Strong foul smell near Tanjung Tokong outlet (review)", "Bau busuk kuat waktu petang, unclear whether drain or waste.", "bad_odour", "MBPP", "submitted", 5.4472, 100.3065, "Tanjung Tokong, Penang Island"),
    ("P1-SYN-12", "[DEMO] Odour complaint near Batu Kawan industrial edge", "Smell noticed near drainage ditch, needs manual category check.", "bad_odour", "MBSP", "submitted", 5.2584, 100.4312, "Batu Kawan, Seberang Perai"),
    ("P1-SYN-13", "[DEMO] Secondary drain pooling near Jalan Masjid Negeri", "Stagnant water in adjacent drain 25m away, possible cluster.", "blocked_drain", "MBPP", "submitted", 5.4020, 100.3036, "Jalan Masjid Negeri, George Town, Penang"),
]


def load_dsn() -> str:
    cfg = dotenv_values(ROOT / ".env")
    dsn = cfg.get("DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        raise SystemExit("DATABASE_URL not found in .env or environment.")
    params = conninfo_to_dict(dsn)
    host = params.get("host", "localhost")
    if params.get("dbname") != "civicpulse_db" or host not in ("localhost", "127.0.0.1", "::1"):
        raise SystemExit(f"Refusing to run against non-local or unexpected DB: {params.get('dbname')}@{host}")
    return dsn


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed 13 synthetic Phase 1 complaints into civicpulse_db.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing.")
    parser.add_argument("--cleanup-demo", action="store_true", help="Delete only [DEMO] rows seeded by this script.")
    args = parser.parse_args()

    dsn = load_dsn()
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM complaints")
            total_before = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM complaints WHERE COALESCE(is_demo, false) = false")
            real_before = cur.fetchone()[0]

            if args.cleanup_demo:
                if args.dry_run:
                    cur.execute("SELECT COUNT(*) FROM complaints WHERE title LIKE '[DEMO] %%'")
                    print(f"[DRY-RUN] Would remove {cur.fetchone()[0]} synthetic [DEMO] complaints.")
                    return 0
                cur.execute("DELETE FROM complaints WHERE title LIKE '[DEMO] %%'")
                print(f"Removed {cur.rowcount} synthetic [DEMO] complaints. Preserved {real_before} non-demo complaints.")
                return 0

            cur.execute("SELECT title FROM complaints WHERE title LIKE '[DEMO] %%'")
            existing_titles = {r[0] for r in cur.fetchall()}
            to_insert = [c for c in SYNTHETIC_COMPLAINTS if c[1] not in existing_titles]

            print(f"Current complaints: {total_before} (non-demo: {real_before})")
            print(f"Planned new synthetic complaints: {len(to_insert)} (already present: {len(SYNTHETIC_COMPLAINTS) - len(to_insert)})")

            if args.dry_run:
                for key, title, _, cat, council, status, *_ in to_insert:
                    print(f"  - {key}: {cat} / {council} / {status} / {title}")
                return 0

            cur.execute("SELECT user_id FROM users ORDER BY created_at ASC LIMIT 1")
            user_row = cur.fetchone()
            user_id = user_row[0] if user_row else None

            for _, title, desc, cat, council, status, lat, lon, addr in to_insert:
                cid = str(uuid.uuid4())
                cur.execute(
                    """
                    INSERT INTO complaints (
                        complaint_id, user_id, title, description, category,
                        category_state, council, council_confirmed, status,
                        latitude, longitude, address, is_demo, data_origin
                    )
                    VALUES (%s, %s, %s, %s, %s, 'suggested', %s, true, %s, %s, %s, %s, true, 'synthetic')
                    """,
                    (cid, user_id, title, desc, cat, council, status, lat, lon, addr),
                )

            cur.execute("SELECT COUNT(*) FROM complaints")
            print(f"Inserted {len(to_insert)} synthetic complaints. Total complaints now: {cur.fetchone()[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
