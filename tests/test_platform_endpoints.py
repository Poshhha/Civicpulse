from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.auth import get_current_user
from backend.main import app
from backend.officer_workspace import sanitize_csv_cell
from backend import officer_workspace, main as backend_main


def _resident(uid=None):
    return {
        "user_id": uid or uuid4(),
        "full_name": "Test Resident",
        "email": "resident@example.com",
        "role": "resident",
        "is_active": True,
    }


def _officer(uid=None):
    return {
        "user_id": uid or uuid4(),
        "full_name": "Test Officer",
        "email": "officer@example.com",
        "role": "officer",
        "government_scope": "MBPP",
        "is_active": True,
    }


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_csv_formula_injection_sanitized():
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("\tcmd") == "'\tcmd"
    assert sanitize_csv_cell("Normal drain issue") == "Normal drain issue"
    assert sanitize_csv_cell(None) == ""


def test_new_officer_endpoints_require_auth_and_officer_role(client):
    assert client.get("/api/officer-workspace/snapshots").status_code == 401
    assert client.get("/api/officer-workspace/analytics").status_code == 401
    assert client.get("/api/officer-workspace/nyc-reference").status_code == 401
    assert client.get("/api/officer-workspace/export.csv").status_code == 401

    app.dependency_overrides[get_current_user] = _resident
    assert client.get("/api/officer-workspace/snapshots").status_code == 403
    assert client.get("/api/officer-workspace/analytics").status_code == 403
    assert client.get("/api/officer-workspace/nyc-reference").status_code == 403
    assert client.get("/api/officer-workspace/export.csv").status_code == 403


def test_resident_photo_requires_auth_and_ownership(client, monkeypatch, tmp_path):
    cid = uuid4()
    assert client.get(f"/api/complaints/{cid}/photo").status_code == 401

    owner_id = uuid4()
    other_id = uuid4()

    class DummyCursor:
        def __init__(self, row):
            self._row = row

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params):
            self._params = params

        def fetchone(self):
            # Simulate WHERE user_id = %s returning None for non-owner
            if len(self._params) == 2 and self._params[1] != owner_id:
                return None
            return self._row

    class DummyConn:
        def __init__(self, row):
            self._row = row

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self, row_factory=None):
            return DummyCursor(self._row)

    folder = tmp_path / "uploads" / "complaints"
    folder.mkdir(parents=True)
    png_bytes = b"\x89PNG\r\n\x1a\nresident-photo"
    (folder / f"{cid}.png").write_bytes(png_bytes)

    monkeypatch.setattr(
        backend_main,
        "get_connection",
        lambda: DummyConn({"image_path": f"uploads/complaints/{cid}.png"}),
    )
    monkeypatch.setattr(officer_workspace, "ROOT", tmp_path)

    # Non-owner resident must receive 404
    app.dependency_overrides[get_current_user] = lambda: _resident(other_id)
    assert client.get(f"/api/complaints/{cid}/photo").status_code == 404

    # Owner resident receives the image
    app.dependency_overrides[get_current_user] = lambda: _resident(owner_id)
    resp = client.get(f"/api/complaints/{cid}/photo")
    assert resp.status_code == 200
    assert resp.content == png_bytes


def test_officer_analytics_and_nyc_reference(client, monkeypatch):
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    rows = [
        {
            "complaint_id": uuid4(),
            "category": "blocked_drain",
            "region": "island",
            "council": "MBPP",
            "status": "resolved",
            "created_at": now - timedelta(hours=10),
            "updated_at": now - timedelta(hours=2),
            "resolved_at": now - timedelta(hours=2),
            "priority_score": None,
            "priority_level": None,
            "record_updated_at": None,
            "comeback_status": None,
        },
        {
            "complaint_id": uuid4(),
            "category": "pothole",
            "region": "island",
            "council": "MBPP",
            "status": "submitted",
            "created_at": now - timedelta(hours=4),
            "updated_at": now - timedelta(hours=4),
            "resolved_at": None,
            "priority_score": 72.0,
            "priority_level": "high",
            "record_updated_at": now - timedelta(hours=4),
            "comeback_status": "no_recurrence_detected",
        },
    ]

    class DummyCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            assert "c.council = %s" in sql and params[-1] == "MBPP"

        def fetchall(self):
            return rows

    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self, row_factory=None):
            return DummyCursor()

    monkeypatch.setattr(officer_workspace, "get_connection", lambda: DummyConn())
    app.dependency_overrides[get_current_user] = _officer

    ana_resp = client.get("/api/officer-workspace/analytics")
    assert ana_resp.status_code == 200
    body = ana_resp.json()
    assert body["total_complaints"] == 2
    assert body["resolved_complaints"] == 1
    assert body["active_complaints"] == 1
    assert body["resolution_duration"]["eligible_count"] == 1
    assert body["resolution_duration"]["avg_hours"] == 8.0
    assert body["priority_distribution"]["high"] == 1
    assert body["priority_distribution"]["unanalysed"] == 1

    nyc_resp = client.get("/api/officer-workspace/nyc-reference")
    assert nyc_resp.status_code == 200
    assert nyc_resp.json()["label"] == "External Historical Reference — NYC 311"


def test_officer_csv_export_sanitizes_and_excludes_pii(client, monkeypatch):
    now = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    cid = uuid4()
    rows = [
        {
            "complaint_id": cid,
            "title": "=HYPERLINK(\"http://evil\",\"click\")",
            "description": "+formula attempt",
            "category": "blocked_drain",
            "status": "submitted",
            "region": "island",
            "council": "MBPP",
            "address": "Jalan Penang",
            "latitude": 5.41,
            "longitude": 100.33,
            "data_origin": "resident_submission",
            "created_at": now,
            "updated_at": now,
            "resolved_at": None,
            "priority_score": 50.0,
            "priority_level": "medium",
            "analysis_saved_at": now,
            "analysis_outdated": False,
        }
    ]

    class DummyCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            assert "c.council = %s" in sql and params[-1] == "MBPP"

        def fetchall(self):
            return rows

    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self, row_factory=None):
            return DummyCursor()

    monkeypatch.setattr(officer_workspace, "get_connection", lambda: DummyConn())
    app.dependency_overrides[get_current_user] = _officer

    resp = client.get("/api/officer-workspace/export.csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    text = resp.text
    assert "'=HYPERLINK" in text
    assert "'+formula attempt" in text
    assert "password_hash" not in text
    assert "email" not in text.splitlines()[0]
