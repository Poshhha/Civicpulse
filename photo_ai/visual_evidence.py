
import json
from pathlib import Path

import torch
from PIL import Image, ImageOps
from transformers import CLIPModel, CLIPProcessor


ROOT = Path(__file__).resolve().parents[1]

VOCABULARY_PATH = (
    ROOT / "photo_ai/reference/visual_vocabulary.json"
)

MODEL_NAME = "openai/clip-vit-base-patch32"


CATEGORY_EVIDENCE = {
    "blocked_drain": [
        "rubbish_in_drain",
        "blocked_grate",
        "stagnant_water",
        "sediment_in_drain",
        "vegetation_in_drain",
        "overflowing_drain",
        "broken_drain",
        "clear_inlet"
    ],

    "flooding": [
        "road_floodwater",
        "overflowing_drain",
        "overflowing_manhole",
        "river_overbank",
        "heavy_rain_scene",
        "muddy_water",
        "blocked_grate",
        "standing_road_water"
    ],

    "pothole": [
        "water_filled_pothole",
        "alligator_cracks",
        "road_cracks",
        "loose_aggregate",
        "road_depression",
        "rough_asphalt",
        "failed_patch",
        "utility_patch"
    ],

    "illegal_dumping": [
        "waste_pile",
        "mixed_waste",
        "household_bags",
        "construction_debris",
        "bulky_furniture",
        "food_waste",
        "garden_waste",
        "chemical_drums"
    ],

    "streetlight_out": [
        "single_dark_lamp",
        "multiple_dark_lamps",
        "lit_adjacent_lamps",
        "broken_lantern",
        "bent_pole",
        "fallen_pole",
        "roadworks_near_pole"
    ],

    "bad_odour": [
        "organic_sludge",
        "greasy_deposit",
        "food_waste",
        "overflowing_manhole",
        "discoloured_water",
        "waste_pile"
    ]
}


EVIDENCE_PROMPTS = {
    "rubbish_in_drain": (
        "plastic bottles and rubbish inside a roadside drain",
        "an open roadside drain free from rubbish"
    ),

    "blocked_grate": (
        "a storm drain grate covered by leaves and debris",
        "an unobstructed storm drain grate"
    ),

    "stagnant_water": (
        "standing water collected inside a drain",
        "a dry empty drainage channel"
    ),

    "sediment_in_drain": (
        "mud and sand accumulated inside a drain",
        "a clean drainage channel"
    ),

    "vegetation_in_drain": (
        "plants and weeds growing inside a drainage channel",
        "a drainage channel free from vegetation"
    ),

    "road_floodwater": (
        "a street submerged under floodwater",
        "a dry street with visible road pavement"
    ),

    "water_filled_pothole": (
        "a pothole filled with water on an asphalt road",
        "a dry asphalt road without water-filled potholes"
    ),

    "alligator_cracks": (
        "interconnected polygon-shaped cracks in asphalt",
        "smooth asphalt pavement"
    ),

    "road_cracks": (
        "visible cracks across asphalt road pavement",
        "smooth intact asphalt pavement"
    ),

    "loose_aggregate": (
        "loose gravel and stones on damaged asphalt",
        "smooth solid asphalt pavement"
    ),

    "road_depression": (
        "a sunken uneven section of road pavement",
        "a flat even road surface"
    ),

    "waste_pile": (
        "a large pile of discarded rubbish on the ground",
        "clean empty ground"
    ),

    "construction_debris": (
        "discarded concrete bricks and construction waste",
        "a clean area without construction waste"
    ),

    "broken_lantern": (
        "a visibly broken streetlight lamp fixture",
        "an intact streetlight lamp fixture"
    ),

    "single_dark_lamp": (
        "an unlit streetlight against a dark night sky",
        "an illuminated streetlight against a dark night sky"
    ),

    "fallen_pole": (
        "a fallen streetlight pole lying on the ground",
        "an upright streetlight pole"
    ),

    "organic_sludge": (
        "dark sludge-like deposits inside a drain",
        "a clean drainage surface"
    )
}


# Improved visual prompts — Version 2

