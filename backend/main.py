
import logging
import asyncio
import os
from contextlib import asynccontextmanager
from starlette.concurrency import run_in_threadpool
from pydantic import Field
from backend import referrals
from pathlib import Path
from io import BytesIO
from PIL import Image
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
    Request,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.database import get_connection
from backend.privacy import (
    sanitize_image_bytes,
    generate_tracking_token,
    hash_tracking_token,
    mask_complaint_for_role,
    rate_limiter,
)
from backend.auth_routes import router as auth_router
from backend.auth import get_current_user, require_role
from backend.governance import officer_scope
from backend.routing import resolve_region
from backend.ai_routes import router as ai_router
from backend.complaint_activity import router as complaint_activity_router


# --------------------------------------------------
# LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

async def mail_loop():
    while True:
        try:
            if await run_in_threadpool(referrals.dispatch_one):
                continue
        except Exception as error:
            logger.warning("Outbox worker unavailable (%s)", type(error).__name__)
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    worker = asyncio.create_task(mail_loop()) if os.getenv("CP_OUTBOX") == "1" else None
    try:
        yield
    finally:
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)


app = FastAPI(
    lifespan=lifespan,
    title="CivicPulse AI",
    description="Intelligent Civic Complaint Management System",
    version="1.0.0"
)

from backend.admin_routes import router as admin_router
app.include_router(admin_router)
app.include_router(auth_router)
app.include_router(referrals.router)
app.include_router(ai_router)
app.include_router(complaint_activity_router)

from backend.officer_workspace import router as workspace_router
app.include_router(workspace_router)
from backend.complaint_messages import router as complaint_messages_router
from backend.notifications import router as notifications_router, notify_active_officers, notify_complaint_owner
from backend.resident_feedback import router as resident_feedback_router, officer_router as officer_feedback_router
app.include_router(complaint_messages_router)
app.include_router(notifications_router)
app.include_router(resident_feedback_router)
app.include_router(officer_feedback_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_methods=["*"],
    allow_headers=["*"]
)


# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]

UPLOAD_DIR = Path(os.getenv("CP_STORAGE_ROOT", ROOT)) / "uploads" / "complaints"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

Category = Literal[
    "blocked_drain",
    "flooding",
    "pothole",
    "illegal_dumping",
    "streetlight_out",
    "bad_odour"
]

Region = Literal["island", "mainland"]
Council = Literal["MBPP", "MBSP"]

ComplaintStatus = Literal[
    "submitted",
    "under_review",
    "awaiting_resident_response",
    "in_progress",
    "resolved",
    "rejected"
]

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp"
}

