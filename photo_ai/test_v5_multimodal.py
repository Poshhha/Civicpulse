
import copy
import json
import unittest

from unittest.mock import Mock, patch

from .multimodal_classifier import MultimodalClassifier
from .output_adapter import prepare_output


CATEGORIES = [
    "blocked_drain",
    "flooding",
    "pothole",
    "illegal_dumping",
    "streetlight_out"
]


def supported_image(category="blocked_drain"):

    scores = {
        name: 0.1975
        for name in CATEGORIES
    }

    scores[category] = 0.21

    return {
        "category": category,
        "matching_score": 0.21,
        "category_scores": scores,
        "score_type": "uncalibrated_model_score",
        "model_version": "v5",
        "policy_version": "v3-pilot",
        "image_status": "review_required",
        "scope_accepted": True,
        "scope_score": 2.5,
        "scope_score_type": "raw_decision_score",
        "scope_threshold": 0.0,
        "out_of_scope": False,
        "review_required": True,
        "reason_codes": ["experimental_model"],
        "message": "Manual verification required.",
        "automatic_final_category_assignment": False
    }


def rejected_image(status="unsupported"):

    result = supported_image()

    result.update({
        "category": None,
        "matching_score": 0.0,
        "category_scores": {},
        "image_status": status,
        "scope_accepted": False,
        "scope_score": (
            -2.0 if status == "unsupported" else None
        ),
        "out_of_scope": status == "unsupported",
        "reason_codes": [status],
        "message": "Image cannot be reliably assessed."
    })

    return result


def text_prediction(category="blocked_drain"):

    return {
        "category": category,
        "matching_score": 0.85,
        "category_scores": {
            category: 0.85
        },
        "out_of_scope": False,
        "embedding": None
    }


