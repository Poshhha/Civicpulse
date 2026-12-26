
import json
import math
import hashlib

from pathlib import Path
from dataclasses import dataclass, asdict

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]

DEFAULT_CONFIG = (
    ROOT / "photo_ai/models/v3"
    / "rejection_config.json"
)

DEFAULT_MODEL = (
    ROOT / "photo_ai/models/v3"
    / "image_classifier.joblib"
)


@dataclass
class RejectionDecision:

    status: str
    accepted: bool
    reason_codes: list
    message: str
    policy_version: str

    def to_dict(self):
        return asdict(self)


class RejectionPolicy:

    def __init__(
        self,
        config_path=DEFAULT_CONFIG,
        model_path=DEFAULT_MODEL
    ):

        self.config_path = Path(config_path)
        self.model_path = Path(model_path)

        self.config = json.loads(
            self.config_path.read_text(
                encoding="utf-8"
            )
        )

        self.thresholds = self.config["thresholds"]

        self.version = self.config[
            "policy_version"
        ]

        expected_hash = self.config[
            "model_sha256"
        ]

        actual_hash = hashlib.sha256(
            self.model_path.read_bytes()
        ).hexdigest()

        if actual_hash != expected_hash:

            raise ValueError(
                "Rejection configuration does not "
                "match the classifier artifact."
            )

        for name in [
            "min_top_score",
            "min_class_margin",
            "min_clip_scope_margin"
        ]:

            value = self.thresholds[name]

            if value is not None:

                if not math.isfinite(float(value)):

                    raise ValueError(
                        f"Invalid threshold: {name}"
                    )

    def decision(
        self,
        status,
        reasons,
        message
    ):

        return RejectionDecision(
            status=status,
            accepted=(status == "reliable"),
            reason_codes=reasons,
            message=message,
            policy_version=self.version
        )

    # =================================================
    # BASIC IMAGE QUALITY CHECK
    # =================================================

    def inspect_image(self, image_path):

        if not image_path:

            return self.decision(
                "insufficient_image",
                ["missing_image"],
                "No photograph was provided."
            )

        try:

            with Image.open(image_path) as source:

                image = ImageOps.exif_transpose(
                    source
                ).convert("RGB")

                image.load()

                width, height = image.size

                # Conservative pilot quality guard.
                # This is not a tuned threshold.

                if min(width, height) < 64:

                    return self.decision(
                        "insufficient_image",
                        ["image_resolution_too_low"],
                        "Please provide a larger "
                        "and clearer photograph."
                    )

                extrema = image.getextrema()

                # Detect completely uniform images.

                if all(
                    low == high
                    for low, high in extrema
                ):

                    return self.decision(
                        "insufficient_image",
                        ["uniform_image"],
                        "The photograph does not "
                        "contain usable visual detail."
                    )

        except Exception:

            return self.decision(
                "insufficient_image",
                ["unreadable_image"],
                "The photograph could not be read."
            )

        return None

    # =================================================
    # VALIDATION-TUNED SCORE ASSESSMENT
    # =================================================

    def assess(
        self,
        top_score,
        class_margin,
        clip_scope_margin
    ):

        try:

            values = [
                float(top_score),
                float(class_margin),
                float(clip_scope_margin)
            ]

            if not all(
                math.isfinite(v)
                for v in values
            ):

                raise ValueError(
                    "Non-finite scores"
                )

            if not 0 <= values[0] <= 1:
                raise ValueError("Invalid top score")

            if not 0 <= values[1] <= values[0]:
                raise ValueError("Invalid class margin")

            if not -1 <= values[2] <= 1:
                raise ValueError("Invalid scope margin")

        except (TypeError, ValueError):

            return self.decision(
                "uncertain",
                ["invalid_model_scores"],
                "The image prediction could not "
                "be assessed reliably."
            )

        score, margin, scope = values

        reasons = []

        min_score = self.thresholds[
            "min_top_score"
        ]

        min_margin = self.thresholds[
            "min_class_margin"
        ]

        min_scope = self.thresholds[
            "min_clip_scope_margin"
        ]

        if (
            min_score is not None
            and score < min_score
        ):

            reasons.append(
                "low_classification_score"
            )

        if (
            min_margin is not None
            and margin < min_margin
        ):

            reasons.append(
                "insufficient_class_margin"
            )

        if (
            min_scope is not None
            and scope < min_scope
        ):

            reasons.append(
                "insufficient_clip_scope_margin"
            )

        if not reasons:

            return self.decision(
                "reliable",
                [],
                "The photograph meets the "
                "configured acceptance criteria."
            )

        # Negative prompts dominate:
        # the image appears outside supported scope.

        if (
            "insufficient_clip_scope_margin"
            in reasons
            and scope < 0
        ):

            return self.decision(
                "unsupported",
                reasons,
                "The photograph does not clearly "
                "show a supported civic issue."
            )

        # Otherwise, insufficient separation
        # is treated as uncertainty.

        return self.decision(
            "uncertain",
            reasons,
            "The photograph provides insufficient "
            "evidence for a reliable classification."
        )

    def evaluate(
        self,
        image_path,
        top_score,
        class_margin,
        clip_scope_margin
    ):

        quality_decision = self.inspect_image(
            image_path
        )

        if quality_decision is not None:

            return quality_decision

        return self.assess(
            top_score,
            class_margin,
            clip_scope_margin
        )
