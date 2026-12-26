"""Officer-only read-only API endpoints for Poshen's four modules."""
from uuid import UUID
from datetime import datetime, timedelta, timezone
import logging

import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import require_role
from backend.database import get_connection


router = APIRouter(
    prefix="/api/intelligence",
    tags=["Officer AI"],
)

officer = require_role("officer")
logger = logging.getLogger(__name__)

FIELDS = """
    complaint_id,
    description,
    category,
    latitude,
    longitude,
    region,
    status,
    data_origin,
    created_at,
    resolved_at,
    image_path
"""

LIVE = "data_origin IN ('resident_submission', 'municipal_record')"


@router.get("/complaints/{complaint_id}")
def complaint_intelligence(
    complaint_id: UUID,
    current_user: dict = Depends(officer),
):
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT {FIELDS}
                    FROM public.complaints
                    WHERE complaint_id = %s
                      AND {LIVE};
                    """,
                    (complaint_id,),
                )

                current = cur.fetchone()

                if current is None:
                    raise HTTPException(
                        404,
                        "Live complaint not found.",
                    )

                cur.execute(
                    f"""
                    SELECT {FIELDS}
                    FROM public.complaints
                    WHERE {LIVE}
                      AND status <> 'rejected'
                      AND complaint_id <> %s
                      AND created_at <= %s
                      AND (
                          created_at >= %s
                          OR resolved_at >= %s
                      )
                    ORDER BY created_at DESC;
                    """,
                    (
                        complaint_id,
                        current["created_at"],
                        current["created_at"] - timedelta(days=365),
                        current["created_at"] - timedelta(days=365),
                    ),
                )

                candidates = cur.fetchall()

                # Retrieve follow-up information submitted by the resident.
                # The latest resident photograph is used for the next
                # officer-triggered AI analysis.
                cur.execute(
                    """
                    SELECT
                        COALESCE(
                            string_agg(
                                NULLIF(btrim(cm.message_text), ''),
                                E'\\n'
                                ORDER BY cm.created_at ASC
                            ),
                            ''
                        ) AS supplemental_text,
                        (
                            SELECT cm2.attachment_path
                            FROM public.complaint_messages cm2
                            JOIN public.users u2
                              ON u2.user_id = cm2.sender_id
                            WHERE cm2.complaint_id = %s
                              AND u2.role = 'resident'
                              AND cm2.attachment_path IS NOT NULL
                            ORDER BY cm2.created_at DESC
                            LIMIT 1
                        ) AS supplemental_image_path
                    FROM public.complaint_messages cm
                    JOIN public.users u
                      ON u.user_id = cm.sender_id
                    WHERE cm.complaint_id = %s
                      AND u.role = 'resident';
                    """,
                    (complaint_id, complaint_id),
                )

                follow_up = cur.fetchone()

                supplemental_text = (
                    follow_up["supplemental_text"] or ""
                ).strip()

                current["supplemental_image_path"] = (
                    follow_up["supplemental_image_path"]
                )

                if supplemental_text:
                    current["description"] = (
                        f"{current['description']}\n\n"
                        "Resident follow-up information:\n"
                        f"{supplemental_text}"
                    )

    except HTTPException:
        raise

    except psycopg.Error:
        logger.exception("Intelligence database query failed.")

        raise HTTPException(
            500,
            "Unable to retrieve intelligence data.",
        )

    from backend.ai_service import analyse

    return analyse(current, candidates)


@router.get("/hotspots")
def hotspots(
    window_days: int = Query(30, ge=1, le=365),
    current_user: dict = Depends(officer),
):
    now = datetime.now(timezone.utc)

    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT {FIELDS}
                    FROM public.complaints
                    WHERE {LIVE}
                      AND created_at >= %s
                      AND created_at <= %s;
                    """,
                    (
                        now - timedelta(days=window_days),
                        now,
                    ),
                )

                rows = cur.fetchall()

    except psycopg.Error:
        logger.exception("Radar database query failed.")

        raise HTTPException(
            500,
            "Unable to retrieve radar data.",
        )

    from backend.ai_service import radar

    return radar(
        rows,
        window_days=window_days,
        as_of=now,
    )