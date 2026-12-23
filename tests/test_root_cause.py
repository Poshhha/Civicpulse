import json
from pathlib import Path
import pytest
from complaint_intelligence.root_cause import rank_hypotheses, load_knowledge, LexicalSimilarity


def payload(category=None, description='', labels=(), **extra):
    return {'complaint_id':'case','category':category,'description':description,'data_origin':'synthetic',
            'latitude':5.41,'longitude':100.33,'created_at':'2026-12-01T12:00:00+08:00',
            'image_analysis':{'category_predictions':[], 'observations':[{'label':l,'score':.95,'state':'present','source':'simulation'} for l in labels]}, **extra}

@pytest.mark.parametrize('category,description,labels,expected',[
 ('blocked_drain','',('rubbish_in_drain','blocked_grate'),'BD01'),
 ('blocked_drain','',('sediment_in_drain','muddy_water','construction_site'),'BD02'),
 ('flooding','',('river_overbank','high_water_mark','road_floodwater'),'FL04'),
 ('flooding','',('submerged_outfall','coastal_waterfront','road_floodwater'),'FL05'),
 ('pothole','',('utility_patch','road_depression'),'PH04'),
 ('pothole','',('broken_road_edge','eroded_shoulder'),'PH06'),
 ('illegal_dumping','',('bulky_furniture','waste_pile'),'ID03'),
 ('illegal_dumping','',('chemical_drums','ground_staining'),'ID08'),
 ('streetlight_out','',('bent_pole','fallen_pole','broken_lantern'),'SL06'),
 ('streetlight_out','Shops lost power across the neighbourhood.',('multiple_dark_lamps','dark_buildings'),'SL04'),
 ('bad_odour','',('overflowing_manhole','discoloured_water'),'OD02'),
 ('bad_odour','',('septic_tank_cover','discoloured_water'),'OD03'),
])
def test_different_causes_photo_only_and_combined(category,description,labels,expected):
    r=rank_hypotheses(payload(category,description,labels))
    assert r['hypotheses'][0]['scenario_id']==expected
    assert all(0<=h['matching_score']<=100 for h in r['hypotheses'])
    assert len(r['hypotheses'])<=3

def test_description_only():
    r=rank_hypotheses(payload('streetlight_out','A lamp is flickering and cycles on and off every evening.'))
    assert 'SL02' in [h['scenario_id'] for h in r['hypotheses']]

def test_no_evidence():
    assert rank_hypotheses(payload('pothole'))['status']=='insufficient_evidence'
    assert rank_hypotheses(payload())['hypotheses']==[]

def test_wrong_category():
    x=payload('pothole','',('bent_pole','fallen_pole','broken_lantern'))
    x['image_analysis']['category_predictions']=[{'category':'pothole','score':.98}]
    r=rank_hypotheses(x)
    assert r['hypotheses'][0]['scenario_id']=='SL06'
    assert any('different category' in w for w in r['warnings'])

def test_contradiction():
    kb=load_knowledge(); s=next(z for z in kb if z['scenario_id']=='BD01')
    x=payload('blocked_drain','',('rubbish_in_drain','blocked_grate'),verified_observations=[s['contradicting_evidence'][0]])
    r=rank_hypotheses(x,kb)
    assert 'BD01' not in [h['scenario_id'] for h in r['hypotheses']]
    assert any(h['scenario_id']=='BD01' for h in r['additional_candidates_for_review'])

def test_cross_category_and_filtering():
    x=payload('blocked_drain','',('rubbish_in_drain','blocked_grate'))
    c={'complaint_id':'near','category':'illegal_dumping','latitude':5.4101,'longitude':100.33,'created_at':'2026-11-30T12:00:00+08:00','data_origin':'synthetic'}
    x['nearby_complaints']=[c,c,{**c,'complaint_id':'NY','data_origin':'nyc311'},{**c,'complaint_id':'future','created_at':'2026-12-02T00:00:00+08:00'},{**c,'complaint_id':'far','latitude':6.0}]
    r=rank_hypotheses(x)
    assert r['context_counts']['nearby']==1
    assert any(e.get('complaint_id')=='near' for e in r['hypotheses'][0]['supporting_evidence'])

def test_history():
    x=payload('pothole','',('utility_patch','road_depression'))
    x['history']=[{'complaint_id':'old','category':'pothole','latitude':5.41,'longitude':100.33,'created_at':'2026-10-01T12:00:00+08:00','data_origin':'synthetic','verified_scenario_id':'PH04','verification_status':'officer_verified'}]
    r=rank_hypotheses(x)
    assert r['hypotheses'][0]['factor_scores']['history']==.7

def test_negation_and_uncertainty():
    x=payload('blocked_drain','There is no rubbish inside the ditch.')
    x['image_analysis']['observations']=[{'label':'rubbish_in_drain','score':.3,'state':'uncertain','source':'simulation'}]
    r=rank_hypotheses(x)
    assert r['status']=='insufficient_evidence'
    assert 'rubbish_in_drain' in r['uncertain_observations']

def test_no_model_absence_claim():
    x=payload('blocked_drain','',('rubbish_in_drain',))
    x['image_analysis']['observations'].append({'label':'blocked_grate','score':.99,'state':'absent','source':'clip_zero_shot'})
    r=rank_hypotheses(x)
    assert 'blocked_grate' in r['uncertain_observations']
    assert not r['hypotheses'][0]['weakening_evidence']

def test_invalid_scores():
    x=payload('pothole','',('utility_patch',)); x['image_analysis']['observations'][0]['score']=2
    with pytest.raises(ValueError): rank_hypotheses(x)

def test_schema_counts():
    assert len(load_knowledge())==50


def test_unrelated_and_unverified_context_does_not_dilute_score():
    x = payload('blocked_drain', '', ('rubbish_in_drain', 'blocked_grate'))
    baseline = rank_hypotheses(x)['hypotheses'][0]
    unrelated = dict(complaint_id='near', category='streetlight_out', latitude=5.4101,
                     longitude=100.33, created_at='2026-11-30T12:00:00+08:00', data_origin='synthetic')
    past = dict(unrelated, complaint_id='past', created_at='2026-10-30T12:00:00+08:00')
    rejected = dict(unrelated, complaint_id='invalid', category='illegal_dumping', status='rejected')
    found = rank_hypotheses(x, nearby_complaints=[unrelated, rejected], history=[past])
    assert found['hypotheses'][0] == baseline
