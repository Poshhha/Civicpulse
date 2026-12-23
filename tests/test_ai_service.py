from datetime import datetime, timedelta, timezone
from uuid import uuid4
from backend import ai_service as svc

NOW = datetime(2026, 12, 8, tzinfo=timezone.utc)
def row(**changes):
    r = dict(complaint_id=uuid4(), description='Rubbish blocking drain', category='blocked_drain', latitude=5.35, longitude=100.3, region='island', data_origin='resident_submission', status='under_review', created_at=NOW, resolved_at=None)
    r.update(changes)
    return r

def test_adapter():
    r = row(status='in_progress')
    a = svc.adapt(r)
    assert a['complaint_id'] == str(r['complaint_id']) and a['status'] == 'submitted'
    assert isinstance(a['created_at'], str) and r['status'] == 'in_progress'
    assert svc.adapt(row(status='rejected')) is None
    assert svc.adapt(row(data_origin='synthetic')) is None

def test_future_closure():
    a = svc.adapt(row(status='resolved', resolved_at=NOW+timedelta(days=1)), at=NOW)
    assert a['status'] == 'submitted' and a['resolved_at'] is None

def test_context_and_missing_geo(monkeypatch):
    prior = row(created_at=NOW-timedelta(days=2))
    def pattern(current, candidates):
        assert len(candidates) == 1 and candidates[0]['complaint_id'] == str(prior['complaint_id'])
        return {'nearby_complaints': candidates}
    monkeypatch.setattr(svc, 'find_related_complaints', pattern)
    monkeypatch.setattr(svc, 'detect_recurrence', lambda *_: {'history_records': []})
    monkeypatch.setattr(svc, 'rank_hypotheses', lambda current, **kw: {'count': len(kw['nearby_complaints'])})
    r = svc.analyse(row(), [prior, row(data_origin='synthetic'), row(created_at=NOW+timedelta(days=1))])
    assert r['root_cause']['count'] == 1
    r = svc.analyse(row(latitude=None, longitude=None), [prior])
    assert r['pattern_finder']['status'] == 'insufficient_evidence' and r['root_cause']['count'] == 0

def test_failure_isolated(monkeypatch):
    def broken(*args): raise RuntimeError('test')
    monkeypatch.setattr(svc, 'find_related_complaints', broken)
    monkeypatch.setattr(svc, 'detect_recurrence', lambda *_: {'history_records': []})
    monkeypatch.setattr(svc, 'rank_hypotheses', lambda *a, **kw: {'status': 'ok'})
    result = svc.analyse(row(), [])
    assert result['pattern_finder']['status'] == 'unavailable' and result['root_cause']['status'] == 'ok'

def test_radar_live_only():
    rows = [row() for _ in range(3)] + [row(data_origin='synthetic') for _ in range(3)]
    r = svc.radar(rows, as_of=NOW)
    assert r['eligible_reports'] == 3 and r['hotspot_count'] == 1


def test_missing_location_and_no_description(monkeypatch):
    monkeypatch.setattr(svc, 'get_root_similarity', lambda: None)
    result = svc.analyse(row(description='', latitude=None, longitude=None), [], live_at=NOW)
    assert result['photo_identifier']['status'] == 'insufficient_evidence'
    assert result['comeback_detector']['recurrence_status'] == 'insufficient_evidence'
    assert result['root_cause']['hypotheses'] == []


def test_live_candidates_do_not_leak_into_recurrence(monkeypatch):
    prior = row(created_at=NOW-timedelta(hours=1))
    later = row(created_at=NOW+timedelta(hours=1))
    future = row(created_at=NOW+timedelta(days=2))
    seen = {}
    def pattern(current, candidates, *, live_at):
        seen['pattern'] = [item['complaint_id'] for item in candidates]
        return {}
    def comeback(current, candidates):
        seen['history'] = [item['complaint_id'] for item in candidates]
        return {}
    monkeypatch.setattr(svc, 'get_root_similarity', lambda: None)
    monkeypatch.setattr(svc, 'photo_analysis', lambda _: {})
    monkeypatch.setattr(svc, 'find_related_complaints', pattern)
    monkeypatch.setattr(svc, 'detect_recurrence', comeback)
    svc.analyse(row(), [prior, later, future, None, row(complaint_id=None), row(created_at=None),
                        row(status='rejected'), row(data_origin='synthetic')], live_at=NOW+timedelta(days=1))
    assert seen == {'history': [str(prior['complaint_id'])],
                    'pattern': [str(prior['complaint_id']), str(later['complaint_id'])]}
