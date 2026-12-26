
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


    # Experimental V5 observations must never influence
    # automatic root-cause hypotheses.
    image_prediction = result.get("image_prediction") or {}

    if image_prediction.get("model_version") == "v5":
        return None

    image = result.get("image_prediction")

    if not image or result.get("image_out_of_scope"):
        return None

    is_v5 = image.get("model_version") == "v5"

    if is_v5:

        if (
            not image.get("scope_accepted")
            or image.get("image_status") != "review_required"
            or not result.get("visual_evidence")
        ):
            return None

    elif image["matching_score"] < 0.60:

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
        "category_score_type": image.get(
            "score_type",
            "uncalibrated_model_score"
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

    image = result.get("image_prediction") or {}

    if image.get("model_version") == "v5":

        if result["review_required"] is not True:

            raise ValueError(
                "V5 predictions require manual review"
            )

        if image.get(
            "automatic_final_category_assignment"
        ) is not False:

            raise ValueError(
                "V5 automatic category assignment is prohibited"
            )

        if not image.get("scope_accepted"):

            if image.get("category") is not None:

                raise ValueError(
                    "Rejected V5 image must not suggest a category"
                )

            if image.get("category_scores"):

                raise ValueError(
                    "Rejected V5 image must not expose category scores"
                )

            if result["visual_evidence"]:

                raise ValueError(
                    "Rejected V5 image must not provide visual evidence"
                )

        else:

            if image.get("image_status") != "review_required":

                raise ValueError(
                    "Invalid accepted V5 image status"
                )

            if image.get("category") not in CATEGORIES - {"bad_odour"}:

                raise ValueError(
                    "Invalid V5 image category"
                )

            scores = image.get("category_scores", {})

            if set(scores) != CATEGORIES - {"bad_odour"}:

                raise ValueError(
                    "Invalid V5 category score keys"
                )

            if not all(
                isfinite(score) and 0 <= score <= 1
                for score in scores.values()
            ):

                raise ValueError(
                    "Invalid V5 category scores"
                )

            if abs(sum(scores.values()) - 1.0) > 0.001:

                raise ValueError(
                    "V5 category scores are not normalized"
                )


    experimental = result.get(
        "experimental_visual_evidence", []
    )

    if not isinstance(experimental, list):
        raise ValueError(
            "Experimental evidence must be a list."
        )

    if experimental:
        from .evidence_safety import filter_visual_evidence

        experimental_image = result.get("image_prediction")

        if not experimental_image:
            raise ValueError(
                "Experimental evidence requires an image."
            )

        if result.get("review_required") is not True:
            raise ValueError(
                "Experimental evidence requires manual review."
            )

        if result.get("category") != experimental_image.get("category"):
            raise ValueError(
                "Experimental evidence category mismatch."
            )

        if result.get("decision_method") == "conflict_review":
            raise ValueError(
                "Conflicting predictions cannot provide evidence."
            )

        expected = filter_visual_evidence(
            experimental_image,
            experimental
        )

        if experimental != expected:
            raise ValueError(
                "Invalid experimental visual evidence."
            )

    image_for_safety = result.get("image_prediction") or {}

    if image_for_safety.get("model_version") == "v5":
        if result.get("visual_evidence"):
            raise ValueError(
                "V5 evidence must remain separate from legacy evidence."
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