class TestV5Multimodal(unittest.TestCase):

    def setUp(self):

        self.text = Mock()

        self.image = Mock()

        self.evidence = Mock()

        self.evidence.analyze.return_value = {
            "observations": [
                {
                    "label": "rubbish_in_drain",
                    "score": 0.95,
                    "state": "present",
                    "source": "clip_zero_shot"
                },
                {
                    "label": "blocked_grate",
                    "score": 0.45,
                    "state": "uncertain",
                    "source": "clip_zero_shot"
                }
            ]
        }

        self.ai = MultimodalClassifier(
            text_classifier=self.text,
            image_version="v5"
        )

        self.ai.__dict__["image_classifier"] = self.image

        self.ai.__dict__["evidence_extractor"] = self.evidence

        self.image.classify.return_value = supported_image()

        self.text.classify.return_value = text_prediction()


    def analyse(self, image=None, description=""):

        result = self.ai.analyse(
            image_path=image,
            description=description,
            include_embedding=False
        )

        result = prepare_output(result)

        # Ensure strict JSON compatibility.
        json.dumps(result, allow_nan=False)

        return result


    def test_supported_image_only(self):

        result = self.analyse("drain.jpg")

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertTrue(result["accepted"])

        self.assertTrue(result["review_required"])

        self.assertEqual(
            result["decision_method"],
            "image_only"
        )

        self.assertIsNone(result["root_cause_evidence"])

        self.evidence.analyze.assert_called_once_with(
            "drain.jpg",
            "blocked_drain"
        )

        self.assertEqual(result["visual_evidence"], [])

        experimental = result["experimental_visual_evidence"]

        self.assertEqual(len(experimental), 1)

        self.assertEqual(
            experimental[0]["label"],
            "rubbish_in_drain"
        )

        self.assertEqual(
            experimental[0]["state"],
            "uncertain"
        )

        self.assertFalse(
            experimental[0]["root_cause_eligible"]
        )


    def test_legacy_threshold_not_applied(self):

        result = self.analyse("drain.jpg")

        self.assertLess(
            result["image_prediction"]["matching_score"],
            0.60
        )

        self.assertTrue(result["accepted"])

        self.assertTrue(result["review_required"])


    def test_unsupported_image_only(self):

        self.image.classify.return_value = rejected_image()

        result = self.analyse("dog.jpg")

        self.assertIsNone(result["category"])

        self.assertFalse(result["accepted"])

        self.assertTrue(result["image_out_of_scope"])

        self.assertTrue(result["review_required"])

        self.assertEqual(result["visual_evidence"], [])

        self.assertIsNone(result["root_cause_evidence"])


    def test_invalid_image_only(self):

        self.image.classify.return_value = rejected_image(
            "insufficient_image"
        )

        result = self.analyse("invalid.jpg")

        self.assertIsNone(result["category"])

        self.assertFalse(result["accepted"])

        self.assertTrue(result["review_required"])

        self.assertEqual(
            result["decision_method"],
            "insufficient_evidence"
        )


    def test_text_only(self):

        result = self.analyse(
            description="The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertEqual(
            result["decision_method"],
            "text_only"
        )

        self.assertIsNone(result["image_prediction"])

        self.image.classify.assert_not_called()


    def test_unsupported_image_text_fallback(self):

        self.image.classify.return_value = rejected_image()

        result = self.analyse(
            "dog.jpg",
            "The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertEqual(
            result["decision_method"],
            "text_preference_invalid_image"
        )

        self.assertTrue(result["review_required"])

        self.assertEqual(result["visual_evidence"], [])


    def test_invalid_image_text_fallback(self):

        self.image.classify.return_value = rejected_image(
            "insufficient_image"
        )

        result = self.analyse(
            "invalid.jpg",
            "The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertTrue(result["review_required"])


    def test_image_text_agreement(self):

        result = self.analyse(
            "drain.jpg",
            "The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertEqual(
            result["decision_method"],
            "image_text_agreement"
        )

        self.assertTrue(result["review_required"])


    def test_image_text_conflict(self):

        self.text.classify.return_value = text_prediction(
            "pothole"
        )

        result = self.analyse(
            "drain.jpg",
            "There is a deep pothole on the road."
        )

        self.assertIsNone(result["category"])

        self.assertFalse(result["accepted"])

        self.assertTrue(result["review_required"])

        self.assertEqual(
            result["decision_method"],
            "conflict_review"
        )


    def test_model_failure_with_text(self):

        self.image.classify.side_effect = RuntimeError(
            "Simulated model failure"
        )

        result = self.analyse(
            "drain.jpg",
            "The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertEqual(
            result["image_prediction"]["image_status"],
            "unavailable"
        )

        self.assertTrue(result["review_required"])


    def test_model_failure_without_text(self):

        self.image.classify.side_effect = RuntimeError(
            "Simulated model failure"
        )

        result = self.analyse("drain.jpg")

        self.assertIsNone(result["category"])

        self.assertFalse(result["accepted"])

        self.assertTrue(result["review_required"])


    def test_bad_odour_text_only(self):

        self.text.classify.return_value = text_prediction(
            "bad_odour"
        )

        result = self.analyse(
            description="There is a terrible sewage smell."
        )

        self.assertEqual(
            result["category"],
            "bad_odour"
        )

        self.assertEqual(result["visual_evidence"], [])


    def test_manual_review_cannot_be_disabled(self):

        result = self.analyse("drain.jpg")

        result["review_required"] = False

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_automatic_assignment_prohibited(self):

        result = self.analyse("drain.jpg")

        result["image_prediction"][
            "automatic_final_category_assignment"
        ] = True

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_rejected_image_cannot_suggest_category(self):

        self.image.classify.return_value = rejected_image()

        result = self.analyse("dog.jpg")

        result["image_prediction"]["category"] = "pothole"

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_invalid_category_scores_rejected(self):

        result = self.analyse("drain.jpg")

        result["image_prediction"]["category_scores"][
            "blocked_drain"
        ] = float("nan")

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_empty_input_rejected(self):

        with self.assertRaises(ValueError):

            self.analyse()


    def test_default_version_remains_legacy(self):

        with patch.dict(
            "os.environ",
            {},
            clear=True
        ):

            ai = MultimodalClassifier(
                text_classifier=Mock()
            )

            self.assertEqual(
                ai.image_version,
                "legacy"
            )




    def test_experimental_evidence_separation(self):

        result = self.analyse("drain.jpg")

        self.assertEqual(result["visual_evidence"], [])

        self.assertIsNone(result["root_cause_evidence"])

        self.assertEqual(
            len(result["experimental_visual_evidence"]),
            1
        )


    def test_experimental_evidence_matching_text(self):

        result = self.analyse(
            "drain.jpg",
            "The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["decision_method"],
            "image_text_agreement"
        )

        self.assertTrue(
            result["experimental_visual_evidence"]
        )

        self.assertIsNone(result["root_cause_evidence"])


    def test_experimental_evidence_conflict(self):

        self.text.classify.return_value = text_prediction(
            "pothole"
        )

        result = self.analyse(
            "drain.jpg",
            "There is a deep pothole on the road."
        )

        self.assertEqual(
            result["decision_method"],
            "conflict_review"
        )

        self.assertEqual(
            result["experimental_visual_evidence"],
            []
        )

        self.evidence.analyze.assert_not_called()


    def test_experimental_evidence_rejected_image(self):

        self.image.classify.return_value = rejected_image()

        result = self.analyse("dog.jpg")

        self.assertEqual(
            result["experimental_visual_evidence"],
            []
        )

        self.evidence.analyze.assert_not_called()


    def test_experimental_evidence_invalid_image(self):

        self.image.classify.return_value = rejected_image(
            "insufficient_image"
        )

        result = self.analyse("invalid.jpg")

        self.assertEqual(
            result["experimental_visual_evidence"],
            []
        )

        self.evidence.analyze.assert_not_called()


    def test_experimental_evidence_text_only(self):

        result = self.analyse(
            description="The roadside drain is clogged with rubbish."
        )

        self.assertEqual(
            result["experimental_visual_evidence"],
            []
        )

        self.evidence.analyze.assert_not_called()


    def test_experimental_evidence_failure(self):

        self.evidence.analyze.side_effect = RuntimeError(
            "Simulated evidence extraction failure"
        )

        result = self.analyse("drain.jpg")

        self.assertEqual(
            result["category"],
            "blocked_drain"
        )

        self.assertTrue(result["accepted"])

        self.assertTrue(result["review_required"])

        self.assertEqual(
            result["experimental_visual_evidence"],
            []
        )

        self.assertIsNone(result["root_cause_evidence"])


    def test_experimental_evidence_cannot_be_confirmed(self):

        result = self.analyse("drain.jpg")

        result["experimental_visual_evidence"][0][
            "state"
        ] = "present"

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_experimental_evidence_cannot_enter_root_cause(self):

        result = self.analyse("drain.jpg")

        result["experimental_visual_evidence"][0][
            "root_cause_eligible"
        ] = True

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_experimental_evidence_cannot_enter_legacy_field(self):

        result = self.analyse("drain.jpg")

        result["visual_evidence"] = copy.deepcopy(
            result["experimental_visual_evidence"]
        )

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_experimental_evidence_invalid_label(self):

        result = self.analyse("drain.jpg")

        result["experimental_visual_evidence"][0][
            "label"
        ] = "electrical_failure_confirmed"

        with self.assertRaises(ValueError):

            prepare_output(result)


    def test_experimental_evidence_category_mismatch(self):

        result = self.analyse("drain.jpg")

        result["category"] = "pothole"

        with self.assertRaises(ValueError):

            prepare_output(result)



if __name__ == "__main__":

    unittest.main(verbosity=2)
