import re
import os
import logging
from functools import cached_property

from .image_classifier import ImageClassifier
from .image_classifier_v5 import V5ImageClassifier
from .evidence_safety import filter_visual_evidence

logger = logging.getLogger(__name__)
from .text_classifier import (
    AMBIGUITY_MARGIN,
    TextClassifier,
    detect_normal_or_resolved_statement,
    detect_unsupported_topics,
    has_supported_cue,
    is_negated_clause,
    normalize_malaysian_text,
    reports_odour,
    split_clauses,
)
from .visual_evidence import VisualEvidenceExtractor


VAGUE_WORDS = {
    "a", "ada", "again", "all", "and", "area", "asap", "bad", "berlaku", "check", "condition",
    "dah", "dan", "dekat", "di", "dirty", "fast", "fix", "got", "hal", "happening", "help",
    "here", "ini", "inspect", "issue", "is", "its", "it", "juga", "jugak", "kat", "kindly",
    "kotor", "kot", "lagi", "lah", "leh", "like", "lokasi", "look", "looks", "lor", "macam",
    "masalah", "masih", "matter", "meh", "need", "ni", "pls", "please", "plz", "perkara",
    "problem", "pun", "really", "rosak", "sangat", "see", "seee", "semula", "serious", "serius",
    "sini", "situation", "so", "solve", "something", "still", "sudah", "takung", "bertakung",
    "tempat", "tengok", "teruk", "thank", "thanks", "that", "the", "there", "thing", "things",
    "this", "tolong", "tlg", "tq", "tqvm", "urgent", "very", "water", "air", "bau", "odour",
    "odor", "smell", "now", "today", "hari", "sekarang", "cepat", "segera",
    "这里", "看看", "有问题", "请检查", "麻烦", "இங்கே", "பாருங்கள்", "பிரச்சனை", "உதவி",
}

VAGUE_ZH_TA_RE = re.compile(
    r"^(?:这里|这边|此处)?(?:一直|又)?(?:有问题|有状况|不太对|出问题了?)(?:[，,。！？\s]*(?:请|麻烦)?(?:检查|看看|处理|查看)(?:一下)?)?[。！？.!\s]*$"
    r"|^(?:இங்கே|இங்கு)?\s*(?:பிரச்சனை|பிரச்சினை|சிக்கல்)\s*(?:உள்ளது|இருக்கிறது)?[,.!\s]*(?:பாருங்கள்|சரி\s*செய்யுங்கள்|உதவுங்கள்)?[,.!\s]*$",
)

TEXT_MIN_MATCH = 0.40
TITLE_CONTRADICTION_MIN_MATCH = 0.50
GENERIC_PLACEHOLDER_TITLES = {
    "photo report",
    "report",
    "issue",
    "complaint",
    "untitled",
    "no title",
}
TAMIL_SCRIPT_RE = re.compile(r"[\u0B80-\u0BFF]")
SUPPORTED_CUE_PATTERNS = {
    "blocked_drain": re.compile(r"\b(?:drain|drains|longkang|parit|clogged|blocked|tersumbat|sewer)\b", re.I),
    "flooding": re.compile(r"\b(?:flood|flooding|flooded|banjir|submerged|waterlogged)\b", re.I),
    "pothole": re.compile(r"\b(?:pothole|potholes|lubang\s+jalan|berlubang|crater|damaged\s+road)\b", re.I),
    "illegal_dumping": re.compile(r"\b(?:illegal\s+dump|dumping|rubbish|trash|garbage|sampah|waste\s+pile)\b", re.I),
    "streetlight_out": re.compile(r"\b(?:streetlight|street\s+light|lamp\s+post|lampu\s+jalan|dark\s+road|light\s+out)\b", re.I),
    "bad_odour": re.compile(r"\b(?:odour|odor|smell|stink|stench|bau\s+busuk|busuk|foul\s+smell)\b", re.I),
}


def _contains_tamil(text):
    return bool(TAMIL_SCRIPT_RE.search(text or ""))


def _detect_explicit_issues(text):
    """Identify distinct supported categories explicitly supported by text cues.
    Close model scores alone never qualify as multiple issues."""
    normalized = normalize_malaysian_text(text or "")
    if not normalized:
        return []
    found = []
    for cat, pattern in SUPPORTED_CUE_PATTERNS.items():
        if cat == "bad_odour":
            if reports_odour(normalized):
                found.append(cat)
            continue
        for clause in split_clauses(normalized):
            if pattern.search(clause) and not is_negated_clause(clause):
                found.append(cat)
                break
    return found


