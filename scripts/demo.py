"""Local, synthetic PostgreSQL workspace. Never reads an operational DSN."""
from datetime import datetime, timedelta, timezone
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from validate_local import postgres, ROOT

sys.path.insert(0, str(ROOT))
HOME = ROOT / '.cache' / 'demo'
DATA = HOME / 'postgres'
CURRENT = HOME / 'current'
PORT = 55483
# Label, short title, narrative, location, coordinates, age in hours, internal status
CASES = [
    ('blocked_drain','Drain at market','Drain full of rubbish and stagnant water','George Town market',5.41574,100.33428,6,'submitted'),
    ('blocked_drain','Water not moving','Drain full of rubbish and stagnant water','George Town market east',5.41581,100.33430,25,'under_review'),
    ('blocked_drain','Previous drain blockage','Drain full of rubbish and stagnant water','George Town market lane',5.41576,100.33424,130,'resolved'),
    ('blocked_drain','Longkang pasar','Longkang tersumbat dengan daun, air tak jalan lah.','George Town',5.41562,100.33435,10,'submitted'),
    ('flooding','Bus stop flooded','Flood water covers the street and bus stop, people trapped outside school.','Perai school',5.3838,100.3977,50,'under_review'),
    ('flooding','Banjir kilat','Banjir kilat sampai paras lutut, jalan utama ditutup.','Perai',5.3839,100.3978,12,'submitted'),
    ('flooding','Shops flooded','Jalan depan kedai flooded lagi lepas hujan lebat.','Perai shops',5.3836,100.3976,80,'in_progress'),
    ('flooding','Water at junction','Air banjir melimpah ke jalan raya.','Butterworth',5.408,100.375,350,'resolved'),
    ('pothole','Broken road surface','Deep pothole in the road, motorcycle crash and injury near school, immediate danger to children.','Jelutong school',5.387,100.312,500,'under_review'),
    ('pothole','Jalan berlubang','Jalan berlubang besar di depan taman.','Bukit Mertajam',5.364,100.455,56,'submitted'),
    ('pothole','Small hole','Small pothole near parking bay.','Bayan Baru',5.318,100.284,2,'submitted'),
    ('illegal_dumping','Dumped sofa','Someone dumped a sofa and building waste on the roadside.','Air Itam',5.402,100.278,72,'in_progress'),
    ('illegal_dumping','Sampah haram','Orang buang sampah haram dekat tanah kosong.','Alma',5.334,100.482,8,'submitted'),
    ('illegal_dumping','Discarded tyres','Tayar dan sampah kena dump tepi lorong ni.','Perai',5.3834,100.3978,29,'under_review'),
    ('streetlight_out','Lampu rosak','Lampu jalan tak menyala sejak minggu lepas.','Gelugor',5.36,100.305,200,'in_progress'),
    ('streetlight_out','Dark footpath','Streetlight out at pedestrian crossing near school.','Sungai Dua',5.344,100.299,44,'submitted'),
    ('streetlight_out','Lampu tepi jeti','Problem kat sini lagi, pls check.','Ferry approach',5.41,100.365,5,'submitted'),
    ('bad_odour','Smell by flats','Bau busuk sangat kuat setiap malam dekat flat.','Batu Lanchang',5.388,100.301,40,'submitted'),
    ('bad_odour','Odour after rain','Strong foul smell of sewage after rain.','Bukit Tengah',5.36,100.422,160,'resolved'),
    ('bad_odour','Smell near gate','Ada bau busuk macam rotten eggs dekat gate.','Balik Pulau',5.354,100.232,1,'submitted'),
]


def cluster():
    HOME.mkdir(parents=True, exist_ok=True)
    key = HOME / 'pg-key'
    if not DATA.exists():
        key.write_text(secrets.token_hex(32), encoding='ascii')
        postgres('initdb','-D',DATA,'-U','demo','--auth=scram-sha-256',
                 f'--pwfile={key}','--encoding=UTF8','--locale=C')
    dsn = make_conninfo(host='127.0.0.1', port=PORT, dbname='postgres', user='demo',
                        password=key.read_text(encoding='ascii'), connect_timeout=3)
    try:
        psycopg.connect(dsn).close()
    except psycopg.OperationalError:
        postgres('pg_ctl','-D',DATA,'-l',HOME/'pg.log','-o',f'-p {PORT} -h 127.0.0.1','-w','start')
    with psycopg.connect(dsn) as db:
        if Path(db.execute('SHOW data_directory').fetchone()[0]).resolve() != DATA.resolve():
            raise RuntimeError('Unexpected database cluster.')
    return dsn


def configure(command):
    admin = cluster()
    fresh = command == 'reset' or not CURRENT.exists()
    name = 'civicpulse_demo_' + uuid4().hex if fresh else CURRENT.read_text().strip()
    if not re.fullmatch('civicpulse_demo_[0-9a-f]{32}', name):
        raise RuntimeError('Invalid demo selection')
    storage = HOME / name
    if fresh:
        if command == 'start':
            raise SystemExit('Run init first.')
        with psycopg.connect(admin, autocommit=True) as db:
            db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        (storage/'uploads'/'complaints').mkdir(parents=True)
        (storage/'jwt').write_text(secrets.token_hex(32))
        (storage/'password.txt').write_text(secrets.token_hex(12))
    dsn = make_conninfo(admin, dbname=name)
    os.environ.update(DATABASE_URL=dsn, CP_DEMO='1', CP_STORAGE_ROOT=str(storage),
                      CP_MAIL_MODE='capture', CP_OUTBOX='1', JWT_SECRET_KEY=(storage/'jwt').read_text(),
                      HF_HUB_OFFLINE='1', OMP_NUM_THREADS='4', PYTHONUTF8='1')
    return storage, fresh