MAX_IMAGE_SIZE = 5 * 1024 * 1024


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class StatusUpdate(BaseModel):
    status: ComplaintStatus
    approval: str | None = None
    report_reviewed: bool = False
    referral_note: str = Field('', max_length=1000)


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
            "demo": os.getenv("CP_DEMO") == "1",
            "ai_ready": False
        }

    except psycopg.Error:
        logger.exception("Database health check failed.")

        raise HTTPException(
            status_code=500,
            detail="Database connection failed."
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
    )
):

    try:
        with get_connection() as connection:

            with connection.cursor(row_factory=dict_row) as cursor:

                if current_user["role"] == "officer":

                    cursor.execute("""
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
                            category_state, detected_category, council_confirmed, department_code, is_demo, reporting_mode, is_anonymous,
                            created_at,
                            updated_at,
                            resolved_at
                        FROM complaints
                        WHERE data_origin IN ('resident_submission','municipal_record','synthetic') AND council = %s
                        ORDER BY created_at DESC;
                    """, (officer_scope(current_user),))

                else:

                    cursor.execute("""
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
                            category_state, detected_category, council_confirmed, department_code, is_demo, reporting_mode, is_anonymous,
                            created_at,
                            updated_at,
                            resolved_at
                        FROM complaints
                        WHERE user_id = %s AND data_origin IN ('resident_submission','municipal_record')
                        ORDER BY created_at DESC;
                    """, (current_user["user_id"],))

                complaints = cursor.fetchall()

        return complaints

    except psycopg.Error:
        logger.exception("Unable to retrieve complaints.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve complaints from the database."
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
    )
):

    try:
        with get_connection() as connection:

            with connection.cursor(row_factory=dict_row) as cursor:

                if current_user["role"] == "officer":

                    cursor.execute("""
                        SELECT
                            complaint_id, user_id, title, description, category,
                            latitude, longitude, address, region, council,
                            image_path, status, data_origin,
                            category_state, detected_category, council_confirmed, department_code, is_demo,
                            reporting_mode, is_anonymous, sharing_consent_at,
                            created_at, updated_at, resolved_at
                        FROM complaints
                        WHERE complaint_id = %s AND council = %s AND data_origin IN ('resident_submission','municipal_record','synthetic');
                    """, (complaint_id, officer_scope(current_user)))

                else:

                    cursor.execute("""
                        SELECT
                            complaint_id, user_id, title, description, category,
                            latitude, longitude, address, region, council,
                            image_path, status, data_origin,
                            category_state, detected_category, council_confirmed, department_code, is_demo,
                            reporting_mode, is_anonymous, sharing_consent_at,
                            created_at, updated_at, resolved_at
                        FROM complaints
                        WHERE complaint_id = %s AND data_origin IN ('resident_submission','municipal_record')
                        AND user_id = %s;
                    """, (
                        complaint_id,
                        current_user["user_id"]
                    ))

                complaint = cursor.fetchone()

        if complaint is None:
            raise HTTPException(
                status_code=404,
                detail="Complaint not found."
            )

        return mask_complaint_for_role(complaint, current_user['role'])

    except HTTPException:
        raise

    except psycopg.Error:
        logger.exception("Unable to retrieve complaint.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve complaint from the database."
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
    )
):
    from backend import officer_workspace

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                if current_user["role"] == "officer":
                    cursor.execute(
                        "SELECT image_path FROM complaints WHERE complaint_id = %s AND council = %s AND data_origin IN ('resident_submission','municipal_record','synthetic');",
                        (complaint_id, officer_scope(current_user))
                    )
                else:
                    cursor.execute(
                        "SELECT image_path FROM complaints WHERE complaint_id = %s AND user_id = %s AND data_origin IN ('resident_submission','municipal_record');",
                        (complaint_id, current_user["user_id"])
                    )
                row = cursor.fetchone()
    except psycopg.Error:
        logger.exception("Unable to retrieve complaint photograph metadata.")
        raise HTTPException(status_code=500, detail="Unable to retrieve photograph.")

    if row is None:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    data, media_type = officer_workspace.read_photo(
        complaint_id, row["image_path"]
    )
    return Response(content=data, media_type=media_type, headers=officer_workspace.NO_CACHE)


# --------------------------------------------------
# SUBMIT A NEW COMPLAINT
# RESIDENT ONLY
# --------------------------------------------------

