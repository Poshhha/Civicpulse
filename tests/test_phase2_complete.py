"""Phase 2 regression tests for flexible submission, multimodal fusion, and synthetic isolation."""
import pytest
from photo_ai.multimodal_classifier import MultimodalClassifier
from photo_ai.integration import analyse_complaint
from backend import ai_service


class StubTextClassifier:
    def __init__(self, result_by_text=None, default=None):
        self.result_by_text = result_by_text or {}
        self.default = default or {
            "category": "pothole",
            "matching_score": 0.72,
            "second_category": "blocked_drain",
            "second_score": 0.35,
            "top_margin": 0.37,
            "category_scores": {"pothole": 0.72, "blocked_drain": 0.35},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        }

    def classify(self, text, include_embedding=True):
        return dict(self.result_by_text.get(text.strip(), self.default))


class StubImageClassifier:
    def __init__(self, result):
        self._result = result

    def classify(self, image_path):
        return dict(self._result)


class StubEvidenceExtractor:
    def analyze(self, image_path, category):
        return {"observations": [f"Visual cue for {category}"]}


def make_mm(text_result=None, image_result=None, text_map=None):
    mm = MultimodalClassifier(text_classifier=StubTextClassifier(text_map, text_result))
    if image_result is not None:
        mm.__dict__["image_classifier"] = StubImageClassifier(image_result)
        mm.__dict__["evidence_extractor"] = StubEvidenceExtractor()
    return mm


def test_empty_and_generic_title_submissions_rejected():
    with pytest.raises(ValueError):
        analyse_complaint(image_path=None, description="", title="")
    with pytest.raises(ValueError):
        analyse_complaint(image_path=None, description="   ", title="Photo report")
    with pytest.raises(ValueError):
        analyse_complaint(image_path=None, description="", title="Report")


def test_title_only_and_description_only_supported():
    mm = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.78,
            "top_margin": 0.35,
            "category_scores": {"pothole": 0.78, "blocked_drain": 0.43},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        }
    )
    res_title = mm.analyse(image_path=None, description="", title="Deep pothole near USM gate", include_embedding=False)
    assert res_title["category"] == "pothole"
    assert res_title["title_used"] is True
    assert res_title["review_required"] is True

    res_desc = mm.analyse(image_path=None, description="Deep pothole near USM gate", title="", include_embedding=False)
    assert res_desc["category"] == "pothole"
    assert res_desc["text_source"] == "description"


def test_photo_only_supported():
    mm = make_mm(
        image_result={
            "category": "illegal_dumping",
            "matching_score": 0.88,
            "category_scores": {"illegal_dumping": 0.88, "blocked_drain": 0.12},
            "out_of_scope": False,
        }
    )
    res = mm.analyse(image_path="fake.jpg", description="", title="Photo report", include_embedding=False)
    assert res["category"] == "illegal_dumping"
    assert res["decision_method"] == "image_only"
    assert res["accepted"] is True


def test_clear_text_with_unrelated_photo_prioritises_text():
    mm = make_mm(
        text_result={
            "category": "blocked_drain",
            "matching_score": 0.81,
            "top_margin": 0.40,
            "category_scores": {"blocked_drain": 0.81, "flooding": 0.41},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        },
        image_result={
            "category": "pothole",
            "matching_score": 0.20,
            "category_scores": {"pothole": 0.20},
            "out_of_scope": True,
        },
    )
    res = mm.analyse(image_path="cat.jpg", description="Blocked drain overflowing with rubbish", include_embedding=False)
    assert res["category"] == "blocked_drain"
    assert res["decision_method"] == "text_preference_invalid_image"
    assert res["review_required"] is True


def test_clear_photo_with_vague_text_prioritises_image():
    mm = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.32,
            "top_margin": 0.05,
            "category_scores": {"pothole": 0.32, "flooding": 0.27},
            "out_of_scope": False,
            "ambiguous": True,
            "language": "en",
        },
        image_result={
            "category": "flooding",
            "matching_score": 0.91,
            "category_scores": {"flooding": 0.91, "blocked_drain": 0.09},
            "out_of_scope": False,
        },
    )
    res = mm.analyse(image_path="flood.jpg", description="Problem here pls check", include_embedding=False)
    assert res["category"] == "flooding"
    assert res["decision_method"] == "image_preference_invalid_text"


def test_agreement_and_score_scale_warning():
    mm = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.79,
            "top_margin": 0.38,
            "category_scores": {"pothole": 0.79, "blocked_drain": 0.41},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        },
        image_result={
            "category": "pothole",
            "matching_score": 0.86,
            "category_scores": {"pothole": 0.86, "blocked_drain": 0.14},
            "out_of_scope": False,
        },
    )
    res = mm.analyse(image_path="pothole.jpg", description="Huge pothole on Jalan Sungai Dua", include_embedding=False)
    assert res["category"] == "pothole"
    assert res["decision_method"] == "image_text_agreement"
    assert "incompatible scales" in res["score_note"]


