"""Offline unit tests for CivicPulse Stage 1B v3 text improvements (EN/MS/Manglish priority; Tamil experimental)."""
from types import SimpleNamespace

import pytest

from photo_ai.multimodal_classifier import MultimodalClassifier
from photo_ai.output_adapter import prepare_output, validate_output
from photo_ai.text_classifier import (
    TextClassifier,
    detect_normal_or_resolved_statement,
    detect_unsupported_topics,
    has_supported_cue,
    has_zh_ta_script,
    normalize_malaysian_text,
    reports_odour,
)


def _mock_model(by_text, default=None):
    def classify(text, *, include_embedding=True):
        if text in by_text:
            return dict(by_text[text])
        if default is not None:
            return dict(default)
        raise AssertionError(f"Unexpected classify input: {text!r}")
    return MultimodalClassifier(text_classifier=SimpleNamespace(classify=classify))


def _res(category, score, second_category="pothole", second_score=0.45, oos=False, **extra):
    scores = {category: score, second_category: second_score}
    base = {
        "category": category,
        "matching_score": score,
        "category_scores": scores,
        "second_category": second_category,
        "second_score": second_score,
        "top_margin": round(score - second_score, 5),
        "ambiguous": (not oos and score >= 0.30 and (score - second_score) < 0.05),
        "out_of_scope": oos,
        "negative_matching_score": 0.25 if not oos else 0.72,
    }
    base.update(extra)
    return base


def test_malaysian_typo_and_abbreviation_normalization():
    assert "streetlight" in normalize_malaysian_text("Streetlite kat crossing dah mati").casefold()
    assert "longkang" in normalize_malaysian_text("Longkng blkng kdai sumbt")
    assert "tidak ada" in normalize_malaysian_text("xde bau pun")
    assert "teruk" in normalize_malaysian_text("banjir terukkkk")
    assert "block x bau busuk" in normalize_malaysian_text("Block X bau busuk").casefold()


def test_odour_block_x_and_negation():
    assert reports_odour("Block X bau busuk teruk dekat lift.") is True
    assert reports_odour("Blok X bau sampah reput") is True
    assert reports_odour("x ada bau busuk") is False
    assert reports_odour("x bau busuk pun sini") is False
    assert reports_odour("xde bau") is False
    assert reports_odour("Tiada bau busuk") is False
    assert reports_odour("这里每晚有很严重的恶臭") is True
    assert reports_odour("这里没有异味") is False
    assert reports_odour("இங்கு கடுமையான துர்நாற்றம் வீசுகிறது") is True
    assert reports_odour("இங்கு கெட்ட வாடை இல்லை") is False


def test_unsupported_topics_and_compound_safety():
    assert "water_supply_disruption" in detect_unsupported_topics("No water supply since 8am, PBA cut water.")
    assert "internet_or_telco" in detect_unsupported_topics("Unifi WiFi down all morning, no internet.")
    assert "traffic_light" in detect_unsupported_topics("Broken traffic light at Komtar junction.")
    assert "traffic_light" in detect_unsupported_topics("Lampu isyarat rosak di simpang utama.")
    assert detect_normal_or_resolved_statement("Everything is clean now and working normally.") is True
    # Compound cases keep supported cue alive
    assert has_supported_cue("Traffic light is down and there is a deep pothole right at the junction.") is True
    assert has_supported_cue("No water flowing out of the blocked drain behind the shops.") is True


def test_script_gating_keeps_latin_isolated():
    assert has_zh_ta_script("Longkang tersumbat teruk") is False
    assert has_zh_ta_script("Road flooded after heavy rain") is False
    assert has_zh_ta_script("路灯坏了") is True
    assert has_zh_ta_script("தெருவிளக்கு எரியவில்லை") is True


def test_unsupported_and_insufficient_outcomes():
    m = _mock_model({
        "Unifi wifi down since morning, no internet.": _res("streetlight_out", 0.35, oos=True),
        "Problem kat sini lagi, pls check.": _res("blocked_drain", 0.24, "pothole", 0.22),
    })
    un = m.analyse(description="Unifi wifi down since morning, no internet.", include_embedding=False)
    assert un["category"] is None and un["accepted"] is False
    assert un["scope_status"] == "unsupported" and un["decision_method"] == "out_of_scope"
    assert un["text_out_of_scope"] is True and un["review_required"] is True
    assert validate_output(prepare_output(un))

    ii = m.analyse(description="Problem kat sini lagi, pls check.", include_embedding=False)
    assert ii["category"] is None and ii["accepted"] is False
    assert ii["scope_status"] == "insufficient_information"
    assert ii["text_out_of_scope"] is False and ii["review_required"] is True


