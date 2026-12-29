"""State-level management, deliberately separate from case investigation."""
import logging
from datetime import datetime
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from backend.auth import hash_password, require_role
from backend.database import get_connection
from backend.governance import COUNCILS
from backend.referrals import audit

router = APIRouter(prefix='/api/admin', tags=['State Governance'])
administrator = require_role('state_admin')
logger = logging.getLogger(__name__)
Council = Literal['MBPP', 'MBSP']
OFFICER_FIELDS = 'user_id, full_name, email, government_scope, is_active'
LIVE = "data_origin IN ('resident_submission','municipal_record')"


class OfficerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=12, max_length=128)
    government_scope: Council


class OfficerUpdate(BaseModel):
    government_scope: Council
    is_active: bool


class Assignment(BaseModel):
    council: Council


@router.get('/overview')
def overview(response: Response, user=Depends(administrator)):
    response.headers['Cache-Control'] = 'no-store'
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""SELECT CASE WHEN council IN ('MBPP','MBSP') THEN council
            ELSE 'unassigned' END AS council, status, count(*) AS count
            FROM complaints WHERE {LIVE} GROUP BY 1,2 ORDER BY 1,2""")
        rows = cur.fetchall()
        groups = {k: {} for k in (*COUNCILS, 'unassigned')}
        for row in rows:
            groups[row['council']][row['status']] = row['count']
        cur.execute(f"""SELECT complaint_id, category, region, latitude, longitude, status, created_at
            FROM complaints WHERE {LIVE} AND (council IS NULL OR council NOT IN ('MBPP','MBSP'))
            AND status IN ('submitted','under_review','awaiting_resident_response', 'in_progress') ORDER BY created_at ASC""")
        return {'by_council': groups, 'unassigned': cur.fetchall()}


@router.get('/officers')
def officers(response: Response, user=Depends(administrator)):
    response.headers['Cache-Control'] = 'no-store'
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""SELECT {OFFICER_FIELDS} FROM users WHERE role='officer'
            AND government_scope IS DISTINCT FROM 'STATE' ORDER BY full_name,email""")
        return cur.fetchall()


@router.post('/officers', status_code=201)
def create_officer(data: OfficerCreate, user=Depends(administrator)):
    name, email = data.full_name.strip(), data.email.strip().lower()
    if len(name) < 2 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise HTTPException(422, 'Valid name and email required.')
    password_hash = hash_password(data.password)
    try:
        with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
            cur.execute(f"""INSERT INTO users
                (user_id,full_name,email,password_hash,role,is_active,government_scope)
                VALUES (%s,%s,%s,%s,'officer',TRUE,%s) RETURNING {OFFICER_FIELDS}""",
                (uuid4(),name,email,password_hash,data.government_scope))
            row = cur.fetchone()
    except UniqueViolation:
        raise HTTPException(409, 'An account already exists for this email.')
    logger.info('State admin %s created council officer %s',user['user_id'], row['user_id'])
    return row


