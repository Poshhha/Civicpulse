from datetime import datetime,timedelta,timezone
from analytics.smart_priority import assess_priority,evidence
NOW=datetime(2026,12,8,tzinfo=timezone.utc)
def row(**kw):
    r=dict(complaint_id='a',category='pothole',description='Small pothole',created_at=NOW,status='submitted',data_origin='resident_submission',latitude=5.35,longitude=100.3); r.update(kw); return r
def assess(**kw): return assess_priority(row(**kw),as_of=NOW)
def test_evidence():
    e=evidence(); assert e['records']==6941 and sum(v['n'] for v in e['categories'].values())==6603
    assert all(0<=v['p50_hours']<=v['p90_hours'] for v in e['categories'].values())
def test_critical(): assert assess(description='People are trapped in the flood',category='flooding')['level']=='critical'
def test_high(): assert assess(description='Deep pothole near school entrance')['level']=='high'
def test_negation(): assert assess(description='No people are trapped. Small pothole.')['level']!='critical'
def test_waiting():
    a=assess(); b=assess(created_at=NOW-timedelta(days=60)); assert a['score']<b['score'] and b['level']!='critical'
def test_closed(): assert assess(status='resolved')['status']=='not_applicable'
def test_synthetic():
    result = assess(data_origin='synthetic')
    assert result['status'] == 'review_required'
    assert result['is_synthetic'] is True
    assert result['priority_scope'] == 'synthetic_demo'
def test_future(): assert assess(created_at=NOW+timedelta(days=1))['waiting_hours'] is None
def test_missing_geo():
    a=assess(latitude=None,longitude=None); assert a['status']=='review_required' and any('Location missing' in x for x in a['limitations'])
def test_context():
    match={'complaint':{'complaint_id':'b','data_origin':'resident_submission'}}; synth={'complaint':{'complaint_id':'c','data_origin':'synthetic'}}
    a=assess_priority(row(),as_of=NOW,pattern={'status':'potential_relationships_found','related_complaints':[match,match,synth]},comeback={'recurrence_status':'potential_recurrence'})
    assert a['score_components']['related_reports']==3 and a['score_components']['possible_recurrence']==10
    assert abs(sum(a['score_components'].values())-a['score'])<1e-6


def test_bilingual_reported_risks_and_waiting():
    for description, level in [
        ('Small pothole', 'low'), ('Small pothole depan sekolah', 'medium'),
        ('Jalan tak boleh lalu', 'high'), ('Air masuk rumah', 'high'),
        ('Air naik laju, budak terperangkap', 'critical'),
        ('Water rising very fast', 'critical'), ('Tak ada orang terperangkap', 'low'),
    ]:
        result = assess(description=description)
        assert result['level'] == level
        assert sum(result['score_components'].values()) == result['score']
    assert assess(title='Wires sparking')['level'] == 'critical'
    assert assess(created_at=NOW-timedelta(days=14, minutes=30))['waiting_hours'] == 336.5