def vague_description(description):
    normalized = normalize_malaysian_text(description or "")
    if not normalized:
        return True
    if VAGUE_ZH_TA_RE.match(normalized):
        return True
    words = re.findall(r"[^\W\d_]+", normalized.casefold())
    if not words:
        return True
    stripped = re.sub(r"[\s.,!?;:。！？；]+", "", normalized)
    if stripped in VAGUE_WORDS:
        return True
    return all(word in VAGUE_WORDS for word in words)


def _text_top_margin(text_result):
    if not text_result:
        return None
    if text_result.get("top_margin") is not None:
        return float(text_result["top_margin"])
    scores = sorted((text_result.get("category_scores") or {}).values(), reverse=True)
    if len(scores) >= 2:
        return float(scores[0] - scores[1])
    return None


def _clean_title(title, description):
    t = (title or "").strip()
    d = (description or "").strip()
    if not t or t.casefold() in GENERIC_PLACEHOLDER_TITLES:
        return ""
    if d and t.casefold() in d.casefold():
        return ""
    return t


def _combine_title_and_description(title, description):
    sep = "" if title.endswith((".", "!", "?", "。", "！", "？")) else "."
    return f"{title}{sep} {description}"


def _call_text_classify(text_classifier, text, *, include_embedding):
    """Support both full TextClassifier and single-arg mocks in legacy tests."""
    if include_embedding:
        return text_classifier.classify(text)
    try:
        return text_classifier.classify(text, include_embedding=False)
    except TypeError as exc:
        if "include_embedding" not in str(exc):
            raise
        return text_classifier.classify(text)


def _evaluate_single_text(text_classifier, text, *, include_embedding):
    """Evaluate a single text string with all guardrails before fusion."""
    result = _call_text_classify(text_classifier, text, include_embedding=include_embedding)
    reasons = []
    vague = vague_description(text) and not (
        reports_odour(text) and re.search(r"\bbad\b", text, re.I)
    )

    # Read rule-based signals even if caller passed a minimal mock TextClassifier
    unsupported_topics = list(result.get("unsupported_topics") or [])
    if "unsupported_topics" not in result:
        unsupported_topics = detect_unsupported_topics(text)
        if detect_normal_or_resolved_statement(text) and "status_normal_or_resolved" not in unsupported_topics:
            unsupported_topics.append("status_normal_or_resolved")
    compound_supported = bool(
        result.get("compound_supported")
        if "compound_supported" in result
        else (unsupported_topics and has_supported_cue(text))
    )

    # Vague text must be checked BEFORE treating weak cosine scores as out-of-scope
    # so short notes like "Problem kat sini lagi, pls check." can recover from title.
    if vague:
        return {
            "raw": result,
            "valid": False,
            "out_of_scope": False,
            "ambiguous": False,
            "vague": True,
            "weak": False,
            "scope_status": "insufficient_information",
            "unsupported_topics": [],
            "reasons": ["Description is too general to identify an issue."],
        }

    # Explicit rule-based unsupported topic without any supported compound issue
    if unsupported_topics and not compound_supported:
        readable = ", ".join(t.replace("_", " ") for t in unsupported_topics)
        return {
            "raw": result,
            "valid": False,
            "out_of_scope": True,
            "ambiguous": False,
            "vague": False,
            "weak": False,
            "scope_status": "unsupported",
            "unsupported_topics": unsupported_topics,
            "reasons": [f"Complaint appears unrelated to the 6 supported categories ({readable})."],
        }

    if result.get("out_of_scope") and not compound_supported:
        return {
            "raw": result,
            "valid": False,
            "out_of_scope": True,
            "ambiguous": False,
            "vague": False,
            "weak": False,
            "scope_status": "unsupported",
            "unsupported_topics": unsupported_topics,
            "reasons": ["Description may be unrelated to supported complaint categories."],
        }

    score = float(result.get("matching_score") or 0.0)
    if score < TEXT_MIN_MATCH:
        return {
            "raw": result,
            "valid": False,
            "out_of_scope": False,
            "ambiguous": False,
            "vague": False,
            "weak": True,
            "scope_status": "insufficient_information",
            "unsupported_topics": unsupported_topics,
            "reasons": ["Weak text category match."],
        }

    text_category = result.get("category")
    if text_category == "bad_odour":
        if not reports_odour(text):
            return {
                "raw": result,
                "valid": False,
                "out_of_scope": False,
                "ambiguous": False,
                "vague": False,
                "weak": False,
                "scope_status": "insufficient_information",
                "unsupported_topics": unsupported_topics,
                "reasons": ["No clear affirmative smell report. Check the description."],
            }
        reasons.append("Odour cannot be verified visually.")

    if compound_supported:
        readable = ", ".join(t.replace("_", " ") for t in unsupported_topics)
        reasons.append(
            f"Complaint mentions an unsupported topic ({readable}) alongside a possible supported issue. Officer review required."
        )

    margin = _text_top_margin(result)
    ambiguous = bool(result.get("ambiguous")) or (margin is not None and margin < AMBIGUITY_MARGIN)
    if ambiguous:
        second_cat = result.get("second_category")
        second_score = result.get("second_score")
        if second_cat is None and isinstance(result.get("category_scores"), dict):
            ranked = sorted(result["category_scores"].items(), key=lambda x: x[1], reverse=True)
            if len(ranked) >= 2:
                second_cat, second_score = ranked[1]
        detail = (
            f" ({text_category}: {score:.3f} vs {second_cat}: {float(second_score):.3f})"
            if second_cat is not None and second_score is not None
            else ""
        )
        return {
            "raw": result,
            "valid": False,
            "out_of_scope": False,
            "ambiguous": True,
            "vague": False,
            "weak": False,
            "scope_status": "insufficient_information",
            "unsupported_topics": unsupported_topics,
            "reasons": [f"Top two text categories are too close{detail}. Officer review required."],
        }

    return {
        "raw": result,
        "valid": True,
        "out_of_scope": False,
        "ambiguous": False,
        "vague": False,
        "weak": False,
        "scope_status": "needs_review" if reasons else "supported",
        "unsupported_topics": unsupported_topics,
        "reasons": reasons,
    }


