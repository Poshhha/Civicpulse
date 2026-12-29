"""Trusted local provisioning only. Run once using an unused email."""
import getpass
import re
from uuid import uuid4
from psycopg.errors import UniqueViolation
from backend.auth import hash_password
from backend.database import get_connection


def main():
    name = input('State administrator full name: ').strip()
    email = input('State administrator email: ').strip().lower()
    password = getpass.getpass('Password (12+ characters): ')
    confirmation = getpass.getpass('Confirm password: ')
    if not 2 <= len(name) <= 150 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise SystemExit('Invalid name or email.')
    if password != confirmation or not 12 <= len(password) <= 128:
        raise SystemExit('Passwords must match and contain 12–128 characters.')
    try:
        with get_connection() as db:
            db.execute("""INSERT INTO public.users
                (user_id,full_name,email,password_hash,role,is_active,government_scope)
                VALUES (%s,%s,%s,%s,'officer',TRUE,'STATE')""",
                (uuid4(), name, email, hash_password(password)))
    except UniqueViolation:
        raise SystemExit('Email already exists. Use a new email; no account was changed.')
    print('State administrator created. Sign in through the usual login page.')


if __name__ == '__main__':
    main()
