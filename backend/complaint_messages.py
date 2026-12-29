
import logging
import os
from io import BytesIO
from PIL import Image
from backend.governance import officer_scope
from backend.privacy import is_identity_protected, sanitize_image_bytes
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
)

from backend.auth import require_role
from backend.database import get_connection
from backend.notifications import (
    notify_complaint_owner,
    notify_active_officers,
)

router = APIRouter(
    prefix="/api/complaints",
    tags=["Complaint Communication"],
)

logger = logging.getLogger(__name__)

ROOT = Path(os.getenv("CP_STORAGE_ROOT", Path(__file__).resolve().parents[1]))

MESSAGE_UPLOAD_DIR = ROOT / "uploads" / "complaint_messages"
MESSAGE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_IMAGE_SIZE = 5 * 1024 * 1024

NO_CACHE = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}


# --------------------------------------------------
# COMPLAINT ACCESS
# --------------------------------------------------

def _get_complaint(cursor, complaint_id, current_user):
    role = current_user['role']
    if role == 'officer':
        predicate, value = 'council = %s', officer_scope(current_user)
    elif role == 'resident':
        predicate, value = 'user_id = %s', current_user['user_id']
    else:
        raise HTTPException(403, 'Access denied.', headers=NO_CACHE)
    cursor.execute(f"""SELECT complaint_id, user_id, status, council, reporting_mode, is_anonymous
        FROM public.complaints WHERE complaint_id = %s AND {predicate}
        AND data_origin IN ('resident_submission','municipal_record') FOR UPDATE""", (complaint_id, value))
    complaint = cursor.fetchone()
    if complaint is None or complaint['user_id'] is None or complaint['is_anonymous']:
        raise HTTPException(404, 'Complaint communication unavailable.', headers=NO_CACHE)
    return complaint


def _mask_message(message, complaint):
    if message and message.get('sender_role') == 'resident' and is_identity_protected(complaint):
        message['sender_id'] = None
        message['sender_name'] = 'Identity withheld'
        if message.get('attachment_name'):
            message['attachment_name'] = 'evidence'
    return message


# --------------------------------------------------
# PRIVATE MESSAGE ATTACHMENT READING
# --------------------------------------------------

def _read_message_attachment(attachment_path, root=ROOT):
    if not attachment_path:
        raise HTTPException(
            404,
            "No attachment is available.",
        )

    relative = Path(attachment_path)

    if (
        len(relative.parts) != 3
        or relative.parts[0] != "uploads"
        or relative.parts[1] != "complaint_messages"
    ):
        raise HTTPException(
            404,
            "Attachment unavailable.",
        )

    filename = relative.parts[2]
    extension = Path(filename).suffix.lower()

    if extension not in {".jpg", ".png", ".webp"}:
        raise HTTPException(
            404,
            "Attachment unavailable.",
        )

    try:
        UUID(Path(filename).stem)
    except ValueError:
        raise HTTPException(
            404,
            "Attachment unavailable.",
        )

    folder = (
        root / "uploads" / "complaint_messages"
    ).resolve()

    file_path = folder / filename

    try:
        if (
            file_path.resolve().parent != folder
            or file_path.is_symlink()
        ):
            raise HTTPException(
                404,
                "Attachment unavailable.",
            )

        with file_path.open("rb") as stream:
            data = stream.read(MAX_IMAGE_SIZE + 1)

    except HTTPException:
        raise

    except OSError:
        raise HTTPException(
            404,
            "Attachment file unavailable.",
        )

    if len(data) > MAX_IMAGE_SIZE:
        raise HTTPException(
            415,
            "Invalid or unsupported attachment.",
        )

    if extension == ".jpg":
        valid = data.startswith(b"\xff\xd8\xff")
        media_type = "image/jpeg"

    elif extension == ".png":
        valid = data.startswith(b"\x89PNG\r\n\x1a\n")
        media_type = "image/png"

    else:
        valid = (
            data.startswith(b"RIFF")
            and data[8:12] == b"WEBP"
        )
        media_type = "image/webp"

    if not valid:
        raise HTTPException(
            415,
            "Invalid or unsupported attachment.",
        )

    return data, media_type