@app.post("/api/complaints", status_code=201)
async def create_complaint(
    title: str = Form("", max_length=120),
    description: str = Form("", max_length=1000),
    category: Category | None = Form(None),
    sharing_consent: bool = Form(False),
    reporting_mode: Literal['normal', 'identity_protected'] = Form('normal'),

    latitude: float | None = Form(None),
    longitude: float | None = Form(None),

    address: str | None = Form(None),
    region: Region | None = Form(None),
    council: Council | None = Form(None),

    image: UploadFile | None = File(None),

    current_user: dict = Depends(
        require_role("resident")
    )
):

    generic_titles = {
        "photo report", "report", "issue", "complaint", "untitled", "no title",
    }
    raw_title = title.strip()
    raw_description = description.strip()
    meaningful_title = "" if raw_title.casefold() in generic_titles else raw_title
    if not meaningful_title and not raw_description and image is None:
        raise HTTPException(400, "Provide a photograph, description, or meaningful title.")
    title = meaningful_title or (raw_description.split("\n")[0][:100] if raw_description else "Photo report")
    description = raw_description

    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Latitude and longitude must be provided together."
        )

    if latitude is not None and not -90 <= latitude <= 90:
        raise HTTPException(
            status_code=400,
            detail="Invalid latitude."
        )

    if longitude is not None and not -180 <= longitude <= 180:
        raise HTTPException(
            status_code=400,
            detail="Invalid longitude."
        )

    if latitude is not None and not (5.0 <= latitude <= 5.7 and 100.0 <= longitude <= 100.7):
        raise HTTPException(400, 'Location is outside the supported Penang area.')
    if region is not None or council is not None:
        if region and not council:
            council = {'island':'MBPP','mainland':'MBSP'}[region]
        if latitude is None or (region, council) not in {('island','MBPP'),('mainland','MBSP')}:
            raise HTTPException(400, 'Location and region/council must agree.')
    region, council = resolve_region(latitude, longitude, region)

    complaint_id = uuid4()

    image_path = None
    saved_image = None

    try:

        # SAVE UPLOADED IMAGE

        if image is not None:

            extension = ALLOWED_IMAGE_TYPES.get(
                image.content_type
            )

            if extension is None:
                raise HTTPException(
                    status_code=400,
                    detail="Only JPG, PNG and WEBP images are allowed."
                )

            image_content = await image.read(
                MAX_IMAGE_SIZE + 1
            )

            if len(image_content) > MAX_IMAGE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail="Image must not exceed 5 MB."
                )

            try:
                with Image.open(BytesIO(image_content)) as uploaded:
                    if uploaded.format != {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[extension]:
                        raise ValueError("Image format mismatch")
                    uploaded.verify()
                with Image.open(BytesIO(image_content)) as uploaded:
                    uploaded.load()
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                raise HTTPException(400, "Invalid or damaged photograph.") from None

            filename = f"{complaint_id}{extension}"

            saved_image = UPLOAD_DIR / filename

            clean_bytes = sanitize_image_bytes(image_content, extension)
            saved_image.write_bytes(clean_bytes)

            image_path = f"uploads/complaints/{filename}"

        # Save even if a local model cannot load. Explicit category is retained
        # for legacy clients. New resident submissions use automatic review.
        detected = None
        state = 'legacy'
        if category is None:
            from backend.ai_service import classify_submission
            photo = await run_in_threadpool(classify_submission, dict(
                complaint_id=complaint_id, image_path=image_path, title=title, description=description, category=None))
            detected = photo.get('category')
            state = 'review'
            if detected and not photo.get('review_required', True):
                category, state = detected, 'suggested'
        # INSERT COMPLAINT WITH RESIDENT USER ID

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
                        data_origin, category_state, detected_category, sharing_consent_at,
                        reporting_mode, is_anonymous
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        'submitted',
                        'resident_submission', %s, %s, CASE WHEN %s THEN clock_timestamp() END,
                        %s, FALSE
                    )
                    RETURNING complaint_id, user_id, title, description, category, latitude, longitude, address, region, council, image_path, status, data_origin, category_state, detected_category, council_confirmed, department_code, is_demo, reporting_mode, is_anonymous, sharing_consent_at, created_at, updated_at, resolved_at;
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
                        image_path, state, detected,
                        False if reporting_mode == 'identity_protected' else sharing_consent,
                        reporting_mode,
                    )
                )

                new_complaint = cursor.fetchone()
                notify_complaint_owner(cursor, complaint_id, 'new_complaint', 'Complaint submitted', 'Your complaint has been submitted.')
                notify_active_officers(cursor, complaint_id, 'new_complaint', 'New complaint received', 'A complaint requires review.')

        logger.info("Resident complaint submitted.")

        return {
            "message": "Complaint submitted successfully.",
            "complaint": new_complaint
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
            detail="Complaint submission failed. Please try again."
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
    )
):

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    "SELECT * FROM public.complaints WHERE complaint_id = %s AND council = %s AND data_origin IN ('resident_submission','municipal_record') FOR UPDATE;",
                    (complaint_id, officer_scope(current_user)),
                )
                current = cursor.fetchone()
                if current is None:
                    raise HTTPException(404, "Complaint not found.")

                if update.approval is not None or update.report_reviewed:
                    if update.status != 'in_progress':
                        raise HTTPException(409, 'Approval requires In Progress.')
                    referrals.enqueue(cursor, current, current_user, update)
                changed = current['status'] != update.status
                updated_complaint = current
                if changed:
                    cursor.execute(
                        """
                        UPDATE public.complaints AS c
                        SET status = %s,
                            updated_at = transition.changed_at,
                            resolved_at = CASE WHEN %s = 'resolved'
                                THEN COALESCE(c.resolved_at, transition.changed_at)
                                ELSE NULL
                            END
                        FROM (SELECT clock_timestamp() AS changed_at) AS transition
                        WHERE c.complaint_id = %s
                        RETURNING c.*;
                        """,
                        (update.status, update.status, complaint_id),
                    )
                    updated_complaint = cursor.fetchone()
                    # Phase 5 deployments can still update status until Phase 6 is applied.
                    cursor.execute(
                        "SELECT to_regclass('public.complaint_status_history') IS NOT NULL AS history_enabled;"
                    )
                    if cursor.fetchone()['history_enabled']:
                        cursor.execute(
                            """
                            INSERT INTO public.complaint_status_history
                                (history_id, complaint_id, previous_status, new_status, changed_by, changed_at)
                            VALUES (%s, %s, %s, %s, %s, %s);
                            """,
                            (uuid4(), complaint_id, current['status'], updated_complaint['status'],
                             current_user['user_id'], updated_complaint['updated_at']),
                        )

                if changed:
                    notify_complaint_owner(cursor, complaint_id, 'status_update', 'Complaint status updated', 'Your complaint status is now ' + update.status.replace('_', ' ') + '.')

        return {
            "message": "Complaint status updated successfully." if changed else "Complaint status is unchanged.",
            "complaint": mask_complaint_for_role(updated_complaint, current_user["role"]),
            "changed": changed,
        }

    except HTTPException:
        raise

    except psycopg.errors.UndefinedTable as error:
        logger.warning("A required table is missing during a complaint status update.")
        raise HTTPException(503, "Complaint status history is temporarily unavailable.") from error

    except psycopg.Error as error:
        logger.warning("Unable to update complaint status (SQLSTATE %s).", error.sqlstate)
        raise HTTPException(500, "Unable to update complaint status.") from error


