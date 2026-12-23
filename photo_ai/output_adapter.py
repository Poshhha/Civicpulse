
from math import isfinite


MODEL_NAME = "openai/clip-vit-base-patch32"

CATEGORIES = {
    "blocked_drain",
    "flooding",
    "pothole",
    "illegal_dumping",
    "streetlight_out",
    "bad_odour"
}


def build_evidence_payload(result):

    image = result.get("image_prediction")

    if not image or result.get("image_out_of_scope") or image["matching_score"] < 0.60:
        return None

    category_predictions = []

    for category, score in image["category_scores"].items():

        if category not in CATEGORIES or not isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid image category score")
        category_predictions.append({
            "category": category,
            "score": float(score)
        })

    category_predictions.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return {
        "schema_version": "1.0",
        "model": MODEL_NAME,
        "score_type": (
            "uncalibrated pairwise CLIP matching score"
        ),
        "category_predictions": category_predictions,
        "observations": result.get(
            "visual_evidence", []
        )
    }


def validate_output(result):

    required_fields = {
        "category",
        "accepted",
        "decision_method",
        "image_prediction",
        "text_prediction",
        "visual_evidence",
        "text_embedding",
        "review_required",
        "review_reasons",
        "image_out_of_scope",
        "text_out_of_scope"
    }

    missing = required_fields - result.keys()

    if missing:
        raise ValueError(
            f"Missing output fields: {missing}"
        )

    category = result["category"]

    if result["accepted"]:

        if category not in CATEGORIES:
            raise ValueError(
                "Invalid complaint category"
            )

    elif category is not None:

        raise ValueError(
            "Rejected complaint must not have a category"
        )

    embedding = result["text_embedding"]

    if embedding is not None:

        if len(embedding) != 384:
            raise ValueError(
                "Invalid embedding dimensions"
            )

        if not all(isfinite(x) for x in embedding):
            raise ValueError(
                "Embedding contains invalid values"
            )

        norm = sum(x * x for x in embedding) ** 0.5

        if abs(norm - 1.0) > 0.001:
            raise ValueError(
                "Embedding is not normalized"
            )

    if result["visual_evidence"]:
        from .visual_evidence import CATEGORY_EVIDENCE, EVIDENCE_PROMPTS
        image = result.get("image_prediction") or {}
        allowed = set(CATEGORY_EVIDENCE.get(image.get("category"), ())) & EVIDENCE_PROMPTS.keys()
    for observation in result["visual_evidence"]:
        if observation.get("label") not in allowed or observation.get("source") != "clip_zero_shot":
            raise ValueError("Unsupported AI observation")

        score = observation["score"]

        if not isfinite(score) or not 0 <= score <= 1:
            raise ValueError(
                "Invalid visual evidence score"
            )

        if observation["state"] not in {
            "present", "uncertain"
        }:
            raise ValueError(
                "Invalid evidence state"
            )

    if result["image_out_of_scope"]:

        if result["visual_evidence"]:
            raise ValueError(
                "Rejected images must not provide evidence"
            )

    return True


def prepare_output(result):

    validate_output(result)

    return {
        **result,
        "schema_version": "1.0",
        "root_cause_evidence": build_evidence_payload(
            result
        )
    }