EVIDENCE_PROMPTS.update({

    "blocked_grate": (
        "a metal storm drain grate with its metal bars "
        "covered by rubbish and debris",
        "an open concrete drain containing rubbish "
        "without any visible metal grate"
    ),

    "standing_road_water": (
        "water accumulated across a road surface "
        "and surrounding vehicle wheels",
        "a dry road surface without accumulated water"
    ),

    "muddy_water": (
        "opaque brown muddy floodwater covering a street",
        "clear transparent water covering a street"
    ),

    "household_bags": (
        "discarded black and coloured plastic rubbish bags "
        "in a roadside waste pile",
        "a roadside waste pile containing loose debris "
        "but no plastic rubbish bags"
    ),

    "bulky_furniture": (
        "discarded wooden cabinets cupboards or furniture "
        "among roadside rubbish",
        "roadside rubbish consisting only of small loose items"
    ),

    "alligator_cracks": (
        "a network of interconnected polygon-shaped "
        "cracks resembling crocodile skin on asphalt",
        "large isolated potholes and irregular broken asphalt "
        "without a polygon-shaped crack network"
    ),

    "water_filled_pothole": (
        "a deep hole in asphalt pavement containing "
        "a visible pool of muddy brown rainwater",
        "a dry pothole containing exposed stones "
        "and no accumulated water"
    ),

    "failed_patch": (
        "a clearly defined asphalt repair patch "
        "with visibly deteriorated repair boundaries",
        "ordinary damaged asphalt without a clearly "
        "defined previous repair patch"
    ),

    "utility_patch": (
        "a long narrow rectangular asphalt reinstatement "
        "strip with straight parallel boundaries",
        "irregular potholes without a clearly defined "
        "rectangular asphalt strip"
    ),

    "single_dark_lamp": (
        "one unlit streetlight against a dark nighttime "
        "sky while surrounding lights are illuminated",
        "an unlit streetlight photographed during daylight"
    ),

    "broken_lantern": (
        "a physically damaged streetlight fixture with "
        "broken glass or a shattered lamp cover",
        "an intact streetlight fixture with an "
        "undamaged lamp cover"
    )

})

class VisualEvidenceExtractor:

    def __init__(self, threshold=0.65):

        self.device = (
            "cuda" if torch.cuda.is_available() else "cpu"
        )

        self.threshold = threshold

        self.labels = set(
            json.loads(
                VOCABULARY_PATH.read_text(
                    encoding="utf-8-sig"
                )
            )
        )

        self.model = CLIPModel.from_pretrained(
            MODEL_NAME
        ).to(self.device)

        self.processor = CLIPProcessor.from_pretrained(
            MODEL_NAME
        )

        self.model.eval()

    def analyze(self, image_path, category):

        if category not in CATEGORY_EVIDENCE:
            raise ValueError(
                f"Unknown complaint category: {category}"
            )

        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(
                source
            ).convert("RGB")

        candidates = [
            label
            for label in CATEGORY_EVIDENCE[category]
            if label in self.labels and label in EVIDENCE_PROMPTS
        ]

        observations = []

        # Batch the image once and retain independent positive/negative softmax pairs.
        prompts = [f"A photograph of {phrase}" for label in candidates for phrase in EVIDENCE_PROMPTS[label]]
        inputs = self.processor(text=prompts, images=image, return_tensors="pt",
                                padding=True, truncation=True).to(self.device)
        with torch.inference_mode():
            logits = self.model(**inputs).logits_per_image.reshape(-1, 2)
            scores = logits.softmax(dim=1)[:, 0].cpu().tolist()

        for label, score in zip(candidates, scores):
            observations.append({
                "label": label,
                "score": round(score, 5),
                "state": (
                    "present"
                    if score >= self.threshold
                    else "uncertain"
                ),
                "source": "clip_zero_shot"
            })

        observations.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return {
            "schema_version": "1.0",
            "model": MODEL_NAME,
            "score_type": (
                "uncalibrated pairwise CLIP matching score"
            ),
            "category_predictions": [
                {"category": category}
            ],
            "observations": observations
        }
