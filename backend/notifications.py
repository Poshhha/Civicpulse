
import logging
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg.rows import dict_row

from backend.auth import require_role
from backend.governance import officer_scope
from backend.database import get_connection


router = APIRouter(
    prefix="/api/notifications",
    tags=["Notifications"],
)

logger = logging.getLogger(__name__)

NO_CACHE = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
}


# ---------------------------------------------------------------------
# Internal notification helpers
# These helpers use the caller's existing database cursor so that
# notifications are committed or rolled back with the related action.
# ---------------------------------------------------------------------

def create_notification(
    cursor,
    user_id,
    complaint_id,
    notification_type,
    title,
    message,
):
    """Create one notification inside the caller's database transaction."""

    if not user_id:
        return

    cursor.execute(
        """
        INSERT INTO public.notifications (
            user_id,
            complaint_id,
            notification_type,
            title,
            message
        )
        VALUES (%s, %s, %s, %s, %s);
        """,
        (
            user_id,
            complaint_id,
            notification_type,
            title,
            message,
        ),
    )


def notify_complaint_owner(
    cursor,
    complaint_id,
    notification_type,
    title,
    message,
):
    """Notify the resident who submitted a complaint."""

    cursor.execute(
        """
        SELECT user_id
        FROM public.complaints
        WHERE complaint_id = %s AND data_origin IN ('resident_submission','municipal_record') AND NOT is_anonymous;
        """,
        (complaint_id,),
    )

    complaint = cursor.fetchone()

    if complaint is None:
        return

    create_notification(
        cursor,
        complaint["user_id"],
        complaint_id,
        notification_type,
        title,
        message,
    )


def notify_active_officers(
    cursor,
    complaint_id,
    notification_type,
    title,
    message,
):
    """Notify all active officer accounts."""

    cursor.execute(
        """
        SELECT u.user_id FROM public.users u
        JOIN public.complaints c ON c.council = u.government_scope
        WHERE u.role = 'officer' AND u.is_active = TRUE
          AND c.council IN ('MBPP','MBSP') AND c.complaint_id = %s
          AND c.data_origin IN ('resident_submission','municipal_record');
        """, (complaint_id,)
    )

    officers = cursor.fetchall()

    for officer in officers:
        create_notification(
            cursor,
            officer["user_id"],
            complaint_id,
            notification_type,
            title,
            message,
        )


# ---------------------------------------------------------------------
# Resident and officer notification endpoints
# ---------------------------------------------------------------------

