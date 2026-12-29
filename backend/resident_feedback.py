
import logging
from uuid import UUID, uuid4

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from backend.auth import require_role
from backend.governance import officer_scope
from backend.privacy import is_identity_protected
from backend.database import get_connection


router = APIRouter(
    prefix="/api/resident/feedback",
    tags=["Resident feedback"]
)

officer_router = APIRouter(
    prefix="/api/officer/feedback",
    tags=["Officer feedback"]
)

resident = require_role("resident")
officer = require_role("officer")

logger = logging.getLogger(__name__)

NO_STORE = {"Cache-Control": "no-store"}


class FeedbackCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    feedback_text: str | None = Field(default=None, max_length=2000)


def database_error(error):
    logger.warning(
        "Resident feedback database operation failed (SQLSTATE %s).",
        error.sqlstate
    )
    return HTTPException(
        503,
        "Resident feedback is temporarily unavailable.",
        headers=NO_STORE
    )


@router.get("/{complaint_id}")
def get_feedback(
    complaint_id: UUID,
    response: Response,
    current_user: dict = Depends(resident)
):
    response.headers.update(NO_STORE)

    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    f.feedback_id,
                    f.complaint_id,
                    f.rating,
                    f.feedback_text,
                    f.submitted_at
                FROM public.resident_feedback f
                JOIN public.complaints c
                    ON c.complaint_id = f.complaint_id
                WHERE f.complaint_id = %s
                  AND c.user_id = %s AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')
                """,
                (complaint_id, current_user["user_id"])
            )
            feedback = cur.fetchone()

            if feedback is None:
                cur.execute(
                    """
                    SELECT complaint_id
                    FROM public.complaints
                    WHERE complaint_id = %s
                      AND user_id = %s AND NOT is_anonymous AND data_origin IN ('resident_submission','municipal_record')
                    """,
                    (complaint_id, current_user["user_id"])
                )
                complaint = cur.fetchone()

                if complaint is None:
                    raise HTTPException(
                        404,
                        "Complaint not found.",
                        headers=NO_STORE
                    )

    except HTTPException:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error

    return feedback


@router.post("/{complaint_id}", status_code=201)
def submit_feedback(
    complaint_id: UUID,
    body: FeedbackCreate,
    response: Response,
    current_user: dict = Depends(resident)
):
    response.headers.update(NO_STORE)

    feedback_text = (
        body.feedback_text.strip()
        if body.feedback_text
        else None
    )

    if feedback_text == "":
        feedback_text = None

    if feedback_text and "\x00" in feedback_text:
        raise HTTPException(
            422,
            "Feedback contains invalid characters.",
            headers=NO_STORE
        )

    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT status
                FROM public.complaints
                WHERE complaint_id = %s
                  AND user_id = %s AND NOT is_anonymous AND data_origin IN ('resident_submission','municipal_record') FOR UPDATE
                """,
                (complaint_id, current_user["user_id"])
            )
            complaint = cur.fetchone()

            if complaint is None:
                raise HTTPException(
                    404,
                    "Complaint not found.",
                    headers=NO_STORE
                )

            if complaint["status"] != "resolved":
                raise HTTPException(
                    409,
                    "Feedback can only be submitted for resolved complaints.",
                    headers=NO_STORE
                )

            cur.execute(
                """
                INSERT INTO public.resident_feedback (
                    feedback_id,
                    complaint_id,
                    resident_id,
                    rating,
                    feedback_text
                )
                VALUES (%s, %s, %s, %s, %s)
                RETURNING
                    feedback_id,
                    complaint_id,
                    rating,
                    feedback_text,
                    submitted_at
                """,
                (
                    uuid4(),
                    complaint_id,
                    current_user["user_id"],
                    body.rating,
                    feedback_text
                )
            )

            feedback = cur.fetchone()

    except HTTPException:
        raise
    except UniqueViolation as error:
        raise HTTPException(
            409,
            "You have already submitted feedback for this complaint.",
            headers=NO_STORE
        ) from error
    except psycopg.Error as error:
        raise database_error(error) from error

    return feedback


# OFFICER: READ-ONLY ACCESS TO RESIDENT FEEDBACK

@officer_router.get("/{complaint_id}")
def get_officer_feedback(
    complaint_id: UUID,
    response: Response,
    current_user: dict = Depends(officer)
):
    response.headers.update(NO_STORE)

    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    c.complaint_id, c.user_id, c.reporting_mode, c.is_anonymous
                FROM public.complaints c
                WHERE c.complaint_id = %s AND c.council = %s AND c.data_origin IN ('resident_submission','municipal_record') FOR UPDATE
                """,
                (complaint_id, officer_scope(current_user))
            )

            complaint = cur.fetchone()

            if complaint is None:
                raise HTTPException(
                    404,
                    "Complaint not found.",
                    headers=NO_STORE
                )

            cur.execute(
                """
                SELECT
                    f.feedback_id,
                    f.complaint_id,
                    f.resident_id,
                    f.rating,
                    f.feedback_text,
                    f.submitted_at
                FROM public.resident_feedback f
                WHERE f.complaint_id = %s
                """,
                (complaint_id,)
            )

            feedback = cur.fetchone()

    except HTTPException:
        raise
    except psycopg.Error as error:
        raise database_error(error) from error

    if feedback and is_identity_protected(complaint):
        feedback['resident_id'] = None
        feedback['reporter_identity_hidden'] = True
    return feedback