def seed(storage):
    from backend.auth import hash_password
    from backend.ai_service import classify_submission
    from backend.officer_workspace import save_analysis
    from backend.database import get_connection
    from fastapi import Response
    officer, mainland_officer, administrator, resident = uuid4(), uuid4(), uuid4(), uuid4()
    password = (storage/'password.txt').read_text()
    now = datetime.now(timezone.utc)
    ids = []
    with get_connection() as db:
        if db.info.dbname != storage.name:
            raise RuntimeError('Wrong database.')
        db.autocommit = True
        for filename in ['demo_base','complaint_notes_and_history','complaint_ai_snapshots','investigation','phase3_privacy_reporting','phase4_governance','phase5_department_routing']:
            db.execute((ROOT/'database'/(filename+'.sql')).read_text(encoding='utf8'))
        db.execute('ALTER TABLE complaints ALTER COLUMN is_demo SET DEFAULT true')
        with db.transaction():
            for uid, role, scope, label in [(officer,'officer','MBPP','officer'), (mainland_officer,'officer','MBSP','mbsp'), (administrator,'officer','STATE','admin'), (resident,'resident',None,'resident')]:
                db.execute("""INSERT INTO users(user_id,full_name,email,password_hash,role,is_active,government_scope)
                    VALUES (%s,%s,%s,%s,%s,true,%s)""", (uid, 'Demo '+label, label+'@example.test', hash_password(password),role,scope))
            for i, (label,title,text,address,lat,lon,hours,status) in enumerate(CASES, 1):
                cid = uuid4()
                ids.append(cid)
                image = None
                if i == 1:
                    image = f'uploads/complaints/{cid}.png'
                    shutil.copyfile(ROOT/'datasets/demo/drain.png', storage/image)
                result = classify_submission(dict(complaint_id=cid,image_path=image,description=text,category=None))
                detected = result.get('category')
                state = 'review' if i == 17 else ('suggested' if detected == label and
                        not result.get('review_required', True) and status=='submitted' else 'confirmed')
                island = lon < 100.35
                created = now - timedelta(hours=hours)
                changed = created if status=='submitted' else created+timedelta(hours=8)
                db.execute("""INSERT INTO complaints(complaint_id,user_id,title,description,category,latitude,longitude,
                    address,region,council,image_path,status,data_origin,created_at,updated_at,resolved_at,
                    category_state,detected_category,council_confirmed,sharing_consent_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'resident_submission',%s,%s,%s,%s,%s,%s,%s)""",
                    (cid,resident,f'[Demo {i:02}] {title}',text,label,lat,lon,address,
                     None if i==17 else 'island' if island else 'mainland',
                     None if i==17 else 'MBPP' if island else 'MBSP',image,status,created,changed,
                     changed if status=='resolved' else None,state,detected,status!='submitted',
                     None if i in (11,17) else created))
                case_officer = officer if island else mainland_officer
                if status!='submitted':
                    db.execute("""INSERT INTO complaint_status_history VALUES (%s,%s,'submitted',%s,%s,%s)""",
                               (uuid4(),cid,status,case_officer,changed))
                    db.execute("""INSERT INTO complaint_notes VALUES (%s,%s,%s,%s,%s)""",
                               (uuid4(),cid,case_officer,'Simulation. Check site conditions and maintenance logs.',changed))
    for i,cid in enumerate(ids,1):
        if i == 17:
            continue  # state administrator must assign the unknown jurisdiction
        island = CASES[i-1][5] < 100.35
        result = save_analysis(cid, Response(), dict(role='officer', user_id=officer if island else mainland_officer, government_scope='MBPP' if island else 'MBSP'))
        f = result['summary']
        print(i, result['photo_identifier'].get('category'), f['priority'], f['related'],
              f['recurrence'], f['radar_status'], flush=True)
    with get_connection() as db:
        if db.execute('SELECT count(*) FROM complaints WHERE is_demo').fetchone()[0] != 20:
            raise RuntimeError('Unexpected seed count.')
    selected = HOME/'next'
    selected.write_text(storage.name)
    selected.replace(CURRENT)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['init','reset','start','stop-db'])
    command = parser.parse_args().command
    if command == 'stop-db':
        postgres('pg_ctl','-D',DATA,'-m','fast','-w','stop')
        return
    storage, fresh = configure(command)
    if fresh:
        seed(storage)
    if command != 'start':
        print('Demo ready. Login: officer@example.test (MBPP), mbsp@example.test, admin@example.test, resident@example.test. Password stored under .cache/demo/<current>/password.txt')
        return
    import uvicorn
    env = dict(os.environ, VITE_DEMO='1', VITE_API_BASE_URL='http://127.0.0.1:8000')
    for key in ['DATABASE_URL','JWT_SECRET_KEY']:
        env.pop(key,None)
    vite = subprocess.Popen(['node','node_modules/vite/bin/vite.js','--host','localhost','--port','5173','--strictPort'],
                            cwd=ROOT/'frontend', env=env)
    try:
        uvicorn.run('backend.main:app',host='127.0.0.1',port=8000)
    finally:
        vite.terminate()


if __name__ == '__main__':
    main()
