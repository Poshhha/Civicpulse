
import re
import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from psycopg.rows import dict_row
from psycopg.errors import UniqueViolation

from backend.database import get_connection
from backend.governance import effective_user, officer_scope
from backend.auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


def public_user(user):
    user = effective_user(user)
    return {
        "user_id": str(user["user_id"]),
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "government_scope": user.get("government_scope"),
        "is_active": user["is_active"],
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_resident(data: RegisterRequest):
    full_name = data.full_name.strip()
    email = data.email.strip().lower()

    if len(full_name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid full name."
        )

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid email address."
        )

    if len(data.password) < 12:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 12 characters."
        )

    hashed_password = hash_password(data.password)

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute("""
                    INSERT INTO public.users (
                        user_id, full_name, email, password_hash, role, is_active
                    )
                    VALUES (%s, %s, %s, %s, 'resident', TRUE)
                    RETURNING user_id, full_name, email, role, is_active;
                """, (
                    uuid4(),
                    full_name,
                    email,
                    hashed_password
                ))

                user = cursor.fetchone()

        token = create_access_token(user)

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": public_user(user),
        }

    except UniqueViolation:
        raise HTTPException(
            status_code=409,
            detail="An account with this email address already exists."
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Resident registration failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to create your account. Please try again."
        )


@router.post("/login")
def login(data: LoginRequest):
    email = data.email.strip().lower()

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute("""
                    SELECT user_id, full_name, email, password_hash,
                           role, government_scope, is_active
                    FROM public.users
                    WHERE LOWER(email) = LOWER(%s);
                """, (email,))

                user = cursor.fetchone()

        if (
            user is None
            or not user["is_active"]
            or not verify_password(data.password, user["password_hash"])
        ):
            raise HTTPException(
                status_code=401,
                detail="Incorrect email or password."
            )

        user = effective_user(user)
        if user["role"] == "officer":
            officer_scope(user)
        token = create_access_token(user)

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": public_user(user),
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Login failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to process login. Please try again."
        )


@router.get("/me")
def get_my_profile(current_user: dict = Depends(get_current_user)):
    return public_user(current_user)