def _resolve_text_assessment(text_classifier, description, title, *, include_embedding):
    """Apply title/description priority so misleading titles never override clear descriptions."""
    raw_desc = (description or "").strip()
    clean_title = _clean_title(title, raw_desc)

    if not raw_desc and not clean_title:
        return None

    if not raw_desc and clean_title:
        ev = _evaluate_single_text(text_classifier, clean_title, include_embedding=include_embedding)
        ev["reasons"].append("Assessed using complaint title only because description was empty.")
        ev["text_source"] = "title_only"
        ev["title_used"] = True
        if ev["valid"]:
            ev["scope_status"] = "needs_review"
        return ev

    desc_ev = _evaluate_single_text(text_classifier, raw_desc, include_embedding=include_embedding)
    desc_ev["text_source"] = "description"
    desc_ev["title_used"] = False

    if not clean_title:
        return desc_ev

    # Clear description (either valid supported category OR clearly unsupported) ALWAYS wins.
    if desc_ev["valid"] or desc_ev["out_of_scope"]:
        title_ev = _evaluate_single_text(text_classifier, clean_title, include_embedding=False)
        title_cat = (title_ev["raw"] or {}).get("category")
        desc_cat = (desc_ev["raw"] or {}).get("category")
        title_score = float((title_ev["raw"] or {}).get("matching_score") or 0.0)

        if desc_ev["valid"] and title_ev["valid"] and title_cat != desc_cat and title_score >= TITLE_CONTRADICTION_MIN_MATCH:
            desc_ev["reasons"].append(
                f"Title suggests {title_cat.replace('_', ' ')} while description suggests {desc_cat.replace('_', ' ')}; description was prioritized. Officer review required."
            )
            desc_ev["scope_status"] = "needs_review"
        elif desc_ev["valid"] and title_ev["out_of_scope"]:
            desc_ev["reasons"].append(
                "Title appears unrelated to supported categories while description describes a supported issue; description was prioritized. Officer review required."
            )
            desc_ev["scope_status"] = "needs_review"
        elif desc_ev["out_of_scope"] and title_ev["valid"] and title_score >= TITLE_CONTRADICTION_MIN_MATCH:
            desc_ev["reasons"].append(
                f"Title suggests {title_cat.replace('_', ' ')}, but description is outside supported scope; description was prioritized. Officer review required."
            )
        return desc_ev

    # Description was vague, weak, or ambiguous -> try title + description context.
    combined = _combine_title_and_description(clean_title, raw_desc)
    comb_ev = _evaluate_single_text(text_classifier, combined, include_embedding=include_embedding)
    comb_ev["text_source"] = "title_and_description"
    comb_ev["title_used"] = True
    if comb_ev["valid"]:
        comb_ev["reasons"].append(
            "Description was brief or unclear; complaint title was used for context. Officer review required."
        )
        comb_ev["scope_status"] = "needs_review"
        return comb_ev
    if comb_ev["out_of_scope"]:
        if vague_description(clean_title) and vague_description(raw_desc):
            comb_ev["out_of_scope"] = False
            comb_ev["vague"] = True
            comb_ev["scope_status"] = "insufficient_information"
            comb_ev["reasons"] = ["Both title and description are too general to identify an issue."]
            return comb_ev
        comb_ev["reasons"].append(
            "Description was brief; combined with title, the complaint appears outside the 6 supported categories."
        )
        return comb_ev
    # Still vague, weak, or ambiguous even with title.
    return comb_ev


