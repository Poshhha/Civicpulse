
import unittest

from .evidence_safety import filter_visual_evidence


def prediction(category="blocked_drain"):

    return {
        "category": category,
        "model_version": "v5",
        "scope_accepted": True,
        "out_of_scope": False,
        "image_status": "review_required",
        "automatic_final_category_assignment": False
    }


def observation(label, score=0.95):

    return {
        "label": label,
        "score": score,
        "state": "present",
        "source": "clip_zero_shot"
    }


class TestEvidenceSafety(unittest.TestCase):

    def test_visible_drain_evidence(self):

        result = filter_visual_evidence(
            prediction(),
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(len(result), 1)

        self.assertEqual(
            result[0]["state"],
            "uncertain"
        )

        self.assertTrue(result[0]["review_required"])

        self.assertTrue(result[0]["experimental"])

        self.assertFalse(result[0]["root_cause_eligible"])


    def test_weak_evidence_removed(self):

        result = filter_visual_evidence(
            prediction(),
            [observation("rubbish_in_drain", 0.60)]
        )

        self.assertEqual(result, [])


    def test_threshold_boundary(self):

        result = filter_visual_evidence(
            prediction(),
            [observation("rubbish_in_drain", 0.80)]
        )

        self.assertEqual(len(result), 1)


    def test_rejected_image(self):

        image = prediction()

        image["scope_accepted"] = False

        result = filter_visual_evidence(
            image,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_out_of_scope_image(self):

        image = prediction()

        image["out_of_scope"] = True

        result = filter_visual_evidence(
            image,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_insufficient_image(self):

        image = prediction()

        image["image_status"] = "insufficient_image"

        result = filter_visual_evidence(
            image,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_no_image(self):

        result = filter_visual_evidence(
            None,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_wrong_category_evidence(self):

        result = filter_visual_evidence(
            prediction("pothole"),
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_streetlight_electrical_claim_removed(self):

        result = filter_visual_evidence(
            prediction("streetlight_out"),
            [
                observation("single_dark_lamp"),
                observation("multiple_dark_lamps"),
                observation("broken_lantern")
            ]
        )

        self.assertEqual(len(result), 1)

        self.assertEqual(
            result[0]["label"],
            "broken_lantern"
        )


    def test_odour_not_visually_verified(self):

        result = filter_visual_evidence(
            prediction("bad_odour"),
            [
                observation("organic_sludge"),
                observation("food_waste")
            ]
        )

        self.assertEqual(result, [])


    def test_inferred_cause_removed(self):

        result = filter_visual_evidence(
            prediction("pothole"),
            [
                observation("failed_patch"),
                observation("utility_patch"),
                observation("road_depression")
            ]
        )

        self.assertEqual(len(result), 1)

        self.assertEqual(
            result[0]["label"],
            "road_depression"
        )


    def test_invalid_scores_removed(self):

        for score in [
            float("nan"),
            float("inf"),
            -0.1,
            1.1,
            None,
            "0.95",
            True
        ]:

            with self.subTest(score=score):

                result = filter_visual_evidence(
                    prediction(),
                    [observation("rubbish_in_drain", score)]
                )

                self.assertEqual(result, [])


    def test_unknown_source_removed(self):

        item = observation("rubbish_in_drain")

        item["source"] = "unknown"

        result = filter_visual_evidence(
            prediction(),
            [item]
        )

        self.assertEqual(result, [])


    def test_duplicate_observations(self):

        result = filter_visual_evidence(
            prediction(),
            [
                observation("rubbish_in_drain", 0.85),
                observation("rubbish_in_drain", 0.95)
            ]
        )

        self.assertEqual(len(result), 1)

        self.assertEqual(result[0]["score"], 0.95)


    def test_legacy_not_modified(self):

        image = prediction()

        image["model_version"] = "legacy"

        result = filter_visual_evidence(
            image,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_automatic_assignment_prohibited(self):

        image = prediction()

        image["automatic_final_category_assignment"] = True

        result = filter_visual_evidence(
            image,
            [observation("rubbish_in_drain")]
        )

        self.assertEqual(result, [])


    def test_invalid_threshold(self):

        with self.assertRaises(ValueError):

            filter_visual_evidence(
                prediction(),
                [],
                threshold=1.5
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
