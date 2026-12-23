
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



def analyse_complaint(image_path=None, description="", *, include_embedding=True):

    if not image_path and not (description or "").strip():
        raise ValueError(
            "Provide an image or description."
        )

    result = get_ai_model().analyse(
        image_path=image_path,
        description=description, include_embedding=include_embedding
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
        category
    )
