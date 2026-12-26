
from math import isfinite


POLICY_VERSION = "v1-experimental"

DEFAULT_THRESHOLD = 0.80


# Restrict observations to visible physical conditions.
SAFE_EVIDENCE = {
    "blocked_drain": {
        "rubbish_in_drain",
        "blocked_grate",
        "sediment_in_drain",
        "vegetation_in_drain"
    },

    "flooding": {
        "road_floodwater",
        "standing_road_water",
        "muddy_water"
    },

    "pothole": {
        "water_filled_pothole",
        "road_cracks",
        "road_depression",
        "loose_aggregate",
        "alligator_cracks"
    },

    "illegal_dumping": {
        "waste_pile",
        "household_bags",
        "construction_debris",
        "bulky_furniture"
    },

    "streetlight_out": {
        "broken_lantern",
        "fallen_pole"
    },

    # Odour cannot be verified from a photograph.
    "bad_odour": set()
}


OBSERVATION_DESCRIPTIONS = {
    "rubbish_in_drain":
        "Possible rubbish visible inside a drain.",

    "blocked_grate":
        "Possible debris covering a drainage grate.",

    "sediment_in_drain":
        "Possible sediment visible inside a drain.",

    "vegetation_in_drain":
        "Possible vegetation inside a drainage channel.",

    "road_floodwater":
        "Possible water covering a road surface.",

    "standing_road_water":
        "Possible accumulated water on a road.",

    "muddy_water":
        "Possible muddy or brown-coloured water.",

    "water_filled_pothole":
        "Possible water-filled road depression.",

    "road_cracks":
        "Possible visible cracks in road pavement.",

    "road_depression":
        "Possible depression in the road surface.",

    "loose_aggregate":
        "Possible loose stones on road pavement.",

    "alligator_cracks":
        "Possible interconnected pavement cracks.",

    "waste_pile":
        "Possible pile of discarded material.",

    "household_bags":
        "Possible discarded plastic rubbish bags.",

    "construction_debris":
        "Possible discarded construction material.",

    "bulky_furniture":
        "Possible discarded furniture.",

    "broken_lantern":
        "Possible visible damage to a lamp fixture.",

    "fallen_pole":
        "Possible fallen streetlight pole."
}


def filter_visual_evidence(
    image_prediction,
    observations,
    *,
    threshold=DEFAULT_THRESHOLD
):

    if (
        not isinstance(threshold, (int, float))
        or not isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise ValueError("Invalid evidence threshold.")

    if not image_prediction:
        return []

    # Only experimental V5 predictions are handled.
    if image_prediction.get("model_version") != "v5":
        return []

    if image_prediction.get("scope_accepted") is not True:
        return []

    if image_prediction.get("out_of_scope"):
        return []

    if image_prediction.get("image_status") != "review_required":
        return []

    if image_prediction.get(
        "automatic_final_category_assignment"
    ) is not False:
        return []

    category = image_prediction.get("category")

    allowed = SAFE_EVIDENCE.get(category, set())

    if not allowed:
        return []

    retained = {}

    for observation in observations or []:

        if not isinstance(observation, dict):
            continue

        label = observation.get("label")

        if label not in allowed:
            continue

        if observation.get("source") != "clip_zero_shot":
            continue

        score = observation.get("score")

        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not isfinite(score)
            or not 0 <= score <= 1
            or score < threshold
        ):
            continue

        item = {
            "label": label,

            "score": float(score),

            # Never present experimental evidence
            # as an established observation.
            "state": "uncertain",

            "source": "clip_zero_shot",

            "description": OBSERVATION_DESCRIPTIONS[label],

            "score_type":
                "uncalibrated_pairwise_clip_matching_score",

            "review_required": True,

            "experimental": True,

            "policy_version": POLICY_VERSION,

            "root_cause_eligible": False
        }

        # Keep only the strongest duplicate observation.
        previous = retained.get(label)

        if previous is None or score > previous["score"]:
            retained[label] = item

    return sorted(
        retained.values(),
        key=lambda item: item["score"],
        reverse=True
    )
