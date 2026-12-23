"""Deterministic model outputs exercise fusion without treating scores as probabilities."""
from types import SimpleNamespace

import pytest

from photo_ai.multimodal_classifier import MultimodalClassifier
from photo_ai.output_adapter import prepare_output


def classify(text, *, image_score=.928, text_score=.537, category='bad_odour', unrelated=False):
    text_model = SimpleNamespace(classify=lambda _: {'category': category, 'matching_score': text_score})
    model = MultimodalClassifier(text_model)
    model.image_classifier = SimpleNamespace(classify=lambda _: {
        'category': 'blocked_drain', 'matching_score': image_score,
        'out_of_scope': unrelated,
        'category_scores': {'blocked_drain': image_score, 'pothole': 1-image_score},
    })
    model.evidence_extractor = SimpleNamespace(analyze=lambda _, c: {'observations': [
        {'label': 'stagnant_water', 'state': 'present', 'score': .8, 'source': 'clip_zero_shot'}
    ]})
    return prepare_output(model.analyse('test' if image_score else None, text))


@pytest.mark.parametrize('text', ['seee like all dirty and takung', 'No foul odour here',
                                  'Tiada bau busuk', 'tak ada bau', 'The smell is gone'])
def test_unsupported_odour_never_overrides_image_or_stands_alone(text):
    result = classify(text)
    assert result['category'] == 'blocked_drain' and result['review_required']
    assert result['text_prediction']['category'] == 'bad_odour'
    assert result['root_cause_evidence']['observations'] == result['visual_evidence']
    assert classify(text, image_score=None)['category'] is None


@pytest.mark.parametrize('text', ['Strong sewage smell', 'Bau busuk dekat longkang', 'Drain smells busuk'])
def test_affirmative_odour_and_visual_conflict(text):
    assert classify(text, image_score=None)['category'] == 'bad_odour'
    assert classify(text, image_score=None, text_score=.31)['category'] is None
    conflict = classify(text)
    assert conflict['category'] is None and conflict['review_required']
    rejected = classify(text, unrelated=True)
    assert rejected['category'] == 'bad_odour' and rejected['root_cause_evidence'] is None
    assert not rejected['visual_evidence']


def test_weak_image_empty_text_and_unrelated_photo():
    assert classify('')['category'] == 'blocked_drain'
    for result in [classify('', image_score=.51), classify('', unrelated=True)]:
        assert not result['accepted'] and not result['root_cause_evidence']
    with pytest.raises(ValueError):
        classify('', image_score=None)


def test_uncertain_conflict_and_invalid_observation():
    result = classify('Pothole', category='pothole', image_score=.72)
    assert not result['accepted'] and result['review_required']
    result['visual_evidence'][0]['label'] = 'fallen_pole'
    with pytest.raises(ValueError):
        prepare_output(result)


def test_photo_to_root_pipeline(monkeypatch):
    from datetime import datetime, timezone
    from backend import ai_service
    from complaint_intelligence.root_cause import LexicalSimilarity
    row = dict(complaint_id='a', category='blocked_drain', description='', status='submitted',
               data_origin='resident_submission', created_at=datetime.now(timezone.utc))
    photo = classify('')
    photo['root_cause_evidence']['observations'][0]['label'] = 'rubbish_in_drain'
    monkeypatch.setattr(ai_service, 'photo_analysis', lambda _: dict(photo, status='review_required'))
    monkeypatch.setattr(ai_service, 'get_root_similarity', LexicalSimilarity)
    result = ai_service.analyse(row, [])
    assert result['root_cause']['hypotheses'][0]['scenario_id'] == 'BD01'
    photo['image_out_of_scope'] = True
    assert not ai_service.analyse(row, [])['root_cause']['hypotheses']


@pytest.mark.parametrize('text', ['Dirty', 'very dirty here', 'Air kotor sangat', 'bau', '...'])
def test_vague_text_is_not_a_standalone_recommendation(text):
    result = classify(text, image_score=None, category='blocked_drain')
    assert result['category'] is None and result['review_required']
    with_image = classify(text, category='pothole')
    assert with_image['category'] == 'blocked_drain' and with_image['review_required']


def test_short_specific_odour():
    assert classify('bad smell', image_score=None)['category'] == 'bad_odour'
