"""Read-only officer intelligence. No complaint category/status is automatically changed."""
import logging
from datetime import datetime, timezone
from threading import RLock
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from complaint_intelligence.correlation import find_related_complaints
from complaint_intelligence.recurrence import detect_recurrence
from complaint_intelligence.root_cause import rank_hypotheses
from complaint_intelligence.comeback_detector.integration import (
    SharedSemanticSimilarity,
)
from analytics.civic_risk_radar import detect_hotspots
from analytics.smart_priority import assess_priority

logger = logging.getLogger(__name__)

LOCK = RLock()

LIVE = {
    "resident_submission",
    "municipal_record",
}

ACTIVE = {
    "submitted",
    "under_review",
    "awaiting_resident_response",
    "in_progress",
}

def adapt(row, *, at=None):
    """Translate database UUID/date/status types to the existing AI contract."""

    if (
        row.get("data_origin") not in LIVE
        or row.get("status") not in ACTIVE | {"resolved"}
    ):
        return None

    result = {
        key: row.get(key)
        for key in (
            "complaint_id",
            "description",
            "category",
            "latitude",
            "longitude",
            "created_at",
            "status",
            "resolved_at",
            "data_origin",
        )
    }

    result["complaint_id"] = str(result["complaint_id"])

    if (
        at is not None
        and result["status"] == "resolved"
        and result["resolved_at"] is not None
        and result["resolved_at"] > at
    ):
        result["status"] = "submitted"
        result["resolved_at"] = None

    if result["status"] in ACTIVE:
        result["status"] = "submitted"
        result["resolved_at"] = None

    for key in ("created_at", "resolved_at"):
        if isinstance(result[key], datetime):
            result[key] = result[key].isoformat()

    return result

def attempt(name, function, fallback=None):
    try:
        return function()

    except Exception:
        logger.exception("AI component failed: %s", name)

        return {
            "status": "unavailable",
            "reason": f"{name} failed; check server logs.",
            **(fallback or {}),
        }

def photo_analysis(row):
    from backend.officer_workspace import read_photo
    from backend.complaint_messages import read_message_photo
    from photo_ai.integration import analyse_complaint

    description = row.get("description") or ""

    supplemental_image_path = row.get(
        "supplemental_image_path"
    )

    original_image_path = row.get("image_path")

    if supplemental_image_path:
        # Analyse the latest photograph submitted by the resident.
        data, media = read_message_photo(
            supplemental_image_path
        )

    elif original_image_path:
        # Preserve the original complaint-photo workflow.
        data, media = read_photo(
            UUID(str(row["complaint_id"])),
            original_image_path,
        )

    else:
        data = None
        media = None

    if data is not None:
        suffix = {
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
        }[media]

        with TemporaryDirectory() as folder:
            image_path = Path(folder) / ("photo" + suffix)
            image_path.write_bytes(data)

            result = analyse_complaint(
                image_path=str(image_path),
                description=description,
            )

    elif description.strip():
        result = analyse_complaint(
            description=description,
        )

    else:
        return {
            "status": "insufficient_evidence",
            "reason": "No photo or description.",
        }

    return {
        **{
            key: value
            for key, value in result.items()
            if key != "text_embedding"
        },
        "status": "review_required",
    }

def analyse(row, candidates):
    current = adapt(row)

    if current is None:
        return {
            "status": "not_applicable",
            "reason": "Only non-rejected live complaints are analysed.",
            "review_required": True,
        }

    # Evaluate historical context at the original report creation time.
    at = row["created_at"]

    history = [
        item
        for item in (
            adapt(candidate, at=at)
            for candidate in candidates
            if candidate["complaint_id"] != row["complaint_id"]
            and candidate["created_at"] <= at
        )
        if item is not None
    ]

    missing_geo = (
        current["latitude"] is None
        or current["longitude"] is None
    )

    with LOCK:
        photo = attempt(
            "AI Photo Identifier",
            lambda: photo_analysis(row),
        )

        evidence = photo.get("root_cause_evidence")

        if (
            photo.get("status") == "review_required"
            and evidence
            and not photo.get("image_out_of_scope")
        ):
            current["image_analysis"] = evidence

        if missing_geo:
            pattern = {
                "status": "insufficient_evidence",
                "reason": "Complaint has no coordinates.",
                "related_complaints": [],
                "nearby_complaints": [],
            }

            comeback = {
                "recurrence_status": "insufficient_evidence",
                "reason": "Complaint has no coordinates.",
                "history_records": [],
            }

        else:
            pattern = attempt(
                "Pattern Finder",
                lambda: find_related_complaints(
                    current,
                    history,
                ),
                {
                    "related_complaints": [],
                    "nearby_complaints": [],
                },
            )

            comeback = attempt(
                "Comeback Detector",
                lambda: detect_recurrence(
                    current,
                    history,
                ),
                {
                    "recurrence_status": "unavailable",
                    "history_records": [],
                },
            )

        root = attempt(
            "Root-Cause Detective",
            lambda: rank_hypotheses(
                current,
                similarity=get_root_similarity(),
                nearby_complaints=pattern.get(
                    "nearby_complaints",
                    [],
                ),
                history=comeback.get(
                    "history_records",
                    [],
                ),
            ),
            {
                "hypotheses": [],
            },
        )

    priority = attempt(
        "Smart Priority Assistant",
        lambda: assess_priority(
            row,
            pattern=pattern,
            comeback=comeback,
        ),
    )

    return {
        "schema_version": "1.1.0",
        "photo_identifier": photo,
        "status": "review_required",
        "complaint_id": current["complaint_id"],
        "review_required": True,
        "pattern_finder": pattern,
        "comeback_detector": comeback,
        "root_cause": root,
        "smart_priority": priority,
        "limitations": [
            (
                "Resident category is unchanged; available AI visual "
                "evidence informs root-cause hypotheses. Priority uses "
                "reported text and contextual signals, not inferred hazards."
            ),
            "Current database status is not a full historical status audit.",
            "No inferred result confirms an incident, cause or recurrence.",
        ],
    }

def radar(rows, *, window_days=30, as_of=None):
    return detect_hotspots(
        [
            row
            for row in rows
            if row.get("data_origin") in LIVE
        ],
        window_days=window_days,
        as_of=as_of or datetime.now(timezone.utc),
    )

from complaint_intelligence.root_cause import SemanticSimilarity

class RootMultilingualSimilarity(SemanticSimilarity):
    name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

@lru_cache(maxsize=1)
def get_root_similarity():
    return RootMultilingualSimilarity()