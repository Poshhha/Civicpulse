
import hashlib
import json
import logging

from pathlib import Path

import joblib
import numpy as np
import torch

from PIL import Image, ImageOps

from .image_classifier import (
    MODEL_NAME,
    CATEGORIES
)

from .rejection import RejectionPolicy


logger = logging.getLogger(__name__)

MODEL_DIR = (
    Path(__file__).resolve().parent
    / "models"
    / "v5"
)


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


class V5ImageClassifier:

    def __init__(
        self,
        model=None,
        processor=None,
        device=None,
        model_dir=MODEL_DIR
    ):

        self.model_dir = Path(model_dir)

        self.config = json.loads(
            (
                self.model_dir
                / "rejection_config.json"
            ).read_text(encoding="utf-8")
        )

        if self.config["model_version"] != "v5":
            raise ValueError(
                "Expected V5 configuration."
            )

        scope_config = self.config[
            "scope_classifier"
        ]

        category_config = self.config[
            "category_classifier"
        ]

        scope_path = (
            self.model_dir
            / scope_config["filename"]
        )

        category_path = (
            self.model_dir
            / category_config["filename"]
        )

        if sha256(scope_path) != scope_config["sha256"]:
            raise ValueError(
                "Scope model checksum mismatch."
            )

        if (
            sha256(category_path)
            != category_config["sha256"]
        ):
            raise ValueError(
                "Category model checksum mismatch."
            )

        self.scope_classifier = joblib.load(
            scope_path
        )

        self.category_classifier = joblib.load(
            category_path
        )

        if (
            self.scope_classifier.n_features_in_
            != 512
        ):
            raise ValueError(
                "Invalid scope feature dimensions."
            )

        if (
            self.category_classifier.n_features_in_
            != 512
        ):
            raise ValueError(
                "Invalid category feature dimensions."
            )

        if self.scope_classifier.classes_.tolist() != [0, 1]:
            raise ValueError(
                "Invalid scope classifier labels."
            )

        if (
            set(self.category_classifier.classes_)
            != set(CATEGORIES)
        ):
            raise ValueError(
                "Invalid complaint categories."
            )

        self.scope_threshold = float(
            scope_config["threshold"]
        )

        if not np.isfinite(self.scope_threshold):
            raise ValueError(
                "Invalid scope threshold."
            )

        self.device = device or (
            "cuda"
            if torch.cuda.is_available()
            else "cpu"
        )

        self.model = model
        self.processor = processor

        if self.model is None:

            from transformers import CLIPModel

            self.model = (
                CLIPModel.from_pretrained(
                    MODEL_NAME
                ).to(self.device)
            )

        if self.processor is None:

            from transformers import CLIPProcessor

            self.processor = (
                CLIPProcessor.from_pretrained(
                    MODEL_NAME
                )
            )

        self.model.eval()

        print(
            "[Photo AI] V5 experimental "
            "review-assisted classifier loaded"
        )


    def rejected_result(
        self,
        status,
        reason,
        message,
        scope_score=None
    ):

        return {
            "category": None,

            "matching_score": 0.0,

            "score_type":
                "uncalibrated_model_score",

            "category_scores": {},

            "model_version": "v5",

            "policy_version":
                self.config["policy_version"],

            "image_status": status,

            "scope_accepted": False,

            "scope_score": scope_score,

            "scope_score_type":
                "raw_decision_score",

            "scope_threshold":
                self.scope_threshold,

            "out_of_scope":
                status == "unsupported",

            "review_required": True,

            "reason_codes": [reason],

            "message": message,

            "automatic_final_category_assignment":
                False
        }


    def inspect_image(self, image_path):

        # Reuse existing quality inspection without
        # loading the legacy rejection configuration.

        return RejectionPolicy.inspect_image(
            self,
            image_path
        )


    def decision(
        self,
        status,
        reasons,
        message
    ):

        return {
            "status": status,
            "reason_codes": reasons,
            "message": message
        }


    def extract_embedding(self, image_path):

        with Image.open(image_path) as source:

            image = ImageOps.exif_transpose(
                source
            ).convert("RGB")

        inputs = self.processor(
            images=image,
            return_tensors="pt"
        ).to(self.device)

        with torch.inference_mode():

            result = self.model.get_image_features(
                pixel_values=inputs["pixel_values"]
            )

            embedding = (
                result
                if isinstance(result, torch.Tensor)
                else result.pooler_output
            )

            embedding = (
                torch.nn.functional.normalize(
                    embedding,
                    p=2,
                    dim=-1
                )
            )

        features = (
            embedding.cpu().numpy()
        )

        if features.shape != (1, 512):
            raise ValueError(
                "Invalid CLIP embedding shape."
            )

        if not np.isfinite(features).all():
            raise ValueError(
                "Non-finite CLIP embedding."
            )

        if not np.allclose(
            np.linalg.norm(features, axis=1),
            1.0,
            atol=1e-5
        ):
            raise ValueError(
                "CLIP embedding is not normalized."
            )

        return features


    def classify_embedding(self, features):

        features = np.asarray(features)

        if (
            features.shape != (1, 512)
            or not np.isfinite(features).all()
            or not np.allclose(
                np.linalg.norm(features, axis=1),
                1.0,
                atol=1e-5
            )
        ):

            return self.rejected_result(
                "unavailable",
                "invalid_embedding",
                "Image features could not be assessed."
            )

        scope_score = float(
            self.scope_classifier.decision_function(
                features
            )[0]
        )

        if not np.isfinite(scope_score):

            return self.rejected_result(
                "unavailable",
                "invalid_scope_score",
                "Image scope could not be assessed."
            )

        if scope_score < self.scope_threshold:

            return self.rejected_result(
                "unsupported",
                "scope_gate_rejected",
                "The photograph may not show "
                "a supported civic complaint.",
                scope_score=scope_score
            )

        scores = (
            self.category_classifier.predict_proba(
                features
            )[0]
        )

        if (
            scores.shape != (len(CATEGORIES),)
            or not np.isfinite(scores).all()
            or np.any(scores < 0)
            or np.any(scores > 1)
            or not np.isclose(scores.sum(), 1.0)
        ):

            return self.rejected_result(
                "unavailable",
                "invalid_category_scores",
                "Complaint category could not "
                "be assessed.",
                scope_score=scope_score
            )

        ranked = sorted(
            zip(
                self.category_classifier.classes_,
                scores
            ),
            key=lambda item: item[1],
            reverse=True
        )

        return {
            "category": str(ranked[0][0]),

            "matching_score":
                float(ranked[0][1]),

            "score_type":
                "uncalibrated_model_score",

            "category_scores": {
                str(category): float(score)
                for category, score in ranked
            },

            "model_version": "v5",

            "policy_version":
                self.config["policy_version"],

            "image_status":
                "review_required",

            "scope_accepted": True,

            "scope_score": scope_score,

            "scope_score_type":
                "raw_decision_score",

            "scope_threshold":
                self.scope_threshold,

            "out_of_scope": False,

            "review_required": True,

            "reason_codes": [
                "experimental_model",
                "manual_category_review_required"
            ],

            "message":
                "Suggested complaint category. "
                "Manual verification is required.",

            "automatic_final_category_assignment":
                False
        }


    def classify(self, image_path):

        quality = self.inspect_image(
            image_path
        )

        if quality is not None:

            return self.rejected_result(
                quality["status"],
                quality["reason_codes"][0],
                quality["message"]
            )

        try:

            features = self.extract_embedding(
                image_path
            )

            return self.classify_embedding(
                features
            )

        except Exception:

            logger.exception(
                "V5 image inference failed."
            )

            return self.rejected_result(
                "unavailable",
                "inference_failed",
                "Photo AI is temporarily unavailable. "
                "Use the description or manual review."
            )