def test_close_margin_abstains_for_officer_review():
    m = _mock_model({
        "Banjir sampai lutut": _res("flooding", 0.65, "pothole", 0.62),
    })
    r = m.analyse(description="Banjir sampai lutut", include_embedding=False)
    assert r["category"] is None and r["accepted"] is False
    assert r["decision_method"] == "ambiguous_review"
    assert r["scope_status"] == "insufficient_information"
    assert r["review_required"] is True
    assert any("too close" in reason.lower() for reason in r["review_reasons"])


def test_title_and_description_priority_rules():
    desc_sl = "Streetlight outside the school is off and dark at night."
    desc_un = "No water supply to our house since 8am, PBA cut water."
    desc_vague = "Problem kat sini lagi, pls check."
    combined_d17 = "Lampu tepi jeti. Problem kat sini lagi, pls check."

    m = _mock_model({
        desc_sl: _res("streetlight_out", 0.78, "pothole", 0.42),
        "Flooding at main road": _res("flooding", 0.74, "pothole", 0.35),
        desc_un: _res("flooding", 0.41, "blocked_drain", 0.39),
        "Deep pothole emergency": _res("pothole", 0.77, "flooding", 0.30),
        desc_vague: _res("blocked_drain", 0.24, "pothole", 0.22),
        combined_d17: _res("streetlight_out", 0.62, "pothole", 0.35),
    })

    # Misleading title MUST NOT override clear supported description
    r1 = m.analyse(title="Flooding at main road", description=desc_sl, include_embedding=False)
    assert r1["category"] == "streetlight_out" and r1["review_required"] is True
    assert r1["text_source"] == "description"

    # Misleading title MUST NOT override clear unsupported description
    r2 = m.analyse(title="Deep pothole emergency", description=desc_un, include_embedding=False)
    assert r2["category"] is None and r2["scope_status"] == "unsupported"
    assert r2["text_out_of_scope"] is True

    # Vague description recovers from clear title (Demo 17)
    r3 = m.analyse(title="Lampu tepi jeti", description=desc_vague, include_embedding=False)
    assert r3["category"] == "streetlight_out" and r3["title_used"] is True
    assert r3["review_required"] is True and r3["scope_status"] == "needs_review"


def test_text_classifier_top2_mean():
    clf = TextClassifier.__new__(TextClassifier)
    clf.score_mode = "top2_mean"
    assert clf._aggregate_score([0.9, 0.5, 0.2]) == pytest.approx(0.7)
    clf.score_mode = "max"
    assert clf._aggregate_score([0.9, 0.5, 0.2]) == pytest.approx(0.9)


def test_tamil_text_not_split_by_normalizer():
    sample = "இங்கு கடுமையான துர்நாற்றம் வீசுகிறது"
    assert normalize_malaysian_text(sample) == sample
    assert "internet_or_telco" in detect_unsupported_topics("எங்கள் வீட்டில் வைஃபை மற்றும் இணைய இணைப்பு காலை முதல் துண்டிக்கப்பட்டுள்ளது.")
    assert "traffic_light" in detect_unsupported_topics("முக்கிய சந்திப்பில் போக்குவரத்து விளக்கு வேலை செய்யவில்லை.")


def test_not_working_is_not_treated_as_resolved():
    assert detect_normal_or_resolved_statement("road lamp dpn surau fliker & unwrkng malamni.") is False
    assert detect_normal_or_resolved_statement("Streetlight is not working tonight.") is False


def test_v3_fumes_odour_detection_and_negation():
    assert reports_odour("Unbearable rotting garbage fumes drift straight into our kitchen window at dusk.") is True
    assert reports_odour("Horrible sewage fumes seep into the apartments near the pumping station.") is True
    assert reports_odour("Tiada bau hancing atau fumes di sini.") is False
    assert reports_odour("No garbage fumes here today.") is False


def test_v3_supported_cues_malay_streetlight_and_pothole():
    # Exact cases previously dropped by best_negative_score > best_score in v2
    assert has_supported_cue("Lampu jalan sepanjang laluan pejalan kaki ke stesen tidak menyala sejak tiga malam.") is True
    assert has_supported_cue("Tiang lampu di lintasan sekolah padam sepenuhnya selepas waktu senja.") is True
    assert has_supported_cue("Permukaan aspal berhampiran simpang lampu pecah dan berlubang besar.") is True
    # Active defect with normalized "not working" must not be suppressed by RESOLVED_RE
    assert has_supported_cue("road lamp dpn surau fliker & unwrkng malamni.") is True
    # Reverse Malay word order and wider clause distance
    assert has_supported_cue("Lampu jalan di sepanjang kawasan parkir bersebelahan surau dan dewan orang ramai tidak menyala.") is True
    assert has_supported_cue("Padam terus lampu jalan depan kedai.") is True
    # Still rejects resolved/negated statements
    assert has_supported_cue("Lampu jalan berfungsi seperti biasa.") is False
    assert has_supported_cue("Tiada bau busuk lagi, longkang depan kedai sudah bersih sepenuhnya.") is False
    assert has_supported_cue("Lampu isyarat di simpang tiga padam dan kereta hampir bertembung.") is False