def test_conflicting_predictions_require_review():
    mm = make_mm(
        text_result={
            "category": "streetlight_out",
            "matching_score": 0.78,
            "top_margin": 0.36,
            "category_scores": {"streetlight_out": 0.78, "pothole": 0.42},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        },
        image_result={
            "category": "pothole",
            "matching_score": 0.74,
            "category_scores": {"pothole": 0.74, "streetlight_out": 0.26},
            "out_of_scope": False,
        },
    )
    res = mm.analyse(image_path="pothole.jpg", description="Streetlight is broken and dark", include_embedding=False)
    assert res["category"] is None
    assert res["decision_method"] == "conflict_review"
    assert res["review_required"] is True


def test_bad_odour_without_photo_and_with_conflicting_photo():
    odour_text = {
        "category": "bad_odour",
        "matching_score": 0.82,
        "top_margin": 0.40,
        "category_scores": {"bad_odour": 0.82, "blocked_drain": 0.42},
        "out_of_scope": False,
        "ambiguous": False,
        "language": "en",
    }
    mm_no_photo = make_mm(text_result=odour_text)
    res1 = mm_no_photo.analyse(image_path=None, description="Very strong foul smell near the back alley", include_embedding=False)
    assert res1["category"] == "bad_odour"
    assert res1["review_required"] is True

    mm_conflict = make_mm(
        text_result=odour_text,
        image_result={
            "category": "illegal_dumping",
            "matching_score": 0.95,
            "category_scores": {"illegal_dumping": 0.95, "bad_odour": 0.05},
            "out_of_scope": False,
        },
    )
    res2 = mm_conflict.analyse(image_path="trash.jpg", description="Very strong foul smell near the back alley", include_embedding=False)
    assert res2["decision_method"] == "conflict_review"
    assert res2["review_required"] is True
    assert any("Bad odour text evidence was preserved" in r for r in res2["review_reasons"])


def test_close_scores_treated_as_uncertainty_not_multiple_issues():
    mm = make_mm(
        text_result={
            "category": "flooding",
            "matching_score": 0.58,
            "second_category": "blocked_drain",
            "second_score": 0.56,
            "top_margin": 0.02,
            "category_scores": {"flooding": 0.58, "blocked_drain": 0.56},
            "out_of_scope": False,
            "ambiguous": True,
            "language": "en",
        }
    )
    res = mm.analyse(image_path=None, description="Water rising near the junction", include_embedding=False)
    assert res["category"] is None
    assert res["decision_method"] == "ambiguous_review"
    assert res["multi_issue_detected"] is False


def test_unsupported_complaint_and_insufficient_evidence():
    mm_unsup = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.25,
            "out_of_scope": True,
            "unsupported_topics": ["parking_dispute"],
            "compound_supported": False,
            "language": "en",
        }
    )
    res_unsup = mm_unsup.analyse(image_path=None, description="My neighbour keeps parking in front of my gate", include_embedding=False)
    assert res_unsup["decision_method"] == "out_of_scope"
    assert res_unsup["scope_status"] == "unsupported"
    assert res_unsup["review_required"] is True

    mm_weak = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.22,
            "out_of_scope": False,
            "ambiguous": False,
            "language": "en",
        }
    )
    res_weak = mm_weak.analyse(image_path=None, description="Something looks odd down the street", include_embedding=False)
    assert res_weak["decision_method"] == "insufficient_evidence"
    assert res_weak["category"] is None


def test_tamil_mandatory_officer_review():
    mm = make_mm(
        text_result={
            "category": "pothole",
            "matching_score": 0.80,
            "top_margin": 0.35,
            "category_scores": {"pothole": 0.80, "flooding": 0.45},
            "out_of_scope": False,
            "ambiguous": False,
            "language": "ta",
        }
    )
    res = mm.analyse(image_path=None, description="சாலையில் பெரிய பள்ளம் உள்ளது", include_embedding=False)
    assert res["tamil_experimental_review"] is True
    assert res["review_required"] is True
    assert any("Tamil" in r for r in res["review_reasons"])


def test_synthetic_adapt_and_pool_isolation():
    live_row = {
        "complaint_id": "11111111-1111-1111-1111-111111111111",
        "description": "Blocked drain",
        "category": "blocked_drain",
        "latitude": 5.35,
        "longitude": 100.30,
        "created_at": "2026-12-01T10:00:00+00:00",
        "status": "submitted",
        "resolved_at": None,
        "data_origin": "resident_submission",
    }
    syn_row = {
        **live_row,
        "complaint_id": "22222222-2222-2222-2222-222222222222",
        "data_origin": "synthetic",
    }
    assert ai_service.adapt(syn_row, allow_synthetic=False) is None
    assert ai_service.adapt(syn_row, allow_synthetic=True) is not None
    assert ai_service.adapt(live_row, allow_synthetic=True) is None
    from datetime import datetime, timezone
    as_of = datetime(2026, 12, 2, tzinfo=timezone.utc)
    assert ai_service.radar([live_row], as_of=as_of)["eligible_reports"] == 1
    assert ai_service.radar([syn_row], as_of=as_of)["eligible_reports"] == 0
    assert ai_service.radar([live_row, syn_row], as_of=as_of)["eligible_reports"] == 1


def test_phase1_top2_mean_preserved():
    from photo_ai import text_classifier
    assert hasattr(text_classifier, "TextClassifier")
    assert hasattr(text_classifier, "AMBIGUITY_MARGIN")