@router.get("/")
def list_notifications(
    response: Response,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: dict = Depends(require_role("resident", "officer")),
):
    """Return the current user's newest notifications and unread count."""

    response.headers.update(NO_CACHE)

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT
                        notification_id,
                        complaint_id,
                        notification_type,
                        title,
                        message,
                        is_read,
                        created_at,
                        read_at
                    FROM public.notifications
                    WHERE user_id = %s AND EXISTS (SELECT 1 FROM public.users viewer
        WHERE viewer.user_id = public.notifications.user_id AND viewer.is_active
        AND ((viewer.role = 'resident' AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.user_id = viewer.user_id AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')))
        OR (viewer.role = 'officer' AND viewer.government_scope IN ('MBPP','MBSP') AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.council = viewer.government_scope AND c.data_origin IN ('resident_submission','municipal_record')))))
                    ORDER BY created_at DESC, notification_id DESC
                    LIMIT %s;
                    """,
                    (current_user["user_id"], limit),
                )

                notifications = cursor.fetchall()

                cursor.execute(
                    """
                    SELECT COUNT(*) AS unread_count
                    FROM public.notifications
                    WHERE user_id = %s AND EXISTS (SELECT 1 FROM public.users viewer
        WHERE viewer.user_id = public.notifications.user_id AND viewer.is_active
        AND ((viewer.role = 'resident' AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.user_id = viewer.user_id AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')))
        OR (viewer.role = 'officer' AND viewer.government_scope IN ('MBPP','MBSP') AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.council = viewer.government_scope AND c.data_origin IN ('resident_submission','municipal_record')))))
                      AND is_read = FALSE;
                    """,
                    (current_user["user_id"],),
                )

                unread_count = cursor.fetchone()["unread_count"]

        return {
            "notifications": notifications,
            "unread_count": unread_count,
        }

    except psycopg.Error:
        logger.exception("Unable to retrieve notifications.")
        raise HTTPException(
            503,
            "Notifications are temporarily unavailable.",
            headers=NO_CACHE,
        )


@router.get("/unread-count")
def get_unread_notification_count(
    response: Response,
    current_user: dict = Depends(require_role("resident", "officer")),
):
    """Return the current user's unread notification count."""

    response.headers.update(NO_CACHE)

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    SELECT COUNT(*) AS unread_count
                    FROM public.notifications
                    WHERE user_id = %s AND EXISTS (SELECT 1 FROM public.users viewer
        WHERE viewer.user_id = public.notifications.user_id AND viewer.is_active
        AND ((viewer.role = 'resident' AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.user_id = viewer.user_id AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')))
        OR (viewer.role = 'officer' AND viewer.government_scope IN ('MBPP','MBSP') AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.council = viewer.government_scope AND c.data_origin IN ('resident_submission','municipal_record')))))
                      AND is_read = FALSE;
                    """,
                    (current_user["user_id"],),
                )

                result = cursor.fetchone()

        return {"unread_count": result["unread_count"]}

    except psycopg.Error:
        logger.exception("Unable to retrieve unread notification count.")
        raise HTTPException(
            503,
            "Notification count is temporarily unavailable.",
            headers=NO_CACHE,
        )


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    response: Response,
    current_user: dict = Depends(require_role("resident", "officer")),
):
    """Mark one of the current user's notifications as read."""

    response.headers.update(NO_CACHE)

    try:
        with get_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                    UPDATE public.notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
                    WHERE notification_id = %s
                      AND user_id = %s AND EXISTS (SELECT 1 FROM public.users viewer
        WHERE viewer.user_id = public.notifications.user_id AND viewer.is_active
        AND ((viewer.role = 'resident' AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.user_id = viewer.user_id AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')))
        OR (viewer.role = 'officer' AND viewer.government_scope IN ('MBPP','MBSP') AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.council = viewer.government_scope AND c.data_origin IN ('resident_submission','municipal_record')))))
                    RETURNING notification_id, is_read, read_at;
                    """,
                    (
                        notification_id,
                        current_user["user_id"],
                    ),
                )

                notification = cursor.fetchone()

        if notification is None:
            raise HTTPException(404, "Notification not found.", headers=NO_CACHE)

        return {
            "message": "Notification marked as read.",
            "data": notification,
        }

    except HTTPException:
        raise
    except psycopg.Error:
        logger.exception("Unable to mark notification as read.")
        raise HTTPException(
            503,
            "Unable to update this notification.",
            headers=NO_CACHE,
        )


@router.post("/read-all")
def mark_all_notifications_read(
    response: Response,
    current_user: dict = Depends(require_role("resident", "officer")),
):
    """Mark all notifications belonging to the current user as read."""

    response.headers.update(NO_CACHE)

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE public.notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
                    WHERE user_id = %s AND EXISTS (SELECT 1 FROM public.users viewer
        WHERE viewer.user_id = public.notifications.user_id AND viewer.is_active
        AND ((viewer.role = 'resident' AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.user_id = viewer.user_id AND NOT c.is_anonymous AND c.data_origin IN ('resident_submission','municipal_record')))
        OR (viewer.role = 'officer' AND viewer.government_scope IN ('MBPP','MBSP') AND EXISTS (SELECT 1 FROM public.complaints c WHERE c.complaint_id = public.notifications.complaint_id AND c.council = viewer.government_scope AND c.data_origin IN ('resident_submission','municipal_record')))))
                      AND is_read = FALSE;
                    """,
                    (current_user["user_id"],),
                )

                updated_count = cursor.rowcount

        return {
            "message": "All notifications marked as read.",
            "updated_count": updated_count,
        }

    except psycopg.Error:
        logger.exception("Unable to mark all notifications as read.")
        raise HTTPException(
            503,
            "Unable to update notifications.",
            headers=NO_CACHE,
        )
