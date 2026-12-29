"""Phase 6 integration tests against a dedicated, disposable PostgreSQL database."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend import auth, complaint_activity, main


MIGRATION = Path(__file__).resolve().parents[1] / 'database' / 'complaint_notes_and_history.sql'


@pytest.fixture(scope='module')
def phase6_database():
    dsn = os.environ.get('CIVICPULSE_PHASE6_TEST_DSN')
    if not dsn:
        pytest.skip('Set CIVICPULSE_PHASE6_TEST_DSN to a disposable PostgreSQL database.')

    def connect():
        return psycopg.connect(dsn)

    with connect() as conn:
        database_name = conn.execute('SELECT current_database()').fetchone()[0]
        if not database_name.startswith('civicpulse_phase6_test_'):
            pytest.fail('Phase 6 integration tests require a database named civicpulse_phase6_test_*.')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS public.users (
                user_id UUID PRIMARY KEY, full_name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL, role TEXT NOT NULL, is_active BOOLEAN NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS public.complaints (
                complaint_id UUID PRIMARY KEY, user_id UUID REFERENCES public.users(user_id),
                title TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
                latitude DOUBLE PRECISION, longitude DOUBLE PRECISION, address TEXT, region TEXT,
                council TEXT, image_path TEXT, status TEXT NOT NULL, data_origin TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, resolved_at TIMESTAMPTZ
            );
        ''')
        conn.execute((MIGRATION.parent / "investigation.sql").read_text(encoding="utf8"))
        conn.execute((MIGRATION.parent / "phase3_privacy_reporting.sql").read_text(encoding="utf8"))
        conn.execute((MIGRATION.parent / "phase4_governance.sql").read_text(encoding="utf8"))
        conn.execute((MIGRATION.parent / "phase5_department_routing.sql").read_text(encoding="utf8"))
        conn.execute((MIGRATION.parent / "phase5_gmail_compose.sql").read_text(encoding="utf8"))
        for migration in ("communication_migration.sql", "notifications_migration.sql", "resident_feedback_migration.sql"):
            conn.execute((MIGRATION.parent / migration).read_text(encoding="utf8"))
    return connect


def apply_migration(connect):
    with connect() as conn:
        conn.autocommit = True
        conn.execute(MIGRATION.read_text(encoding='utf-8'))


@pytest.fixture
def cases(phase6_database, monkeypatch):
    connect = phase6_database
    from backend import admin_routes, auth_routes, ai_routes, officer_workspace, referrals, complaint_messages, notifications, resident_feedback
    for module in (auth, complaint_activity, main, admin_routes, auth_routes, ai_routes, officer_workspace, referrals, complaint_messages, notifications, resident_feedback):
        monkeypatch.setattr(module, 'get_connection', connect)

    users = {
        key: {'user_id': uuid4(), 'full_name': name, 'role': role, 'government_scope': 'MBPP' if role == 'officer' else None}
        for key, name, role in (
            ('officer', 'Test Officer', 'officer'),
            ('owner', 'Test Owner', 'resident'),
            ('other', 'Other Resident', 'resident'),
        )
    }
    complaint_id = uuid4()
    with connect() as conn:
        for user in users.values():
            conn.execute('''
                INSERT INTO public.users (user_id, full_name, email, password_hash, role, is_active, government_scope)
                VALUES (%s, %s, %s, 'unused-by-token-tests', %s, TRUE, %s)
            ''', (user['user_id'], user['full_name'], f"{user['user_id']}@example.test", user['role'], user['government_scope']))
            user['email'] = f"{user['user_id']}@example.test"
        conn.execute('''
            INSERT INTO public.complaints (complaint_id, user_id, title, description, category, status, data_origin, council)
            VALUES (%s, %s, 'Test complaint', 'Isolated Phase 6 fixture', 'pothole', 'under_review', 'resident_submission', 'MBPP')
        ''', (complaint_id, users['owner']['user_id']))
    apply_migration(connect)

    headers = {
        key: {'Authorization': f'Bearer {auth.create_access_token(user)}'}
        for key, user in users.items()
    }
    with TestClient(main.app) as client:
        yield client, f'/api/complaints/{complaint_id}', headers, users, connect


def test_notes_validate_persist_and_remain_officer_only(cases):
    client, path, headers, users, connect = cases
    endpoint = f'{path}/notes'
    assert client.get(endpoint).status_code == 401
    for role in ('owner', 'other'):
        assert client.get(endpoint, headers=headers[role]).status_code == 403
        assert client.post(endpoint, json={'note_text': 'Denied'}, headers=headers[role]).status_code == 403
    empty = client.get(endpoint, headers=headers['officer'])
    assert empty.json() == []
    assert empty.headers['cache-control'] == 'no-store'
    for invalid in (' \t\n ', 'a' * 4001, 'invalid\x00note'):
        assert client.post(endpoint, json={'note_text': invalid}, headers=headers['officer']).status_code == 422
    missing = f'/api/complaints/{uuid4()}/notes'
    assert client.get(missing, headers=headers['officer']).status_code == 404
    assert client.post(missing, json={'note_text': 'Valid'}, headers=headers['officer']).status_code == 404

    payload = {'note_text': '  First note\nSecond line  ', 'officer_id': str(users['owner']['user_id'])}
    first = client.post(endpoint, json=payload, headers=headers['officer'])
    second = client.post(endpoint, json={'note_text': 'Second note'}, headers=headers['officer'])
    assert first.status_code == second.status_code == 201
    assert first.json()['officer_name'] == 'Test Officer'
    assert first.json()['note_text'] == 'First note\nSecond line'
    apply_migration(connect)
    assert client.get(endpoint, headers=headers['officer']).json() == [first.json(), second.json()]
    assert 'First note' not in client.get(path, headers=headers['owner']).text
    assert client.get(f'{path}/status-history', headers=headers['owner']).json() == []


def test_public_history_ownership_and_legacy_complaints(cases):
    client, path, headers, users, connect = cases
    endpoint = f'{path}/status-history'
    assert client.get(endpoint).status_code == 401
    assert client.get(endpoint, headers=headers['owner']).json() == []
    assert client.get(endpoint, headers=headers['other']).status_code == 404
    assert client.get(f'/api/complaints/{uuid4()}/status-history', headers=headers['officer']).status_code == 404
    assert client.patch(f'{path}/status', json={'status': 'resolved'}, headers=headers['owner']).status_code == 403
    for status in ('in_progress', 'resolved'):
        result = client.patch(f'{path}/status', json={'status': status}, headers=headers['officer'])
        assert result.status_code == 200
        assert result.json()['changed'] is True
    updated = result.json()['complaint']
    assert updated['updated_at'] == updated['resolved_at']

    officer_history = client.get(endpoint, headers=headers['officer']).json()
    resident_history = client.get(endpoint, headers=headers['owner']).json()
    assert [(row['previous_status'], row['new_status']) for row in resident_history] == [
        ('under_review', 'in_progress'), ('in_progress', 'resolved')
    ]
    assert all(set(row) == {'history_id', 'previous_status', 'new_status', 'changed_at'} for row in resident_history)
    assert officer_history[-1]['officer_name'] == 'Test Officer'
    assert resident_history[-1]['changed_at'] == updated['updated_at']
    with connect() as conn:
        actor = conn.execute('SELECT changed_by FROM public.complaint_status_history WHERE history_id = %s',
                             (resident_history[-1]['history_id'],)).fetchone()[0]
    assert actor == users['officer']['user_id']

    repeated = client.patch(f'{path}/status', json={'status': 'resolved'}, headers=headers['officer']).json()
    assert repeated['changed'] is False
    assert repeated['complaint'] == updated
    assert client.get(endpoint, headers=headers['owner']).json() == resident_history


def test_history_insert_failure_rolls_back_status_update(cases):
    client, path, headers, users, _ = cases
    original = client.get(path, headers=headers['owner']).json()
    main.app.dependency_overrides[auth.get_current_user] = lambda: {**users['officer'], 'user_id': uuid4()}
    try:
        result = client.patch(f'{path}/status', json={'status': 'resolved'})
    finally:
        main.app.dependency_overrides.pop(auth.get_current_user, None)
    assert result.status_code == 500
    assert client.get(path, headers=headers['owner']).json() == original
    assert client.get(f'{path}/status-history', headers=headers['owner']).json() == []


@pytest.mark.parametrize('targets', [('resolved', 'resolved'), ('resolved', 'in_progress')])
def test_concurrent_updates_record_only_actual_transitions(cases, targets):
    client, path, headers, _, _ = cases

    def update(status):
        return client.patch(f'{path}/status', headers=headers['officer'], json={'status': status})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(update, targets))
    assert all(response.status_code == 200 for response in responses)
    history = client.get(f'{path}/status-history', headers=headers['officer']).json()
    assert len(history) == sum(response.json()['changed'] for response in responses) == len(set(targets))
    assert history[0]['previous_status'] == 'under_review'
    if len(history) == 2:
        assert history[1]['previous_status'] == history[0]['new_status']
    assert client.get(path, headers=headers['owner']).json()['status'] == history[-1]['new_status']


def test_live_officer_workflow(cases, monkeypatch, tmp_path):
    """Exercise real authentication, inference and storage in the guarded test DB."""
    from io import BytesIO
    from secrets import token_urlsafe
    from PIL import Image
    from backend import ai_routes, officer_workspace, auth_routes

    client, _, headers, _, connect = cases
    for module in (ai_routes, officer_workspace, auth_routes):
        monkeypatch.setattr(module, 'get_connection', connect)
    folder = tmp_path / 'uploads' / 'complaints'
    folder.mkdir(parents=True)
    monkeypatch.setattr(main, 'UPLOAD_DIR', folder)
    monkeypatch.setattr(officer_workspace, 'ROOT', tmp_path)
    with connect() as conn:
        conn.execute((MIGRATION.parent / 'complaint_ai_snapshots.sql').read_text(encoding='utf8'))

    def account(role):
        payload = dict(email=f'{uuid4()}@example.test', password=token_urlsafe(20))
        response = client.post('/api/auth/register', json=dict(payload, full_name='Validation User'))
        assert response.status_code == 201 and response.json()['user']['role'] == 'resident'
        if role == 'officer':
            with connect() as conn:
                conn.execute("UPDATE users SET role='officer', government_scope='MBPP' WHERE email=%s", (payload['email'],))
        login = client.post('/api/auth/login', json=payload).json()
        assert login['user']['role'] == role
        return {'Authorization': 'Bearer ' + login['access_token']}

    resident, officer = account('resident'), account('officer')
    base = '/api/officer-workspace'
    fields = dict(title='Test drain', description='Drain full of rubbish and stagnant water',
                  category='blocked_drain', latitude=5.41574, longitude=100.33428,
                  region='island', council='MBPP')
    def submit(files=None, **changes):
        response = client.post('/api/complaints', data=fields | changes, headers=resident, files=files)
        assert response.status_code == 201
        record = response.json()['complaint']
        assert record['latitude'] == fields['latitude'] and record['council'] == 'MBPP'
        return record['complaint_id']

    def analysis(cid, method='POST'):
        r = client.request(method, f'{base}/complaints/{cid}/analysis', headers=officer)
        assert r.status_code == 200
        return r.json()

    bad = {'image': ('bad.png', b'broken', 'image/png')}
    assert client.post('/api/complaints', data=fields, files=bad, headers=resident).status_code == 400
    assert client.post('/api/complaints', data=fields | {'council': 'MBSP'}, headers=resident).status_code == 400
    mainland = client.post('/api/complaints', headers=resident,
                           data=fields | dict(region='mainland', council='MBSP', longitude=100.46))
    assert mainland.json()['complaint']['council'] == 'MBSP'
    uncertain = client.post('/api/complaints', headers=resident, data={
        key: value for key, value in (fields | {'longitude': 100.36}).items() if key not in ('region', 'council')
    }).json()['complaint']
    assert uncertain['region'] is None and uncertain['council'] is None
    assert client.post('/api/complaints', data=fields | {'latitude': 7}, headers=resident).status_code == 400
    image = BytesIO()
    Image.new('RGB', (80, 80), 'grey').save(image, format='PNG')
    initial = submit({'image': ('test.png', image.getvalue(), 'image/png')})
    path = '/api/complaints/' + initial
    def assert_photo(response):
        assert response.status_code == 200
        with Image.open(BytesIO(response.content)) as actual:
            with Image.open(BytesIO(image.getvalue())) as expected:
                assert actual.size == expected.size
                assert actual.mode == expected.mode
                assert actual.tobytes() == expected.tobytes()
                assert not actual.getexif()

    assert_photo(client.get(path + '/photo', headers=resident))
    assert client.get(path + '/photo', headers=headers['other']).status_code == 404
    assert_photo(client.get(base + '/complaints/' + initial + '/photo', headers=officer))
    assert client.post(base + '/complaints/' + initial + '/analysis', headers=resident).status_code == 403
    assert client.patch(path + '/status', headers=officer, json={'status':'resolved'}).status_code == 200
    # Advance the fixture clock beyond the one-day reopening safeguard.
    with connect() as conn:
        conn.execute("""UPDATE complaints SET created_at=created_at-interval '4 days',
                        resolved_at=resolved_at-interval '2 days' WHERE complaint_id=%s""", (initial,))
    second = submit(longitude=100.33429)
    first_run = analysis(second)
    assert first_run['comeback_detector']['recurrence_status'] == 'potential_recurrence'
    assert first_run['comeback_detector']['history_records'][0]['complaint_id'] == initial
    assert not first_run['pattern_finder']['related_complaints']
    assert not first_run['_snapshot']['outdated']
    assert first_run['root_cause']['status'] != 'unavailable'
    assert 'embedding' not in first_run['photo_identifier']['text_prediction']
    assert analysis(second, 'GET')['smart_priority'] == first_run['smart_priority']
    synthetic_id = uuid4()
    with connect() as conn:
        conn.execute("""INSERT INTO complaints
            (complaint_id,user_id,title,description,category,latitude,longitude,status,data_origin,council,region)
            SELECT %s,user_id,title,description,category,latitude,longitude,status,'synthetic',council,region
            FROM complaints WHERE complaint_id=%s""", (synthetic_id, second))
    # Officers may inspect synthetic complaints for demonstration.
    demo_path = f'/api/complaints/{synthetic_id}'
    demo = client.get(demo_path, headers=officer)
    assert demo.status_code == 200
    assert demo.json()['data_origin'] == 'synthetic'
    assert client.get(demo_path + '/notes', headers=officer).status_code == 200

    # Residents must not access synthetic complaints.
    assert client.get(demo_path, headers=resident).status_code == 404
    assert client.get(demo_path + '/notes', headers=resident).status_code in (403, 404)
    assert str(synthetic_id) not in client.get('/api/complaints', headers=resident).text
    assert not analysis(second, 'GET')['_snapshot']['outdated']
    third = submit(longitude=100.33430)
    assert analysis(second, 'GET')['_snapshot']['context_changed']
    assert second not in [s['complaint_id'] for s in client.get(base+'/priority-queue', headers=officer).json()]
    for source, target in [(second, third), (third, second)]:
        result = analysis(source)
        matches = result['pattern_finder']['related_complaints']
        assert any(m['complaint']['complaint_id'] == target for m in matches)
        assert result['smart_priority']['score_components']['related_reports'] >= 3
        assert not result['_snapshot']['outdated']
    old = analysis(initial)
    assert old['photo_identifier']['image_prediction']
    assert old['photo_identifier']['resident_category'] == 'blocked_drain'
    assert old['comeback_detector']['history_records'] == []
    assert not old['pattern_finder']['related_complaints']
    with connect() as conn:
        conn.execute("UPDATE complaint_ai_snapshots SET saved_at=saved_at-interval '2 days' WHERE complaint_id=%s", (second,))
    assert analysis(second, 'GET')['_snapshot']['expired']
    queue = client.get(base+'/priority-queue', headers=officer).json()
    assert [s['complaint_id'] for s in queue if s['complaint_id'] in (second, third)] == [third]
    summaries = client.get(base+'/snapshots', headers=officer).json()
    assert next(s for s in summaries if s['complaint_id'] == second)['outdated']
    radar = client.get('/api/intelligence/hotspots', headers=officer).json()
    cluster = next(h for h in radar['hotspots'] if third in h['complaint_ids'])
    assert cluster['report_count'] >= 3 and cluster['active_count'] >= 2 and cluster['attention_score'] > 0
    assert cluster['category_counts']['blocked_drain'] >= 3
    assert client.get(base+'/analytics?council=MBPP', headers=officer).json()['priority_distribution']['outdated'] >= 1
    export = client.get(base+'/export.csv?council=MBPP', headers=officer)
    assert second in export.text and 'analysis_outdated' in export.text


def test_review_delivery(cases, monkeypatch, tmp_path):
    from shared.analysis_version import ANALYSIS_SCHEMA_VERSION
    import json
    from backend import referrals
    client, path, headers, users, connect = cases
    monkeypatch.setattr(referrals, 'get_connection', connect)
    monkeypatch.setattr(referrals, 'ROOT', tmp_path)
    monkeypatch.setenv('CP_MAIL_MODE','capture')
    cid = path.split('/')[-1]
    base = '/api/review/'+cid
    officer = headers['officer']
    row = client.get(path,headers=officer).json()
    decision = dict(category='flooding',department_code='engineering',council='MBPP',updated_at=row['updated_at'])
    assert client.post(base+'/confirm',json=decision,headers=headers['owner']).status_code == 403
    assert client.post(base+'/confirm',json=decision,headers=officer).status_code == 200
    assert client.post(base+'/confirm',json=decision,headers=officer).status_code == 409
    assert client.get(base+'/preview',headers=officer).status_code == 409
    with connect() as db:
        db.execute((MIGRATION.parent/'complaint_ai_snapshots.sql').read_text())
        db.execute('UPDATE complaints SET sharing_consent_at=now() WHERE complaint_id=%s',(cid,))
        db.execute('''INSERT INTO complaint_ai_snapshots(complaint_id,record_updated_at,result)
            SELECT complaint_id,updated_at,%s::jsonb
            FROM complaints WHERE complaint_id=%s''',(
                json.dumps({
                    "schema_version": ANALYSIS_SCHEMA_VERSION,
                    "jurisdiction_scope": "MBPP",
                    "smart_priority": {"level": "high"}
                }), cid))
    preview_response = client.get(base+'/preview',headers=officer)
    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()
    assert preview['recipient']=='mbpp.engineering@capture.invalid'
    assert users['owner']['email'] in preview['body']
    payload = dict(status='in_progress',report_reviewed=True,approval=preview['approval'])
    for code in (200,409):
        assert client.patch(path+'/status',headers=officer,json=payload).status_code==code
    with monkeypatch.context() as patch:
        def fail(*args):
            raise OSError()
        patch.setattr(referrals,'deliver',fail)
        assert referrals.dispatch_one()
    assert client.post(base+'/retry',headers=officer).status_code==200
    assert referrals.dispatch_one()
    assert not referrals.dispatch_one()
    assert (tmp_path/'.cache/mail'/(cid+'.eml')).is_file()
    assert client.get(base+'/history',headers=officer).json()['referral']['delivery']=='captured'


def test_automatic_dispute(cases, monkeypatch):
    from backend import ai_service, referrals
    client, _, headers, _, connect = cases
    monkeypatch.setattr(referrals,'get_connection',connect)
    for result in [{}, dict(category='blocked_drain',review_required=False)]:
        monkeypatch.setattr(ai_service,'classify_submission',lambda row:result)
        row=client.post('/api/complaints',headers=headers['owner'],data={'description':'Clogged drain','latitude':5.4,'longitude':100.31}).json()['complaint']
        assert row['category']==result.get('category') and row['council']=='MBPP'
    endpoint='/api/review/'+row['complaint_id']+'/dispute'
    assert client.post(endpoint,headers=headers['other']).status_code==404
    assert client.post(endpoint,headers=headers['owner']).json()['category'] is None


def test_phase4_jurisdiction_and_state_governance(cases):
    """Real database access checks; no model inference or email is needed."""
    client, mbpp_path, headers, users, connect = cases
    state_id, mainland_id, unassigned_officer_id = uuid4(), uuid4(), uuid4()
    mainland_case, unassigned_case = uuid4(), uuid4()
    with connect() as db:
        for uid, scope in ((state_id,'STATE'),(mainland_id,'MBSP'),(unassigned_officer_id,None)):
            db.execute("""INSERT INTO users(user_id,full_name,email,password_hash,role,is_active,government_scope)
                VALUES (%s,'Scope fixture',%s,'unused','officer',TRUE,%s)""",(uid,f'{uid}@example.test',scope))
        for cid, scope in ((mainland_case,'MBSP'),(unassigned_case,None)):
            db.execute("""INSERT INTO complaints(complaint_id,user_id,title,description,category,status,data_origin,council)
                VALUES (%s,%s,'Scope test','Isolated record','pothole','submitted','resident_submission',%s)""",
                (cid,users['owner']['user_id'],scope))
        db.execute("UPDATE complaints SET reporting_mode='identity_protected' WHERE complaint_id=%s",(mainland_case,))
        db.execute((MIGRATION.parent/'complaint_ai_snapshots.sql').read_text(encoding='utf8'))
        # Pre-governance snapshots must not be downloadable, even by the right council.
        db.execute("""INSERT INTO complaint_ai_snapshots(complaint_id,record_updated_at,result)
            SELECT complaint_id,updated_at,'{}'::jsonb FROM complaints WHERE complaint_id=%s""",
            (mainland_case,))
    def token(uid):
        return {'Authorization':'Bearer '+auth.create_access_token({'user_id':uid})}
    mbsp, state, legacy = token(mainland_id), token(state_id), token(unassigned_officer_id)
    mbpp = headers['officer']
    mbsp_path = f'/api/complaints/{mainland_case}'
    assert client.get('/api/auth/me',headers=state).json()['role']=='state_admin'
    assert client.get('/api/auth/me',headers=mbsp).json()['government_scope']=='MBSP'
    assert client.get('/api/complaints',headers=legacy).status_code == 403
    assert client.get('/api/admin/overview',headers=mbpp).status_code == 403
    assert client.get('/api/admin/officers',headers=headers['owner']).status_code == 403
    assert client.get('/api/admin/overview',headers=state).status_code == 200
    assert client.get('/api/complaints',headers=state).status_code == 403
    for account, foreign in ((mbpp,mbsp_path),(mbsp,mbpp_path)):
        cid=foreign.rsplit('/',1)[-1]
        for endpoint in (foreign,foreign+'/photo',foreign+'/notes',foreign+'/status-history',
                f'/api/intelligence/complaints/{cid}',f'/api/officer-workspace/complaints/{cid}/analysis',
                f'/api/officer-workspace/complaints/{cid}/photo',f'/api/review/{cid}/history',
                f'/api/review/{cid}/report.pdf',f'/api/review/{cid}/preview'):
            assert client.get(endpoint,headers=account).status_code==404, endpoint
        assert client.post(foreign+'/notes',headers=account,json={'note_text':'Denied'}).status_code==404
        assert client.patch(foreign+'/status',headers=account,json={'status':'resolved'}).status_code==404
        assert client.post(f'/api/officer-workspace/complaints/{cid}/analysis',headers=account).status_code==404
        assert client.post(f'/api/review/{cid}/retry',headers=account).status_code==404
        assert cid not in client.get('/api/complaints',headers=account).text
        assert cid not in client.get('/api/officer-workspace/export.csv',headers=account).text
    protected = client.get(mbsp_path,headers=mbsp)
    assert protected.status_code==200 and 'user_id' not in protected.json()
    assert protected.json()['reporter_identity_hidden'] is True
    assert client.get(mbpp_path,headers=mbpp).status_code==200
    assert client.get(mbsp_path,headers=headers['owner']).status_code==200
    assert client.get(f'/api/officer-workspace/complaints/{mainland_case}/analysis',headers=mbsp).status_code==404
    assert client.get('/api/officer-workspace/analytics?council=MBSP',headers=mbpp).json()['total_complaints']==0
    assert client.patch(mbpp_path+'/status',headers=state,json={'status':'resolved'}).status_code==403
    assign_path=f'/api/admin/complaints/{unassigned_case}/assignment'
    assert client.patch(assign_path,headers=mbpp,json={'council':'MBPP'}).status_code==403
    assert client.patch(assign_path,headers=state,json={'council':'MBSP'}).status_code==200
    assert client.get(f'/api/complaints/{unassigned_case}',headers=mbsp).status_code==200
    assert client.get(f'/api/complaints/{unassigned_case}',headers=mbpp).status_code==404
    assert client.patch(assign_path,headers=state,json={'council':'MBPP'}).status_code==404
    row=client.get(mbpp_path,headers=mbpp).json()
    assert client.post(f"/api/review/{row['complaint_id']}/confirm",headers=mbpp,
                       json={'council':'MBSP','updated_at':row['updated_at']}).status_code==403
    new_account={'email':f'{uuid4()}@example.test','full_name':'New MBSP Officer',
                 'password':'test-password-only','government_scope':'MBSP'}
    assert client.post('/api/admin/officers',headers=mbpp,json=new_account).status_code==403
    created=client.post('/api/admin/officers',headers=state,json=new_account)
    assert created.status_code==201 and 'password_hash' not in created.json()
    signed_in=client.post('/api/auth/login',json={'email':new_account['email'],'password':new_account['password']})
    assert signed_in.status_code==200 and signed_in.json()['user']['government_scope']=='MBSP'
    accounts=client.get('/api/admin/officers',headers=state).json()
    assert all(a['government_scope']!='STATE' and 'password_hash' not in a for a in accounts)
    assert client.patch(f'/api/admin/officers/{state_id}',headers=state,
                        json={'government_scope':'MBPP','is_active':False}).status_code==404
    assert client.patch(f'/api/admin/officers/{mainland_id}',headers=state,
                        json={'government_scope':'MBSP','is_active':False}).status_code==200
    assert client.get('/api/complaints',headers=mbsp).status_code==401
    assert client.patch(f'/api/admin/officers/{unassigned_officer_id}',headers=state,
                        json={'government_scope':'MBPP','is_active':True}).status_code==200
    assert client.get(mbpp_path,headers=legacy).status_code==200
    # Public registration never honors a forged role or scope.
    payload={'email':f'{uuid4()}@example.test','full_name':'Resident fixture','password':'test-password-only',
             'role':'officer','government_scope':'STATE'}
    registered=client.post('/api/auth/register',json=payload)
    assert registered.status_code==201 and registered.json()['user']['role']=='resident'
    assert registered.json()['user']['government_scope'] is None


def test_phase5_department_assignment_and_transfer(cases):
    client,path,headers,users,connect=cases
    state_id,mbsp_id=uuid4(),uuid4()
    with connect() as db:
        for uid,scope in ((state_id,'STATE'),(mbsp_id,'MBSP')):
            db.execute("""INSERT INTO users(user_id,full_name,email,password_hash,role,is_active,government_scope)
                VALUES (%s,'Routing fixture',%s,'unused','officer',TRUE,%s)""",(uid,f'{uid}@example.test',scope))
    def token(uid):
        return {'Authorization':'Bearer '+auth.create_access_token({'user_id':uid})}
    state,mbsp,mbpp=token(state_id),token(mbsp_id),headers['officer']
    cid=path.rsplit('/',1)[-1]
    route=f'/api/review/{cid}/routing'
    config='/api/admin/departments/MBPP/roads'
    assert client.get(route,headers=mbsp).status_code==404
    assert client.get(route,headers=headers['owner']).status_code==403
    suggested=client.get(route,headers=mbpp).json()
    assert suggested['recommended_department']=='roads'
    assert len(suggested['departments'])==6
    all_depts=client.get('/api/admin/departments',headers=state).json()
    assert len(all_depts)==12
    assert client.get('/api/admin/departments',headers=mbpp).status_code==403
    payload={'name_en':'Roads prototype','name_ms':'Jalan prototaip','capture_recipient':'worker@gmail.com','active':True}
    assert client.patch(config,headers=state,json=payload).status_code==422
    payload['capture_recipient']='mbpp.roads@capture.invalid'
    assert client.patch(config,headers=mbpp,json=payload).status_code==403
    assert client.patch(config,headers=state,json=payload).status_code==200
    row=client.get(path,headers=mbpp).json()
    decision={'category':'pothole','council':'MBPP','department_code':'unknown','updated_at':row['updated_at']}
    assert client.post(f'/api/review/{cid}/confirm',headers=mbpp,json=decision).status_code==409
    decision['department_code']='roads'
    assigned=client.post(f'/api/review/{cid}/confirm',headers=mbpp,json=decision)
    assert assigned.status_code==200 and assigned.json()['department_code']=='roads'
    row=assigned.json()
    data={'council':'MBSP','reason':'Corrected jurisdiction after review','updated_at':row['updated_at']}
    endpoint=f'/api/admin/complaints/{cid}/transfer'
    assert client.patch(endpoint,headers=mbpp,json=data).status_code==403
    assert client.patch(endpoint,headers=state,json=data).status_code==200
    assert client.get(path,headers=mbpp).status_code==404
    transferred=client.get(path,headers=mbsp).json()
    assert transferred['department_code'] is None and not transferred['council_confirmed']
    assert client.patch(endpoint,headers=state,json=data).status_code==409
    assert 'state_transferred' in client.get(f'/api/review/{cid}/history',headers=mbsp).text


def test_communication_feedback_notification_scope(cases):
    from backend import notifications
    from psycopg.rows import dict_row
    client, path, headers, users, connect = cases
    cid = path.rsplit('/', 1)[-1]
    mainland, state = uuid4(), uuid4()
    with connect() as db:
        for uid, scope in ((mainland, 'MBSP'), (state, 'STATE')):
            db.execute("""INSERT INTO users(user_id,full_name,email,password_hash,role,is_active,government_scope)
                VALUES (%s,'Security fixture',%s,'unused','officer',TRUE,%s)""", (uid, f'{uid}@example.test', scope))
        db.execute("UPDATE complaints SET reporting_mode='identity_protected', status='resolved' WHERE complaint_id=%s", (cid,))
        db.execute("INSERT INTO complaint_messages(complaint_id,sender_id,message_text) VALUES (%s,%s,'Follow-up')", (cid, users['owner']['user_id']))
        db.execute("INSERT INTO resident_feedback(complaint_id,resident_id,rating) VALUES (%s,%s,4)", (cid, users['owner']['user_id']))
        with db.cursor(row_factory=dict_row) as cur:
            notifications.notify_active_officers(cur, cid, 'new_complaint', 'Scope test', 'Review')
        recipients = {r[0] for r in db.execute('SELECT user_id FROM notifications WHERE complaint_id=%s', (cid,))}
        assert users['officer']['user_id'] in recipients
        assert mainland not in recipients and state not in recipients
    def token(uid):
        return {'Authorization': 'Bearer ' + auth.create_access_token({'user_id': uid})}
    feedback = f'/api/officer/feedback/{cid}'
    for account in (token(mainland), token(state)):
        assert client.get(path+'/messages', headers=account).status_code in (403,404)
        assert client.get(feedback, headers=account).status_code in (403,404)
    assert client.get(path+'/messages', headers=headers['other']).status_code == 404
    response = client.get(feedback, headers=headers['officer'])
    assert response.status_code == 200
    assert response.json()['resident_id'] is None
    response = client.get(path+'/messages', headers=headers['officer'])
    assert response.status_code == 200
    assert str(users['owner']['user_id']) not in response.text
    with connect() as db:
        db.execute("UPDATE complaints SET council='MBSP' WHERE complaint_id=%s", (cid,))
    response = client.get('/api/notifications/', headers=headers['officer'])
    assert response.status_code == 200
    assert all(str(n['complaint_id']) != cid for n in response.json()['notifications'])