class AnonymousLookupRequest(BaseModel):
    tracking_token: str = Field(min_length=16, max_length=128)
    reference_code: UUID


@app.post("/api/complaints/anonymous", status_code=201)
async def create_anonymous_complaint(
    request: Request,
    title: str = Form("", max_length=120),
    description: str = Form("", max_length=1000),
    category: Category | None = Form(None),
    latitude: float | None = Form(None),
    longitude: float | None = Form(None),
    address: str | None = Form(None),
    region: Region | None = Form(None),
    council: Council | None = Form(None),
    image: UploadFile | None = File(None),
):
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow("anon_submit", client_ip, limit=5, window_seconds=300):
        raise HTTPException(429, "Too many anonymous submissions. Please wait before trying again.")

    generic_titles = {"photo report", "report", "issue", "complaint", "untitled", "no title"}
    raw_title = title.strip()
    raw_description = description.strip()
    meaningful_title = "" if raw_title.casefold() in generic_titles else raw_title
    if not meaningful_title and not raw_description and image is None:
        raise HTTPException(400, "Provide a photograph, description, or meaningful title.")
    title = meaningful_title or (raw_description.split("\n")[0][:100] if raw_description else "Photo report")
    description = raw_description

    if latitude is None or longitude is None or not (address or "").strip():
        raise HTTPException(400, "A Penang location and address are required.")
    if latitude is not None and not (5.0 <= latitude <= 5.7 and 100.0 <= longitude <= 100.7):
        raise HTTPException(400, "Location is outside the supported Penang area.")
    if region is not None or council is not None:
        if region and not council:
            council = {'island':'MBPP','mainland':'MBSP'}[region]
        if latitude is None or (region, council) not in {('island','MBPP'),('mainland','MBSP')}:
            raise HTTPException(400, 'Location and region/council must agree.')
    region, council = resolve_region(latitude, longitude, region)

    complaint_id = uuid4()
    plain_token, token_hash = generate_tracking_token()
    image_path = None
    saved_image = None

    try:
        if image is not None:
            extension = ALLOWED_IMAGE_TYPES.get(image.content_type)
            if extension is None:
                raise HTTPException(400, "Only JPG, PNG and WEBP images are allowed.")
            image_content = await image.read(MAX_IMAGE_SIZE + 1)
            if len(image_content) > MAX_IMAGE_SIZE:
                raise HTTPException(400, "Image must not exceed 5 MB.")
            try:
                with Image.open(BytesIO(image_content)) as uploaded:
                    if uploaded.format != {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[extension]:
                        raise ValueError("Image format mismatch")
                    uploaded.verify()
                clean_bytes = sanitize_image_bytes(image_content, extension)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                raise HTTPException(400, "Invalid or damaged photograph.") from None

            filename = f"{complaint_id}{extension}"
            saved_image = UPLOAD_DIR / filename
            saved_image.write_bytes(clean_bytes)
            image_path = f"uploads/complaints/{filename}"

        detected = None
        state = "legacy"
        if category is None:
            from backend.ai_service import classify_submission
            photo = await run_in_threadpool(
                classify_submission,
                dict(complaint_id=complaint_id, image_path=image_path, title=title, description=description, category=None),
            )
            detected = photo.get("category")
            state = "review"
            if detected and not photo.get("review_required", True):
                category, state = detected, "suggested"

        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    INSERT INTO complaints (
                        complaint_id, user_id, title, description, category,
                        latitude, longitude, address, region, council,
                        image_path, status, data_origin, category_state,
                        detected_category, sharing_consent_at,
                        reporting_mode, is_anonymous, tracking_token_hash
                    )
                    VALUES (
                        %s, NULL, %s, %s, %s,
                        %s, %s, %s, %s, %s,
                        %s, 'submitted', 'resident_submission', %s,
                        %s, NULL,
                        'anonymous', TRUE, %s
                    )
                    RETURNING complaint_id, title, description, category, region, council,
                              status, reporting_mode, is_anonymous, created_at;
                    """,
                    (
                        complaint_id, title.strip(), description.strip(), category,
                        latitude, longitude, address, region, council,
                        image_path, state, detected, token_hash,
                    ),
                )
                created = cursor.fetchone()
                notify_active_officers(cursor, complaint_id, 'new_complaint', 'New complaint received', 'A complaint requires review.')
    except HTTPException:
        if saved_image is not None and saved_image.exists():
            saved_image.unlink(missing_ok=True)
        raise
    except psycopg.Error:
        if saved_image is not None and saved_image.exists():
            saved_image.unlink(missing_ok=True)
        logger.exception("Unable to save anonymous complaint.")
        raise HTTPException(500, "Unable to save anonymous complaint.")

    return {
        "message": "Anonymous complaint submitted. Save your tracking token now; it will not be shown again.",
        "tracking_token": plain_token,
        "reference_code": str(complaint_id),
        "complaint": created,
    }


@app.post("/api/complaints/anonymous/lookup")
def lookup_anonymous_complaint(body: AnonymousLookupRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow("anon_lookup", client_ip, limit=20, window_seconds=300):
        raise HTTPException(429, "Too many lookup attempts. Please wait before trying again.")

    token = (body.tracking_token or "").strip()
    if len(token) < 16 or len(token) > 128:
        raise HTTPException(400, "Enter a valid tracking token.")

    token_hash = hash_tracking_token(token)
    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT complaint_id, title, category, region, council,
                           status, reporting_mode, is_anonymous, created_at, updated_at, resolved_at
                    FROM complaints
                    WHERE tracking_token_hash = %s AND complaint_id = %s AND is_anonymous = TRUE;
                    """,
                    (token_hash, body.reference_code),
                )
                complaint = cursor.fetchone()
                if complaint is None:
                    raise HTTPException(404, "No anonymous complaint matched this tracking token.")
                cursor.execute(
                    """
                    SELECT previous_status, new_status, changed_at
                    FROM public.complaint_status_history
                    WHERE complaint_id = %s
                    ORDER BY changed_at, history_id;
                    """,
                    (complaint["complaint_id"],),
                )
                history = cursor.fetchall()
    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("Unable to look up anonymous complaint.")
        raise HTTPException(500, "Unable to look up complaint status.")

    return {"complaint": complaint, "status_history": history}


@app.post("/api/complaints/anonymous/photo")
def anonymous_photo(body: AnonymousLookupRequest, request: Request):
    from backend import officer_workspace
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow("anon_photo", ip, limit=20, window_seconds=300):
        raise HTTPException(429, "Too many requests.")
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SELECT complaint_id, image_path FROM complaints WHERE complaint_id=%s AND tracking_token_hash=%s AND is_anonymous=TRUE", (body.reference_code, hash_tracking_token(body.tracking_token.strip())))
        row = cursor.fetchone()
    if not row or not row['image_path']:
        raise HTTPException(404, "Photograph not found.")
    data, media_type = officer_workspace.read_photo(row['complaint_id'], row['image_path'])
    return Response(content=data, media_type=media_type, headers=officer_workspace.NO_CACHE)
