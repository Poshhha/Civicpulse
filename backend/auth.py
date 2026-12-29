
import os
import logging
from pathlib import Path
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash
from psycopg.rows import dict_row

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from backend.database import get_connection
from backend.governance import effective_user, officer_scope


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
)

if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from .env")

password_hash = PasswordHash.recommended()

bearer_scheme = HTTPBearer(auto_error=False)


# --------------------------------------------------
# PASSWORD HASHING
# --------------------------------------------------

def hash_password(password: str) -> str:
    """Securely hash a password."""
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a password against its stored hash."""
    return password_hash.verify(password, hashed_password)


# --------------------------------------------------
# JWT TOKEN GENERATION
# --------------------------------------------------

def create_access_token(user: dict) -> str:
    """Create a signed JWT access token."""

    now = datetime.now(timezone.utc)

    expiration = now + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user["user_id"]),
        "iat": now,
        "exp": expiration,
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


# --------------------------------------------------
# CURRENT USER AUTHENTICATION
# --------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    )
):
    """Validate the JWT and retrieve the active database user."""

    authentication_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise authentication_error

    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if not user_id:
            raise authentication_error

    except jwt.InvalidTokenError:
        raise authentication_error

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:

                cursor.execute(
                    """
                    SELECT
                        user_id,
                        full_name,
                        email,
                        role,
                        government_scope,
                        is_active,
                        created_at
                    FROM public.users
                    WHERE user_id = %s;
                    """,
                    (user_id,)
                )

                user = cursor.fetchone()

        if user is None or not user["is_active"]:
            raise authentication_error

        user = effective_user(user)
        if user["role"] == "officer":
            officer_scope(user)
        return user

    except HTTPException:
        raise

    except Exception:
        logger.exception("User authentication database error.")

        raise HTTPException(
            status_code=500,
            detail="Unable to verify user authentication."
        )


# --------------------------------------------------
# ROLE-BASED ACCESS CONTROL
# --------------------------------------------------

def require_role(*allowed_roles: str):
    """Restrict an endpoint to specified user roles."""

    def role_checker(
        current_user: dict = Depends(get_current_user)
    ):

        if current_user["role"] not in allowed_roles or (
            current_user["role"] == "state_admin" and current_user.get("government_scope") != "STATE"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource."
            )

        if current_user["role"] == "officer":
            officer_scope(current_user)
        return current_user

    return role_checker
