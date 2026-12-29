import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlparse
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.auth import get_current_user
from backend.main import app
from backend.phase1_actions import (
    DEDICATED_GMAIL_ACCOUNT,
    MAX_COMPOSE_URL_LEN,
    build_gmail_compose_payload,
    resolve_gmail_recipient,
)


def _extract_gmail_params(account_chooser_url: str):
    outer = urlparse(account_chooser_url)
    outer_qs = parse_qs(outer.query)
    assert outer.netloc == "accounts.google.com"
    assert outer.path == "/AccountChooser"
    cont = unquote(outer_qs["continue"][0])
    inner = urlparse(cont)
    return outer_qs, inner, parse_qs(inner.query)


class TestPhase1GmailV3(unittest.TestCase):
    def setUp(self):
        self.facts = {
            "priority": "high",
            "related": 2,
            "recurrence": "potential_recurrence",
            "hotspot": {"report_count": 4, "active_count": 3},
            "hypotheses": ["Undersized roadside drain", "Silt accumulation"],
            "inspect": ["Inspect culvert grating"],
            "actions": ["Clear outlet grating"],
            "missing": ["Confirm drainage asset owner"],
        }

    def test_synthetic_blocks_gov_my_and_uses_prefilled_compose_plus_inbox(self):
        complaint = {
            "complaint_id": "SYN-12345678",
            "title": "[DEMO] Drain issue",
            "description": "Blocked drain near school gate.",
            "category": "blocked_drain",
            "status": "submitted",
            "council": "MBPP",
            "is_demo": True,
            "data_origin": "synthetic",
            "sharing_consent_at": "2026-12-20T00:00:00Z",
        }
        with patch.dict(os.environ, {"CP_MBPP_TO": "aduan@mbpp.gov.my", "CP_MBPP_VERIFIED": "yes"}, clear=False):
            to, status, _, is_syn = resolve_gmail_recipient(complaint, preview_recipient="aduan@mbpp.gov.my")
            self.assertEqual(to, DEDICATED_GMAIL_ACCOUNT)
            self.assertEqual(status, "demo_test_recipient")
            self.assertTrue(is_syn)

            payload = build_gmail_compose_payload(
                complaint,
                facts=self.facts,
                owner={"full_name": "Demo User", "email": "demo@example.test"},
                has_photo=True,
                preview_recipient="aduan@mbpp.gov.my",
            )
            self.assertIn("[DEMO - DO NOT FORWARD]", payload.subject)
            self.assertIn("ACADEMIC DEMO RECORD", payload.body)
            self.assertNotIn("demo@example.test", payload.body)
            self.assertFalse(payload.resident_contact_included)

            outer_qs, inner, inner_qs = _extract_gmail_params(payload.compose_url)
            self.assertEqual(outer_qs["Email"][0], DEDICATED_GMAIL_ACCOUNT)
            self.assertEqual(inner.netloc, "mail.google.com")
            self.assertEqual(inner_qs["authuser"][0], DEDICATED_GMAIL_ACCOUNT)
            self.assertEqual(inner_qs["view"][0], "cm")
            self.assertNotIn("fs", inner_qs)
            self.assertEqual(inner_qs["to"][0], DEDICATED_GMAIL_ACCOUNT)
            self.assertIn("Undersized roadside drain", inner_qs["body"][0])

            inbox_outer, inbox_inner, inbox_qs = _extract_gmail_params(payload.inbox_url)
            self.assertEqual(inbox_outer["Email"][0], DEDICATED_GMAIL_ACCOUNT)
            self.assertEqual(inbox_inner.netloc, "mail.google.com")
            self.assertNotIn("view", inbox_qs)

    def test_mbsp_documented_fallback_and_env_override(self):
        complaint = {
            "complaint_id": "REAL-MBSP-01",
            "title": "Flash flood",
            "description": "Air naik selepas hujan lebat.",
            "category": "flooding",
            "council": "MBSP",
            "is_demo": False,
            "data_origin": "resident_submission",
            "sharing_consent_at": "2026-12-20T00:00:00Z",
            "latitude": 5.37,
            "longitude": 100.39,
        }
        with patch.dict(os.environ, {"CP_MBSP_TO": "", "CP_MBSP_VERIFIED": ""}, clear=False):
            payload = build_gmail_compose_payload(
                complaint,
                facts=self.facts,
                owner={"full_name": "Ali", "email": "ali@example.test"},
                has_photo=True,
            )
            self.assertEqual(payload.to, "aduan@mbsp.gov.my")
            self.assertEqual(payload.recipient_status, "documented_confirm")
            self.assertIn("Dear MBSP Complaints Team,", payload.body)
            self.assertIn("Yours sincerely,", payload.body)
            self.assertIn("30-Day Hotspot Summary: 4 reports, 3 active", payload.body)
            self.assertIn("Inspect culvert grating", payload.body)
            self.assertIn("Clear outlet grating", payload.body)
            self.assertNotIn("Opening Gmail does not send email", payload.body)
            self.assertTrue(payload.resident_contact_included)

        with patch.dict(os.environ, {"CP_MBSP_TO": "ops@mbsp.gov.my", "CP_MBSP_VERIFIED": "yes"}, clear=False):
            to, status, _, _ = resolve_gmail_recipient(complaint)
            self.assertEqual(to, "ops@mbsp.gov.my")
            self.assertEqual(status, "verified_env")

    def test_mbpp_unverified_blank_and_domain_guard(self):
        complaint = {
            "complaint_id": "REAL-MBPP-01",
            "title": "Pothole",
            "category": "pothole",
            "council": "MBPP",
            "is_demo": False,
            "data_origin": "resident_submission",
            "sharing_consent_at": "2026-12-20T00:00:00Z",
        }
        with patch.dict(os.environ, {"CP_MBPP_TO": "bad@gmail.com", "CP_MBPP_VERIFIED": "yes"}, clear=False):
            to, status, _, _ = resolve_gmail_recipient(complaint)
            self.assertEqual(to, "")
            self.assertEqual(status, "unverified_or_missing")

        with patch.dict(os.environ, {"CP_MBPP_TO": "test@mbpp.gov.my", "CP_MBPP_VERIFIED": "yes"}, clear=False):
            to, status, _, _ = resolve_gmail_recipient(complaint)
            self.assertEqual(to, "test@mbpp.gov.my")
            self.assertEqual(status, "verified_env")

    def test_consent_missing_blocks_recipient_and_contact(self):
        complaint = {
            "complaint_id": "NOCONSENT-01",
            "title": "Blocked drain",
            "category": "blocked_drain",
            "council": "MBSP",
            "is_demo": False,
            "data_origin": "resident_submission",
            "sharing_consent_at": None,
        }
        payload = build_gmail_compose_payload(
            complaint,
            facts=self.facts,
            owner={"full_name": "Hidden Name", "email": "hidden@example.test"},
        )
        self.assertEqual(payload.to, "")
        self.assertTrue(payload.consent_missing)
        self.assertFalse(payload.resident_contact_included)
        self.assertNotIn("hidden@example.test", payload.body)

    def test_stale_or_missing_analysis_flags_needs_analysis(self):
        complaint = {"complaint_id": "STALE-1", "title": "Leak", "category": "flooding", "council": "MBSP", "is_demo": True, "data_origin": "synthetic"}
        missing = build_gmail_compose_payload(complaint, facts={}, is_analysis_fresh=True)
        stale = build_gmail_compose_payload(complaint, facts=self.facts, is_analysis_fresh=False)
        self.assertTrue(missing.needs_analysis)
        self.assertTrue(stale.needs_analysis)
        self.assertNotIn("Assessment Findings", missing.body)
        self.assertNotIn("Assessment Findings", stale.body)

    def test_url_length_guard_preserves_full_copy_text(self):
        long_desc = "Detailed field observation line. " * 250
        complaint = {
            "complaint_id": "LONG-1",
            "title": "Very long report",
            "description": long_desc,
            "category": "illegal_dumping",
            "council": "MBSP",
            "is_demo": True,
            "data_origin": "synthetic",
        }
        payload = build_gmail_compose_payload(complaint, facts=self.facts)
        self.assertTrue(payload.body_truncated_for_url)
        self.assertLessEqual(len(payload.compose_url), MAX_COMPOSE_URL_LEN)
        self.assertIn(long_desc.strip(), payload.copy_text)

    def test_gmail_recipients_endpoint_auth_and_no_secrets(self):
        client = TestClient(app)
        try:
            self.assertEqual(client.get("/api/review/gmail-recipients").status_code, 401)
            app.dependency_overrides[get_current_user] = lambda: {
                "user_id": uuid4(), "full_name": "Res", "email": "r@example.test", "role": "resident", "is_active": True
            }
            self.assertEqual(client.get("/api/review/gmail-recipients").status_code, 403)
            app.dependency_overrides[get_current_user] = lambda: {
                "user_id": uuid4(), "full_name": "Off", "email": "o@example.test", "role": "officer", "government_scope": "MBPP", "is_active": True
            }
            with patch.dict(os.environ, {"CP_SMTP_PASSWORD": "super-secret-value", "CP_MAIL_MODE": "capture"}, clear=False):
                resp = client.get("/api/review/gmail-recipients")
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertEqual(data["account"], DEDICATED_GMAIL_ACCOUNT)
                self.assertFalse(data["smtp_live"])
                self.assertNotIn("super-secret-value", resp.text)
                self.assertIn("MBPP", data["verified"])
                self.assertIn("MBSP", data["verified"])
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
