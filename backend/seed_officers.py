
import os
import logging
from uuid import uuid4
from pathlib import Path

from dotenv import load_dotenv

from backend.database import get_connection
from backend.auth import hash_password

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_officer():
    full_name = os.getenv("OFFICER_NAME")
    email = os.getenv("OFFICER_EMAIL")
    password = os.getenv("OFFICER_PASSWORD")
    council = os.getenv("OFFICER_COUNCIL", "").upper()
    if council not in ("MBPP", "MBSP"):
        raise RuntimeError("Set OFFICER_COUNCIL to MBPP or MBSP.")

    if not full_name or not email or not password:
        raise RuntimeError(
            "OFFICER_NAME, OFFICER_EMAIL and OFFICER_PASSWORD "
            "must be configured in .env"
        )

    full_name = full_name.strip()
    email = email.strip().lower()

    if len(password) < 12:
        raise RuntimeError("Officer password must contain at least 12 characters.")

    if not full_name or not email:
        raise RuntimeError("Officer name and email cannot be empty.")

    hashed_password = hash_password(password)

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT user_id, role, government_scope
                FROM public.users
                WHERE LOWER(email) = LOWER(%s);
            """, (email,))
            existing_user = cursor.fetchone()

            if existing_user:
                user_id, existing_role, scope = existing_user

                if existing_role != "officer" or scope not in (None, council):
                    raise RuntimeError(
                        "This email already belongs to a non-officer account. "
                        "Choose a different officer email."
                    )

                cursor.execute("""
                    UPDATE public.users
                    SET full_name = %s,
                        password_hash = %s,
                        government_scope = %s,
                        is_active = TRUE,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s;
                """, (full_name, hashed_password, council, user_id))

                logger.info("Existing officer account updated: %s", email)

            else:
                cursor.execute("""
                    INSERT INTO public.users (
                        user_id, full_name, email, password_hash, role, is_active, government_scope
                    )
                    VALUES (%s, %s, %s, %s, 'officer', TRUE, %s);
                """, (uuid4(), full_name, email, hashed_password, council))

                logger.info("Officer account created successfully: %s", email)

    print("\nCivicPulse AI officer setup completed.")
    print(f"Officer name: {full_name}")
    print(f"Officer email: {email}")
    print("Officer password: Configured securely.")
    print("Role: officer")


if __name__ == "__main__":
    try:
        create_officer()
    except Exception:
        logger.exception("Officer account setup failed.")
        raise SystemExit(1)