def test_v3_negative_similarity_cannot_drop_explicit_supported_defect():
    import numpy as np
    from photo_ai.text_classifier import CORE_CATEGORY_DESCRIPTIONS

    cats = list(CORE_CATEGORY_DESCRIPTIONS.keys())
    idx = {c: i for i, c in enumerate(cats)}

    # Synthetic 6D unit vectors: streetlight_out = e_sl, negative ref = 0.99 * e_sl + tiny shift
    # so negative similarity exceeds best_score (>0.99 vs ~0.95) for an explicit defect sentence.
    class _FakeModel:
        def encode(self, text, normalize_embeddings=True, convert_to_numpy=True):
            v = np.zeros(len(cats), dtype=float)
            v[idx["streetlight_out"]] = 1.0
            return v

    clf = TextClassifier.__new__(TextClassifier)
    clf.score_mode = "max"
    clf.include_zh_ta = False
    clf.model = _FakeModel()
    clf.core_category_embeddings = {}
    for c in cats:
        vec = np.zeros(len(cats), dtype=float)
        vec[idx[c]] = 0.90 if c == "streetlight_out" else 0.20
        clf.core_category_embeddings[c] = np.array([vec])
    # Deliberately make negative vector score higher than category vector (0.98 > 0.90)
    neg_vec = np.zeros(len(cats), dtype=float)
    neg_vec[idx["streetlight_out"]] = 0.98
    clf.core_negative_embeddings = np.array([neg_vec])
    clf.category_embeddings = clf.core_category_embeddings
    clf.negative_embeddings = clf.core_negative_embeddings
    clf.zh_ta_category_embeddings = {}
    clf.zh_ta_negative_embeddings = None

    # Explicit Malay streetlight complaint MUST NOT be dropped to unsupported
    kept = clf.classify(
        "Lampu jalan sepanjang laluan pejalan kaki ke stesen tidak menyala sejak tiga malam.",
        include_embedding=False,
    )
    assert kept["out_of_scope"] is False
    assert kept["scope_status"] == "supported"
    assert kept["category"] == "streetlight_out"
    assert kept["negative_override_blocked"] is True

    # Normal/resolved complaint MUST still be rejected as unsupported
    resolved = clf.classify("Lampu jalan berfungsi seperti biasa.", include_embedding=False)
    assert resolved["out_of_scope"] is True
    assert resolved["scope_status"] == "unsupported"
    assert resolved["negative_override_blocked"] is False


def test_v3_both_vague_title_and_description_stays_insufficient():
    desc = "Serious problem here again."
    combined = "Pls check. Serious problem here again."
    m = _mock_model({
        desc: _res("blocked_drain", 0.28833, "pothole", 0.26585, oos=True),
        combined: _res("blocked_drain", 0.28833, "pothole", 0.26585, oos=True),
    })
    r = m.analyse(title="Pls check", description=desc, include_embedding=False)
    assert r["category"] is None and r["accepted"] is False
    assert r["scope_status"] == "insufficient_information"
    assert r["decision_method"] == "insufficient_evidence"
    assert r["text_out_of_scope"] is False
    assert r["review_required"] is True


def test_v3_single_arg_legacy_mock_compatibility():
    # Matches tests/test_photo_fusion.py where classify() only accepts one positional argument
    legacy_text_model = SimpleNamespace(
        classify=lambda text: {
            "category": "streetlight_out",
            "matching_score": 0.78,
        }
    )
    fusion = MultimodalClassifier(text_classifier=legacy_text_model)
    res = fusion.analyse(
        title="Dark walkway",
        description="Streetlight outside the school is off at night.",
        include_embedding=False,
    )
    assert res["category"] == "streetlight_out"
    assert res["text_source"] == "description"


def test_v3_water_supply_stopped_and_dry_taps_rule():
    assert "water_supply_disruption" in detect_unsupported_topics(
        "PBA water supply stopped at Taman Melati since dawn, taps are completely dry."
    )
