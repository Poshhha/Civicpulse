
import numpy as np

from sentence_transformers import SentenceTransformer


MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
LEGACY_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

CATEGORY_DESCRIPTIONS = {

    "blocked_drain": [
        "The roadside drain is blocked with rubbish.",
        "Leaves and debris are clogging the drainage system.",
        "Water cannot flow through the blocked drain.",
        "The drainage channel is obstructed by sediment.",
        "The storm drain is clogged with plastic waste."
    ],

    "flooding": [
        "The road is flooded after heavy rain.",
        "Floodwater is covering the residential street.",
        "Water has accumulated across the road.",
        "Cars are surrounded by floodwater.",
        "The surrounding area is submerged in water."
    ],

    "pothole": [
    "There is a large pothole on the road.",
    "The asphalt road surface is damaged.",
    "A deep hole in the road is damaging vehicles.",
    "The pavement has broken and formed a pothole.",
    "There are dangerous cavities in the road surface.",
    "Rainwater has accumulated inside potholes.",
    "There are water-filled holes in the asphalt road.",
    "Broken road pavement contains small pools of muddy water.",
    "A deep cavity in the road is filled with water.",
    "The road has damaged asphalt and water-filled depressions."
],

    "illegal_dumping": [
        "Someone dumped rubbish beside the road.",
        "There is a pile of discarded household waste.",
        "Construction waste has been dumped illegally.",
        "Old furniture and rubbish bags are abandoned.",
        "Garbage is being dumped in a public area."
    ],

    "streetlight_out": [
        "The streetlight is not working at night.",
        "The roadside lamp is broken.",
        "Several streetlights are not functioning.",
        "The streetlight fixture is physically damaged.",
        "The road is dark because the streetlight has failed."
    ],

    "bad_odour": [
        "There is a strong unpleasant smell in this area.",
        "A terrible sewage smell is coming from the drain.",
        "Residents are complaining about a foul odour.",
        "There is a strong smell of decomposing waste.",
        "An unpleasant chemical-like smell is present."
    ]
}

NEGATIVE_DESCRIPTIONS = [
    "I bought a new laptop yesterday.",
    "The food at this restaurant is delicious.",
    "Everything is working normally.",
    "I am going shopping today.",
    "This is a photograph of my pet.",
    "The road is clean and undamaged.",
    "The drain is clean and functioning normally.",
    "The streetlights are working correctly.",
    "There is no infrastructure problem here.",
    "I am enjoying my holiday."
]


# Bilingual reference examples for local civic complaints.
CATEGORY_DESCRIPTIONS["blocked_drain"] += ["Longkang tersumbat dengan sampah.", "Air tidak dapat mengalir kerana longkang tersumbat.", "Sampah dan daun menyekat saliran."]
CATEGORY_DESCRIPTIONS["flooding"] += ["Jalan ditenggelami air banjir selepas hujan lebat.", "Air banjir memasuki kawasan perumahan."]
CATEGORY_DESCRIPTIONS["pothole"] += ["Terdapat lubang besar di permukaan jalan.", "Jalan berlubang dan membahayakan kenderaan."]
CATEGORY_DESCRIPTIONS["illegal_dumping"] += ["Sampah dibuang secara haram di tepi jalan.", "Longgokan sisa binaan dibuang di kawasan awam."]
CATEGORY_DESCRIPTIONS["streetlight_out"] += ["Lampu jalan tidak menyala pada waktu malam.", "Lampu jalan rosak dan kawasan menjadi gelap."]
CATEGORY_DESCRIPTIONS["bad_odour"] += ["Bau busuk yang kuat datang dari kawasan ini.", "Bau kumbahan mengganggu penduduk."]
NEGATIVE_DESCRIPTIONS += ["Longkang bersih dan air mengalir dengan baik.", "Lampu jalan berfungsi seperti biasa.", "Tiada kerosakan pada jalan ini.", "Saya membeli makanan di kedai.", "Saya sedang bercuti."]

CATEGORY_DESCRIPTIONS["blocked_drain"] += [
    "Air kotor bertakung dalam longkang dan tidak mengalir.",
    "Drain tersumbat, air tak jalan dan banyak sampah.",
    "Dirty stagnant water pooling inside the drain.",
]
CATEGORY_DESCRIPTIONS["flooding"] += ["Jalan banjir, water masuk rumah.", "Air bertakung atas jalan selepas hujan."]
CATEGORY_DESCRIPTIONS["pothole"] += ["Lubang besar tengah jalan, motor susah lalu."]
CATEGORY_DESCRIPTIONS["illegal_dumping"] += ["Orang buang sampah merata-rata tepi jalan."]
CATEGORY_DESCRIPTIONS["streetlight_out"] += ["Lampu jalan tak hidup, street very dark."]
CATEGORY_DESCRIPTIONS["bad_odour"] += ["Bau busuk sangat, smells like sewage."]
NEGATIVE_DESCRIPTIONS += ["Tak ada masalah.", "Tiada bau busuk.", "No bad smell here."]


class TextClassifier:

    
    def __init__(self):

        print("Loading Sentence Transformer model...")

        self.model = SentenceTransformer(
            MODEL_NAME,
            device="cpu"
        )

        self.category_embeddings = {}

        for category, descriptions in (
            CATEGORY_DESCRIPTIONS.items()
        ):

            self.category_embeddings[category] = (
                self.model.encode(
                    descriptions,
                    normalize_embeddings=True,
                    convert_to_numpy=True
                )
            )

        self.negative_embeddings = self.model.encode(
            NEGATIVE_DESCRIPTIONS,
            normalize_embeddings=True,
            convert_to_numpy=True
        )


    def _classification_embedding(self, description):

        if not description or not description.strip():
            raise ValueError(
                "Complaint description cannot be empty."
            )

        embedding = self.model.encode(
            description,
            normalize_embeddings=True,
            convert_to_numpy=True
        )

        return embedding.tolist()

    def embed_text(self, description):
        if not description or not description.strip():
            raise ValueError("Complaint description cannot be empty.")
        if not hasattr(self, "_legacy_model"):
            self._legacy_model = SentenceTransformer(LEGACY_MODEL_NAME, device="cpu")
        return self._legacy_model.encode(description, normalize_embeddings=True, convert_to_numpy=True).tolist()

    def classify(self, description, *, include_embedding=True):

        embedding = np.asarray(
            self._classification_embedding(description)
        )

        scores = {}

        for category, references in (
            self.category_embeddings.items()
        ):

            similarities = references @ embedding

            scores[category] = float(
                np.max(similarities)
            )

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        best_category, best_score = ranked[0]
        negative_similarities = (
            self.negative_embeddings @ embedding
        )

        best_negative_score = float(
            np.max(negative_similarities)
        )

        out_of_scope = (
            best_negative_score > best_score
            or best_score < 0.30
        )

        return {
            "category": best_category,
            "matching_score": round(best_score, 5),
            "score_type": "cosine_similarity",
            "category_scores": {
                category: round(score, 5)
                for category, score in ranked
            },
            "embedding": self.embed_text(description) if include_embedding else None,
            "embedding_dimension": len(embedding),
            "out_of_scope": out_of_scope,
            "negative_matching_score": round(
            best_negative_score, 5
            ),
        }
