import re
from functools import cached_property

from .image_classifier import ImageClassifier
from .text_classifier import TextClassifier
from .visual_evidence import VisualEvidenceExtractor


ODOUR = re.compile(r"\b(?:smells?|smelly|stinks?|stench|reeks?|odou?rs?|bau|berbau|busuk|busuknya|hanyir)\b", re.I)
NEGATED = re.compile(r"\b(?:no|not|without|never|doesn['\u2019]?t|don['\u2019]?t|tiada|tanpa|tak|tidak|bukan|x)\b", re.I)


VAGUE_WORDS = {
    "a", "all", "and", "area", "bad", "dan", "dekat", "di", "dirty", "here", "ini", "itu",
    "is", "its", "it", "kotor", "lah", "look", "looks", "like", "macam", "sangat",
    "sini", "so", "teruk", "that", "the", "there", "this", "very", "water", "air",
    "bau", "odour", "odor", "smell", "takung", "bertakung", "problem", "issue", "masalah",
}


def vague_description(description):
    words = re.findall(r"[^\W\d_]+", description.casefold())
    return not words or all(word in VAGUE_WORDS for word in words)


def reports_odour(description):
    clauses = re.split(r"[.,!?\n;]|\b(?:but|tetapi|tapi|namun)\b", description, flags=re.I)
    return any(ODOUR.search(part) and not NEGATED.search(part)
               and not re.search(r"\b(?:gone|resolved|hilang|wangi|fragrant|pleasant|nice)\b", part, re.I)
               for part in clauses)


class MultimodalClassifier:
    def __init__(self, text_classifier=None):
        self.text_classifier = text_classifier or TextClassifier()

    @cached_property
    def evidence_extractor(self):
        return VisualEvidenceExtractor(threshold=0.65)

    @cached_property
    def image_classifier(self):
        clip = self.evidence_extractor
        return ImageClassifier(model=clip.model, processor=clip.processor, device=clip.device)

    def analyse(self, image_path=None, description="", *, include_embedding=True):
        description = (description or "").strip()
        if not image_path and not description:
            raise ValueError("Provide an image or description.")

        review_reasons = []
        image_result = self.image_classifier.classify(image_path) if image_path else None
        text_result = None
        if description:
            text_result = (self.text_classifier.classify(description) if include_embedding
                           else self.text_classifier.classify(description, include_embedding=False))

        # Scores from the two models have different scales. Never compare them directly.
        image_out_of_scope = bool(image_result and image_result.get("out_of_scope"))
        text_out_of_scope = bool(text_result and text_result.get("out_of_scope"))
        valid_image = bool(image_result and not image_out_of_scope)
        valid_text = bool(text_result and not text_out_of_scope)
        if image_out_of_scope:
            review_reasons.append("Photograph may be unrelated to supported complaint categories.")
        if text_out_of_scope:
            review_reasons.append("Description may be unrelated to supported complaint categories.")
        if valid_image and image_result["matching_score"] < 0.60:
            review_reasons.append("Weak image category match.")
            valid_image = False
        if valid_text and text_result["matching_score"] < 0.40:
            review_reasons.append("Weak text category match.")
            valid_text = False

        image_category = image_result["category"] if image_result else None
        text_category = text_result["category"] if text_result else None
        if valid_text and vague_description(description) and not (
            reports_odour(description) and re.search(r"\bbad\b", description, re.I)
        ):
            review_reasons.append("Description is too general to identify an issue.")
            valid_text = False
        if valid_text and text_category == "bad_odour":
            if not reports_odour(description):
                valid_text = False
                review_reasons.append("No clear affirmative smell report. Check the description.")
            else:
                review_reasons.append("Odour cannot be verified visually.")

        category = None
        if valid_image and valid_text:
            if image_category == text_category:
                category, decision = image_category, "image_text_agreement"
            else:
                review_reasons.append("Image and text suggest different categories.")
                scores = sorted(image_result["category_scores"].values(), reverse=True)
                strong = (image_result["matching_score"] >= 0.90 and len(scores) >= 2
                          and scores[0] - scores[1] >= 0.30)
                if strong and text_category != "bad_odour":
                    category, decision = image_category, "strong_image_preference"
                else:
                    decision = "conflict_review"
        elif valid_image:
            category = image_category
            decision = "image_preference_invalid_text" if text_result else "image_only"
        elif valid_text:
            category = text_category
            decision = "text_preference_invalid_image" if image_result else "text_only"
        else:
            decision = "insufficient_evidence" if not (image_out_of_scope or text_out_of_scope) else "out_of_scope"

        # Only probe the image model's own category. A text guess must not
        # manufacture extra visual cues for a conflicting category.
        visual_evidence = []
        if valid_image:
            visual_evidence = self.evidence_extractor.analyze(image_path, image_category)["observations"]

        accepted = category is not None
        review_required = bool(review_reasons) or not accepted

        return {
            "category": category,
            "decision_method": decision,

            "image_prediction": image_result,
            "text_prediction": text_result,

            "visual_evidence": visual_evidence,

            "text_embedding": (
                text_result.get("embedding")
                if text_result
                else None
            ),

            "review_required": review_required,
            "review_reasons": review_reasons,
            "accepted": accepted,
            "image_out_of_scope": image_out_of_scope,
            "text_out_of_scope": text_out_of_scope,
        }