@router.patch('/officers/{officer_id}')
def update_officer(officer_id: UUID, data: OfficerUpdate, user=Depends(administrator)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""UPDATE users SET government_scope=%s,is_active=%s
            WHERE user_id=%s AND role='officer' AND government_scope IS DISTINCT FROM 'STATE'
            AND (government_scope IS NULL OR government_scope=%s)
            RETURNING {OFFICER_FIELDS}""", (data.government_scope,data.is_active,officer_id,data.government_scope))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, 'Council officer not found.')
    logger.info('State admin %s updated officer %s (scope=%s, active=%s)',
                user['user_id'], officer_id, data.government_scope, data.is_active)
    return row


@router.patch('/complaints/{complaint_id}/assignment')
def assign_complaint(complaint_id: UUID, data: Assignment, user=Depends(administrator)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""UPDATE complaints SET council=%s, region=%s, department_code=NULL, council_confirmed=FALSE,
            updated_at=clock_timestamp() WHERE complaint_id=%s AND {LIVE}
            AND (council IS NULL OR council NOT IN ('MBPP','MBSP'))
            AND status IN ('submitted','under_review','awaiting_resident_response', 'in_progress')
            AND NOT EXISTS (SELECT 1 FROM council_referrals WHERE complaint_id=complaints.complaint_id)
            RETURNING complaint_id,council,status""", (data.council,'island' if data.council=='MBPP' else 'mainland',complaint_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, 'No active, unassigned complaint found.')
        audit(cur, complaint_id, user['user_id'], 'state_assigned', council=data.council)
        return row


class DepartmentUpdate(BaseModel):
    name_en: str = Field(min_length=2, max_length=100)
    name_ms: str = Field(min_length=2, max_length=100)
    capture_recipient: str = Field(min_length=3, max_length=150)
    gmail_recipient: str | None = Field(None, max_length=150)
    active: bool = True


class Transfer(BaseModel):
    council: Council
    reason: str = Field(min_length=5, max_length=500)
    updated_at: datetime


@router.get('/departments')
def departments(response: Response, user=Depends(administrator)):
    response.headers['Cache-Control'] = 'no-store'
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""SELECT d.*, count(c.complaint_id) FILTER (WHERE c.status IN
            ('submitted','under_review','awaiting_resident_response', 'in_progress')) AS active_workload,
            count(r.complaint_id) AS referral_count
            FROM civic_departments d LEFT JOIN complaints c ON c.council=d.council
            AND c.department_code=d.code AND c.data_origin IN ('resident_submission','municipal_record')
            LEFT JOIN council_referrals r ON r.complaint_id=c.complaint_id
            GROUP BY d.council,d.code ORDER BY d.council,d.code""")
        return cur.fetchall()


@router.patch('/departments/{council}/{code}')
def configure_department(council: Council, code: str, data: DepartmentUpdate, user=Depends(administrator)):
    from backend.routing import valid_capture_recipient
    email = data.capture_recipient.strip().lower()
    if not valid_capture_recipient(email) or min(len(data.name_en.strip()),len(data.name_ms.strip())) < 2:
        raise HTTPException(422,'Use an unofficial department label and an @capture.invalid address.')
    gmail = (data.gmail_recipient or '').strip().lower() or None
    if gmail and not re.fullmatch(r'[a-z0-9._+\-]+@gmail[.]com', gmail):
        raise HTTPException(422, 'Enter a personal Gmail test address.')
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute("""UPDATE civic_departments SET name_en=%s,name_ms=%s,capture_recipient=%s,active=%s,gmail_recipient=%s
            WHERE council=%s AND code=%s RETURNING *""",
            (data.name_en.strip(),data.name_ms.strip(),email,data.active,gmail,council,code))
        row=cur.fetchone()
        if not row:
            raise HTTPException(404,'Department not found.')
    logger.info('State admin %s configured prototype department %s/%s',user['user_id'],council,code)
    return row


@router.get('/routing-cases')
def routing_cases(response: Response, user=Depends(administrator)):
    response.headers['Cache-Control'] = 'no-store'
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""SELECT complaint_id,category,region,council,latitude,longitude,status,updated_at
            FROM complaints WHERE {LIVE} AND council IN ('MBPP','MBSP')
            AND status IN ('submitted','under_review','awaiting_resident_response', 'in_progress')
            AND NOT EXISTS (SELECT 1 FROM council_referrals WHERE complaint_id=complaints.complaint_id)
            ORDER BY updated_at DESC""")
        return cur.fetchall()


@router.patch('/complaints/{complaint_id}/transfer')
def transfer_complaint(complaint_id: UUID, data: Transfer, user=Depends(administrator)):
    if len(data.reason.strip())<5:
        raise HTTPException(422,'Provide a transfer reason.')
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"""SELECT council,updated_at,department_code FROM complaints WHERE complaint_id=%s
            AND {LIVE} AND status IN ('submitted','under_review','awaiting_resident_response', 'in_progress') FOR UPDATE""",(complaint_id,))
        old=cur.fetchone()
        if not old:
            raise HTTPException(404,'Active complaint not found.')
        if old['updated_at'] != data.updated_at or old['council']==data.council:
            raise HTTPException(409,'Record changed or destination is unchanged.')
        cur.execute('SELECT 1 FROM council_referrals WHERE complaint_id=%s',(complaint_id,))
        if cur.fetchone():
            raise HTTPException(409,'An approved referral exists. Transfer is locked.')
        cur.execute("""UPDATE complaints SET council=%s,region=%s,council_confirmed=FALSE,
            department_code=NULL,updated_at=clock_timestamp() WHERE complaint_id=%s
            RETURNING complaint_id,council,updated_at""",
            (data.council,'island' if data.council=='MBPP' else 'mainland',complaint_id))
        row=cur.fetchone()
        audit(cur,complaint_id,user['user_id'],'state_transferred',before_council=old['council'],
              council=data.council,before_department=old['department_code'],reason=data.reason.strip())
        return row
