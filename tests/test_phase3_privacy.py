"""Automated tests for Phase 3 privacy protections and isolated synthetic demo priority."""
from io import BytesIO
from datetime import datetime, timezone
from PIL import Image

from analytics.smart_priority import assess_priority
from backend.privacy import (
    SlidingWindowRateLimiter,
    generate_tracking_token,
    hash_tracking_token,
    mask_complaint_for_role,
    sanitize_image_bytes,
    verify_tracking_token,
)
from backend.reports import sections


def _make_jpeg_with_exif():
    img = Image.new("RGB", (64, 64), color=(20, 120, 160))
    exif = Image.Exif()
    exif[271] = "TestCamera"
    exif[272] = "ModelX"
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_synthetic_demo_priority_is_labelled_and_isolated():
    row = {
        "complaint_id": "demo-001",
        "data_origin": "synthetic",
        "status": "submitted",
        "category": "flooding",
        "title": "Demo flash flood",
        "description": "Water is rising rapidly outside a school entrance.",
        "latitude": 5.355,
        "longitude": 100.302,
        "created_at": "2026-12-20T08:00:00+00:00",
    }
    res = assess_priority(row, as_of=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
    assert res["status"] == "review_required"
    assert res["is_synthetic"] is True
    assert res["priority_scope"] == "synthetic_demo"
    assert res["data_origin"] == "synthetic"
    assert res["recommendation"].startswith("[DEMO ONLY]")
    assert any("DEMO / SYNTHETIC" in note for note in res["limitations"])


def test_live_priority_is_operational_scope():
    row = {
        "complaint_id": "live-001",
        "data_origin": "resident_submission",
        "status": "submitted",
        "category": "pothole",
        "title": "Road pothole",
        "description": "Small pothole on residential lane.",
        "latitude": 5.355,
        "longitude": 100.302,
        "created_at": "2026-12-20T08:00:00+00:00",
    }
    res = assess_priority(row, as_of=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
    assert res["is_synthetic"] is False
    assert res["priority_scope"] == "operational_live"
    assert not res["recommendation"].startswith("[DEMO ONLY]")


def test_sanitize_image_bytes_strips_exif():
    raw = _make_jpeg_with_exif()
    with Image.open(BytesIO(raw)) as before:
        assert len(before.getexif()) > 0

    cleaned = sanitize_image_bytes(raw, ".jpg")
    with Image.open(BytesIO(cleaned)) as after:
        assert after.format == "JPEG"
        assert len(after.getexif()) == 0


def test_tracking_token_hashing_and_verification():
    plain, hashed = generate_tracking_token()
    assert plain != hashed
    assert len(hashed) == 64
    assert hash_tracking_token(plain) == hashed
    assert verify_tracking_token(plain, hashed) is True
    assert verify_tracking_token(plain + "x", hashed) is False


def test_mask_complaint_for_role_hides_identity_and_hash():
    anon = {
        "complaint_id": "c-1",
        "user_id": None,
        "reporting_mode": "anonymous",
        "is_anonymous": True,
        "tracking_token_hash": "secret-hash",
    }
    officer_view = mask_complaint_for_role(anon, "officer")
    assert "tracking_token_hash" not in officer_view
    assert "user_id" not in officer_view
    assert officer_view["reporter_identity_hidden"] is True

    protected = {
        "complaint_id": "c-2",
        "user_id": "user-uuid-123",
        "reporting_mode": "identity_protected",
        "is_anonymous": False,
        "tracking_token_hash": None,
    }
    officer_protected = mask_complaint_for_role(protected, "officer")
    assert "user_id" not in officer_protected
    assert "tracking_token_hash" not in officer_protected
    assert officer_protected["reporter_identity_hidden"] is True


def test_sliding_window_rate_limiter():
    limiter = SlidingWindowRateLimiter()
    assert limiter.allow("anon_submit", "127.0.0.1", limit=2, window_seconds=60) is True
    assert limiter.allow("anon_submit", "127.0.0.1", limit=2, window_seconds=60) is True
    assert limiter.allow("anon_submit", "127.0.0.1", limit=2, window_seconds=60) is False
    assert limiter.allow("anon_submit", "127.0.0.2", limit=2, window_seconds=60) is True


def test_reports_sections_include_privacy_note_for_anonymous():
    row = {
        "complaint_id": "c-anon",
        "title": "Blocked drain",
        "description": "Drain overflowing",
        "address": "Gelugor",
        "latitude": 5.35,
        "longitude": 100.30,
        "category": "blocked_drain",
        "category_state": "confirmed",
        "council": "MBPP",
        "council_confirmed": True,
        "reporting_mode": "anonymous",
        "is_anonymous": True,
    }
    result = {"_snapshot": {"saved_at": "2026-12-26T00:00:00Z", "outdated": False}}
    sec = dict(sections(row, result))
    assert any("anonymous guest report" in line.lower() for line in sec["Complaint"])