def read_message_photo(attachment_path, root=ROOT):
    """
    Read a private resident follow-up photograph
    for AI analysis.
    """
    return _read_message_attachment(
        attachment_path,
        root=root,
    )


# --------------------------------------------------
# COMPLAINT STATUS HISTORY
# --------------------------------------------------

def _change_complaint_status(
    cursor,
    complaint_id,
    previous_status,
    new_status,
    current_user,
):
    if previous_status == new_status:
        return

    cursor.execute(
        """
        UPDATE public.complaints
        SET status = %s,
            updated_at = clock_timestamp(),
            resolved_at = NULL
        WHERE complaint_id = %s
        RETURNING updated_at;
        """,
        (
            new_status,
            complaint_id,
        ),
    )

    changed = cursor.fetchone()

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
                previous_status,
                new_status,
                current_user["user_id"],
                changed["updated_at"],
            ),
        )


# --------------------------------------------------
# GET COMPLAINT MESSAGES
# --------------------------------------------------

@router.get("/{complaint_id}/messages")
def get_complaint_messages(
    complaint_id: UUID,
    response: Response,
    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    response.headers.update(NO_CACHE)

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:

                complaint = _get_complaint(
                    cursor,
                    complaint_id,
                    current_user,
                )

                cursor.execute(
                    """
                    SELECT
                        cm.message_id,
                        cm.complaint_id,
                        cm.sender_id,
                        u.full_name AS sender_name,
                        u.role AS sender_role,
                        cm.message_type,
                        cm.message_text,
                        cm.attachment_name,
                        cm.attachment_content_type,
                        cm.created_at,
                        (
                            cm.attachment_path IS NOT NULL
                        ) AS has_attachment
                    FROM public.complaint_messages cm
                    JOIN public.users u
                        ON u.user_id = cm.sender_id
                    WHERE cm.complaint_id = %s
                    ORDER BY
                        cm.created_at ASC,
                        cm.message_id ASC;
                    """,
                    (complaint_id,),
                )

                messages = cursor.fetchall()

        return [_mask_message(m, complaint) for m in messages]

    except HTTPException:
        raise

    except psycopg.Error:
        logger.exception(
            "Unable to retrieve complaint messages."
        )

        raise HTTPException(
            503,
            "Unable to retrieve complaint messages.",
        )


# --------------------------------------------------
# SEND COMPLAINT MESSAGE
# RESIDENT AND OFFICER
# --------------------------------------------------

@router.post(
    "/{complaint_id}/messages",
    status_code=201,
)
async def send_complaint_message(
    complaint_id: UUID,
    response: Response,
    message_text: str | None = Form(None),

    message_type: Literal[
        "general",
        "clarification_request",
        "resident_response",
    ] = Form("general"),

    attachment: UploadFile | None = File(None),

    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    response.headers.update(NO_CACHE)
    text_value = (message_text or "").strip()

    if not text_value and attachment is None:
        raise HTTPException(
            400,
            "Enter a message or attach a photograph.",
        )

    if len(text_value) > 10000:
        raise HTTPException(
            400,
            "Message must not exceed 10,000 characters.",
        )

    role = current_user["role"]

    # --------------------------------------------------
    # VALIDATE MESSAGE TYPE
    # --------------------------------------------------

    if role == "officer":

        if message_type == "resident_response":
            raise HTTPException(
                400,
                "Officers cannot send resident responses.",
            )

        if (
            message_type == "clarification_request"
            and not text_value
        ):
            raise HTTPException(
                400,
                "A clarification request must include an explanation.",
            )

    else:

        if message_type == "clarification_request":
            raise HTTPException(
                403,
                "Residents cannot send clarification requests.",
            )

        message_type = "resident_response"

    # --------------------------------------------------
    # PREPARE MESSAGE
    # --------------------------------------------------

    message_id = uuid4()

    saved_file = None
    attachment_path = None
    attachment_name = None
    attachment_content_type = None

    try:

        # --------------------------------------------------
        # VALIDATE AND SAVE OPTIONAL IMAGE
        # --------------------------------------------------

        if attachment is not None:

            media_type = attachment.content_type or ""

            extensions = {
                "image/jpeg": ".jpg",
                "image/png": ".png",
                "image/webp": ".webp",
            }

            extension = extensions.get(media_type)

            if extension is None:
                raise HTTPException(
                    400,
                    "Only JPG, PNG and WEBP images are allowed.",
                )

            content = await attachment.read(
                MAX_IMAGE_SIZE + 1
            )

            if len(content) > MAX_IMAGE_SIZE:
                raise HTTPException(
                    400,
                    "Image must not exceed 5 MB.",
                )

            if extension == ".jpg":
                valid = content.startswith(
                    b"\xff\xd8\xff"
                )

            elif extension == ".png":
                valid = content.startswith(
                    b"\x89PNG\r\n\x1a\n"
                )

            else:
                valid = (
                    content.startswith(b"RIFF")
                    and content[8:12] == b"WEBP"
                )

            if not valid:
                raise HTTPException(
                    400,
                    "The uploaded file is not a valid image.",
                )

            try:
                with Image.open(BytesIO(content)) as image:
                    if image.width * image.height > 12_000_000:
                        raise ValueError('Image too large')
                    if image.format != {'.jpg':'JPEG','.png':'PNG','.webp':'WEBP'}[extension]:
                        raise ValueError('Image format mismatch')
                    image.verify()
                content = sanitize_image_bytes(content, extension)
                if len(content) > MAX_IMAGE_SIZE:
                    raise ValueError('Image too large after sanitization')
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                raise HTTPException(400, 'Invalid or damaged image.', headers=NO_CACHE) from None
            attachment_name = 'evidence' + extension

            filename = f"{message_id}{extension}"

            saved_file = MESSAGE_UPLOAD_DIR / filename
            saved_file.write_bytes(content)

            attachment_path = (
                f"uploads/complaint_messages/{filename}"
            )

            attachment_content_type = media_type

        # --------------------------------------------------
        # SAVE MESSAGE AND NOTIFICATIONS
        # --------------------------------------------------

        with get_connection() as connection:

            with connection.cursor(row_factory=dict_row) as cursor:

                complaint = _get_complaint(
                    cursor,
                    complaint_id,
                    current_user,
                )

                if complaint["status"] in {
                    "resolved",
                    "rejected",
                }:
                    raise HTTPException(
                        409,
                        "This complaint is closed and cannot receive new messages.",
                    )

                # --------------------------------------------------
                # INSERT MESSAGE
                # --------------------------------------------------

                cursor.execute(
                    """
                    INSERT INTO public.complaint_messages (
                        message_id,
                        complaint_id,
                        sender_id,
                        message_type,
                        message_text,
                        attachment_path,
                        attachment_name,
                        attachment_content_type
                    )
                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s
                    );
                    """,
                    (
                        message_id,
                        complaint_id,
                        current_user["user_id"],
                        message_type,
                        text_value or None,
                        attachment_path,
                        attachment_name,
                        attachment_content_type,
                    ),
                )

                # --------------------------------------------------
                # OFFICER MESSAGE
                # --------------------------------------------------

                if role == "officer":

                    if message_type == "clarification_request":

                        # Change complaint status.
                        _change_complaint_status(
                            cursor,
                            complaint_id,
                            complaint["status"],
                            "awaiting_resident_response",
                            current_user,
                        )

                        # Notify the resident that more information
                        # is required.
                        notify_complaint_owner(
                            cursor,
                            complaint_id,
                            "clarification_request",
                            "Additional information required",
                            (
                                "An officer has requested additional "
                                "information for your complaint."
                            ),
                        )

                    else:

                        # Notify the resident about a new officer
                        # message.
                        notify_complaint_owner(
                            cursor,
                            complaint_id,
                            "new_message",
                            "New message from an officer",
                            (
                                "An officer has sent you a message "
                                "about your complaint."
                            ),
                        )

                # --------------------------------------------------
                # RESIDENT RESPONSE
                # --------------------------------------------------

                else:

                    # If the complaint was waiting for a resident
                    # response, move it back to under review.
                    if complaint["status"] == "awaiting_resident_response":

                        _change_complaint_status(
                            cursor,
                            complaint_id,
                            complaint["status"],
                            "under_review",
                            current_user,
                        )

                    # Notify officers that the resident has replied.
                    notify_active_officers(
                        cursor,
                        complaint_id,
                        "resident_response",
                        "Resident has responded",
                        (
                            "A resident has provided additional "
                            "information about a complaint."
                        ),
                    )

                    # Send a separate notification when the resident
                    # provides photographic evidence.
                    if attachment_path is not None:

                        notify_active_officers(
                            cursor,
                            complaint_id,
                            "new_evidence",
                            "New evidence uploaded",
                            (
                                "A resident has uploaded a new "
                                "photograph as supporting evidence."
                            ),
                        )

                # --------------------------------------------------
                # FETCH CREATED MESSAGE
                # --------------------------------------------------

                cursor.execute(
                    """
                    SELECT
                        cm.message_id,
                        cm.complaint_id,
                        cm.sender_id,
                        u.full_name AS sender_name,
                        u.role AS sender_role,
                        cm.message_type,
                        cm.message_text,
                        cm.attachment_name,
                        cm.attachment_content_type,
                        cm.created_at,
                        (
                            cm.attachment_path IS NOT NULL
                        ) AS has_attachment
                    FROM public.complaint_messages cm
                    JOIN public.users u
                        ON u.user_id = cm.sender_id
                    WHERE cm.message_id = %s;
                    """,
                    (message_id,),
                )

                created_message = cursor.fetchone()

        logger.info(
            "Complaint message created: complaint=%s message=%s sender=%s",
            complaint_id,
            message_id,
            None if is_identity_protected(complaint) else current_user["user_id"],
        )

        return {
            "message": "Message sent successfully.",
            "data": _mask_message(created_message, complaint),
        }

    # --------------------------------------------------
    # ERROR HANDLING
    # --------------------------------------------------

    except HTTPException:

        if saved_file and saved_file.exists():
            saved_file.unlink()

        raise

    except psycopg.Error:

        if saved_file and saved_file.exists():
            saved_file.unlink()

        logger.exception(
            "Unable to save complaint message."
        )

        raise HTTPException(
            503,
            "Unable to send your message. Please try again.",
        )

    except Exception:

        if saved_file and saved_file.exists():
            saved_file.unlink()

        logger.exception(
            "Unexpected complaint messaging error."
        )

        raise HTTPException(
            500,
            "Unable to send your message. Please try again.",
        )

    finally:

        if attachment is not None:
            await attachment.close()


# --------------------------------------------------
# GET MESSAGE ATTACHMENT
# RESIDENT AND OFFICER
# --------------------------------------------------

@router.get(
    "/{complaint_id}/messages/{message_id}/attachment"
)
def get_message_attachment(
    complaint_id: UUID,
    message_id: UUID,
    response: Response,

    current_user: dict = Depends(
        require_role("resident", "officer")
    ),
):
    response.headers.update(NO_CACHE)

    try:

        with get_connection() as connection:

            with connection.cursor(row_factory=dict_row) as cursor:

                complaint = _get_complaint(
                    cursor,
                    complaint_id,
                    current_user,
                )

                cursor.execute(
                    """
                    SELECT attachment_path
                    FROM public.complaint_messages
                    WHERE complaint_id = %s
                      AND message_id = %s;
                    """,
                    (
                        complaint_id,
                        message_id,
                    ),
                )

                row = cursor.fetchone()

        if row is None:
            raise HTTPException(
                404,
                "Message attachment not found.",
            )

        if not row["attachment_path"] or Path(row["attachment_path"]).stem != str(message_id):
            raise HTTPException(404, "Attachment unavailable.", headers=NO_CACHE)
        data, media_type = _read_message_attachment(row["attachment_path"])

        return Response(
            content=data,
            media_type=media_type,
            headers=NO_CACHE,
        )

    except HTTPException:
        raise

    except psycopg.Error:

        logger.exception(
            "Unable to retrieve message attachment."
        )

        raise HTTPException(
            503,
            "Unable to retrieve message attachment.",
        )
