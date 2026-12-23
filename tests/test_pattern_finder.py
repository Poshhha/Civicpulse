import json,hashlib
from collections import Counter
from itertools import combinations
from pathlib import Path
import numpy as np
import pytest
from complaint_intelligence.correlation import relationship_score,PatternFinder
from complaint_intelligence.pattern_finder.features import load_config,load_compatibility,normalize,features,gate,FEATURES
from complaint_intelligence.pattern_finder.generate import generate,write_csv
from complaint_intelligence.pattern_finder.pairs import split_records,build_pairs
from complaint_intelligence.pattern_finder.grouping import complete_link
from complaint_intelligence.pattern_finder.train import train

class TestEncoder:
    __test__=False
    def vectors(self,texts):
        result={}
        for t in set(texts):
            v=np.zeros(128)
            for word in t.lower().split(): v[int(hashlib.sha256(word.encode()).hexdigest()[:8],16)%128]+=1
            result[t]=v/max(np.linalg.norm(v),1)
        return result

class AlwaysRelated:
    def predict_proba(self,X): return np.tile([.05,.95],(len(X),1))

@pytest.fixture(scope='module')
def sample():
    cfg=load_config(); rows,labels=generate(cfg); return cfg,rows,labels

def test_generator_reproducibility(sample):
    cfg,rows,labels=sample; assert (rows,labels)==generate(cfg)
    assert len(rows)==500; assert Counter(x['region'] for x in labels)=={'island':250,'mainland':250}
    assert all(r['data_origin']=='synthetic' and 'ground_truth_incident_id' not in r for r in rows)
    assert len({r['complaint_id'] for r in rows})==500
    assert len(set(r['category'] for r in rows))==6

def test_split_and_pairs(sample):
    cfg,rows,labels=sample; parts,lookup=split_records(rows,labels)
    assert [len(x) for x in parts.values()]==[300,100,100]
    for a,b in combinations(parts.values(),2):
        for key in ['complaint_id','ground_truth_incident_id','split_family']:
            assert {lookup[r['complaint_id']][key] for r in a}.isdisjoint({lookup[r['complaint_id']][key] for r in b})
    for part in parts.values():
        ps,c,missed=build_pairs(part,lookup,cfg)
        assert c['eligible_positive']>0 and c['eligible_negative']>0
        assert c['all_positive']==c['eligible_positive']+len(missed)
        assert any(z==1 and a['category']!=b['category'] for a,b,z in ps)
        assert any(z==0 and a['category']==b['category'] for a,b,z in ps)
        assert len({tuple(sorted((a['complaint_id'],b['complaint_id']))) for a,b,_ in ps})==len(ps)

def test_recurrence_separate(sample):
    cfg,rows,labels=sample; lookup={r['complaint_id']:normalize(r) for r in rows}; by_inc={}
    for l in labels: by_inc.setdefault(l['ground_truth_incident_id'],[]).append(lookup[l['complaint_id']])
    assert any(l['recurrence_of'] for l in labels)
    for l in labels:
        if l['recurrence_of']:
            assert l['recurrence_of']!=l['ground_truth_incident_id']
            assert all(gate(lookup[l['complaint_id']],r,cfg)=='previously_resolved' for r in by_inc[l['recurrence_of']])

def test_features_symmetry(sample):
    cfg,rows,_=sample; a,b=map(normalize,rows[:2]); e=TestEncoder(); v=e.vectors([a['description'],b['description']]); c=load_compatibility()
    assert features(a,b,v,c)==features(b,a,v,c); assert len(FEATURES)==6
    assert not any('id' in x or 'truth' in x for x in FEATURES)
    assert relationship_score(1,1,1,1)==pytest.approx(1)
    with pytest.raises(ValueError): relationship_score(1,2,1,1)

def complaint(i,**kw):
    return dict(complaint_id=i,description='Drain full of rubbish',category='blocked_drain',latitude=5.41574,longitude=100.33428,created_at='2026-09-01T10:00:00+08:00',status='submitted',resolved_at=None,data_origin='synthetic')|kw

def engine():
    return PatternFinder(AlwaysRelated(),{'config':load_config(),'compatibility':load_compatibility(),'threshold':.8,'version':'test','model':'test'},TestEncoder())

def test_inference_filters_and_json():
    a=complaint('a'); b=complaint('b'); result=engine().find(a,[a,b,b,complaint('future',created_at='2026-09-02T10:00:00+08:00'),complaint('nyc',data_origin='nyc311'),complaint('real',data_origin='resident_submission'),complaint('far',latitude=5.5),complaint('bad',latitude=float('nan')),complaint('resolved',created_at='2026-08-31T10:00:00+08:00',resolved_at='2026-08-31T12:00:00+08:00',status='resolved')])
    assert [x['complaint']['complaint_id'] for x in result['related_complaints']]==['b']
    assert result['resolved_history_candidate_ids']==['resolved']; assert result['excluded']['duplicate_or_self']==2
    assert result['nearby_complaints']==[normalize(b)]; json.dumps(result,allow_nan=False)

def test_invalid_input():
    for bad in [complaint('a',description=' '),complaint('a',created_at='2026-09-01'),complaint('a',latitude=91),complaint('a',status='resolved')]:
        assert engine().find(bad,[])['status']=='insufficient_evidence'

def test_no_transitive_chain():
    assert complete_link(['a','b','c'],{('a','b'):.99,('b','c'):.98},.9)==[['a','b'],['c']]

def test_training_pipeline(sample,tmp_path):
    cfg,rows,labels=sample
    write_csv(tmp_path/'datasets/synthetic/pattern_complaints.csv',rows); write_csv(tmp_path/'datasets/evaluation/pattern_incident_labels.csv',labels)
    report=train(cfg,tmp_path,TestEncoder(),smoke=True)
    assert len(report['validation_comparison'])==4; assert report['metadata']['smoke_only']; assert 'test_grouping' in report
    assert not (tmp_path/'models').exists(); assert report['selected_test_candidate_metrics']['positive']>0

def test_category_matrix():
    m=np.array(load_compatibility()['matrix']); assert m.shape==(6,6) and np.allclose(m,m.T) and np.all(np.diag(m)==1) and np.all((m>=0)&(m<=1))


def test_live_pair_both_directions_and_historical_cutoff():
    a = complaint('older', data_origin='resident_submission')
    b = dict(a, complaint_id='newer', created_at='2026-09-02T10:00:00+08:00')
    live = '2026-09-15T10:00:00+08:00'
    invalid = [dict(b, complaint_id='late', created_at=live),
               dict(b, complaint_id='rejected', status='rejected'),
               dict(b, complaint_id='far', latitude=5.5),
               dict(b, complaint_id='missing', longitude=None),
               dict(b, complaint_id='synthetic', data_origin='synthetic'),
               dict(b, complaint_id='future', created_at='2026-09-16T10:00:00+08:00')]
    finder = engine()
    assert not finder.find(a, [b])['related_complaints']
    for current, other in [(a, b), (b, a)]:
        result = finder.find(current, [current, other, other, *invalid], live_at=live)
        match, = result['related_complaints']
        assert match['complaint']['complaint_id'] == other['complaint_id']
        assert match['matching_factors']['hours_apart'] == 24 and match['explanation']
    closed = dict(a, status='resolved', resolved_at='2026-09-01T11:00:00+08:00')
    assert not finder.find(closed, [b], live_at=live)['related_complaints']
    assert not finder.find(b, [closed], live_at=live)['related_complaints']
