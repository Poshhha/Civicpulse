
import logging
from pathlib import Path
from uuid import UUID, uuid4
from typing import Literal

import psycopg
from psycopg.rows import dict_row

from fastapi import (
    FastAPI,
    HTTPException,
    UploadFile,
    File,
    Form,
    Depends,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.database import get_connection
from backend.auth_routes import router as auth_router
from backend.auth import get_current_user, require_role
from backend.ai_routes import router as ai_router
from backend.complaint_activity import router as complaint_activity_router
from backend.complaint_messages import router as complaint_messages_router
from backend.officer_workspace import router as workspace_router
from backend.notifications import (
    router as notifications_router,
    create_notification,
    notify_complaint_owner,
    notify_active_officers,
)
from backend.resident_feedback import (
    router as resident_feedback_router,
    officer_router as officer_feedback_router,

)


# --------------------------------------------------
# LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

app = FastAPI(
    title="CivicPulse AI",
    description="Intelligent Civic Complaint Management System",
    version="1.0.0",
)

app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(complaint_activity_router)
app.include_router(complaint_messages_router)
app.include_router(workspace_router)
app.include_router(notifications_router)
app.include_router(resident_feedback_router)
app.include_router(officer_feedback_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://10.80.149.241:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]

UPLOAD_DIR = ROOT / "uploads" / "complaints"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

Category = Literal[
    "blocked_drain",
    "flooding",
    "pothole",
    "illegal_dumping",
    "streetlight_out",
    "bad_odour",
]

Region = Literal["island", "mainland"]
Council = Literal["MBPP", "MBSP"]

ComplaintStatus = Literal[
    "submitted",
    "under_review",
    "awaiting_resident_response",
    "in_progress",
    "resolved",
    "rejected",
]

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

MAX_IMAGE_SIZE = 5 * 1024 * 1024

# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class StatusUpdate(BaseModel):
    status: ComplaintStatus


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/api/health")
def health():
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")

        return {
            "status": "ok",
            "database": "connected",
            "ai_ready": False,
        }

    except psycopg.Error:
        logger.exception("Database health check failed.")

        raise HTTPException(
            status_code=500,
            detail="Database connection failed.",
        )


# --------------------------------------------------
# GET COMPLAINTS
# RESIDENT: OWN COMPLAINTS ONLY
# OFFICER: ALL COMPLAINTS
# --------------------------------------------------

@app.get("/api/complaints")
def get_complaints(
    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:

                if current_user["role"] == "officer":
                    cursor.execute(
                        """
                        SELECT
                            complaint_id,
                            title,
                            description,
                            category,
                            latitude,
                            longitude,
                            address,
                            region,
                            council,
                            image_path,
                            status,
                            data_origin,
                            created_at,
                            updated_at,
                            resolved_at
                        FROM complaints
                        ORDER BY created_at DESC;
                        """
                    )

                else:
                    cursor.execute(
                        """
                        SELECT
                            complaint_id,
                            title,
                            description,
                            category,
                            latitude,
                            longitude,
                            address,
                            region,
                            council,
                            image_path,
                            status,
                            data_origin,
                            created_at,
                            updated_at,
                            resolved_at
                        FROM complaints
                        WHERE user_id = %s
                        ORDER BY created_at DESC;
                        """,
                        (current_user["user_id"],),
                    )

                complaints = cursor.fetchall()

        return complaints

    except psycopg.Error:
        logger.exception("Unable to retrieve complaints.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve complaints from the database.",
        )


# --------------------------------------------------
# GET A SINGLE COMPLAINT
# RESIDENT: OWN COMPLAINT ONLY
# OFFICER: ANY COMPLAINT
# --------------------------------------------------

@app.get("/api/complaints/{complaint_id}")
def get_complaint(
    complaint_id: UUID,
    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:

                if current_user["role"] == "officer":
                    cursor.execute(
                        """
                        SELECT *
                        FROM complaints
                        WHERE complaint_id = %s;
                        """,
                        (complaint_id,),
                    )

                else:
                    cursor.execute(
                        """
                        SELECT *
                        FROM complaints
                        WHERE complaint_id = %s
                          AND user_id = %s;
                        """,
                        (
                            complaint_id,
                            current_user["user_id"],
                        ),
                    )

                complaint = cursor.fetchone()

        if complaint is None:
            raise HTTPException(
                status_code=404,
                detail="Complaint not found.",
            )

        return complaint

    except HTTPException:
        raise

    except psycopg.Error:
        logger.exception("Unable to retrieve complaint.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve complaint from the database.",
        )


# --------------------------------------------------
# GET COMPLAINT PHOTOGRAPH
# RESIDENT: OWN COMPLAINT ONLY
# OFFICER: ANY COMPLAINT
# --------------------------------------------------

@app.get("/api/complaints/{complaint_id}/photo")
def get_complaint_photo(
    complaint_id: UUID,
    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    from backend import officer_workspace

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:

                if current_user["role"] == "officer":
                    cursor.execute(
                        """
                        SELECT image_path
                        FROM complaints
                        WHERE complaint_id = %s;
                        """,
                        (complaint_id,),
                    )

                else:
                    cursor.execute(
                        """
                        SELECT image_path
                        FROM complaints
                        WHERE complaint_id = %s
                          AND user_id = %s;
                        """,
                        (
                            complaint_id,
                            current_user["user_id"],
                        ),
                    )

                row = cursor.fetchone()

    except psycopg.Error:
        logger.exception(
            "Unable to retrieve complaint photograph metadata."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve photograph.",
        )

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Complaint not found.",
        )

    data, media_type = officer_workspace.read_photo(
        complaint_id,
        row["image_path"],
        root=officer_workspace.ROOT,
    )

    return Response(
        content=data,
        media_type=media_type,
        headers=officer_workspace.NO_CACHE,
    )


# --------------------------------------------------
# SUBMIT A NEW COMPLAINT
# RESIDENT ONLY
# --------------------------------------------------

@app.post("/api/complaints", status_code=201)
async def create_complaint(
    title: str = Form(...),
    description: str = Form(...),
    category: Category = Form(...),

    latitude: float | None = Form(None),
    longitude: float | None = Form(None),

    address: str | None = Form(None),
    region: Region | None = Form(None),
    council: Council | None = Form(None),

    image: UploadFile | None = File(None),

    current_user: dict = Depends(
        require_role("resident")
    ),
):
    if not title.strip():
        raise HTTPException(
            status_code=400,
            detail="Complaint title cannot be empty.",
        )

    if not description.strip():
        raise HTTPException(
            status_code=400,
            detail="Complaint description cannot be empty.",
        )

    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Latitude and longitude must be provided together.",
        )

    if latitude is not None and not -90 <= latitude <= 90:
        raise HTTPException(
            status_code=400,
            detail="Invalid latitude.",
        )

    if longitude is not None and not -180 <= longitude <= 180:
        raise HTTPException(
            status_code=400,
            detail="Invalid longitude.",
        )

    if latitude is not None and not (
        5.0 <= latitude <= 5.7
        and 100.0 <= longitude <= 100.7
    ):
        raise HTTPException(
            status_code=400,
            detail="Location is outside the supported Penang area.",
        )

    if region is not None or council is not None:
        if latitude is None or (
            region,
            council,
        ) not in {
            ("island", "MBPP"),
            ("mainland", "MBSP"),
        }:
            raise HTTPException(
                status_code=400,
                detail="Location and region/council must agree.",
            )

    complaint_id = uuid4()

    image_path = None
    saved_image = None

    try:
        if image is not None:
            extension = ALLOWED_IMAGE_TYPES.get(
                image.content_type
            )

            if extension is None:
                raise HTTPException(
                    status_code=400,
                    detail="Only JPG, PNG and WEBP images are allowed.",
                )

            image_content = await image.read(
                MAX_IMAGE_SIZE + 1
            )

            if len(image_content) > MAX_IMAGE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail="Image must not exceed 5 MB.",
                )

            filename = f"{complaint_id}{extension}"
            saved_image = UPLOAD_DIR / filename
            saved_image.write_bytes(image_content)

            image_path = f"uploads/complaints/{filename}"

        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO complaints (
                        complaint_id,
                        user_id,
                        title,
                        description,
                        category,
                        latitude,
                        longitude,
                        address,
                        region,
                        council,
                        image_path,
                        status,
                        data_origin
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        'submitted',
                        'resident_submission'
                    )
                    RETURNING *;
                    """,
                    (
                        complaint_id,
                        current_user["user_id"],
                        title.strip(),
                        description.strip(),
                        category,
                        latitude,
                        longitude,
                        address,
                        region,
                        council,
                        image_path,
                    ),
                )

                new_complaint = cursor.fetchone()

                # Notify the resident about successful submission.
                create_notification(
                    cursor,
                    current_user["user_id"],
                    complaint_id,
                    "complaint_submitted",
                    "Complaint submitted successfully",
                    f'Your complaint "{title.strip()}" has been submitted.',
                )

                # Notify all active officers about the new complaint.
                notify_active_officers(
                    cursor,
                    complaint_id,
                    "new_complaint",
                    "New complaint received",
                    f'A new complaint "{title.strip()}" requires review.',
                )

        logger.info(
            "Complaint submitted by resident %s: %s",
            current_user["user_id"],
            complaint_id,
        )

        return {
            "message": "Complaint submitted successfully.",
            "complaint": new_complaint,
        }

    except HTTPException:
        if saved_image and saved_image.exists():
            saved_image.unlink()
        raise

    except Exception:
        logger.exception("Complaint submission failed.")

        if saved_image and saved_image.exists():
            saved_image.unlink()

        raise HTTPException(
            status_code=500,
            detail="Complaint submission failed. Please try again.",
        )

    finally:
        if image is not None:
            await image.close()


# --------------------------------------------------
# UPDATE COMPLAINT STATUS
# OFFICER ONLY
# --------------------------------------------------

@app.patch("/api/complaints/{complaint_id}/status")
def update_complaint_status(
    complaint_id: UUID,
    update: StatusUpdate,
    current_user: dict = Depends(
        require_role("officer")
    ),
):
    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM public.complaints
                    WHERE complaint_id = %s
                    FOR UPDATE;
                    """,
                    (complaint_id,),
                )

                current = cursor.fetchone()

                if current is None:
                    raise HTTPException(
                        404,
                        "Complaint not found.",
                    )

                changed = current["status"] != update.status
                updated_complaint = current

                if changed:
                    cursor.execute(
                        """
                        UPDATE public.complaints AS c
                        SET
                            status = %s,
                            updated_at = transition.changed_at,
                            resolved_at = CASE
                                WHEN %s = 'resolved'
                                THEN COALESCE(
                                    c.resolved_at,
                                    transition.changed_at
                                )
                                ELSE NULL
                            END
                        FROM (
                            SELECT clock_timestamp() AS changed_at
                        ) AS transition
                        WHERE c.complaint_id = %s
                        RETURNING c.*;
                        """,
                        (
                            update.status,
                            update.status,
                            complaint_id,
                        ),
                    )

                    updated_complaint = cursor.fetchone()

                    cursor.execute(
                        """
                        SELECT
                            to_regclass(
                                'public.complaint_status_history'
                            ) IS NOT NULL AS history_enabled;
                        """
                    )

                    if cursor.fetchone()["history_enabled"]:
                        cursor.execute(
                            """
                            INSERT INTO public.complaint_status_history (
                                history_id,
                                complaint_id,
                                previous_status,
                                new_status,
                                changed_by,
                                changed_at
                            )
                            VALUES (%s, %s, %s, %s, %s, %s);
                            """,
                            (
                                uuid4(),
                                complaint_id,
                                current["status"],
                                updated_complaint["status"],
                                current_user["user_id"],
                                updated_complaint["updated_at"],
                            ),
                        )

                    # Notify the resident about the status change.
                    status_messages = {
                        "under_review": (
                            "Complaint under review",
                            "Your complaint is now being reviewed by an officer.",
                        ),
                        "awaiting_resident_response": (
                            "More information required",
                            "An officer needs additional information from you.",
                        ),
                        "in_progress": (
                            "Complaint in progress",
                            "Work has started on your complaint.",
                        ),
                        "resolved": (
                            "Complaint resolved",
                            "Your complaint has been marked as resolved.",
                        ),
                        "rejected": (
                            "Complaint rejected",
                            "Your complaint has been marked as rejected.",
                        ),
                        "submitted": (
                            "Complaint status updated",
                            "Your complaint status has been updated to submitted.",
                        ),
                    }

                    notification_title, notification_message = (
                        status_messages[update.status]
                    )

                    notify_complaint_owner(
                        cursor,
                        complaint_id,
                        "status_update",
                        notification_title,
                        notification_message,
                    )

        return {
            "message": (
                "Complaint status updated successfully."
                if changed
                else "Complaint status is unchanged."
            ),
            "complaint": updated_complaint,
            "changed": changed,
        }

    except HTTPException:
        raise

    except psycopg.errors.UndefinedTable as error:
        logger.warning(
            "A required table is missing during a complaint status update."
        )

        raise HTTPException(
            503,
            "Complaint status history is temporarily unavailable.",
        ) from error

    except psycopg.Error as error:
        logger.warning(
            "Unable to update complaint status (SQLSTATE %s).",
            error.sqlstate,
        )

        raise HTTPException(
            500,
            "Unable to update complaint status.",
        ) from error
