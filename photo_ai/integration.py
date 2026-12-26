from functools import lru_cache
from .output_adapter import prepare_output

from .multimodal_classifier import MultimodalClassifier
from .text_classifier import TextClassifier


@lru_cache(maxsize=1)
def get_text_model():
    return TextClassifier()


@lru_cache(maxsize=1)
def get_ai_model():
    return MultimodalClassifier(
        text_classifier=get_text_model()
    )


GENERIC_PLACEHOLDER_TITLES = {
    "photo report",
    "report",
    "issue",
    "complaint",
    "untitled",
    "no title",
}


def analyse_complaint(image_path=None, description="", *, title="", include_embedding=True):
    clean_desc = (description or "").strip()
    clean_title = (title or "").strip()
    if clean_title.casefold() in GENERIC_PLACEHOLDER_TITLES:
        clean_title = ""
    if not image_path and not clean_desc and not clean_title:
        raise ValueError(
            "Provide an image, description, or meaningful title."
        )

    result = get_ai_model().analyse(
        image_path=image_path,
        description=description,
        title=title,
        include_embedding=include_embedding,
    )

    return prepare_output(result)


def embed_text(description):
    if not description or not description.strip():
        raise ValueError(
            "Description cannot be empty."
        )

    return get_text_model().embed_text(description)


def extract_visual_evidence(image_path, category):
    return get_ai_model().evidence_extractor.analyze(
        image_path,
        category,
    )