class MultimodalClassifier:
    def __init__(self, text_classifier=None, image_version=None):
        self.text_classifier = text_classifier or TextClassifier()

        self.image_version = (
            image_version
            or os.getenv("PHOTO_AI_VERSION", "legacy")
        ).strip().lower()

        if self.image_version not in {"legacy", "v5"}:
            raise ValueError("Unsupported Photo AI version.")

    @cached_property
    def evidence_extractor(self):
        return VisualEvidenceExtractor(threshold=0.65)

    @cached_property
    def image_classifier(self):
        clip = self.evidence_extractor
        classifier_type = (
            V5ImageClassifier
            if self.image_version == "v5"
            else ImageClassifier
        )

        return classifier_type(
            model=clip.model,
            processor=clip.processor,
            device=clip.device
        )

    def analyse(self, image_path=None, description="", *, title="", include_embedding=True):
        raw_desc = (description or "").strip()
        raw_title = (title or "").strip()
        if not image_path and not raw_desc and not _clean_title(raw_title, raw_desc):
            raise ValueError("Provide an image, description, or meaningful title.")

        review_reasons = []
        image_result = None

        if image_path:
            try:
                image_result = self.image_classifier.classify(image_path)
            except Exception:
                if self.image_version != "v5":
                    raise

                logger.exception("V5 Photo AI unavailable.")

                image_result = {
                    "category": None,
                    "matching_score": 0.0,
                    "category_scores": {},
                    "score_type": "uncalibrated_model_score",
                    "model_version": "v5",
                    "image_status": "unavailable",
                    "scope_accepted": False,
                    "out_of_scope": False,
                    "review_required": True,
                    "reason_codes": ["model_unavailable"],
                    "message": "Photo AI unavailable. Use text or manual review.",
                    "automatic_final_category_assignment": False,
                }
        text_ev = _resolve_text_assessment(
            self.text_classifier, raw_desc, raw_title, include_embedding=include_embedding
        )
        text_result = text_ev["raw"] if text_ev else None

        # Scores from the two models have different scales. Never compare them directly.
        image_out_of_scope = bool(image_result and image_result.get("out_of_scope"))
        text_out_of_scope = bool(text_ev and text_ev["out_of_scope"])
        is_v5 = bool(
            image_result
            and image_result.get("model_version") == "v5"
        )

        if is_v5:
            valid_image = bool(
                image_result.get("scope_accepted") is True
                and not image_out_of_scope
                and image_result.get("category")
                and image_result.get("image_status") == "review_required"
            )

            review_reasons.append(
                image_result.get("message")
                or "V5 image prediction requires manual review."
            )
        else:
            valid_image = bool(
                image_result and not image_out_of_scope
            )
        valid_text = bool(text_ev and text_ev["valid"])

        if image_out_of_scope:
            review_reasons.append("Photograph may be unrelated to supported complaint categories.")
        if valid_image and not is_v5 and image_result["matching_score"] < 0.60:
            review_reasons.append("Weak image category match.")
            valid_image = False

        if text_ev:
            review_reasons.extend(text_ev["reasons"])

        image_category = image_result["category"] if image_result else None
        text_category = text_result["category"] if text_result else None

        category = None
        scope_status = "insufficient_information"
        if valid_image and valid_text:
            if image_category == text_category:
                category, decision = image_category, "image_text_agreement"
                scope_status = "needs_review" if review_reasons else "supported"
            else:
                review_reasons.append("Image and text suggest different categories.")
                scores = sorted(image_result["category_scores"].values(), reverse=True)
                strong = (
                    image_result["matching_score"] >= 0.90
                    and len(scores) >= 2
                    and scores[0] - scores[1] >= 0.30
                )
                if strong and not is_v5 and text_category != "bad_odour":
                    category, decision = image_category, "strong_image_preference"
                    scope_status = "needs_review"
                else:
                    if text_category == "bad_odour":
                        review_reasons.append(
                            "Bad odour text evidence was preserved; conflicting visual evidence still requires officer review."
                        )
                    decision = "conflict_review"
                    scope_status = "insufficient_information"
        elif valid_image:
            category = image_category
            decision = "image_preference_invalid_text" if text_result else "image_only"
            scope_status = "needs_review" if review_reasons else "supported"
        elif valid_text:
            category = text_category
            decision = "text_preference_invalid_image" if image_result else "text_only"
            scope_status = "needs_review" if review_reasons else "supported"
        else:
            if text_ev and text_ev["ambiguous"]:
                decision = "ambiguous_review"
                scope_status = "insufficient_information"
            elif image_out_of_scope or text_out_of_scope:
                decision = "out_of_scope"
                scope_status = "unsupported"
            else:
                decision = "insufficient_evidence"
                scope_status = "insufficient_information"

        # Only probe the image model's own category. A text guess must not
        # manufacture extra visual cues for a conflicting category.
        visual_evidence = []
        if valid_image and not is_v5:
            visual_evidence = self.evidence_extractor.analyze(image_path, image_category)["observations"]

        experimental_visual_evidence = []

        if (
            is_v5
            and valid_image
            and category == image_category
            and decision in {
                "image_only",
                "image_text_agreement",
                "image_preference_invalid_text",
            }
            and not (
                text_category
                and text_category != image_category
            )
        ):
            try:
                raw_evidence = self.evidence_extractor.analyze(
                    image_path,
                    image_category
                )

                experimental_visual_evidence = filter_visual_evidence(
                    image_result,
                    raw_evidence.get("observations", [])
                )

                if experimental_visual_evidence:
                    review_reasons.append(
                        "Experimental visual observations "
                        "require officer verification."
                    )

            except Exception:
                logger.exception("Experimental visual evidence unavailable.")
                experimental_visual_evidence = []

                review_reasons.append(
                    "Experimental visual evidence unavailable."
                )


        # Mandatory officer review for Tamil complaints (experimental support).
        effective_text = " ".join(part for part in (_clean_title(raw_title, raw_desc), raw_desc) if part).strip()
        is_tamil = _contains_tamil(effective_text) or (
            isinstance(text_result, dict) and str(text_result.get("language") or "").lower() == "ta"
        )
        if is_tamil:
            tamil_note = "Tamil complaint classification remains experimental; mandatory officer review required."
            if tamil_note not in review_reasons:
                review_reasons.append(tamil_note)
            if category is not None and scope_status == "supported":
                scope_status = "needs_review"

        # Identify multiple issues ONLY when explicit text/evidence cues support >1 category.
        # Close category scores are treated as uncertainty, never proof of multiple issues.
        detected_issues = _detect_explicit_issues(effective_text)
        multi_issue_detected = len(detected_issues) >= 2
        if multi_issue_detected:
            issue_note = (
                "Multiple supported issues explicitly mentioned in complaint text: "
                + ", ".join(c.replace("_", " ") for c in detected_issues)
                + ". Officer review required."
            )
            if issue_note not in review_reasons:
                review_reasons.append(issue_note)
            if category is not None and scope_status == "supported":
                scope_status = "needs_review"

        accepted = category is not None
        review_required = bool(review_reasons) or not accepted

        return {
            "category": category,
            "decision_method": decision,
            "scope_status": scope_status,
            "unsupported_topics": text_ev["unsupported_topics"] if text_ev else [],
            "text_source": text_ev["text_source"] if text_ev else None,
            "title_used": bool(text_ev["title_used"]) if text_ev else False,
            "detected_issues": detected_issues,
            "multi_issue_detected": multi_issue_detected,
            "tamil_experimental_review": is_tamil,
            "score_note": (
                "Image and text model scores use incompatible scales and are uncalibrated "
                "matching scores, not verified probabilities. They are never averaged."
            ),
            "image_prediction": image_result,
            "text_prediction": text_result,
            "visual_evidence": visual_evidence,
            "experimental_visual_evidence": experimental_visual_evidence,
            "text_embedding": (
                text_result.get("embedding") if text_result else None
            ),
            "review_required": (is_v5 or (review_required)),
            "review_reasons": review_reasons,
            "accepted": accepted,
            "image_out_of_scope": image_out_of_scope,
            "text_out_of_scope": text_out_of_scope,
        }
